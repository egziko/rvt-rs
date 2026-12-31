//! Candidate-only recovery of measured missing opening and slab quantities.
//! Default IFC conversion is unchanged; the caller decides which proposals
//! are applied and records their provenance. No inferred bounding-box values.

use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    bimcollect_takeoff::{NativeDimensionParameter, NativeDimensionRead, NativeEvidence},
    entities::{IfcEntity, IndexedCurve, ProfileDef, PropertySet, PropertyValue, SolidShape},
    step_writer::{self, Placement},
};
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;
const OPENING_WIDTH: i64 = -1001301;
const OPENING_HEIGHT: i64 = -1001300;
const SLAB_SET: &str = "Qto_SlabBaseQuantities";

fn positive(value: f64) -> Option<f64> {
    (value.is_finite() && value > 0.0).then_some(value)
}

/// Require native instance identity or independently corroborated model/type
/// identity. A master-symbol-only link remains review evidence.
fn identified_dimension(
    parameter: &NativeDimensionParameter,
    id: u32,
    type_id: Option<u32>,
) -> bool {
    let expected = match parameter.field {
        "Width" => OPENING_WIDTH,
        "Height" => OPENING_HEIGHT,
        _ => return false,
    };
    if parameter.parameter_id != expected
        || parameter.quantity.unit != "m"
        || positive(parameter.raw_value_feet).is_none()
        || positive(parameter.quantity.value).is_none()
        || (parameter.raw_value_feet * FT - parameter.quantity.value).abs()
            > (parameter.quantity.value * 1e-12).max(1e-12)
    {
        return false;
    }
    use crate::research::native_element_parameters::ParameterLevel;
    match parameter.level {
        ParameterLevel::Instance => {
            parameter.identity_basis == "native_instance_id"
                && parameter.source_class == "FamilyInstance"
                && parameter.source_element_id == i64::from(id)
        }
        ParameterLevel::Type => {
            parameter.identity_basis == "native_and_model_type_id"
                && parameter.source_class == "FamilySymbol"
                && type_id.is_some_and(|type_id| {
                    type_id != id && i64::from(type_id) == parameter.source_element_id
                })
        }
    }
}

fn missing(set: Option<&PropertySet>, field: &str) -> bool {
    // A property with an unresolved/invalid value is still a property: don't
    // overwrite any pre-existing standard Qto.
    set.is_none_or(|set| !set.properties.iter().any(|p| p.name == field))
}

/// Reject contradictory prior standard dimensions if present, including
/// duplicate or unexpected property variants. This is stricter than the
/// 1-percent cross-model comparison; serialized upstream length is exact feet.
fn agrees_if_present(set: Option<&PropertySet>, parameter: &NativeDimensionParameter) -> bool {
    let mut matches = set
        .into_iter()
        .flat_map(|s| s.properties.iter())
        .filter(|p| p.name == parameter.field);
    let Some(property) = matches.next() else {
        return true;
    };
    if matches.next().is_some() {
        return false;
    }
    let feet = match &property.value {
        PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v) => *v,
        _ => return false,
    };
    positive(feet).is_some()
        && (feet - parameter.raw_value_feet).abs()
            <= (parameter.raw_value_feet.abs() * 1e-6).max(1e-6)
}

fn opening(
    out: &mut Vec<Proposal>,
    element: usize,
    qto_set: &'static str,
    qto: Option<&PropertySet>,
    native: &[NativeDimensionParameter],
    id: u32,
    type_id: Option<u32>,
) {
    if native.is_empty() || native.iter().any(|p| !identified_dimension(p, id, type_id)) {
        return;
    }
    let width = native.iter().find(|p| p.field == "Width");
    let height = native.iter().find(|p| p.field == "Height");
    // Refuse changes if the old measured data contradicts the source, or
    // multiple values are present. Preserve missing rather than mislabel.
    if native.iter().any(|p| !agrees_if_present(qto, p))
        || native.iter().filter(|p| p.field == "Width").count() > 1
        || native.iter().filter(|p| p.field == "Height").count() > 1
    {
        return;
    }
    for p in native {
        if missing(qto, p.field) {
            let method = match p.identity_basis {
                "native_instance_id" => "native_opening_instance_builtin_dimension",
                _ => "native_opening_corroborated_type_builtin_dimension",
            };
            out.push(Proposal {
                element,
                qto_set,
                field: p.field,
                value: p.quantity.value,
                unit: "m",
                method,
            });
        }
    }
    // Revit 2024/25's standard Area is the nominal rectangle product (see
    // add_door_window_quantities and RE-215). Never mix symbol and instance
    // records, and never recover an area from the opening/frame bounds.
    if missing(qto, "Area")
        && let (Some(w), Some(h)) = (width, height)
        && w.level == h.level
        && w.source_element_id == h.source_element_id
        && let Some(area) = positive(w.quantity.value * h.quantity.value)
    {
        out.push(Proposal {
            element,
            qto_set,
            field: "Area",
            value: area,
            unit: "m2",
            method: "native_opening_same_record_nominal_rectangle",
        });
    }
}

const WINDOW_2026_SET: &str = "Qto_WindowBaseQuantities";
const WINDOW_2026_DIMENSION: &str = "native_2026_window_instance_drawn_nominal_dimension";
const WINDOW_2026_RECTANGLE: &str = "native_2026_window_instance_drawn_nominal_rectangle";

/// The measured 2026 family case has nominal source values in its own
/// materialized instance slots and exact drawn-symbol concordance. Even in
/// this narrow case, cut and model bounds are only corroboration, not Qto:
/// two native reference cuts include the measured 150 mm extra sill height.
fn corroborates_2026_window_cut(native: &NativeEvidence, id: u32, size: [f64; 2]) -> bool {
    let Some(rows) = native.get(&id) else {
        return false;
    };
    let read = |name: &str, field: &str, source: &str| -> Option<f64> {
        let mut r = rows.iter().filter(|r| r.name == name);
        let v = r.next()?;
        if r.next().is_some()
            || v.candidate_for != field
            || v.quantity.unit != "m"
            || v.quantity.source != source
            || !v.review_required
        {
            return None;
        }
        positive(v.quantity.value)
    };
    let Some(cw) = read("cut_solid_width", "Width", "decoded_cut_solid_extents") else {
        return false;
    };
    let Some(ch) = read("cut_solid_height", "Height", "decoded_cut_solid_extents") else {
        return false;
    };
    let Some(bw) = read("instance_box_width", "Width", "decoded_instance_local_box") else {
        return false;
    };
    let Some(bh) = read(
        "instance_box_height",
        "Height",
        "decoded_instance_local_box",
    ) else {
        return false;
    };
    let Some(sw) = read("symbol_wire_width", "Width", "decoded_symbol_wire") else {
        return false;
    };
    let [w, h] = size.map(|v| v * FT);
    let close = |a: f64, b: f64| (a - b).abs() <= 1e-6;
    [cw, bw, sw].into_iter().all(|x| close(x, w))
        && close(ch, bh)
        && (close(ch, h) || close(ch - h, 0.15))
}

fn propose_2026_window_variants(
    rf: &mut crate::RevitFile,
    model: &IfcModel,
    native_dimensions: &NativeDimensionRead,
    native: &NativeEvidence,
) -> Vec<Proposal> {
    if rf.basic_file_info().ok().map(|i| i.version) != Some(2026)
        || rf.layout_release().ok() != Some(2026)
    {
        return Vec::new();
    }
    let placements = step_writer::placements(model);
    let mut tags = BTreeMap::<u32, usize>::new();
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for (i, e) in model.entities.iter().enumerate() {
        match e {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } if !matches!(
                placements.get(i),
                Some(Some(Placement::Folded | Placement::Opening { .. }))
            ) =>
            {
                if let Ok(id) = tag.parse::<u32>() {
                    *tags.entry(id).or_default() += 1;
                }
            }
            IfcEntity::ElementPropertySet { element, set } if set.name == WINDOW_2026_SET => {
                sets.entry(*element).or_default().push(set)
            }
            _ => {}
        }
    }
    let mut candidates = BTreeMap::<u64, (usize, u64, [f64; 2])>::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            ..
        } = e
        else {
            continue;
        };
        if ifc_type != "IFCWINDOW"
            || matches!(
                placements.get(element),
                Some(Some(Placement::Folded | Placement::Opening { .. }))
            )
        {
            continue;
        }
        let Ok(id) = tag.parse::<u32>() else {
            continue;
        };
        if tags.get(&id) != Some(&1) {
            continue;
        }
        let qto = match sets.get(&element).map(Vec::as_slice) {
            None => None,
            Some([s]) => Some(*s),
            _ => continue,
        };
        // Only the observed fully missing triplet. Existing partial Qto or
        // duplicate/unresolved field is not a licence to fill in the rest.
        if !["Width", "Height", "Area"]
            .into_iter()
            .all(|f| missing(qto, f))
        {
            continue;
        }
        let Some(type_id) = model.element_type_ids.get(&id).copied() else {
            continue;
        };
        let Some(values) = native_dimensions.by_id.get(&id) else {
            continue;
        };
        if values.len() != 2
            || !values.iter().all(|p| {
                p.identity_basis == "native_instance_id"
                    && identified_dimension(p, id, Some(type_id))
            })
        {
            continue;
        }
        let (Some(w), Some(h)) = (
            values.iter().find(|p| p.field == "Width"),
            values.iter().find(|p| p.field == "Height"),
        ) else {
            continue;
        };
        let size = [w.raw_value_feet, h.raw_value_feet];
        if !corroborates_2026_window_cut(native, id, size) {
            continue;
        }
        candidates.insert(u64::from(id), (element, u64::from(type_id), size));
    }
    if candidates.is_empty() {
        return Vec::new();
    }
    let ids = candidates.keys().copied().collect();
    let Ok(census) =
        crate::research::native_opening_dimension_witness::read_2026_window_variants(rf, &ids)
    else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for (id, (element, master, prior)) in candidates {
        let Some(size) =
            crate::research::native_opening_dimension_witness::corroborated_2026_window_variant(
                &census, id, master,
            )
        else {
            continue;
        };
        if size != prior {
            continue;
        }
        let [w, h] = size.map(|v| v * FT);
        let Some(area) = positive(w * h) else {
            continue;
        };
        for (field, value, unit, method) in [
            ("Width", w, "m", WINDOW_2026_DIMENSION),
            ("Height", h, "m", WINDOW_2026_DIMENSION),
            ("Area", area, "m2", WINDOW_2026_RECTANGLE),
        ] {
            out.push(Proposal {
                element,
                qto_set: WINDOW_2026_SET,
                field,
                value,
                unit,
                method,
            });
        }
    }
    out
}

const LEGACY_OPENING_DIMENSION: &str = "native_legacy_opening_type_and_cut_nominal_dimension";
pub(super) const LEGACY_OPENING_PERIMETER: &str = "native_2022_opening_closed_rectangular_cut_perimeter";

