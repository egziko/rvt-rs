//! Missing quantity proposals for Revit rooms and coverings.  The versioned
//! covering convention is intentionally not extrapolated to other releases,
//! and a room's gross volume is NOT interchangeable with its net volume.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::{self, Proposal},
    entities::{
        BrepTriangle, Extrusion, IfcEntity, ProfileDef, PropertySet, PropertyValue, SolidShape,
    },
    mesh_volume,
    step_writer::{self, Placement},
};
use crate::{
    RevitFile,
    native_document::{NATIVE_RELEASES, Options},
    native_saved_mesh::GraphicsMeshes,
    native_saved_scene::{GRAPH_VALUES, extract_at_detail},
};
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;
const SPACE: &str = "Qto_SpaceBaseQuantities";
const COVERING: &str = "Qto_CoveringBaseQuantities";

// Match mesh_volume::closed_mesh's weld tolerance (feet). Connectivity is
// also required: abs(sum(signed volume)) can otherwise silently subtract a
// disconnected shell wound the other way.
fn one_connected_volume(mesh: &GraphicsMeshes) -> Option<f64> {
    if !mesh.diagnostics.is_empty()
        || mesh.unbounded_faces > 0
        || mesh.rejected_filters > 0
        || mesh.excluded_visibility_branches > 0
        || mesh.empty_trim_faces > 0
        || !mesh_volume::all_faces_flat(&mesh.primitives)
    {
        return None;
    }
    let mut vertices = Vec::new();
    let mut triangles = Vec::new();
    let mut adjacency = BTreeMap::<[i64; 3], BTreeSet<[i64; 3]>>::new();
    for face in &mesh.primitives {
        // No symbol or hidden graphics substituting a room solid.
        if face.source_owner_id.is_some() || face.hidden || face.filtered {
            return None;
        }
        let base = u32::try_from(vertices.len()).ok()?;
        let key = |i: u32| -> Option<[i64; 3]> {
            let point = face.vertices.get(i as usize)?;
            if !point.iter().all(|v| v.is_finite() && v.abs() < 1e9) {
                return None;
            }
            Some(point.map(|v| (v / 1e-6).round() as i64))
        };
        for &[a, b, c] in &face.triangles {
            let [ka, kb, kc] = [key(a)?, key(b)?, key(c)?];
            if ka != kb && kb != kc && ka != kc {
                for (p, q) in [(ka, kb), (kb, kc), (kc, ka)] {
                    adjacency.entry(p).or_default().insert(q);
                    adjacency.entry(q).or_default().insert(p);
                }
            }
            triangles.push(BrepTriangle(
                base.checked_add(a)?,
                base.checked_add(b)?,
                base.checked_add(c)?,
            ));
        }
        vertices.extend_from_slice(&face.vertices);
    }
    let mut stack = vec![*adjacency.keys().next()?];
    let mut visited = BTreeSet::new();
    while let Some(key) = stack.pop() {
        if visited.insert(key) {
            stack.extend(adjacency.get(&key)?.iter().copied());
        }
    }
    if visited.len() != adjacency.len() {
        return None;
    }
    mesh_volume::closed_mesh_volume(&vertices, &triangles)
}

/// The exported body's native saved mesh must be one connected shell. The
/// volume helpers verify orientation and edge use; this additional weld test
/// prevents cancellation across independently wound components.
fn connected_body(vertices: &[[f64; 3]], triangles: &[BrepTriangle]) -> Option<()> {
    // A conservative budget for the opt-in quantity read.
    if vertices.len() > 200_000 || triangles.len() > 400_000 {
        return None;
    }
    let mut adjacency = BTreeMap::<[i64; 3], BTreeSet<[i64; 3]>>::new();
    let key = |i: u32| -> Option<[i64; 3]> {
        let p = vertices.get(i as usize)?;
        p.iter()
            .all(|v| v.is_finite() && v.abs() < 1e9)
            .then(|| p.map(|v| (v / 1e-6).round() as i64))
    };
    for &BrepTriangle(a, b, c) in triangles {
        let [a, b, c] = [key(a)?, key(b)?, key(c)?];
        if a != b && b != c && c != a {
            for (p, q) in [(a, b), (b, c), (c, a)] {
                adjacency.entry(p).or_default().insert(q);
                adjacency.entry(q).or_default().insert(p);
            }
        }
    }
    let mut stack = vec![*adjacency.keys().next()?];
    let mut seen = BTreeSet::new();
    while let Some(key) = stack.pop() {
        if seen.insert(key) {
            stack.extend(adjacency.get(&key)?.iter().copied());
        }
    }
    (seen.len() == adjacency.len()).then_some(())
}

fn positive(v: f64) -> bool {
    v.is_finite() && v > 0.0
}

fn held_outline_area(body: &Extrusion) -> Option<f64> {
    use super::from_decoded::polygon_area_sqft as area;
    let result = match body.profile_override.as_ref()? {
        ProfileDef::ArbitraryClosed { points } => area(points),
        ProfileDef::ArbitraryWithVoids { points, voids } => {
            area(points) - voids.iter().map(|ring| area(ring)).sum::<f64>()
        }
        ProfileDef::Rectangle {
            width_feet,
            depth_feet,
        } => width_feet * depth_feet,
        _ => return None,
    };
    positive(result).then_some(result)
}

