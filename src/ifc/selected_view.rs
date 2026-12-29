//! Opt-in native floor-plan geometry preview. It intersects supported model
//! bodies at a corroborated native plan cut elevation, and clips their actual
//! section linework to the native rectangular XY crop. It is NOT a rendered
//! Revit view, plotted sheet, or a view-membership / visibility extractor.
use super::{
    IfcModel,
    body_geometry::{Body, Placement, element_body, exact_section, extrusion_rings},
    entities::{IfcEntity, ProfileDef, PropertySet, PropertyValue, SolidShape},
    sheet::SheetOptions,
    step_writer,
};
use crate::{
    RevitFile,
    views::{View, ViewCatalog, ViewFrame, ViewKind},
};
use anyhow::{Context, Result, bail, ensure};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;

#[path = "selected_plan_geometry.rs"]
mod geometry;
use geometry::{
    Crop, Segment, dot, native_cut_height, native_level_plane_height, triangle_section,
    valid_floor_axes,
};

const MAX_ELEMENT_VERTICES: usize = 250_000;
const MAX_ELEMENT_TRIANGLES: usize = 250_000;
const MAX_SEGMENTS: usize = 1_000_000;
const CUT_TOLERANCE: f64 = 1e-8;

/// Explicit contract for selected-plan geometry previews, in Revit model
/// feet. SVG Y is inverted; no annotation crop, plot scale, or sheet
/// viewport rotation is included.
#[derive(Debug, Clone)]
pub struct SelectedPlanSvg {
    pub svg: String,
    pub view_id: u64,
    pub level_id: u64,
    pub cut_elevation_feet: f64,
    pub drawn_elements: usize,
    pub drawn_segments: usize,
    pub skipped_unsupported_elements: usize,
}

struct Plan {
    id: u64,
    level_id: u64,
    name: String,
    level_elevation: f64,
    cut_offset: f64,
    cut_elevation: f64,
    frame: ViewFrame,
    crop: Crop,
}

fn plan_for(view: &View, level_z: f64) -> Result<Plan> {
    ensure!(
        view.kind == ViewKind::Plan && view.class == "DBViewPlan",
        "view {} is not a native plan; sections, elevations, sheets and other types are unsupported",
        view.id
    );
    ensure!(
        view.is_template == Some(false),
        "view {} is a template or has unknown template status",
        view.id
    );
    let level_id = view
        .generated_level_id
        .filter(|&id| id > 0)
        .context("plan's native associated Level is unavailable")?;
    let viewer = view
        .viewer
        .as_ref()
        .context("plan has no decoded native Viewer")?;
    ensure!(
        viewer.reflected == Some(false),
        "reflected/ceiling or unknown plan direction is unsupported"
    );
    let frame = viewer.frame.context("plan has no measured native frame")?;
    let plane = view.plane.context("plan has no measured native plane")?;
    ensure!(
        valid_floor_axes(
            frame.origin,
            frame.right,
            frame.up,
            frame.look,
            plane.origin,
            plane.right,
            plane.up,
            plane.look
        ),
        "native plan plane/frame directions disagree"
    );
    let native_crop = viewer
        .crop
        .context("plan crop is off or unavailable; no fallback extent is inferred")?;
    ensure!(
        native_crop.active.x_min
            && native_crop.active.x_max
            && native_crop.active.y_min
            && native_crop.active.y_max,
        "plan needs all four active native XY crop bounds"
    );
    let crop = Crop::new(
        [native_crop.x_min, native_crop.y_min],
        [native_crop.x_max, native_crop.y_max],
    )
    .context("native XY crop is not a valid finite rectangle")?;
    let range = view
        .view_range
        .context("native plan cut range is unavailable")?;
    // The measured native records of nonzero storeys hold absolute model
    // elevations, not a height to be added to the Level a second time.
    // Require exact corroboration of the raw bottom with the associated
    // native Level; with an offset/ambiguous bottom, refuse this preview.
    let (cut_elevation, cut_offset) = native_cut_height(
        level_z,
        range.bottom,
        range.cut_plane,
        range.top,
        range.view_depth,
    )
    .context("native plan range is invalid or its bottom does not match the associated Level")?;
    // Floor-plan crop Z is often inactive (e.g. #1117's API truth). Where
    // a Z side does bind the view, do not section outside that side.
    let frame_z = dot([0., 0., cut_elevation - frame.origin[2]], frame.look);
    ensure!(
        !native_crop.active.z_min
            || (native_crop.z_min.is_finite() && frame_z >= native_crop.z_min - CUT_TOLERANCE),
        "cut elevation is outside active native Z minimum"
    );
    ensure!(
        !native_crop.active.z_max
            || (native_crop.z_max.is_finite() && frame_z <= native_crop.z_max + CUT_TOLERANCE),
        "cut elevation is outside active native Z maximum"
    );
    Ok(Plan {
        id: view.id,
        level_id,
        name: view.name.clone(),
        level_elevation: level_z,
        cut_offset,
        cut_elevation,
        frame,
        crop,
    })
}

