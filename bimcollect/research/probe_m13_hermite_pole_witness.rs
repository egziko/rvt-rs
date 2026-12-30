//! M13 selected Hermite face witness derived from exact M12 carrier probe; research only.
//! Use public pinned witness only (raw mesh/identity evidence is printed).
//! cargo run --locked --profile ci -p rvt-probes --example probe_m13_hermite_pole_witness -- MODEL.rvt 1414271 2607843
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail, pointer};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet};

fn identifier(v: &Fv) -> Option<u64> {
    if let Some(n) = v.as_i64() {
        return u64::try_from(n).ok().filter(|&n| n > 0);
    }
    ["m_id", "m_id64"].iter().find_map(|k| v.get(k).and_then(identifier))
}
fn inside_ring(p:[f64;2],ring:&[[f64;2]])->bool {
    if ring.len()<3{return false;}
    let mut inside=false;
    let mut prev=ring[ring.len()-1];
    for &next in ring {
        if ((next[1]>p[1])!=(prev[1]>p[1])) &&
          p[0] < (prev[0]-next[0])*(p[1]-next[1])/(prev[1]-next[1])+next[0] {inside=!inside;}
        prev=next;
    }
    inside
}
fn inside_uv(p:[f64;2],rings:&[Vec<[f64;2]>])->bool {
    rings.first().is_some_and(|r|inside_ring(p,r))&&!rings.iter().skip(1).any(|r|inside_ring(p,r))
}