/// Bottom-plane triangle area of an admitted native saved body. The
/// independent native stored-solid outline must agree before measuring
/// its complex room volume (not outline area times the room's height).
fn room_mesh_volume(
    vertices: &[[f64; 3]],
    triangles: &[BrepTriangle],
    body: &Extrusion,
) -> Option<(f64, &'static str)> {
    connected_body(vertices, triangles)?;
    let area = held_outline_area(body)?;
    let bounds = z_bounds(vertices, triangles)?;
    let height = bounds[1] - bounds[0];
    if !positive(height)
        || !positive(body.height_feet)
        || height > body.height_feet * 1.005
        || bounds[0].abs() > 0.001
    {
        return None;
    }
    let mut floor_area = 0.0;
    for &BrepTriangle(a, b, c) in triangles {
        let [a, b, c] = [
            vertices[a as usize],
            vertices[b as usize],
            vertices[c as usize],
        ];
        if [a, b, c].iter().all(|v| (v[2] - bounds[0]).abs() <= 1e-5) {
            floor_area +=
                ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])).abs() * 0.5;
        }
    }
    if !positive(floor_area) || (area - floor_area).abs() > 0.002 * area.min(floor_area) {
        return None;
    }
    let (volume, method) = if let Some(v) = mesh_volume::closed_mesh_volume(vertices, triangles) {
        (v, "closed_native_room_body_outline_corroborated_volume")
    } else {
        // The upstream helper independently bounds the largest possible
        // volume displacement from closing all tiny open-edge loops to
        // 1e-5 relative. Never fill a genuinely missing room face.
        (
            mesh_volume::bounded_open_mesh_volume(vertices, triangles)?,
            "bounded_native_room_body_outline_corroborated_volume",
        )
    };
    (positive(volume) && volume <= area * height * 1.002).then_some((volume, method))
}

fn z_bounds(vertices: &[[f64; 3]], triangles: &[BrepTriangle]) -> Option<[f64; 2]> {
    let mut low = f64::INFINITY;
    let mut high = f64::NEG_INFINITY;
    for &BrepTriangle(a, b, c) in triangles {
        for id in [a, b, c] {
            let point = vertices.get(id as usize)?;
            if !point.iter().all(|v| v.is_finite()) {
                return None;
            }
            low = low.min(point[2]);
            high = high.max(point[2]);
        }
    }
    (low.is_finite() && high.is_finite() && high > low).then_some([low, high])
}

/// A near-circular vertical prism's *measured tessellated volume*, never an
/// inferred box or a circle snapped to a family name. Every nonhorizontal
/// triangle lies on one fitted ring, caps only at the two vertical extremes,
/// and the already measured closed volume has at most 0.1% circular
/// tessellation deficit. The actual mesh volume remains NetVolume.
/// The radius and depth define a separate unvoided analytic profile for
/// GrossVolume, which still requires all the same mesh evidence gates.
fn circular_space_mesh_volume(
    vertices: &[[f64; 3]],
    triangles: &[BrepTriangle],
) -> Option<(f64, f64)> {
    connected_body(vertices, triangles)?;
    let volume = mesh_volume::closed_mesh_volume(vertices, triangles)?;
    let bounds = z_bounds(vertices, triangles)?;
    let height = bounds[1] - bounds[0];
    let eps_z = 1e-5;
    let mut ring = BTreeSet::<[i64; 2]>::new();
    let mut side = Vec::<[f64; 2]>::new();
    let mut caps = [false; 2];
    for &BrepTriangle(a, b, c) in triangles {
        let xyz = [
            vertices[a as usize],
            vertices[b as usize],
            vertices[c as usize],
        ];
        if xyz.iter().all(|p| (p[2] - xyz[0][2]).abs() <= eps_z) {
            let cap = bounds.iter().position(|z| (xyz[0][2] - z).abs() <= eps_z)?;
            caps[cap] = true;
        } else {
            for p in xyz {
                let key = [(p[0] / 1e-6).round() as i64, (p[1] / 1e-6).round() as i64];
                if ring.insert(key) {
                    side.push([p[0], p[1]]);
                }
            }
        }
    }
    if side.len() < 32 || !caps.into_iter().all(|yes| yes) {
        return None;
    }
    let origin = side[0];
    let distance = |p: [f64; 2]| (p[0] - origin[0]).hypot(p[1] - origin[1]);
    let far = *side
        .iter()
        .max_by(|a, b| distance(**a).total_cmp(&distance(**b)))?;
    let u = [far[0] - origin[0], far[1] - origin[1]];
    let cross = |p: [f64; 2]| u[0] * (p[1] - origin[1]) - u[1] * (p[0] - origin[0]);
    let third = *side
        .iter()
        .max_by(|a, b| cross(**a).abs().total_cmp(&cross(**b).abs()))?;
    let v = [third[0] - origin[0], third[1] - origin[1]];
    let determinant = 2.0 * (u[0] * v[1] - u[1] * v[0]);
    let d2 = |a: [f64; 2]| a[0] * a[0] + a[1] * a[1];
    if determinant.abs() < 1e-8 * d2(u) || !determinant.is_finite() {
        return None;
    }
    let centre = [
        origin[0] + (d2(u) * v[1] - d2(v) * u[1]) / determinant,
        origin[1] + (u[0] * d2(v) - v[0] * d2(u)) / determinant,
    ];
    let radial = |p: [f64; 2]| (p[0] - centre[0]).hypot(p[1] - centre[1]);
    let radius = radial(origin);
    if !positive(radius) {
        return None;
    }
    let tolerance = (radius * 1e-5).max(3e-5);
    if side.iter().any(|p| (radial(*p) - radius).abs() > tolerance)
        || vertices
            .iter()
            .any(|p| radial([p[0], p[1]]) > radius + tolerance)
    {
        return None;
    }
    let analytic = std::f64::consts::PI * radius * radius * height;
    (positive(analytic) && volume <= analytic * 1.00001 && analytic - volume <= analytic * 0.001)
        .then_some((volume, analytic))
}

fn text_property<'a>(set: &'a PropertySet, name: &str) -> Option<&'a str> {
    let mut found = set.properties.iter().filter(|p| p.name == name);
    let PropertyValue::Text(text) = &found.next()?.value else {
        return None;
    };
    found.next().is_none().then_some(text.as_str())
}

fn missing_field(sets: &BTreeMap<usize, Vec<&PropertySet>>, element: usize, field: &str) -> bool {
    sets.get(&element)
        .is_none_or(|sets| sets.len() == 1 && !sets[0].properties.iter().any(|p| p.name == field))
}

