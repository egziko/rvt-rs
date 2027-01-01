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
use crate::research::native_element_parameters::{
    ElementParameter, ElementParameters, ParameterKind, ParameterLevel,
};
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

/// A native nominal opening dimension. Only the measured Revit built-in IDs
/// qualify; do not match translated captions or a family's “Rough Width”.
/// This reports a saved parameter, not proof of Revit's exported Qto value.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct NativeDimensionParameter {
    pub field: &'static str,
    pub parameter_id: i64,
    pub level: ParameterLevel,
    pub source_element_id: i64,
    pub source_class: String,
    pub identity_basis: &'static str,
    pub raw_value_feet: f64,
    pub quantity: Quantity,
    pub review_required: bool,
}

#[derive(Debug, Default)]
pub(crate) struct NativeDimensionRead {
    pub status: &'static str,
    pub(super) by_id: BTreeMap<u32, Vec<NativeDimensionParameter>>,
}

const OPENING_DIMENSION_IDS: [(i64, &str); 2] = [(-1001301, "Width"), (-1001300, "Height")];

fn opening_dimension(
    id: u32,
    type_id: Option<u32>,
    parameter: &ElementParameter,
) -> Option<NativeDimensionParameter> {
    let field = OPENING_DIMENSION_IDS
        .iter()
        .find(|(key, _)| *key == parameter.parameter_id)?
        .1;
    if parameter.kind != ParameterKind::BuiltIn
        || parameter.storage_type != "Double"
        || parameter.si_unit != Some("m")
        || parameter.source_element_id <= 0
    {
        return None;
    }
    let identity_basis = match parameter.level {
        ParameterLevel::Instance
            if parameter.source_class == "FamilyInstance"
                && parameter.source_element_id == i64::from(id) =>
        {
            "native_instance_id"
        }
        ParameterLevel::Type
            if parameter.source_class == "FamilySymbol"
                && parameter.source_element_id != i64::from(id) =>
        {
            match type_id {
                Some(type_id) if i64::from(type_id) == parameter.source_element_id => {
                    "native_and_model_type_id"
                }
                // The native reader followed the instance's master symbol,
                // but the IFC type identity is not independently available.
                None => "native_master_symbol_only",
                Some(_) => return None,
            }
        }
        _ => return None,
    };
    let raw_value_feet = parameter.value.as_f64()?;
    let value = parameter.si_value?;
    if !raw_value_feet.is_finite()
        || raw_value_feet <= 0.0
        || !value.is_finite()
        || value <= 0.0
        || (value - raw_value_feet * FT).abs() > (value.abs() * 1e-12).max(1e-12)
    {
        return None;
    }
    Some(NativeDimensionParameter {
        field,
        parameter_id: parameter.parameter_id,
        level: parameter.level,
        source_element_id: parameter.source_element_id,
        source_class: parameter.source_class.clone(),
        identity_basis,
        raw_value_feet,
        quantity: Quantity {
            value,
            unit: "m",
            source: "decoded_native_builtin_parameter",
        },
        review_required: true,
    })
}

/// Only emitted, non-folded unique numeric Revit tags are eligible. A
/// duplicated tag (split elements) must never double-apply a type measure.
fn opening_ids(model: &IfcModel) -> BTreeSet<u64> {
    let placements = step_writer::placements(model);
    let mut counts = BTreeMap::<u32, (usize, bool)>::new();
    for (index, entity) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            ..
        } = entity
        else {
            continue;
        };
        let Ok(id) = tag.parse::<u32>() else { continue };
        if matches!(
            placements.get(index),
            Some(Some(Placement::Folded | Placement::Opening { .. }))
        ) {
            continue;
        }
        let entry = counts.entry(id).or_default();
        entry.0 += 1;
        entry.1 |= matches!(ifc_type.as_str(), "IFCDOOR" | "IFCWINDOW");
    }
    counts
        .into_iter()
        .filter_map(|(id, entry)| (entry == (1, true)).then_some(u64::from(id)))
        .collect()
}

/// Reuse the native saved-parameter extraction already made for Revit
/// property sets; do not traverse the native records for a second time.
pub(crate) fn collect_native_dimensions(
    model: &IfcModel,
    saved: &ElementParameters,
) -> NativeDimensionRead {
    let ids = opening_ids(model);
    let mut result = NativeDimensionRead {
        status: if ids.is_empty() {
            "not_applicable"
        } else {
            "read_attempted"
        },
        ..Default::default()
    };
    for id in ids {
        let Some(parameters) = saved.elements.get(&id) else {
            continue;
        };
        let id = id as u32;
        let mut entries = Vec::new();
        for (_, field) in OPENING_DIMENSION_IDS {
            let mut matching = parameters
                .iter()
                .filter_map(|p| opening_dimension(id, model.element_type_ids.get(&id).copied(), p))
                .filter(|p| p.field == field);
            // No silently selected conflicting duplicate, even if a future
            // decoder starts producing multiple values for the same ID.
            if let Some(first) = matching.next()
                && matching.next().is_none()
            {
                entries.push(first);
            }
        }
        if !entries.is_empty() {
            result.by_id.insert(id, entries);
        }
    }
    result
}