/// Read the selected native view and its associated Level, then build the
/// ordinary geometry export and produce the cropped section preview.
/// Failure is explicit for unproved or unsupported native views. This
/// separate entry point does not modify the default model/plan/IFC export.
pub fn render_selected_plan_svg(
    rf: &mut RevitFile,
    view_id: u64,
    options: &SheetOptions,
) -> Result<SelectedPlanSvg> {
    let release = rf.layout_release()?;
    let catalog = ViewCatalog::read(rf)?;
    let mut views = catalog.views.iter().filter(|v| v.id == view_id);
    let view = views.next().context("native view ID is unavailable")?;
    ensure!(views.next().is_none(), "ambiguous native view ID");
    ensure!(
        view.kind == ViewKind::Plan && view.is_template == Some(false),
        "selected view must be a non-template native floor plan"
    );
    let level_id = view
        .generated_level_id
        .context("plan's native associated Level is unavailable")?;
    let levels = crate::partition_level_records::recover_partition_levels(rf, release)?;
    let mut matches = levels
        .iter()
        .filter(|l| u64::from(l.element_id) == level_id);
    let level_z = match matches.next() {
        Some(level) => {
            ensure!(
                matches.next().is_none(),
                "ambiguous native associated Level"
            );
            level.elevation_feet
        }
        None if release == 2020 => level_datum_from_owned_planes(rf, level_id)?
            .context("native associated Level elevation could not be independently decoded")?,
        None => bail!("native associated Level elevation could not be independently decoded"),
    };
    let plan = plan_for(view, level_z)?;
    let run = super::run_export(
        rf,
        &super::ExportOptions::default().with_mode(super::ExportQualityMode::Geometry),
    )?;
    render(&run.model, &plan, options, run.unread.len())
}

