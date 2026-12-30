//! M11 exact selected native faceted carrier probe; read-only research, not an export change.
//! Use public pinned witness only (raw mesh/identity evidence is printed).
//! cargo run --locked --profile ci -p rvt-probes --example probe_m11_faceted_carriers -- MODEL.rvt 1414271 2607843
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail, normals_follow_winding, pointer};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet};

fn identifier(v: &Fv) -> Option<u64> {
    if let Some(n) = v.as_i64() {
        return u64::try_from(n).ok().filter(|&n| n > 0);
    }
    ["m_id", "m_id64"].iter().find_map(|k| v.get(k).and_then(identifier))
}
fn points(v: &Fv) -> Option<Vec<[f64; 3]>> {
    v.as_array()?.iter().map(|row| {
        let a = row.as_array()?;
        if a.len() != 3 { return None; }
        let p = [a[0].as_f64()?, a[1].as_f64()?, a[2].as_f64()?];
        p.iter().all(|x| x.is_finite()).then_some(p)
    }).collect()
}
fn facets(v: &Fv, n: usize) -> Option<Vec<[u32; 3]>> {
    v.as_array()?.iter().map(|row| {
        let a = row.as_array()?;
        if a.len() != 3 { return None; }
        let t = [u32::try_from(a[0].as_u64()?).ok()?, u32::try_from(a[1].as_u64()?).ok()?, u32::try_from(a[2].as_u64()?).ok()?];
        t.iter().all(|&i| (i as usize) < n).then_some(t)
    }).collect()
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    ensure!(args.len() >= 2, "usage: MODEL.rvt ID...");
    let roots = args[1..].iter().map(|s| s.parse::<u64>())
        .collect::<std::result::Result<BTreeSet<_>, _>>()?;
    ensure!(!roots.contains(&0) && roots.len() == args.len() - 1 && roots.len() <= 64, "invalid or duplicate root");
    let mut rf = RevitFile::open(&args[0])?;
    let saved = rf.basic_file_info()?.version;
    let layout = rf.layout_release()?;
    println!("{}", json!({"kind":"release","saved":saved,"layout":layout}));
    let mut opts = Options {
        selected_ids: roots.clone(), channels: BTreeSet::from([103]), record_extras:true,
        max_graph_values:8_000_000, max_graph_objects:8_000_000,
        ..Options::default()
    };
    let mut records=BTreeMap::<u64,Record>::new();
    let mut attempted=BTreeSet::new();
    for depth in 0..=128 {
        ensure!(!opts.selected_ids.is_empty(), "empty scan refused");
        attempted.extend(opts.selected_ids.iter().copied());
        ensure!(attempted.len() <= 4096, "symbol owner budget");
        extract_graphs(&mut rf,&opts,|r| {
            ensure!(r.channel == 103, "unexpected record channel");
            ensure!(records.insert(r.identity.element_id,r).is_none(), "duplicate current graphics owner");
            Ok(())
        })?;
        let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref())
            .flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo")
            .filter_map(|o|identifier(&o.fields["m_symbolId"]))
            .filter(|n|!attempted.contains(n)).collect();
        if wanted.is_empty() { break; }
        ensure!(depth < 128, "symbol nesting budget");
        opts.selected_ids=wanted;
    }
    ensure!(rf.unread_streams().is_empty(), "unread streams");
    let resolver=|id:u64|records.get(&id).and_then(|r|r.graph.as_ref());
    for root in roots {
        let rr = records.get(&root).context("missing root graphics record")?;
        let graph=resolver(root).context("missing root graph")?;
        let selected=select_graphics_with_resolver_at_detail(graph,&resolver,3);
        let decoded = graphics_with_resolver_at_detail(graph, &resolver, 3);
        println!("{}", json!({"kind":"selection","root":root,"identity":rr.identity,
            "source":rr.source,"status":rr.status,"diagnostic":rr.diagnostic,
            "root_class":graph.objects[0].class_name,
            "object_count":graph.objects.len(),"selected":selected.selected.len(),
            "traversal_diagnostics":selected.diagnostics,"rejected_filters":selected.rejected_filters,
            "excluded_visibility":selected.excluded_visibility_branches,
            "excluded_non_surface":selected.excluded_non_surface_branches,
            "profile_observations":selected.profile_observations,
            "ordinary_primitives":decoded.primitives.len(),"ordinary_unbounded":decoded.unbounded_faces,
            "ordinary_diagnostics":decoded.diagnostics}));
        for primitive in &decoded.primitives {
            println!("{}", json!({"kind":"ordinary_mesh","root":root,
                "source_owner":primitive.source_owner_id.unwrap_or(root),
                "carrier_index":primitive.object_index,"face_tag":primitive.face_tag,
                "vertices":primitive.vertices,"triangles":primitive.triangles}));
        }
        for s in &selected.selected {
            let owner=s.source_owner_id.unwrap_or(root);
            let r=records.get(&owner).context("missing selected owner")?;
            let g=r.graph.as_ref().context("missing selected graph")?;
            let o=g.objects.get(s.object_index).context("missing selected carrier")?;
            let tf_finite = s.world_transform.iter().flatten().all(|x|x.is_finite());
            println!("{}",json!({"kind":"carrier","root":root,"source_owner":owner,
                "owner_root_class":g.objects[0].class_name,"owner_identity":r.identity,
                "source":r.source,"owner_status":r.status,"object_index":s.object_index,
                "class":o.class_name,"start":o.start,"tag":o.fields["m_GInfo"]["m_tag"],
                "style":o.fields.get("m_interiorGStyleID"),"material":o.fields.get("m_materialID"),
                "path":s.path,"hidden":s.hidden,"filtered":s.filtered,
                "transform_finite":tf_finite,"world_transform":s.world_transform}));
            if o.class_name == "Geometry" {
                let fps=o.fields["m_pFaces"].as_array().context("geometry face pointers")?;
                println!("{}",json!({"kind":"carrier_face_count","root":root,"source_owner":owner,"carrier_index":s.object_index,"face_pointer_count":fps.len()}));
                for fp in fps {
                    let fi = pointer(g,s.object_index,fp)?.context("null geometry face")?;
                    let f = g.objects.get(fi).context("missing face object")?;
                    let edges = g.edges.iter().filter(|e| e.source_object_index == s.object_index && Some(e.pointer_offset as u64) == fp["offset"].as_u64()).collect::<Vec<_>>();
                    ensure!(edges.len() == 1 && Some(u64::from(edges[0].pointer_token)) == fp["pointer_token"].as_u64() && edges[0].target_object_index == fi && edges[0].target_class_tag == f.class_tag && fp["class_tag"].as_u64().is_none_or(|tag| tag == u64::from(f.class_tag)), "nonexact face pointer");
                    println!("{}",json!({"kind":"face_source","root":root,"source_owner":owner,"carrier_index":s.object_index,"face_index":fi,"face_start":f.start,"face_class":f.class_name,"face_tag":f.fields["m_GInfo"]["m_tag"],"pointer":fp,"edge":edges[0]}));
                    if owner==1360349 && s.object_index==73 { print_cuboid_topology(g,root,owner,s.object_index,fi)?; }
                }
            }
            if o.class_name!="GPolyMesh" { continue; }
            let tf=&o.fields["m_pFacetedTopology"];
            let ti=pointer(g,s.object_index,tf)?.context("missing topology")?;
            let topology=g.objects.get(ti).context("missing topology object")?;
            let f=&topology.fields;
            let p=points(&f["m_pointsArr"]).context("invalid finite point array")?;
            let n=points(&f["m_normalsArr"]).context("invalid finite normal array")?;
            let t=facets(&f["m_facetsArr"],p.len()).context("invalid facet indices")?;
            let binding=f["m_normalsFlag"].as_u64();
            let flags=f.get("m_edgeVisFlagsArr").and_then(Fv::as_array);
            let winding=normals_follow_winding(&p,&t,&n);
            let mut edge_uses:BTreeMap<(u32,u32),(usize,i32)>=BTreeMap::new();
            let mut used_points=BTreeSet::new();
            let mut min=[f64::INFINITY;3];
            let mut max=[f64::NEG_INFINITY;3];
            for [a,b,c] in &t {
                used_points.extend([*a,*b,*c]);
                for (u,v) in [(*a,*b),(*b,*c),(*c,*a)] {
                    let edge=(u.min(v),u.max(v));let x=edge_uses.entry(edge).or_default();
                    x.0+=1;x.1+=if u<v {1} else {-1};
                }
            }
            for &i in &used_points {
                for k in 0..3 { min[k]=min[k].min(p[i as usize][k]); max[k]=max[k].max(p[i as usize][k]); }
            }
            let bad_edges=edge_uses.values().filter(|&&(n,s)|n!=2||s!=0).count();
            let flag_values = flags.map(|a|{
                let mut counts=BTreeMap::<String,usize>::new();
                for v in a {
                    *counts.entry(serde_json::to_string(v).unwrap_or_else(|_|"unserializable".into())).or_default() += 1;
                }
                counts
            });
            println!("{}", json!({"kind":"topology","root":root,"source_owner":owner,
                "carrier_index":s.object_index,"pointer":tf,"topology_index":ti,
                "topology_token":topology.token,"topology_start":topology.start,
                "class":topology.class_name,"binding":binding,"points":p.len(),
                "used_points":used_points.len(),"normals":n.len(),"facets":t.len(),
                "edge_flags":flags.map(|v|v.len()),"flag_values":flag_values,
                "winding_rule":winding,"raw_index_bad_edges":bad_edges,
                "bounds_min":min,"bounds_max":max}));
            // Authored arrays, not estimated geometry; independent Python auditor
            // must apply the actual selected world transform and known site frame.
            println!("{}",json!({"kind":"mesh","root":root,"source_owner":owner,
                "carrier_index":s.object_index,"topology_index":ti,
                "world_transform":s.world_transform,"vertices":p,"normals":n,"triangles":t}));
        }
    }
    Ok(())
}

