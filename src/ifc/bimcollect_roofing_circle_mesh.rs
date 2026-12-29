//! A missing family-instance roofing GrossArea is the reference exporter's
//! selected extrusion profile, not a sum of all visible roof-equipment caps.
//! RE-484 documents that convention. If every complete disjoint native mesh
//! shell proves the same circular vertical profile, the selected profile's
//! area is invariant without guessing the exporter iteration order.
use super::super::{
    entities::BrepTriangle,
    mesh_volume::{closed_disjoint_mesh_surface, closed_mesh_volume},
};
use std::collections::{BTreeMap, BTreeSet};

const WELD: f64 = 1e-6;
const Z_EPS: f64 = 1e-5;
// A full sampled circular profile with >=32 stations per cap can differ
// from its exact analytic disk area; prove both cap measures and the volume
// of the tessellated upright prism. This is separately verified against the
// independent reference's actual circular extrusion geometry.
const CIRCLE_DEFICIT: f64 = 0.005;
const AGREEMENT: f64 = 1e-4;

fn agrees(a: f64, b: f64, relative: f64) -> bool {
    a.is_finite() && b.is_finite() && a > 0. && b > 0. && (a - b).abs() <= relative * a.min(b)
}

fn key(p: [f64; 3]) -> [i64; 3] {
    p.map(|v| (v / WELD).round() as i64)
}

/// One connected closed shell, with both end-cap cross-sections independently
/// measured and all side vertices on a fitted disk's boundary.
struct CircleProfile {
    centre: [f64; 2],
    radius: f64,
    low: f64,
    high: f64,
    area: f64,
}
fn circle_area(points: &[[f64; 3]], triangles: &[BrepTriangle]) -> Option<CircleProfile> {
    let volume = closed_mesh_volume(points, triangles)?;
    let low = points.iter().map(|p| p[2]).fold(f64::INFINITY, f64::min);
    let high = points
        .iter()
        .map(|p| p[2])
        .fold(f64::NEG_INFINITY, f64::max);
    let depth = high - low;
    if !depth.is_finite() || depth <= 10. * Z_EPS {
        return None;
    }
    let mut side = BTreeMap::<[i64; 2], [f64; 2]>::new();
    let mut rings = [BTreeSet::<[i64; 2]>::new(), BTreeSet::new()];
    let mut cap_area = [0.; 2];
    let mut cap_sign = [0.; 2];
    for &BrepTriangle(a, b, c) in triangles {
        let xyz = [a, b, c].map(|i| points[i as usize]);
        let [a, b, c] = xyz;
        let [u, v] = [b, c].map(|p| std::array::from_fn::<_, 3, _>(|i| p[i] - a[i]));
        let normal = [
            u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0],
        ];
        let magnitude = normal.iter().map(|v| v * v).sum::<f64>().sqrt();
        if !magnitude.is_finite() || magnitude <= 0. {
            return None;
        }
        let cap = [low, high]
            .iter()
            .position(|z| xyz.iter().all(|p| (p[2] - z).abs() <= Z_EPS));
        if let Some(cap) = cap {
            if normal[2].abs() < (1. - 1e-8) * magnitude
                || (cap_sign[cap] != 0. && cap_sign[cap] != normal[2].signum())
            {
                return None;
            }
            cap_sign[cap] = normal[2].signum();
            cap_area[cap] += normal[2].abs() / 2.;
        } else {
            // An upright circular extrusion's curved side triangles have no
            // appreciable Z-normal. Refuse angled or warped side faces.
            if normal[2].abs() > 1e-4 * magnitude {
                return None;
            }
            for p in xyz {
                let k = [(p[0] / WELD).round() as i64, (p[1] / WELD).round() as i64];
                side.entry(k).or_insert([p[0], p[1]]);
                if (p[2] - low).abs() <= Z_EPS {
                    rings[0].insert(k);
                }
                if (p[2] - high).abs() <= Z_EPS {
                    rings[1].insert(k);
                }
            }
        }
    }
    if cap_sign[0] * cap_sign[1] != -1.
        || !agrees(cap_area[0], cap_area[1], AGREEMENT)
        || rings.iter().any(|r| r.len() < 32)
        || side.len() > 2_048
    {
        return None;
    }
    let origin = *side.values().next()?;
    let distance = |p: [f64; 2]| (p[0] - origin[0]).hypot(p[1] - origin[1]);
    let far = *side
        .values()
        .max_by(|a, b| distance(**a).total_cmp(&distance(**b)))?;
    let u = [far[0] - origin[0], far[1] - origin[1]];
    let cross = |p: [f64; 2]| u[0] * (p[1] - origin[1]) - u[1] * (p[0] - origin[0]);
    let third = *side
        .values()
        .max_by(|a, b| cross(**a).abs().total_cmp(&cross(**b).abs()))?;
    let v = [third[0] - origin[0], third[1] - origin[1]];
    let determinant = 2. * (u[0] * v[1] - u[1] * v[0]);
    let norm2 = |p: [f64; 2]| p[0] * p[0] + p[1] * p[1];
    if !determinant.is_finite() || determinant.abs() <= 1e-8 * norm2(u) {
        return None;
    }
    let centre = [
        origin[0] + (norm2(u) * v[1] - norm2(v) * u[1]) / determinant,
        origin[1] + (u[0] * norm2(v) - v[0] * norm2(u)) / determinant,
    ];
    let radial = |p: [f64; 2]| (p[0] - centre[0]).hypot(p[1] - centre[1]);
    let radius = radial(origin);
    if !radius.is_finite() || radius <= 0. {
        return None;
    }
    let tolerance = (radius * 1e-5).max(3e-5);
    if side
        .values()
        .any(|p| (radial(*p) - radius).abs() > tolerance)
        || points
            .iter()
            .any(|p| radial([p[0], p[1]]) > radius + tolerance)
    {
        return None;
    }
    // No missing angular sectors: each cap has a complete high-resolution
    // boundary ring. A single missing arc or partial round profile is not
    // extrapolated. At most a 32-station nominal interval plus small slack.
    for ring in &rings {
        let mut angles: Vec<_> = ring
            .iter()
            .map(|k| {
                let p = side[k];
                (p[1] - centre[1]).atan2(p[0] - centre[0])
            })
            .collect();
        angles.sort_by(f64::total_cmp);
        if angles.windows(2).any(|p| p[1] - p[0] > 0.21)
            || angles[0] + std::f64::consts::TAU - angles.last()? > 0.21
        {
            return None;
        }
    }
    let analytic = std::f64::consts::PI * radius * radius;
    let actual = (cap_area[0] + cap_area[1]) / 2.;
    (analytic.is_finite()
        && analytic > 0.
        && actual <= analytic * 1.00001
        && analytic - actual <= analytic * CIRCLE_DEFICIT
        && agrees(volume, actual * depth, AGREEMENT))
    .then_some(CircleProfile {
        centre,
        radius,
        low,
        high,
        area: analytic,
    })
}

