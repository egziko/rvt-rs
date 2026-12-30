//! Independent selected public source record-box and native draw-root pose census.
//! Raw coordinate output remains local; no shape or quantities changed.
use anyhow::{ensure,Context,Result};
use rvt::{RevitFile,elem_table};
use rvt::research::{partition_element_records as per,native_document::{extract_graphs,Options},graph_value::Fv};
use serde_json::json;
use std::collections::{BTreeSet,BTreeMap,VecDeque};
fn id(v:&Fv)->Option<u64> {
    if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|x|*x>0)}
    ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(id))
}
fn p3(v:&Fv)->Option<[f64;3]>{
    let [a,b,c]=v.as_array()? else{return None};
    let p=[a.as_f64()?,b.as_f64()?,c.as_f64()?];
    p.iter().all(|x|x.is_finite()).then_some(p)
}
fn main()->Result<()>{
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()>1,"usage: SOURCE.rvt TAG...");
    let roots=args[1..].iter().map(|x|x.parse::<u32>()).collect::<std::result::Result<BTreeSet<_>,_>>()?;
    ensure!(roots.len()==args.len()-1&&roots.len()<=64&&!roots.contains(&0),"invalid selection");
    let mut f=RevitFile::open(&args[0])?;
    let release=f.basic_file_info()?.version; let layout=f.layout_release()?;
    ensure!(release==2024&&layout==2024,"exact source release");
    let declared=elem_table::parse_records(&mut f)?.into_iter().map(|r|r.id_primary).collect::<BTreeSet<_>>();
    ensure!(roots.is_subset(&declared),"unresolved source record ids");
    let rows=per::scan_category_records(&mut f,release,per::OST_PLUMBING_FIXTURES,&declared)?;
    let mut records:BTreeMap<u32,Vec<_>>=BTreeMap::new();
    for r in &rows{if roots.contains(&r.element_id){records.entry(r.element_id).or_default().push(r);}}
    ensure!(records.keys().copied().collect::<BTreeSet<_>>()==roots,"missing selected raw boxes");
    for (root,rs) in &records{
        let good=rs.iter().filter(|r|r.is_exported_instance()).collect::<Vec<_>>();
        // Keep all pre-dedup placed frames; the independent verifier
        // resolves the exact emitted selected-frame stream+offset evidence.
        ensure!(!good.is_empty(),"no selected raw placed frame");
        let symbols=rows.iter().filter(|x|x.is_type_symbol()).map(|x|x.element_id).collect::<BTreeSet<_>>();
        let mut frames=Vec::new();
        for r in good{
            ensure!(r.bbox_feet.iter().all(|x|x.is_finite())&&(0..3).all(|i|r.bbox_feet[i+3]>r.bbox_feet[i]),"invalid raw record box");
            frames.push(json!({"source_stream":r.stream,"offset":r.offset,"bbox_feet":r.bbox_feet,
                "type_ref":r.type_symbol_reference(&symbols),
                "id_from_enclosing_record":r.id_from_enclosing_record,"is_exported_instance":r.is_exported_instance()}));
        }
        println!("{}",json!({"kind":"record_box","root":root,"placed_raw_frames":frames.len(),
            "all_frames":rs.len(),"frames":frames}));
    }
    let options=Options{selected_ids:roots.iter().map(|x|u64::from(*x)).collect(),channels:BTreeSet::from([102]),record_extras:true,..Options::default()};
    let mut seen=BTreeSet::new();
    extract_graphs(&mut f,&options,|r|{
        ensure!(r.channel==102&&r.status=="complete_bounded_graph"&&r.diagnostic.is_none(),"invalid root source graph");
        let eid=u32::try_from(r.identity.element_id)?;
        ensure!(roots.contains(&eid)&&seen.insert(eid),"unexpected or duplicate source root graph");
        let g=r.graph.as_ref().context("missing root graph")?;
        let root=g.objects.first().context("empty graph")?;
        ensure!(root.class_name=="FamilyInstance"&&root.fields.get("m_id").and_then(id)==Some(u64::from(eid)),"wrong source instance schema identity");
        let mut links=BTreeMap::<usize,Vec<usize>>::new();
        for e in &g.edges{
            ensure!(e.source_object_index<g.objects.len()&&e.target_object_index<g.objects.len(),"graph pointer bounds");
            links.entry(e.source_object_index).or_default().push(e.target_object_index);
        }
        let mut reached=BTreeSet::new();let mut queue=VecDeque::from([0usize]);
        while let Some(i)=queue.pop_front(){if reached.insert(i){queue.extend(links.get(&i).into_iter().flatten().copied());}}
        let infos=g.objects.iter().enumerate().filter(|(i,o)|reached.contains(i)&&o.class_name=="InstanceInfo").collect::<Vec<_>>();
        let mut poses=Vec::new();
        for (i,o) in infos{
            let t=o.fields.get("m_Trf").context("missing native draw transform")?;
            let [a,b,c]=t.get("m_3x3").and_then(Fv::as_array).context("native basis missing")? else{anyhow::bail!("bad basis")};
            let mat=[p3(a).context("bad basis x")?,p3(b).context("bad basis y")?,p3(c).context("bad basis z")?];
            let p=p3(t.get("m_or").context("missing origin")?).context("bad origin")?;
            for j in 0..3{for k in 0..3{
                let dot:f64=mat[j].iter().zip(mat[k]).map(|(x,y)|x*y).sum();
                ensure!((dot-if j==k{1.0}else{0.0}).abs()<1e-6,"nonrigid draw transform");
            }}
            poses.push(json!({"object_index":i,"symbol":o.fields.get("m_symbolId").and_then(id),"basis":mat,"origin_feet":p}));
        }
        println!("{}",json!({"kind":"instance_pose","root":eid,"owner_sha256":r.source.body_sha256,"draw_poses":poses}));
        Ok(())
    })?;
    ensure!(seen==roots&&f.unread_streams().is_empty(),"incomplete source scan");
    Ok(())
}

