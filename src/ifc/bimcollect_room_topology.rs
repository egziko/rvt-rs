//! Opt-in volume of a *complete* retained native room boundary (RE-374).
//! This path does not repair an exported mesh or create missing faces.
//! Native edge identities tie both planes' endpoints; only a tiny observed
//! displacement to reconcile those endpoints is admitted. Geometry and
//! all other quantities stay unchanged.
use crate::partition_room_boundaries::SolidTopology;
use std::collections::{BTreeMap, BTreeSet};

const TOL: f64 = 0.002; // feet; less than Revit's documented short curve tolerance
const REL_BOUND: f64 = 1e-4;
const EPS: f64 = 1e-10;
const MAX_FACE_VERTICES: usize = 512;

#[derive(Debug)]
pub(super) struct Measure {
    pub volume: f64,
    pub bound: f64,
    pub bbox: [f64; 6],
}
type P2 = [f64; 2];
type P3 = [f64; 3];
fn d2(a: P2, b: P2) -> f64 {
    (a[0] - b[0]).abs().max((a[1] - b[1]).abs())
}
fn d3(a: P3, b: P3) -> f64 {
    (0..3).map(|i| (a[i] - b[i]).abs()).fold(0., f64::max)
}
fn sub(a: P3, b: P3) -> P3 {
    std::array::from_fn(|i| a[i] - b[i])
}
fn dot(a: P3, b: P3) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}
fn cross3(a: P3, b: P3) -> P3 {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn norm(a: P3) -> f64 {
    dot(a, a).sqrt()
}
fn cross(a: P2, b: P2, c: P2) -> f64 {
    (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
}
fn area(points: &[P2], ring: &[usize]) -> f64 {
    let a = points[ring[0]];
    (1..ring.len() - 1)
        .map(|i| cross(a, points[ring[i]], points[ring[i + 1]]) * 0.5)
        .sum()
}
fn on_segment(a: P2, b: P2, p: P2) -> bool {
    let l = (b[0] - a[0]).hypot(b[1] - a[1]);
    l > EPS
        && cross(a, b, p).abs() <= EPS * l
        && (0..2).all(|i| p[i] >= a[i].min(b[i]) - EPS && p[i] <= a[i].max(b[i]) + EPS)
}
fn intersects(a: P2, b: P2, c: P2, d: P2) -> bool {
    if on_segment(a, b, c) || on_segment(a, b, d) || on_segment(c, d, a) || on_segment(c, d, b) {
        return true;
    }
    let o = [
        cross(a, b, c),
        cross(a, b, d),
        cross(c, d, a),
        cross(c, d, b),
    ];
    o[0] * o[1] < 0. && o[2] * o[3] < 0.
}
fn inside(p: P2, pts: &[P2], ring: &[usize]) -> bool {
    let mut odd = false;
    for (&i, &j) in ring.iter().zip(ring.iter().cycle().skip(1)) {
        let [a, b] = [pts[i], pts[j]];
        if on_segment(a, b, p) {
            return false;
        }
        if (a[1] > p[1]) != (b[1] > p[1])
            && p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
        {
            odd = !odd
        }
    }
    odd
}
struct Uf(Vec<usize>);
impl Uf {
    fn root(&mut self, mut i: usize) -> usize {
        while self.0[i] != i {
            self.0[i] = self.0[self.0[i]];
            i = self.0[i]
        }
        i
    }
    fn join(&mut self, a: usize, b: usize) {
        let a = self.root(a);
        let b = self.root(b);
        self.0[b] = a;
    }
}
struct Face {
    orientation: BTreeMap<usize, i32>,
    triangles: Vec<[usize; 3]>, // original native endpoint identities
}
fn vertex(
    pts: &mut Vec<P2>,
    ids: &mut Vec<usize>,
    uv: P2,
    id: usize,
    uf: &mut Uf,
) -> Option<usize> {
    let mut near = pts.iter().enumerate().filter(|(_, p)| d2(**p, uv) <= TOL);
    if let Some((i, _)) = near.next() {
        if near.next().is_some() {
            return None;
        }
        uf.join(ids[i], id);
        Some(i)
    } else {
        if pts.len() >= MAX_FACE_VERTICES {
            return None;
        }
        let i = pts.len();
        pts.push(uv);
        ids.push(id);
        Some(i)
    }
}
fn ring_segments(ring: &[usize]) -> impl Iterator<Item = (usize, usize)> + '_ {
    ring.iter()
        .copied()
        .zip(ring.iter().copied().cycle().skip(1))
}
fn checked_rings(points: &[P2], rings: &[Vec<usize>]) -> Option<f64> {
    let mut edges = Vec::new();
    for ring in rings {
        if ring.len() < 3 || area(points, ring).abs() <= EPS {
            return None;
        }
        for (i, j) in ring_segments(ring) {
            for &(k, l) in &edges {
                if [i, j].contains(&k) || [i, j].contains(&l) {
                    // Reject a boundary which retraces at an adjacent endpoint.
                    let shared = if [k, l].contains(&i) { i } else { j };
                    let a = if shared == i { j } else { i };
                    let b = if shared == k { l } else { k };
                    if a == b
                        || on_segment(points[shared], points[a], points[b])
                        || on_segment(points[shared], points[b], points[a])
                    {
                        return None;
                    }
                } else if intersects(points[i], points[j], points[k], points[l]) {
                    return None;
                }
            }
            edges.push((i, j));
        }
    }
    let outer = &rings[0];
    let mut expected = area(points, outer).abs();
    for (i, hole) in rings.iter().enumerate().skip(1) {
        if !inside(points[hole[0]], points, outer) {
            return None;
        }
        if rings[1..i]
            .iter()
            .any(|old| inside(points[hole[0]], points, old) || inside(points[old[0]], points, hole))
        {
            return None;
        }
        expected -= area(points, hole).abs();
    }
    (expected > EPS).then_some(expected)
}
fn pair(a: usize, b: usize) -> (usize, usize) {
    (a.min(b), a.max(b))
}
/// Earcut can omit collinear native boundary stations. Split only extant
/// one-sided triangle edges at a collinear authored station, then require
/// exact boundary incidence and area; otherwise refuse the entire face.
fn triangulate(points: &[P2], rings: &[Vec<usize>]) -> Option<Vec<[usize; 3]>> {
    let expected = checked_rings(points, rings)?;
    let mut flat = Vec::new();
    let mut holes = Vec::new();
    for (i, r) in rings.iter().enumerate() {
        if i > 0 {
            holes.push(u32::try_from(flat.len()).ok()?)
        }
        flat.extend(r.iter().copied());
    }
    let mut ts = Vec::<u32>::new();
    earcut::Earcut::new().earcut(flat.iter().map(|&i| points[i]), &holes, &mut ts);
    let mut tris = Vec::new();
    if ts.len() % 3 != 0 || ts.len() > points.len() * 9 || ts.is_empty() {
        return None;
    }
    for t in ts.chunks_exact(3) {
        let mut tri = [
            *flat.get(t[0] as usize)?,
            *flat.get(t[1] as usize)?,
            *flat.get(t[2] as usize)?,
        ];
        let c = cross(points[tri[0]], points[tri[1]], points[tri[2]]);
        if c.abs() <= EPS {
            continue;
        }
        if c < 0. {
            tri.swap(1, 2)
        }
        tris.push(tri);
    }
    let target: BTreeSet<_> = rings
        .iter()
        .flat_map(|r| ring_segments(r).map(|(a, b)| pair(a, b)))
        .collect();
    let mut work = 0usize;
    loop {
        let mut incidence = BTreeMap::<(usize, usize), usize>::new();
        for &[a, b, c] in &tris {
            for (i, j) in [(a, b), (b, c), (c, a)] {
                *incidence.entry(pair(i, j)).or_default() += 1;
            }
        }
        if incidence.values().any(|&n| n > 2) {
            return None;
        }
        let boundary: BTreeSet<_> = incidence
            .iter()
            .filter_map(|(&k, &v)| (v == 1).then_some(k))
            .collect();
        if boundary == target {
            break;
        }
        let mut split = None;
        'find: for (ti, t) in tris.iter().enumerate() {
            for e in 0..3 {
                let [a, b, c] = [t[e], t[(e + 1) % 3], t[(e + 2) % 3]];
                if !boundary.contains(&pair(a, b)) || target.contains(&pair(a, b)) {
                    continue;
                }
                let mut near = points
                    .iter()
                    .enumerate()
                    .filter(|&(i, p)| i != a && i != b && on_segment(points[a], points[b], *p));
                if let Some((i, _)) = near.next() {
                    // Choose a deterministic first station, exactly on the
                    // edge; later passes split remaining stations.
                    split = Some((ti, [a, i, c], [i, b, c]));
                    break 'find;
                }
            }
        }
        let (ti, a, b) = split?;
        tris[ti] = a;
        tris.push(b);
        work += 1;
        if work > points.len() || tris.len() > points.len() * 4 {
            return None;
        }
    }
    let mut sum = 0.;
    let mut directed = BTreeSet::new();
    for &[a, b, c] in &tris {
        let ar = cross(points[a], points[b], points[c]) * 0.5;
        if ar <= EPS {
            return None;
        }
        let center = std::array::from_fn(|k| (points[a][k] + points[b][k] + points[c][k]) / 3.);
        if !inside(center, points, &rings[0])
            || rings[1..].iter().any(|r| inside(center, points, r))
        {
            return None;
        }
        for e in [(a, b), (b, c), (c, a)] {
            if !directed.insert(e) {
                return None;
            }
        }
        sum += ar;
    }
    if (sum - expected).abs() > 1e-8 * expected.max(1.) {
        return None;
    }
    for (i, r) in rings.iter().enumerate() {
        let reverse = (area(points, r) > 0.) != (i == 0);
        for (a, b) in ring_segments(r) {
            let (a, b) = if reverse { (b, a) } else { (a, b) };
            if !directed.contains(&(a, b)) || directed.contains(&(b, a)) {
                return None;
            }
        }
    }
    Some(tris)
}
fn face_data(t: &SolidTopology, f: u32, uf: &mut Uf) -> Option<Face> {
    let mut points = Vec::new();
    let mut ids = Vec::new();
    let mut adjacency = BTreeMap::<usize, Vec<(usize, usize, i32)>>::new();
    let mut unused = BTreeSet::new();
    for (eid, e) in t.edges.iter().enumerate() {
        let Some(s) = e.faces.iter().position(|&id| id == f) else {
            continue;
        };
        let x = vertex(&mut points, &mut ids, e.uv[s], 4 * eid + s, uf)?;
        let y = vertex(&mut points, &mut ids, e.uv[s + 2], 4 * eid + s + 2, uf)?;
        if x == y {
            return None;
        }
        adjacency.entry(x).or_default().push((y, eid, 1));
        adjacency.entry(y).or_default().push((x, eid, -1));
        unused.insert(eid);
    }
    if unused.is_empty() || adjacency.values().any(|l| l.len() != 2) {
        return None;
    }
    let mut loops = Vec::new();
    while let Some(&eid) = unused.iter().next() {
        let a = *adjacency
            .iter()
            .find(|(_, l)| l.iter().any(|e| e.1 == eid))?
            .0;
        let mut cur = a;
        let mut path = vec![a];
        let mut signs = BTreeMap::new();
        loop {
            let &(j, e, s) = adjacency
                .get(&cur)?
                .iter()
                .find(|e| unused.contains(&e.1))?;
            unused.remove(&e);
            if signs.insert(e, s).is_some() {
                return None;
            };
            cur = j;
            if cur == a {
                break;
            }
            if path.contains(&cur) {
                return None;
            }
            path.push(cur);
        }
        if path.len() < 3 {
            return None;
        }
        loops.push((path, signs));
    }
    loops.sort_by(|(a, _), (b, _)| area(&points, b).abs().total_cmp(&area(&points, a).abs()));
    let rings: Vec<_> = loops.iter().map(|(p, _)| p.clone()).collect();
    let triangles = triangulate(&points, &rings)?
        .iter()
        .map(|t| t.map(|i| ids[i]))
        .collect();
    let mut orientation = BTreeMap::new();
    for (i, (ring, signs)) in loops.into_iter().enumerate() {
        let direction = if (area(&points, &ring) > 0.) == (i == 0) {
            1
        } else {
            -1
        };
        for (e, s) in signs {
            if orientation.insert(e, s * direction).is_some() {
                return None;
            }
        }
    }
    Some(Face {
        orientation,
        triangles,
    })
}
pub(super) fn measure(t: &SolidTopology) -> Option<Measure> {
    if t.faces.len() < 4 || t.faces.len() > 512 || t.edges.len() < 6 || t.edges.len() > 2048 {
        return None;
    }
    let mut uf = Uf((0..4 * t.edges.len()).collect());
    let mut world = Vec::with_capacity(t.edges.len() * 4);
    for (i, e) in t.edges.iter().enumerate() {
        if e.faces[0] == e.faces[1] {
            return None;
        }
        for k in 0..4 {
            let f = t.faces.get(&e.faces[k % 2])?.as_ref()?;
            if f.cylinder.is_some() {
                return None;
            }
            let uv = e.uv[k];
            if !uv.iter().all(|v| v.is_finite() && v.abs() < 1e8) {
                return None;
            }
            // Every vertex is independently given by its face's own UV.
            // Refuse out-of-range points rather than expand a face's bounds.
            if (0..2).any(|j| uv[j] < f.uv_box[j] - TOL || uv[j] > f.uv_box[j + 2] + TOL) {
                return None;
            }
            let p = f.plane_point(uv);
            if !p.iter().all(|v| v.is_finite() && v.abs() < 1e8) {
                return None;
            }
            world.push(p);
        }
        for k in [0, 2] {
            if d3(world[4 * i + k], world[4 * i + k + 1]) > TOL {
                return None;
            }
            uf.join(4 * i + k, 4 * i + k + 1);
        }
    }
    let mut faces = BTreeMap::new();
    for &f in t.faces.keys() {
        faces.insert(f, face_data(t, f, &mut uf)?);
    }
    let first = *faces.keys().next()?;
    let mut signs = BTreeMap::from([(first, 1)]);
    let mut stack = vec![first];
    let mut pair = BTreeMap::<u32, Vec<(u32, i32)>>::new();
    for (i, e) in t.edges.iter().enumerate() {
        let [a, b] = e.faces;
        let rel = -faces.get(&a)?.orientation.get(&i)? * faces.get(&b)?.orientation.get(&i)?;
        pair.entry(a).or_default().push((b, rel));
        pair.entry(b).or_default().push((a, rel));
    }
    while let Some(a) = stack.pop() {
        for &(b, rel) in pair.get(&a)? {
            let want = signs[&a] * rel;
            if let Some(old) = signs.get(&b) {
                if *old != want {
                    return None;
                }
            } else {
                signs.insert(b, want);
                stack.push(b);
            }
        }
    }
    if signs.len() != faces.len() {
        return None;
    }
    let mut groups = BTreeMap::<usize, Vec<usize>>::new();
    for i in 0..world.len() {
        groups.entry(uf.root(i)).or_default().push(i);
    }
    let mut nodes = BTreeMap::new();
    let mut bbox = [
        f64::INFINITY,
        f64::INFINITY,
        f64::INFINITY,
        f64::NEG_INFINITY,
        f64::NEG_INFINITY,
        f64::NEG_INFINITY,
    ];
    for (g, indices) in groups {
        let mut lo = [f64::INFINITY; 3];
        let mut hi = [f64::NEG_INFINITY; 3];
        let mut c = [0.; 3];
        for &i in &indices {
            for k in 0..3 {
                lo[k] = lo[k].min(world[i][k]);
                hi[k] = hi[k].max(world[i][k]);
                c[k] += world[i][k] / indices.len() as f64;
            }
        }
        if (0..3).any(|k| hi[k] - lo[k] > TOL) {
            return None;
        }
        for k in 0..3 {
            bbox[k] = bbox[k].min(c[k]);
            bbox[k + 3] = bbox[k + 3].max(c[k]);
        }
        nodes.insert(g, c);
    }
    let origin: P3 =
        std::array::from_fn(|k| nodes.values().map(|p| p[k] / nodes.len() as f64).sum());
    let mut tri_edges = BTreeSet::new();
    let mut links = BTreeMap::<usize, BTreeMap<usize, BTreeSet<usize>>>::new();
    let mut vol = 0.;
    let mut bound = 0.;
    for (&f, face) in &faces {
        for &raw in &face.triangles {
            let mut raw = raw;
            if signs[&f] < 0 {
                raw.swap(1, 2);
            }
            let [a, b, c] = raw.map(|i| uf.root(i));
            if a == b || b == c || c == a {
                return None;
            }
            for e in [(a, b), (b, c), (c, a)] {
                if !tri_edges.insert(e) {
                    return None;
                }
            }
            for (i, j, k) in [(a, b, c), (b, c, a), (c, a, b)] {
                let link = links.entry(i).or_default();
                if !link.entry(j).or_default().insert(k) || !link.entry(k).or_default().insert(j) {
                    return None;
                }
            }
            let [p, q, r] = [a, b, c].map(|i| sub(nodes[&i], origin));
            let [x, y, z] = raw.map(|i| sub(world[i], origin));
            if norm(cross3(sub(q, p), sub(r, p))) <= EPS {
                return None;
            }
            vol += dot(p, cross3(q, r)) / 6.;
            bound += (norm(sub(p, x)) * norm(cross3(y, z))
                + norm(sub(q, y)) * norm(cross3(p, z))
                + norm(sub(r, z)) * norm(cross3(p, q)))
                / 6.;
        }
    }
    if tri_edges.iter().any(|&(a, b)| !tri_edges.contains(&(b, a))) {
        return None;
    }
    if links.len() != nodes.len() {
        return None;
    }
    for (_, link) in links {
        if link.values().any(|n| n.len() != 2) {
            return None;
        }
        let mut seen = BTreeSet::new();
        let mut stack = vec![*link.keys().next()?];
        while let Some(i) = stack.pop() {
            if seen.insert(i) {
                stack.extend(link.get(&i)?.iter().copied())
            }
        }
        if seen.len() != link.len() {
            return None;
        }
    }
    vol = vol.abs();
    if !vol.is_finite() || vol <= 0. || !bound.is_finite() || bound > REL_BOUND * vol {
        return None;
    }
    // The volume of a closed room cannot exceed its measured envelope.
    let box_volume = (0..3).map(|k| bbox[k + 3] - bbox[k]).product::<f64>();
    if !box_volume.is_finite() || vol > box_volume + bound {
        return None;
    }
    Some(Measure {
        volume: vol,
        bound,
        bbox,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::partition_room_boundaries::{RoomFace, SolidEdge};
    fn cube() -> SolidTopology {
        let mut faces = BTreeMap::new();
        for (i, (o, u, v)) in [
            ([0., 0., 0.], [0., 1., 0.], [0., 0., 1.]),
            ([1., 0., 0.], [0., 1., 0.], [0., 0., 1.]),
            ([0., 0., 0.], [1., 0., 0.], [0., 0., 1.]),
            ([0., 1., 0.], [1., 0., 0.], [0., 0., 1.]),
            ([0., 0., 0.], [1., 0., 0.], [0., 1., 0.]),
            ([0., 0., 1.], [1., 0., 0.], [0., 1., 0.]),
        ]
        .into_iter()
        .enumerate()
        {
            faces.insert(
                i as u32 + 4,
                Some(RoomFace {
                    origin: o,
                    u,
                    v,
                    uv_box: [0., 0., 1., 1.],
                    cylinder: None,
                }),
            );
        }
        let mut edges = Vec::new();
        for along in 0..3 {
            let oth: Vec<_> = (0..3).filter(|&i| i != along).collect();
            for a in 0..2 {
                for b in 0..2 {
                    let mut p = [0.; 3];
                    p[oth[0]] = a as f64;
                    p[oth[1]] = b as f64;
                    let mut q = p;
                    q[along] = 1.;
                    let ff = [4 + (oth[0] * 2 + a) as u32, 4 + (oth[1] * 2 + b) as u32];
                    let uv = |f: u32, p: P3| {
                        let f = faces[&f].as_ref().unwrap();
                        [dot(sub(p, f.origin), f.u), dot(sub(p, f.origin), f.v)]
                    };
                    edges.push(SolidEdge {
                        faces: ff,
                        uv: [uv(ff[0], p), uv(ff[1], p), uv(ff[0], q), uv(ff[1], q)],
                    });
                }
            }
        }
        SolidTopology { faces, edges }
    }
    #[test]
    fn closed_cube() {
        let v = measure(&cube()).unwrap();
        assert!((v.volume - 1.).abs() < 1e-12);
        assert!(v.bound < 1e-12)
    }
    #[test]
    fn missing_edge_refused() {
        let mut c = cube();
        c.edges.pop();
        assert!(measure(&c).is_none())
    }
    #[test]
    fn unread_face_refused() {
        let mut c = cube();
        c.faces.insert(4, None);
        assert!(measure(&c).is_none())
    }
    #[test]
    fn repeated_edge_refused() {
        let mut c = cube();
        c.edges.push(c.edges[0]);
        assert!(measure(&c).is_none())
    }
    #[test]
    fn endpoint_disagreement_refused() {
        let mut c = cube();
        c.edges[0].uv[0][0] += 0.01;
        assert!(measure(&c).is_none())
    }
    #[test]
    fn exact_hole_and_collinear_boundary() {
        let p = [
            [0., 0.],
            [2., 0.],
            [4., 0.],
            [4., 4.],
            [0., 4.],
            [1., 1.],
            [3., 1.],
            [3., 3.],
            [1., 3.],
        ];
        let rings = vec![vec![0, 1, 2, 3, 4], vec![5, 6, 7, 8]];
        let v = triangulate(&p, &rings).unwrap();
        assert!(
            (v.iter()
                .map(|t| cross(p[t[0]], p[t[1]], p[t[2]]) / 2.)
                .sum::<f64>()
                - 12.)
                .abs()
                < EPS
        );
    }
    #[test]
    fn crossing_refused() {
        let p = [[0., 0.], [3., 3.], [3., 0.], [0., 3.]];
        assert!(triangulate(&p, &[vec![0, 1, 2, 3]]).is_none())
    }
    #[test]
    fn touching_hole_refused() {
        let p = [
            [0., 0.],
            [4., 0.],
            [4., 4.],
            [0., 4.],
            [0., 1.],
            [1., 1.],
            [1., 3.],
            [0., 3.],
        ];
        assert!(triangulate(&p, &[vec![0, 1, 2, 3], vec![4, 5, 6, 7]]).is_none());
    }
}
