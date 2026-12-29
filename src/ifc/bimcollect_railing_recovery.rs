//! A conservative missing-only railing path measurement (RE-254).
//! A sketch is normally only the plan projection: it is not the length
//! along a stair, ramp or sloping host. Only a single line on a native
//! level, corroborated by a full-length square-ended horizontal prism
//! in the saved physical body, is accepted here.

use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    entities::{BrepTriangle, IfcEntity, PropertyValue, SolidShape},
    mesh_volume::{native_prism_section_area, prism_along},
};
use crate::{
    RevitFile,
    graph_value::Fv,
    native_document::{Options, extract_graphs},
    native_json::{finite_triple, identifier_i64},
};
use std::collections::{BTreeMap, BTreeSet, HashMap};

const FT: f64 = 0.3048;
const QTO: &str = "Qto_RailingBaseQuantities";
const WELD: f64 = 1e-6;
// Less than 0.31 mm. This is a geometry agreement tolerance, not permission
// to approximate an arbitrary slope or to emulate Revit's corner offsets.
const AGREE: f64 = 0.001;
const MAX_VERTICES: usize = 100_000;
const MAX_TRIANGLES: usize = 200_000;

#[derive(Debug, Clone, Copy)]
struct Line {
    start: [f64; 3],
    end: [f64; 3],
    axis: [f64; 3],
    length: f64,
}

fn line(fields: &Fv) -> Option<Line> {
    let origin = finite_triple(fields.get("m_origin")?)?;
    let axis = finite_triple(fields.get("m_dirVec")?)?;
    let norm = axis[0].hypot(axis[1]).hypot(axis[2]);
    if (norm - 1.0).abs() > 1e-6 || axis[2].abs() > 1e-6 {
        return None;
    }
    let [a, b] = fields.get("m_endParams")?.as_array()? else {
        return None;
    };
    let (a, b) = (a.as_f64()?, b.as_f64()?);
    let length = (a - b).abs();
    if !length.is_finite() || length <= AGREE {
        return None;
    }
    let at = |t| std::array::from_fn(|j| origin[j] + axis[j] * t);
    let (start, end): ([f64; 3], [f64; 3]) = (at(a), at(b));
    if !start.into_iter().chain(end).all(f64::is_finite) {
        return None;
    }
    Some(Line {
        start,
        end,
        axis,
        length,
    })
}

fn straight_level_paths(
    rf: &mut RevitFile,
    ids: &BTreeSet<u64>,
) -> anyhow::Result<BTreeMap<u64, Line>> {
    let mut sketch_of = BTreeMap::<u64, u64>::new();
    let mut duplicate = BTreeSet::new();
    extract_graphs(
        rf,
        &Options {
            selected_ids: ids.clone(),
            ..Options::default()
        },
        |record| {
            let id = record.identity.element_id;
            if record.class_name.as_deref() != Some("BaseRailing") || !ids.contains(&id) {
                return Ok(());
            }
            let Some(graph) = record.graph.as_ref() else {
                return Ok(());
            };
            let mut roots = graph
                .objects
                .iter()
                .filter(|o| o.class_name == "BaseRailing");
            let Some(root) = roots.next() else {
                return Ok(());
            };
            if roots.next().is_some() {
                return Ok(());
            }
            let named = |name| identifier_i64(root.fields.get(name)?);
            if !named("m_assocLevelId").is_some_and(|n| n > 0)
                || named("m_stairsId") != Some(-1)
                || named("m_stairsComponentId") != Some(-1)
            {
                return Ok(());
            }
            if let Some(sketch) = named("m_sketchId")
                .and_then(|n| u64::try_from(n).ok())
                .filter(|n| *n > 0)
            {
                if sketch_of.insert(id, sketch).is_some() {
                    duplicate.insert(id);
                }
            }
            Ok(())
        },
    )?;
    sketch_of.retain(|id, _| !duplicate.contains(id));
    let wanted: BTreeSet<u64> = sketch_of.values().copied().collect();
    if wanted.is_empty() {
        return Ok(BTreeMap::new());
    }
    let mut sketches = BTreeMap::new();
    let mut duplicate = BTreeSet::new();
    extract_graphs(
        rf,
        &Options {
            selected_ids: wanted.clone(),
            ..Options::default()
        },
        |record| {
            let id = record.identity.element_id;
            if !wanted.contains(&id) || record.class_name.as_deref() != Some("VarSketch") {
                return Ok(());
            }
            let Some(graph) = record.graph.as_ref() else {
                return Ok(());
            };
            // Same graph curve census as native_stairs::railing_records.
            // Other curve kinds, multiple lines or an unread/empty sketch
            // are not a single-line path.
            let mut curves = graph.objects.iter().filter(|o| {
                let n = o.class_name.as_str();
                n.starts_with('G')
                    && (n.contains("Line") || n.contains("Arc") || n.contains("Curve"))
            });
            let Some(o) = curves.next() else {
                return Ok(());
            };
            if o.class_name != "GLine" || curves.next().is_some() {
                return Ok(());
            }
            if let Some(path) = line(&o.fields) {
                if sketches.insert(id, path).is_some() {
                    duplicate.insert(id);
                }
            }
            Ok(())
        },
    )?;
    sketches.retain(|id, _| !duplicate.contains(id));
    Ok(sketch_of
        .into_iter()
        .filter_map(|(id, sketch)| Some((id, *sketches.get(&sketch)?)))
        .collect())
}