/// The takeoff sidecar also works without `--revit-property-sets`. Read only
/// the opening IDs through the same native reader in that case. This does
/// not mutate the IFC model, and error state is visible in the sidecar.
pub(crate) fn read_native_dimensions(
    file: &mut crate::RevitFile,
    model: &IfcModel,
) -> anyhow::Result<NativeDimensionRead> {
    let ids = opening_ids(model);
    if ids.is_empty() {
        return Ok(NativeDimensionRead {
            status: "not_applicable",
            ..Default::default()
        });
    }
    let saved = crate::research::native_element_parameters::read(file, &ids)?;
    Ok(collect_native_dimensions(model, &saved))
}

fn native_dimension_alternatives(parameters: &[NativeDimensionParameter]) -> Vec<Alternative> {
    let mut out = Vec::new();
    for parameter in parameters {
        let name = match (parameter.level, parameter.field) {
            (ParameterLevel::Instance, "Width") => "native_builtin_instance_width",
            (ParameterLevel::Instance, "Height") => "native_builtin_instance_height",
            (ParameterLevel::Type, "Width") => "native_builtin_type_width",
            (ParameterLevel::Type, "Height") => "native_builtin_type_height",
            _ => continue,
        };
        out.push(Alternative {
            name,
            candidate_for: parameter.field,
            quantity: parameter.quantity.clone(),
            review_required: true,
        });
    }
    if let (Some(width), Some(height)) = (
        parameters.iter().find(|p| p.field == "Width"),
        parameters.iter().find(|p| p.field == "Height"),
    ) && width.level == height.level
        && width.source_element_id == height.source_element_id
        && let Some(area) = alternative(
            "native_builtin_same_record_rectangle_area",
            "Area",
            width.quantity.value * height.quantity.value,
            "m2",
            "derived_native_builtin_nominal_rectangle",
        )
    {
        out.push(area);
    }
    out
}

/// M11 source-native review for the measured mixed 2024-save/2023-layout
/// type-alias case. This runs after recovery, so nominal type values cannot
/// accidentally enter the standard quantity producer. The report copies
/// these alternatives only to missing fields of uniquely tagged openings.
pub(crate) fn collect_mixed_2024_opening_alias_review(
    file: &mut crate::RevitFile,
    model: &IfcModel,
    evidence: &mut NativeEvidence,
) {
    if file.basic_file_info().ok().map(|info| info.version) != Some(2024)
        || file.layout_release().ok() != Some(2023)
    {
        return;
    }
    let ids = opening_ids(model);
    if ids.is_empty() {
        return;
    }
    let Ok(census) = crate::research::native_opening_dimension_witness::read(file, &ids) else {
        return;
    };
    for id in ids {
        let Ok(id) = u32::try_from(id) else { continue };
        let Some(type_id) = model.element_type_ids.get(&id).copied() else {
            continue;
        };
        let Some(size) =
            crate::research::native_opening_dimension_witness::corroborated_alias_dimensions(
                &census,
                u64::from(id),
                u64::from(type_id),
            )
        else {
            continue;
        };
        let mut alternatives = Vec::new();
        push_opening_size(
            &mut alternatives,
            size,
            "native_master_drawn_agree_nominal_width",
            "native_master_drawn_agree_nominal_height",
            "native_master_drawn_agree_nominal_rectangle_area",
            "current_native_master_and_drawn_symbol_nominal_double_agreement",
        );
        if !alternatives.is_empty() {
            evidence.entry(id).or_default().extend(alternatives);
        }
    }
}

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

