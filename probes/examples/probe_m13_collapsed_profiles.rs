//! M13 source-only collapsed Point/Arc and junction audit; no export changes.
//! Local inputs only; raw model evidence must never leave the authorized workspace.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail, pointer};
use rvt::research::native_parameters::ObjectGraph;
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
// Require actual non-null serialized pointer and unique exact graph edge, rather
// than relying on a token lookup fallback in production's pointer resolver.
fn exact_ptr(g: &ObjectGraph, body: &[u8], src: usize, ptr: &Fv) -> Result<usize> {
    let offset = ptr["offset"].as_u64().context("pointer offset")? as usize;
    let token = ptr["pointer_token"].as_u64().context("pointer token")?;
    ensure!(token > 0 && token <= u32::MAX as u64,"pointer not local/nonzero");
    let bytes = body.get(offset..offset+4).context("pointer bytes")?;
    ensure!(u32::from_le_bytes(bytes.try_into()?) as u64 == token,"pointer bytes mismatch");
    let edges:Vec<_>=g.edges.iter().filter(|e| e.source_object_index==src && e.pointer_offset==offset).collect();
    ensure!(edges.len()==1 && edges[0].pointer_token as u64==token,"not exact unique graph edge");
    let target=edges[0].target_object_index;
    let o=g.objects.get(target).context("pointer target")?;
    ensure!(o.class_tag==edges[0].target_class_tag && ptr["class_tag"].as_u64().is_none_or(|t|t==o.class_tag as u64),"target class mismatch");
    Ok(target)
}
fn vecnum<const N:usize>(v:&Fv)->Result<[f64;N]> {
    let a=v.as_array().context("array")?;
    ensure!(a.len()==N,"vector length");
    let mut out=[0.;N];
    for (i,x) in a.iter().enumerate(){out[i]=x.as_f64().context("number")?;ensure!(out[i].is_finite(),"nonfinite");}
    Ok(out)
}
fn hex(bytes:&[u8])->String{bytes.iter().map(|b|format!("{b:02x}")).collect()}
fn encoded_matches(body:&[u8], start:usize, end:usize, values:&[f64])->Result<Vec<usize>>{
    let enc:Vec<u8>=values.iter().flat_map(|v|v.to_le_bytes()).collect();
    Ok(body.get(start..end).context("object byte extent")?.windows(enc.len())
        .enumerate().filter_map(|(i,win)|(win==enc.as_slice()).then_some(start+i)).collect())
}
fn report_profile(g:&ObjectGraph, body:&[u8], carrier:usize,fi:usize,si:usize,face_ptr:&Fv)->Result<serde_json::Value>{
    let object=&g.objects[si];
    let f=&object.fields;
    let sides:Vec<usize>=[1,2].into_iter().filter(|s|f[format!("m_pProfileCurve{s}")]["pointer_token"].as_u64()==Some(0)).collect();
    ensure!(sides.len()==1,"not one collapsed profile");
    let side=sides[0];
    ensure!(exact_ptr(g,body,carrier,face_ptr)?==fi,"carrier face mismatch");
    ensure!(exact_ptr(g,body,fi,&g.objects[fi].fields["m_pSurf"])?==si,"face surface mismatch");
    let null=&f[format!("m_pProfileCurve{side}")];
    let po=null["offset"].as_u64().context("null pointer offset")? as usize;
    let pb=body.get(po..po+4).context("null bytes")?;
    ensure!(pb==[0;4] && !g.edges.iter().any(|e|e.source_object_index==si&&e.pointer_offset==po),"null pointer mismatch");
    let offset=object.fields_end.checked_sub((3-side)*24).context("point offset")?;
    let raw=body.get(offset..offset+24).context("point bytes")?;
    let point:[f64;3]=std::array::from_fn(|i|f64::from_le_bytes(raw[i*8..i*8+8].try_into().unwrap()));
    ensure!(point.iter().all(|v|v.is_finite()) && point==vecnum::<3>(&f[format!("m_Point{side}")])?,"point bytes mismatch");
    let ptr=&f[format!("m_pProfileCurve{}",3-side)];
    let partner=exact_ptr(g,body,si,ptr)?;
    let arc=&g.objects[partner];
    ensure!(arc.class_name=="GArc","uncertified partner");
    let center=vecnum::<3>(&arc.fields["m_center"])?;
    let x=vecnum::<3>(&arc.fields["m_xVec"])?;
    let y=vecnum::<3>(&arc.fields["m_yVec"])?;
    let angle=vecnum::<2>(&arc.fields["m_endParams"])?;
    let r=arc.fields["m_radius"].as_f64().context("radius")?;
    ensure!(r.is_finite() && r>0. && angle[1]>angle[0],"invalid arc extent");
    let mut coordinates=serde_json::Map::new();
    for (label,vs) in [("center",center.as_slice()),("x",x.as_slice()),("y",y.as_slice()),("angle",angle.as_slice()),("radius",std::slice::from_ref(&r))] {
        let hits=encoded_matches(body,arc.start,arc.fields_end,vs)?;
        coordinates.insert(label.into(),json!({"values":vs,"body_offsets":hits}));
    }
    let grid=rvt::research::native_parametric_mesh::face_grid(g,fi)?;
    ensure!(grid.rectangular && grid.bounds==[[0.,0.],[1.,1.]],"unqualified rectangular full bounds");
    let mut sag:f64=0.;
    for w in grid.u.windows(2) {let dt=(angle[1]-angle[0])*(w[1]-w[0]);ensure!(dt>0.&&dt<=std::f64::consts::PI,"invalid angular step");sag=sag.max(r*(1.-(dt/2.).cos()));}
    let mut independent=Vec::new();
    let mut disagreement:f64=0.;
    for &u in &grid.u { for &v in &grid.v {
        let t=angle[0]+u*(angle[1]-angle[0]);
        let ap:[f64;3]=std::array::from_fn(|i|center[i]+r*(t.cos()*x[i]+t.sin()*y[i]));
        let p:[f64;3]=std::array::from_fn(|i|if side==1 {(1.-v)*point[i]+v*ap[i]} else {(1.-v)*ap[i]+v*point[i]});
        let native=grid.surface.evaluate(u,v)?;
        disagreement=disagreement.max((0..3).map(|i|(native[i]-p[i]).powi(2)).sum::<f64>().sqrt());
        independent.push(json!({"uv":[u,v],"xyz":p}));
    }}
    // Raw adjacent edge/surface evidence for isolating junction errors. Face
    // source fields and actual production primitives are emitted separately.
    let mut adjacent=Vec::new();
    for (ei,e) in g.objects.iter().enumerate(){
        if e.class_name!="Edge"{continue;}
        let Some(faces)=e.fields["m_pFace"].as_array() else {continue;};
        if !faces.iter().any(|v|exact_ptr(g,body,ei,v).ok()==Some(fi)){continue;}
        let mut refs=Vec::new();
        for p in faces{
            if let Ok(other)=exact_ptr(g,body,ei,p){
                let o=&g.objects[other];
                let surf=exact_ptr(g,body,other,&o.fields["m_pSurf"]).ok();
                refs.push(json!({"face_index":other,"face_tag":o.fields["m_GInfo"]["m_tag"],"surface_index":surf,
                    "surface_class":surf.map(|s|g.objects[s].class_name.as_str())}));
            }
        }
        adjacent.push(json!({"edge_index":ei,"edge_fields":e.fields,"faces":refs}));
    }
    Ok(json!({"null_side":side,"pointer_offset":po,"pointer_hex":hex(pb),"point_offset":offset,"point_hex":hex(raw),"point":point,
        "partner_index":partner,"partner_pointer":ptr,"partner_start":arc.start,"partner_end":arc.fields_end,"arc_bytes":coordinates,
        "u":grid.u,"v":grid.v,"model_feet_sag_bound":sag,"max_formula_disagreement_feet":disagreement,
        "independent_nodes":independent,"adjacent_edges":adjacent}))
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
        selected_ids: roots.clone(), channels: BTreeSet::from([103]), record_extras:true, keep_body:true,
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
                if surface.class_name=="RuledSurf" && [1,2].into_iter().any(|s|surface.fields[format!("m_pProfileCurve{s}")]["pointer_token"].as_u64()==Some(0)){
                    let (report,refusal)=match report_profile(g,r.body.as_ref().context("retained record bytes")?,s.object_index,fi,si,ptr){Ok(x)=>(Some(x),None),Err(e)=>(None,Some(format!("{e:#}")))};
                    println!("{}",json!({"kind":"collapsed_profile","root":root,"source_owner":owner,"carrier_index":s.object_index,
                        "face_index":fi,"face_tag":tag,"source":r.source,"report":report,"refusal":refusal}));
                }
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
                match rvt::research::native_parametric_mesh::face_grid(g,fi) {
                    Ok(grid) => {
                        println!("{}",json!({"kind":"face_grid","root":root,"source_owner":owner,
                            "carrier_index":s.object_index,"face_tag":tag,"face_index":fi,
                            "surface_debug":format!("{:?}",grid.surface),"u":grid.u,"v":grid.v,
                            "trim":grid.trim,"bounds":grid.bounds,"rectangular":grid.rectangular,
                            "loops":grid.loops,"chord_edges":grid.chord_edges,"chords":grid.chords}));
                        // Bounded native analytic interior samples for the two known high-residual
                        // public face tags. These are evidence only; not replacement geometry.
                        if false {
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
