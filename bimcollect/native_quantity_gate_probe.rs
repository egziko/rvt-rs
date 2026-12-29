//! Read-only diagnostics of selected native mesh source gates. Public model fixtures only.
use rvt::{
    RevitFile,
    ifc::{self, ExportOptions, SavedMeshChoice, entities::IfcEntity},
    research::{
        native_document::{self, Options, Record},
        native_empty_faces, native_graphics_traversal as traversal, native_saved_mesh as mesh,
        native_saved_scene as scene,
    },
};
use std::collections::{BTreeMap, BTreeSet};
fn fields(_: &str) -> Option<&'static [&'static str]> {
    Some(scene::SAVED_GRAPHICS_FIELDS)
}
fn mesh_metrics(m: &mesh::GraphicsMeshes) -> Option<(usize, usize, usize, usize, f64)> {
    let mut vertices = BTreeSet::<[i64; 3]>::new();
    let mut edges = BTreeMap::<([i64; 3], [i64; 3]), usize>::new();
    let mut adjacency = BTreeMap::<[i64; 3], BTreeSet<[i64; 3]>>::new();
    let origin = *m.primitives.first()?.vertices.first()?;
    let mut volume = 0.;
    let mut n = 0;
    for p in &m.primitives {
        for tri in &p.triangles {
            let a = *p.vertices.get(tri[0] as usize)?;
            let b = *p.vertices.get(tri[1] as usize)?;
            let c = *p.vertices.get(tri[2] as usize)?;
            if [a, b, c].iter().flatten().any(|x| !x.is_finite()) {
                return None;
            }
            let key = |p: [f64; 3]| p.map(|x| (x / 1e-6).round() as i64);
            let keys = [key(a), key(b), key(c)];
            if keys[0] == keys[1] || keys[1] == keys[2] || keys[2] == keys[0] {
                continue;
            }
            vertices.extend(keys);
            for (u, v) in [(keys[0], keys[1]), (keys[1], keys[2]), (keys[2], keys[0])] {
                *edges.entry((u, v)).or_default() += 1;
                adjacency.entry(u).or_default().insert(v);
                adjacency.entry(v).or_default().insert(u);
            }
            let sub = |x: [f64; 3]| std::array::from_fn::<_, 3, _>(|i| x[i] - origin[i]);
            let (a, b, c) = (sub(a), sub(b), sub(c));
            volume += (a[0] * (b[1] * c[2] - b[2] * c[1])
                + a[1] * (b[2] * c[0] - b[0] * c[2])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
                / 6.;
            n += 1;
        }
    }
    let bad = edges
        .iter()
        .filter(|entry| {
            let (&(u, v), &n) = *entry;
            n != 1 || edges.get(&(v, u)) != Some(&1)
        })
        .count();
    let mut unseen = vertices.clone();
    let mut components = 0;
    while let Some(key) = unseen.pop_first() {
        components += 1;
        let mut stack = vec![key];
        while let Some(k) = stack.pop() {
            for v in &adjacency[&k] {
                if unseen.remove(v) {
                    stack.push(*v);
                }
            }
        }
    }
    Some((
        n,
        vertices.len(),
        bad,
        components,
        volume.abs() * 0.3048_f64.powi(3),
    ))
}
fn main() {
    let mut args = std::env::args().skip(1);
    let path = args.next().expect("MODEL.rvt");
    let ids: BTreeSet<u64> = args
        .map(|v| v.parse().expect("native numeric id"))
        .collect();
    assert!(!ids.is_empty());
    let mut f = RevitFile::open(path).unwrap();
    let release = f.layout_release().unwrap();
    let opts = Options {
        selected_ids: ids.clone(),
        max_graph_values: 8_000_000,
        max_graph_objects: 1_000_000,
        releases: native_document::NATIVE_RELEASES,
        ..Default::default()
    };
    let native = scene::extract_at_detail(&mut f, &opts, 3).unwrap();
    println!("RELEASE {release}");
    // The public export model establishes the body and layer evidence without
    // requesting a second saved-mesh pass. Only tiny old wall fixtures use it.
    let model = (release < 2023).then(|| {
        ifc::run_export(
            &mut f,
            &ExportOptions::default().with_saved_meshes(SavedMeshChoice::Off),
        )
        .unwrap()
        .model
    });

    let mut graph_ids = ids.clone();
    for e in &native.elements {
        let m = &e.meshes;
        graph_ids.extend(e.referenced_graph_sources.keys().copied());
        let mut own = BTreeMap::new();
        for p in &m.primitives {
            *own.entry((p.source_owner_id, p.hidden, p.filtered))
                .or_insert(0usize) += 1;
        }
        if let Some(model) = model.as_ref() {
            for (i, x) in model.entities.iter().enumerate() {
                if let IfcEntity::BuildingElement {
                    type_guid: Some(tag),
                    ifc_type,
                    extrusion: Some(body),
                    rotation_radians,
                    property_set,
                    solid_shape,
                    representation_map_index,
                    ..
                } = x
                {
                    if tag.parse::<u64>().ok() != Some(e.id) {
                        continue;
                    }
                    let mut hosts = 0;
                    for k in &model.entities {
                        hosts += match k {
                            IfcEntity::WallProfileOpening { outline_feet, .. }
                            | IfcEntity::WallCutOpening { outline_feet, .. }
                                if outline_feet.is_empty() =>
                            {
                                0
                            }
                            IfcEntity::BuildingElement {
                                host_element_index: Some(host),
                                ..
                            }
                            | IfcEntity::VoidOpening { host, .. }
                            | IfcEntity::WallProfileOpening { host, .. }
                            | IfcEntity::HostedCutOpening { host, .. }
                            | IfcEntity::WallCutOpening { host, .. }
                                if *host == i =>
                            {
                                1
                            }
                            _ => 0,
                        };
                    }
                    let layer = model.element_layers.get(&(e.id as u32));
                    let source = property_set
                        .as_ref()
                        .and_then(|p| p.properties.iter().find(|v| v.name == "BodySource"))
                        .map(|v| &v.value);
                    let dims = [body.width_feet, body.depth_feet, body.height_feet];
                    let (sin, cos) = (-rotation_radians.unwrap_or(0.)).sin_cos();
                    let mut low = [f64::INFINITY; 3];
                    let mut high = [f64::NEG_INFINITY; 3];
                    for p in &m.primitives {
                        for [x, y, z] in &p.vertices {
                            for (k, t) in [x * cos - y * sin, x * sin + y * cos, *z]
                                .into_iter()
                                .enumerate()
                            {
                                low[k] = low[k].min(t);
                                high[k] = high[k].max(t);
                            }
                        }
                    }
                    println!(
                        "MODEL {} index={i} class={ifc_type} source={source:?} dims={dims:?} profile={} solid={} map={representation_map_index:?} pieces={} hosts={hosts} layers={:?} rotated_extents={:?}",
                        e.id,
                        body.profile_override.is_some(),
                        solid_shape.is_some(),
                        model.body_pieces.contains_key(&i),
                        layer.map(|l| (
                            l.stacked,
                            l.layers.iter().map(|b| b.width_feet).collect::<Vec<_>>()
                        )),
                        (0..3).map(|i| high[i] - low[i]).collect::<Vec<_>>()
                    );
                }
            }
        }
        println!("RAW_METRICS {} {:?}", e.id, mesh_metrics(m));
        println!(
            "SCENE {} status={} primitives={} triangles={} unbounded={} empty={} collapsed={} excluded_rendered={} visibility={} filters={} non_surface={} ownership={own:?} diagnostics={:?}",
            e.id,
            e.status,
            m.primitives.len(),
            m.primitives
                .iter()
                .map(|p| p.triangles.len())
                .sum::<usize>(),
            m.unbounded_faces,
            m.empty_trim_faces,
            m.has_collapsed_ruled_profile,
            m.excluded_rendered_assets,
            m.excluded_visibility_branches,
            m.rejected_filters,
            m.excluded_non_surface_branches,
            m.diagnostics
        );
    }
    let mut records = BTreeMap::<u64, Record>::new();
    let opts = Options {
        selected_ids: graph_ids,
        channels: BTreeSet::from([103]),
        graph_fields: Some(fields),
        max_graph_values: 8_000_000,
        max_graph_objects: 1_000_000,
        releases: native_document::NATIVE_RELEASES,
        ..Default::default()
    };
    native_document::extract_graphs(&mut f, &opts, |r| {
        assert!(records.insert(r.identity.element_id, r).is_none());
        Ok(())
    })
    .unwrap();
    let resolver = |id| records.get(&id).and_then(|r| r.graph.as_ref());
    for id in ids {
        let Some(g) = resolver(id) else {
            println!("NO GRAPH {id}");
            continue;
        };
        let sel = if release < 2023 {
            traversal::select_graphics_pre2023_at_detail(g, &resolver, 3, false, false)
        } else {
            traversal::select_graphics_with_resolver_at_detail(g, &resolver, 3)
        };
        let mut unbounded = 0;
        for s in &sel.selected {
            let owner = s.source_owner_id.and_then(resolver).unwrap_or(g);
            let oi = s.object_index;
            let o = &owner.objects[oi];
            println!(
                "CARRIER {id} owner={:?} obj={oi} class={} hidden={} filtered={} path={:?}",
                s.source_owner_id, o.class_name, s.hidden, s.filtered, s.path
            );
            if o.class_name != "Geometry" {
                continue;
            }
            for ptr in o.fields["m_pFaces"].as_array().expect("geometry faces") {
                let fi = mesh::pointer(owner, oi, ptr)
                    .unwrap()
                    .expect("face pointer");
                match mesh::face_parts(owner, fi) {
                    Ok(None) => {
                        unbounded += 1;
                        let face = &owner.objects[fi];
                        let surface = mesh::pointer(owner, fi, &face.fields["m_pSurf"]).unwrap();
                        println!(
                            "UNBOUNDED {id} face={fi} empty_classifier={} graph_owner={:?} fields: GInfo={:?} flags={:?} style={:?} loop={:?} regions={:?} filling={:?} bg={:?}",
                            native_empty_faces::is_observed_empty_trim_face(owner, fi),
                            s.source_owner_id,
                            face.fields["m_GInfo"],
                            face.fields["m_faceFlags_v9"],
                            face.fields["m_renderStyleId"],
                            face.fields["m_pFirstLoop"],
                            face.fields["m_faceRegions"],
                            face.fields["m_pGFilling"],
                            face.fields["m_oBackgroundFilling"]
                        );
                        if let Some(si) = surface {
                            let x = &owner.objects[si];
                            println!(
                                "SURFACE {id} face={fi} obj={si} class={} envelope={:?} origin={:?} x={:?} y={:?} orient={:?}",
                                x.class_name,
                                x.fields["m_Envelope"],
                                x.fields["m_origin"],
                                x.fields["m_xVec"],
                                x.fields["m_yVec"],
                                x.fields["m_orientFlag"]
                            );
                        }
                        let incoming = owner
                            .edges
                            .iter()
                            .filter(|e| e.target_object_index == fi)
                            .map(|e| {
                                (
                                    e.source_object_index,
                                    owner.objects[e.source_object_index].class_name.as_str(),
                                )
                            })
                            .collect::<Vec<_>>();
                        println!("INCOMING {id} face={fi} {incoming:?}");
                        for (ei, e) in owner
                            .objects
                            .iter()
                            .enumerate()
                            .filter(|(_, e)| e.class_name == "Edge")
                        {
                            let Some(pointers) = e.fields.get("m_pFace").and_then(|v| v.as_array())
                            else {
                                continue;
                            };
                            if pointers
                                .iter()
                                .any(|p| mesh::pointer(owner, ei, p).ok().flatten() == Some(fi))
                            {
                                let named = owner
                                    .edges
                                    .iter()
                                    .filter(|edge| edge.target_object_index == ei)
                                    .map(|edge| {
                                        (
                                            edge.source_object_index,
                                            owner.objects[edge.source_object_index]
                                                .class_name
                                                .as_str(),
                                        )
                                    })
                                    .collect::<Vec<_>>();
                                println!(
                                    "EDGE_REF {id} face={fi} edge={ei} face_ptrs={:?} next={:?} prev={:?} incoming={named:?}",
                                    e.fields["m_pFace"], e.fields["m_next"], e.fields["m_prev"]
                                );
                            }
                        }
                    }
                    Ok(Some(_)) => {}
                    Err(e) => println!("FACE_ERROR {id} {fi}: {e}"),
                }
            }
        }
        println!("GRAPH {id} no_mesh={unbounded}");
    }
}
