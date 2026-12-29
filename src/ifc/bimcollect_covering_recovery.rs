//! Revit 2024 covering Width: exact compound wall type evidence and
//! the one visible owner of a native ceiling split into folded body pieces.
//! RE-297 measures these conventions; RE-294 warns against extrapolating them
//! to newer exporters. All proposals are opt-in and missing-only.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    bimcollect_takeoff::{Alternative, NativeEvidence, Quantity},
    entities::{IfcEntity, PropertySet, PropertyValue},
    step_writer::{self, Placement},
};
use crate::{
    partition_schema_mvp as mvp,
    walker::{DEFAULT_MIN_ELEMENT_CONFIDENCE, DecodedElement},
};
use std::collections::{BTreeMap, BTreeSet};

#[path = "bimcollect_roofing_circle_mesh.rs"]
mod roofing_circle_mesh;

const FT: f64 = 0.3048;
const QTO: &str = "Qto_CoveringBaseQuantities";
const WALL_EVIDENCE: &str = "native_covering_wall_compound_type_width";
pub(super) const FOLDED_METHOD: &str = "revit2024_folded_ceiling_native_layer_depth_consensus";
const DEPTH_TOL: f64 = 1e-3;

fn total_width(layers: &[super::LayerBand]) -> Option<f64> {
    if layers.is_empty()
        || layers
            .iter()
            .any(|band| !band.width_feet.is_finite() || band.width_feet <= 0.0)
    {
        return None;
    }
    let total: f64 = layers.iter().map(|band| band.width_feet).sum();
    (total.is_finite() && total > 0.0).then_some(total)
}

/// Capture only positive exact native wall layer bands, not a geometric
/// bounding-box thickness. "CoveringWidth" is deliberately internal, not an
/// expected takeoff profile field. Call while the production walk is cached,
/// and only when quantity recovery is requested.
pub(super) fn collect_wall_type_widths(elements: &[DecodedElement], evidence: &mut NativeEvidence) {
    let mut walls = BTreeMap::<u32, Option<f64>>::new();
    for element in elements
        .iter()
        .filter(|e| e.meets_confidence(DEFAULT_MIN_ELEMENT_CONFIDENCE))
    {
        let Some(id) = element.id.filter(|id| *id > 0) else {
            continue;
        };
        // A duplicate identity cannot authorize the internal measurement,
        // even when both decoded values agree.
        let exact = || {
            if !matches!(element.class.as_str(), "Wall" | "SWall")
                || element
                    .fields
                    .iter()
                    .filter(|(name, _)| name == mvp::WALL_LAYERS_FIELD)
                    .count()
                    != 1
                || element
                    .fields
                    .iter()
                    .any(|(name, _)| name == mvp::SLAB_UNPLACED_LAYERS_FIELD)
            {
                return None;
            }
            let measured = mvp::wall_layers_width_from_fields(&element.fields)?;
            let bands = mvp::element_layers_from_fields(&element.fields)
                .filter(|l| !l.stacked)
                .map(|l| l.layers)
                .or_else(|| mvp::unplaced_wall_layers_from_fields(&element.fields))?;
            let checked = total_width(&bands)?;
            ((measured - checked).abs() <= 1e-12 * checked.max(1.0)).then_some(checked)
        };
        walls
            .entry(id)
            .and_modify(|value| *value = None)
            .or_insert_with(exact);
    }
    for (id, width) in walls {
        let Some(width) = width else { continue };
        evidence.entry(id).or_default().push(Alternative {
            name: WALL_EVIDENCE,
            candidate_for: "CoveringWidth",
            quantity: Quantity {
                value: width * FT,
                unit: "m",
                source: "decoded_native_wall_compound_layers",
            },
            review_required: true,
        });
    }
}

fn text<'a>(set: &'a PropertySet, name: &str) -> Option<&'a str> {
    let mut rows = set.properties.iter().filter(|p| p.name == name);
    let PropertyValue::Text(value) = &rows.next()?.value else {
        return None;
    };
    rows.next().is_none().then_some(value)
}

fn placed(placement: Option<&Option<Placement>>) -> bool {
    matches!(
        placement,
        Some(Some(
            Placement::InSpace(_)
                | Placement::PartOf(_)
                | Placement::OnStorey(_)
                | Placement::InBuilding
        ))
    )
}