/// Only the unvoided rectangular native RoomElem prism convention measured
/// against two independent Revit 2022 saves. Work from actual stored outline
/// segments, not the occurrence bounds or a fitted bounding rectangle.
fn rectangular_room_outline(points: &[(f64, f64)]) -> bool {
    let [a, b, c, d] = points else { return false };
    let edges = [(b.0-a.0,b.1-a.1), (c.0-b.0,c.1-b.1),
                 (d.0-c.0,d.1-c.1), (a.0-d.0,a.1-d.1)];
    let lengths = edges.map(|(x,y)| x.hypot(y));
    if !lengths.into_iter().all(positive) || lengths.iter().any(|l| *l <= 1e-6) {
        return false;
    }
    // Compare adjacent *native* segments, including opposite vectors.
    // Reject skewed quadrilaterals and coincident or self-crossing points.
    let dot = |(x,y):(f64,f64),(u,v):(f64,f64)| x*u+y*v;
    for i in 0..4 {
        let j=(i+1)%4;
        let k=(i+2)%4;
        if dot(edges[i],edges[j]).abs() > 1e-9*lengths[i]*lengths[j]
            || (edges[i].0+edges[k].0).hypot(edges[i].1+edges[k].1) > 1e-7
        {
            return false;
        }
    }
    true
}

/// A complete native six-plane rectangular room, including *both* floor
/// and ceiling faces. The previous generic prism reader admits records
/// missing a cap; this new gross/ceiling path deliberately does not. The
/// cap's own UV rectangle only corroborates the independently assembled
/// outline area; it is never the source of a Qto or a model-box estimate.
fn native_rectangular_room_caps(
    faces: &[crate::partition_room_boundaries::RoomFace],
    bbox: [f64; 6],
    area: f64,
) -> bool {
    use crate::partition_room_boundaries::FaceKind;
    if faces.len() != 6 || !positive(area) || !bbox.iter().all(|v| v.is_finite()) {
        return false;
    }
    let agrees_z = |value: f64, expected: f64| {
        value.is_finite() && (value - expected).abs() <= 1e-6
    };
    let (mut floor, mut ceiling, mut walls) = (0, 0, 0);
    for face in faces {
        if face.cylinder.is_some() {
            return false;
        }
        match face.kind() {
            FaceKind::Horizontal(z) => {
                let [u0, v0, u1, v1] = face.uv_box;
                let cap_area = (u1-u0)*(v1-v0);
                if !positive(cap_area) || (cap_area-area).abs() > 1e-6*cap_area.min(area) {
                    return false;
                }
                if agrees_z(z, bbox[2]) {
                    floor += 1;
                } else if agrees_z(z, bbox[5]) {
                    ceiling += 1;
                } else {
                    return false;
                }
            }
            FaceKind::Vertical { low, high }
                if agrees_z(low, bbox[2]) && agrees_z(high, bbox[5]) =>
            {
                walls += 1;
            }
            _ => return false,
        }
    }
    (floor, ceiling, walls) == (1, 1, 4)
}

