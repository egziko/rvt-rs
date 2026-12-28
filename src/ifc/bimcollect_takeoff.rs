//! Opt-in estimating evidence. Preserve upstream IFC Qto semantics: missing
//! values remain missing. Alternatives are separately named, SI-normalised
//! observations from decoded RVT records or an explicitly derived equivalent.

use super::{
    IfcModel,
    entities::{IfcEntity, IndexedCurve, ProfileDef, PropertySet, PropertyValue, SolidShape},
    step_writer::{self, Placement},
};
use crate::element_record_plan_profiles as plans;
use crate::partition_schema_mvp as mvp;
use crate::walker::{DEFAULT_MIN_ELEMENT_CONFIDENCE, DecodedElement, InstanceField};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Quantity {
    pub value: f64,
    pub unit: &'static str,
    pub source: &'static str,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Alternative {
    pub name: &'static str,
    pub candidate_for: &'static str,
    pub quantity: Quantity,
    pub review_required: bool,
}

pub(crate) type NativeEvidence = BTreeMap<u32, Vec<Alternative>>;

fn alternative(
    name: &'static str,
    candidate_for: &'static str,
    value: f64,
    unit: &'static str,
    source: &'static str,
) -> Option<Alternative> {
    (value.is_finite() && value > 0.0).then_some(Alternative {
        name,
        candidate_for,
        quantity: Quantity {
            value,
            unit,
            source,
        },
        review_required: true,
    })
}