/// Native type-sized 2022 hosted openings. The strict native current
/// owner census supplies nominal values; the saved cut loop and emitted
/// Overall dimensions only corroborate, never substitute for native Qto.
/// Area is deliberately withheld: source nominal rectangles do not establish
/// native exported Area semantics. Revit 2020 remains research-only.
fn propose_legacy_openings(
    rf: &mut crate::RevitFile,
    model: &IfcModel,
    native_dimensions: &NativeDimensionRead,
    native: &NativeEvidence,
    release: u32,
) -> Vec<Proposal> {
    if release != 2022
        || rf.basic_file_info().ok().map(|i| i.version) != Some(release)
        || rf.layout_release().ok() != Some(release)
    {
        return Vec::new();
    }
    let placements = step_writer::placements(model);
    let emitted = |index| {
        !matches!(
            placements.get(index),
            Some(Some(Placement::Folded | Placement::Opening { .. }))
        )
    };
    let mut tags = BTreeMap::<u32, usize>::new();
    let mut sets = BTreeMap::<(usize, &str), Vec<&PropertySet>>::new();
    for (i, e) in model.entities.iter().enumerate() {
        match e {
            IfcEntity::BuildingElement { type_guid: Some(tag), .. } if emitted(i) => {
                if let Ok(id) = tag.parse::<u32>() {
                    *tags.entry(id).or_default() += 1;
                }
            }
            IfcEntity::ElementPropertySet { element, set } => {
                sets.entry((*element, set.name.as_str())).or_default().push(set);
            }
            _ => {}
        }
    }
    let mut candidates = BTreeMap::<u64, (usize, &'static str, u64, [f64; 2])>::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type, type_guid: Some(tag), ..
        } = e else { continue };
        let qto_set = match ifc_type.as_str() {
            "IFCDOOR" => "Qto_DoorBaseQuantities",
            "IFCWINDOW" => "Qto_WindowBaseQuantities",
            _ => continue,
        };
        let Ok(id) = tag.parse::<u32>() else { continue };
        if !emitted(element) || tags.get(&id) != Some(&1) {
            continue;
        }
        let qto = match sets.get(&(element, qto_set)).map(Vec::as_slice) {
            None => None,
            Some([s]) => Some(*s),
            _ => continue,
        };
        // Scope only measured fully missing triplets. No patching partial or
        // contradictory standard quantity sets, even if only Area existed.
        if !["Width", "Height", "Area"].into_iter().all(|f| missing(qto, f)) {
            continue;
        }
        let Some(type_id) = model.element_type_ids.get(&id).copied() else { continue };
        let Some(values) = native_dimensions.by_id.get(&id) else { continue };
        if values.len() != 2 || !values.iter().all(|p| {
            p.identity_basis == "native_and_model_type_id" && identified_dimension(p, id, Some(type_id))
        }) {
            continue;
        }
        let (Some(w), Some(h)) = (values.iter().find(|p| p.field == "Width"), values.iter().find(|p| p.field == "Height")) else { continue };
        let size = [w.raw_value_feet, h.raw_value_feet];
        let Some(overall) = model.filler_sizes.get(&element) else { continue };
        let Some(rows) = native.get(&id) else { continue };
        let cut = |name: &str, field: &str| -> Option<f64> {
            let mut same = rows.iter().filter(|r| r.name == name);
            let row = same.next()?;
            if same.next().is_some() || row.candidate_for != field
                || row.quantity.unit != "m" || row.quantity.source != "decoded_cut_loop"
                || !row.review_required {
                return None;
            }
            positive(row.quantity.value)
        };
        let (Some(cw), Some(ch)) = (cut("opening_profile_width", "Width"),cut("opening_profile_height", "Height")) else { continue };
        let near = |a: f64, b: f64| {
            positive(a).is_some() && positive(b).is_some() && (a-b).abs() <= 1e-9
        };
        if !near(cw, size[0]*FT) || !near(ch, size[1]*FT)
            || !near(overall.width_feet*FT, size[0]*FT) || !near(overall.height_feet*FT, size[1]*FT) {
            continue;
        }
        candidates.insert(u64::from(id), (element,qto_set,u64::from(type_id),size));
    }
    if candidates.is_empty() {
        return Vec::new();
    }
    let ids = candidates.keys().copied().collect();
    let Ok(census) = crate::research::native_opening_dimension_witness::read_legacy_openings(rf, &ids) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for (id,(element,qto_set,type_id,prior)) in candidates {
        let Some(size) = crate::research::native_opening_dimension_witness::corroborated_legacy_opening(&census, id, type_id) else { continue };
        if size != prior {
            continue;
        }
        let [w,h] = size.map(|x| x*FT);
        for (field,value) in [("Width",w),("Height",h)] {
            out.push(Proposal { element,qto_set,field,value,unit:"m",method:LEGACY_OPENING_DIMENSION });
        }
        // A nominal rectangle product is not sufficient. The exact current
        // drawn-symbol cut graph must independently prove its four sides,
        // and this lane is only the measured 2022 saved/layout cohort.
        let qto = match sets.get(&(element, qto_set)).map(Vec::as_slice) {
            None => None,
            Some([s]) => Some(*s),
            _ => continue,
        };
        if missing(qto, "Perimeter")
            && let Some(perimeter) = crate::research::native_opening_dimension_witness::corroborated_2022_opening_perimeter(&census, id, type_id)
        {
            out.push(Proposal { element, qto_set, field: "Perimeter",
                value: perimeter * FT, unit: "m", method: LEGACY_OPENING_PERIMETER });
        }
    }
    out
}

pub(super) const WINDOW_2027_PERIMETER: &str = "native_2027_window_closed_rectangular_cut_perimeter";

/// A distinct missing-only 2027 window lane. The two independently measured
/// house/office cases already carry standard nominal Width and Height; only
/// exact current native owner/cut confirmation may add Perimeter. Doors
/// are deliberately not eligible: the same source contains nominal/cut
/// differences and no verified native standard door perimeter.
fn propose_2027_window_perimeters(
    rf: &mut crate::RevitFile,
    model: &IfcModel,
    native_dimensions: &NativeDimensionRead,
    native: &NativeEvidence,
) -> Vec<Proposal> {
    if rf.basic_file_info().ok().map(|i| i.version) != Some(2027)
        || rf.layout_release().ok() != Some(2027)
    {
        return Vec::new();
    }
    let placements = step_writer::placements(model);
    let emitted = |i| !matches!(placements.get(i), Some(Some(Placement::Folded | Placement::Opening { .. })));
    let mut tags = BTreeMap::<u32, usize>::new();
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for (i, e) in model.entities.iter().enumerate() {
        match e {
            IfcEntity::BuildingElement { type_guid: Some(tag), .. } if emitted(i) => {
                if let Ok(id) = tag.parse::<u32>() {
                    *tags.entry(id).or_default() += 1;
                }
            }
            IfcEntity::ElementPropertySet { element, set } if set.name == WINDOW_2026_SET => {
                sets.entry(*element).or_default().push(set);
            }
            _ => {}
        }
    }
    let mut candidates = BTreeMap::<u64, (usize, u64, [f64; 2])>::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement { ifc_type, type_guid: Some(tag), .. } = e else { continue };
        if ifc_type != "IFCWINDOW" || !emitted(element) { continue; }
        let Ok(id) = tag.parse::<u32>() else { continue };
        if tags.get(&id) != Some(&1) { continue; }
        let Some([qto]) = sets.get(&element).map(Vec::as_slice) else { continue };
        if !missing(Some(qto), "Perimeter") || !missing(Some(qto), "Area") { continue; }
        let Some(type_id) = model.element_type_ids.get(&id).copied() else { continue };
        let Some(values) = native_dimensions.by_id.get(&id) else { continue };
        if values.len() != 2 || !values.iter().all(|p| {
            p.identity_basis == "native_and_model_type_id" && identified_dimension(p, id, Some(type_id))
        }) { continue; }
        let (Some(w), Some(h)) = (values.iter().find(|p| p.field == "Width"), values.iter().find(|p| p.field == "Height")) else { continue };
        let size = [w.raw_value_feet, h.raw_value_feet];
        let agrees = |a: f64, b: f64| positive(a).is_some() && positive(b).is_some() && (a-b).abs() <= 1e-9;
        let held = |field: &str, value: f64| {
            let mut matches = qto.properties.iter().filter(|p| p.name == field);
            let Some(p) = matches.next() else { return false; };
            if matches.next().is_some() { return false; }
            match &p.value {
                PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v) => agrees(*v, value),
                _ => false,
            }
        };
        if !held("Width",size[0]) || !held("Height", size[1]) { continue; }
        let Some(overall) = model.filler_sizes.get(&element) else { continue };
        let Some(rows) = native.get(&id) else { continue };
        let cut = |name: &str, field: &str, value: f64| {
            let mut same = rows.iter().filter(|r| r.name == name);
            let Some(row) = same.next() else { return false; };
            same.next().is_none() && row.candidate_for == field && row.quantity.unit == "m"
                && row.quantity.source == "decoded_cut_loop" && row.review_required
                && agrees(row.quantity.value, value)
        };
        if !agrees(overall.width_feet,size[0]) || !agrees(overall.height_feet,size[1])
            || !cut("opening_profile_width","Width",size[0]*FT)
            || !cut("opening_profile_height","Height",size[1]*FT) { continue; }
        candidates.insert(u64::from(id),(element,u64::from(type_id),size));
    }
    if candidates.is_empty() { return Vec::new(); }
    let ids = candidates.keys().copied().collect();
    let Ok(census) = crate::research::native_opening_dimension_witness::read_2027_window_perimeters(rf,&ids) else { return Vec::new(); };
    candidates.into_iter().filter_map(|(id,(element,type_id,size))| {
        let perimeter = crate::research::native_opening_dimension_witness::corroborated_2027_window_perimeter(&census,id,type_id,size)?;
        Some(Proposal { element,qto_set:WINDOW_2026_SET,field:"Perimeter",
            value:perimeter*FT,unit:"m",method:WINDOW_2027_PERIMETER })
    }).collect()
}

fn slab_volume(shape: Option<&SolidShape>, source: &str) -> Option<(f64, &'static str)> {
    let (feet, method) = match shape? {
        SolidShape::TriangulatedFaceSet {
            vertices_feet,
            triangles,
        }
        | SolidShape::FacetedBrep {
            vertices_feet,
            triangles,
        } if source == super::saved_meshes::SAVED_MESH_BODY_SOURCE
            || source == super::export_content::JOINED_LANDING_BODY_SOURCE =>
        {
            let v = super::mesh_volume::closed_mesh_volume(vertices_feet, triangles)?;
            let method = if source == super::export_content::JOINED_LANDING_BODY_SOURCE {
                "closed_native_landing_brep_volume"
            } else {
                "closed_oriented_saved_mesh_volume"
            };
            (v, method)
        }
        SolidShape::PlacedExtrusion {
            profile: ProfileDef::IndexedPolyCurve { points, segments },
            depth_feet,
            ..
        } if source == super::export_content::LANDING_TREAD_BODY_SOURCE => {
            let depth = positive(*depth_feet)?;
            let curve = IndexedCurve {
                points: points.clone(),
                segments: segments.clone(),
            };
            let (area, _) = super::export_content::curve_area_length(&curve)?;
            (area.abs() * depth, "analytic_landing_profile_times_depth")
        }
        _ => return None,
    };
    positive(feet * FT * FT * FT).map(|volume| (volume, method))
}

