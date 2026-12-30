//! Quantity-only witness for two observed retired, untrimmed Plane record shapes.
//!
//! This intentionally does NOT classify a body as whole, suppress an unbounded
//! count, change geometry, or establish an element class. A later quantity
//! producer must prove the actual release, unique native owner, category,
//! existing source markers and a complete closed physical solid independently.
use crate::{graph_value::Fv, native_parameters::ObjectGraph, native_saved_mesh::pointer};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AuxiliaryKind {
    LegacyWallEnd,
    Wall2022Height,
    CompoundFloorSupport,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AuxiliaryFaceWitness {
    pub geometry_index: usize,
    pub face_index: usize,
    pub surface_index: usize,
    pub retired_edges: Vec<usize>,
    pub kind: AuxiliaryKind,
    pub graphics_flags: u64,
    pub face_flags: u64,
    pub render_style_id: i64,
}

/// Resolve all actual face ownership, edge-face incidence and loop adjacency
/// without guessing from graph-local tokens. An unresolved reference is not
/// evidence of absence. The graph must remain unchanged during this use.
#[derive(Debug)]
pub struct AuxiliaryFaceIndex<'a> {
    graph: &'a ObjectGraph,
    valid: bool,
    face_owners: BTreeMap<usize, Vec<usize>>,
    face_edges: BTreeMap<usize, Vec<usize>>,
    retired_edges: BTreeSet<usize>,
}

fn null_pointer(v: Option<&Fv>) -> bool {
    v.and_then(|x| x.get("pointer_token")).and_then(Fv::as_u64) == Some(0)
}
fn exact_identifier(value: &Fv) -> Option<i64> {
    let outer = value.as_object()?;
    if outer.len() != 1 {
        return None;
    }
    let inner = outer.get("m_id")?.as_object()?;
    if inner.len() != 1 {
        return None;
    }
    inner.get("m_id").or_else(|| inner.get("m_id64"))?.as_i64()
}
fn vec3(v: &Fv) -> Option<[f64; 3]> {
    let xs = v.as_array()?;
    let [a, b, c] = xs else { return None };
    let result = [a.as_f64()?, b.as_f64()?, c.as_f64()?];
    result.iter().all(|x| x.is_finite()).then_some(result)
}
fn positive_finite_envelope(fields: &Fv) -> bool {
    let Some(corners) = fields["m_Envelope"]["m_corners"].as_array() else {
        return false;
    };
    let [a, b] = corners else { return false };
    let (Some(a), Some(b)) = (a.as_array(), b.as_array()) else {
        return false;
    };
    let ([a0, a1], [b0, b1]) = (a, b) else {
        return false;
    };
    let (Some(a0), Some(a1), Some(b0), Some(b1)) =
        (a0.as_f64(), a1.as_f64(), b0.as_f64(), b1.as_f64())
    else {
        return false;
    };
    [a0, a1, b0, b1].iter().all(|x| x.is_finite()) && b0 > a0 && b1 > a1
}
fn exact_empty_envelope(fields: &Fv) -> bool {
    let Some([a,b])=fields["m_Envelope"]["m_corners"].as_array() else {return false};
    let (Some([x0,y0]),Some([x1,y1]))=(a.as_array(),b.as_array()) else {return false};
    [x0.as_f64(),y0.as_f64(),x1.as_f64(),y1.as_f64()]==[Some(1.),Some(1.),Some(0.),Some(0.)]
}

fn measured_plane(fields: &Fv, kind: AuxiliaryKind) -> bool {
    let (Some(_), Some(x), Some(y)) = (
        vec3(&fields["m_origin"]),
        vec3(&fields["m_xVec"]),
        vec3(&fields["m_yVec"]),
    ) else {
        return false;
    };
    let dot = |a: [f64; 3], b: [f64; 3]| a.iter().zip(b).map(|(a, b)| a * b).sum::<f64>();
    let unit =
        (dot(x, x) - 1.).abs() < 1e-9 && (dot(y, y) - 1.).abs() < 1e-9 && dot(x, y).abs() < 1e-9;
    let horizontal_x = x[2].abs() < 1e-9;
    let vertical_y = (y[2].abs() - 1.).abs() < 1e-9;
    let horizontal_y = y[2].abs() < 1e-9;
    fields["m_orientFlag"].as_bool() == Some(true)
        && unit
        && horizontal_x
        && match kind {
            AuxiliaryKind::LegacyWallEnd => vertical_y && positive_finite_envelope(fields),
            AuxiliaryKind::Wall2022Height => horizontal_y && exact_empty_envelope(fields),
            AuxiliaryKind::CompoundFloorSupport => (vertical_y || horizontal_y) && positive_finite_envelope(fields),
        }
}

