//! Missing quantity proposals for Revit rooms and coverings.  The versioned
//! covering convention is intentionally not extrapolated to other releases,
//! and a room's gross volume is NOT interchangeable with its net volume.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::{self, Proposal},
    entities::{BrepTriangle, IfcEntity, PropertySet, PropertyValue},
    mesh_volume,
    step_writer::{self, Placement},
};
use crate::{
    RevitFile,
    native_document::{NATIVE_RELEASES, Options},
    native_saved_mesh::GraphicsMeshes,
    native_saved_scene::{GRAPH_VALUES, extract_at_detail},
};
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;
const SPACE: &str = "Qto_SpaceBaseQuantities";
const COVERING: &str = "Qto_CoveringBaseQuantities";

// Match mesh_volume::closed_mesh's weld tolerance (feet). Connectivity is
// also required: abs(sum(signed volume)) can otherwise silently subtract a
// disconnected shell wound the other way.
fn one_connected_volume(mesh: &GraphicsMeshes) -> Option<f64> {
    if !mesh.diagnostics.is_empty()
        || mesh.unbounded_faces > 0
        || mesh.rejected_filters > 0
        || mesh.excluded_visibility_branches > 0
        || mesh.empty_trim_faces > 0
        || !mesh_volume::all_faces_flat(&mesh.primitives)
    {
        return None;
    }
    let mut vertices = Vec::new();
    let mut triangles = Vec::new();
    let mut adjacency = BTreeMap::<[i64; 3], BTreeSet<[i64; 3]>>::new();
    for face in &mesh.primitives {
        // No symbol or hidden graphics substituting a room solid.
        if face.source_owner_id.is_some() || face.hidden || face.filtered {
            return None;
        }
        let base = u32::try_from(vertices.len()).ok()?;
        let key = |i: u32| -> Option<[i64; 3]> {
            let point = face.vertices.get(i as usize)?;
            if !point.iter().all(|v| v.is_finite() && v.abs() < 1e9) {
                return None;
            }
            Some(point.map(|v| (v / 1e-6).round() as i64))
        };
        for &[a, b, c] in &face.triangles {
            let [ka, kb, kc] = [key(a)?, key(b)?, key(c)?];
            if ka != kb && kb != kc && ka != kc {
                for (p, q) in [(ka, kb), (kb, kc), (kc, ka)] {
                    adjacency.entry(p).or_default().insert(q);
                    adjacency.entry(q).or_default().insert(p);
                }
            }
            triangles.push(BrepTriangle(
                base.checked_add(a)?,
                base.checked_add(b)?,
                base.checked_add(c)?,
            ));
        }
        vertices.extend_from_slice(&face.vertices);
    }
    let mut stack = vec![*adjacency.keys().next()?];
    let mut visited = BTreeSet::new();
    while let Some(key) = stack.pop() {
        if visited.insert(key) {
            stack.extend(adjacency.get(&key)?.iter().copied());
        }
    }
    if visited.len() != adjacency.len() {
        return None;
    }
    mesh_volume::closed_mesh_volume(&vertices, &triangles)
}

