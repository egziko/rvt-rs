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

// A distinct, narrow 2019 single-mitre witness. The four same-save reference
// walls have a straight plan with one perpendicular end and one end at the
// measured 30-degree mitre. Recover cap area and closed volume only, not
// centreline, joined axis, side area, or any multi-layer semantics.
pub(super) const MITRE_METHOD: &str = "legacy_wall_native_closed_single_mitre_plan_confirmed";
const WELD_FT: f64 = 1e-6;
type PlanPoint = [f64; 2];
type PlanKey = [i64; 2];

fn plan_key(p: PlanPoint) -> PlanKey {
    p.map(|v| (v / WELD_FT).round() as i64)
}
fn xy(p: [f64; 3]) -> PlanPoint {
    [p[0], p[1]]
}
fn delta(a: PlanPoint, b: PlanPoint) -> PlanPoint {
    [a[0] - b[0], a[1] - b[1]]
}
fn cross2(a: PlanPoint, b: PlanPoint) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}
fn dot2(a: PlanPoint, b: PlanPoint) -> f64 {
    a[0] * b[0] + a[1] * b[1]
}
fn norm2(a: PlanPoint) -> f64 {
    a[0].hypot(a[1])
}
fn segment_contains(a: PlanPoint, b: PlanPoint, p: PlanPoint) -> bool {
    let ab = delta(b, a);
    let ap = delta(p, a);
    let len = norm2(ab);
    positive(len)
        && cross2(ab, ap).abs() <= PLANE_TOL_FT * len
        && (-PLANE_TOL_FT * len..=len * len + PLANE_TOL_FT * len).contains(&dot2(ab, ap))
}

/// The cap's raw projected triangles must form exactly one simple boundary
/// loop, with coherent winding and no repeated directed edge. A convex four-
/// corner outline is the measured case; only collinear edge subdivisions may
/// be removed. Area is measured independently from the unsimplified triangles
/// and the closed outline, after translation for numerical stability.
fn mitre_cap(triangles: &[Triangle]) -> Option<([PlanPoint; 4], f64, f64)> {
    let mut points = BTreeMap::<PlanKey, PlanPoint>::new();
    let mut edges = std::collections::BTreeSet::<(PlanKey, PlanKey)>::new();
    let mut signed_area = 0.0;
    let mut sign = 0.0;
    for &(a, b, c) in triangles {
        let p = [xy(a), xy(b), xy(c)];
        let turn = cross2(delta(p[1], p[0]), delta(p[2], p[0]));
        if !turn.is_finite() || turn.abs() <= 1e-12 {
            return None;
        }
        if sign != 0.0 && turn.signum() != sign {
            return None;
        }
        sign = turn.signum();
        signed_area += turn * 0.5;
        let k = p.map(plan_key);
        for i in 0..3 {
            if k[i] == k[(i + 1) % 3] || !edges.insert((k[i], k[(i + 1) % 3])) {
                return None;
            }
            points.entry(k[i]).or_insert(p[i]);
        }
    }
    let mut next = BTreeMap::new();
    let mut incoming = std::collections::BTreeSet::new();
    for &(a, b) in &edges {
        if !edges.contains(&(b, a)) && (next.insert(a, b).is_some() || !incoming.insert(b)) {
            return None;
        }
    }
    if next.len() < 4 || !next.keys().all(|p| incoming.contains(p)) {
        return None;
    }
    let first = *next.keys().next()?;
    let mut here = first;
    let mut ring = Vec::new();
    let mut seen = std::collections::BTreeSet::new();
    loop {
        if !seen.insert(here) {
            return None;
        }
        ring.push(*points.get(&here)?);
        here = *next.get(&here)?;
        if here == first {
            break;
        }
    }
    if seen.len() != next.len() {
        return None;
    } // no holes or detached loops
    while ring.len() > 4 {
        let n = ring.len();
        let i = (0..n)
            .find(|&i| segment_contains(ring[(i + n - 1) % n], ring[(i + 1) % n], ring[i]))?;
        ring.remove(i);
    }
    let corners: [PlanPoint; 4] = ring.try_into().ok()?;
    let e: [PlanPoint; 4] = std::array::from_fn(|i| delta(corners[(i + 1) % 4], corners[i]));
    // Strictly convex, non-collinear, no self-crossing, orientation agrees
    // with the original cap triangles. The only admitted boundary is this quad.
    if !(0..4).all(|i| {
        let c = cross2(e[i], e[(i + 1) % 4]);
        c.signum() == sign && c.abs() > PLANE_TOL_FT * norm2(e[i])
    }) {
        return None;
    }
    let area = ((0..4)
        .map(|i| {
            cross2(
                delta(corners[i], corners[0]),
                delta(corners[(i + 1) % 4], corners[0]),
            )
        })
        .sum::<f64>()
        * 0.5)
        .abs();
    let perimeter: f64 = e.into_iter().map(norm2).sum();
    near_area(area, signed_area.abs(), perimeter).then_some((corners, area, sign))
}

