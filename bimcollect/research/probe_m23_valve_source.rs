//! M19 raw reciprocal edge and trim witness for all selected sink carriers.
//! No geometry, IFC, or quantity writer. Reject ambiguous raw pointer identities.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_parametric_surface::ParametricSurface;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs, read_single};
use rvt::research::native_parameters::{GraphLimits, ObjectGraph, Spans, decode_object_fields_spanning};
use rvt::research::schema_registry::{Registry, parse};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap,BTreeSet};
use std::sync::atomic::{AtomicUsize,Ordering};
static RAW_OWNING:AtomicUsize=AtomicUsize::new(0);
static RAW_EXTERNAL:AtomicUsize=AtomicUsize::new(0);
static RAW_NULL:AtomicUsize=AtomicUsize::new(0);

fn resolve(
    _owner:u64, body:&[u8], reg:&Registry, g:&ObjectGraph, source:usize, name:&str,
    item:Option<usize>, expected:&[&str],
) -> Result<Option<usize>> {
    let o=g.objects.get(source).context("source outside graph")?;
    let mut current=o.class_tag;
    let mut declarations=Vec::new();
    for _ in 0..128 {
        let c=reg.class(current).context("source class outside registry")?;
        for f in &c.fields {
            if f.name==name && f.uninterpreted_flags & 2 == 0 {
                declarations.push((c,f));
            }
        }
        current=c.parent_reference.tag;
        if current<12 { break; }
    }
    ensure!(declarations.len()==1,"ambiguous exact field {}.{name}",o.class_name);
    let (decl,desc)=declarations[0];
    ensure!(desc.base==14 && matches!(desc.modifier,1..=3|0x11..=0x13|0x51..=0x53),
        "not a measured pointer descriptor {}.{name}: {:#x}",decl.name,desc.raw_descriptor);
    let re=decode_object_fields_spanning(body,reg,o.start,o.class_tag,
        &GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(decl.tag))?;
    ensure!(re.start==o.start && re.end==o.fields_end && re.fields[name]==o.fields[name],
        "independent source object field reread disagreement");
    let spans:Vec<_>=re.field_spans.iter().filter(|s|s.class_tag==decl.tag && s.name==name).collect();
    ensure!(spans.len()==1,"missing/ambiguous exact source field span");
    let span=spans[0];
    ensure!(span.start>=o.start && span.end<=o.fields_end && span.end<=body.len(),"field span outside bounded object");
    let (p,seq_start,seq_count)=match item {
        None => {
            ensure!(desc.modifier<16,"array pointer read as scalar");
            (&o.fields[name],span.start,1)
        }
        Some(i) => {
            let arr=o.fields[name].as_array().context("pointer array absent")?;
            let start=if desc.modifier>=0x50 {
                let count=u32::from_le_bytes(body.get(span.start..span.start+4).context("vector count span")?.try_into()?);
                ensure!(count as usize==arr.len(),"vector count mismatch");
                span.start+4
            } else {
                ensure!(desc.array_count.map(|x|x as usize)==Some(arr.len()),"array schema count mismatch");
                span.start
            };
            (arr.get(i).context("array pointer index")?,start,arr.len())
        }
    };
    let off=p["offset"].as_u64().context("pointer offset missing")? as usize;
    let token=p["pointer_token"].as_u64().context("pointer token missing")? as u32;
    let tag=p["class_tag"].as_u64();
    let external=(desc.modifier&0xf)==3;
    let edges:Vec<_>=g.edges.iter().filter(|e|e.source_object_index==source && e.pointer_offset==off).collect();
    let width=if external||token==0 {4} else {6};
    ensure!(off>=seq_start && off+width<=span.end,"pointer outside exact span");
    ensure!(u32::from_le_bytes(body[off..off+4].try_into()?)==token,"raw pointer token mismatch");
    // Prove all member offsets and lengths; no byte-name or token scan.
    let vals:Vec<&Fv>=if item.is_some() {o.fields[name].as_array().unwrap().iter().collect()} else {vec![&o.fields[name]]};
    ensure!(vals.len()==seq_count,"pointer count mismatch");
    let mut cursor=seq_start;
    for v in vals {
        let t=v["pointer_token"].as_u64().context("member token missing")?;
        ensure!(v["offset"].as_u64()==Some(cursor as u64),"pointer is not at exact sequential field member offset");
        cursor+=if external||t==0 {4} else {6};
    }
    ensure!(cursor==span.end,"pointer span length mismatch");
    let (target,proof)=if token==0 {
        ensure!(edges.is_empty() && tag.is_none(),"null relation has target");
        (None,"null")
    } else if external {
        // Native schema says this member is a 4-byte external/backreference token.
        // Resolve only a unique named object token within this complete bounded owner.
        ensure!(edges.is_empty() && tag.is_none() && token!=u32::MAX,"invalid external pointer encoding");
        let matches:Vec<_>=g.objects.iter().enumerate().filter(|(_,o)|o.token==token).map(|(i,_)|i).collect();
        ensure!(matches.len()==1,"external token is not uniquely current in same owner");
        (Some(matches[0]),"schema_external_same_owner_unique_token")
    } else {
        ensure!(edges.len()==1,"missing or ambiguous owning pointer GraphEdge");
        let e=edges[0];
        let t=tag.context("class tag absent on owning pointer")?;
        ensure!(u64::from(u16::from_le_bytes(body[off+4..off+6].try_into()?))==t,
            "raw pointer class mismatch");
        ensure!(e.pointer_token==token && u64::from(e.target_class_tag)==t &&
            g.objects.get(e.target_object_index).is_some_and(|x|x.class_tag==e.target_class_tag && x.token==token),
            "owning pointer edge token/class mismatch");
        (Some(e.target_object_index),"schema_owning_exact_graph_edge")
    };
    if let Some(i)=target {
        let t=&g.objects[i];
        ensure!(expected.contains(&t.class_name.as_str()),"unexpected target class {} from {}.{name}",t.class_name,o.class_name);
    }
    match proof {
        "null"=>{RAW_NULL.fetch_add(1,Ordering::Relaxed);},
        "schema_external_same_owner_unique_token"=>{RAW_EXTERNAL.fetch_add(1,Ordering::Relaxed);},
        "schema_owning_exact_graph_edge"=>{RAW_OWNING.fetch_add(1,Ordering::Relaxed);},
        _=>unreachable!()
    }
    Ok(target)
}