/// Narrowly admit two to sixteen *disjoint* upright closed circular shells,
/// each independently agreeing on the one analytic circular disk area.
/// The existing triangle-surface helper is used only to prove complete
/// consistently oriented native mesh topology, separated bounds and volume;
/// we never use its summed triangle area as the covering quantity.
pub(super) fn invariant_circle_profile_area(
    vertices: &[[f64; 3]],
    triangles: &[BrepTriangle],
) -> Option<f64> {
    if vertices.len() > 100_000
        || triangles.len() > 200_000
        || vertices
            .iter()
            .flatten()
            .any(|v| !v.is_finite() || v.abs() > 1e7)
    {
        return None;
    }
    closed_disjoint_mesh_surface(vertices, triangles)?;
    let keys: Vec<_> = vertices.iter().copied().map(key).collect();
    let mut adjacency = BTreeMap::<[i64; 3], BTreeSet<[i64; 3]>>::new();
    let mut used = Vec::new();
    for &BrepTriangle(a, b, c) in triangles {
        let [a_key, b_key, c_key] = [
            *keys.get(a as usize)?,
            *keys.get(b as usize)?,
            *keys.get(c as usize)?,
        ];
        if a_key == b_key || b_key == c_key || c_key == a_key {
            continue; // same harmless welded seam as the topology proof
        }
        for (p, q) in [(a_key, b_key), (b_key, c_key), (c_key, a_key)] {
            adjacency.entry(p).or_default().insert(q);
            adjacency.entry(q).or_default().insert(p);
        }
        used.push(BrepTriangle(a, b, c));
    }
    let mut groups = BTreeMap::<[i64; 3], usize>::new();
    let mut number = 0;
    for &root in adjacency.keys() {
        if groups.contains_key(&root) {
            continue;
        }
        if number >= 16 {
            return None;
        }
        let mut stack = vec![root];
        while let Some(k) = stack.pop() {
            if let std::collections::btree_map::Entry::Vacant(e) = groups.entry(k) {
                e.insert(number);
                stack.extend(adjacency[&k].iter().copied());
            }
        }
        number += 1;
    }
    if number < 2 {
        return None;
    }
    let mut meshes = vec![(BTreeMap::<u32, u32>::new(), Vec::new(), Vec::new()); number];
    for BrepTriangle(a, b, c) in used {
        let group = *groups.get(&keys[a as usize])?;
        if groups.get(&keys[b as usize]) != Some(&group)
            || groups.get(&keys[c as usize]) != Some(&group)
        {
            return None;
        }
        let (ids, points, local) = &mut meshes[group];
        let [a, b, c] = [a, b, c].map(|i| {
            let next = points.len() as u32;
            *ids.entry(i).or_insert_with(|| {
                points.push(vertices[i as usize]);
                next
            })
        });
        local.push(BrepTriangle(a, b, c));
    }
    let mut profiles = Vec::with_capacity(number);
    for (_, points, triangles) in meshes {
        let profile = circle_area(&points, &triangles)?;
        // The inferred analytic disks themselves must also be separated;
        // faceted polygons whose extents narrowly miss one another cannot
        // authorize two touching or overlapping circular solids.
        for other in &profiles {
            let other: &CircleProfile = other;
            let length = profile.radius + other.radius;
            let separation =
                (profile.centre[0] - other.centre[0]).hypot(profile.centre[1] - other.centre[1]);
            if (profile.high + Z_EPS >= other.low)
                && (other.high + Z_EPS >= profile.low)
                && separation <= length + Z_EPS
            {
                return None;
            }
        }
        profiles.push(profile);
    }
    let first = profiles.first()?.area;
    if profiles.iter().any(|p| !agrees(p.area, first, AGREEMENT)) {
        return None;
    }
    // All choices agree; use the arithmetic mean to avoid arbitrary ordering.
    Some(profiles.iter().map(|p| p.area).sum::<f64>() / profiles.len() as f64)
}