fn root(parent: &mut [usize], mut n: usize) -> usize {
    while parent[n] != n {
        parent[n] = parent[parent[n]];
        n = parent[n];
    }
    n
}

/// Separate welded closed components without assigning arbitrary long axes.
/// A post or panel touching the rail can merge components and make the
/// proof fail. This is intentional; we do not repair or invent topology.
fn components(
    vertices: &[[f64; 3]],
    triangles: &[BrepTriangle],
) -> Option<Vec<(Vec<[f64; 3]>, Vec<BrepTriangle>)>> {
    if vertices.is_empty()
        || vertices.len() > MAX_VERTICES
        || triangles.len() > MAX_TRIANGLES
        || triangles.is_empty()
    {
        return None;
    }
    let mut welded = HashMap::new();
    let mut points = Vec::new();
    let mut ids = Vec::with_capacity(vertices.len());
    for &v in vertices {
        if !v.iter().all(|x| x.is_finite() && x.abs() < 1e9) {
            return None;
        }
        let key = v.map(|x| (x / WELD).round() as i64);
        let next = points.len();
        let i = *welded.entry(key).or_insert(next);
        if i == next {
            points.push(v);
        }
        ids.push(i);
    }
    let mut parent: Vec<_> = (0..points.len()).collect();
    let mut tris = Vec::with_capacity(triangles.len());
    for &BrepTriangle(a, b, c) in triangles {
        let [a, b, c] = [
            *ids.get(a as usize)?,
            *ids.get(b as usize)?,
            *ids.get(c as usize)?,
        ];
        if a == b || b == c || a == c {
            continue;
        }
        let ra = root(&mut parent, a);
        let rb = root(&mut parent, b);
        parent[rb] = ra;
        let rc = root(&mut parent, c);
        parent[rc] = ra;
        tris.push([a, b, c]);
    }
    let mut by_root: BTreeMap<usize, Vec<[usize; 3]>> = BTreeMap::new();
    for tri in tris {
        by_root
            .entry(root(&mut parent, tri[0]))
            .or_default()
            .push(tri);
    }
    let mut result = Vec::new();
    for tris in by_root.into_values() {
        let mut indices = BTreeMap::<usize, u32>::new();
        let mut part_vertices = Vec::new();
        let mut part_tris = Vec::with_capacity(tris.len());
        for tri in tris {
            let mut out = [0u32; 3];
            for (p, old) in out.iter_mut().zip(tri) {
                let next = u32::try_from(part_vertices.len()).ok()?;
                *p = *indices.entry(old).or_insert(next);
                if *p == next {
                    part_vertices.push(*points.get(old)?);
                }
            }
            part_tris.push(BrepTriangle(out[0], out[1], out[2]));
        }
        result.push((part_vertices, part_tris));
    }
    Some(result)
}

fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}