fn measured_single_mitre(corners: &[PlanPoint; 4], width: f64) -> bool {
    let e: [PlanPoint; 4] = std::array::from_fn(|i| delta(corners[(i + 1) % 4], corners[i]));
    let lens = e.map(norm2);
    if !positive(width) || !lens.into_iter().all(positive) {
        return false;
    }
    let long = [0, 1].into_iter().find(|&i| {
        lens[i] > 2.0 * width
            && lens[i + 2] > 2.0 * width
            && lens[i + 1] < 1.5 * width
            && lens[(i + 3) % 4] < 1.5 * width
    });
    let Some(i) = long else {
        return false;
    };
    let along = e[i].map(|v| v / lens[i]);
    let opposite = e[i + 2].map(|v| v / lens[i + 2]);
    if cross2(along, opposite).abs() > 1e-6 || dot2(along, opposite) >= 0.0 {
        return false;
    }
    let ends = [e[i + 1], e[(i + 3) % 4]];
    // Both ends must span exactly the one-layer type width. Only the observed
    // one perpendicular end and one 30-degree mitre are in scope.
    if !ends
        .into_iter()
        .all(|v| near(cross2(along, v).abs(), width))
    {
        return false;
    }
    let shift = ends.map(|v| dot2(along, v).abs());
    let target = width / 3.0_f64.sqrt();
    (shift[0] <= PLAN_TOL_FT && near(shift[1], target)
        || shift[1] <= PLAN_TOL_FT && near(shift[0], target))
        && near((lens[i] - lens[i + 2]).abs(), target)
}