/// The public 2020 #1117 API fixture has two zero-elevation Levels,
/// causing the whole-storey recovery to refuse its list. Read only the
/// selected current native Level's own two surface pointers instead.
/// Actual Level 2470 and 2471 graphs were independently measured at
/// 0 and 12 feet respectively; do not widen this release-specific path.
fn level_datum_from_owned_planes(rf: &mut RevitFile, id: u64) -> Result<Option<f64>> {
    use crate::native_document::{self, Options};
    use crate::native_parameters::ObjectGraph;
    use crate::native_saved_mesh::pointer;
    fn elevation(graph: &ObjectGraph, id: u64) -> Option<f64> {
        let root = graph.objects.first()?;
        if root.class_name != "Level"
            || crate::native_json::identifier_u64(root.fields.get("m_id")?) != Some(id)
            || root.fields.get("m_text")?.as_str()?.is_empty()
        {
            return None;
        }
        let face = pointer(graph, 0, root.fields.get("m_pFace")?).ok()??;
        let surface = pointer(graph, 0, root.fields.get("m_pSurface")?).ok()??;
        let face_object = graph.objects.get(face)?;
        if face_object.class_name != "Face" {
            return None;
        }
        let face_surface = pointer(graph, face, face_object.fields.get("m_pSurf")?).ok()??;
        if face_surface == surface
            || graph
                .objects
                .iter()
                .filter(|o| o.class_name == "Plane")
                .count()
                != 2
        {
            return None;
        }
        let vectors = |index: usize| -> Option<[[f64; 3]; 3]> {
            let p = graph.objects.get(index)?;
            if p.class_name != "Plane" {
                return None;
            }
            let get = |name| crate::native_json::finite_triple(p.fields.get(name)?);
            Some([get("m_origin")?, get("m_xVec")?, get("m_yVec")?])
        };
        let [a, x, y] = vectors(surface)?;
        let [b, u, v] = vectors(face_surface)?;
        native_level_plane_height(a, x, y, b, u, v)
    }
    if id == 0 {
        return Ok(None);
    }
    let options = Options {
        selected_ids: [id].into(),
        channels: [102].into(),
        releases: 2020..=2020,
        ..Default::default()
    };
    let (mut records, mut level) = (0usize, None);
    let summary = native_document::extract_graphs(rf, &options, |record| {
        if record.identity.element_id != id {
            return Ok(());
        }
        records += 1;
        if records == 1
            && record.channel == 102
            && record.class_name.as_deref() == Some("Level")
            && record.status == "complete_bounded_graph"
            && record.diagnostic.is_none()
            && let Some(graph) = record.graph.as_ref()
        {
            level = elevation(graph, id);
        }
        Ok(())
    })?;
    if records != 1
        || summary.refused_graph_ids.contains(&id)
        || !summary.unread_partitions.is_empty()
    {
        return Ok(None);
    }
    Ok(level)
}