/// Confirm two independently read location-line endpoints, not merely equal
/// lengths. The endpoint order is immaterial; coordinates are model feet.
/// This evidence is about the native location curve only, not a joined axis.
fn confirmed_2023_location_length(
    current: ([f64; 2], [f64; 2]),
    framed: ([f64; 2], [f64; 2]),
) -> Option<f64> {
    const TOLERANCE_FEET: f64 = 1e-4;
    let distance = |a: [f64; 2], b: [f64; 2]| (a[0] - b[0]).hypot(a[1] - b[1]);
    if ![current.0, current.1, framed.0, framed.1]
        .into_iter()
        .flatten()
        .all(f64::is_finite)
    {
        return None;
    }
    let near = |a, b| distance(a, b) <= TOLERANCE_FEET;
    if !((near(current.0, framed.0) && near(current.1, framed.1))
        || (near(current.0, framed.1) && near(current.1, framed.0)))
    {
        return None;
    }
    let length = distance(current.0, current.1);
    (length.is_finite() && length > TOLERANCE_FEET).then_some(length)
}

/// Additional opt-in estimating review for Revit 2023. The legacy record
/// body keeps its joined box representation on an orthogonal wall, so its
/// usual centred-axis fields are intentionally absent. Read the current
/// SWall's native location and independently framed partition line instead.
/// Do not change the decoded fields, IFC body, default takeoff, or Qto. The
/// same-save Revit 23 reference has location parameters and exported axes
/// that differ after wall joins.
pub(crate) fn collect_2023_wall_location_review(
    rf: &mut crate::RevitFile,
    elements: &[DecodedElement],
    evidence: &mut NativeEvidence,
) {
    if !matches!(rf.layout_release(), Ok(2023))
        || !rf
            .basic_file_info()
            .ok()
            .is_some_and(|info| info.version == 2023)
    {
        return;
    }
    // Refuse duplicate IDs even if their existing evidence agrees. Match
    // the selected system family's type to the current native SWall type.
    let mut counts = BTreeMap::<u32, usize>::new();
    for element in elements {
        if let Some(id) = element.id {
            *counts.entry(id).or_default() += 1;
        }
    }
    let types: BTreeMap<u32, u32> = elements
        .iter()
        .filter(|element| {
            element.class == "Wall"
                && element.meets_confidence(DEFAULT_MIN_ELEMENT_CONFIDENCE)
                && mvp::wall_layers_width_from_fields(&element.fields).is_some()
        })
        .filter_map(|element| {
            let id = element.id?;
            if counts.get(&id) != Some(&1) {
                return None;
            }
            let one = |key: &str| {
                let mut iter = element.fields.iter().filter(|(name, _)| name == key);
                let value = &iter.next()?.1;
                iter.next().is_none().then_some(value)
            };
            if !matches!(one(mvp::REVIT_CLASS_FIELD), Some(InstanceField::String(class)) if class == "SWall")
                || !matches!(one(mvp::WALL_TYPE_CONFIRMED_FIELD), Some(InstanceField::Bool(true)))
            {
                return None;
            }
            let InstanceField::ElementId { id: type_id, .. } =
                one(mvp::TYPE_ID_FIELD)?
            else {
                return None;
            };
            (*type_id > 0).then_some((id, *type_id))
        })
        .collect();
    if types.is_empty() {
        return;
    }
    let ids: BTreeSet<u32> = types.keys().copied().collect();
    let native_ids: BTreeSet<u64> = ids.iter().map(|&id| u64::from(id)).collect();
    let (Ok(native), Ok(lines), Ok(arcs)) = (
        crate::native_walls::native_walls(rf, &native_ids),
        crate::partition_beam_axes::scan_strict_wall_lines(rf, 2023, &ids),
        crate::partition_compound_structure::scan_wall_arcs(rf, 2023, &ids),
    ) else {
        return;
    };
    for (id, type_id) in types {
        if arcs.contains_key(&id) {
            continue;
        }
        let Some(own) = native.get(&u64::from(id)) else {
            continue;
        };
        if own.type_id != Some(u64::from(type_id)) || own.cross_section != Some(1) {
            continue;
        }
        let Some(framed) = lines.get(&id) else {
            continue;
        };
        let (a, b) = (framed.start(), framed.end());
        let Some(length) =
            confirmed_2023_location_length((own.start, own.end), ([a[0], a[1]], [b[0], b[1]]))
        else {
            continue;
        };
        if let Some(observation) = alternative(
            "native_2023_own_location_curve_length",
            "Length",
            length * FT,
            "m",
            "current_swall_and_framed_partition_location_line_agreement",
        ) {
            // This name must remain distinct from every automatic recovery
            // producer's accepted alternatives. The report also checks
            // unique IFC tags and emits it only when Length is missing.
            evidence.entry(id).or_default().push(observation);
        }
    }
}

