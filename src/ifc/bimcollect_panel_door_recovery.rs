//! The exceptional case of a system curtain panel exported as an IfcDoor:
//! its missing dimensions can be measured from the complete rectangular
//! panel itself. No standard frame/leaf door has this treatment.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    bimcollect_takeoff::NativeDimensionRead,
    entities::{IfcEntity, PropertyValue, SolidShape},
    mesh_volume::{box_plan_width, closed_mesh_volume, native_prism_section_area},
};
use crate::{RevitFile, partition_element_records as per};
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;
const QTO: &str = "Qto_DoorBaseQuantities";

pub(super) fn propose(
    rf: &mut RevitFile,
    model: &IfcModel,
    dimensions: &NativeDimensionRead,
) -> Vec<Proposal> {
    let Some(2024 | 2025) = model.global_ids.revit_version else {
        return Vec::new();
    };
    let written: BTreeSet<_> = model
        .entities
        .iter()
        .filter_map(|e| match e {
            IfcEntity::ElementPropertySet { element, set } if set.name == QTO => Some(*element),
            _ => None,
        })
        .collect();
    let mut candidates = BTreeMap::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(set),
            host_element_index: None,
            representation_map_index: None,
            solid_shape:
                Some(SolidShape::TriangulatedFaceSet {
                    vertices_feet,
                    triangles,
                }),
            rotation_radians,
            ..
        } = e
        else {
            continue;
        };
        if ifc_type!="IFCDOOR" || written.contains(&element)
            || model.filler_sizes.contains_key(&element)
            || model.opening_cuts.contains_key(&element)
            || model.opening_solids.contains_key(&element)
            || model.body_pieces.contains_key(&element)
            || !set.properties.iter().any(|p|p.name=="BodySource" && matches!(&p.value,PropertyValue::Text(s) if s==super::saved_meshes::SAVED_MESH_BODY_SOURCE))
        {continue}
        let Ok(id) = tag.parse::<u32>() else { continue };
        if dimensions.by_id.contains_key(&id) {
            continue;
        }
        let Some(volume) = closed_mesh_volume(vertices_feet, triangles) else {
            continue;
        };
        // The rectangle must be a single closed connected solid, not several
        // touching boxes or a proportional estimate from its bounding box.
        if native_prism_section_area(vertices_feet, triangles, [0.0, 0.0, 1.0]).is_none() {
            continue;
        }
        let Some(width) = box_plan_width(vertices_feet, triangles, volume) else {
            continue;
        };
        let mut lo = [f64::INFINITY; 3];
        let mut hi = [f64::NEG_INFINITY; 3];
        let mut world_lo = [f64::INFINITY; 3];
        let mut world_hi = [f64::NEG_INFINITY; 3];
        let (s, c) = rotation_radians.unwrap_or(0.0).sin_cos();
        for &p in vertices_feet {
            let world = [c * p[0] - s * p[1], s * p[0] + c * p[1], p[2]];
            for j in 0..3 {
                lo[j] = lo[j].min(p[j]);
                hi[j] = hi[j].max(p[j]);
                world_lo[j] = world_lo[j].min(world[j]);
                world_hi[j] = world_hi[j].max(world[j]);
            }
        }
        let [dx, dy, height] = std::array::from_fn(|j| hi[j] - lo[j]);
        if !height.is_finite()
            || height <= 0.0
            || dx.min(dy) > 0.25 * width
            || dx.min(dy) > 0.25 * height
        {
            continue;
        }
        let world_dims: [f64; 3] = std::array::from_fn(|j| world_hi[j] - world_lo[j]);
        candidates.insert(id, (element, width, height, world_dims));
    }
    if candidates.is_empty() {
        return Vec::new();
    }
    // Native signed category, not a display name or IFC classification (the
    // latter is an override on these panels, and cannot identify them).
    let Ok(ids) = crate::elem_table::cached_declared_ids(rf) else {
        return Vec::new();
    };
    let Ok(records) = per::scan_category_records(
        rf,
        model.global_ids.revit_version.unwrap_or(0),
        per::OST_CURTAIN_WALL_PANELS,
        &ids,
    ) else {
        return Vec::new();
    };
    let mut by_id = BTreeMap::<u32, Vec<_>>::new();
    for r in records.into_iter().filter(|r| {
        r.is_exported_instance() && r.has_volume() && candidates.contains_key(&r.element_id)
    }) {
        by_id.entry(r.element_id).or_default().push(r);
    }
    let mut out = Vec::new();
    for (id, (element, width, height, world_dims)) in candidates {
        let Some(rs) = by_id.get(&id) else { continue };
        // All matching source category records must corroborate the shape's
        // actual extents independently of the saved mesh.
        if !rs.iter().all(|r| {
            (0..3).all(|j| (r.bbox_feet[j + 3] - r.bbox_feet[j] - world_dims[j]).abs() <= 0.001)
        }) {
            continue;
        }
        for (field, value, unit) in [
            ("Width", width * FT, "m"),
            ("Height", height * FT, "m"),
            ("Area", width * height * FT * FT, "m2"),
        ] {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field,
                value,
                unit,
                method: "native_curtain_panel_closed_rectangular_face",
            });
        }
    }
    out
}
