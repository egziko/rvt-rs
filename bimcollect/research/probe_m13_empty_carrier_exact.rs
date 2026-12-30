//! Review-only source topology witness for the measured Nordic office terrain owner.
//! No geometry, IFC, or quantity writer. Uses the same exact bounded owner graph.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::face;
use rvt::research::native_document::{Options, Record, extract_graphs, read_single};
use rvt::research::native_parameters::{GraphLimits, ObjectGraph, Spans, decode_object_fields_spanning};
use rvt::research::schema_registry::{Registry, parse};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap,BTreeSet};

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
    println!("{}",json!({"kind":"pointer_witness","source":source,"source_class":o.class_name,
      "declaring_class":decl.name,"declaring_class_tag":decl.tag,"field":name,"array_index":item,
      "descriptor":desc.raw_descriptor,"base":desc.base,"modifier":desc.modifier,
      "descriptor_offset":desc.descriptor_offset,"field_span":[span.start,span.end],
      "raw_offset":off,"raw_token":token,"raw_width":width,"raw_tag":tag,
      "target":target,"target_class":target.map(|i|g.objects[i].class_name.as_str()),"proof":proof}));
    Ok(target)
}

fn main() -> Result<()> {
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()==1,"usage: MODEL.rvt (pinned measured 2024 terrain input)");
    let mut file=RevitFile::open(&args[0])?;
    ensure!(file.layout_release()?==2024 && file.basic_file_info()?.version==2024,"unmeasured release");
    let reg=parse(&read_single(&mut file,"Formats/Latest")?)?;
    println!("{}",json!({"kind":"registry","schema_sha256":reg.source_sha256}));
    let opts=Options{selected_ids:BTreeSet::from([1360349u64]),channels:BTreeSet::from([103u64]),
      record_extras:true,keep_body:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
    let mut records=Vec::<Record>::new();
    extract_graphs(&mut file,&opts,|r|{records.push(r);Ok(())})?;
    ensure!(file.unread_streams().is_empty() && records.len()==1,"missing/duplicate/incomplete source owner");
    let r=&records[0];
    ensure!(r.channel==103 && r.identity.element_id==1360349 && r.status=="complete_bounded_graph","source not exact current owner");
    let body=r.body.as_ref().context("bounded source body absent")?;
    let g=r.graph.as_ref().context("graph absent")?;
    ensure!(g.consumed_bytes==body.len() && body.len()==r.source.body_bytes,"bounded graph consumption mismatch");
    let digest:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();
    ensure!(digest==r.source.body_sha256,"bounded body digest mismatch");
    println!("{}",json!({"kind":"owner","source":r.source,"identity":r.identity,"graph_objects":g.objects.len()}));
    let empty=g.objects.get(11).context("measured empty carrier absent")?;
    ensure!(empty.class_name=="Geometry" && empty.fields["m_GInfo"]["m_tag"].as_i64()==Some(-1)
        && empty.fields["m_geometryTag"].as_i64()==Some(-1),"unmeasured empty geometry carrier");
    for key in ["m_pEdges","m_pFaces","m_sharedSurfInfo"]{
        let mut tag=empty.class_tag;let mut declarations=Vec::new();
        for _ in 0..128{
            let c=reg.class(tag).context("empty carrier schema class")?;
            for f in &c.fields{if f.name==key&&f.uninterpreted_flags&2==0 {declarations.push((c,f));}}
            tag=c.parent_reference.tag;if tag<12{break;}
        }
        ensure!(declarations.len()==1,"ambiguous empty array schema declaration {key}");
        let (c,f)=declarations[0];
        let decoded=decode_object_fields_spanning(body,&reg,empty.start,empty.class_tag,&GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(c.tag))?;
        ensure!(decoded.start==empty.start && decoded.end==empty.fields_end && decoded.fields==empty.fields,"independent empty object field reread mismatch");
        let spans:Vec<_>=decoded.field_spans.iter().filter(|s|s.name==key&&s.class_tag==c.tag).collect();
        ensure!(f.modifier>=0x50&&f.modifier<=0x53 && spans.len()==1,"expected exact vector schema {key}: {:#x}",f.raw_descriptor);
        let sp=spans[0];
        ensure!(empty.fields[key].as_array().is_some_and(|a|a.is_empty()) && sp.end-sp.start==4 && body.get(sp.start..sp.end)==Some(&[0,0,0,0]),"not exact physically empty vector");
        println!("{}",json!({"kind":"empty_carrier_vector","carrier":11,"class":empty.class_name,"declaring_class":c.name,"field":key,"modifier":f.modifier,"base":f.base,
                 "span":[sp.start,sp.end],"raw_count":0}));
    }
    let o=g.objects.get(73).context("measured carrier absent")?;
    ensure!(o.class_name=="Geometry","not measured geometry carrier");
    let fps=o.fields["m_pFaces"].as_array().context("geometry face array absent")?;
    ensure!(fps.len()==12,"not measured 12-face carrier");
    let mut faces=BTreeSet::new();
    for i in 0..fps.len() {
        ensure!(faces.insert(resolve(body,&reg,g,73,"m_pFaces",Some(i),&["Face"])?.context("null face")?),"duplicate geometry face");
    }
    let mut adj=BTreeMap::<usize,BTreeSet<usize>>::new();
    let mut edges=BTreeMap::<usize,Vec<(usize,usize)>>::new();
    for &face in &faces {
        let li=resolve(body,&reg,g,face,"m_pFirstLoop",None,&["EdgeLoop","EdgeLoopWithChainEnvelopes"])?.context("missing first loop")?;
        ensure!(g.objects[li].fields["m_open"].as_bool()==Some(false),"open loop");
        ensure!(resolve(body,&reg,g,li,"m_pFace",None,&["Face"])?==Some(face),"wrong reciprocal loop face");
        ensure!(resolve(body,&reg,g,li,"m_nextLoop",None,&["EdgeLoop","EdgeLoopWithChainEnvelopes"])?.is_none(),"unexpected additional loop");
        let mut cur=resolve(body,&reg,g,li,"m_next",None,&["Edge"])?.context("empty face loop")?;
        let mut seen=BTreeSet::new();
        while cur!=li {
            ensure!(seen.insert(cur) && seen.len()<=4,"cycle or unmeasured cuboid edge count");
            let a=resolve(body,&reg,g,cur,"m_pFace",Some(0),&["Face"])?.context("missing first incidence")?;
            let b=resolve(body,&reg,g,cur,"m_pFace",Some(1),&["Face"])?.context("missing second incidence")?;
            ensure!(a!=b && faces.contains(&a)&&faces.contains(&b) && (a==face||b==face),"edge face outside exact carrier");
            let side=usize::from(b==face);
            let next=resolve(body,&reg,g,cur,"m_next",Some(side),&["Edge","EdgeLoop","EdgeLoopWithChainEnvelopes"])?.context("null successor")?;
            adj.entry(face).or_default().insert(if side==0 {b} else {a});
            edges.entry(cur).or_default().push((face,side));
            println!("{}",json!({"kind":"face_edge_source","face_index":face,"face_tag":g.objects[face].fields["m_GInfo"]["m_tag"],"loop_index":li,"loop_class":g.objects[li].class_name,"loop_open":false,"edge_index":cur,"adjacent_faces":[a,b],"side":side,"next_index":next}));
            cur=next;
        }
        ensure!(seen.len()==4,"not measured four-edge face");
    }
    ensure!(edges.len()==24 && edges.values().all(|rows|rows.len()==2 && rows[0].0!=rows[1].0 && rows[0].1!=rows[1].1),"edge reciprocal incidence mismatch");
    let mut remaining=faces.clone();
    let mut groups=Vec::new();
    while let Some(&first)=remaining.iter().next() {
        let mut found=BTreeSet::from([first]); let mut queue=vec![first];
        while let Some(i)=queue.pop() {
            for &other in adj.get(&i).context("face adjacency absent")? {
                if found.insert(other) {queue.push(other);}
            }
        }
        ensure!(found.len()==6 && found.iter().all(|i|remaining.remove(i)),"not distinct exact six-face component");
        groups.push(found);
    }
    ensure!(groups.len()==2,"not measured two independent source components");
    println!("{}",json!({"kind":"component_proof","carrier":73,"faces":faces.len(),"edges":edges.len(),"groups":groups,"native_face_tags":groups.iter().map(|group|group.iter().map(|i|g.objects[*i].fields["m_GInfo"]["m_tag"].clone()).collect::<Vec<_>>()).collect::<Vec<_>>()}));
    // The source topology grouping above precedes any geometry comparison.
    // Decode only the twelve exact planar faces. Compare each whole-face group
    // to distinct native IFC item(s), never infer the partition from a mesh.
    let mut meshes=Vec::new();
    for (component,group) in groups.iter().enumerate() {
        for &fi in group {
            let mesh=face(g,fi)?.context("no exact source face mesh")?;
            ensure!(mesh.face_index==fi && mesh.triangles.len()==2 && mesh.vertices.len()==4 &&
                 mesh.vertices.iter().flatten().all(|x|x.is_finite()),"unmeasured cuboid face mesh");
            meshes.push((component,fi,mesh));
        }
    }
    let roots=BTreeSet::from([1360562u64,1360832,1360862,1360892,1360922,1360950]);
    let opts2=Options { selected_ids: roots.clone(),..opts };
    let mut root_records=BTreeMap::new();
    extract_graphs(&mut file,&opts2,|r|{
        ensure!(root_records.insert(r.identity.element_id,r).is_none(),"duplicate root");
        Ok(())
    })?;
    ensure!(file.unread_streams().is_empty() && root_records.len()==roots.len(),"missing root current records");
    let resolver=|id| if id==1360349 { Some(g) } else { None };
    for root in roots {
        let rr=root_records.get(&root).context("root absent")?;
        ensure!(rr.status=="complete_bounded_graph" && rr.diagnostic.is_none() && rr.source.body_sha256.len()==64,
            "root not exact bounded owner");
        let rg=rr.graph.as_ref().context("root graph absent")?;
        let sel=select_graphics_with_resolver_at_detail(rg,&resolver,3);
        ensure!(sel.diagnostics.is_empty(),"source selection incomplete: {:?}",sel.diagnostics);
        let empties:Vec<_>=sel.selected.iter().filter(|s|s.source_owner_id==Some(1360349)&&s.object_index==11).collect();
        ensure!(empties.len()==1&&!empties[0].hidden&&!empties[0].filtered&&empties[0].path.first()==Some(&0)&&
            empties[0].world_transform.iter().flatten().all(|x|x.is_finite()),"unqualified exact empty carrier selection");
        println!("{}",json!({"kind":"empty_carrier_selection","root":root,"source_owner":1360349,"source_owner_digest":digest,"carrier":11,"path":empties[0].path}));
        let picked:Vec<_>=sel.selected.iter().filter(|s|s.source_owner_id==Some(1360349)&&s.object_index==73).collect();
        ensure!(picked.len()==1,"ambiguous target carrier selection");
        let s=picked[0];
        ensure!(!s.hidden && !s.filtered && s.path.first()==Some(&0) && s.world_transform.iter().flatten().all(|v|v.is_finite()),"unqualified exact selected source carrier");
        println!("{}",json!({"kind":"carrier_selection","root":root,"root_source":rr.source,"source_owner":1360349,
             "source_owner_digest":digest,"carrier":73,"path":s.path,"transform":s.world_transform}));
        for (component,fi,mesh) in &meshes {
            let m=s.world_transform;
            let vertices:Vec<[f64;3]>=mesh.vertices.iter().map(|p|std::array::from_fn(|k|
                m[k][0]*p[0]+m[k][1]*p[1]+m[k][2]*p[2]+m[k][3])).collect();
            println!("{}",json!({"kind":"source_cuboid_face","root":root,"source_owner":1360349,"carrier":73,
                "component":component,"face_index":fi,"face_tag":mesh.face_tag,"vertices":vertices,"triangles":mesh.triangles}));
        }
    }
    Ok(())
}