/// Revit 2024's compound-floor quantities (RE-295/298) use the total
/// native stacked thickness as Width, and a level floor's *last* layer
/// thickness as Depth. This is an explicit compatibility option, not a
/// statement about physical slab width or other exporter releases. In particular,
/// Revit 2026 differs. Withhold if the exact native profile and full-depth
/// extrusion cannot corroborate the last-layer rule.
fn compound_floor(
    model: &IfcModel,
    element: usize,
    id: u32,
    predefined_type: Option<&str>,
    body_source: Option<&str>,
    profile_source: Option<&str>,
    extrusion: Option<&super::entities::Extrusion>,
    qto: Option<&PropertySet>,
    out: &mut Vec<Proposal>,
) {
    if !matches!(predefined_type, Some("FLOOR" | "BASESLAB"))
        || profile_source != Some(crate::element_record_plan_profiles::PLAN_PROFILE_SOURCE)
    {
        return;
    }
    let Some(layers) = model
        .element_layers
        .get(&id)
        .filter(|l| l.stacked && l.layers.len() > 1)
    else {
        return;
    };
    let Some(gross_area) = qto.and_then(|set| {
        set.properties.iter().find_map(|p| match &p.value {
            PropertyValue::AreaSquareFeet(area) if p.name == "GrossArea" => positive(*area),
            _ => None,
        })
    }) else {
        return;
    };
    if layers
        .layers
        .iter()
        .any(|layer| positive(layer.width_feet).is_none())
    {
        return;
    }
    let total: f64 = layers.layers.iter().map(|l| l.width_feet).sum();
    if positive(total).is_none() {
        return;
    }
    if missing(qto, "Width") {
        out.push(Proposal {
            element,
            qto_set: SLAB_SET,
            field: "Width",
            value: total * FT,
            unit: "m",
            method: "revit2024_compound_floor_native_total_layer_thickness",
        });
    }
    // Revit 2024's last-layer convention applies to level floors only.
    // The known shape-edited floor source is deliberately excluded, and
    // the native plan profile plus thickness must fill this same body.
    if body_source != Some(super::export_content::RECORD_BBOX_BODY_SOURCE)
        || !extrusion.is_some_and(|body| {
            positive(body.height_feet).is_some() && (body.height_feet - total).abs() <= 1e-3
        })
    {
        return;
    }
    let Some(last) = layers
        .layers
        .last()
        .map(|l| l.width_feet)
        .and_then(positive)
    else {
        return;
    };
    // Existing Depth, if any, must agree; never overwrite it.
    let agrees = qto.is_none_or(|set| {
        set.properties
            .iter()
            .filter(|p| p.name == "Depth")
            .all(|p| match &p.value {
                PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v) => {
                    (*v - last).abs() <= 1e-3
                }
                _ => false,
            })
    });
    if !agrees {
        return;
    }
    if missing(qto, "Depth") {
        out.push(Proposal {
            element,
            qto_set: SLAB_SET,
            field: "Depth",
            value: last * FT,
            unit: "m",
            method: "revit2024_level_compound_floor_last_native_layer_depth",
        });
    }
    if missing(qto, "GrossVolume")
        && let Some(volume) = positive(gross_area * last * FT * FT * FT)
    {
        out.push(Proposal {
            element,
            qto_set: SLAB_SET,
            field: "GrossVolume",
            value: volume,
            unit: "m3",
            method: "revit2024_level_compound_floor_qto_area_times_last_layer_depth",
        });
    }
}

/// Native sketch polygons are chordal for arcs; accept only straight,
/// rectilinear simple loops. This measures the physical outer perimeter, not
/// the raw Revit IFC floor perimeter that some exporters write in feet.
fn rectilinear_perimeter(points: &[(f64, f64)]) -> Option<(f64, f64, usize)> {
    if !(4..=1024).contains(&points.len())
        || !points.iter().all(|(x, y)| x.is_finite() && y.is_finite())
    {
        return None;
    }
    let points = if points.first() == points.last() {
        &points[..points.len() - 1]
    } else {
        points
    };
    let n = points.len();
    let corners = super::export_content::square_corner_count(points)?;
    if corners < 4 {
        return None;
    }
    let cross = |a: (f64, f64), b: (f64, f64), c: (f64, f64)| {
        (b.0 - a.0) * (c.1 - a.1) - (b.1 - a.1) * (c.0 - a.0)
    };
    let on_segment = |a: (f64, f64), b: (f64, f64), c: (f64, f64)| {
        c.0 >= a.0.min(b.0) && c.0 <= a.0.max(b.0) && c.1 >= a.1.min(b.1) && c.1 <= a.1.max(b.1)
    };
    let mut perimeter = 0.;
    for i in 0..n {
        let (a, b) = (points[i], points[(i + 1) % n]);
        let length = (b.0 - a.0).hypot(b.1 - a.1);
        if length <= 1e-6 {
            return None;
        }
        perimeter += length;
        for j in i + 2..n {
            if i == 0 && j == n - 1 {
                continue;
            }
            let (c, d) = (points[j], points[(j + 1) % n]);
            let (u, v, w, z) = (
                cross(a, b, c),
                cross(a, b, d),
                cross(c, d, a),
                cross(c, d, b),
            );
            if ![u, v, w, z].iter().all(|v| v.is_finite())
                || (u == 0. && on_segment(a, b, c))
                || (v == 0. && on_segment(a, b, d))
                || (w == 0. && on_segment(c, d, a))
                || (z == 0. && on_segment(c, d, b))
                || ((u > 0.) != (v > 0.) && (w > 0.) != (z > 0.))
            {
                return None;
            }
        }
    }
    let area = super::from_decoded::polygon_area_sqft(points);
    (positive(area).is_some() && positive(perimeter).is_some())
        .then_some((area, perimeter, corners))
}

/// Match the native flat uncut floor sketch area/volume, a single exact
/// sketch extrusion's outline and the existing Qto area/volume. No bounding
/// box perimeter, sloped surface, internal cuts, piece or mapped estimates.
/// IFC defines this as the physical outer boundary of a prismatic slab.
/// IFC4 Qto_SlabBaseQuantities; RE-235 §5 reports Revit's feet-as-mm defect.
fn level_floor_perimeter(
    model: &IfcModel,
    element: usize,
    id: u32,
    predefined_type: Option<&str>,
    body_source: Option<&str>,
    profile_source: Option<&str>,
    extrusion: Option<&super::entities::Extrusion>,
    qto: Option<&PropertySet>,
    native: &NativeEvidence,
    out: &mut Vec<Proposal>,
) {
    if !matches!(predefined_type, Some("FLOOR" | "BASESLAB" | "LANDING"))
        || profile_source != Some(crate::element_record_plan_profiles::PLAN_PROFILE_SOURCE)
        || body_source != Some(super::export_content::RECORD_BBOX_BODY_SOURCE)
    {
        return;
    }
    let Some(body) = extrusion else {
        return;
    };
    let Some(ProfileDef::ArbitraryClosed { points }) = &body.profile_override else {
        return;
    };
    let Some((area, perimeter, corners)) = rectilinear_perimeter(points) else {
        return;
    };
    let Some(layers) = model.element_layers.get(&id).filter(|l| {
        l.stacked
            && !l.layers.is_empty()
            && l.layers
                .iter()
                .all(|layer| positive(layer.width_feet).is_some())
    }) else {
        return;
    };
    let thickness: f64 = layers.layers.iter().map(|l| l.width_feet).sum();
    if positive(thickness).is_none()
        || !body.height_feet.is_finite()
        || (body.height_feet - thickness).abs() > 1e-3
    {
        return;
    }
    let Some(alts) = native.get(&id) else {
        return;
    };
    let agrees = |a: f64, b: f64| {
        positive(a).is_some()
            && positive(b).is_some()
            && (a - b).abs() <= (1e-6 * a.min(b)).max(1e-8)
    };
    let unique_alt = |name, field, unit, expected| {
        let mut rows = alts
            .iter()
            .filter(|a| a.name == name && a.candidate_for == field && a.quantity.unit == unit);
        rows.next()
            .is_some_and(|a| agrees(a.quantity.value, expected))
            && rows.next().is_none()
    };
    if !unique_alt(
        "flat_sketch_area_less_holes",
        "GrossArea",
        "m2",
        area * FT * FT,
    ) || !unique_alt(
        "uncut_flat_sketch_net_volume",
        "NetVolume",
        "m3",
        area * thickness * FT * FT * FT,
    ) {
        return;
    }
    let held = |field| {
        let mut rows = qto?.properties.iter().filter(|p| p.name == field);
        let p = rows.next()?;
        rows.next().is_none().then_some(&p.value)
    };
    if !matches!(held("GrossArea"),Some(PropertyValue::AreaSquareFeet(v)) if agrees(*v,area))
        || !matches!(held("NetVolume"),Some(PropertyValue::VolumeCubicFeet(v)) if agrees(*v,area*thickness))
    {
        return;
    }
    if missing(qto, "Perimeter") {
        out.push(Proposal {
            element,
            qto_set: SLAB_SET,
            field: "Perimeter",
            value: perimeter * FT,
            unit: "m",
            method: "native_level_uncut_floor_outer_perimeter",
        });
    }
    // A true square has an orientation-independent side length; do not assign
    // an arbitrary native sketch axis as the reference's Length or Width.
    // For a non-square rectangle the reference's local X axis can be either
    // edge; for nonrectangular outlines the dimension is not defined.
    if layers.layers.len() == 1
        && corners == 4
        && (area - (perimeter / 4.).powi(2)).abs() <= 1e-12 * area
        && missing(qto, "Length")
    {
        out.push(Proposal {
            element,
            qto_set: SLAB_SET,
            field: "Length",
            value: (perimeter / 4.) * FT,
            unit: "m",
            method: "native_level_uncut_square_floor_side_length",
        });
    }
}

/// The exact native sketch line/arc lengths, not its chord approximation.
/// A single level prism with the same chord polygon and held dimensions/area
/// corroborates that the native curve loop is the body's own outer boundary.
fn level_curved_slab_perimeter(
    rf: &crate::RevitFile,
    model: &IfcModel,
    element: usize,
    id: u32,
    predefined_type: Option<&str>,
    body_source: Option<&str>,
    profile_source: Option<&str>,
    extrusion: Option<&super::entities::Extrusion>,
    qto: Option<&PropertySet>,
    native: &NativeEvidence,
    out: &mut Vec<Proposal>,
) {
    if !missing(qto, "Perimeter")
        || !matches!(
            predefined_type,
            Some("ROOF" | "FLOOR" | "BASESLAB" | "LANDING")
        )
        || profile_source != Some(crate::element_record_plan_profiles::PLAN_PROFILE_SOURCE)
        || body_source != Some(super::export_content::RECORD_BBOX_BODY_SOURCE)
    {
        return;
    }
    let Some([perimeter, area, chord_perimeter]) = rf.curved_sketch_measure(id) else {
        return;
    };
    let Some(body) = extrusion else { return };
    let Some(ProfileDef::ArbitraryClosed { points }) = &body.profile_override else {
        return;
    };
    if !(3..=2048).contains(&points.len()) {
        return;
    }
    let body_area = super::from_decoded::polygon_area_sqft(points);
    let body_chords = points
        .iter()
        .enumerate()
        .map(|(i, (x, y))| {
            let (u, v) = points[(i + 1) % points.len()];
            (x - u).hypot(y - v)
        })
        .sum::<f64>();
    let agrees = |a: f64, b: f64| {
        positive(a).is_some()
            && positive(b).is_some()
            && (a - b).abs() <= (1e-6 * a.min(b)).max(1e-8)
    };
    if !agrees(area, body_area)
        || !agrees(chord_perimeter, body_chords)
        || perimeter < body_chords - 1e-6
    {
        return;
    }
    let Some(layers) = model.element_layers.get(&id).filter(|l| {
        l.stacked
            && !l.layers.is_empty()
            && l.layers
                .iter()
                .all(|layer| positive(layer.width_feet).is_some())
    }) else {
        return;
    };
    let thickness: f64 = layers.layers.iter().map(|l| l.width_feet).sum();
    if positive(thickness).is_none()
        || !body.height_feet.is_finite()
        || (body.height_feet - thickness).abs() > 1e-3
    {
        return;
    }
    let held = |field: &str| {
        let mut rows = qto?.properties.iter().filter(|p| p.name == field);
        let p = rows.next()?;
        rows.next().is_none().then_some(&p.value)
    };
    if !matches!(held("GrossArea"),Some(PropertyValue::AreaSquareFeet(v)) if agrees(*v,area)) {
        return;
    }
    if predefined_type == Some("ROOF") {
        // A flat roof has full-layer depth/gross volume in the established
        // default path (RE-298). Slope/shape-edited bodies fail the gate.
        if !matches!(held("Depth"),Some(PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v)) if agrees(*v,thickness))
            || !matches!(held("GrossVolume"),Some(PropertyValue::VolumeCubicFeet(v)) if agrees(*v,area*thickness))
        {
            return;
        }
    } else {
        let Some(alts) = native.get(&id) else { return };
        let unique_alt = |name, field, unit, expected| {
            let mut rows = alts
                .iter()
                .filter(|a| a.name == name && a.candidate_for == field && a.quantity.unit == unit);
            rows.next()
                .is_some_and(|a| agrees(a.quantity.value, expected))
                && rows.next().is_none()
        };
        if !unique_alt(
            "flat_sketch_area_less_holes",
            "GrossArea",
            "m2",
            area * FT * FT,
        ) || !unique_alt(
            "uncut_flat_sketch_net_volume",
            "NetVolume",
            "m3",
            area * thickness * FT * FT * FT,
        ) {
            return;
        }
    }
    if !matches!(held("NetVolume"),Some(PropertyValue::VolumeCubicFeet(v)) if agrees(*v,area*thickness))
    {
        return;
    }
    out.push(Proposal {
        element,
        qto_set: SLAB_SET,
        field: "Perimeter",
        value: perimeter * FT,
        unit: "m",
        method: "native_level_sketch_exact_line_arc_outer_perimeter",
    });
}