/// Preserve both wall length definitions instead of choosing one when the
/// exporter deliberately withholds Qto.Length (curve versus join-trimmed).
/// Type dimensions and opening dimensions can differ from a drawn instance.
/// They are review-only alternatives, never replacements for standard Qto.
pub(crate) fn collect(elements: &[DecodedElement]) -> NativeEvidence {
    let mut evidence = NativeEvidence::new();
    let mut ambiguous = BTreeSet::new();
    for element in elements
        .iter()
        .filter(|e| e.meets_confidence(DEFAULT_MIN_ELEMENT_CONFIDENCE))
    {
        let Some(id) = element.id else { continue };
        let mut values = Vec::new();
        let float = |key: &str| {
            element.fields.iter().find_map(|(name, v)| match v {
                InstanceField::Float { value, .. } if name == key => Some(*value),
                _ => None,
            })
        };
        for (key, name, source) in [
            (
                mvp::WALL_LENGTH_FIELD,
                "wall_confirmed_native_length",
                "decoded_confirmed_wall_length",
            ),
            (
                mvp::WALL_CURVE_LENGTH_FIELD,
                "wall_location_curve_length",
                "decoded_location_curve",
            ),
            (
                mvp::WALL_CUTBACK_LENGTH_FIELD,
                "wall_join_trimmed_length",
                "decoded_join_trimmed_curve",
            ),
        ] {
            if let Some(value) =
                float(key).and_then(|v| alternative(name, "Length", v * FT, "m", source))
            {
                values.push(value);
            }
        }
        if values.is_empty()
            && let Some(axis) = mvp::wall_axis_from_fields(&element.fields)
        {
            let length = (axis.end[0] - axis.start[0]).hypot(axis.end[1] - axis.start[1]);
            if let Some(value) = alternative(
                "wall_decoded_axis_length",
                "Length",
                length * FT,
                "m",
                "decoded_wall_axis",
            ) {
                values.push(value);
            }
        }
        if let Some(size) = mvp::door_type_size_from_fields(&element.fields) {
            push_opening_size(
                &mut values,
                [size.width_feet, size.height_feet],
                "type_nominal_width",
                "type_nominal_height",
                "type_nominal_rectangle_area",
                "decoded_type_parameters",
            );
        }
        if let Some(size) = mvp::cut_loop_size_from_fields(&element.fields) {
            push_opening_size(
                &mut values,
                size,
                "opening_profile_width",
                "opening_profile_height",
                "opening_profile_rectangle_area",
                "decoded_cut_loop",
            );
        }
        if matches!(element.class.as_str(), "Door" | "Window") {
            if let Some([width, _, height]) = mvp::cut_solid_size_from_fields(&element.fields) {
                push_opening_size(
                    &mut values,
                    [width, height],
                    "cut_solid_width",
                    "cut_solid_height",
                    "cut_solid_rectangle_area",
                    "decoded_cut_solid_extents",
                );
            }
            if let Some(size) = mvp::instance_box_size_from_fields(&element.fields) {
                push_opening_size(
                    &mut values,
                    size,
                    "instance_box_width",
                    "instance_box_height",
                    "instance_box_rectangle_area",
                    "decoded_instance_local_box",
                );
            }
            if let Some(value) = mvp::symbol_wire_width_from_fields(&element.fields).and_then(|v| {
                alternative(
                    "symbol_wire_width",
                    "Width",
                    v * FT,
                    "m",
                    "decoded_symbol_wire",
                )
            }) {
                values.push(value);
            }
        }
        // Work only with the decoded single-piece floor sketch. A type thickness
        // times plan area is not a cut or shape-edited solid's net volume.
        if element.class == "Floor"
            && element.fields.iter().any(|(key, v)| {
                key == plans::PLAN_PROFILE_SOURCE_FIELD
                    && matches!(v, InstanceField::String(source) if source == plans::PLAN_PROFILE_SOURCE)
            })
            && let Some(plan) = plans::plan_profile_from_fields(&element.fields)
            && plan.pieces.is_empty()
            && plan.outer_xy.len() >= 3
            && plan.inner_xy.iter().all(|ring| ring.len() >= 3)
        {
            let outer = super::from_decoded::polygon_area_sqft(&plan.outer_xy);
            let holes = plan.inner_xy.iter().map(|ring| super::from_decoded::polygon_area_sqft(ring)).sum::<f64>();
            let area = outer - holes;
            let known_flat = mvp::slab_shape_read_from_fields(&element.fields)
                && mvp::slab_top_plane_from_fields(&element.fields).is_none()
                && mvp::slab_shape_unread_from_fields(&element.fields).is_none();
            if known_flat && area.is_finite() && area > 0.0 {
                if let Some(value) = alternative("flat_sketch_area_less_holes", "GrossArea",
                    area * FT * FT, "m2", "decoded_flat_floor_sketch") {
                    values.push(value);
                }
                let uncut = element.fields.iter().any(|(key, v)| {
                    key == mvp::SLAB_UNCUT_FIELD && matches!(v, InstanceField::Bool(true))
                });
                if uncut && plan.void_openings.is_empty()
                    && let Some(thickness) = float(mvp::SLAB_TYPE_THICKNESS_FIELD)
                    && thickness.is_finite() && thickness > 0.0
                {
                    for (name, field) in [("uncut_flat_sketch_gross_volume", "GrossVolume"),
                        ("uncut_flat_sketch_net_volume", "NetVolume")] {
                        if let Some(value) = alternative(name, field, area * thickness * FT * FT * FT,
                            "m3", "decoded_flat_sketch_times_type_thickness") {
                            values.push(value);
                        }
                    }
                }
            }
        }
        // Only genuine decoded section parameters, not a box or V/L, describe
        // nominal solid rectangular/round cross sections.
        if matches!(element.class.as_str(), "Column" | "StructuralColumn") {
            if let Some([b, h]) = mvp::column_rectangle_from_fields(&element.fields)
                && b.is_finite()
                && h.is_finite()
                && b > 0.0
                && h > 0.0
                && let Some(value) = alternative(
                    "native_rectangular_section_area",
                    "CrossSectionArea",
                    b * h * FT * FT,
                    "m2",
                    "decoded_type_section_parameters",
                )
            {
                values.push(value);
            }
            if let Some(d) = mvp::column_diameter_from_fields(&element.fields)
                && d.is_finite()
                && d > 0.0
                && let Some(value) = alternative(
                    "native_circular_section_area",
                    "CrossSectionArea",
                    std::f64::consts::PI * d * d * FT * FT / 4.0,
                    "m2",
                    "decoded_type_section_parameters",
                )
            {
                values.push(value);
            }
        }
        if values.is_empty() || ambiguous.contains(&id) {
            continue;
        }
        if let Some(prior) = evidence.get(&id) {
            if prior != &values {
                evidence.remove(&id);
                ambiguous.insert(id);
            }
        } else {
            evidence.insert(id, values);
        }
    }
    evidence
}

