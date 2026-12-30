//! M19 independent complete visible source-carrier census for pinned public Nordic sinks.
//! No geometry, IFC, or quantity writer. Reject ambiguous raw pointer identities.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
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
fn exact_empty(body:&[u8],reg:&Registry,g:&ObjectGraph,oi:usize)->Result<bool>{
    let o=&g.objects[oi];
    ensure!(o.class_name=="Geometry","empty carrier not Geometry");
    for key in ["m_pEdges","m_pFaces","m_sharedSurfInfo"]{
        let mut tag=o.class_tag;let mut declarations=Vec::new();
        for _ in 0..128{
            let c=reg.class(tag).context("empty carrier schema class")?;
            for f in &c.fields{if f.name==key&&f.uninterpreted_flags&2==0 {declarations.push((c,f));}}
            tag=c.parent_reference.tag;if tag<12{break;}
        }
        ensure!(declarations.len()==1,"ambiguous empty array schema {key}");
        let (c,f)=declarations[0];
        let decoded=decode_object_fields_spanning(body,reg,o.start,o.class_tag,
            &GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(c.tag))?;
        ensure!(decoded.start==o.start&&decoded.end==o.fields_end&&decoded.fields==o.fields,"empty raw reread mismatch");
        let spans:Vec<_>=decoded.field_spans.iter().filter(|s|s.name==key&&s.class_tag==c.tag).collect();
        ensure!((0x50..=0x53).contains(&f.modifier)&&spans.len()==1,"empty vector schema unsupported");
        let sp=spans[0];
        ensure!(o.fields[key].as_array().is_some_and(|a|a.is_empty())&&sp.end-sp.start==4
            &&body.get(sp.start..sp.end)==Some(&[0,0,0,0]),"empty carrier not exact physically empty vector {key}");
    }
    Ok(true)
}
fn main()->Result<()>{
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()>=3,"usage: PUBLIC.rvt DETAIL ID...");
    let file_bytes=std::fs::read(&args[0])?;
    let file_sha:String=Sha256::digest(&file_bytes).iter().map(|b|format!("{b:02x}")).collect();
    drop(file_bytes);
    let allowed:&[u64]=match file_sha.as_str(){
        "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906"=>&[1832412,1832470,1832474,1832499,2576358,2607905,2633693,2633697,2633699,2633700,2635599,2637085,2772003,2794368,3015343,3081138,3085056,3085101,3098229,3098231,3098750,3099568,3099570,3100813,3100815,3110113,3112720,3120731,3121300,3121315,3121345,3121347,3121357,3121359,3121881,3121896,3121926,3121928,3121938,3121940,3123895,3123926,3178262,3184669],
        "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c"=>&[1496170,1533072,1546452,1550892,1551324,1551378,1551382,1566646,1567051,1567093,1567097,1692996,1716676,1716830,1722818,1961429,1961433,1969139,1974892,1974896,1975380,1975384],
        _=>anyhow::bail!("not a pinned public M18 source")
    };
    let detail:i64=args[1].parse()?;
    ensure!((1..=3).contains(&detail),"invalid detail");
    let roots=args[2..].iter().map(|s|s.parse::<u64>()).collect::<std::result::Result<BTreeSet<_>,_>>()?;
    ensure!(roots.len()==args.len()-2&&roots.iter().all(|r|allowed.contains(r)),"unknown/repeated M20 holdout root");
    let mut file=RevitFile::open(&args[0])?;
    let reg=parse(&read_single(&mut file,"Formats/Latest")?)?;
    println!("{}",json!({"kind":"header","file_sha":file_sha,"detail":detail,"saved":file.basic_file_info()?.version,"layout":file.layout_release()?,"schema_sha":reg.source_sha256,"roots":roots}));
    let mut opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([103]),record_extras:true,keep_body:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
    let mut records=BTreeMap::<u64,Record>::new();let mut attempted=BTreeSet::new();
    for depth in 0..=128{
        ensure!(!opts.selected_ids.is_empty(),"empty scan refused");
        attempted.extend(opts.selected_ids.iter().copied());
        ensure!(attempted.len()<=4096,"owner budget");
        extract_graphs(&mut file,&opts,|r|{ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate graphics owner");Ok(())})?;
        let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref()).flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo").filter_map(|o|identifier(&o.fields["m_symbolId"])).filter(|n|!attempted.contains(n)).collect();
        if wanted.is_empty(){break;}
        ensure!(depth<128,"owner depth budget");opts.selected_ids=wanted;
    }
    ensure!(file.unread_streams().is_empty(),"unread source streams");
    let resolver=|i:u64|records.get(&i).and_then(|r|r.graph.as_ref());

    for root in roots {
        let rr=records.get(&root).context("root absent")?;
        let (_,g)=checked_owner(rr)?;
        ensure!(g.objects.first().is_some_and(|o|o.class_name=="GElement"),"root not GElement");
        let selection=select_graphics_with_resolver_at_detail(g,&resolver,detail);
        println!("{}",json!({"kind":"selection","root":root,"root_sha":rr.source.body_sha256,
            "selected_carriers":selection.selected.len(),"traversal_diagnostics":selection.diagnostics,
            "rejected_filters":selection.rejected_filters,
            "excluded_visibility":selection.excluded_visibility_branches,
            "excluded_non_surface":selection.excluded_non_surface_branches}));
        let mut carriers=BTreeSet::new();
        for s in selection.selected {
            let owner=s.source_owner_id.unwrap_or(root);
            let r=records.get(&owner).context("selected owner absent")?;
            let (body,g)=checked_owner(r)?;
            ensure!(g.objects.first().is_some_and(|o|o.class_name=="GElement"),"selected owner not GElement");
            let oi=s.object_index;
            let o=g.objects.get(oi).context("carrier index outside graph")?;
            ensure!(carriers.insert((owner,oi,s.world_transform.map(|row|row.map(f64::to_bits)))),"duplicate exact placed source carrier occurrence refused");
            ensure!(o.class_name=="Geometry","unmeasured alternative carrier {}",o.class_name);
            let fs=o.fields["m_pFaces"].as_array().context("face list")?;
            ensure!(fs.len()<=4096,"face count budget");
            let empty=if fs.is_empty(){exact_empty(body,&reg,g,oi)?}else{false};
            let mut faces=BTreeSet::new();
            let mut rows=Vec::new();
            for i in 0..fs.len() {
                let fi=resolve(owner,body,&reg,g,oi,"m_pFaces",Some(i), &["Face"])?.context("null carrier face")?;
                ensure!(faces.insert(fi),"duplicate face");
                let si=resolve(owner,body,&reg,g,fi,"m_pSurf",None,SURFACES)?.context("null surface")?;
                let f=&g.objects[fi];
                let tag=f.fields["m_GInfo"]["m_tag"].as_i64().context("no face tag")?;
                // Exact source count includes all Face pointers. Null/unknown trim
                // is never silently allowed as an empty source face.
                rows.push(json!({"face_index":fi,"tag":tag,"surface":g.objects[si].class_name}));
            }
            println!("{}",json!({"kind":"carrier","root":root,"owner":owner,"owner_sha":r.source.body_sha256,
                "carrier":oi,"class":o.class_name,"face_count":fs.len(),"faces":rows,"exact_empty_vectors":empty,"empty_tag":if empty{o.fields["m_GInfo"]["m_tag"].as_i64()}else{None},"empty_geometry_tag":if empty{o.fields["m_geometryTag"].as_i64()}else{None},"hidden":s.hidden,
                "filtered":s.filtered,"transform":s.world_transform}));
        }
    }
    println!("{}",json!({"kind":"pointer_census","successful_resolver_calls_not_unique_spans":{
        "owning":RAW_OWNING.load(Ordering::Relaxed),"external":RAW_EXTERNAL.load(Ordering::Relaxed),
        "null":RAW_NULL.load(Ordering::Relaxed)}}));
    Ok(())
}