/// The native footprint sketch can survive in the reader even where a roof's
/// displayed body is replaced by saved graphics (RE-96, #824). Only the exact
/// analytic sketch perimeter is recovered; a separately closed, connected,
/// constant-depth two-cap mesh checks the outline, layer depth and volume.
fn level_curved_saved_roof_perimeter(
    rf: &crate::RevitFile,
    model: &IfcModel,
    element: usize,
    id: u32,
    predefined_type: Option<&str>,
    source: Option<&str>,
    class: Option<&str>,
    shape: Option<&SolidShape>,
    qto: Option<&PropertySet>,
    out: &mut Vec<Proposal>,
) {
    if predefined_type != Some("ROOF")
        || class != Some("ProfileRoof")
        || source != Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
        || !missing(qto, "Perimeter")
    {
        return;
    }
    let Some([exact, sketch_area, sketch_chords]) = rf.curved_sketch_measure(id) else {
        return;
    };
    let Some(SolidShape::TriangulatedFaceSet {
        vertices_feet,
        triangles,
    }) = shape
    else {
        return;
    };
    let Some([area, depth, perimeter, volume]) =
        super::mesh_volume::native_level_prism_witness(vertices_feet, triangles)
    else {
        return;
    };
    let agrees = |a: f64, b: f64| {
        positive(a).is_some() && positive(b).is_some() && (a - b).abs() <= 0.001 * a.min(b)
    };
    if !agrees(area, sketch_area) || !agrees(perimeter, sketch_chords) || !agrees(perimeter, exact)
    {
        return;
    }
    let Some(layers) = model.element_layers.get(&id).filter(|l| {
        l.stacked
            && !l.layers.is_empty()
            && l.layers
                .iter()
                .all(|layer| positive(layer.width_feet).is_some())
    }) else {
        return;
    };
    let thickness: f64 = layers.layers.iter().map(|l| l.width_feet).sum();
    if !agrees(depth, thickness) {
        return;
    }
    let held = |field: &str| {
        let mut rows = qto?.properties.iter().filter(|p| p.name == field);
        let p = rows.next()?;
        rows.next().is_none().then_some(&p.value)
    };
    if !matches!(held("GrossArea"),Some(PropertyValue::AreaSquareFeet(v)) if agrees(*v,area))
        || !matches!(held("Depth"),Some(PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v)) if agrees(*v,depth))
        || !matches!(held("GrossVolume"),Some(PropertyValue::VolumeCubicFeet(v)) if agrees(*v,volume))
        || !matches!(held("NetVolume"),Some(PropertyValue::VolumeCubicFeet(v)) if agrees(*v,volume))
    {
        return;
    }
    out.push(Proposal {
        element,
        qto_set: SLAB_SET,
        field: "Perimeter",
        value: exact * FT,
        unit: "m",
        method: "native_level_sketch_exact_line_arc_outer_perimeter",
    });
}

/// An existing flat plan and its explicit openings have all passed the
/// cut-floor checks below, but its standard NetVolume is absent. The sketch
/// and layers are not sufficient evidence that no additional join cuts it.
/// Require an independent, complete native saved-graphics boundary too.
struct CutFloorPending {
    element: usize,
    rings: Vec<Vec<(f64, f64)>>,
    net_area: f64,
    perimeter: f64,
    thickness: f64,
    extra: Vec<Proposal>,
    origin: [f64; 3],
    turn: f64,
}

// Revit's saved mesh has geometric noise at a much smaller scale than a
// quantity comparison's tolerance. Do not let a missing cut such as a recess
// pass merely because its volume is small relative to a large plate.
const CUT_EDGE_TOL: f64 = 2e-4;
fn cut_measure_agrees(a: f64, b: f64) -> bool {
    positive(a).is_some() && positive(b).is_some() && (a - b).abs() <= 1e-4 * a.min(b)
}

/// Independently establish the actual native mesh of one through-hole
/// prism. Each non-cap triangle must lie on one exact sketch edge and the
/// combined triangle area on that edge must equal its full-depth face.
/// The two horizontal caps and the closed, connected solid volume must
/// also corroborate the plan. A recess, sloping cut, bevel, partial or
/// unrelated body cannot satisfy all these independent checks.
fn cut_floor_mesh_agrees(
    vertices: &[[f64; 3]],
    triangles: &[super::entities::BrepTriangle],
    rings: &[Vec<(f64, f64)>],
    net_area: f64,
    bottom: f64,
    thickness: f64,
) -> Option<f64> {
    use crate::vector_math::{cross, dot, sub};
    if positive(net_area).is_none()
        || positive(thickness).is_none()
        || !bottom.is_finite()
        || thickness <= 2. * CUT_EDGE_TOL
        || vertices.is_empty()
        || vertices.len() > 100_000
        || triangles.len() > 200_000
        || vertices
            .iter()
            .flatten()
            .any(|v| !v.is_finite() || v.abs() > 1e7)
    {
        return None;
    }
    let top = bottom + thickness;
    // Each ring was already proved simple with the holes strictly interior,
    // disjoint, and matched one-to-one with explicit full-depth openings.
    let edges: Vec<_> = rings
        .iter()
        .flat_map(|ring| {
            let points = if ring.first() == ring.last() {
                &ring[..ring.len().saturating_sub(1)]
            } else {
                ring.as_slice()
            };
            points.iter().copied().enumerate().map(move |(i, a)| {
                let b = points[(i + 1) % points.len()];
                (a, b, (b.0 - a.0).hypot(b.1 - a.1))
            })
        })
        .collect();
    if !(8..=2048).contains(&edges.len())
        || edges
            .iter()
            .any(|(_, _, len)| !len.is_finite() || *len <= 2. * CUT_EDGE_TOL)
    {
        return None;
    }
    let on_edge = |p: [f64; 3], a: (f64, f64), b: (f64, f64), len: f64| {
        let x = p[0] - a.0;
        let y = p[1] - a.1;
        let u = (b.0 - a.0) / len;
        let v = (b.1 - a.1) / len;
        let along = x * u + y * v;
        (x * v - y * u).abs() <= CUT_EDGE_TOL
            && along >= -CUT_EDGE_TOL
            && along <= len + CUT_EDGE_TOL
    };
    let mut caps = [0.; 2];
    let mut sides = vec![0.; edges.len()];
    for &super::entities::BrepTriangle(a, b, c) in triangles {
        let points = [
            *vertices.get(a as usize)?,
            *vertices.get(b as usize)?,
            *vertices.get(c as usize)?,
        ];
        if points
            .iter()
            .any(|p| p[2] < bottom - CUT_EDGE_TOL || p[2] > top + CUT_EDGE_TOL)
        {
            return None;
        }
        let n = cross(sub(points[1], points[0]), sub(points[2], points[0]));
        let area = dot(n, n).sqrt() * 0.5;
        if !area.is_finite() {
            return None;
        }
        if area < 1e-12 {
            // Native tessellation can repeat a vertex at a region seam.
            continue;
        }
        let cap = [bottom, top]
            .into_iter()
            .position(|z| points.iter().all(|p| (p[2] - z).abs() <= CUT_EDGE_TOL));
        if let Some(cap) = cap {
            caps[cap] += area;
        } else {
            let mut matching = edges
                .iter()
                .enumerate()
                .filter(|(_, (a, b, len))| points.iter().all(|&p| on_edge(p, *a, *b, *len)));
            let (i, _) = matching.next()?;
            if matching.next().is_some() {
                return None;
            }
            sides[i] += area;
        }
    }
    if caps.iter().any(|&area| !cut_measure_agrees(area, net_area))
        || sides
            .iter()
            .zip(&edges)
            .any(|(&area, (_, _, len))| !cut_measure_agrees(area, len * thickness))
    {
        return None;
    }
    let (_, volume) = super::mesh_volume::closed_connected_mesh_surface(vertices, triangles)?;
    cut_measure_agrees(volume, net_area * thickness).then_some(volume)
}

/// Native display primitives must be the slab's own full surfaces. The
/// measured 2024 case is a single shell of the entire compound stack. Do
/// not treat separately meshed layers, touching solids or material names
/// as a proof of one complete solid.
fn cut_floor_saved_volume(
    pending: &CutFloorPending,
    meshes: &crate::native_saved_mesh::GraphicsMeshes,
) -> Option<f64> {
    use super::entities::BrepTriangle;
    if meshes.primitives.is_empty()
        || meshes.has_collapsed_ruled_profile
        || !matches!(meshes.unbounded_faces, 0 | 3)
        || meshes.quantity_auxiliary_faces != meshes.unbounded_faces
        || meshes.empty_trim_faces != 0
        || meshes.excluded_rendered_assets != 0
        || !meshes.diagnostics.is_empty()
        || meshes
            .primitives
            .iter()
            .any(|p| p.source_owner_id.is_some() || p.hidden || p.filtered)
        || !super::mesh_volume::all_faces_flat(&meshes.primitives)
    {
        return None;
    }
    let (sin, cos) = (-pending.turn).sin_cos();
    let mut vertices = Vec::new();
    let mut triangles = Vec::new();
    for p in &meshes.primitives {
        if vertices.len() + p.vertices.len() > 100_000
            || triangles.len() + p.triangles.len() > 200_000
            || p.triangles
                .iter()
                .flatten()
                .any(|&i| i as usize >= p.vertices.len())
        {
            return None;
        }
        let base = vertices.len() as u32;
        vertices.extend(p.vertices.iter().map(|v| {
            let (x, y) = (v[0] - pending.origin[0], v[1] - pending.origin[1]);
            [
                x * cos - y * sin,
                x * sin + y * cos,
                v[2] - pending.origin[2],
            ]
        }));
        triangles.extend(
            p.triangles
                .iter()
                .map(|t| BrepTriangle(base + t[0], base + t[1], base + t[2])),
        );
    }
    cut_floor_mesh_agrees(
        &vertices,
        &triangles,
        &pending.rings,
        pending.net_area,
        0.,
        pending.thickness,
    )
}

