//! Measure the actual insertion face of a rebated door frame.
//! A three-sided physical trim/flange can widen the overall envelope without
//! changing the nominal insertion dimensions. Do not subtract a guessed trim
//! width, treat a leaf envelope as a frame, or assume a non-manifold assembly
//! has a meaningful solid volume. Native coplanar faces and their band are
//! the independent measurements.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    bimcollect_takeoff::NativeDimensionRead,
    entities::{BrepTriangle, IfcEntity, PropertyValue, SolidShape},
};
use std::collections::{BTreeMap, BTreeSet, HashMap};

const FT: f64 = 0.3048;
const QTO: &str = "Qto_DoorBaseQuantities";
const WELD: f64 = 1e-6;
const PLANE: f64 = 2e-5;
// 0.2 mm, bound on agreement of independently measured dimensions.
const DIM: f64 = 0.0002 / FT;
const MAX_POINTS: usize = 20_000;
const MAX_TRIANGLES: usize = 40_000;
const MAX_LEVELS: usize = 256;

fn root(parent: &mut [usize], mut n: usize) -> usize {
    while parent[n] != n {
        parent[n] = parent[parent[n]];
        n = parent[n];
    }
    n
}

fn welded_components(
    vertices: &[[f64; 3]],
    triangles: &[BrepTriangle],
) -> Option<(Vec<[f64; 3]>, Vec<Vec<[usize; 3]>>)> {
    if vertices.is_empty()
        || vertices.len() > MAX_POINTS
        || triangles.is_empty()
        || triangles.len() > MAX_TRIANGLES
    {
        return None;
    }
    let mut weld = HashMap::new();
    let mut points = Vec::new();
    let mut ids = Vec::with_capacity(vertices.len());
    for &p in vertices {
        if !p.iter().all(|x| x.is_finite() && x.abs() < 1e7) {
            return None;
        }
        let k = p.map(|x| (x / WELD).round() as i64);
        let n = points.len();
        let id = *weld.entry(k).or_insert(n);
        if id == n {
            points.push(p)
        }
        ids.push(id);
    }
    let mut parent: Vec<_> = (0..points.len()).collect();
    let mut tris = Vec::with_capacity(triangles.len());
    for &BrepTriangle(a, b, c) in triangles {
        let tri = [
            *ids.get(a as usize)?,
            *ids.get(b as usize)?,
            *ids.get(c as usize)?,
        ];
        let [a, b, c] = tri;
        if a == b || b == c || a == c {
            continue;
        }
        let ra = root(&mut parent, a);
        let rb = root(&mut parent, b);
        parent[rb] = ra;
        let rc = root(&mut parent, c);
        parent[rc] = ra;
        tris.push(tri);
    }
    let mut groups: BTreeMap<usize, Vec<[usize; 3]>> = BTreeMap::new();
    for tri in tris {
        groups
            .entry(root(&mut parent, tri[0]))
            .or_default()
            .push(tri)
    }
    Some((points, groups.into_values().collect()))
}

fn near(a: f64, b: f64) -> bool {
    (a - b).abs() <= DIM
}
fn near_point(a: [f64; 2], b: [f64; 2]) -> bool {
    near(a[0], b[0]) && near(a[1], b[1])
}

struct Cap {
    low: [f64; 2],
    high: [f64; 2],
    area: f64,
    sign: f64,
    triangles: Vec<[[f64; 2]; 3]>,
}
impl Cap {
    fn extents(&self) -> [f64; 2] {
        [self.high[0] - self.low[0], self.high[1] - self.low[1]]
    }
    fn inner_points(&self) -> Option<Vec<[f64; 2]>> {
        let mut interior: Vec<[f64; 2]> = Vec::new();
        for &p in self.triangles.iter().flatten() {
            // Exterior corners (on at least one of the rectangle's four
            // sides) are allowed to expand by the actual flange only.
            if (0..2).all(|axis| !near(p[axis], self.low[axis]) && !near(p[axis], self.high[axis]))
            {
                if !interior.iter().any(|&q| near_point(q, p)) {
                    if interior.len() >= 256 {
                        return None;
                    }
                    interior.push(p);
                }
            }
        }
        Some(interior)
    }
}

/// Coplanar, consistently oriented non-degenerate XZ triangles. At least
/// four actual outer rectangle corners are required; this rejects merely
/// measuring an arbitrary span of the projection.
fn cap(points: &[[f64; 3]], tris: &[[usize; 3]], y: f64) -> Option<Cap> {
    let mut low = [f64::INFINITY; 2];
    let mut high = [f64::NEG_INFINITY; 2];
    let mut area = 0.0;
    let mut sign = 0.0;
    let mut triangles = Vec::new();
    for &tri in tris {
        let [a, b, c] = tri.map(|i| points[i]);
        if ![a, b, c].iter().all(|p| (p[1] - y).abs() <= PLANE) {
            continue;
        }
        let p = [a, b, c].map(|v| [v[0], v[2]]);
        let cross =
            (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[1][1] - p[0][1]) * (p[2][0] - p[0][0]);
        if !cross.is_finite() {
            return None;
        }
        if cross.abs() <= 1e-10 {
            continue;
        }
        if sign == 0.0 {
            sign = cross.signum()
        } else if sign != cross.signum() {
            return None;
        }
        for &q in &p {
            for j in 0..2 {
                low[j] = low[j].min(q[j]);
                high[j] = high[j].max(q[j]);
            }
        }
        area += cross.abs() / 2.0;
        triangles.push(p);
    }
    if !area.is_finite() || area <= 0.0 || !low.into_iter().chain(high).all(f64::is_finite) {
        return None;
    }
    if ![low, [low[0], high[1]], [high[0], low[1]], high]
        .iter()
        .all(|&corner| triangles.iter().flatten().any(|&p| near_point(p, corner)))
    {
        return None;
    }
    Some(Cap {
        low,
        high,
        area,
        sign,
        triangles,
    })
}