/// A single visible owner with the same numeric Tag as all its explicit,
/// uniquely owned folded pieces. No other duplicate-tag exception is allowed.
/// Every piece has the native sketch's simple extrusion of the same layer depth.
pub(super) fn folded_root_width(
    model: &IfcModel,
    placements: &[Option<Placement>],
    owner: usize,
    tag: &str,
    tag_count: usize,
) -> Option<f64> {
    if model.global_ids.revit_version != Some(2024)
        || !placed(placements.get(owner))
        || tag_count < 2
    {
        return None;
    }
    let id = tag.parse::<u32>().ok().filter(|id| *id > 0)?;
    let layers = model.element_layers.get(&id)?;
    if !layers.stacked {
        return None;
    }
    let width = total_width(&layers.layers)?;
    let pieces = model.body_pieces.get(&owner)?;
    let unique: BTreeSet<_> = pieces.iter().copied().collect();
    if pieces.is_empty()
        || unique.len() != pieces.len()
        || unique.len() + 1 != tag_count
        || unique.contains(&owner)
    {
        return None;
    }
    // The STEP writer's Folded marker is global. Insist each piece belongs
    // exclusively to this owner, is not itself an owner, and matches identity.
    if model.body_pieces.iter().any(|(root, other)| {
        *root != owner
            && (unique.contains(root) || other.iter().any(|i| unique.contains(i) || *i == owner))
    }) {
        return None;
    }
    for element in std::iter::once(owner).chain(unique.iter().copied()) {
        if element != owner && !matches!(placements.get(element), Some(Some(Placement::Folded))) {
            return None;
        }
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(piece_tag),
            property_set: Some(set),
            extrusion: Some(body),
            solid_shape: None,
            representation_map_index: None,
            ..
        } = model.entities.get(element)?
        else {
            return None;
        };
        if ifc_type != "IFCCOVERING"
            || piece_tag != tag
            || text(set, "RevitClass") != Some("Ceiling")
            || text(set, "ProfileSource")
                != Some(crate::element_record_plan_profiles::PLAN_PROFILE_SOURCE)
            || text(set, "BodySource") != Some(super::export_content::RECORD_BBOX_BODY_SOURCE)
            || set.name == QTO
            || !body.height_feet.is_finite()
            || body.height_feet <= 0.0
            || (body.height_feet - width).abs() > DEPTH_TOL
        {
            return None;
        }
    }
    // A folded physical piece must not carry independent Width evidence
    // already, even though it won't get its own IFC element.
    if model.entities.iter().any(|entity| matches!(entity, IfcEntity::ElementPropertySet { element, set }
        if unique.contains(element) && set.name == QTO && set.properties.iter().any(|p| p.name == "Width"))) {
        return None;
    }
    Some(width * FT)
}