/// Read only the few unresolved, otherwise-proved candidates. This does
/// not change emitted geometry, default source markers or saved-mesh
/// diagnostics; if the native scene cannot be read, keep the omission.
fn prove_pending_cut_floors(
    rf: &mut crate::RevitFile,
    mut pending: BTreeMap<u32, CutFloorPending>,
    out: &mut Vec<Proposal>,
) {
    // A very large exceptional cohort is not measured by this narrow rule.
    let categories = rf.walked_builtin_categories();
    pending.retain(|id, _| {
        categories.get(id).copied().flatten() == Some(crate::partition_element_records::OST_FLOORS)
    });
    if pending.is_empty() || pending.len() > 64 {
        return;
    }
    let options = crate::native_document::Options {
        selected_ids: pending.keys().map(|&id| u64::from(id)).collect(),
        max_graph_values: crate::native_saved_scene::GRAPH_VALUES,
        max_graph_objects: 1_000_000,
        ..Default::default()
    };
    let mut seen = BTreeSet::new();
    let mut volumes = BTreeMap::new();
    let result = crate::native_saved_scene::extract_in_batches_with_recovery(
        rf,
        &options,
        3,
        &crate::control::WalkerControl::default(),
        None,
        crate::native_saved_scene::BatchPass {
            quantity_auxiliary: Some((
                2024, crate::research::native_quantity_auxiliary_faces::AuxiliaryKind::CompoundFloorSupport,
            )),
            ..Default::default()
        },
        |e| {
            let Ok(id) = u32::try_from(e.identity.element_id) else {
                return Ok(());
            };
            if !seen.insert(id) {
                volumes.remove(&id);
                return Ok(());
            }
            if let Some(proof) = pending.get(&id) {
                let volume = cut_floor_saved_volume(proof, &e.meshes);
                if let Some(volume) = volume {
                    volumes.insert(id, volume);
                }
            }
            Ok(())
        },
    );
    if result.is_err() {
        return;
    }
    for (id, volume) in volumes {
        let Some(proof) = pending.remove(&id) else {
            continue;
        };
        out.push(Proposal {
            element: proof.element,
            qto_set: SLAB_SET,
            field: "NetVolume",
            value: volume * FT * FT * FT,
            unit: "m3",
            method: "native_level_cut_floor_closed_saved_prism_net_volume",
        });
        out.push(Proposal {
            element: proof.element,
            qto_set: SLAB_SET,
            field: "Perimeter",
            value: proof.perimeter * FT,
            unit: "m",
            method: "native_level_sketch_inner_voids_outer_perimeter",
        });
        // Existing 2024 Width (total thickness), Depth (last layer)
        // and GrossVolume (held area times last layer) semantics now
        // have a proved direct level cut-floor body as well.
        out.extend(proof.extra);
    }
}

/// Prove a flat sketch's outer boundary remains uncut: its explicit voids
/// match the same interior loops exactly, none reaches the outer boundary,
/// and the held area and volume corroborate the prismatic net geometry.
fn level_cut_floor_outer_perimeter(
    model: &IfcModel,
    element: usize,
    id: u32,
    predefined_type: Option<&str>,
    source: Option<&str>,
    profile: Option<&str>,
    body: Option<&super::entities::Extrusion>,
    qto: Option<&PropertySet>,
    native: &NativeEvidence,
    out: &mut Vec<Proposal>,
    pending: &mut BTreeMap<u32, CutFloorPending>,
) {
    if !missing(qto, "Perimeter")
        || !matches!(predefined_type, Some("FLOOR" | "BASESLAB" | "LANDING"))
        || source != Some(super::export_content::RECORD_BBOX_BODY_SOURCE)
        || profile != Some(crate::element_record_plan_profiles::PLAN_PROFILE_SOURCE)
    {
        return;
    }
    let Some(body) = body else { return };
    let Some(ProfileDef::ArbitraryWithVoids { points, voids }) = &body.profile_override else {
        return;
    };
    if voids.is_empty() || voids.len() > 64 {
        return;
    }
    let Some((outer_area, perimeter, _)) = rectilinear_perimeter(points) else {
        return;
    };
    let mut net_area = outer_area;
    // Reject touching or crossing boundaries, including disjoint parallel
    // collinear lines correctly distinguished by the segment bounds.
    let meet = |a: &[(f64, f64)], b: &[(f64, f64)]| {
        let cross = |p: (f64, f64), q: (f64, f64), r: (f64, f64)| {
            (q.0 - p.0) * (r.1 - p.1) - (q.1 - p.1) * (r.0 - p.0)
        };
        let on = |p: (f64, f64), q: (f64, f64), r: (f64, f64)| {
            r.0 >= p.0.min(q.0) && r.0 <= p.0.max(q.0) && r.1 >= p.1.min(q.1) && r.1 <= p.1.max(q.1)
        };
        a.iter().enumerate().any(|(i, &p)| {
            let q = a[(i + 1) % a.len()];
            b.iter().enumerate().any(|(j, &r)| {
                let t = b[(j + 1) % b.len()];
                let (u, v, w, z) = (
                    cross(p, q, r),
                    cross(p, q, t),
                    cross(r, t, p),
                    cross(r, t, q),
                );
                (u == 0. && on(p, q, r))
                    || (v == 0. && on(p, q, t))
                    || (w == 0. && on(r, t, p))
                    || (z == 0. && on(r, t, q))
                    || ((u > 0.) != (v > 0.) && (w > 0.) != (z > 0.))
            })
        })
    };
    let inside = |ring: &[(f64, f64)], p: (f64, f64)| {
        let mut yes = false;
        for (i, &a) in ring.iter().enumerate() {
            let b = ring[(i + 1) % ring.len()];
            if (a.1 > p.1) != (b.1 > p.1) && p.0 < (b.0 - a.0) * (p.1 - a.1) / (b.1 - a.1) + a.0 {
                yes = !yes;
            }
        }
        yes
    };
    for (i, hole) in voids.iter().enumerate() {
        let Some((area, _, _)) = rectilinear_perimeter(hole) else {
            return;
        };
        if meet(points, hole)
            || !hole.iter().all(|&p| inside(points, p))
            || voids[..i]
                .iter()
                .any(|other| meet(hole, other) || inside(hole, other[0]) || inside(other, hole[0]))
        {
            return;
        }
        net_area -= area;
    }
    if positive(net_area).is_none() {
        return;
    }
    let Some(layers) = model.element_layers.get(&id).filter(|l| {
        l.stacked
            && !l.layers.is_empty()
            && l.layers
                .iter()
                .all(|layer| positive(layer.width_feet).is_some())
    }) else {
        return;
    };
    let thick: f64 = layers.layers.iter().map(|l| l.width_feet).sum();
    if positive(thick).is_none()
        || !body.height_feet.is_finite()
        || (body.height_feet - thick).abs() > 1e-3
    {
        return;
    }
    let agrees = |a: f64, b: f64| {
        positive(a).is_some()
            && positive(b).is_some()
            && (a - b).abs() <= (1e-6 * a.min(b)).max(1e-8)
    };
    let similar_loop = |a: &[(f64, f64)], b: &[(f64, f64)]| {
        if a.len() != b.len() || a.is_empty() {
            return false;
        }
        (0..a.len()).any(|start| {
            [false, true].into_iter().any(|reverse| {
                a.iter().enumerate().all(|(i, p)| {
                    let q = b[(start + if reverse { a.len() - i } else { i }) % a.len()];
                    (p.0 - q.0).hypot(p.1 - q.1) <= 1e-5
                })
            })
        })
    };
    let mut used = BTreeSet::new();
    for e in &model.entities {
        match e {
            IfcEntity::VoidOpening {
                host,
                outline_feet,
                depth_feet,
                ..
            } if *host == element => {
                if !agrees(*depth_feet, thick) {
                    return;
                }
                let found: Vec<_> = voids
                    .iter()
                    .enumerate()
                    .filter(|(_, ring)| similar_loop(ring, outline_feet))
                    .map(|(i, _)| i)
                    .collect();
                let [i] = found.as_slice() else { return };
                if !used.insert(*i) {
                    return;
                }
            }
            IfcEntity::HostedCutOpening { host, .. }
            | IfcEntity::WallProfileOpening { host, .. }
            | IfcEntity::WallCutOpening { host, .. }
                if *host == element =>
            {
                return;
            }
            IfcEntity::BuildingElement {
                host_element_index: Some(host),
                ..
            } if *host == element => return,
            _ => {}
        }
    }
    if used.len() != voids.len() {
        return;
    }
    let alts = native.get(&id);
    let mut measured_area = alts.into_iter().flatten().filter(|a| {
        a.name == "flat_sketch_area_less_holes"
            && a.candidate_for == "GrossArea"
            && a.quantity.unit == "m2"
    });
    let legacy_area_verified = measured_area
        .next()
        .is_some_and(|a| agrees(a.quantity.value, net_area * FT * FT))
        && measured_area.next().is_none();
    // The old perimeter route still requires the unique measured alternate.
    // A new missing-volume route can instead prove the exact native retained
    // sketch against its own complete saved shell. A contradictory alternate
    // (including wrong field/unit or duplicate) still fails closed.
    let mut witnessed = alts
        .into_iter()
        .flatten()
        .filter(|a| a.name == "flat_sketch_area_less_holes");
    let compatible_area = witnessed.next().is_none_or(|a| {
        a.candidate_for == "GrossArea"
            && a.quantity.unit == "m2"
            && a.quantity.source == "decoded_flat_floor_sketch"
            && agrees(a.quantity.value, net_area * FT * FT)
    }) && witnessed.next().is_none();
    let held = |field: &str| {
        let mut rows = qto?.properties.iter().filter(|p| p.name == field);
        let p = rows.next()?;
        rows.next().is_none().then_some(&p.value)
    };
    if !matches!(held("GrossArea"),Some(PropertyValue::AreaSquareFeet(v)) if agrees(*v,net_area)) {
        return;
    }
    if !matches!(held("NetVolume"),Some(PropertyValue::VolumeCubicFeet(v)) if agrees(*v,net_area*thick))
    {
        // Unlike a contradictory pre-existing value, an
        // absent one may be proved from the actual saved solid. Restrict to
        // genuinely compound Floor records, with one unique native area
        // witness and no shape edit, not a LANDING or roof subtype.
        if missing(qto, "NetVolume")
            && matches!(predefined_type, Some("FLOOR" | "BASESLAB"))
            && (2..=16).contains(&layers.layers.len())
            && agrees(body.height_feet, thick)
            && compatible_area
            && let Some(IfcEntity::BuildingElement {
                property_set,
                location_feet: Some(origin),
                rotation_radians,
                ..
            }) = model.entities.get(element)
            && source_property(property_set.as_ref(), "RevitClass") == Some("Floor")
            && property_set.as_ref().is_some_and(|set| {
                let unique = |name| set.properties.iter().filter(|p| p.name == name).count() == 1;
                [
                    "RevitClass",
                    "BodySource",
                    "ProfileSource",
                    "ProfileResolved",
                ]
                .into_iter()
                .all(unique)
                    && set.properties.iter().any(|p| {
                        p.name == "ProfileResolved"
                            && matches!(p.value, PropertyValue::Boolean(true))
                    })
                    && !set
                        .properties
                        .iter()
                        .any(|p| p.name == super::export_content::SLAB_SHAPE_REFUSAL_PROPERTY)
            })
            && origin.iter().all(|v| v.is_finite())
            && rotation_radians.is_none_or(f64::is_finite)
        {
            let mut rings = vec![points.clone()];
            rings.extend_from_slice(voids);
            let mut extra = Vec::new();
            compound_floor(
                model,
                element,
                id,
                predefined_type,
                source,
                profile,
                Some(body),
                qto,
                &mut extra,
            );
            pending.insert(
                id,
                CutFloorPending {
                    element,
                    rings,
                    net_area,
                    perimeter,
                    thickness: thick,
                    extra,
                    origin: *origin,
                    turn: rotation_radians.unwrap_or(0.),
                },
            );
        }
        return;
    }
    if !legacy_area_verified {
        return;
    }
    out.push(Proposal {
        element,
        qto_set: SLAB_SET,
        field: "Perimeter",
        value: perimeter * FT,
        unit: "m",
        method: "native_level_sketch_inner_voids_outer_perimeter",
    });
}