fn exact_face_edge_target(
    g: &rvt::research::native_parameters::ObjectGraph,
    source: usize,
    p: &Fv,
) -> Result<Option<usize>> {
    let off=p["offset"].as_u64().context("missing face topology pointer offset")?;
    let tok=p["pointer_token"].as_u64().context("missing face topology pointer token")?;
    let edges:Vec<_>=g.edges.iter().filter(|e|
        e.source_object_index==source && e.pointer_offset as u64==off).collect();
    if tok==0 {
        ensure!(edges.is_empty(),"null face topology pointer has edge");
        return Ok(None);
    }
    ensure!(edges.len()==1,"missing/ambiguous exact face topology edge");
    let e=edges[0];
    let target=g.objects.get(e.target_object_index).context("face topology target outside graph")?;
    ensure!(e.pointer_token as u64==tok && e.target_class_tag==target.class_tag
        && p["class_tag"].as_u64().is_none_or(|tag|tag==target.class_tag as u64),
        "face topology pointer token/class mismatch");
    Ok(Some(e.target_object_index))
}
fn print_cuboid_topology(
    g: &rvt::research::native_parameters::ObjectGraph,
    root:u64,owner:u64,carrier:usize,face:usize,
) -> Result<()> {
    let mut next_loop=exact_face_edge_target(g,face,&g.objects[face].fields["m_pFirstLoop"])?;
    let mut loops=BTreeSet::new();
    let mut visited_edges=BTreeSet::new();
    while let Some(li)=next_loop {
        ensure!(loops.insert(li) && loops.len()<=32,"loop-list cycle/budget");
        let l=&g.objects[li];
        ensure!(["EdgeLoop","EdgeLoopWithChainEnvelopes"].contains(&l.class_name.as_str()) && l.fields["m_open"].as_bool()==Some(false) && exact_face_edge_target(g,li,&l.fields["m_pFace"])?==Some(face),
            "loop not recognized closed current owner: {}",l.class_name);
        let mut edge=exact_face_edge_target(g,li,&l.fields["m_next"])?.context("empty face loop")?;
        let mut loop_count=0;
        while edge!=li {
            loop_count+=1;
            ensure!(loop_count<=256 && visited_edges.insert(edge),"face edge repeat/budget");
            let e=&g.objects[edge];
            ensure!(e.class_name=="Edge","nonedge in exact face loop");
            let fs=e.fields["m_pFace"].as_array().context("face pair")?;
            let ns=e.fields["m_next"].as_array().context("next edge pair")?;
            ensure!(fs.len()==2 && ns.len()==2,"incomplete face/next pair");
            let a=exact_face_edge_target(g,edge,&fs[0])?.context("open first edge face")?;
            let b=exact_face_edge_target(g,edge,&fs[1])?.context("open second edge face")?;
            ensure!(a!=b && (a==face || b==face),"ambiguous edge face side");
            let side=usize::from(b==face);
            let n=exact_face_edge_target(g,edge,&ns[side])?.context("null face edge successor")?;
            println!("{}",json!({"kind":"face_edge_source","root":root,"source_owner":owner,
                "carrier_index":carrier,"face_index":face,"face_tag":g.objects[face].fields["m_GInfo"]["m_tag"],
                "loop_index":li,"loop_class":l.class_name,"loop_open":l.fields["m_open"],"edge_index":edge,"edge_start":e.start,"adjacent_faces":[a,b],
                "side":side,"next_index":n}));
            edge=n;
        }
        ensure!(loop_count>0,"empty explicit face edge chain");
        next_loop=exact_face_edge_target(g,li,&l.fields["m_nextLoop"])?;
    }
    ensure!(!loops.is_empty() && !visited_edges.is_empty(),"no native loop/edge topology");
    Ok(())
}