fn push_opening_size(
    out: &mut Vec<Alternative>,
    dimensions: [f64; 2],
    wn: &'static str,
    hn: &'static str,
    an: &'static str,
    source: &'static str,
) {
    if let Some(v) = alternative(wn, "Width", dimensions[0] * FT, "m", source) {
        out.push(v);
    }
    if let Some(v) = alternative(hn, "Height", dimensions[1] * FT, "m", source) {
        out.push(v);
    }
    // Rectangle envelope, not a measured curved opening area. Never mix
    // dimensions from different sources to produce an area.
    if dimensions.iter().all(|v| v.is_finite() && *v > 0.0)
        && let Some(v) = alternative(
            an,
            "Area",
            dimensions[0] * dimensions[1] * FT * FT,
            "m2",
            source,
        )
    {
        out.push(v);
    }
}

#[derive(Debug, Default, Serialize)]
pub struct Coverage {
    pub elements: usize,
    pub expected_fields: usize,
    pub reported_fields: usize,
    pub missing_fields: usize,
    pub missing_fields_with_review_alternative: usize,
}

#[derive(Debug, Serialize)]
pub struct ElementTakeoff {
    pub element_id: Option<String>,
    pub ifc_global_id: Option<String>,
    pub ifc_class: String,
    pub geometry_source: Option<String>,
    pub bounding_box_approximation: bool,
    pub quantities: BTreeMap<String, Quantity>,
    pub missing_fields: Vec<&'static str>,
    pub review_alternatives: Vec<Alternative>,
    /// Mathematical observations that are not substitutes for IFC quantities.
    pub diagnostics: BTreeMap<String, Quantity>,
    /// Missing fields with two review alternatives differing by more than 1%.
    pub conflicting_fields: Vec<&'static str>,
}

#[derive(Debug, Serialize)]
pub struct TakeoffReport {
    pub schema_version: u32,
    pub basis: &'static str,
    pub quantity_source: &'static str,
    pub coverage_by_class: BTreeMap<String, Coverage>,
    pub elements: Vec<ElementTakeoff>,
}

fn profile(class: &str) -> Option<(&'static str, &'static [&'static str])> {
    Some(match class {
        "IFCWALL" | "IFCWALLSTANDARDCASE" => (
            "Qto_WallBaseQuantities",
            &[
                "Length",
                "Width",
                "Height",
                "GrossSideArea",
                "NetSideArea",
                "GrossVolume",
                "NetVolume",
                "GrossFootprintArea",
            ],
        ),
        "IFCDOOR" => ("Qto_DoorBaseQuantities", &["Width", "Height", "Area"]),
        "IFCWINDOW" => ("Qto_WindowBaseQuantities", &["Width", "Height", "Area"]),
        "IFCSLAB" => (
            "Qto_SlabBaseQuantities",
            &["GrossArea", "NetArea", "GrossVolume", "NetVolume"],
        ),
        "IFCROOF" => ("Qto_RoofBaseQuantities", &["NetArea", "ProjectedArea"]),
        "IFCCOLUMN" => (
            "Qto_ColumnBaseQuantities",
            &["Length", "CrossSectionArea", "GrossVolume", "NetVolume"],
        ),
        "IFCBEAM" => (
            "Qto_BeamBaseQuantities",
            &["Length", "CrossSectionArea", "GrossVolume", "NetVolume"],
        ),
        "IFCMEMBER" => (
            "Qto_MemberBaseQuantities",
            &["Length", "CrossSectionArea", "NetVolume", "NetSurfaceArea"],
        ),
        _ => return None,
    })
}
fn quantity(value: &PropertyValue) -> Option<Quantity> {
    let (value, unit) = match value {
        PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v) => (*v * FT, "m"),
        PropertyValue::AreaSquareFeet(v) => (*v * FT * FT, "m2"),
        PropertyValue::VolumeCubicFeet(v) => (*v * FT * FT * FT, "m3"),
        _ => return None,
    };
    (value.is_finite() && value >= 0.0).then_some(Quantity {
        value,
        unit,
        source: "exported_ifc_qto",
    })
}
fn text_property(set: Option<&PropertySet>, name: &str) -> Option<String> {
    set?.properties.iter().find_map(|p| match &p.value {
        PropertyValue::Text(t) if p.name == name => Some(t.clone()),
        _ => None,
    })
}