/// Native landing outline and geometry provide these measurements only when
/// the source is a vertical, unvoided constant-depth extrusion/closed prism.
/// Never use a box as a fallback: the saved native mesh's entire surface,
/// cap areas and closed volume must prove that it is exactly this box.
#[derive(Clone, Copy, Debug)]
struct LandingPrism {
    area: f64,
    depth: f64,
    perimeter: f64,
    volume: f64,
}

fn rectilinear_tread(
    points: &[(f64, f64)],
    segments: &[super::entities::CurveSegment],
    depth: f64,
) -> Option<LandingPrism> {
    use super::entities::CurveSegment;
    positive(depth)?;
    if !(4..=1024).contains(&segments.len()) {
        return None;
    }
    let mut ring = Vec::with_capacity(segments.len());
    let first = match segments[0] {
        CurveSegment::Line([a, _]) => a,
        _ => return None,
    };
    let mut tail = first;
    for segment in segments {
        let CurveSegment::Line([a, b]) = *segment else {
            return None;
        };
        if a != tail {
            return None;
        }
        ring.push(*points.get(a)?);
        points.get(b)?;
        tail = b;
    }
    if tail != first {
        return None;
    }
    let (area, perimeter, _) = rectilinear_perimeter(&ring)?;
    let volume = positive(area * depth)?;
    let curve = IndexedCurve {
        points: points.to_vec(),
        segments: segments.to_vec(),
    };
    let (a, p) = super::export_content::curve_area_length(&curve)?;
    if (area - a.abs()).abs() > 1e-6 * area || (perimeter - p).abs() > 1e-6 * perimeter {
        return None;
    }
    Some(LandingPrism {
        area,
        depth,
        perimeter,
        volume,
    })
}

/// Accept a simple closed, one-arc native tread profile. Explicit indexed
/// segments establish the same vertical solid whose depth is measured by the
/// extrusion, rather than a chord approximation or inferred bounding box.
/// Reject all non-adjacent line contacts, any line/arc intersection except
/// the shared endpoints, retraces, and numerically ambiguous curves.
fn curved_tread(
    points: &[(f64, f64)],
    segments: &[super::entities::CurveSegment],
    depth: f64,
) -> Option<LandingPrism> {
    use super::entities::CurveSegment;
    use std::f64::consts::TAU;
    positive(depth)?;
    if !(3..=1024).contains(&segments.len())
        || points.len() != segments.len() + 1
        || !points.iter().all(|(x, y)| x.is_finite() && y.is_finite())
    {
        return None;
    }
    let ends = |segment: &CurveSegment| match *segment {
        CurveSegment::Line([a, b]) | CurveSegment::Arc([a, _, b]) => (a, b),
    };
    let arcs: Vec<_> = segments
        .iter()
        .enumerate()
        .filter_map(|(i, s)| match *s {
            CurveSegment::Arc(indices) => Some((i, indices)),
            _ => None,
        })
        .collect();
    let [(arc_index, [a, m, b])] = arcs.as_slice() else {
        return None;
    };
    let n = segments.len();
    let first = ends(&segments[0]).0;
    let mut visited = BTreeSet::new();
    let mut tail = first;
    for segment in segments {
        let (start, end) = ends(segment);
        if start != tail || !visited.insert(start) || start == end {
            return None;
        }
        points.get(start)?;
        points.get(end)?;
        tail = end;
    }
    if tail != first || visited.contains(m) || points.get(*m).is_none() {
        return None;
    }
    let sub = |p: (f64, f64), q: (f64, f64)| (p.0 - q.0, p.1 - q.1);
    let dot = |p: (f64, f64), q: (f64, f64)| p.0 * q.0 + p.1 * q.1;
    let cross = |p: (f64, f64), q: (f64, f64)| p.0 * q.1 - p.1 * q.0;
    let norm = |p: (f64, f64)| p.0.hypot(p.1);

    // Translate and normalize for orientation and circle-intersection tests.
    // Limit near-zero edges and near-collinear arcs relative to this profile.
    let origin = *points.get(*a)?;
    let local: Vec<_> = points.iter().map(|p| sub(*p, origin)).collect();
    let scale = positive(local.iter().copied().map(norm).fold(0.0, f64::max))?;
    let local: Vec<_> = local.iter().map(|(x, y)| (x / scale, y / scale)).collect();
    const EPS: f64 = 1e-9;
    for i in 0..local.len() {
        for j in 0..i {
            if norm(sub(local[i], local[j])) <= EPS {
                return None;
            }
        }
    }
    let (p, q) = (local[*m], local[*b]);
    let denom = 2. * cross(p, q);
    if denom.abs() <= 1e-6 {
        return None;
    }
    let centre = (
        (dot(p, p) * q.1 - dot(q, q) * p.1) / denom,
        (p.0 * dot(q, q) - q.0 * dot(p, p)) / denom,
    );
    let radius = positive(norm(centre))?;
    if radius > 100. {
        return None;
    }
    let angle = |v: (f64, f64)| (v.1 - centre.1).atan2(v.0 - centre.0);
    let theta = angle(local[*a]);
    let end = (angle(q) - theta).rem_euclid(TAU);
    let mid = (angle(p) - theta).rem_euclid(TAU);
    let sweep = if mid < end { end } else { end - TAU };
    if sweep.abs() <= EPS || sweep.abs() >= TAU - EPS {
        return None;
    }
    let on_arc = |v: (f64, f64)| {
        let t = ((angle(v) - theta) * sweep.signum()).rem_euclid(TAU);
        t <= sweep.abs() + EPS || t >= TAU - EPS
    };

    // A shared vertex is admissible only between consecutive segments.
    // Other line intersections (including collinear overlap/touch) fail.
    let separated = |p, q, r, s| {
        let v = sub(q, p);
        let (l, h) = (cross(v, sub(r, p)) / norm(v), cross(v, sub(s, p)) / norm(v));
        l > EPS && h > EPS || l < -EPS && h < -EPS
    };
    for i in 0..n {
        let CurveSegment::Line([u, v]) = segments[i] else {
            continue;
        };
        let (p0, p1) = (local[u], local[v]);
        let d = sub(p1, p0);
        let len = norm(d);
        let dir = (d.0 / len, d.1 / len);

        // Intersect the infinite line with the actual circle, then test
        // both roots against the finite segment and directed arc sweep.
        let relative = sub(centre, p0);
        let projected = dot(relative, dir);
        let perpendicular = cross(dir, relative).abs();
        let discriminant = radius * radius - perpendicular * perpendicular;
        let preceding = (i + 1) % n == *arc_index && v == *a;
        let following = (*arc_index + 1) % n == i && u == *b;
        if discriminant >= -EPS {
            let offset = discriminant.max(0.).sqrt();
            // For adjacent lines the common endpoint is a known root.
            // Using the sum of the roots avoids cancellation near tangency.
            let roots = if preceding {
                [len, 2. * projected - len]
            } else if following {
                [0., 2. * projected]
            } else {
                [projected - offset, projected + offset]
            };
            for distance in roots {
                if distance < -EPS || distance > len + EPS {
                    continue;
                }
                let hit = (p0.0 + distance * dir.0, p0.1 + distance * dir.1);
                if !on_arc(hit) {
                    continue;
                }
                if !(preceding && norm(sub(hit, local[*a])) <= EPS
                    || following && norm(sub(hit, local[*b])) <= EPS)
                {
                    return None;
                }
            }
        }
        for j in i + 1..n {
            let CurveSegment::Line([x, y]) = segments[j] else {
                continue;
            };
            let (q0, q1) = (local[x], local[y]);
            let e = sub(q1, q0);
            if j == i + 1 || (i == 0 && j == n - 1) {
                if cross(d, e).abs() <= EPS * len * norm(e) && dot(d, e) < 0. {
                    return None;
                }
                continue;
            }
            // Bounding intervals and signed distances establish a
            // separation. Ambiguous near contacts are refused.
            let boxes_disjoint = p0.0.max(p1.0) + EPS < q0.0.min(q1.0)
                || q0.0.max(q1.0) + EPS < p0.0.min(p1.0)
                || p0.1.max(p1.1) + EPS < q0.1.min(q1.1)
                || q0.1.max(q1.1) + EPS < p0.1.min(p1.1);
            if !boxes_disjoint && !separated(p0, p1, q0, q1) && !separated(q0, q1, p0, p1) {
                return None;
            }
        }
    }

    // Green's theorem on normalized native coordinates counts the arc as
    // an analytic arc; scale back to stored feet before calculating volume.
    let curve = IndexedCurve {
        points: local,
        segments: segments.to_vec(),
    };
    let (area, perimeter) = super::export_content::curve_area_length(&curve)?;
    let area = positive(area.abs() * scale * scale)?;
    let perimeter = positive(perimeter * scale)?;
    let volume = positive(area * depth)?;
    Some(LandingPrism {
        area,
        depth,
        perimeter,
        volume,
    })
}