/// Opt-in RE-615 legacy-room path, without widening any default decoder.
/// A native RoomElem graph ties the identity and its actual m_height to
/// its own partition. The stored solid's exact outline and prism check
/// are re-run on that partition and matched to the existing body.
fn legacy_room_proposals(rf: &mut RevitFile, model: &IfcModel) -> Vec<Proposal> {
    use super::from_decoded::polygon_area_sqft as area;
    use crate::partition_room_boundaries as prb;
    let mut tags = BTreeMap::<&str, usize>::new();
    let mut qtos = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        match e {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } => {
                *tags.entry(tag.as_str()).or_default() += 1;
            }
            IfcEntity::ElementPropertySet { element, set } if set.name == SPACE => {
                qtos.entry(*element).or_default().push(set);
            }
            _ => {}
        }
    }
    let placements = step_writer::placements(model);
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    // This is a measured exporter convention for the 2022 saved layout,
    // never a generic assertion that all native rooms have a GrossVolume.
    let room_2022 = model.global_ids.revit_version == Some(2022)
        && rf.layout_release().ok() == Some(2022);
    let mut rooms = BTreeMap::<u64, (usize, [f64; 6], f64)>::new();
    let mut room_2022_unvoided = BTreeSet::<u64>::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(set),
            location_feet: Some(at),
            rotation_radians,
            extrusion: Some(body),
            representation_map_index: None,
            solid_shape: None,
            ..
        } = e
        else {
            continue;
        };
        if ifc_type != "IFCSPACE"
            || tags.get(tag.as_str()) != Some(&1)
            || text_property(set, "SpaceKind") != Some("room")
            || text_property(set, "SpaceOutlineSource") != Some("stored_solid")
            || rotation_radians.unwrap_or(0.0).abs() > 1e-10
            || model.body_pieces.contains_key(&element)
            || opened.contains(&element)
            || !matches!(
                placements.get(element),
                Some(Some(Placement::OnStorey(_) | Placement::InBuilding))
            )
            || ![body.width_feet, body.depth_feet, body.height_feet]
                .into_iter()
                .all(positive)
            || !at.iter().all(|v| v.is_finite())
            || (!missing_field(&qtos, element, "Height")
                && !missing_field(&qtos, element, "NetVolume")
                && !(room_2022 && matches!(&body.profile_override,
                    Some(ProfileDef::ArbitraryClosed { points }) if rectangular_room_outline(points))
                    && ["GrossVolume", "GrossFloorArea", "NetFloorArea", "GrossCeilingArea"]
                        .iter().any(|field| missing_field(&qtos, element, field))))
        {
            continue;
        }
        let Some(plan_area) = held_outline_area(body) else {
            continue;
        };
        let Ok(id) = tag.parse::<u32>() else { continue };
        if id == 0 {
            continue;
        }
        let bbox = [
            at[0] - body.width_feet / 2.0,
            at[1] - body.depth_feet / 2.0,
            at[2],
            at[0] + body.width_feet / 2.0,
            at[1] + body.depth_feet / 2.0,
            at[2] + body.height_feet,
        ];
        rooms.insert(u64::from(id), (element, bbox, plan_area));
        if room_2022 && matches!(&body.profile_override,
            Some(ProfileDef::ArbitraryClosed { points }) if rectangular_room_outline(points))
        {
            room_2022_unvoided.insert(u64::from(id));
        }
    }
    if rooms.is_empty() {
        return Vec::new();
    }
    let options = Options {
        selected_ids: rooms.keys().copied().collect(),
        releases: NATIVE_RELEASES,
        ..Options::default()
    };
    let mut records = BTreeMap::<u64, Vec<(String, f64)>>::new();
    let mut strict_2022 = BTreeSet::<u64>::new();
    let result = crate::native_document::extract_graphs(rf, &options, |record| {
        let id = record.identity.element_id;
        let entries = records.entry(id).or_default();
        let Some(graph) = record.graph.as_ref() else {
            entries.push((String::new(), 0.0));
            return Ok(());
        };
        let mut room = graph.objects.iter().filter(|o| o.class_name == "RoomElem");
        let height = room
            .next()
            .and_then(|o| o.fields.get("m_height"))
            .and_then(crate::graph_value::Fv::as_f64);
        if room.next().is_none()
            && graph
                .objects
                .iter()
                .filter(|o| o.class_name == "Face")
                .count()
                >= 2
            && let Some(h) = height.filter(|v| positive(*v))
        {
            entries.push((record.source.stream.clone(), h));
            // Channel 102's complete decoder checks root m_id against the
            // current indexed owner. Do not promote a projected/sibling graph.
            if room_2022_unvoided.contains(&id)
                && record.channel == 102
                && record.status == "complete_bounded_graph"
                && record.diagnostic.is_none()
                && record.class_name.as_deref() == Some("RoomElem")
                && graph.objects.first().is_some_and(|o| o.class_name == "RoomElem")
            {
                strict_2022.insert(id);
            }
        } else {
            entries.push((String::new(), 0.0));
        }
        Ok(())
    });
    let Ok(summary) = result else { return Vec::new() };
    if summary.revit_version != 2022
        || summary.current_records_outside_route != 0
        || !summary.unread_partitions.is_empty()
        || !summary.routed_to_unread_partitions.is_empty()
    {
        strict_2022.clear();
    }
    let mut streams = BTreeMap::<String, BTreeSet<u64>>::new();
    for (&id, entries) in &records {
        if let [(stream, height)] = entries.as_slice()
            && !stream.is_empty()
            && positive(*height)
        {
            streams.entry(stream.clone()).or_default().insert(id);
        }
    }
    let mut out = Vec::new();
    for (stream, ids) in streams {
        let Ok(inflated) = rf.inflated_partition(&stream) else {
            continue;
        };
        let bytes = inflated.bytes();
        let headers = prb::solid_headers_for(bytes, &ids);
        for id in ids {
            let Some(&(element, bbox, expected_area)) = rooms.get(&id) else {
                continue;
            };
            let Some(header) = headers.get(&id) else {
                continue;
            };
            let Some(outline) = prb::outline_of_solids(bytes, header, bbox) else {
                continue;
            };
            if !outline.pieces.is_empty() || !prb::prism_of_solids(bytes, header, bbox) {
                continue;
            }
            let native_area = area(&outline.outer_xy)
                - outline.inner_xy.iter().map(|ring| area(ring)).sum::<f64>();
            let height = records[&id][0].1;
            let depth = bbox[5] - bbox[2];
            if !positive(native_area)
                || !positive(depth)
                || (native_area - expected_area).abs() > 1e-6 * native_area.min(expected_area)
            {
                continue;
            }
            // Restrict the opt-in legacy compatibility path further to
            // cases where the stored native room height corroborates the
            // prism depth; do not invent a Height from a clear ceiling.
            if (height - depth).abs() > 1e-6 * height.min(depth) {
                continue;
            }
            if missing_field(&qtos, element, "NetVolume") {
                out.push(Proposal {
                    element,
                    qto_set: SPACE,
                    field: "NetVolume",
                    value: native_area * depth * FT * FT * FT,
                    unit: "m3",
                    method: "legacy_native_room_stored_prism_volume",
                });
            }
            if missing_field(&qtos, element, "Height") {
                out.push(Proposal {
                    element,
                    qto_set: SPACE,
                    field: "Height",
                    value: height * FT,
                    unit: "m",
                    method: "legacy_native_room_height_prism_confirmed",
                });
            }
            // The exact current native stored solid is a single unvoided
            // rectangular vertical prism, with its own independently
            // stored room height equal to the prism depth. 2022's measured
            // gross and net floor area and gross ceiling area therefore
            // have the same native outline area, and its gross volume is
            // the outer profile area times its native height. Prior review
            // quantities are promoted here only if the native proof passes,
            // never copied from a reference, a box, or a held net quantity.
            if strict_2022.contains(&id)
                && header.len() == 1
                && outline.inner_xy.is_empty()
                && rectangular_room_outline(&outline.outer_xy)
                && native_rectangular_room_caps(&prb::solid_faces(bytes, header[0]), bbox, native_area)
            {
                let unique_held = |field| -> Option<&PropertyValue> {
                    let [qto] = qtos.get(&element)?.as_slice() else { return None };
                    let mut rows = qto.properties.iter().filter(|p| p.name == field);
                    let p = rows.next()?;
                    rows.next().is_none().then_some(&p.value)
                };
                let agrees = |v: f64, expected: f64| {
                    positive(v) && (v-expected).abs() <= 1e-6 * v.min(expected)
                };
                // Existing quantities, if any, must corroborate this
                // native proof. Their values and provenance are untouched.
                let height_ok = missing_field(&qtos, element, "Height")
                    || matches!(unique_held("Height"),
                        Some(PropertyValue::LengthFeet(v) | PropertyValue::PositiveLengthFeet(v))
                        if agrees(*v, height));
                let net_ok = missing_field(&qtos, element, "NetVolume")
                    || matches!(unique_held("NetVolume"), Some(PropertyValue::VolumeCubicFeet(v))
                        if agrees(*v, native_area * height));
                if height_ok && net_ok {
                    for (field, value, unit, method) in [
                        ("GrossFloorArea", native_area * FT * FT, "m2",
                         "revit_2022_native_unvoided_room_rectangle_prism_area"),
                        ("NetFloorArea", native_area * FT * FT, "m2",
                         "revit_2022_native_unvoided_room_rectangle_prism_area"),
                        ("GrossCeilingArea", native_area * FT * FT, "m2",
                         "revit_2022_native_unvoided_room_rectangle_prism_area"),
                        ("GrossVolume", native_area * height * FT * FT * FT, "m3",
                         "revit_2022_native_unvoided_room_rectangle_prism_gross_volume"),
                    ] {
                        if missing_field(&qtos, element, field) {
                            out.push(Proposal { element, qto_set: SPACE, field, value, unit, method });
                        }
                    }
                }
            }
        }
    }
    out
}

