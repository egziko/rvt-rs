//! M17 source-only urinal / admitted fitting native edge topology witness.
//! No geometry, IFC, or quantity writer. Reject ambiguous raw pointer identities.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs, read_single};
use rvt::research::native_parameters::{GraphLimits, ObjectGraph, Spans, decode_object_fields_spanning};
use rvt::research::schema_registry::{Registry, parse};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap,BTreeSet};
use std::io::{Read,BufReader};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail,face_parts};

fn resolve(
    body:&[u8], reg:&Registry, g:&ObjectGraph, source:usize, name:&str,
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
    let (target,_proof)=if token==0 {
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
    Ok(target)
}


fn identifier(v: &Fv)->Option<u64>{
    if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&n|n>0);}
    ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(identifier))
}
fn body_digest(r:&Record)->Result<String>{
    let body=r.body.as_ref().context("bounded body missing")?;
    let g=r.graph.as_ref().context("graph missing")?;
    ensure!(r.channel==103 && r.status=="complete_bounded_graph" && r.diagnostic.is_none() &&
        r.source.body_bytes==body.len() && g.consumed_bytes==body.len(),"not a complete current graphics owner");
    let digest:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();
    ensure!(digest==r.source.body_sha256,"body digest mismatch");
    Ok(digest)
}
fn file_digest(p:&str)->Result<(u64,String)>{
    let mut f=BufReader::new(std::fs::File::open(p)?);
    let mut hash=Sha256::new();
    let mut bytes=0u64;
    let mut buf=[0u8;65536];
    loop{ let n=f.read(&mut buf)?; if n==0{break;} bytes+=n as u64; hash.update(&buf[..n]); }
    Ok((bytes,hash.finalize().iter().map(|b|format!("{b:02x}")).collect()))
}
fn carrier_witness(root:u64, owner:u64, ci:usize, r:&Record, reg:&Registry)->Result<serde_json::Value>{
    let digest=body_digest(r)?;
    let body=r.body.as_ref().context("body")?;
    let g=r.graph.as_ref().context("graph")?;
    let obj=g.objects.get(ci).context("carrier")?;
    ensure!(obj.class_name=="Geometry","carrier not Geometry");
    let fps=obj.fields["m_pFaces"].as_array().context("Geometry faces")?;
    ensure!(fps.len()<=256,"face count/budget");
    if fps.is_empty(){
        let mut fields=Vec::new();
        for key in ["m_pEdges","m_pFaces","m_sharedSurfInfo"]{
            let mut tag=obj.class_tag;
            let mut declarations=Vec::new();
            for _ in 0..128{
                let c=reg.class(tag).context("empty carrier schema class")?;
                for f in &c.fields{if f.name==key&&f.uninterpreted_flags&2==0{declarations.push((c,f));}}
                tag=c.parent_reference.tag;if tag<12{break;}
            }
            ensure!(declarations.len()==1,"ambiguous empty vector declaration");
            let(c,f)=declarations[0];
            let decoded=decode_object_fields_spanning(body,reg,obj.start,obj.class_tag,
                &GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(c.tag))?;
            ensure!(decoded.start==obj.start&&decoded.end==obj.fields_end&&decoded.fields==obj.fields,"empty owner independent reread mismatch");
            let spans:Vec<_>=decoded.field_spans.iter().filter(|s|s.name==key&&s.class_tag==c.tag).collect();
            ensure!(f.base==14&&(0x51..=0x53).contains(&f.modifier)&&spans.len()==1,"unmeasured empty vector descriptor");
            let sp=spans[0];
            ensure!(obj.fields[key].as_array().is_some_and(|a|a.is_empty())&&sp.end-sp.start==4
                    &&body.get(sp.start..sp.end)==Some(&[0,0,0,0]),"not physically empty vector");
            fields.push(json!({"field":key,"declaring_class":c.name,"span":[sp.start,sp.end],"raw_count":0}));
        }
        return Ok(json!({"kind":"empty_carrier_proof","root":root,"owner":owner,"carrier":ci,
            "owner_sha256":digest,"fields":fields}));
    }
    let mut faces=BTreeSet::new();
    for i in 0..fps.len(){
        ensure!(faces.insert(resolve(body,reg,g,ci,"m_pFaces",Some(i),&["Face"])?.context("null face")?),"duplicate face");
    }
    let mut adj=BTreeMap::<usize,BTreeSet<usize>>::new();
    let mut edges=BTreeMap::<usize,Vec<(usize,usize,Option<usize>)>>::new();
    let mut edge_classes=BTreeMap::<usize,String>::new();
    let mut tags=BTreeMap::<usize,i64>::new();
    let mut classes=BTreeMap::<String,usize>::new();
    let mut loop_count=0usize;
    let mut local_parts=0usize;
    let mut local_triangles=0usize;
    let mut refused_faces=0usize;
    let mut face_surfaces=BTreeMap::<usize,String>::new();
    for &face in &faces {
        let f=&g.objects[face];
        let tag=f.fields["m_GInfo"]["m_tag"].as_i64().context("face tag")?;
        ensure!(!tags.values().any(|&t|t==tag),"duplicate face tag");
        tags.insert(face,tag);
        let si=resolve(body,reg,g,face,"m_pSurf",None,
                     &["Plane","CylSurf","RuledSurf","SurfRev","ConeSurf","HermiteSurf"])?.context("surface")?;
        let surface=&g.objects[si];
        let class=surface.class_name.clone();
        *classes.entry(class.clone()).or_default()+=1;
        face_surfaces.insert(face,class.clone());
        let mut n_parts=0;
        let mut n_triangles=0;
        let mut refusal=None;
        match face_parts(g,face){
            Ok(Some(parts))=>{
                n_parts=parts.len();
                n_triangles=parts.iter().map(|m|m.triangles.len()).sum();
                for (part,m) in parts.iter().enumerate(){
                    println!("{}",json!({"kind":"local_face","root":root,"owner":owner,"carrier":ci,
                        "face":face,"tag":tag,"part":part,"mesh":m}));
                }
                local_parts+=n_parts; local_triangles+=n_triangles;
            },
            Ok(None)=>{refused_faces+=1;refusal=Some("no local face parts".to_string());},
            Err(e)=>{refused_faces+=1;refusal=Some(format!("{e:#}"));},
        }
        println!("{}",json!({"kind":"face","root":root,"owner":owner,"carrier":ci,"face":face,
            "tag":tag,"surface":si,"surface_class":class,"surface_fields":surface.fields,
            "parts":n_parts,"triangles":n_triangles,"refusal":refusal}));
        let mut loop_id=resolve(body,reg,g,face,"m_pFirstLoop",None,&["EdgeLoop","EdgeLoopWithChainEnvelopes"])?;
        ensure!(loop_id.is_some(),"missing first loop");
        let mut loops=BTreeSet::new();
        let mut face_edges=BTreeSet::new();
        adj.entry(face).or_default();
        while let Some(li)=loop_id{
            ensure!(loops.insert(li)&&loops.len()<=32,"loop cycle/budget");
            loop_count+=1;
            ensure!(g.objects[li].fields["m_open"].as_bool()==Some(false),"open source loop");
            ensure!(resolve(body,reg,g,li,"m_pFace",None,&["Face"])?==Some(face),"wrong reciprocal loop face");
            loop_id=resolve(body,reg,g,li,"m_nextLoop",None,&["EdgeLoop","EdgeLoopWithChainEnvelopes"])?;
            let mut cur=resolve(body,reg,g,li,"m_next",None,&["Edge"])?.context("empty source loop")?;
            let mut seq=Vec::new();
            while cur!=li{
                ensure!(face_edges.insert(cur)&&seq.len()<=512,"edge duplicate/cycle/budget");
                let a=resolve(body,reg,g,cur,"m_pFace",Some(0),&["Face"])?;
                let b=resolve(body,reg,g,cur,"m_pFace",Some(1),&["Face"])?;
                ensure!((a==Some(face))!=(b==Some(face)),"ambiguous reciprocal face side");
                let side=usize::from(b==Some(face));
                let other=if side==0{b}else{a};
                let next=resolve(body,reg,g,cur,"m_next",Some(side),
                    &["Edge","EdgeLoop","EdgeLoopWithChainEnvelopes"])?.context("null edge successor")?;
                let ef=&g.objects[cur].fields;
                let ends=ef["m_firstAndLastEdgePnts"].as_array().context("edge endpoints")?;
                let interior=ef["m_interiorEdgePnts"].as_array().context("edge interior")?;
                ensure!(ends.len()==2&&interior.len()<=4096,"sample count/budget");
                if let Some(other)=other.filter(|o|faces.contains(o)){adj.entry(face).or_default().insert(other);}
                seq.push(cur);
                edges.entry(cur).or_default().push((face,side,other));
                println!("{}",json!({"kind":"face_edge","root":root,"owner":owner,"carrier":ci,
                    "face":face,"tag":tag,"surface_class":class,"loop":li,"edge":cur,
                    "adjacent_faces":[a,b],"side":side,"next":next,"endpoints":ends,"interior":interior}));
                cur=next;
            }
            ensure!(!seq.is_empty(),"empty loop sequence");
            println!("{}",json!({"kind":"loop","root":root,"owner":owner,"carrier":ci,
                "face":face,"loop":li,"edges":seq}));
        }
    }
    let native_edge_array=obj.fields["m_pEdges"].as_array().context("geometry native edge list")?;
    ensure!(native_edge_array.len()<=4096,"native edge list budget");
    let mut declared_edges=BTreeSet::new();
    for i in 0..native_edge_array.len(){
        ensure!(declared_edges.insert(resolve(body,reg,g,ci,"m_pEdges",Some(i),&["Edge"])?.context("null native edge list member")?),"duplicate native edge list member");
    }
    ensure!(declared_edges==edges.keys().copied().collect(),"carrier native edge list != complete reciprocal loop coverage");
    let mut reciprocal=0;let mut boundary=0;let mut external=0;let mut mismatch=0;
    let mut class_pairs=BTreeMap::<String,usize>::new();
    for (edge,rows) in &edges{
        match rows.as_slice(){
            [(a,s,Some(b)),(c,t,Some(d))] if a==d && c==b && a!=c && s!=t=>{
                reciprocal+=1;
                let mut pair=vec![&face_surfaces[a],&face_surfaces[c]];
                pair.sort();
                let id=format!("{} / {}",pair[0],pair[1]);
                *class_pairs.entry(id.clone()).or_default()+=1;
                edge_classes.insert(*edge,id);
            },
            [(_,_,None)]=>boundary+=1,
            [(_,_,Some(other))] if !faces.contains(other)=>external+=1,
            _=>mismatch+=1,
        }
    }
    let mut remaining=faces.clone();
    let mut groups=Vec::new();
    while let Some(&first)=remaining.iter().next(){
        let mut found=BTreeSet::from([first]);
        let mut queue=vec![first];
        while let Some(i)=queue.pop(){
            for &other in adj.get(&i).context("adjacency absent")?{
                if found.insert(other){queue.push(other);}
            }
        }
        ensure!(found.iter().all(|i|remaining.remove(i)),"overlapping native groups");
        groups.push(found);
    }
    Ok(json!({"kind":"carrier_proof","root":root,"owner":owner,"carrier":ci,"owner_sha256":digest,
        "faces":faces.len(),"tags":tags,"classes":classes,"loops":loop_count,"edges":edges.len(),
        "reciprocal_edges":reciprocal,"complete_geometry_edge_list":true,"native_boundary_edges":boundary,"external_carrier_edges":external,
        "mismatched_edges":mismatch,"groups":groups,"native_graph_reciprocal_closed":boundary==0&&external==0&&mismatch==0,
        "edge_classes":edge_classes,"class_pairs":class_pairs,"local_parts":local_parts,
        "local_triangles":local_triangles,"refused_face_meshes":refused_faces,"is_mesh_or_solid_closure_certification":false}))
}
fn main()->Result<()>{
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()==1,"usage: PINNED_PUBLIC_AUTODESK2023.rvt");
    let (bytes,sha)=file_digest(&args[0])?;
    ensure!(bytes==30_797_824 && sha=="5b2331579140cc621d23b5642d24b2b7bbb6727e26610156962909d725e44e6a","unpinned source");
    let roots=BTreeSet::<u64>::from([419137,543319,593903]);
    let mut rf=RevitFile::open(&args[0])?;
    let saved=rf.basic_file_info()?.version;
    let layout=rf.layout_release()?;
    ensure!(saved==2023 && layout==2023,"wrong saved/layout release");
    let reg=parse(&read_single(&mut rf,"Formats/Latest")?)?;
    println!("{}",json!({"kind":"source","saved":saved,"layout":layout,"bytes":bytes,"source_sha256":sha,"schema_sha256":reg.source_sha256}));
    let mut opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([103]),record_extras:true,keep_body:true,
        max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
    let mut records=BTreeMap::<u64,Record>::new();let mut attempted=BTreeSet::new();
    for depth in 0..=128{
        ensure!(!opts.selected_ids.is_empty(),"empty scan");
        attempted.extend(opts.selected_ids.iter().copied());
        ensure!(attempted.len()<=4096,"symbol budget");
        extract_graphs(&mut rf,&opts,|r|{
            ensure!(r.channel==103 && records.insert(r.identity.element_id,r).is_none(),"unexpected/duplicate current owner");
            Ok(())
        })?;
        let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref()).flat_map(|g|g.objects.iter())
            .filter(|o|o.class_name=="InstanceInfo").filter_map(|o|identifier(&o.fields["m_symbolId"]))
            .filter(|n|!attempted.contains(n)).collect();
        if wanted.is_empty(){break;}
        ensure!(depth<128,"nesting budget");
        opts.selected_ids=wanted;
    }
    ensure!(rf.unread_streams().is_empty(),"unread streams");
    let resolver=|id:u64|records.get(&id).and_then(|r|r.graph.as_ref());
    for root in roots{
        let rr=records.get(&root).context("missing root")?;
        let digest=body_digest(rr)?;
        let graph=resolver(root).context("root graph")?;
        let selected=select_graphics_with_resolver_at_detail(graph,&resolver,3);
        let mesh=graphics_with_resolver_at_detail(graph,&resolver,3);
        println!("{}",json!({"kind":"root","root":root,"owner_sha256":digest,
            "selected_carriers":selected.selected.len(),"diagnostics":selected.diagnostics,
            "decoded_primitives":mesh.primitives.len(),"decoded_triangles":mesh.primitives.iter().map(|p|p.triangles.len()).sum::<usize>(),
            "decoded_diagnostics":mesh.diagnostics,"unbounded_faces":mesh.unbounded_faces,
            "collapsed_profile":mesh.has_collapsed_ruled_profile}));
        for p in &mesh.primitives{
            println!("{}",json!({"kind":"placed_primitive","root":root,"owner":p.source_owner_id.unwrap_or(root),
                "carrier":p.object_index,"tag":p.face_tag,"vertices":p.vertices,"triangles":p.triangles}));
        }
        for s in &selected.selected{
            let owner=s.source_owner_id.unwrap_or(root);
            let r=records.get(&owner).context("missing selected owner")?;
            let g=r.graph.as_ref().context("selected graph")?;
            let obj=g.objects.get(s.object_index).context("selected object")?;
            println!("{}",json!({"kind":"selection","root":root,"owner":owner,"carrier":s.object_index,
                "owner_sha256":body_digest(r)?,"class":obj.class_name,"path":s.path,
                "hidden":s.hidden,"filtered":s.filtered,"world_transform":s.world_transform}));
            if s.hidden||s.filtered||obj.class_name!="Geometry"{continue;}
            match carrier_witness(root,owner,s.object_index,r,&reg){
                Ok(v)=>println!("{v}"),
                Err(e)=>println!("{}",json!({"kind":"carrier_refusal","root":root,"owner":owner,
                    "carrier":s.object_index,"reason":format!("{e:#}")})),
            }
        }
    }
    Ok(())
}