fn exact_saved_landing_box(
    vertices: &[[f64; 3]],
    triangles: &[super::entities::BrepTriangle],
) -> Option<LandingPrism> {
    if !(8..=2048).contains(&vertices.len()) || !(12..=4096).contains(&triangles.len()) {
        return None;
    }
    let mut lo = [f64::INFINITY; 3];
    let mut hi = [f64::NEG_INFINITY; 3];
    for p in vertices {
        if !p.iter().all(|v| v.is_finite()) {
            return None;
        }
        for k in 0..3 {
            lo[k] = lo[k].min(p[k]);
            hi[k] = hi[k].max(p[k]);
        }
    }
    let [dx, dy, dz] = std::array::from_fn(|k| hi[k] - lo[k]);
    if [dx, dy, dz].iter().any(|v| !v.is_finite() || *v <= 1e-3) || dz >= dx.min(dy) {
        return None;
    }
    // Face plane membership: every triangle must lie on an actual face of
    // this box. No chamfer, taper, internal cut, recess or sloped soffit.
    let near = |a: f64, b: f64| (a - b).abs() <= 1e-5;
    for &super::entities::BrepTriangle(a, b, c) in triangles {
        let ps = [
            vertices.get(a as usize)?,
            vertices.get(b as usize)?,
            vertices.get(c as usize)?,
        ];
        if !(0..3).any(|k| {
            [lo[k], hi[k]]
                .iter()
                .any(|v| ps.iter().all(|p| near(p[k], *v)))
        }) {
            return None;
        }
    }
    let volume = super::mesh_volume::closed_mesh_volume(vertices, triangles)?;
    let area = dx * dy;
    let perimeter = 2. * (dx + dy);
    let same = |a: f64, b: f64| {
        positive(a).is_some() && positive(b).is_some() && (a - b).abs() <= 1e-4 * a.min(b)
    };
    // Require a single closed connected prism, two equal caps, full body
    // volume and all lateral area; topology guard lives in the shared helper.
    let section = super::mesh_volume::native_prism_section_area(vertices, triangles, [0., 0., 1.])?;
    let prism = super::mesh_volume::prism_along(vertices, triangles, [0., 0., 1.])?;
    if !prism
        .ends
        .iter()
        .all(|e| e.square && same(e.projected_area, area))
        || !same(section, area)
        || !same(prism.extent, dz)
        || !same(prism.lateral, perimeter * dz)
        || !same(volume, area * dz)
    {
        return None;
    }
    Some(LandingPrism {
        area,
        depth: dz,
        perimeter,
        volume,
    })
}

fn landing_dimensions(
    element: usize,
    predefined_type: Option<&str>,
    source: Option<&str>,
    solid_shape: Option<&SolidShape>,
    qto: Option<&PropertySet>,
    out: &mut Vec<Proposal>,
) {
    if predefined_type != Some("LANDING") {
        return;
    }
    let (prism, methods) = match (source, solid_shape) {
        (
            Some(super::export_content::LANDING_TREAD_BODY_SOURCE),
            Some(SolidShape::PlacedExtrusion {
                profile: ProfileDef::IndexedPolyCurve { points, segments },
                axis,
                depth_feet,
                ..
            }),
        ) if axis.iter().all(|v| v.is_finite())
            && axis[0].abs() < 1e-9
            && axis[1].abs() < 1e-9
            && (axis[2].abs() - 1.).abs() < 1e-9 =>
        {
            if segments
                .iter()
                .any(|s| matches!(s, super::entities::CurveSegment::Arc(_)))
            {
                (
                    curved_tread(points, segments, *depth_feet),
                    [
                        "native_curved_tread_profile_perimeter",
                        "native_curved_tread_depth",
                        "native_curved_tread_gross_area",
                        "native_curved_tread_gross_volume",
                    ],
                )
            } else {
                (
                    rectilinear_tread(points, segments, *depth_feet),
                    [
                        "native_rectilinear_tread_profile_perimeter",
                        "native_rectilinear_tread_depth",
                        "native_rectilinear_tread_gross_area",
                        "native_rectilinear_tread_gross_volume",
                    ],
                )
            }
        }
        (
            Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE),
            Some(
                SolidShape::TriangulatedFaceSet {
                    vertices_feet,
                    triangles,
                }
                | SolidShape::FacetedBrep {
                    vertices_feet,
                    triangles,
                },
            ),
        ) => (
            exact_saved_landing_box(vertices_feet, triangles),
            [
                "native_closed_landing_box_perimeter",
                "native_closed_landing_box_depth",
                "native_closed_landing_box_gross_area",
                "native_closed_landing_box_gross_volume",
            ],
        ),
        _ => return,
    };
    let Some(p) = prism else {
        return;
    };
    let measurements = [
        ("Perimeter", p.perimeter, "m", FT),
        ("Depth", p.depth, "m", FT),
        ("GrossArea", p.area, "m2", FT * FT),
        ("GrossVolume", p.volume, "m3", FT * FT * FT),
        ("NetVolume", p.volume, "m3", FT * FT * FT),
    ];
    // If one prior dimension/quantity contradicts the measured same body,
    // withhold all new values; nothing is overwritten.
    for (field, wanted, unit, _) in measurements {
        let mut held = qto
            .into_iter()
            .flat_map(|q| q.properties.iter())
            .filter(|v| v.name == field);
        if let Some(v) = held.next() {
            let old = match (&v.value, unit) {
                (PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v), "m") => *v,
                (PropertyValue::AreaSquareFeet(v), "m2") => *v,
                (PropertyValue::VolumeCubicFeet(v), "m3") => *v,
                _ => return,
            };
            if held.next().is_some()
                || positive(old).is_none()
                || (old - wanted).abs() > 1e-4 * wanted
            {
                return;
            }
        }
    }
    for ((field, value, unit, scale), method) in measurements.into_iter().take(4).zip(methods) {
        if missing(qto, field) {
            out.push(Proposal {
                element,
                qto_set: SLAB_SET,
                field,
                value: value * scale,
                unit,
                method,
            });
        }
    }
}

fn source_property<'a>(set: Option<&'a PropertySet>, name: &str) -> Option<&'a str> {
    set?.properties.iter().find_map(|p| match &p.value {
        PropertyValue::Text(t) if p.name == name => Some(t.as_str()),
        _ => None,
    })
}