fn saved_space_body_proposals(model: &IfcModel, prior: &[Proposal]) -> Vec<Proposal> {
    let mut tags = BTreeMap::<&str, usize>::new();
    let mut qtos = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for e in &model.entities {
        match e {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } => {
                *tags.entry(tag.as_str()).or_default() += 1;
            }
            IfcEntity::ElementPropertySet { element, set } if set.name == SPACE => {
                qtos.entry(*element).or_default().push(set);
            }
            _ => {}
        }
    }
    let placements = step_writer::placements(model);
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    let mut out = Vec::new();
    for (element, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid: Some(tag),
            property_set: Some(set),
            solid_shape:
                Some(
                    SolidShape::TriangulatedFaceSet {
                        vertices_feet,
                        triangles,
                    }
                    | SolidShape::FacetedBrep {
                        vertices_feet,
                        triangles,
                    },
                ),
            extrusion,
            representation_map_index: None,
            ..
        } = e
        else {
            continue;
        };
        if ifc_type != "IFCSPACE"
            || tags.get(tag.as_str()) != Some(&1)
            || !matches!(tag.parse::<u32>(), Ok(id) if id > 0)
            || text_property(set, "BodySource") != Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
            || model.body_pieces.contains_key(&element)
            || opened.contains(&element)
            || !matches!(
                placements.get(element),
                Some(Some(Placement::OnStorey(_) | Placement::InBuilding))
            )
            || !missing_field(&qtos, element, "NetVolume")
            || prior
                .iter()
                .any(|p| p.element == element && p.qto_set == SPACE && p.field == "NetVolume")
        {
            continue;
        }
        let measurement = match text_property(set, "SpaceKind") {
            Some("room")
                if matches!(
                    text_property(set, "SpaceOutlineSource"),
                    Some("stored_solid" | "stored_solid_faces" | "stored_solid_edges")
                ) =>
            {
                extrusion
                    .as_ref()
                    .and_then(|body| room_mesh_volume(vertices_feet, triangles, body))
            }
            Some("family_instance")
                if text_property(set, "RevitClass") == Some("FamilyInstance") =>
            {
                let Some((mesh, analytic)) = circular_space_mesh_volume(vertices_feet, triangles)
                else {
                    continue;
                };
                // RE-296/417: the 2024 exporter writes GrossVolume for
                // circular family-instance spaces as mapped extrusions.
                // The largest outer loop of this independently measured
                // cylinder is its only loop. Do not infer the gross value
                // from NetVolume, and do not extend to room prisms or
                // unmeasured releases. The existing M6 NetVolume gates
                // admit exactly the same bodies as before.
                if model.global_ids.revit_version == Some(2024)
                    && missing_field(&qtos, element, "GrossVolume")
                {
                    out.push(Proposal {
                        element,
                        qto_set: SPACE,
                        field: "GrossVolume",
                        value: analytic * FT * FT * FT,
                        unit: "m3",
                        method: "revit_2024_native_family_space_unvoided_circular_profile_gross_volume",
                    });
                }
                Some((
                    mesh,
                    "native_family_space_closed_circular_prism_mesh_volume",
                ))
            }
            _ => None,
        };
        if let Some((volume, method)) = measurement {
            out.push(Proposal {
                element,
                qto_set: SPACE,
                field: "NetVolume",
                value: volume * FT * FT * FT,
                unit: "m3",
                method,
            });
        }
    }
    out
}