#[cfg(test)]
#[test]
fn location_review_requires_matching_endpoints_not_just_length() {
    let line = ([2., 3.], [2., 13.]);
    assert_eq!(confirmed_2023_location_length(line, line), Some(10.));
    assert_eq!(
        confirmed_2023_location_length(line, (line.1, line.0)),
        Some(10.)
    );
    assert_eq!(
        confirmed_2023_location_length(line, ([3., 3.], [3., 13.])),
        None
    );
    assert_eq!(
        confirmed_2023_location_length(line, ([2., 4.], [2., 14.])),
        None
    );
    assert_eq!(
        confirmed_2023_location_length(line, ([2., 3.], [2., 13.01])),
        None
    );
    assert_eq!(
        confirmed_2023_location_length(line, ([f64::NAN, 3.], line.1)),
        None
    );
    assert_eq!(
        confirmed_2023_location_length((line.0, line.0), (line.0, line.0)),
        None
    );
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
    pub ifc_global_id_source: &'static str,
    pub ifc_class: String,
    pub geometry_source: Option<String>,
    pub bounding_box_approximation: bool,
    pub quantities: BTreeMap<String, Quantity>,
    pub missing_fields: Vec<&'static str>,
    pub review_alternatives: Vec<Alternative>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub native_dimension_parameters: Vec<NativeDimensionParameter>,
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
    pub native_dimension_parameter_read: &'static str,
    pub elements: Vec<ElementTakeoff>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub recovered_quantities: Vec<super::bimcollect_quantity_recovery::RecoveryEntry>,
    /// Source-qualified existing-field corrections, distinct from new Qto.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub corrected_quantities: Vec<super::m34_modern_slab_recovery::CorrectionEntry>,
    /// Disproved existing provisional Qto; none replaced or promoted.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub suppressed_quantities: Vec<super::m34_modern_slab_recovery::SuppressionEntry>,
    /// A bounded modern-slab source census could not complete. No correction
    /// or new slab quantity from that pass was applied.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub modern_slab_quantity_scope_refusal: Option<&'static str>,
    /// Native physical measurements kept apart from exporter-specific Qto.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub supplemental_review_quantities: Vec<super::bimcollect_quantity_recovery::RecoveryEntry>,
    /// Review geometry ownership, not estimating rows or quantities.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub terrain_review: Option<super::terrain_review_sidecars::TerrainReviewReport>,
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
        "IFCCOVERING" => ("Qto_CoveringBaseQuantities", &["GrossArea"]),
        "IFCSPACE" => (
            "Qto_SpaceBaseQuantities",
            &["Height", "GrossFloorArea", "NetFloorArea", "GrossVolume", "NetVolume"],
        ),
        "IFCSTAIRFLIGHT" => ("Qto_StairFlightBaseQuantities", &["Length", "NetVolume"]),
        "IFCRAMPFLIGHT" => ("Qto_RampFlightBaseQuantities", &["Width", "NetVolume"]),
        "IFCRAILING" => ("Qto_RailingBaseQuantities", &["Length"]),
        "IFCCURTAINWALL" => ("Qto_CurtainWallQuantities", &["Length"]),
        "IFCPLATE" => ("Qto_PlateBaseQuantities", &["Width", "NetVolume"]),
        "IFCPIPESEGMENT" => (
            "Qto_PipeSegmentBaseQuantities",
            &["Length", "GrossCrossSectionArea", "OuterSurfaceArea"],
        ),
        "IFCDUCTSEGMENT" => ("Qto_DuctSegmentBaseQuantities", &["Length"]),
        "IFCBUILDINGELEMENTPROXY" => ("Qto_BuildingElementProxyQuantities", &["NetVolume"]),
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
pub(crate) fn report(
    model: &IfcModel,
    native: &NativeEvidence,
    native_dimensions: &NativeDimensionRead,
) -> TakeoffReport {
    let placements = step_writer::placements(model);
    let mut global_ids = step_writer::element_global_ids(model);
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    let mut explicit_void_hosts = BTreeSet::new();
    let mut tag_counts = BTreeMap::<&str, usize>::new();
    for (index, entity) in model.entities.iter().enumerate() {
        if super::terrain_review_sidecars::is_review_occurrence(model, index) {
            continue;
        }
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
        schema_version: 4,
        native_dimension_parameter_read: native_dimensions.status,
        basis: "BIMCollect estimating profile; expected fields are review targets, not IFC requirements",
        quantity_source: "exported IFC Qto; alternatives are separate and never automatically substituted",
        coverage_by_class: BTreeMap::new(),
        elements: Vec::new(),
        recovered_quantities: Vec::new(),
        corrected_quantities: Vec::new(),
        suppressed_quantities: Vec::new(),
        modern_slab_quantity_scope_refusal: None,
        supplemental_review_quantities: Vec::new(),
        terrain_review: super::terrain_review_sidecars::for_model(model),
    };
    for (index, entity) in model.entities.iter().enumerate() {
        if super::terrain_review_sidecars::is_review_occurrence(model, index) {
            continue;
        }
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
        let native_dimension_parameters = if matches!(ifc_type.as_str(), "IFCDOOR" | "IFCWINDOW") {
            type_guid
                .as_deref()
                .filter(|tag| tag_counts.get(tag) == Some(&1))
                .and_then(|tag| tag.parse::<u32>().ok())
                .and_then(|id| native_dimensions.by_id.get(&id))
                .cloned()
                .unwrap_or_default()
        } else {
            Vec::new()
        };
        review_alternatives.extend(
            native_dimension_alternatives(&native_dimension_parameters)
                .into_iter()
                .filter(|v| missing_fields.contains(&v.candidate_for)),
        );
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
            ifc_global_id: global_ids[index].take(),
            ifc_global_id_source: if model.global_ids.elements.contains_key(&index) {
                "revit_or_revit_derived_guid"
            } else {
                "generated_ifc_guid"
            },
            ifc_class: ifc_type.clone(),
            geometry_source,
            bounding_box_approximation,
            quantities,
            missing_fields,
            review_alternatives,
            native_dimension_parameters,
            diagnostics,
            conflicting_fields,
        });
    }
    out
}