fn confirmed_length(
    path: Line,
    vertices: &[[f64; 3]],
    triangles: &[BrepTriangle],
    origin: [f64; 3],
    turn: f64,
) -> Option<f64> {
    if !turn.is_finite() || !origin.into_iter().all(f64::is_finite) {
        return None;
    }
    let (s, c) = (-turn).sin_cos();
    let rotate = |p: [f64; 3]| [c * p[0] - s * p[1], s * p[0] + c * p[1], p[2]];
    let axis = rotate(path.axis);
    let project = |p| dot(p, axis);
    let local = |p: [f64; 3]| rotate(std::array::from_fn(|j| p[j] - origin[j]));
    let (a, b) = (project(local(path.start)), project(local(path.end)));
    let (lo, hi) = (a.min(b), a.max(b));
    // An overhanging body, extension, or placement inconsistent with the
    // measured sketch is not corroboration, even if some component is long.
    if vertices
        .iter()
        .map(|v| project(*v))
        .any(|p| !p.is_finite() || p < lo - AGREE || p > hi + AGREE)
    {
        return None;
    }
    let mut proven = false;
    let parts = components(vertices, triangles)?;
    for (verts, tris) in parts {
        let (low, high) = verts
            .iter()
            .map(|v| project(*v))
            .fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), p| {
                (a.min(p), b.max(p))
            });
        if (low - lo).abs() > AGREE || (high - hi).abs() > AGREE {
            continue;
        }
        // Every full-length component must itself be the horizontal prism.
        // A sloped or bent full-length component is contrary evidence.
        native_prism_section_area(&verts, &tris, axis)?;
        let prism = prism_along(&verts, &tris, axis)?;
        if (prism.extent - path.length).abs() > AGREE
            || !prism.ends.iter().all(|end| end.square)
            || (prism.ends[0].centre[2] - prism.ends[1].centre[2]).abs() > AGREE
        {
            return None;
        }
        proven = true;
    }
    proven.then_some(path.length)
}

/// Additional candidate producer, opt-in caller's only. All output passes
/// the same global missing-only identity/collision guard as other M4+ Qto.
pub(super) fn propose(rf: &mut RevitFile, model: &IfcModel) -> Vec<Proposal> {
    if !matches!(model.global_ids.revit_version, Some(2024 | 2025)) {
        return Vec::new();
    }
    let has_length: BTreeSet<_> = model
        .entities
        .iter()
        .filter_map(|e| match e {
            IfcEntity::ElementPropertySet { element, set }
                if set.name == QTO && set.properties.iter().any(|p| p.name == "Length") =>
            {
                Some(*element)
            }
            _ => None,
        })
        .collect();
    let eligible = |index: usize, e: &IfcEntity| {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(set),
            solid_shape: Some(SolidShape::TriangulatedFaceSet { .. }),
            representation_map_index: None,
            location_feet: Some(_),
            ..
        } = e
        else {
            return None;
        };
        if ifc_type!="IFCRAILING" || has_length.contains(&index) ||
            model.body_pieces.contains_key(&index) ||
            !set.properties.iter().any(|p|p.name=="BodySource" && matches!(&p.value, PropertyValue::Text(s) if s==super::saved_meshes::SAVED_MESH_BODY_SOURCE)) {
            return None
        }
        tag.parse::<u64>().ok().filter(|id| *id > 0)
    };
    let ids: BTreeSet<_> = model
        .entities
        .iter()
        .enumerate()
        .filter_map(|(i, e)| eligible(i, e))
        .collect();
    if ids.is_empty() {
        return Vec::new();
    }
    let Ok(paths) = straight_level_paths(rf, &ids) else {
        return Vec::new();
    };
    model
        .entities
        .iter()
        .enumerate()
        .filter_map(|(element, e)| {
            let path = *paths.get(&eligible(element, e)?)?;
            let IfcEntity::BuildingElement {
                solid_shape:
                    Some(SolidShape::TriangulatedFaceSet {
                        vertices_feet,
                        triangles,
                    }),
                location_feet: Some(origin),
                rotation_radians,
                ..
            } = e
            else {
                return None;
            };
            let length = confirmed_length(
                path,
                vertices_feet,
                triangles,
                *origin,
                rotation_radians.unwrap_or(0.0),
            )?;
            Some(Proposal {
                element,
                qto_set: QTO,
                field: "Length",
                unit: "m",
                value: length * FT,
                method: "native_level_railing_line_closed_horizontal_prism",
            })
        })
        .collect()
}