/// Independent physical prism proof: both caps occupy the identical outline,
/// every other individual triangle lies on an actual vertical boundary plane,
/// side areas fully agree with that outline, and the unmodified native raw
/// directed edges form one complete closed shell of matching volume.
fn single_mitre_prism(width: f64, height: f64, triangles: &[Triangle]) -> Option<[f64; 3]> {
    if !positive(width) || !positive(height) || triangles.is_empty() || triangles.len() > 256 {
        return None;
    }
    let mut lo = f64::INFINITY;
    let mut hi = f64::NEG_INFINITY;
    for &(a, b, c) in triangles {
        for p in [a, b, c] {
            if p.iter().any(|v| !v.is_finite() || v.abs() > 1e9) {
                return None;
            }
            lo = lo.min(p[2]);
            hi = hi.max(p[2]);
        }
    }
    let depth = hi - lo;
    if !near(depth, height) {
        return None;
    }
    let level = |z: f64| {
        if (z - lo).abs() <= PLANE_TOL_FT {
            Some(0)
        } else if (z - hi).abs() <= PLANE_TOL_FT {
            Some(1)
        } else {
            None
        }
    };
    let mut caps = [Vec::new(), Vec::new()];
    let mut sides = Vec::new();
    for &(a, b, c) in triangles {
        let levels = [level(a[2])?, level(b[2])?, level(c[2])?];
        let n = cross(sub(b, a), sub(c, a));
        let twice = dot(n, n).sqrt();
        if !twice.is_finite() || twice <= 1e-12 {
            return None;
        }
        if levels.into_iter().all(|l| l == levels[0]) {
            if n[0].hypot(n[1]) > 1e-6 * twice {
                return None;
            }
            caps[levels[0]].push((a, b, c));
        } else {
            if n[2].abs() > 1e-6 * twice {
                return None;
            }
            sides.push(((a, b, c), twice * 0.5));
        }
    }
    let (bottom, area, bottom_sign) = mitre_cap(&caps[0])?;
    let (top, top_area, top_sign) = mitre_cap(&caps[1])?;
    let mut bottom_keys = bottom.map(plan_key);
    bottom_keys.sort();
    let mut top_keys = top.map(plan_key);
    top_keys.sort();
    if bottom_keys != top_keys || bottom_sign != -top_sign || !measured_single_mitre(&bottom, width)
    {
        return None;
    }
    let lengths: [f64; 4] = std::array::from_fn(|i| norm2(delta(bottom[(i + 1) % 4], bottom[i])));
    if !near_area(area, top_area, lengths.iter().sum()) {
        return None;
    }
    let mut side_areas = [0.0; 4];
    for ((a, b, c), face_area) in sides {
        let mut edge = None;
        for i in 0..4 {
            if [xy(a), xy(b), xy(c)]
                .into_iter()
                .all(|p| segment_contains(bottom[i], bottom[(i + 1) % 4], p))
            {
                if edge.replace(i).is_some() {
                    return None;
                }
            }
        }
        side_areas[edge?] += face_area;
    }
    if !(0..4).all(|i| near_area(side_areas[i], lengths[i] * depth, lengths[i] + depth)) {
        return None;
    }
    let volume = one_piece_volume(triangles)?;
    if !near_volume(volume, area * depth) {
        return None;
    }
    Some([area, volume, depth])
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

/// A separate evidence lane: no rectangle-cache slots are reused. Scope to
/// the same measured 2019 native wall acquisition and one-layer own body.
pub(super) fn read_native_mitre(
    model: &IfcModel,
    index: usize,
    id: u32,
    meshes: &GraphicsMeshes,
    opened: bool,
) -> Option<[f64; 3]> {
    if model.global_ids.revit_version != Some(2019)
        || opened
        || model.body_pieces.contains_key(&index)
        || meshes.has_collapsed_ruled_profile
        || meshes.unbounded_faces > 2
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
        ..
    } = model.entities.get(index)?
    else {
        return None;
    };
    if !matches!(ifc_type.as_str(), "IFCWALL" | "IFCWALLSTANDARDCASE")
        || tag.parse::<u32>().ok() != Some(id)
        || body.profile_override.is_some()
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
    let mut triangles = Vec::new();
    for primitive in &meshes.primitives {
        for tri in &primitive.triangles {
            let [a, b, c] = tri.map(|i| primitive.vertices.get(i as usize).copied());
            triangles.push((a?, b?, c?));
            if triangles.len() > 256 {
                return None;
            }
        }
    }
    single_mitre_prism(layer.width_feet, body.height_feet, &triangles)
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

pub(super) fn propose_mitre(model: &IfcModel, evidence: &BTreeMap<u32, [f64; 3]>) -> Vec<Proposal> {
    if model.global_ids.revit_version != Some(2019) {
        return Vec::new();
    }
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
        let Some([footprint, volume, depth]) = evidence.get(&id).copied() else {
            continue;
        };
        let Some([set]) = sets.get(&element).map(Vec::as_slice) else {
            continue;
        };
        let (Some(width), Some(height)) = (held_length(set, "Width"), held_length(set, "Height"))
        else {
            continue;
        };
        let Some(layers) = model.element_layers.get(&id) else {
            continue;
        };
        let [layer] = layers.layers.as_slice() else {
            continue;
        };
        if layers.stacked
            || !near(width, layer.width_feet)
            || !near(height, depth)
            || !near(height, body.height_feet)
            || !near_volume(volume, footprint * height)
        {
            continue;
        }
        // Existing Qto are immutable. Duplicates, wrong quantity type, or
        // conflicting held cap/volume refuse this complete evidence lane.
        if !missing(set, "GrossFootprintArea") {
            let mut rows = set
                .properties
                .iter()
                .filter(|p| p.name == "GrossFootprintArea");
            if !matches!(rows.next().map(|p|&p.value),Some(PropertyValue::AreaSquareFeet(v)) if positive(*v) && (*v-footprint).abs() <= REL_TOL * v.min(footprint))
                || rows.next().is_some()
            {
                continue;
            }
        }
        if !missing(set, "GrossVolume") {
            let mut rows = set.properties.iter().filter(|p| p.name == "GrossVolume");
            if !matches!(rows.next().map(|p|&p.value),Some(PropertyValue::VolumeCubicFeet(v)) if near_volume(*v,volume))
                || rows.next().is_some()
            {
                continue;
            }
        }
        for (field, value, unit) in [
            ("GrossFootprintArea", footprint * FT * FT, "m2"),
            ("GrossVolume", volume * FT * FT * FT, "m3"),
        ] {
            if missing(set, field) {
                out.push(Proposal {
                    element,
                    qto_set: QTO,
                    field,
                    value,
                    unit,
                    method: MITRE_METHOD,
                });
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    fn raw_prism(plan: &[[f64; 2]], height: f64) -> Vec<Triangle> {
        let n = plan.len();
        let a = |i: usize| [plan[i][0], plan[i][1], 0.0];
        let b = |i: usize| [plan[i][0], plan[i][1], height];
        let mut out = Vec::new();
        for i in 1..n - 1 {
            out.push((a(0), a(i + 1), a(i)));
            out.push((b(0), b(i), b(i + 1)));
        }
        for i in 0..n {
            let j = (i + 1) % n;
            out.push((a(i), a(j), b(j)));
            out.push((a(i), b(j), b(i)));
        }
        out
    }

    #[test]
    fn measured_single_mitre_prism_only() {
        let s = 1.0 / 3.0_f64.sqrt();
        let plan = [[0., 0.], [10., 0.], [10. + s, 1.], [0., 1.]];
        let t = raw_prism(&plan, 6.);
        let a = 10. + s / 2.;
        let p = single_mitre_prism(1., 6., &t).unwrap();
        assert!((p[0] - a).abs() < 1e-12 && (p[1] - a * 6.).abs() < 1e-10 && p[2] == 6.);
        let split = raw_prism(
            &[[0., 0.], [10., 0.], [10. + s, 1.], [5., 1.], [0., 1.]],
            6.,
        );
        assert!((single_mitre_prism(1., 6., &split).unwrap()[0] - a).abs() < 1e-12);
        let moved = t
            .iter()
            .map(|&(a, b, c)| {
                let turn =
                    |[x, y, z]: [f64; 3]| [2. + x * 0.8 - y * 0.6, 3. + x * 0.6 + y * 0.8, z + 7.];
                (turn(a), turn(b), turn(c))
            })
            .collect::<Vec<_>>();
        assert!((single_mitre_prism(1., 6., &moved).unwrap()[1] - a * 6.).abs() < 1e-10);
        // Not the existing rectangle lane, a general angled end, two mitres,
        // an impossible held width/height, or an incomplete/duplicate shell.
        assert!(single_mitre_prism(1., 6., &box_triangles()).is_none());
        assert!(
            single_mitre_prism(
                1.,
                6.,
                &raw_prism(&[[0., 0.], [10., 0.], [11., 1.], [0., 1.]], 6.)
            )
            .is_none()
        );
        assert!(
            single_mitre_prism(
                1.,
                6.,
                &raw_prism(&[[0., 0.], [10., 0.], [10. + s, 1.], [-s, 1.]], 6.)
            )
            .is_none()
        );
        assert!(single_mitre_prism(1.01, 6., &t).is_none());
        assert!(single_mitre_prism(1., 6.01, &t).is_none());
        let mut open = t.clone();
        open.pop();
        assert!(single_mitre_prism(1., 6., &open).is_none());
        let mut duplicate = t.clone();
        duplicate.push(t[0]);
        assert!(single_mitre_prism(1., 6., &duplicate).is_none());
        let mut wrong_winding = t.clone();
        wrong_winding[0] = (t[0].0, t[0].2, t[0].1);
        assert!(single_mitre_prism(1., 6., &wrong_winding).is_none());
        let mut wrong_cap = t.clone();
        wrong_cap[1].2[2] -= 0.01;
        assert!(single_mitre_prism(1., 6., &wrong_cap).is_none());
    }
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