pub(super) fn propose(rf: &mut RevitFile, model: &IfcModel) -> Vec<Proposal> {
    let version = model.global_ids.revit_version.unwrap_or(0);
    // RE-294 and RE-296 were measured on these releases. Restrict recovery
    // rather than silently changing the conventions of any other exporter.
    if !matches!(version, 2024 | 2025) {
        return Vec::new();
    }
    let mut tags = BTreeMap::<&str, Vec<usize>>::new();
    let mut space_qtos = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for (i, entity) in model.entities.iter().enumerate() {
        match entity {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } => {
                tags.entry(tag).or_default().push(i);
            }
            IfcEntity::ElementPropertySet { element, set } if set.name == SPACE => {
                space_qtos.entry(*element).or_default().push(set);
            }
            _ => {}
        }
    }
    let mut out = Vec::new();
    // RE-294: Revit 2024 explicitly exports a covering's material layer
    // thickness as Width. Revit 2025/26 do not. Every 2024 candidate that
    // passed these pre-existing native placed-layer evidence gates was
    // independently matched in the M4 reference census (95 of 95).
    if version == 2024 {
        for row in bimcollect_quantity_recovery::supplemental(model) {
            if row.ifc_class != "IFCCOVERING"
                || row.qto_set != COVERING
                || row.field != "Width"
                || row.unit != "m"
                || row.method != "native_placed_layer_thickness_review"
            {
                continue;
            }
            let Some([element]) = tags.get(row.element_id.as_str()).map(Vec::as_slice) else {
                continue;
            };
            out.push(Proposal {
                element: *element,
                qto_set: COVERING,
                field: "Width",
                value: row.value,
                unit: "m",
                method: "revit_2024_native_placed_covering_layer_thickness",
            });
        }
    }

    // RE-297 section 3: a native Wall exported as a covering gets its
    // type's exact compound structure thickness. The checked type source
    // may be available on walls whose layer bands are unplaced (their
    // exterior normal was not read). Do not use the other thickness
    // source, which merely reads the bounding box's thin axis.
    if version == 2024 {
        for (tag, entries) in &tags {
            let [element] = entries.as_slice() else {
                continue;
            };
            let IfcEntity::BuildingElement {
                ifc_type,
                property_set: Some(set),
                ..
            } = &model.entities[*element]
            else {
                continue;
            };
            if ifc_type != "IFCCOVERING" || tag.parse::<u32>().ok().filter(|id| *id > 0).is_none() {
                continue;
            }
            let unique = |wanted: &str| {
                let mut rows = set.properties.iter().filter(|p| p.name == wanted);
                let property = rows.next()?;
                rows.next().is_none().then_some(&property.value)
            };
            if !matches!(unique("RevitClass"), Some(PropertyValue::Text(class)) if matches!(class.as_str(), "Wall" | "SWall"))
                || !matches!(
                    unique("ThicknessResolved"),
                    Some(PropertyValue::Boolean(true))
                )
                || !matches!(unique("ThicknessSource"), Some(PropertyValue::Text(source))
                    if source == super::export_content::WALL_TYPE_THICKNESS_SOURCE)
            {
                continue;
            }
            let Some(PropertyValue::LengthFeet(feet) | PropertyValue::PositiveLengthFeet(feet)) =
                unique("Thickness")
            else {
                continue;
            };
            if !feet.is_finite() || *feet <= 0.0 {
                continue;
            }
            let agrees =
                |other: f64| other.is_finite() && other > 0.0 && (other - *feet).abs() <= 1e-3;
            // A separately read layer band list, when present, must be
            // a wall's own list and agree with the exact native type field.
            let disagreement = tag
                .parse::<u32>()
                .ok()
                .and_then(|id| model.element_layers.get(&id))
                .is_some_and(|layers| {
                    layers.stacked
                        || layers.layers.is_empty()
                        || layers
                            .layers
                            .iter()
                            .any(|l| !l.width_feet.is_finite() || l.width_feet <= 0.0)
                        || !agrees(layers.layers.iter().map(|l| l.width_feet).sum())
                });
            if disagreement {
                out.retain(|p| !(p.element == *element && p.field == "Width"));
                continue;
            }
            if let Some(held) = out
                .iter()
                .find(|p| p.element == *element && p.field == "Width")
            {
                if !agrees(held.value / FT) {
                    out.retain(|p| !(p.element == *element && p.field == "Width"));
                }
                continue;
            }
            out.push(Proposal {
                element: *element,
                qto_set: COVERING,
                field: "Width",
                value: *feet * FT,
                unit: "m",
                method: "revit_2024_native_wall_covering_compound_type_thickness",
            });
        }
    }

    // RE-296 section 6: Revit 2025 explicitly writes the three floor
    // and ceiling area quantities, each the room outline's area where
    // the room is a verified unvoided native prism. The matching 2024
    // exporter writes none of these, and we don't extrapolate the rule.
    if version == 2025 {
        for row in bimcollect_quantity_recovery::supplemental(model) {
            if row.ifc_class != "IFCSPACE"
                || row.qto_set != SPACE
                || !matches!(
                    row.field,
                    "GrossFloorArea" | "NetFloorArea" | "GrossCeilingArea"
                )
                || row.unit != "m2"
                || row.method != "unvoided_native_room_prism_outline_area_review"
            {
                continue;
            }
            let Some([element]) = tags.get(row.element_id.as_str()).map(Vec::as_slice) else {
                continue;
            };
            out.push(Proposal {
                element: *element,
                qto_set: SPACE,
                field: row.field,
                value: row.value,
                unit: "m2",
                method: "revit_2025_unvoided_native_room_prism_outline_area",
            });
        }
    }

    // RE-296: Revit's NetVolume on a room is the volume of its stored
    // closed solid, not floor-plan area times a bounding-box height.
    // The existing default reader covers rooms whose native solid is a
    // prism. For missing cases try only the room's own complete, flat,
    // connected, oriented native saved solid directly by ElementId.
    let placements = step_writer::placements(model);
    let mut rooms = BTreeMap::new();
    for (tag, entries) in tags {
        let [element] = entries.as_slice() else {
            continue;
        };
        let IfcEntity::BuildingElement {
            ifc_type,
            property_set: Some(set),
            ..
        } = &model.entities[*element]
        else {
            continue;
        };
        if ifc_type != "IFCSPACE"
            || set.name == SPACE
            || !matches!(
                placements.get(*element),
                Some(Some(Placement::OnStorey(_) | Placement::InBuilding))
            )
            || !set.properties.iter().any(|p| {
                p.name == "SpaceKind" && matches!(&p.value, PropertyValue::Text(v) if v == "room")
            })
            || space_qtos.get(element).is_some_and(|sets| {
                sets.len() != 1 || sets[0].properties.iter().any(|p| p.name == "NetVolume")
            })
        {
            continue;
        }
        if let Ok(id) = tag.parse::<u32>() {
            if id > 0 {
                rooms.insert(u64::from(id), *element);
            }
        }
    }
    if rooms.is_empty() {
        return out;
    }
    let options = Options {
        selected_ids: rooms.keys().copied().collect(),
        releases: NATIVE_RELEASES,
        max_graph_values: GRAPH_VALUES,
        max_graph_objects: 1_000_000,
        ..Options::default()
    };
    if let Ok(scene) = extract_at_detail(rf, &options, 3) {
        let mut counts = BTreeMap::<u64, usize>::new();
        for native in &scene.elements {
            *counts.entry(native.identity.element_id).or_default() += 1;
        }
        for native in &scene.elements {
            let id = native.identity.element_id;
            if native.id != id
                || counts.get(&id) != Some(&1)
                || native.status != "decoded_saved_graphics"
            {
                continue;
            }
            let Some(&element) = rooms.get(&id) else {
                continue;
            };
            let Some(volume) = one_connected_volume(&native.meshes) else {
                continue;
            };
            out.push(Proposal {
                element,
                qto_set: SPACE,
                field: "NetVolume",
                value: volume * FT * FT * FT,
                unit: "m3",
                method: "closed_native_room_saved_graphics_volume",
            });
        }
    }
    out
}