/// Build a per-element SI report against a small estimating profile. The
/// profile is not an assertion that every field is required by IFC or Revit.
/// The report excludes folded pieces and synthetic void openings, and never
/// writes or changes the model's standard quantities.
pub(crate) fn report(model: &IfcModel, native: &NativeEvidence) -> TakeoffReport {
    let placements = step_writer::placements(model);
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    let mut explicit_void_hosts = BTreeSet::new();
    let mut tag_counts = BTreeMap::<&str, usize>::new();
    for (index, entity) in model.entities.iter().enumerate() {
        match entity {
            IfcEntity::ElementPropertySet { element, set } => {
                sets.entry(*element).or_default().push(set);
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
                ) && let Some(tag) = type_guid.as_deref()
                {
                    *tag_counts.entry(tag).or_default() += 1;
                }
            }
            _ => {}
        }
    }
    let mut out = TakeoffReport {
        schema_version: 2,
        basis: "BIMCollect estimating profile; expected fields are review targets, not IFC requirements",
        quantity_source: "exported IFC Qto; alternatives are separate and never automatically substituted",
        coverage_by_class: BTreeMap::new(),
        elements: Vec::new(),
    };
    for (index, entity) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid,
            property_set,
            solid_shape,
            representation_map_index,
            ..
        } = entity
        else {
            continue;
        };
        let Some((qto, expected)) = profile(ifc_type.as_str()) else {
            continue;
        };
        if matches!(
            placements.get(index),
            Some(Some(Placement::Folded | Placement::Opening { .. }))
        ) {
            continue;
        }
        let mut quantities = BTreeMap::new();
        for set in sets
            .get(&index)
            .into_iter()
            .flatten()
            .filter(|s| s.name == qto)
        {
            for p in &set.properties {
                if let Some(v) = quantity(&p.value) {
                    quantities.entry(p.name.clone()).or_insert(v);
                }
            }
        }
        let missing_fields: Vec<_> = expected
            .iter()
            .copied()
            .filter(|n| !quantities.contains_key(*n))
            .collect();
        let mut review_alternatives = Vec::new();
        let mut diagnostics = BTreeMap::new();
        if let Some(values) = type_guid
            .as_deref()
            .filter(|tag| tag_counts.get(tag) == Some(&1))
            .and_then(|id| id.parse::<u32>().ok())
            .and_then(|id| native.get(&id))
        {
            review_alternatives.extend(
                values
                    .iter()
                    .filter(|v| missing_fields.contains(&v.candidate_for))
                    .cloned(),
            );
        }
        // The flat sketch times the full type thickness is not Revit's
        // GrossVolume definition for multilayer slabs (0/8 public reference
        // values agree). Preserve the observation as a diagnostic only.
        review_alternatives.retain(|value| {
            if value.name == "uncut_flat_sketch_gross_volume" {
                diagnostics.insert(
                    "sketch_times_type_thickness_volume".into(),
                    value.quantity.clone(),
                );
                false
            } else {
                true
            }
        });
        if matches!(ifc_type.as_str(), "IFCDOOR" | "IFCWINDOW")
            && let Some(size) = model.filler_sizes.get(&index)
        {
            let mut alternatives = Vec::new();
            push_opening_size(
                &mut alternatives,
                [size.width_feet, size.height_feet],
                "ifc_overall_width",
                "ifc_overall_height",
                "ifc_overall_rectangle_area",
                "exported_ifc_overall_dimensions",
            );
            review_alternatives.extend(
                alternatives
                    .into_iter()
                    .filter(|v| missing_fields.contains(&v.candidate_for)),
            );
        }
        let geometry_source = text_property(property_set.as_ref(), "BodySource");
        let bounding_box_approximation = geometry_source.as_deref().is_some_and(|v| {
            matches!(
                v,
                super::export_content::RECORD_BBOX_BODY_SOURCE
                    | super::export_content::BEAM_BOX_BODY_SOURCE
                    | super::export_content::INSTANCE_TURNED_BODY_SOURCE
                    | super::export_content::INSTANCE_ORIENTED_BODY_SOURCE
            )
        });
        // Only a measured native body, never a record bounding box. Joined
        // landing breps are rebuilt from native stair/landing geometry, and
        // tread landings have an analytic indexed curve and extrusion depth.
        // Separate openings and body pieces are intentionally out of scope.
        if ifc_type == "IFCSLAB"
            && missing_fields.contains(&"NetVolume")
            && representation_map_index.is_none()
            && !model.body_pieces.contains_key(&index)
            && !explicit_void_hosts.contains(&index)
        {
            let evidence = match (geometry_source.as_deref(), solid_shape) {
                (
                    Some(source),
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
                ) if source == super::saved_meshes::SAVED_MESH_BODY_SOURCE
                    || source == super::export_content::JOINED_LANDING_BODY_SOURCE =>
                {
                    super::mesh_volume::closed_mesh_volume(vertices_feet, triangles).map(|v| {
                        if source == super::export_content::JOINED_LANDING_BODY_SOURCE {
                            (
                                v,
                                "closed_joined_landing_net_body_volume",
                                "closed_native_landing_brep",
                            )
                        } else {
                            (
                                v,
                                "closed_saved_mesh_net_body_volume",
                                "closed_oriented_saved_mesh",
                            )
                        }
                    })
                }
                (
                    Some(super::export_content::LANDING_TREAD_BODY_SOURCE),
                    Some(SolidShape::PlacedExtrusion {
                        profile: ProfileDef::IndexedPolyCurve { points, segments },
                        depth_feet,
                        ..
                    }),
                ) if depth_feet.is_finite() && *depth_feet > 0.0 => {
                    let curve = IndexedCurve {
                        points: points.clone(),
                        segments: segments.clone(),
                    };
                    super::export_content::curve_area_length(&curve).map(|(area, _)| {
                        (
                            area.abs() * depth_feet,
                            "native_tread_landing_net_body_volume",
                            "analytic_landing_profile_times_depth",
                        )
                    })
                }
                _ => None,
            };
            if let Some((volume, name, source)) = evidence
                && let Some(value) =
                    alternative(name, "NetVolume", volume * FT * FT * FT, "m3", source)
            {
                review_alternatives.push(value);
            }
        }
        if matches!(ifc_type.as_str(), "IFCMEMBER" | "IFCBEAM" | "IFCCOLUMN")
            && missing_fields.contains(&"CrossSectionArea")
            && let (Some(v), Some(l)) = (quantities.get("NetVolume"), quantities.get("Length"))
            && l.value > 0.0
            && let Some(value) = alternative(
                "volume_equivalent_cross_section_area",
                "CrossSectionArea",
                v.value / l.value,
                "m2",
                "derived_net_volume_divided_by_length",
            )
        {
            // M1 benchmark found no match to the native reference field. Do not
            // count this as a quantity recovery or imply nominal section area.
            diagnostics.insert(value.name.to_owned(), value.quantity);
        }
        let conflicting_fields = missing_fields
            .iter()
            .copied()
            .filter(|field| {
                let mut low = f64::INFINITY;
                let mut high = 0.0_f64;
                for alt in review_alternatives
                    .iter()
                    .filter(|alt| alt.candidate_for == *field)
                {
                    low = low.min(alt.quantity.value);
                    high = high.max(alt.quantity.value);
                }
                high > 0.0 && high - low > (0.01 * high).max(1e-5)
            })
            .collect();
        let coverage = out.coverage_by_class.entry(ifc_type.clone()).or_default();
        coverage.elements += 1;
        coverage.expected_fields += expected.len();
        coverage.reported_fields += expected.len() - missing_fields.len();
        coverage.missing_fields += missing_fields.len();
        coverage.missing_fields_with_review_alternative += missing_fields
            .iter()
            .filter(|name| {
                review_alternatives
                    .iter()
                    .any(|v| v.candidate_for == **name)
            })
            .count();
        out.elements.push(ElementTakeoff {
            element_id: type_guid.clone(),
            ifc_global_id: model.global_ids.elements.get(&index).cloned(),
            ifc_class: ifc_type.clone(),
            geometry_source,
            bounding_box_approximation,
            quantities,
            missing_fields,
            review_alternatives,
            diagnostics,
            conflicting_fields,
        });
    }
    out
}
