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
/// from Revit exports that are known to write unscaled feet in millimetre
/// projects (RE-235/294/298).
pub(crate) fn propose(
    model: &IfcModel,
    native_dimensions: &NativeDimensionRead,
    _native: &NativeEvidence,
    revit_version: u32,
) -> Vec<Proposal> {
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
            // Compound floor quantities are limited to the native level
            // extrusion path; richer solid bodies are not assumed level.
            if solid_shape.is_none() {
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
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ifc::{bimcollect_takeoff::Quantity, entities::Property};
    use crate::research::native_element_parameters::ParameterLevel;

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