fn finite_location(at: [f64; 3], rotation: Option<f64>) -> bool {
    geometry::finite_xyz(at) && rotation.is_none_or(f64::is_finite)
}
fn text_property<'a>(set: Option<&'a PropertySet>, name: &str) -> Option<&'a str> {
    let mut p = set?.properties.iter().filter(|p| p.name == name);
    let v = &p.next()?.value;
    if p.next().is_some() {
        return None;
    }
    match v {
        PropertyValue::Text(v) | PropertyValue::Label(v) => Some(v),
        _ => None,
    }
}
fn true_property(set: Option<&PropertySet>, name: &str) -> bool {
    let Some(set) = set else { return false };
    let mut p = set.properties.iter().filter(|p| p.name == name);
    p.next()
        .is_some_and(|p| matches!(p.value, PropertyValue::Boolean(true)))
        && p.next().is_none()
}
fn native_tag(tag: Option<&str>) -> Option<&str> {
    let tag = tag?;
    let id = tag.parse::<u64>().ok()?;
    (id > 0 && !tag.starts_with('0') && tag.bytes().all(|b| b.is_ascii_digit())).then_some(tag)
}
fn real_guid(model: &IfcModel, index: usize) -> Option<&str> {
    model
        .global_ids
        .elements
        .get(&index)
        .map(String::as_str)
        .filter(|id| {
            id.len() == 22
                && id
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'$')
        })
}
fn view_point(at: [f64; 3], plan: &Plan) -> [f64; 3] {
    let d = std::array::from_fn(|i| at[i] - plan.frame.origin[i]);
    [dot(d, plan.frame.right), dot(d, plan.frame.up), at[2]]
}
/// A deliberately bounded subset of the ordinary geometry export. Native
/// triangle faces are sliced without a convex hull or a box fallback. For
/// direct, measured vertical line profiles, validate the original rings
/// with exact_section and use their edges; no generated arc polygons.
fn element_section(
    body: Body<'_>,
    placement: Placement,
    source: &str,
    set: Option<&PropertySet>,
    plan: &Plan,
) -> Result<Vec<Segment>, ()> {
    let mut segments = Vec::<Segment>::new();
    let extrusion = match body {
        Body::Extrusion(e) => Some(e),
        Body::Solid(SolidShape::ExtrudedArea(e)) => Some(e),
        _ => None,
    };
    if let Some(e) = extrusion {
        let direct = matches!(
            source,
            "partition_wall_centreline"
                | "partition_wall_centreline_layer_joins"
                | "partition_element_record_join_trimmed"
        ) || (e.profile_override.is_some()
            && true_property(set, "ProfileResolved")
            && text_property(set, "ProfileSource")
                .is_some_and(|s| s == "partition_element_record_sketch_lines"));
        if !direct
            || !e.height_feet.is_finite()
            || e.height_feet <= 0.
            || !matches!(
                e.profile_override,
                None | Some(
                    ProfileDef::Rectangle { .. }
                        | ProfileDef::ArbitraryClosed { .. }
                        | ProfileDef::ArbitraryWithVoids { .. }
                )
            )
        {
            return Err(());
        }
        let z = placement.origin[2];
        let t = plan.cut_elevation;
        if t < z - CUT_TOLERANCE || t > z + e.height_feet + CUT_TOLERANCE {
            return Ok(segments);
        }
        if t <= z + CUT_TOLERANCE || t >= z + e.height_feet - CUT_TOLERANCE {
            return Err(());
        }
        let (outer, holes) = extrusion_rings(e).ok_or(())?;
        let section = exact_section(&outer, &holes).ok_or(())?;
        if section.rings.len() != holes.len() + 1 {
            return Err(());
        }
        for ring in &section.rings {
            for i in 0..ring.len() {
                let at = |p: (f64, f64)| {
                    let v = view_point(placement.apply([p.0, p.1, 0.]), plan);
                    [v[0], v[1]]
                };
                let seg = [at(ring[i]), at(ring[(i + 1) % ring.len()])];
                if let Some(s) = plan.crop.clip(seg) {
                    segments.push(s)
                }
            }
        }
    } else if let Body::Solid(
        SolidShape::TriangulatedFaceSet {
            vertices_feet,
            triangles,
        }
        | SolidShape::FacetedBrep {
            vertices_feet,
            triangles,
        },
    ) = body
    {
        if source != super::saved_meshes::SAVED_MESH_BODY_SOURCE
            || vertices_feet.len() > MAX_ELEMENT_VERTICES
            || triangles.len() > MAX_ELEMENT_TRIANGLES
            || triangles.is_empty()
            || vertices_feet.is_empty()
        {
            return Err(());
        }
        let mut points = Vec::with_capacity(vertices_feet.len());
        let (mut zmin, mut zmax) = (f64::INFINITY, f64::NEG_INFINITY);
        for &v in vertices_feet {
            let p = view_point(placement.apply(v), plan);
            if !geometry::finite_xyz(p) {
                return Err(());
            }
            zmin = zmin.min(p[2]);
            zmax = zmax.max(p[2]);
            points.push(p);
        }
        if plan.cut_elevation < zmin - CUT_TOLERANCE || plan.cut_elevation > zmax + CUT_TOLERANCE {
            return Ok(segments);
        }
        for t in triangles {
            let tri = [
                *points.get(t.0 as usize).ok_or(())?,
                *points.get(t.1 as usize).ok_or(())?,
                *points.get(t.2 as usize).ok_or(())?,
            ];
            if let Some(s) = triangle_section(tri, plan.cut_elevation)?
                && let Some(s) = plan.crop.clip(s)
            {
                segments.push(s)
            }
        }
    } else {
        return Err(());
    }
    // Native triangle seams may repeat the same section edge. Remove only
    // duplicates at a tiny coordinate tolerance; do not bridge missing lines.
    let mut seen = BTreeSet::new();
    segments.retain(|s| {
        let mut p = s.map(|p| p.map(|x| (x * 1e8).round() as i64));
        p.sort_unstable();
        seen.insert(p)
    });
    Ok(segments)
}