fn exact_pointer(g:&rvt::research::native_parameters::ObjectGraph, source:usize,v:&Fv)->Result<Option<usize>>{
    let tok=v["pointer_token"].as_u64().context("pointer token")?;
    if tok==0{return Ok(None)}
    let off=v["offset"].as_u64().context("pointer offset")? as usize;
    let mut es=g.edges.iter().filter(|e|e.source_object_index==source && e.pointer_offset==off);
    let e=es.next().context("missing serialized pointer edge")?;
    ensure!(es.next().is_none() && u64::from(e.pointer_token)==tok,"ambiguous/wrong pointer edge");
    let o=g.objects.get(e.target_object_index).context("pointer target")?;
    ensure!(o.class_tag==e.target_class_tag,"pointer target class");
    if let Some(tag)=v["class_tag"].as_u64(){ensure!(tag==u64::from(o.class_tag),"pointer field class");}
    Ok(Some(e.target_object_index))
}
fn hermite_pole_witness(g:&rvt::research::native_parameters::ObjectGraph,fi:usize,si:usize)->Result<serde_json::Value>{
    use rvt::research::native_parametric_surface::ParametricSurface;
    let surf=ParametricSurface::read(g,si)?;
    let ParametricSurface::HermiteSurf{u,v,..}=&surf else{anyhow::bail!("not hermite")};
    let f=&g.objects[fi];
    let li=exact_pointer(g,fi,&f.fields["m_pFirstLoop"])?.context("trim loop")?;
    let l=&g.objects[li];
    ensure!(matches!(l.class_name.as_str(),"EdgeLoop"|"EdgeLoopWithChainEnvelopes") && l.fields["m_open"]==false,"loop class/open");
    ensure!(exact_pointer(g,li,&l.fields["m_pFace"])?==Some(fi),"loop owner mismatch");
    ensure!(exact_pointer(g,li,&l.fields["m_nextLoop"])?.is_none(),"multiple loops");
    let mut i=exact_pointer(g,li,&l.fields["m_next"])?.context("first edge")?;
    let mut seen=BTreeSet::new();
    let env=surf.bounds();
    let uv=|p:&Fv|->Result<[f64;2]>{
        let p=p.as_array().context("UV pair")?;
        ensure!(p.len()==2,"UV dimension");
        let mut a=[p[0].as_f64().context("u")?,p[1].as_f64().context("v")?];
        for k in 0..2{
            ensure!(a[k].is_finite()&&a[k]>=env[0][k]-1e-7&&a[k]<=env[1][k]+1e-7,"UV envelope");
            a[k]=a[k].clamp(env[0][k],env[1][k]);
        }
        Ok(a)
    };
    let mut edges=Vec::new();
    while i!=li{
        ensure!(seen.insert(i)&&seen.len()<=128,"edge cycle/budget");
        let e=&g.objects[i];
        ensure!(e.class_name=="Edge","edge class");
        let fs=e.fields["m_pFace"].as_array().context("face pair")?;
        ensure!(fs.len()==2,"face pair length");
        let hits=fs.iter().enumerate().map(|(n,p)|Ok((n,exact_pointer(g,i,p)?))).collect::<Result<Vec<_>>>()?.into_iter().filter(|(_,id)|*id==Some(fi)).collect::<Vec<_>>();
        ensure!(hits.len()==1,"face edge side");
        let side=hits[0].0;
        let p=e.fields["m_firstAndLastEdgePnts"].as_array().context("edge endpoints")?;
        ensure!(p.len()==2,"edge endpoint count");
        let a=uv(&p[0]["uv"][side])?;
        let b=uv(&p[1]["uv"][side])?;
        edges.push((i,a,b));
        i=exact_pointer(g,i,&e.fields["m_next"][side])?.context("next edge")?;
    }
    ensure!(edges.len()>=2,"edge count");
    let dist=|a:[f64;3],b:[f64;3]|(0..3).map(|k|(a[k]-b[k]).powi(2)).sum::<f64>().sqrt();
    let at=|p:[f64;2]|surf.evaluate(p[0],p[1]);
    let mut trials=Vec::new();
    for reverse in [false,true]{
        let (_,a,b)=edges[0];
        let(first,mut last)=if reverse{(b,a)}else{(a,b)};
        let mut joins=Vec::new();
        for &(_,a,b) in &edges[1..]{
            let (da,db)=(dist(at(last)?,at(a)?),dist(at(last)?,at(b)?));
            let (near,other)=if da<=db{(a,b)}else{(b,a)};
            joins.push([last,near]);
            last=other;
        }
        joins.push([last,first]);
        let mut result=Vec::new();
        for [a,b] in joins{
            let distance=dist(at(a)?,at(b)?);
            let axis=if a[0].to_bits()==b[0].to_bits()&&a[1]!=b[1]{Some(1)}
              else if a[1].to_bits()==b[1].to_bits()&&a[0]!=b[0]{Some(0)}else{None};
            let mut length=None;
            // Restricted native bicubic along a single axis is a piecewise cubic.
            // The Bezier polygon reconstructed at thirds bounds each piece's arc
            // length mathematically. Numerical roundoff makes this a diagnostic,
            // not authorization; production could reuse its derivative bound.
            if let Some(k)=axis{
                let lo=a[k].min(b[k]);let hi=a[k].max(b[k]);
                let grid=if k==0{u}else{v};
                let mut cuts=vec![lo];
                cuts.extend(grid.iter().copied().filter(|&x|lo<x&&x<hi));
                cuts.push(hi);
                let position=|t:f64|{let mut p=a;p[k]=t;at(p)};
                let mut total=0.;
                for w in cuts.windows(2){
                    let (lo,hi)=(w[0],w[1]);let p0=position(lo)?;let p1=position(lo+(hi-lo)/3.)?;
                    let p2=position(lo+2.*(hi-lo)/3.)?;let p3=position(hi)?;
                    // Recover relative Bezier control points to reduce roundoff.
                    let d1:[f64;3]=std::array::from_fn(|j|p1[j]-p0[j]);
                    let d2:[f64;3]=std::array::from_fn(|j|p2[j]-p0[j]);
                    let d3:[f64;3]=std::array::from_fn(|j|p3[j]-p0[j]);
                    let c1:[f64;3]=std::array::from_fn(|j|27.*d1[j]-d3[j]);
                    let c2:[f64;3]=std::array::from_fn(|j|27.*d2[j]-8.*d3[j]);
                    let b1:[f64;3]=std::array::from_fn(|j|(2.*c1[j]-c2[j])/18.);
                    let b2:[f64;3]=std::array::from_fn(|j|(2.*c2[j]-c1[j])/18.);
                    total+=dist([0.;3],b1)+dist(b1,b2)+dist(b2,d3);
                }
                length=Some(total);
            }
            result.push(json!({"a":a,"b":b,"gap_ft":distance,"same_exact_axis":axis,"cubic_control_polygon_length_ft":length}));
        }
        trials.push(result);
    }
    Ok(json!({"face_index":fi,"surface_index":si,"loop_index":li,"edges":edges,"trials":trials}))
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
            if o.class_name != "Geometry" { continue; }
            let faces=o.fields["m_pFaces"].as_array().context("geometry faces")?;
            ensure!(faces.len() <= 4096,"face budget");
            let mut seen=BTreeSet::new();
            for ptr in faces {
                let fi=pointer(g,s.object_index,ptr)?.context("null geometry face")?;
                ensure!(seen.insert(fi),"duplicate face pointer");
                let face=g.objects.get(fi).context("missing face")?;
                ensure!(face.class_name=="Face","wrong face pointer class");
                let tag=face.fields["m_GInfo"]["m_tag"].as_i64().context("face tag")?;
                let si=pointer(g,fi,&face.fields["m_pSurf"])?.context("missing face surface")?;
                let surface=g.objects.get(si).context("missing surface")?;
                println!("{}",json!({"kind":"analytic_face","root":root,"source_owner":owner,
                    "carrier_index":s.object_index,"face_index":fi,"face_tag":tag,
                    "face_pointer":ptr,"face_start":face.start,"surface_index":si,
                    "surface_class":surface.class_name,"surface_start":surface.start,
                    "face_fields":face.fields,"surface_fields":surface.fields,
                    "world_transform":s.world_transform}));
                match rvt::research::native_saved_mesh::face_parts(g,fi) {
                    Ok(Some(parts)) => {
                        for (i,mesh) in parts.iter().enumerate() {
                            println!("{}",json!({"kind":"local_face","root":root,"source_owner":owner,
                               "carrier_index":s.object_index,"face_index":fi,"face_tag":tag,
                               "part":i,"mesh":mesh}));
                        }
                    },
                    Ok(None) => println!("{}",json!({"kind":"face_refusal","root":root,"face_index":fi,"face_tag":tag,"reason":"auxiliary without trim"})),
                    Err(error) => println!("{}",json!({"kind":"face_refusal","root":root,"face_index":fi,"face_tag":tag,"reason":format!("{error:#}")})),
                }
                if !matches!(surface.class_name.as_str(),"SurfRev"|"RuledSurf"|"ConeSurf"|"HermiteSurf"){continue;}
                if surface.class_name=="HermiteSurf" && tag==14 {
                    let pole=hermite_pole_witness(g,fi,si);
                    println!("{}",json!({"kind":"hermite_pole_witness","root":root,"source_owner":owner,"carrier_index":s.object_index,"face_index":fi,"face_tag":tag,"witness":pole.as_ref().ok(),"error":pole.as_ref().err().map(|e|format!("{e:#}"))}));
                }
                if surface.class_name == "HermiteSurf" {
                    let native_mesh = rvt::research::native_parametric_mesh::face(g, fi);
                    println!("{}", json!({"kind":"hermite_mesh_trial","root":root,
                        "source_owner":owner,"carrier_index":s.object_index,
                        "face_index":fi,"face_tag":tag,
                        "mesh":native_mesh.as_ref().ok(),
                        "error":native_mesh.as_ref().err().map(|e|format!("{e:#}"))}));
                    let breaks = rvt::research::native_parametric_mesh::trim_breaks(g,fi);
                    let polygon = rvt::research::native_parametric_mesh::polygon_breaks(g,fi);
                    println!("{}",json!({"kind":"hermite_trim_witness","root":root,
                        "source_owner":owner,"carrier_index":s.object_index,"face_index":fi,
                        "face_tag":tag,"trim_breaks":format!("{breaks:?}"),
                        "polygon_breaks":format!("{polygon:?}"),
                        "carrier_to_face_edges":g.edges.iter().filter(|e|e.source_object_index==s.object_index&&e.target_object_index==fi).collect::<Vec<_>>(),
                        "face_edges":g.edges.iter().filter(|e|e.source_object_index==fi).collect::<Vec<_>>(),
                        "surface_edges":g.edges.iter().filter(|e|e.source_object_index==si).collect::<Vec<_>>()}));
                }
                match rvt::research::native_parametric_mesh::face_grid(g,fi) {
                    Ok(grid) => {
                        println!("{}",json!({"kind":"face_grid","root":root,"source_owner":owner,
                            "carrier_index":s.object_index,"face_tag":tag,"face_index":fi,
                            "surface_debug":format!("{:?}",grid.surface),"u":grid.u,"v":grid.v,
                            "trim":grid.trim,"bounds":grid.bounds,"rectangular":grid.rectangular,
                            "loops":grid.loops,"chord_edges":grid.chord_edges,"chords":grid.chords}));
                        // Bounded native analytic interior samples for the two known high-residual
                        // public face tags. These are evidence only; not replacement geometry.
                        if tag==58 || tag==60 {
                            let [[u0,v0],[u1,v1]]=grid.bounds;
                            let n=96usize;
                            let mut samples=Vec::new();
                            for i in 0..=n {
                                for j in 0..=n {
                                    let u=u0+(u1-u0)*i as f64/n as f64;
                                    let v=v0+(v1-v0)*j as f64/n as f64;
                                    if grid.rectangular || inside_uv([u,v],&grid.loops) {
                                        if let Ok(p)=grid.surface.evaluate(u,v) {
                                            if p.iter().all(|x|x.is_finite()) {samples.push([u,v,p[0],p[1],p[2]]);}
                                        }
                                    }
                                }
                            }
                            println!("{}",json!({"kind":"analytic_samples","root":root,"source_owner":owner,
                               "face_index":fi,"face_tag":tag,"samples":samples}));
                        }
                    },
                    Err(error) => println!("{}",json!({"kind":"grid_refusal","root":root,"face_tag":tag,"face_index":fi,"reason":format!("{error:#}")})),
                }
            }
        }
    }
    Ok(())
}