/// Candidate-only; version-gate the opening and slab algorithms to the
/// releases measured by M2/M3. Slab NetVolume comes from a closed source
/// boundary or a native analytic extrusion, not a nominal gross estimate.
/// Do not infer slab Width/Length from an arbitrary plan axis or Perimeter
/// from reference Qto values; the physical outline can be measured from a
/// corroborated native level uncut floor sketch (RE-235/294/298).
pub(crate) fn propose(
    rf: &mut crate::RevitFile,
    model: &IfcModel,
    native_dimensions: &NativeDimensionRead,
    native: &NativeEvidence,
    revit_version: u32,
) -> Vec<Proposal> {
    if revit_version == 2022 {
        return propose_legacy_openings(rf, model, native_dimensions, native, revit_version);
    }
    if revit_version == 2026 {
        return propose_2026_window_variants(rf, model, native_dimensions, native);
    }
    if revit_version == 2027 {
        return propose_2027_window_perimeters(rf, model, native_dimensions, native);
    }
    if !matches!(revit_version, 2024 | 2025) {
        return Vec::new();
    }
    let placements = step_writer::placements(model);
    let mut tags = BTreeMap::<u32, usize>::new();
    let mut sets = BTreeMap::<(usize, &str), Vec<&PropertySet>>::new();
    let mut explicit_void_hosts = BTreeSet::<usize>::new();
    for (index, entity) in model.entities.iter().enumerate() {
        match entity {
            IfcEntity::ElementPropertySet { element, set } => {
                sets.entry((*element, set.name.as_str()))
                    .or_default()
                    .push(set);
            }
            IfcEntity::VoidOpening { host, .. }
            | IfcEntity::HostedCutOpening { host, .. }
            | IfcEntity::WallProfileOpening { host, .. }
            | IfcEntity::WallCutOpening { host, .. } => {
                explicit_void_hosts.insert(*host);
            }
            IfcEntity::BuildingElement {
                type_guid,
                host_element_index,
                ..
            } => {
                if let Some(host) = host_element_index {
                    explicit_void_hosts.insert(*host);
                }
                if !matches!(
                    placements.get(index),
                    Some(Some(Placement::Folded | Placement::Opening { .. }))
                ) && let Some(id) = type_guid.as_deref().and_then(|tag| tag.parse::<u32>().ok())
                {
                    *tags.entry(id).or_default() += 1;
                }
            }
            _ => {}
        }
    }
    let mut out = Vec::new();
    let mut pending_cut_floors = BTreeMap::new();
    for (element, entity) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid,
            property_set,
            predefined_type,
            extrusion,
            solid_shape,
            representation_map_index,
            ..
        } = entity
        else {
            continue;
        };
        if matches!(
            placements.get(element),
            Some(Some(Placement::Folded | Placement::Opening { .. }))
        ) {
            continue;
        }
        let Some(id) = type_guid.as_deref().and_then(|tag| tag.parse::<u32>().ok()) else {
            continue;
        };
        if tags.get(&id) != Some(&1) {
            continue;
        }
        let qto_set = match ifc_type.as_str() {
            "IFCDOOR" => "Qto_DoorBaseQuantities",
            "IFCWINDOW" => "Qto_WindowBaseQuantities",
            "IFCSLAB" => SLAB_SET,
            _ => continue,
        };
        let qto = match sets.get(&(element, qto_set)).map(Vec::as_slice) {
            None => None,
            Some([s]) => Some(*s),
            _ => continue, // ambiguous duplicate set
        };
        if qto_set != SLAB_SET {
            if let Some(values) = native_dimensions.by_id.get(&id) {
                opening(
                    &mut out,
                    element,
                    qto_set,
                    qto,
                    values,
                    id,
                    model.element_type_ids.get(&id).copied(),
                );
            }
        } else if revit_version == 2024
            && representation_map_index.is_none()
            && !model.body_pieces.contains_key(&element)
            && explicit_void_hosts.contains(&element)
            && solid_shape.is_none()
        {
            level_cut_floor_outer_perimeter(
                model,
                element,
                id,
                predefined_type.as_deref(),
                source_property(property_set.as_ref(), "BodySource"),
                source_property(property_set.as_ref(), "ProfileSource"),
                extrusion.as_ref(),
                qto,
                native,
                &mut out,
                &mut pending_cut_floors,
            );
        } else if revit_version == 2024
            && representation_map_index.is_none()
            && !model.body_pieces.contains_key(&element)
            && !explicit_void_hosts.contains(&element)
        {
            let source = source_property(property_set.as_ref(), "BodySource");
            let profile = source_property(property_set.as_ref(), "ProfileSource");
            if missing(qto, "NetVolume") {
                // Same M2 guard that produced 29/29 matching review alternatives.
                if let Some((volume, method)) =
                    source.and_then(|source| slab_volume(solid_shape.as_ref(), source))
                {
                    out.push(Proposal {
                        element,
                        qto_set,
                        field: "NetVolume",
                        value: volume,
                        unit: "m3",
                        method,
                    });
                }
            }
            level_curved_saved_roof_perimeter(
                rf,
                model,
                element,
                id,
                predefined_type.as_deref(),
                source,
                source_property(property_set.as_ref(), "RevitClass"),
                solid_shape.as_ref(),
                qto,
                &mut out,
            );
            landing_dimensions(
                element,
                predefined_type.as_deref(),
                source,
                solid_shape.as_ref(),
                qto,
                &mut out,
            );
            // Compound floor quantities are limited to the native level
            // extrusion path; richer solid bodies are not assumed level.
            if solid_shape.is_none() {
                level_floor_perimeter(
                    model,
                    element,
                    id,
                    predefined_type.as_deref(),
                    source,
                    profile,
                    extrusion.as_ref(),
                    qto,
                    native,
                    &mut out,
                );
                level_curved_slab_perimeter(
                    rf,
                    model,
                    element,
                    id,
                    predefined_type.as_deref(),
                    source,
                    profile,
                    extrusion.as_ref(),
                    qto,
                    native,
                    &mut out,
                );
                compound_floor(
                    model,
                    element,
                    id,
                    predefined_type.as_deref(),
                    source,
                    profile,
                    extrusion.as_ref(),
                    qto,
                    &mut out,
                );
            }
        }
    }
    prove_pending_cut_floors(rf, pending_cut_floors, &mut out);
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ifc::{bimcollect_takeoff::Quantity, entities::Property};
    use crate::research::native_element_parameters::ParameterLevel;

    fn curved_sample() -> (Vec<(f64, f64)>, Vec<super::super::entities::CurveSegment>) {
        use super::super::entities::CurveSegment::{Arc, Line};
        (
            vec![(0., 0.), (4., 0.), (5., 1.), (4., 2.), (0., 2.)],
            vec![Line([0, 1]), Arc([1, 2, 3]), Line([3, 4]), Line([4, 0])],
        )
    }

    #[test]
    fn curved_tread_exact_analytic_area_length_and_volume() {
        let (points, segments) = curved_sample();
        let p = curved_tread(&points, &segments, 0.25).unwrap();
        let expected_area = 8. + std::f64::consts::PI / 2.;
        assert!((p.area - expected_area).abs() < 1e-10);
        assert!((p.perimeter - (10. + std::f64::consts::PI)).abs() < 1e-10);
        assert!((p.volume - expected_area * 0.25).abs() < 1e-10);
        assert_eq!(p.depth, 0.25);
        use super::super::entities::CurveSegment::{Arc, Line};
        let reversed = vec![Line([0, 4]), Line([4, 3]), Arc([3, 2, 1]), Line([1, 0])];
        let q = curved_tread(&points, &reversed, 0.25).unwrap();
        assert!((q.area - p.area).abs() < 1e-10);
        assert!((q.perimeter - p.perimeter).abs() < 1e-10);
        let translated: Vec<_> = points.iter().map(|(x, y)| (x + 1e9, y - 1e9)).collect();
        let r = curved_tread(&translated, &segments, 0.25).unwrap();
        assert!((r.area - p.area).abs() < 1e-10);
        assert!((r.perimeter - p.perimeter).abs() < 1e-10);
    }

    #[test]
    fn curved_tread_rejects_invalid_profiles() {
        use super::super::entities::CurveSegment::{Arc, Line};
        let (mut points, mut segments) = curved_sample();
        assert!(curved_tread(&points, &segments, -0.25).is_none());
        assert!(curved_tread(&points, &segments, f64::NAN).is_none());
        // Arc control point collinear with its endpoints.
        points[2] = (4., 1.);
        assert!(curved_tread(&points, &segments, 0.25).is_none());
        points[2] = (5., 1.);
        // Adjacent edge crosses the arc again at an interior point.
        points[4] = (6., 0.);
        assert!(curved_tread(&points, &segments, 0.25).is_none());
        points[4] = (0., 2.);
        // Bad index, broken connectivity, duplicate vertex, open loop.
        segments[1] = Arc([1, 99, 3]);
        assert!(curved_tread(&points, &segments, 0.25).is_none());
        segments[1] = Arc([0, 2, 3]);
        assert!(curved_tread(&points, &segments, 0.25).is_none());
        segments[1] = Arc([1, 2, 3]);
        segments[3] = Line([4, 1]);
        assert!(curved_tread(&points, &segments, 0.25).is_none());
        segments[3] = Line([4, 0]);
        points[4] = points[0];
        assert!(curved_tread(&points, &segments, 0.25).is_none());
        points[4] = (2., -1.);
        assert!(curved_tread(&points, &segments, 0.25).is_none());
    }

    #[test]
    fn curved_tread_rejects_second_arc_not_proven_by_single_arc_rule() {
        use super::super::entities::CurveSegment::{Arc, Line};
        let points = vec![(0., 0.), (4., 0.), (5., 1.), (4., 2.), (0., 2.), (-1., 1.)];
        let segments = [Line([0, 1]), Arc([1, 2, 3]), Line([3, 4]), Arc([4, 5, 0])];
        assert!(curved_tread(&points, &segments, 0.25).is_none());
    }

    fn voided_rectangular_shell(
        bottom: f64,
        top: f64,
    ) -> (
        Vec<Vec<(f64, f64)>>,
        Vec<[f64; 3]>,
        Vec<super::super::entities::BrepTriangle>,
    ) {
        use super::super::entities::BrepTriangle as T;
        let rings = vec![
            vec![(0., 0.), (8., 0.), (8., 6.), (0., 6.)],
            vec![(3., 2.), (5., 2.), (5., 4.), (3., 4.)],
        ];
        let v: Vec<_> = [bottom, top]
            .into_iter()
            .flat_map(|z| rings.iter().flatten().map(move |&(x, y)| [x, y, z]))
            .collect();
        let mut t = Vec::new();
        for i in 0..4u32 {
            let j = (i + 1) % 4;
            // top and bottom annular strips, outer and inner wall faces.
            for [a, b, c] in [[i, j, j + 4], [i, j + 4, i + 4]] {
                t.push(T(c, b, a));
                t.push(T(a + 8, b + 8, c + 8));
            }
            t.extend([
                T(i, j, j + 8),
                T(i, j + 8, i + 8),
                T(j + 4, i + 4, i + 12),
                T(j + 4, i + 12, j + 12),
            ]);
        }
        (rings, v, t)
    }

    #[test]
    fn native_cut_floor_exact_closed_prism_rejects_other_cuts() {
        let (rings, v, t) = voided_rectangular_shell(0., 2.);
        let m = |v: &[[f64; 3]], t: &[super::super::entities::BrepTriangle]| {
            cut_floor_mesh_agrees(v, t, &rings, 44., 0., 2.)
        };
        assert_eq!(m(&v, &t), Some(88.));
        assert!(cut_floor_mesh_agrees(&v, &t, &rings, 48., 0., 2.).is_none());
        assert!(cut_floor_mesh_agrees(&v, &t, &rings, 44., 0., 1.).is_none());
        assert!(m(&v, &t[1..]).is_none());
        let mut cut = v.clone();
        cut[8][2] -= 0.1;
        assert!(m(&cut, &t).is_none());
        let shifted: Vec<_> = v.iter().map(|p| [p[0] + 0.05, p[1], p[2]]).collect();
        assert!(m(&shifted, &t).is_none());
        let mut duplicate = t.clone();
        duplicate.push(t[0]);
        assert!(m(&v, &duplicate).is_none());
        let mut reverse = t.clone();
        let super::super::entities::BrepTriangle(a, b, c) = reverse[0];
        reverse[0] = super::super::entities::BrepTriangle(c, b, a);
        assert!(m(&v, &reverse).is_none());
        let mut wrong_hole = v.clone();
        wrong_hole[4][0] += 0.05;
        wrong_hole[12][0] += 0.05;
        assert!(m(&wrong_hole, &t).is_none());
    }

    #[test]
    fn native_cut_floor_requires_one_complete_own_saved_shell() {
        use crate::native_saved_mesh::{GraphicsMeshes, Primitive};
        use crate::vector_math::{cross, sub};
        let (rings, _, _) = voided_rectangular_shell(0., 2.);
        let proof = CutFloorPending {
            element: 0,
            rings,
            net_area: 44.,
            perimeter: 28.,
            thickness: 2.,
            extra: Vec::new(),
            origin: [0.; 3],
            turn: 0.,
        };
        let primitive_set = |lo, hi, style: i64| {
            let (_, v, t) = voided_rectangular_shell(lo, hi);
            t.into_iter()
                .enumerate()
                .map(|(i, super::super::entities::BrepTriangle(a, b, c))| {
                    let points = vec![v[a as usize], v[b as usize], v[c as usize]];
                    let normal = cross(sub(points[1], points[0]), sub(points[2], points[0]));
                    Primitive {
                        source_owner_id: None,
                        object_index: i,
                        face_tag: i as i64,
                        render_style_id: style,
                        material_id: Some(style),
                        vertices: points,
                        normals: vec![normal; 3],
                        triangles: vec![[0, 1, 2]],
                        hidden: false,
                        filtered: false,
                        regions: Vec::new(),
                    }
                })
                .collect::<Vec<_>>()
        };
        let mut mesh = GraphicsMeshes {
            primitives: primitive_set(0., 2., 1),
            ..Default::default()
        };
        assert_eq!(cut_floor_saved_volume(&proof, &mesh), Some(88.));
        let mut touching = GraphicsMeshes {
            primitives: primitive_set(0., 0.5, 1),
            ..Default::default()
        };
        touching.primitives.extend(primitive_set(0.5, 2., 2));
        assert!(cut_floor_saved_volume(&proof, &touching).is_none());
        mesh.primitives[0].hidden = true;
        assert!(cut_floor_saved_volume(&proof, &mesh).is_none());
        mesh.primitives[0].hidden = false;
        mesh.primitives[0].source_owner_id = Some(9);
        assert!(cut_floor_saved_volume(&proof, &mesh).is_none());
        mesh.primitives[0].source_owner_id = None;
        mesh.diagnostics.push("missing native face".into());
        assert!(cut_floor_saved_volume(&proof, &mesh).is_none());
    }

    fn dim(field: &'static str, feet: f64, id: i64, instance: bool) -> NativeDimensionParameter {
        NativeDimensionParameter {
            field,
            parameter_id: if field == "Width" {
                OPENING_WIDTH
            } else {
                OPENING_HEIGHT
            },
            level: if instance {
                ParameterLevel::Instance
            } else {
                ParameterLevel::Type
            },
            source_element_id: id,
            source_class: if instance {
                "FamilyInstance"
            } else {
                "FamilySymbol"
            }
            .into(),
            identity_basis: if instance {
                "native_instance_id"
            } else {
                "native_and_model_type_id"
            },
            raw_value_feet: feet,
            quantity: Quantity {
                value: feet * FT,
                unit: "m",
                source: "decoded_native_builtin_parameter",
            },
            review_required: true,
        }
    }

    #[test]
    fn opening_missing_dimensions_and_nominal_area() {
        let mut out = Vec::new();
        let values = [dim("Width", 3.0, 9, true), dim("Height", 7.0, 9, true)];
        opening(
            &mut out,
            0,
            "Qto_DoorBaseQuantities",
            None,
            &values,
            9,
            None,
        );
        assert_eq!(out.len(), 3);
        assert!(
            out.iter()
                .any(|p| p.field == "Area" && (p.value - 21.0 * FT * FT).abs() < 1e-12)
        );
    }

    #[test]
    fn opening_does_not_replace_existing_or_mix_records() {
        let mut out = Vec::new();
        let values = [dim("Width", 3.0, 9, true), dim("Height", 7.0, 7, false)];
        let set = PropertySet {
            name: "Qto_DoorBaseQuantities".into(),
            properties: vec![Property {
                name: "Width".into(),
                value: PropertyValue::LengthFeet(3.0),
            }],
        };
        opening(
            &mut out,
            0,
            "Qto_DoorBaseQuantities",
            Some(&set),
            &values,
            9,
            Some(7),
        );
        assert_eq!(out.len(), 1);
        assert_eq!(out[0].field, "Height");
        let mut contradictory = set;
        contradictory.properties[0].value = PropertyValue::LengthFeet(4.0);
        out.clear();
        opening(
            &mut out,
            0,
            "Qto_DoorBaseQuantities",
            Some(&contradictory),
            &values,
            9,
            Some(7),
        );
        assert!(out.is_empty());
    }

    #[test]
    fn rejects_native_symbol_without_independent_type_match() {
        let mut out = Vec::new();
        let mut w = dim("Width", 3.0, 7, false);
        w.identity_basis = "native_master_symbol_only";
        opening(&mut out, 0, "Qto_WindowBaseQuantities", None, &[w], 9, None);
        assert!(out.is_empty());
    }
}