/// Only the specific Revit 2024 shifted planar topology recovery path,
/// using the same native owner record as the existing saved-graphics pass.
/// A native solid in another partition or a second solid is not accepted.
fn shifted_room_proposals(
    rf: &mut RevitFile,
    model: &IfcModel,
    streams: BTreeMap<String, BTreeSet<u64>>,
    rooms: &BTreeMap<u64, usize>,
    prior: &[Proposal],
) -> Vec<Proposal> {
    use super::bimcollect_room_topology::measure;
    use crate::partition_room_boundaries as prb;
    if model.global_ids.revit_version != Some(2024) {
        return Vec::new();
    }
    let opened = super::saved_meshes::opened_hosts(&model.entities);
    let mut out = Vec::new();
    for (stream, ids) in streams {
        let ids: BTreeSet<_> = ids
            .into_iter()
            .filter(|id| {
                rooms.get(id).is_some_and(|element| {
                    !prior.iter().any(|p| {
                        p.element == *element && p.qto_set == SPACE && p.field == "NetVolume"
                    })
                })
            })
            .collect();
        if ids.is_empty() {
            continue;
        }
        let Ok(inflated) = rf.inflated_partition(&stream) else {
            continue;
        };
        let bytes = inflated.bytes();
        let headers = prb::solid_headers_for(bytes, &ids);
        for id in ids {
            let Some(&element) = rooms.get(&id) else {
                continue;
            };
            let Some([header]) = headers.get(&id).map(Vec::as_slice) else {
                continue;
            };
            // The direct 64-bit id + tag layout alone was measured.
            if bytes.get(*header + 8..*header + 12) != Some(prb::ROOM_SOLID_TAG.as_slice()) {
                continue;
            }
            let IfcEntity::BuildingElement {
                ifc_type,
                property_set: Some(set),
                location_feet: Some(at),
                rotation_radians,
                extrusion: Some(body),
                representation_map_index: None,
                ..
            } = &model.entities[element]
            else {
                continue;
            };
            let mut id_properties = set.properties.iter().filter(|p| p.name == "ElementId");
            if ifc_type != "IFCSPACE"
                || text_property(set, "SpaceKind") != Some("room")
                || text_property(set, "RevitClass") != Some("RoomElem")
                || text_property(set, "SourceStream") != Some(stream.as_str())
                || !matches!(id_properties.next().map(|p|&p.value), Some(PropertyValue::Integer(v)) if u64::try_from(*v).ok()==Some(id))
                || id_properties.next().is_some()
                || !matches!(
                    text_property(set, "SpaceOutlineSource"),
                    Some(
                        "record_box"
                            | "stored_solid"
                            | "stored_solid_faces"
                            | "stored_solid_approximate"
                            | "stored_solid_edges"
                    )
                )
                || rotation_radians.unwrap_or(0.).abs() > 1e-10
                || model.body_pieces.contains_key(&element)
                || opened.contains(&element)
                || ![body.width_feet, body.depth_feet, body.height_feet]
                    .into_iter()
                    .all(positive)
                || !at.iter().all(|v| v.is_finite())
            {
                continue;
            }
            let bbox = [
                at[0] - body.width_feet / 2.,
                at[1] - body.depth_feet / 2.,
                at[2],
                at[0] + body.width_feet / 2.,
                at[1] + body.depth_feet / 2.,
                at[2] + body.height_feet,
            ];
            let Some(native) = prb::solid_topology_shifted_planar(bytes, *header) else {
                continue;
            };
            let Some(m) = measure(&native) else {
                continue;
            };
            // The actual record envelope is an independent ownership and
            // placement corroboration, never the source of the quantity.
            // A room's retained ceiling may stop below its unbounded height.
            let tol = 0.0025;
            if [0, 1, 2, 3, 4]
                .into_iter()
                .any(|i| (m.bbox[i] - bbox[i]).abs() > tol)
                || m.bbox[5] > bbox[5] + tol
                || !positive(m.bbox[5] - m.bbox[2])
                || m.bound > 1e-4 * m.volume
            {
                continue;
            }
            out.push(Proposal {
                element,
                qto_set: SPACE,
                field: "NetVolume",
                value: m.volume * FT * FT * FT,
                unit: "m3",
                method: "revit_2024_native_room_shifted_planar_closed_topology_volume",
            });
        }
    }
    out
}