impl<'a> AuxiliaryFaceIndex<'a> {
    pub fn new(graph: &'a ObjectGraph) -> Self {
        let mut result = Self {
            graph,
            valid: true,
            face_owners: BTreeMap::new(),
            face_edges: BTreeMap::new(),
            retired_edges: BTreeSet::new(),
        };
        let mut linked = BTreeSet::new();
        for (i, object) in graph.objects.iter().enumerate() {
            if matches!(
                object.class_name.as_str(),
                "Edge" | "EdgeLoop" | "EdgeLoopWithChainEnvelopes"
            ) {
                for name in ["m_next", "m_prev"] {
                    let Some(v) = object.fields.get(name) else {
                        continue;
                    };
                    for entry in v.as_array().unwrap_or_else(|| std::slice::from_ref(v)) {
                        match pointer(graph, i, entry) {
                            Ok(Some(target)) => {
                                linked.insert(target);
                            }
                            Ok(None) => {}
                            Err(_) => result.valid = false,
                        }
                    }
                }
            }
            if object.class_name == "Geometry" {
                let Some(faces) = object.fields["m_pFaces"].as_array() else {
                    result.valid = false;
                    continue;
                };
                for face in faces {
                    match pointer(graph, i, face) {
                        Ok(Some(fi))
                            if graph
                                .objects
                                .get(fi)
                                .is_some_and(|x| x.class_name == "Face") =>
                        {
                            result.face_owners.entry(fi).or_default().push(i);
                        }
                        _ => result.valid = false,
                    }
                }
            }
            if object.class_name == "Edge" {
                let Some([a, b]) = object.fields["m_pFace"].as_array() else {
                    result.valid = false;
                    continue;
                };
                for face in [a, b] {
                    match pointer(graph, i, face) {
                        Ok(Some(fi))
                            if graph
                                .objects
                                .get(fi)
                                .is_some_and(|x| x.class_name == "Face") =>
                        {
                            result.face_edges.entry(fi).or_default().push(i);
                        }
                        Ok(None) => {}
                        _ => result.valid = false,
                    }
                }
                if ["m_next", "m_prev"].into_iter().all(|name| {
                    object.fields[name]
                        .as_array()
                        .is_some_and(|xs| xs.len() == 2 && xs.iter().all(|x| null_pointer(Some(x))))
                }) {
                    result.retired_edges.insert(i);
                }
            }
        }
        result.retired_edges.retain(|i| !linked.contains(i));
        result
    }

    /// This witness permits NO extra graph owner. The caller must use the
    /// direct own-root selected Geometry, and check actual source class, release
    /// and complete measured solid. The legacy profile requires exactly four
    /// unique retired Edge records; the 2024 floor support profile has none.
    pub fn witness(
        &self,
        geometry: usize,
        face: usize,
        release: u32,
        kind: AuxiliaryKind,
    ) -> Option<AuxiliaryFaceWitness> {
        if !self.valid
            || self.graph.objects.get(geometry)?.class_name != "Geometry"
            || self.graph.objects.get(face)?.class_name != "Face"
            || self.face_owners.get(&face)?.as_slice() != [geometry]
        {
            return None;
        }
        let exclusively_geometry = |target: usize| {
            let mut incoming = self
                .graph
                .edges
                .iter()
                .filter(|e| e.target_object_index == target);
            incoming
                .next()
                .is_some_and(|e| e.source_object_index == geometry)
                && incoming.next().is_none()
        };
        if !exclusively_geometry(face) {
            return None;
        }
        let f = &self.graph.objects[face].fields;
        let info = &f["m_GInfo"];
        let graphics_flags = info["m_flags"].as_u64()?;
        let face_flags = f["m_faceFlags_v9"].as_u64()?;
        let style = exact_identifier(&f["m_renderStyleId"])?;
        if exact_identifier(&info["m_categoryId"]) != Some(-1)
            || info["m_controlCommand"].as_u64() != Some(0)
            || f["m_faceRegions"].as_array()?.len() != 0
            || !["m_pFirstLoop", "m_pGFilling", "m_oBackgroundFilling"]
                .into_iter()
                .all(|name| null_pointer(f.get(name)))
        {
            return None;
        }
        let edges = self
            .face_edges
            .get(&face)
            .map(Vec::as_slice)
            .unwrap_or_default();
        match kind {
            AuxiliaryKind::LegacyWallEnd => {
                if !matches!(release, 2019 | 2020)
                    || graphics_flags != 0x8204
                    || face_flags != 4
                    || style <= 0
                    || edges.len() != 4
                    || edges.iter().copied().collect::<BTreeSet<_>>().len() != 4
                    || !edges
                        .iter()
                        .all(|i| self.retired_edges.contains(i) && exclusively_geometry(*i))
                {
                    return None;
                }
            }
            AuxiliaryKind::Wall2022Height => {
                // Same two positively observed retired vertical end planes
                // as 2019/2020, plus exactly the measured no-edge horizontal
                // empty-envelope support record. Never a general trim repair.
                if release != 2022 || graphics_flags != 0x8204 || face_flags != 4 || style <= 0
                    || !matches!(edges.len(),0|4)
                    || (edges.len()==4 && (edges.iter().copied().collect::<BTreeSet<_>>().len()!=4
                        || !edges.iter().all(|i|self.retired_edges.contains(i)&&exclusively_geometry(*i))))
                { return None; }
            }
            AuxiliaryKind::CompoundFloorSupport => {
                if release != 2024
                    || graphics_flags != 0x8004
                    || !matches!(face_flags, 4 | 6)
                    || style != -1
                    || !edges.is_empty()
                {
                    return None;
                }
            }
        }
        let surface = pointer(self.graph, face, &f["m_pSurf"]).ok()??;
        let surface_record = self.graph.objects.get(surface)?;
        let plane_kind = if kind==AuxiliaryKind::Wall2022Height && edges.len()==4 {
            AuxiliaryKind::LegacyWallEnd
        } else {kind};
        if surface_record.class_name != "Plane" || !measured_plane(&surface_record.fields, plane_kind) {
            return None;
        }
        Some(AuxiliaryFaceWitness {
            geometry_index: geometry,
            face_index: face,
            surface_index: surface,
            retired_edges: edges.to_vec(),
            kind,
            graphics_flags,
            face_flags,
            render_style_id: style,
        })
    }
}