/// True square footprint of a single closed vertical saved body. The
/// original Revit extrusion's section axis is not generally recoverable:
/// both possible axes must have the same side length, the physical cap
/// area must agree with the four-corner square and the held GrossArea.
/// Never take the longer side of an arbitrary rectangle or a record box.
fn square_prism_width(
    vertices: &[[f64; 3]],
    triangles: &[super::entities::BrepTriangle],
    held_area: f64,
) -> Option<f64> {
    use super::mesh_volume::{native_prism_section_area, prism_along};
    if !held_area.is_finite() || held_area <= 0.0 || triangles.len() > 100_000 {
        return None;
    }
    let axis = [0., 0., 1.];
    let measured_area = native_prism_section_area(vertices, triangles, axis)?;
    let prism = prism_along(vertices, triangles, axis)?;
    let agrees = |a: f64, b: f64| {
        a.is_finite() && b.is_finite() && a > 0. && b > 0. && (a - b).abs() <= 1e-4 * a.min(b)
    };
    if !prism.ends.iter().all(|end| end.square) || !agrees(measured_area, held_area) {
        return None;
    }
    // All actual cap vertices used by the saved triangles, not every unused
    // point in the coordinate table. The XY convex hull may contain
    // subdivisions of an edge; discard only numerically collinear ones.
    let mut used = BTreeSet::new();
    for super::entities::BrepTriangle(a, b, c) in triangles {
        used.extend([*a, *b, *c]);
    }
    let points: Vec<_> = used
        .iter()
        .map(|i| vertices.get(*i as usize).copied())
        .collect::<Option<_>>()?;
    if points.is_empty() || points.iter().flatten().any(|v| !v.is_finite()) {
        return None;
    }
    let low = points.iter().map(|p| p[2]).fold(f64::INFINITY, f64::min);
    let high = points
        .iter()
        .map(|p| p[2])
        .fold(f64::NEG_INFINITY, f64::max);
    let depth = high - low;
    if depth <= 1e-5 || !agrees(depth, prism.extent) {
        return None;
    }
    // The end-cap hull may not include any interior Z vertices. Require
    // both independent caps to separately prove the same square.
    let side = |z: f64| -> Option<f64> {
        let mut ps: Vec<[f64; 2]> = points
            .iter()
            .filter(|p| (p[2] - z).abs() <= 1e-5)
            .map(|p| [p[0], p[1]])
            .collect();
        ps.sort_by(|a, b| a[0].total_cmp(&b[0]).then(a[1].total_cmp(&b[1])));
        ps.dedup_by(|a, b| (a[0] - b[0]).abs() <= 1e-6 && (a[1] - b[1]).abs() <= 1e-6);
        if ps.len() < 4 || ps.len() > 256 {
            return None;
        }
        let cross = |a: [f64; 2], b: [f64; 2], c: [f64; 2]| {
            (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        };
        let epsilon = held_area * 1e-6;
        let half = |points: Vec<[f64; 2]>| {
            let mut hull = Vec::new();
            for p in points {
                while hull.len() >= 2
                    && cross(hull[hull.len() - 2], hull[hull.len() - 1], p) <= epsilon
                {
                    hull.pop();
                }
                hull.push(p);
            }
            hull.pop(); // avoid double endpoint when concatenating
            hull
        };
        let mut hull = half(ps.clone());
        hull.extend(half(ps.into_iter().rev().collect()));
        let [a, b, c, d]: [[f64; 2]; 4] = hull.try_into().ok()?;
        let edges = [
            [b[0] - a[0], b[1] - a[1]],
            [c[0] - b[0], c[1] - b[1]],
            [d[0] - c[0], d[1] - c[1]],
            [a[0] - d[0], a[1] - d[1]],
        ];
        let lengths = edges.map(|[x, y]| x.hypot(y));
        let length = lengths[0];
        if !lengths.iter().all(|&l| agrees(l, length))
            || (0..4).any(|i| {
                (edges[i][0] * edges[(i + 1) % 4][0] + edges[i][1] * edges[(i + 1) % 4][1]).abs()
                    > 1e-4 * length * length
            })
            || !agrees(length * length, held_area)
        {
            return None;
        }
        Some(length)
    };
    let a = side(low)?;
    let b = side(high)?;
    agrees(a, b).then_some((a + b) / 2.)
}

fn family_square_width(model: &IfcModel, element: usize, set: &PropertySet) -> Option<f64> {
    if text(set, "RevitClass") != Some("FamilyInstance")
        || text(set, "BodySource") != Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
        || model.body_pieces.contains_key(&element)
        || model.opening_cuts.contains_key(&element)
        || model.opening_solids.contains_key(&element)
    {
        return None;
    }
    let IfcEntity::BuildingElement {
        predefined_type: Some(predefined),
        representation_map_index: None,
        solid_shape:
            Some(super::entities::SolidShape::TriangulatedFaceSet {
                vertices_feet,
                triangles,
            }),
        host_element_index: None,
        ..
    } = model.entities.get(element)?
    else {
        return None;
    };
    if predefined != "ROOFING" {
        return None;
    }
    let mut qtos = model.entities.iter().filter_map(|e| match e {
        IfcEntity::ElementPropertySet {
            element: owner,
            set,
        } if *owner == element && set.name == QTO => Some(set),
        _ => None,
    });
    let qto = qtos.next()?;
    if qtos.next().is_some() || qto.properties.iter().any(|p| p.name == "Width") {
        return None;
    }
    let mut rows = qto.properties.iter().filter(|p| p.name == "GrossArea");
    let PropertyValue::AreaSquareFeet(area) = rows.next()?.value else {
        return None;
    };
    if rows.next().is_some() {
        return None;
    }
    square_prism_width(vertices_feet, triangles, area).map(|side| side * FT)
}

/// GrossArea for an exported roofing family with several equal circular
/// extrusion caps. Its physical profile area is invariant to which complete
/// component the reference exporter names (RE-484).
fn family_equal_circle_area(model: &IfcModel, element: usize, set: &PropertySet) -> Option<f64> {
    if text(set, "RevitClass") != Some("FamilyInstance")
        || text(set, "BodySource") != Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
        || model.body_pieces.contains_key(&element)
        || model.opening_cuts.contains_key(&element)
        || model.opening_solids.contains_key(&element)
    {
        return None;
    }
    let IfcEntity::BuildingElement {
        predefined_type: Some(predefined),
        representation_map_index: None,
        solid_shape:
            Some(super::entities::SolidShape::TriangulatedFaceSet {
                vertices_feet,
                triangles,
            }),
        host_element_index: None,
        ..
    } = model.entities.get(element)?
    else {
        return None;
    };
    if predefined != "ROOFING" {
        return None;
    }
    let qtos: Vec<_> = model
        .entities
        .iter()
        .filter_map(|e| match e {
            IfcEntity::ElementPropertySet {
                element: owner,
                set,
            } if *owner == element && set.name == QTO => Some(set),
            _ => None,
        })
        .collect();
    if qtos.len() > 1
        || qtos
            .first()
            .is_some_and(|s| s.properties.iter().any(|p| p.name == "GrossArea"))
    {
        return None;
    }
    roofing_circle_mesh::invariant_circle_profile_area(vertices_feet, triangles)
        .map(|area| area * FT * FT)
}

pub(super) fn propose(model: &IfcModel, native: &NativeEvidence) -> Vec<Proposal> {
    if model.global_ids.revit_version != Some(2024) {
        return Vec::new();
    }
    let placements = step_writer::placements(model);
    let mut counts = BTreeMap::<&str, usize>::new();
    for entity in &model.entities {
        if let IfcEntity::BuildingElement {
            type_guid: Some(tag),
            ..
        } = entity
        {
            *counts.entry(tag).or_default() += 1;
        }
    }
    let mut out = Vec::new();
    for (element, entity) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(set),
            ..
        } = entity
        else {
            continue;
        };
        if ifc_type != "IFCCOVERING" || !placed(placements.get(element)) || set.name == QTO {
            continue;
        }
        let Some(&count) = counts.get(tag.as_str()) else {
            continue;
        };
        let measured = if count > 1 {
            folded_root_width(model, &placements, element, tag, count).map(|v| (v, FOLDED_METHOD))
        } else {
            let exact_wall = || {
                if !matches!(text(set, "RevitClass"), Some("Wall" | "SWall"))
                    || text(set, "ThicknessSource")
                        == Some(super::export_content::WALL_TYPE_THICKNESS_SOURCE)
                {
                    return None; // keep M5's exact type property rule and any refusal
                }
                let id = tag.parse::<u32>().ok().filter(|id| *id > 0)?;
                let mut observations = native.get(&id)?.iter().filter(|o| {
                    o.name == WALL_EVIDENCE
                        && o.candidate_for == "CoveringWidth"
                        && o.quantity.unit == "m"
                });
                let value = observations.next()?.quantity.value;
                if observations.next().is_some() || !value.is_finite() || value <= 0.0 {
                    return None;
                }
                if let Some(layers) = model.element_layers.get(&id) {
                    if layers.stacked
                        || (total_width(&layers.layers)? - value / FT).abs() > DEPTH_TOL
                    {
                        return None;
                    }
                }
                Some((value, "revit2024_native_wall_covering_layer_field_width"))
            };
            exact_wall().or_else(|| {
                family_square_width(model, element, set).map(|width| {
                    (
                        width,
                        "revit2024_native_square_roofing_prism_gross_area_consensus",
                    )
                })
            })
        };
        if count == 1 {
            if let Some(value) = family_equal_circle_area(model, element, set) {
                out.push(Proposal {
                    element,
                    qto_set: QTO,
                    field: "GrossArea",
                    value,
                    unit: "m2",
                    method: "revit2024_native_equal_disjoint_circular_roofing_mesh_profile_area",
                });
            }
        }
        if let Some((value, method)) = measured {
            out.push(Proposal {
                element,
                qto_set: QTO,
                field: "Width",
                value,
                unit: "m",
                method,
            });
        }
    }
    out
}