#[cfg(test)]
mod native_dimension_tests {
    use super::*;
    use crate::graph_value::Fv;
    use crate::research::native_element_parameters::parameter;

    fn builtin(id: i64, source: i64, level: ParameterLevel, feet: f64) -> ElementParameter {
        let class = if level == ParameterLevel::Type {
            "FamilySymbol"
        } else {
            "FamilyInstance"
        };
        let mut p = parameter(id, "Double", &Fv::F64(feet), None, source, class);
        p.level = level;
        p
    }

    #[test]
    fn builtin_nominal_width_height_are_native_si_evidence() {
        let w = opening_dimension(
            10,
            Some(20),
            &builtin(-1001301, 20, ParameterLevel::Type, 3.0),
        )
        .unwrap();
        let h = opening_dimension(
            10,
            Some(20),
            &builtin(-1001300, 20, ParameterLevel::Type, 7.0),
        )
        .unwrap();
        assert_eq!(w.identity_basis, "native_and_model_type_id");
        assert_eq!(w.quantity.value, 3.0 * FT);
        assert_eq!(w.raw_value_feet, 3.0);
        let candidates = native_dimension_alternatives(&[w, h]);
        assert_eq!(candidates.len(), 3);
        assert_eq!(candidates[2].candidate_for, "Area");
        assert!((candidates[2].quantity.value - 21.0 * FT * FT).abs() < 1e-12);
        assert!(candidates.iter().all(|v| v.review_required));
    }

    #[test]
    fn rejects_rough_wrong_id_wrong_source_or_invalid_units() {
        assert!(
            opening_dimension(
                10,
                Some(20),
                &builtin(-1001305, 20, ParameterLevel::Type, 3.0)
            )
            .is_none()
        );
        assert!(
            opening_dimension(
                10,
                Some(21),
                &builtin(-1001301, 20, ParameterLevel::Type, 3.0)
            )
            .is_none()
        );
        assert!(
            opening_dimension(
                10,
                Some(20),
                &builtin(-1001301, 20, ParameterLevel::Instance, 3.0)
            )
            .is_none()
        );
        for feet in [0.0, -2.0, f64::INFINITY, f64::NAN] {
            assert!(
                opening_dimension(
                    10,
                    Some(20),
                    &builtin(-1001300, 20, ParameterLevel::Type, feet)
                )
                .is_none()
            );
        }
        let mut p = builtin(-1001300, 10, ParameterLevel::Instance, 7.0);
        p.si_unit = Some("m2");
        assert!(opening_dimension(10, None, &p).is_none());
        p.si_unit = Some("m");
        p.si_value = Some(7.0);
        assert!(opening_dimension(10, None, &p).is_none());
    }

    #[test]
    fn never_mixes_source_records_for_nominal_area() {
        let w =
            opening_dimension(10, None, &builtin(-1001301, 20, ParameterLevel::Type, 3.0)).unwrap();
        assert_eq!(w.identity_basis, "native_master_symbol_only");
        let h = opening_dimension(
            10,
            None,
            &builtin(-1001300, 10, ParameterLevel::Instance, 7.0),
        )
        .unwrap();
        assert_eq!(h.identity_basis, "native_instance_id");
        let candidates = native_dimension_alternatives(&[w, h]);
        assert_eq!(candidates.len(), 2);
    }
}