const SURFACES:&[&str]=&["Plane","CylSurf","ConeSurf","SurfRev","RuledSurf","HermiteSurf","GNurbSurf","NurbSurf","TorusSurf","SphereSurf"];
const LOOPS:&[&str]=&["EdgeLoop","EdgeLoopWithChainEnvelopes"];
const NEXT:&[&str]=&["Edge","EdgeLoop","EdgeLoopWithChainEnvelopes"];
fn identifier(v:&Fv)->Option<u64>{
    if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&i|i>0);}
    ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(identifier))
}
fn checked_owner(r:&Record)->Result<(&[u8],&ObjectGraph)>{
    ensure!(r.channel==103 && r.status=="complete_bounded_graph" && r.diagnostic.is_none(),"owner not exact current graph");
    let body=r.body.as_ref().context("missing current raw bytes")?;
    let g=r.graph.as_ref().context("missing graph")?;
    ensure!(g.consumed_bytes==body.len()&&body.len()==r.source.body_bytes,"bounded graph consumption mismatch");
    let hash:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();
    ensure!(hash==r.source.body_sha256,"owner digest mismatch");
    Ok((body,g))
}
fn verify_fields(body:&[u8],reg:&Registry,g:&ObjectGraph,i:usize,names:&[&str])->Result<usize>{
    let o=&g.objects[i];
    let mut n=0;
    for name in names{
        let mut current=o.class_tag;
        let mut classes=Vec::new();
        for _ in 0..128{
            let c=reg.class(current).context("class absent")?;
            if c.fields.iter().any(|f|f.name==*name&&f.uninterpreted_flags&2==0){classes.push(c.tag);}
            current=c.parent_reference.tag;
            if current<12{break;}
        }
        ensure!(classes.len()==1,"ambiguous field {}.{name}",o.class_name);
        let tag=classes[0];
        let re=decode_object_fields_spanning(body,reg,o.start,o.class_tag,
            &GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(tag))?;
        ensure!(re.start==o.start&&re.end==o.fields_end&&re.fields[*name]==o.fields[*name],"raw field reread differs");
        let sp:Vec<_>=re.field_spans.iter().filter(|s|s.class_tag==tag&&s.name==*name).collect();
        ensure!(sp.len()==1&&sp[0].start>=o.start&&sp[0].end<=o.fields_end&&sp[0].end<=body.len(),"field span invalid");
        n+=1;
    }
    Ok(n)
}
fn p3(v:&Fv)->Result<[f64;3]> {
    let a=v.as_array().context("expected triple")?;
    ensure!(a.len()==3,"point dimension");
    let x=[a[0].as_f64().context("x")?,a[1].as_f64().context("y")?,a[2].as_f64().context("z")?];
    ensure!(x.iter().all(|n|n.is_finite()),"nonfinite point");
    Ok(x)
}
fn face_witness(owner:u64,carrier:usize,face:usize,faces:&BTreeSet<usize>,body:&[u8],reg:&Registry,g:&ObjectGraph)->Result<()>{
    let f=&g.objects[face];
    let tag=f.fields["m_GInfo"]["m_tag"].as_i64().context("face tag")?;
    let si=resolve(owner,body,reg,g,face,"m_pSurf",None,SURFACES)?.context("null surface")?;
    let surf=&g.objects[si];
    let class=surf.class_name.as_str();
    let is_hermite=class=="HermiteSurf";
    let mut raw_fields=0;
    let mut profiles=Vec::new();
    let profile_names:&[&str]=match class{"RuledSurf"=>&["m_pProfileCurve1","m_pProfileCurve2"],"SurfRev"=>&["m_pProfileCurve"],_=>&[]};
    for &field in profile_names {
        let index=resolve(owner,body,reg,g,si,field,None,&["GLine","GArc","GEllipse","GHermiteSpline","GNurbSpline"])?;
        if let Some(i)=index {
            let c=&g.objects[i];
            let fields:&[&str]=match c.class_name.as_str(){
                "GLine"=>&["m_origin","m_dirVec","m_endParams"],
                "GArc"=>&["m_center","m_xVec","m_yVec","m_radius","m_endParams"],
                "GEllipse"=>&["m_center","m_xVec","m_yVec","m_xLen","m_yLen","m_endParams"],
                "GHermiteSpline"=>&["m_Periodic","m_NodeArray","m_endParams"],
                "GNurbSpline"=>&["m_Degree","m_Closed","m_Knots","m_ctrlPoints","m_endParams"],
                _=>unreachable!()
            };
            raw_fields+=verify_fields(body,reg,g,i,fields)?;
            profiles.push(json!({"field":field,"index":i,"class":c.class_name,"fields":c.fields}));
        } else {
            profiles.push(json!({"field":field,"index":null,"class":"Point","fields":null}));
        }
    }
    raw_fields+=verify_fields(body,reg,g,face,&["m_faceFlags_v9","m_faceRegions","m_renderStyleId","m_GInfo"])?;
    let surface_parameters:&[&str]=match class{
        "HermiteSurf"=>&["m_Envelope","m_NodeArray","m_constructedOK","m_orientFlag","m_periodic","m_uParams","m_vParams"],
        "Plane"=>&["m_origin","m_xVec","m_yVec","m_orientFlag"],
        "CylSurf"=>&["m_center","m_radius","m_xVec","m_yVec","m_zVec","m_orientFlag"],
        "RuledSurf"=>&["m_Envelope","m_orientFlag","m_Point1","m_Point2"],
        "SurfRev"=>&["m_Envelope","m_orientFlag","m_center","m_xVec","m_yVec","m_zVec"],
        "ConeSurf"=>&["m_Envelope","m_orientFlag","m_center","m_xVec","m_yVec","m_zVec","m_halfAngle"],
        _=>&[]
    };
    raw_fields+=verify_fields(body,reg,g,si,surface_parameters)?;
    let rust_surf=ParametricSurface::read(g,si);
    let surface_eval=|p:[f64;2], clamp:bool|->Result<[f64;3]> {
        let q=if class=="Plane" {
            let origin=p3(&surf.fields["m_origin"])?;
            let x=p3(&surf.fields["m_xVec"])?;let y=p3(&surf.fields["m_yVec"])?;
            std::array::from_fn(|k|origin[k]+x[k]*p[0]+y[k]*p[1])
        } else if class=="CylSurf" {
            let center=p3(&surf.fields["m_center"])?;
            let x=p3(&surf.fields["m_xVec"])?;let y=p3(&surf.fields["m_yVec"])?;let z=p3(&surf.fields["m_zVec"])?;
            let r=surf.fields["m_radius"].as_f64().context("cylinder radius")?;
            std::array::from_fn(|k|center[k]+r*(p[0].cos()*x[k]+p[0].sin()*y[k])+p[1]*z[k])
        } else {
            let s=rust_surf.as_ref().map_err(|e|anyhow::anyhow!("{e:#}"))?;
            let mut p=p;
            if clamp {
                let b=s.bounds();
                ensure!((0..2).all(|k|p[k]>=b[0][k]-1e-7&&p[k]<=b[1][k]+1e-7),"outside trim clamp bound");
                p=std::array::from_fn(|k|p[k].clamp(b[0][k],b[1][k]));
            }
            s.evaluate(p[0],p[1])?
        };
        ensure!(q.iter().all(|n|n.is_finite()),"nonfinite point");
        Ok(q)
    };
    let first=resolve(owner,body,reg,g,face,"m_pFirstLoop",None,LOOPS)?;
    let mut loops=Vec::new();
    let mut seen=BTreeSet::new();let mut edges=BTreeSet::new();
    let mut current=first;
    while let Some(li)=current{
        ensure!(seen.insert(li)&&seen.len()<=32,"loop revisit/budget");
        let lp=&g.objects[li];
        ensure!(lp.fields["m_open"].as_bool()==Some(false),"open native loop");
        ensure!(resolve(owner,body,reg,g,li,"m_pFace",None,&["Face"])?==Some(face),"loop owner mismatch");
        current=resolve(owner,body,reg,g,li,"m_nextLoop",None,LOOPS)?;
        let mut cur=resolve(owner,body,reg,g,li,"m_next",None,&["Edge"])?.context("empty native loop")?;
        let mut seq=Vec::new();
        while cur!=li{
            ensure!(edges.insert(cur)&&edges.len()<=4096,"edge loop revisit/budget");
            let a=resolve(owner,body,reg,g,cur,"m_pFace",Some(0),&["Face"])?;
            let b=resolve(owner,body,reg,g,cur,"m_pFace",Some(1),&["Face"])?;
            ensure!((a==Some(face))!=(b==Some(face)),"edge face side ambiguous");
            let side=usize::from(b==Some(face));
            let other=if side==0{b}else{a};
            let next=resolve(owner,body,reg,g,cur,"m_next",Some(side),NEXT)?.context("null edge successor")?;
            let ef=&g.objects[cur].fields;
            let ends=ef["m_firstAndLastEdgePnts"].as_array().context("edge ends")?;
            let interior=ef["m_interiorEdgePnts"].as_array().context("edge interior")?;
            ensure!(ends.len()==2&&interior.len()<=4096,"edge sample count/budget");
            raw_fields+=verify_fields(body,reg,g,cur,&["m_firstAndLastEdgePnts","m_interiorEdgePnts"])?;
            let mut uv=Vec::<[f64;2]>::new();
            for s in std::iter::once(&ends[0]).chain(interior.iter()).chain(std::iter::once(&ends[1])){
                let arr=s["uv"][side].as_array().context("edge UV")?;
                ensure!(arr.len()==2,"UV dimension");
                let p=[arr[0].as_f64().context("u")?,arr[1].as_f64().context("v")?];
                ensure!(p.iter().all(|x|x.is_finite()),"nonfinite UV");
                uv.push(p);
            }
            let rust_samples=uv.iter().map(|&p|{
                let pt=surface_eval(p,false);
                let error=pt.as_ref().err().map(|e|format!("{e:#}"));
                json!({"point":pt.ok(),"eval_error":error,"clamped_point":surface_eval(p,true).ok()})
            }).collect::<Vec<_>>();
            seq.push(json!({"edge":cur,"faces":[a,b],"side":side,"other_in_carrier":other.is_some_and(|o|faces.contains(&o)),"next":next,"uv":uv,"rust_samples":rust_samples}));
            cur=next;
        }
        ensure!(!seq.is_empty(),"empty loop");
        loops.push(json!({"loop":li,"edges":seq}));
    }
    let mut trial_error=None;let mut mesh_counts=None;
    if first.is_some(){
        let native_mesh=if is_hermite {rvt::research::native_parametric_mesh::face(g,face).map(|m|vec![m])}
            else {
            let sha:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();
            rvt::research::native_saved_mesh::m19_with_saved_plane_source_probe(g,&sha,face,||
                rvt::research::native_saved_mesh::face_parts(g,face).map(|v|v.unwrap_or_default()))
        };
        match native_mesh{
            Ok(m)=>{
                mesh_counts=Some([m.iter().map(|v|v.vertices.len()).sum::<usize>(),m.iter().map(|v|v.triangles.len()).sum::<usize>()]);
                if std::env::var("RVT_M19_DIRECT_POLE_PROBE").as_deref()==Ok("1") && face==653 && tag==14 && carrier==384 && m.len()==1 {
                    println!("{}",json!({"kind":"m19_pole_mesh","owner":owner,"carrier":carrier,"face":face,"vertices":m[0].vertices,"triangles":m[0].triangles,"normals":m[0].normals}));
                }
            },
            Err(e)=>trial_error=Some(format!("{e:#}"))
        }
    }
    let grid:Option<serde_json::Value>=None;
    println!("{}",json!({"kind":"raw_face","owner":owner,"carrier":carrier,"face":face,"tag":tag,
        "surface":si,"class":class,"surface_fields":surf.fields,"profiles":profiles,"face_flags":f.fields["m_faceFlags_v9"],"face_regions":f.fields["m_faceRegions"],"source_render_style":f.fields["m_renderStyleId"],"loops":loops,"spans_reread":raw_fields,
        "default_parametric_error":trial_error,"mesh_counts":mesh_counts,"mesh_grid":grid}));
    Ok(())
}
fn main()->Result<()> {
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()==2,"usage: pinned.rvt root-scope.json");
    let file_bytes=std::fs::read(&args[0])?;
    let sha:String=Sha256::digest(&file_bytes).iter().map(|b|format!("{b:02x}")).collect(); drop(file_bytes);
    ensure!(sha=="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba","not pinned public model");
    let scope:serde_json::Value=serde_json::from_str(&std::fs::read_to_string(&args[1])?)?;
    let roots:BTreeSet<u64>=scope.as_object().context("root scope")?.keys().map(|s|s.parse()).collect::<std::result::Result<_,_>>()?;
    ensure!(!roots.is_empty() && roots.len()<=120,"root budget");
    let mut file=RevitFile::open(&args[0])?;
    let reg=parse(&read_single(&mut file,"Formats/Latest")?)?;
    println!("{}",json!({"kind":"header","file_sha":sha,"saved":file.basic_file_info()?.version,"layout":file.layout_release()?,"schema_sha":reg.source_sha256,"roots":roots.len()}));
    let mut opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([103]),record_extras:true,keep_body:true,max_graph_values:3_000_000,max_graph_objects:1_000_000,..Options::default()};
    let mut records=BTreeMap::<u64,Record>::new();
    let mut attempted=BTreeSet::new();let mut bad=BTreeSet::new();
    for depth in 0..=8{
        ensure!(!opts.selected_ids.is_empty(),"empty scan refused");
        attempted.extend(opts.selected_ids.iter().copied());
        ensure!(attempted.len()<=256,"owner budget");
        let summary=extract_graphs(&mut file,&opts,|r|{
            let id=r.identity.element_id;
            if records.insert(id,r).is_some(){bad.insert(id);}
            Ok(())
        })?;
        println!("{}",json!({"kind":"scan","depth":depth,"attempted":attempted.len(),"records":records.len(),"refused":summary.refused_graph_ids,"unread":summary.unread_partitions}));
        ensure!(summary.unread_partitions.is_empty()&&file.unread_streams().is_empty(),"unread source");
        let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref()).flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo").filter_map(|o|identifier(&o.fields["m_symbolId"])).filter(|n|!attempted.contains(n)).collect();
        if wanted.is_empty(){break;} ensure!(depth<8,"owner depth budget");opts.selected_ids=wanted;
    }
    for id in bad {records.remove(&id);}
    let current=|id:u64,r:&Record| -> Result<()> {
        let (body,g)=checked_owner(r)?;
        let o=g.objects.first().context("empty current graph")?;
        ensure!(o.class_name=="GElement","root not GElement");
        let id_field=if o.fields.get("m_elementId").is_some(){"m_elementId"}else{"m_GInfo"};
        let observed=if id_field=="m_elementId"{o.fields[id_field].as_u64()}else{o.fields[id_field]["m_tag"].as_u64()};
        ensure!(observed==Some(id)&&r.identity.element_id==id,"native identifier mismatch");
        verify_fields(body,&reg,g,0,&[id_field])?;
        Ok(())
    };
    let valid:BTreeSet<_>=records.iter().filter_map(|(&k,r)|current(k,r).ok().map(|_|k)).collect();
    let resolver=|id:u64|{if !valid.contains(&id){None}else{records.get(&id).and_then(|r|r.graph.as_ref())}};
    let mut carriers=BTreeSet::new();
    for root in roots {
        if !valid.contains(&root){
            println!("{}",json!({"kind":"root_refused","root":root,"reason":records.get(&root).map(|r|current(root,r).unwrap_err().to_string())}));continue;
        }
        let rr=&records[&root]; let (_,g)=checked_owner(rr)?;
        let selection=select_graphics_with_resolver_at_detail(g,&resolver,3);
        println!("{}",json!({"kind":"root","root":root,"class":scope[&root.to_string()]["class"],"body_sha":rr.source.body_sha256,"native_id":rr.identity.element_id,"selected":selection.selected.len(),"diagnostics":selection.diagnostics}));
        for s in &selection.selected{
            let owner=s.source_owner_id.unwrap_or(root); let r=&records[&owner]; let (body,g)=checked_owner(r)?;
            let oi=s.object_index;let o=&g.objects[oi];
            println!("{}",json!({"kind":"placement","root":root,"owner":owner,"class":o.class_name,"carrier":oi,"body_sha":r.source.body_sha256,"hidden":s.hidden,"filtered":s.filtered,"transform":s.world_transform}));
            if !carriers.insert((owner,oi)){continue;}
            if o.class_name!="Geometry"{continue;}
            let fs=o.fields["m_pFaces"].as_array().context("face list")?;
            ensure!(fs.len()<=4096,"face budget");
            let mut faces=BTreeSet::new();
            for i in 0..fs.len(){ensure!(faces.insert(resolve(owner,body,&reg,g,oi,"m_pFaces",Some(i),&["Face"])?.context("null carrier face")?),"duplicate face");}
            for &fi in &faces{
                let si=resolve(owner,body,&reg,g,fi,"m_pSurf",None,SURFACES)?.context("null surface")?;
                let class=&g.objects[si].class_name;
                let trial=rvt::research::native_saved_mesh::face_parts(g,fi);
                if (matches!(owner,5918188|5982769)&&oi==93) || (matches!(owner,4931787|5852712|5852710)&&matches!(oi,11|12)) || (matches!(owner,4926263|4933798|5850083)&&matches!(oi,28|29)){if let Ok(Some(ref parts))=trial{for p in parts{println!("{}",json!({"kind":"local_mesh","owner":owner,"carrier":oi,"face":fi,"vertices":p.vertices,"triangles":p.triangles}));}}}
                let (status,n,err)=match trial{Ok(Some(parts))=>("ok",parts.iter().map(|p|p.triangles.len()).sum::<usize>(),None),Ok(None)=>("empty",0,None),Err(e)=>("refused",0,Some(format!("{e:#}")))};
                println!("{}",json!({"kind":"face_status","owner":owner,"carrier":oi,"face":fi,"face_tag":g.objects[fi].fields["m_GInfo"]["m_tag"],"surface":class,"status":status,"triangles":n,"error":err}));
                if status=="refused" || ((matches!(owner,5918188|5982769)&&oi==93) || (matches!(owner,4931787|5852712|5852710)&&matches!(oi,11|12)) || (matches!(owner,4926263|4933798|5850083)&&matches!(oi,28|29))){
                    if let Ok(rings)=rvt::research::native_saved_mesh::ring_gaps(g,fi){
                        for rr in rings{println!("{}",json!({"kind":"ring_gap","owner":owner,"carrier":oi,"face":fi,"surface":class,"index":rr.loop_index,"edges":rr.edges,"stored":{"parameters":rr.stored.parameters,"feet":rr.stored.feet,"open":rr.stored.open},"refined":rr.refined.map(|q|json!({"parameters":q.parameters,"feet":q.feet,"open":q.open,"backward":q.backward})),"neighbours":rr.disconnected_neighbours}));}
                    }
                    if let Err(e)=face_witness(owner,oi,fi,&faces,body,&reg,g){println!("{}",json!({"kind":"raw_face_refusal","owner":owner,"carrier":oi,"face":fi,"reason":format!("{e:#}")}));}
                }
            }
        }
    }
    println!("{}",json!({"kind":"pointer_census","owning":RAW_OWNING.load(Ordering::Relaxed),"external":RAW_EXTERNAL.load(Ordering::Relaxed),"null":RAW_NULL.load(Ordering::Relaxed)}));
    Ok(())
}