fn xml_escape(s: &str) -> String {
    s.chars()
        .filter(|&c| {
            c == '\n'
                || c == '\t'
                || c == '\r'
                || (c as u32 >= 0x20 && c != '\u{fffe}' && c != '\u{ffff}')
        })
        .fold(String::new(), |mut out, c| {
            match c {
                '&' => out.push_str("&amp;"),
                '<' => out.push_str("&lt;"),
                '>' => out.push_str("&gt;"),
                '"' => out.push_str("&quot;"),
                '\'' => out.push_str("&apos;"),
                _ => out.push(c),
            }
            out
        })
}
fn render(
    model: &IfcModel,
    plan: &Plan,
    options: &SheetOptions,
    unread: usize,
) -> Result<SelectedPlanSvg> {
    ensure!(
        options.width_px > 0
            && options.height_px > 0
            && options.width_px <= 16384
            && options.height_px <= 16384,
        "selected plan preview width and height must each be 1..16384 pixels"
    );
    let placements = step_writer::placements(model);
    let mut counts = BTreeMap::new();
    let mut explicit_void_hosts = BTreeSet::new();
    for (index, e) in model.entities.iter().enumerate() {
        match e {
            IfcEntity::BuildingElement {
                type_guid,
                host_element_index,
                ..
            } => {
                if let Some(h) = host_element_index {
                    explicit_void_hosts.insert(*h);
                }
                if !matches!(
                    placements[index],
                    Some(step_writer::Placement::Folded | step_writer::Placement::Opening { .. })
                ) && let Some(tag) = native_tag(type_guid.as_deref())
                {
                    *counts.entry(tag).or_insert(0usize) += 1;
                }
            }
            IfcEntity::VoidOpening { host, .. }
            | IfcEntity::HostedCutOpening { host, .. }
            | IfcEntity::WallProfileOpening { host, .. }
            | IfcEntity::WallCutOpening { host, .. } => {
                explicit_void_hosts.insert(*host);
            }
            _ => {}
        }
    }
    let mut groups = String::new();
    let (mut drawn, mut lines, mut skipped) = (0usize, 0usize, 0usize);
    for (index, e) in model.entities.iter().enumerate() {
        let IfcEntity::BuildingElement {
            ifc_type,
            name,
            type_guid,
            location_feet,
            rotation_radians,
            property_set,
            representation_map_index,
            ..
        } = e
        else {
            continue;
        };
        if ifc_type == "IFCOPENINGELEMENT"
            || ifc_type == "IFCSPACE"
            || matches!(
                placements[index],
                Some(step_writer::Placement::Folded | step_writer::Placement::Opening { .. })
            )
        {
            continue;
        }
        let (Some(tag), Some(at), Some(body), Some(source)) = (
            native_tag(type_guid.as_deref()),
            location_feet,
            element_body(e, &model.representation_maps),
            text_property(property_set.as_ref(), "BodySource"),
        ) else {
            skipped += 1;
            continue;
        };
        // Mapped origins, separate boolean opening geometry and folded pieces are not
        // subtracted/composed by this preview. Reject those hosts outright.
        if counts.get(tag) != Some(&1)
            || !finite_location(*at, *rotation_radians)
            || representation_map_index.is_some()
            || model.body_pieces.contains_key(&index)
            || explicit_void_hosts.contains(&index)
            || model.opening_cuts.contains_key(&index)
            || model.opening_solids.contains_key(&index)
        {
            skipped += 1;
            continue;
        }
        let Ok(segments) = element_section(
            body,
            Placement::new(Some(*at), *rotation_radians),
            source,
            property_set.as_ref(),
            plan,
        ) else {
            skipped += 1;
            continue;
        };
        if segments.is_empty() {
            continue;
        }
        lines = lines
            .checked_add(segments.len())
            .context("selected plan segment count overflow")?;
        ensure!(
            lines <= MAX_SEGMENTS,
            "selected plan exceeds supported segment budget"
        );
        drawn += 1;
        write!(
            &mut groups,
            "<g data-element-id=\"{}\" data-ifc-type=\"{}\" data-geometry-source=\"{}\"",
            tag,
            xml_escape(ifc_type),
            xml_escape(source)
        )
        .unwrap();
        if let Some(id) = real_guid(model, index) {
            write!(&mut groups, " data-ifc-guid=\"{}\"", id).unwrap();
        }
        groups.push('>');
        if options.show_labels {
            write!(&mut groups, "<title>{}</title>", xml_escape(name)).unwrap();
        }
        groups.push_str("<path vector-effect=\"non-scaling-stroke\" stroke=\"#25364A\" stroke-width=\"1\" fill=\"none\" d=\"");
        for [a, b] in segments {
            write!(
                &mut groups,
                "M{:.9} {:.9}L{:.9} {:.9} ",
                a[0], -a[1], b[0], -b[1]
            )
            .unwrap();
        }
        groups.push_str("\"/></g>");
    }
    if drawn == 0 {
        bail!(
            "no supported measured model geometry intersects this plan cut and native crop ({} unsupported elements skipped)",
            skipped
        )
    }
    let c = plan.crop;
    let mut svg = String::with_capacity(groups.len() + 1024);
    write!(&mut svg,"<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{}\" height=\"{}\" viewBox=\"{:.9} {:.9} {:.9} {:.9}\" preserveAspectRatio=\"xMidYMid meet\" data-preview-kind=\"native-plan-cut-geometry-preview\" data-schema-version=\"1\" data-model-unit=\"ft\" data-view-id=\"{}\" data-level-id=\"{}\" data-level-elevation-ft=\"{:.9}\" data-cut-offset-ft=\"{:.9}\" data-cut-elevation-ft=\"{:.9}\" data-crop-x-min-ft=\"{:.9}\" data-crop-x-max-ft=\"{:.9}\" data-crop-y-min-ft=\"{:.9}\" data-crop-y-max-ft=\"{:.9}\" data-drawn-elements=\"{}\" data-drawn-segments=\"{}\" data-skipped-unsupported-elements=\"{}\" data-unread-stream-count=\"{}\" data-visibility=\"not_evaluated\" data-annotations=\"not_rendered\" data-sheet-layout=\"not_rendered\">",
        options.width_px,options.height_px,c.lo[0],-c.hi[1],c.hi[0]-c.lo[0],c.hi[1]-c.lo[1],plan.id,plan.level_id,plan.level_elevation,plan.cut_offset,plan.cut_elevation,c.lo[0],c.hi[0],c.lo[1],c.hi[1],drawn,lines,skipped,unread).unwrap();
    write!(&mut svg,"<title>{} — model geometry cut preview</title><desc>Native plan cut and rectangular XY crop only. Uses export model geometry, not exact Revit view membership, phase/visibility overrides, annotations, hidden-line removal, projected geometry above/below cut, or a plotted sheet. Unsupported bodies and separate void hosts are omitted.</desc>",xml_escape(&plan.name)).unwrap();
    if let Some(bg) = &options.background {
        write!(
            &mut svg,
            "<rect x=\"{:.9}\" y=\"{:.9}\" width=\"{:.9}\" height=\"{:.9}\" fill=\"{}\"/>",
            c.lo[0],
            -c.hi[1],
            c.hi[0] - c.lo[0],
            c.hi[1] - c.lo[1],
            xml_escape(bg)
        )
        .unwrap();
    }
    svg.push_str(&groups);
    svg.push_str("</svg>");
    Ok(SelectedPlanSvg {
        svg,
        view_id: plan.id,
        level_id: plan.level_id,
        cut_elevation_feet: plan.cut_elevation,
        drawn_elements: drawn,
        drawn_segments: lines,
        skipped_unsupported_elements: skipped,
    })
}