pub(super) fn propose(rf: &mut RevitFile, model: &IfcModel) -> Vec<Proposal> {
    let version = model.global_ids.revit_version.unwrap_or(0);
    // RE-294 and RE-296 were measured on these releases. Restrict recovery
    // rather than silently changing the conventions of any other exporter.
    if !matches!(version, 2024 | 2025) {
        return if (2015..=2023).contains(&version) {
            legacy_room_proposals(rf, model)
        } else {
            Vec::new()
        };
    }
    let mut tags = BTreeMap::<&str, Vec<usize>>::new();
    let mut space_qtos = BTreeMap::<usize, Vec<&PropertySet>>::new();
    for (i, entity) in model.entities.iter().enumerate() {
        match entity {
            IfcEntity::BuildingElement {
                type_guid: Some(tag),
                ..
            } => {
                tags.entry(tag).or_default().push(i);
            }
            IfcEntity::ElementPropertySet { element, set } if set.name == SPACE => {
                space_qtos.entry(*element).or_default().push(set);
            }
            _ => {}
        }
    }
    let mut out = Vec::new();
    // RE-294: Revit 2024 explicitly exports a covering's material layer
    // thickness as Width. Revit 2025/26 do not. Every 2024 candidate that
    // passed these pre-existing native placed-layer evidence gates was
    // independently matched in the M4 reference census (95 of 95).
    if version == 2024 {
        for row in bimcollect_quantity_recovery::supplemental(model) {
            if row.ifc_class != "IFCCOVERING"
                || row.qto_set != COVERING
                || row.field != "Width"
                || row.unit != "m"
                || row.method != "native_placed_layer_thickness_review"
            {
                continue;
            }
            let Some([element]) = tags.get(row.element_id.as_str()).map(Vec::as_slice) else {
                continue;
            };
            out.push(Proposal {
                element: *element,
                qto_set: COVERING,
                field: "Width",
                value: row.value,
                unit: "m",
                method: "revit_2024_native_placed_covering_layer_thickness",
            });
        }
    }

    // RE-297 section 3: a native Wall exported as a covering gets its
    // type's exact compound structure thickness. The checked type source
    // may be available on walls whose layer bands are unplaced (their
    // exterior normal was not read). Do not use the other thickness
    // source, which merely reads the bounding box's thin axis.
    if version == 2024 {
        for (tag, entries) in &tags {
            let [element] = entries.as_slice() else {
                continue;
            };
            let IfcEntity::BuildingElement {
                ifc_type,
                property_set: Some(set),
                ..
            } = &model.entities[*element]
            else {
                continue;
            };
            if ifc_type != "IFCCOVERING" || tag.parse::<u32>().ok().filter(|id| *id > 0).is_none() {
                continue;
            }
            let unique = |wanted: &str| {
                let mut rows = set.properties.iter().filter(|p| p.name == wanted);
                let property = rows.next()?;
                rows.next().is_none().then_some(&property.value)
            };
            if !matches!(unique("RevitClass"), Some(PropertyValue::Text(class)) if matches!(class.as_str(), "Wall" | "SWall"))
                || !matches!(
                    unique("ThicknessResolved"),
                    Some(PropertyValue::Boolean(true))
                )
                || !matches!(unique("ThicknessSource"), Some(PropertyValue::Text(source))
                    if source == super::export_content::WALL_TYPE_THICKNESS_SOURCE)
            {
                continue;
            }
            let Some(PropertyValue::LengthFeet(feet) | PropertyValue::PositiveLengthFeet(feet)) =
                unique("Thickness")
            else {
                continue;
            };
            if !feet.is_finite() || *feet <= 0.0 {
                continue;
            }
            let agrees =
                |other: f64| other.is_finite() && other > 0.0 && (other - *feet).abs() <= 1e-3;
            // A separately read layer band list, when present, must be
            // a wall's own list and agree with the exact native type field.
            let disagreement = tag
                .parse::<u32>()
                .ok()
                .and_then(|id| model.element_layers.get(&id))
                .is_some_and(|layers| {
                    layers.stacked
                        || layers.layers.is_empty()
                        || layers
                            .layers
                            .iter()
                            .any(|l| !l.width_feet.is_finite() || l.width_feet <= 0.0)
                        || !agrees(layers.layers.iter().map(|l| l.width_feet).sum())
                });
            if disagreement {
                out.retain(|p| !(p.element == *element && p.field == "Width"));
                continue;
            }
            if let Some(held) = out
                .iter()
                .find(|p| p.element == *element && p.field == "Width")
            {
                if !agrees(held.value / FT) {
                    out.retain(|p| !(p.element == *element && p.field == "Width"));
                }
                continue;
            }
            out.push(Proposal {
                element: *element,
                qto_set: COVERING,
                field: "Width",
                value: *feet * FT,
                unit: "m",
                method: "revit_2024_native_wall_covering_compound_type_thickness",
            });
        }
    }

    // RE-296 section 6: Revit 2025 explicitly writes the three floor
    // and ceiling area quantities, each the room outline's area where
    // the room is a verified unvoided native prism. The matching 2024
    // exporter writes none of these, and we don't extrapolate the rule.
    if version == 2025 {
        for row in bimcollect_quantity_recovery::supplemental(model) {
            if row.ifc_class != "IFCSPACE"
                || row.qto_set != SPACE
                || !matches!(
                    row.field,
                    "GrossFloorArea" | "NetFloorArea" | "GrossCeilingArea"
                )
                || row.unit != "m2"
                || row.method != "unvoided_native_room_prism_outline_area_review"
            {
                continue;
            }
            let Some([element]) = tags.get(row.element_id.as_str()).map(Vec::as_slice) else {
                continue;
            };
            out.push(Proposal {
                element: *element,
                qto_set: SPACE,
                field: row.field,
                value: row.value,
                unit: "m2",
                method: "revit_2025_unvoided_native_room_prism_outline_area",
            });
        }
    }

    // RE-296: Revit's NetVolume on a room is the volume of its stored
    // closed solid, not floor-plan area times a bounding-box height.
    // The existing default reader covers rooms whose native solid is a
    // prism. For missing cases try only the room's own complete, flat,
    // connected, oriented native saved solid directly by ElementId.
    let placements = step_writer::placements(model);
    let mut rooms = BTreeMap::new();
    for (tag, entries) in tags {
        let [element] = entries.as_slice() else {
            continue;
        };
        let IfcEntity::BuildingElement {
            ifc_type,
            property_set: Some(set),
            ..
        } = &model.entities[*element]
        else {
            continue;
        };
        if ifc_type != "IFCSPACE"
            || set.name == SPACE
            || !matches!(
                placements.get(*element),
                Some(Some(Placement::OnStorey(_) | Placement::InBuilding))
            )
            || !set.properties.iter().any(|p| {
                p.name == "SpaceKind" && matches!(&p.value, PropertyValue::Text(v) if v == "room")
            })
            || space_qtos.get(element).is_some_and(|sets| {
                sets.len() != 1 || sets[0].properties.iter().any(|p| p.name == "NetVolume")
            })
        {
            continue;
        }
        if let Ok(id) = tag.parse::<u32>() {
            if id > 0 {
                rooms.insert(u64::from(id), *element);
            }
        }
    }
    if rooms.is_empty() {
        let extra = saved_space_body_proposals(model, &out);
        out.extend(extra);
        return out;
    }
    let options = Options {
        selected_ids: rooms.keys().copied().collect(),
        releases: NATIVE_RELEASES,
        max_graph_values: GRAPH_VALUES,
        max_graph_objects: 1_000_000,
        ..Options::default()
    };
    let mut raw_streams = BTreeMap::<String, BTreeSet<u64>>::new();
    if let Ok(scene) = extract_at_detail(rf, &options, 3) {
        let mut counts = BTreeMap::<u64, usize>::new();
        for native in &scene.elements {
            *counts.entry(native.identity.element_id).or_default() += 1;
        }
        for native in &scene.elements {
            let id = native.identity.element_id;
            if native.id != id || counts.get(&id) != Some(&1) {
                continue;
            }
            let Some(&element) = rooms.get(&id) else {
                continue;
            };
            if version == 2024 {
                if let Some(stream) = native
                    .source
                    .get("stream")
                    .and_then(|v| v.as_str())
                    .filter(|s| !s.is_empty())
                {
                    raw_streams.entry(stream.to_owned()).or_default().insert(id);
                }
            }
            if native.status != "decoded_saved_graphics" {
                continue;
            }
            let Some(volume) = one_connected_volume(&native.meshes) else {
                continue;
            };
            out.push(Proposal {
                element,
                qto_set: SPACE,
                field: "NetVolume",
                value: volume * FT * FT * FT,
                unit: "m3",
                method: "closed_native_room_saved_graphics_volume",
            });
        }
    }
    let extra = saved_space_body_proposals(model, &out);
    out.extend(extra);
    let extra = shifted_room_proposals(rf, model, raw_streams, &rooms, &out);
    out.extend(extra);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn m13_native_room_prism_requires_two_explicit_matching_caps() {
        use crate::partition_room_boundaries::RoomFace;
        let cap = |z| RoomFace {
            uv_box: [0.,0.,8.,6.], origin: [0.,0.,z],
            u: [1.,0.,0.], v:[0.,1.,0.], cylinder: None,
        };
        let wall = RoomFace {
            uv_box: [0.,0.,8.,2.], origin: [0.,0.,0.],
            u: [1.,0.,0.], v:[0.,0.,1.], cylinder: None,
        };
        let bbox = [0.,0.,0.,8.,6.,2.];
        let complete = [cap(0.),cap(2.),wall,wall,wall,wall];
        assert!(native_rectangular_room_caps(&complete,bbox,48.));
        assert!(!native_rectangular_room_caps(&complete[1..],bbox,48.));
        let mut duplicate = complete;
        duplicate[1] = cap(0.);
        assert!(!native_rectangular_room_caps(&duplicate,bbox,48.));
        let mut wrong_z = complete;
        wrong_z[1] = cap(1.9);
        assert!(!native_rectangular_room_caps(&wrong_z,bbox,48.));
        let mut wrong_area = complete;
        wrong_area[1].uv_box[3] = 5.;
        assert!(!native_rectangular_room_caps(&wrong_area,bbox,48.));
        let mut short_wall = complete;
        short_wall[3].uv_box[3] = 1.9;
        assert!(!native_rectangular_room_caps(&short_wall,bbox,48.));
    }

    #[test]
    fn m13_unvoided_room_rectangle_native_segments_only() {
        let rectangle = [(0., 0.), (8., 0.), (8., 6.), (0., 6.)];
        assert!(rectangular_room_outline(&rectangle));
        let rotated = [(0., 0.), (4., 4.), (1., 7.), (-3., 3.)];
        assert!(rectangular_room_outline(&rotated));
        assert!(!rectangular_room_outline(&[(0.,0.), (8.,0.), (8.1,6.), (0.,6.)]));
        assert!(!rectangular_room_outline(&[(0.,0.), (8.,6.), (8.,0.), (0.,6.)]));
        assert!(!rectangular_room_outline(&[(0.,0.), (8.,0.), (8.,0.), (0.,6.)]));
        assert!(!rectangular_room_outline(&[(0.,0.), (8.,0.), (8.,6.)]));
        assert!(!rectangular_room_outline(&[(0.,0.), (8.,0.), (f64::NAN,6.), (0.,6.)]));
    }


    fn cylinder(segments: u32, radius: f64, depth: f64) -> (Vec<[f64; 3]>, Vec<BrepTriangle>) {
        let mut vertices = Vec::new();
        for z in [0.0, depth] {
            vertices.extend((0..segments).map(|i| {
                let theta = std::f64::consts::TAU * f64::from(i) / f64::from(segments);
                [radius * theta.cos(), radius * theta.sin(), z]
            }));
        }
        let bottom = 2 * segments;
        let top = bottom + 1;
        vertices.push([0.0, 0.0, 0.0]);
        vertices.push([0.0, 0.0, depth]);
        let mut triangles = Vec::new();
        for i in 0..segments {
            let j = (i + 1) % segments;
            triangles.push(BrepTriangle(i, j, i + segments));
            triangles.push(BrepTriangle(j, j + segments, i + segments));
            triangles.push(BrepTriangle(bottom, j, i));
            triangles.push(BrepTriangle(top, i + segments, j + segments));
        }
        (vertices, triangles)
    }

    #[test]
    fn circular_space_gross_is_analytic_not_tessellated_net() {
        let (vertices, triangles) = cylinder(128, 2.0, 3.0);
        let (net, gross) = circular_space_mesh_volume(&vertices, &triangles).unwrap();
        let expected = 12.0 * std::f64::consts::PI;
        assert!((gross - expected).abs() < 1e-9);
        assert!(net < gross);
        assert!((gross - net) / gross < 0.001);
    }

    #[test]
    fn circular_space_gross_rejects_coarse_or_radially_distorted_body() {
        let (vertices, triangles) = cylinder(32, 2.0, 3.0);
        assert!(circular_space_mesh_volume(&vertices, &triangles).is_none());
        let (mut vertices, triangles) = cylinder(128, 2.0, 3.0);
        vertices[0][0] += 0.01;
        assert!(circular_space_mesh_volume(&vertices, &triangles).is_none());
    }

    #[test]
    fn circular_space_gross_rejects_open_or_non_horizontal_caps() {
        let (mut vertices, mut triangles) = cylinder(128, 2.0, 3.0);
        let missing = triangles.pop().unwrap();
        assert!(circular_space_mesh_volume(&vertices, &triangles).is_none());
        triangles.push(missing);
        vertices[128][2] -= 0.01;
        assert!(circular_space_mesh_volume(&vertices, &triangles).is_none());
    }

    #[test]
    fn circular_space_gross_rejects_disconnected_bodies() {
        let (mut vertices, mut triangles) = cylinder(128, 2.0, 3.0);
        let (other_vertices, other_triangles) = cylinder(128, 2.0, 3.0);
        let base = vertices.len() as u32;
        vertices.extend(other_vertices.into_iter().map(|[x, y, z]| [x + 5.0, y, z]));
        triangles.extend(
            other_triangles
                .into_iter()
                .map(|BrepTriangle(a, b, c)| BrepTriangle(base + a, base + b, base + c)),
        );
        assert!(circular_space_mesh_volume(&vertices, &triangles).is_none());
    }
}
