//! M17 review-only raw native face/loop/edge topology witness for the pinned Nordic office WC owner.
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

fn resolve(
    owner:u64, body:&[u8], reg:&Registry, g:&ObjectGraph, source:usize, name:&str,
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
    println!("{}",json!({"kind":"pointer_witness","source_owner":owner,"source":source,"source_class":o.class_name,
      "declaring_class":decl.name,"declaring_class_tag":decl.tag,"field":name,"array_index":item,
      "descriptor":desc.raw_descriptor,"base":desc.base,"modifier":desc.modifier,
      "descriptor_offset":desc.descriptor_offset,"field_span":[span.start,span.end],
      "raw_offset":off,"raw_token":token,"raw_width":width,"raw_tag":tag,
      "target":target,"target_class":target.map(|i|g.objects[i].class_name.as_str()),"proof":proof}));
    Ok(target)
}


fn bounded<'a>(r:&'a Record, owner:u64, sha:&str) -> Result<(&'a [u8], &'a ObjectGraph)> {
    ensure!(r.channel==103 && r.identity.element_id==owner && r.status=="complete_bounded_graph" && r.diagnostic.is_none(),"source not exact current owner");
    let body=r.body.as_ref().context("bounded source body absent")?;
    let g=r.graph.as_ref().context("graph absent")?;
    ensure!(g.consumed_bytes==body.len() && body.len()==r.source.body_bytes,"bounded graph consumption mismatch");
    let digest:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();
    ensure!(digest==sha && digest==r.source.body_sha256,"pinned bounded body digest mismatch");
    Ok((body,g))
}
fn main() -> Result<()> {
    const FACET:u64=1414247;
    const FACET_SHA:&str="88f52aef1f9859363a30e796828984f016aefeaf6a0d8ba54f729f90ede2f6c6";
    const ROOTS:[(u64,u64,&str);2]=[
        (1414271,1414255,"ca6af8ab66fd41c7582280e48750fb048f8e867a45ca5243081a2adc8af3b4ed"),
        (2607843,1415139,"0e21af07aea9263aada8c854ab17b8972957b7c9e12ccb2816d1e3faaa357e91")
    ];
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()==1,"usage: MODEL.rvt (pinned measured 2024 Nordic Office witness)");
    let mut file=RevitFile::open(&args[0])?;
    ensure!(file.layout_release()?==2024 && file.basic_file_info()?.version==2024,"unmeasured release");
    let reg=parse(&read_single(&mut file,"Formats/Latest")?)?;
    println!("{}",json!({"kind":"registry","schema_sha256":reg.source_sha256}));
    let opts=Options{selected_ids:BTreeSet::from([FACET,1414255,1415139]),channels:BTreeSet::from([103u64]),
      record_extras:true,keep_body:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
    let mut records=BTreeMap::<u64,Record>::new();
    extract_graphs(&mut file,&opts,|r|{
        ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate current source owner");
        Ok(())
    })?;
    ensure!(file.unread_streams().is_empty() && records.len()==3,"missing/duplicate/incomplete source owner");
    let r=records.get(&FACET).context("missing exact authored facet owner")?;
    let (body,g)=bounded(r,FACET,FACET_SHA)?;
    println!("{}",json!({"kind":"owner","source_owner":FACET,"source":r.source,"identity":r.identity,"graph_objects":g.objects.len()}));
    let faceted=g.objects.get(63).context("exact faceted carrier absent")?;
    ensure!(faceted.class_name=="GPolyMesh","wrong exact faceted carrier");
    let topology=resolve(FACET,body,&reg,g,63,"m_pFacetedTopology",None,&["FacetedTopology8"])?.context("null faceted topology")?;
    ensure!(topology==64,"wrong pinned faceted topology");
    let ft=&g.objects[topology].fields;
    ensure!(ft["m_pointsArr"].as_array().is_some_and(|a|a.len()==255)
        && ft["m_normalsArr"].as_array().is_some_and(|a|a.len()==390)
        && ft["m_facetsArr"].as_array().is_some_and(|a|a.len()==390)
        && ft["m_normalsFlag"].as_u64()==Some(2),"wrong pinned authored facet counts/binding");
    println!("{}",json!({"kind":"faceted_pointer","source_owner":FACET,"carrier":63,"topology":topology,"points":255,"facets":390,"binding":2}));
    for (root,owner,owner_sha) in ROOTS {
    let r=records.get(&owner).context("missing exact analytic owner")?;
    let (body,g)=bounded(r,owner,owner_sha)?;
    println!("{}",json!({"kind":"owner","root":root,"source_owner":owner,"source":r.source,"identity":r.identity,"graph_objects":g.objects.len()}));
    let carrier=114usize;
    let o=g.objects.get(carrier).context("exact analytic carrier absent")?;
    ensure!(o.class_name=="Geometry","wrong analytic carrier");
    let fps=o.fields["m_pFaces"].as_array().context("geometry faces")?;
    ensure!(fps.len()==12,"not measured 12-face analytic carrier");
    let mut faces=BTreeSet::new();
    for i in 0..fps.len() {
        ensure!(faces.insert(resolve(owner,body,&reg,g,carrier,"m_pFaces",Some(i),&["Face"])?.context("null face")?),"duplicate geometry face");
    }
    let mut adj=BTreeMap::<usize,BTreeSet<usize>>::new();
    let mut edges=BTreeMap::<usize,Vec<(usize,usize,Option<usize>)>>::new();
    let mut face_tags=BTreeMap::<usize,i64>::new();
    let mut surface_classes=BTreeMap::<String,usize>::new();
    let mut loop_count=0;
    for &face in &faces {
        let tag=g.objects[face].fields["m_GInfo"]["m_tag"].as_i64().context("native face tag")?;
        ensure!(!face_tags.values().any(|&x|x==tag),"duplicate native face tag");
        face_tags.insert(face,tag);
        let surface=resolve(owner,body,&reg,g,face,"m_pSurf",None,&["Plane","CylSurf"])?.context("null face surface")?;
        *surface_classes.entry(g.objects[surface].class_name.clone()).or_default()+=1;
        let mut loop_id=Some(resolve(owner,body,&reg,g,face,"m_pFirstLoop",None,&["EdgeLoop","EdgeLoopWithChainEnvelopes"])?.context("missing first loop")?);
        let mut loops=BTreeSet::new();
        let mut face_edges=BTreeSet::new();
        adj.entry(face).or_default();
        while let Some(li)=loop_id {
            ensure!(loops.insert(li) && loops.len()<=32,"loop cycle/budget");
            loop_count+=1;
            ensure!(g.objects[li].fields["m_open"].as_bool()==Some(false),"open loop");
            ensure!(resolve(owner,body,&reg,g,li,"m_pFace",None,&["Face"])?==Some(face),"wrong reciprocal loop face");
            loop_id=resolve(owner,body,&reg,g,li,"m_nextLoop",None,&["EdgeLoop","EdgeLoopWithChainEnvelopes"])?;
            let mut cur=resolve(owner,body,&reg,g,li,"m_next",None,&["Edge"])?.context("empty face loop")?;
            let mut seq=Vec::new();
            while cur!=li {
                ensure!(face_edges.insert(cur) && seq.len()<=512,"cycle, duplicate, or edge budget");
                let a=resolve(owner,body,&reg,g,cur,"m_pFace",Some(0),&["Face"])?;
                let b=resolve(owner,body,&reg,g,cur,"m_pFace",Some(1),&["Face"])?;
                ensure!((a==Some(face)) != (b==Some(face)),"ambiguous edge face side");
                let side=usize::from(b==Some(face));
                let other=if side==0 {b} else {a};
                let next=resolve(owner,body,&reg,g,cur,"m_next",Some(side),&["Edge","EdgeLoop","EdgeLoopWithChainEnvelopes"])?.context("null successor")?;
                let ef=&g.objects[cur].fields;
                let ends=ef["m_firstAndLastEdgePnts"].as_array().context("edge endpoints")?;
                let interior=ef["m_interiorEdgePnts"].as_array().context("edge interior")?;
                ensure!(ends.len()==2 && interior.len()<=4096,"edge sample count/budget");
                if let Some(other)=other.filter(|other|faces.contains(other)) {
                    adj.entry(face).or_default().insert(other);
                }
                seq.push(cur);
                edges.entry(cur).or_default().push((face,side,other));
                println!("{}",json!({"kind":"face_edge_source","root":root,"source_owner":owner,"carrier":carrier,"face_index":face,"face_tag":tag,
                    "surface_index":surface,"surface_class":g.objects[surface].class_name,
                    "loop_index":li,"loop_class":g.objects[li].class_name,"loop_open":false,"edge_index":cur,
                    "adjacent_faces":[a,b],"side":side,"next_index":next,"endpoints":ends,"interior":interior}));
                cur=next;
            }
            ensure!(!seq.is_empty(),"empty loop");
            println!("{}",json!({"kind":"loop_source","root":root,"source_owner":owner,"face_index":face,"face_tag":tag,"loop_index":li,"edges":seq}));
        }
    }
    let mut boundary=0;let mut outside=0;let mut reciprocal=0;let mut mismatch=0;
    for rows in edges.values() {
        match rows.as_slice() {
            [(a,s,Some(b)),(c,t,Some(d))] if a==d && c==b && a!=c && s!=t => reciprocal+=1,
            [(_,_,None)] => boundary+=1,
            [(_,_,Some(other))] if !faces.contains(other) => outside+=1,
            _=>mismatch+=1,
        }
    }
    let mut remaining=faces.clone();let mut groups=Vec::new();
    while let Some(&first)=remaining.iter().next() {
        let mut found=BTreeSet::from([first]);let mut queue=vec![first];
        while let Some(i)=queue.pop() {
            for &other in adj.get(&i).context("face adjacency absent")? {
                if found.insert(other) {queue.push(other);}
            }
        }
        ensure!(found.iter().all(|i|remaining.remove(i)),"overlapping native component");
        groups.push(found);
    }
    println!("{}",json!({"kind":"analytic_topology_proof","root":root,"source_owner":owner,"carrier":carrier,"faces":faces.len(),"face_tags":face_tags,
        "surface_classes":surface_classes,"loops":loop_count,"edges":edges.len(),"reciprocal_two_face_edges":reciprocal,
        "native_boundary_edges":boundary,"external_carrier_edges":outside,"mismatched_edges":mismatch,
        "groups":groups,"native_graph_reciprocal_closed":boundary==0&&outside==0&&mismatch==0,
        "is_mesh_or_solid_closure_certification":false}));
    }
    Ok(())
}
