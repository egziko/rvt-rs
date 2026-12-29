//! Opt-in missing-only 2019/2020 quantity evidence, measured during an
//! isolated quantity-only Saved graphics pass. A record box is not a wall quantity: the
//! complete native own solid must independently prove every face of its
//! rectangular plan, its width, height, volume and a closed connected shell.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    entities::{Extrusion, IfcEntity, PropertySet, PropertyValue},
    mesh_wall_quantities::{Triangle, one_piece_volume},
};
use crate::{
    native_saved_mesh::GraphicsMeshes,
    vector_math::{cross, dot, sub},
};
use std::collections::BTreeMap;
const QTO: &str = "Qto_WallBaseQuantities";
const FT: f64 = 0.3048;
const PLAN_TOL_FT: f64 = 2e-4;
const PLANE_TOL_FT: f64 = 1e-5;
const REL_TOL: f64 = 0.0005;
fn positive(v: f64) -> bool {
    v.is_finite() && v > 0.0
}
fn near(a: f64, b: f64) -> bool {
    positive(a) && positive(b) && (a - b).abs() <= PLAN_TOL_FT
}
fn near_area(a: f64, b: f64, scale: f64) -> bool {
    positive(a) && positive(b) && (a - b).abs() <= (PLAN_TOL_FT * scale).min(REL_TOL * a.min(b))
}
fn near_volume(a: f64, b: f64) -> bool {
    positive(a) && positive(b) && (a - b).abs() <= REL_TOL * a.min(b)
}

/// Exact proof from actual triangles in the wall's local frame. Merely
/// enclosing the shape in a box cannot pass: every triangle must occupy
/// exactly one of the six boundary planes, each plane must have its full
/// measured area, and welded directed edges must form one closed solid.
fn rectangular_shell(body: &Extrusion, width: f64, triangles: &[Triangle]) -> Option<(f64, f64)> {
    let dims = [body.width_feet, body.depth_feet, body.height_feet];
    if body.profile_override.is_some()
        || !dims.into_iter().chain([width]).all(positive)
        || triangles.is_empty()
        || triangles.len() > 250_000
    {
        return None;
    }
    let length = match (near(dims[0], width), near(dims[1], width)) {
        (true, false) if dims[1] > width => dims[1],
        (false, true) if dims[0] > width => dims[0],
        _ => return None,
    };
    let mut low = [f64::INFINITY; 3];
    let mut high = [f64::NEG_INFINITY; 3];
    for &(a, b, c) in triangles {
        for p in [a, b, c] {
            for i in 0..3 {
                if !p[i].is_finite() || p[i].abs() > 1e9 {
                    return None;
                }
                low[i] = low[i].min(p[i]);
                high[i] = high[i].max(p[i]);
            }
        }
    }
    if !(0..3).all(|i| near(high[i] - low[i], dims[i])) {
        return None;
    }
    let mut areas = [[0.; 2]; 3];
    for &(a, b, c) in triangles {
        let n = cross(sub(b, a), sub(c, a));
        let area = 0.5 * dot(n, n).sqrt();
        if !positive(area) {
            return None;
        }
        let mut face = None;
        for i in 0..3 {
            for (j, at) in [low[i], high[i]].into_iter().enumerate() {
                if [a, b, c]
                    .into_iter()
                    .all(|p| (p[i] - at).abs() <= PLANE_TOL_FT)
                {
                    if face.replace((i, j)).is_some() {
                        return None;
                    }
                }
            }
        }
        let (i, j) = face?;
        areas[i][j] += area;
    }
    for i in 0..3 {
        let a = dims[(i + 1) % 3];
        let b = dims[(i + 2) % 3];
        if !areas[i]
            .into_iter()
            .all(|measured| near_area(measured, a * b, a + b))
        {
            return None;
        }
    }
    if !near_volume(one_piece_volume(triangles)?, dims.into_iter().product()) {
        return None;
    }
    Some((length, dims[0] * dims[1]))
}