fn area_near(a: f64, b: f64) -> bool {
    (a - b).abs() <= (1e-6 / (FT * FT)).max(b.abs() * 0.001)
}

fn from_component(points: &[[f64; 3]], tris: &[[usize; 3]], overall: [f64; 2]) -> Option<[f64; 2]> {
    let mut low = [f64::INFINITY; 3];
    let mut high = [f64::NEG_INFINITY; 3];
    let mut levels = Vec::<f64>::new();
    for &i in tris.iter().flatten() {
        let p = points[i];
        for j in 0..3 {
            low[j] = low[j].min(p[j]);
            high[j] = high[j].max(p[j]);
        }
        if !levels.iter().any(|&y| (y - p[1]).abs() <= PLANE) {
            if levels.len() >= MAX_LEVELS {
                return None;
            }
            levels.push(p[1]);
        }
    }
    if !near(high[0] - low[0], overall[0])
        || !near(high[2] - low[2], overall[1])
        || high[1] - low[1] <= DIM
    {
        return None;
    }
    let a = cap(points, tris, low[1])?;
    let b = cap(points, tris, high[1])?;
    if a.sign == b.sign {
        return None;
    }
    let (small, large) = if a.low[0] > b.low[0] { (a, b) } else { (b, a) };
    let gap = small.low[0] - large.low[0];
    if gap <= DIM
        || !near(large.high[0] - small.high[0], gap)
        || !near(large.high[1] - small.high[1], gap)
        || !near(large.low[1], small.low[1])
    {
        return None;
    }
    let [w, h] = small.extents();
    let [lw, lh] = large.extents();
    if !near(lw, overall[0]) || !near(lh, overall[1]) || w <= DIM || h <= DIM {
        return None;
    }
    // The inner geometry must actually be the same on both ends. Identical
    // projected interior vertices corroborate a flange with an unchanged
    // opening, rather than a taper with an unrelated narrow end.
    let si = small.inner_points()?;
    let li = large.inner_points()?;
    if si.len() < 4
        || si.len() != li.len()
        || !si.iter().all(|&p| li.iter().any(|&q| near_point(p, q)))
    {
        return None;
    }
    let band = lw * lh - w * h;
    if band <= 0.0 || !area_near(large.area - small.area, band) {
        return None;
    }
    let mut bands = 0;
    for y in levels {
        if y <= low[1] + DIM || y >= high[1] - DIM {
            continue;
        }
        let Some(face) = cap(points, tris, y) else {
            continue;
        };
        if face.sign != small.sign
            || !near_point(face.low, large.low)
            || !near_point(face.high, large.high)
            || !area_near(face.area, band)
        {
            continue;
        }
        // Every measured triangle lies in a jamb strip or head strip.
        // A diagonal section crossing the actual insertion opening is not trim.
        if !face.triangles.iter().all(|t| {
            t.iter().all(|p| p[0] <= small.low[0] + DIM)
                || t.iter().all(|p| p[0] >= small.high[0] - DIM)
                || t.iter().all(|p| p[1] >= small.high[1] - DIM)
        }) {
            continue;
        }
        bands += 1;
    }
    (bands == 1).then_some([w, h])
}

fn measured_frame(
    vertices: &[[f64; 3]],
    tris: &[BrepTriangle],
    overall: [f64; 2],
) -> Option<[f64; 2]> {
    if !overall.into_iter().all(|v| v.is_finite() && v > DIM) {
        return None;
    }
    let (points, components) = welded_components(vertices, tris)?;
    let mut found = None;
    for component in components {
        if let Some(v) = from_component(&points, &component, overall) {
            if found.is_some() {
                return None;
            }
            found = Some(v)
        }
    }
    found
}

pub(super) fn propose(model: &IfcModel, dimensions: &NativeDimensionRead) -> Vec<Proposal> {
    if !matches!(model.global_ids.revit_version, Some(2024 | 2025)) {
        return Vec::new();
    }
    let written: BTreeSet<_> = model
        .entities
        .iter()
        .filter_map(|e| match e {
            IfcEntity::ElementPropertySet { element, set } if set.name == QTO => Some(*element),
            _ => None,
        })
        .collect();
    let mut out = Vec::new();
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
            ..
        } = e
        else {
            continue;
        };
        if ifc_type!="IFCDOOR"||written.contains(&element)||model.opening_cuts.contains_key(&element)
            ||model.opening_solids.contains_key(&element)||model.body_pieces.contains_key(&element)
            || !set.properties.iter().any(|p|p.name=="BodySource" && matches!(&p.value,PropertyValue::Text(s) if s==super::saved_meshes::SAVED_MESH_BODY_SOURCE))
        {continue}
        let Ok(id) = tag.parse::<u32>() else { continue };
        if dimensions.by_id.contains_key(&id) {
            continue;
        }
        let Some(overall) = model.filler_sizes.get(&element).filter(|f| !f.cut_loop) else {
            continue;
        };
        let Some([w, h]) = measured_frame(
            vertices_feet,
            triangles,
            [overall.width_feet, overall.height_feet],
        ) else {
            continue;
        };
        for (field, value, unit) in [
            ("Width", w * FT, "m"),
            ("Height", h * FT, "m"),
            ("Area", w * h * FT * FT, "m2"),
        ] {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field,
                value,
                unit,
                method: "native_rebated_frame_insertion_face_and_flange",
            });
        }
    }
    out
}
