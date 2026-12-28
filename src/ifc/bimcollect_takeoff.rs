//! Opt-in estimating evidence. Preserve upstream IFC Qto semantics: missing
//! values remain missing. Alternatives are separately named, SI-normalised
//! observations from decoded RVT records or an explicitly derived equivalent.

use super::{
    IfcModel,
    entities::{IfcEntity, PropertySet, PropertyValue},
    step_writer::{self, Placement},
};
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
                "decoded_type_parameters",
            );
        }
        if let Some(size) = mvp::cut_loop_size_from_fields(&element.fields) {
            push_opening_size(
                &mut values,
                size,
                "opening_profile_width",
                "opening_profile_height",
                "decoded_cut_loop",
            );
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
    source: &'static str,
) {
    if let Some(v) = alternative(wn, "Width", dimensions[0] * FT, "m", source) {
        out.push(v);
    }
    if let Some(v) = alternative(hn, "Height", dimensions[1] * FT, "m", source) {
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
    for entity in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = entity {
            sets.entry(*element).or_default().push(set);
        }
    }
    let mut out = TakeoffReport {
        schema_version: 1,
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
        if let Some(values) = type_guid
            .as_ref()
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
        if matches!(ifc_type.as_str(), "IFCMEMBER" | "IFCBEAM" | "IFCCOLUMN")
            && missing_fields.contains(&"CrossSectionArea")
        {
            if let (Some(v), Some(l)) = (quantities.get("NetVolume"), quantities.get("Length"))
                && l.value > 0.0
            {
                if let Some(value) = alternative(
                    "volume_equivalent_cross_section_area",
                    "CrossSectionArea",
                    v.value / l.value,
                    "m2",
                    "derived_net_volume_divided_by_length",
                ) {
                    review_alternatives.push(value);
                }
            }
        }
        let geometry_source = text_property(property_set.as_ref(), "BodySource");
        let bounding_box_approximation = geometry_source.as_deref().is_some_and(|v| {
            v == super::export_content::RECORD_BBOX_BODY_SOURCE
                || v == super::export_content::BEAM_BOX_BODY_SOURCE
        });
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
        });
    }
    out
}