/// Called only after a quantity-only Saved graphics pass. Unknown unbounded
/// faces are refused; the two observed retired native ends are admissible
/// only with exact source classifier evidence and a complete closed shell.
/// All decoder diagnostics, hidden or foreign primitives are refused.
/// View-profile selection counters do not mean a missing face when the actual
/// saved owner proves the full closed rectangle on all six boundary planes.
pub(super) fn read_native_plan(
    model: &IfcModel,
    index: usize,
    id: u32,
    meshes: &GraphicsMeshes,
    opened: bool,
) -> Option<[f64; 9]> {
    if opened
        || model.body_pieces.contains_key(&index)
        || meshes.has_collapsed_ruled_profile
        || !matches!(meshes.unbounded_faces, 0 | 2)
        || meshes.quantity_auxiliary_faces != meshes.unbounded_faces
        || meshes.empty_trim_faces != 0
        || meshes.excluded_rendered_assets != 0
        || meshes.primitives.is_empty()
        || !meshes.diagnostics.is_empty()
        || meshes
            .primitives
            .iter()
            .any(|p| p.source_owner_id.is_some() || p.hidden || p.filtered)
    {
        return None;
    }
    let IfcEntity::BuildingElement {
        ifc_type,
        type_guid: Some(tag),
        extrusion: Some(body),
        solid_shape: None,
        representation_map_index: None,
        property_set: Some(source),
        rotation_radians,
        ..
    } = model.entities.get(index)?
    else {
        return None;
    };
    if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE")
        || tag.parse::<u32>().ok() != Some(id)
    {
        return None;
    }
    let layers = model.element_layers.get(&id)?;
    if layers.stacked {
        return None;
    }
    let [layer] = layers.layers.as_slice() else {
        return None;
    };
    let mut sources = source.properties.iter().filter(|p| p.name == "BodySource");
    if !matches!(sources.next().map(|p|&p.value),Some(PropertyValue::Text(s)) if matches!(s.as_str(),super::export_content::RECORD_BBOX_BODY_SOURCE|super::export_content::WALL_CENTRELINE_BODY_SOURCE|crate::element_record_wall_joins::WALL_BODY_JOIN_TRIMMED))
        || sources.next().is_some()
    {
        return None;
    }
    let turn = rotation_radians.unwrap_or(0.0);
    if !turn.is_finite() {
        return None;
    }
    let (sin, cos) = (-turn).sin_cos();
    let local = |[x, y, z]: [f64; 3]| [x * cos - y * sin, x * sin + y * cos, z];
    let mut triangles = Vec::new();
    for primitive in &meshes.primitives {
        // Older saved meshes already carry their actual native winding;
        // local_mesh exports that winding, rather than rewinding triangles
        // against the sometimes differing saved normal metadata. Require
        // all source indices to exist and prove the raw directed shell below.
        for tri in &primitive.triangles {
            let [a, b, c] = tri.map(|i| primitive.vertices.get(i as usize).copied());
            let (a, b, c) = (local(a?), local(b?), local(c?));
            triangles.push((a, b, c));
            if triangles.len() > 250_000 {
                return None;
            }
        }
    }
    let (length, footprint) = rectangular_shell(body, layer.width_feet, &triangles)?;
    // Reuse the model's opt-in transient cache's existing area and length
    // slots; all other values remain unavailable. Modern wall recovery
    // predicates therefore cannot mistake this for a held-volume witness.
    let mut values = [0.; 9];
    values[6] = footprint;
    values[7] = length;
    Some(values)
}

fn held_length(set: &PropertySet, name: &str) -> Option<f64> {
    let mut rows = set.properties.iter().filter(|p| p.name == name);
    let v = match rows.next()?.value {
        PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v) => v,
        _ => return None,
    };
    (rows.next().is_none() && positive(v)).then_some(v)
}
fn missing(set: &PropertySet, name: &str) -> bool {
    !set.properties.iter().any(|p| p.name == name)
}

