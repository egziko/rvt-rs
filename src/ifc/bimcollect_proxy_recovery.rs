//! Revit 2024/25/27 proxy faces: when the existing native saved-mesh pass
//! established that every actual face is planar and wrote a NetVolume from
//! the closed mesh, independently measure the same solid's surface. This is
//! not a box-area estimate and does not synthesize surfaces for proxy meshes
//! whose source is not proved or whose independent shells cannot be proved
//! strictly separated.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    entities::{IfcEntity, PropertySet, PropertyValue, SolidShape},
    mesh_volume::{closed_connected_mesh_surface, closed_disjoint_mesh_surface},
};
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;
const QTO: &str = "Qto_BuildingElementProxyQuantities";

pub(super) fn propose(model: &IfcModel) -> Vec<Proposal> {
    if !matches!(model.global_ids.revit_version, Some(2024 | 2025 | 2027)) {
        return Vec::new();
    }
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    let mut void_hosts = BTreeSet::new();
    for e in &model.entities {
        match e {
            IfcEntity::ElementPropertySet { element, set } if set.name == QTO => {
                sets.entry(*element).or_default().push(set);
            }
            IfcEntity::VoidOpening { host, .. }
            | IfcEntity::HostedCutOpening { host, .. }
            | IfcEntity::WallProfileOpening { host, .. }
            | IfcEntity::WallCutOpening { host, .. }
            | IfcEntity::BuildingElement {
                host_element_index: Some(host),
                ..
            } => {
                void_hosts.insert(*host);
            }
            _ => {}
        }
    }
    let mut out = Vec::new();
    for (&element, rows) in &sets {
        let [qto] = rows.as_slice() else {
            continue;
        };
        if qto.properties.iter().any(|p| p.name == "NetSurfaceArea") {
            continue;
        }
        let mut volumes = qto.properties.iter().filter(|p| p.name == "NetVolume");
        let Some(PropertyValue::VolumeCubicFeet(held)) = volumes.next().map(|v| &v.value) else {
            continue;
        };
        if volumes.next().is_some() || !held.is_finite() || *held <= 0.0 {
            continue;
        }
        let Some(IfcEntity::BuildingElement {
            ifc_type,
            property_set: Some(set),
            host_element_index: None,
            representation_map_index: None,
            solid_shape:
                Some(SolidShape::TriangulatedFaceSet {
                    vertices_feet,
                    triangles,
                }),
            ..
        }) = model.entities.get(element)
        else {
            continue;
        };
        if ifc_type != "IFCBUILDINGELEMENTPROXY"
            || void_hosts.contains(&element)
            || model.body_pieces.contains_key(&element)
            || model.opening_cuts.contains_key(&element)
            || model.opening_solids.contains_key(&element)
        {
            continue;
        }
        let mut sources = set.properties.iter().filter(|p| p.name == "BodySource");
        if !matches!(sources.next().map(|p| &p.value), Some(PropertyValue::Text(s)) if s == super::saved_meshes::SAVED_MESH_BODY_SOURCE)
            || sources.next().is_some()
        {
            continue;
        }
        let (area, volume, method) = if let Some((area, volume)) =
            closed_connected_mesh_surface(vertices_feet, triangles)
        {
            (
                area,
                volume,
                "native_proxy_closed_planar_surface_with_held_volume",
            )
        } else if let Some((area, volume)) = closed_disjoint_mesh_surface(vertices_feet, triangles)
        {
            (
                area,
                volume,
                "native_proxy_disjoint_closed_planar_surfaces_with_held_volume",
            )
        } else {
            continue;
        };
        // The only default proxy NetVolume writer is the flat-face saved-mesh
        // pass in saved_meshes::add_mesh_volumes. Corroborate it against exactly
        // the emitted mesh, rejecting modified, folded or region-split bodies
        // whose measured volume no longer agrees with the actual whole faces.
        if (volume - held).abs() > 1e-6 * volume.min(*held) {
            continue;
        }
        out.push(Proposal {
            element,
            qto_set: QTO,
            field: "NetSurfaceArea",
            value: area * FT * FT,
            unit: "m2",
            method,
        });
    }
    out
}