pub(super) fn propose(model: &IfcModel) -> Vec<Proposal> {
    if !matches!(model.global_ids.revit_version, Some(2019 | 2020)) {
        return Vec::new();
    }
    let Some(evidence) = model.native_wall_quantity_evidence.as_ref() else {
        return Vec::new();
    };
    let mut sets = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e
            && set.name == QTO
        {
            sets.entry(*element).or_default().push(set);
        }
    }
    let mut out = Vec::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            extrusion: Some(body),
            solid_shape: None,
            representation_map_index: None,
            ..
        } = e
        else {
            continue;
        };
        if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE") {
            continue;
        }
        let Ok(id) = tag.parse::<u32>() else {
            continue;
        };
        let Some([0., 0., 0., 0., 0., 0., footprint, length, 0.]) = evidence.get(&id).copied()
        else {
            continue;
        };
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {
            continue;
        };
        let (Some(width), Some(height)) = (held_length(set, "Width"), held_length(set, "Height"))
        else {
            continue;
        };
        if !positive(length)
            || !near(height, body.height_feet)
            || !near_area(footprint, length * width, length + width)
        {
            continue;
        }
        if !missing(set, "Length") && !held_length(set, "Length").is_some_and(|v| near(v, length)) {
            continue;
        }
        if !missing(set, "GrossFootprintArea") {
            let mut rows = set
                .properties
                .iter()
                .filter(|p| p.name == "GrossFootprintArea");
            if !matches!(rows.next().map(|p|&p.value),Some(PropertyValue::AreaSquareFeet(v)) if near_area(*v,footprint,length+width))
                || rows.next().is_some()
            {
                continue;
            }
        }
        let mut fields = vec![
            ("Length", length * FT, "m"),
            ("GrossFootprintArea", footprint * FT * FT, "m2"),
        ];
        // The two measured 2019 East-wall rectangles have explicit unique
        // GrossSideArea and GrossVolume. Their actual closed native mesh
        // proves the face and volume exactly. The 2020 reference contains
        // duplicate NetSideArea and NetVolume keys; do not infer them.
        if model.global_ids.revit_version == Some(2019) {
            let side = length * height;
            let volume = footprint * height;
            // Conflicting or duplicate held rows are not evidence.
            if !missing(set, "GrossSideArea") {
                let mut rows = set.properties.iter().filter(|p| p.name == "GrossSideArea");
                if !matches!(rows.next().map(|p| &p.value), Some(PropertyValue::AreaSquareFeet(v)) if near_area(*v, side, length + height))
                    || rows.next().is_some()
                {
                    continue;
                }
            }
            if !missing(set, "GrossVolume") {
                let mut rows = set.properties.iter().filter(|p| p.name == "GrossVolume");
                if !matches!(rows.next().map(|p| &p.value), Some(PropertyValue::VolumeCubicFeet(v)) if near_volume(*v, volume))
                    || rows.next().is_some()
                {
                    continue;
                }
            }
            fields.extend([
                ("GrossSideArea", side * FT * FT, "m2"),
                ("GrossVolume", volume * FT * FT * FT, "m3"),
            ]);
        }
        for (field, value, unit) in fields {
            if missing(set, field) {
                out.push(Proposal {
                    element,
                    qto_set: QTO,
                    field,
                    value,
                    unit,
                    method: "legacy_wall_native_closed_rectangle_plan_confirmed",
                });
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    fn box_triangles() -> Vec<Triangle> {
        let v = [
            [0., 0., 0.],
            [10., 0., 0.],
            [10., 1., 0.],
            [0., 1., 0.],
            [0., 0., 6.],
            [10., 0., 6.],
            [10., 1., 6.],
            [0., 1., 6.],
        ];
        [
            [0, 2, 1],
            [0, 3, 2],
            [4, 5, 6],
            [4, 6, 7],
            [0, 1, 5],
            [0, 5, 4],
            [1, 2, 6],
            [1, 6, 5],
            [2, 3, 7],
            [2, 7, 6],
            [3, 0, 4],
            [3, 4, 7],
        ]
        .into_iter()
        .map(|[a, b, c]| (v[a], v[b], v[c]))
        .collect()
    }
    #[test]
    fn only_complete_rectangular_shell() {
        let body = Extrusion::rectangle(10., 1., 6.);
        let t = box_triangles();
        assert_eq!(rectangular_shell(&body, 1., &t), Some((10., 10.)));
        let mut bad = t.clone();
        bad.pop();
        assert!(rectangular_shell(&body, 1., &bad).is_none());
        let mut bad = t.clone();
        bad.push(t[0]);
        assert!(rectangular_shell(&body, 1., &bad).is_none());
        let mut bad = t.clone();
        bad[0].0[2] = 0.01;
        assert!(rectangular_shell(&body, 1., &bad).is_none());
        assert!(rectangular_shell(&body, 1.01, &t).is_none());
        assert!(rectangular_shell(&Extrusion::rectangle(10.1, 1., 6.), 1., &t).is_none());
        assert!(rectangular_shell(&body, f64::NAN, &t).is_none());
        let turn = t
            .into_iter()
            .map(|(a, b, c)| {
                let swap = |[x, y, z]: [f64; 3]| [y, x, z];
                (swap(a), swap(c), swap(b))
            })
            .collect::<Vec<_>>();
        assert_eq!(
            rectangular_shell(&Extrusion::rectangle(1., 10., 6.), 1., &turn),
            Some((10., 10.))
        );
    }
}
