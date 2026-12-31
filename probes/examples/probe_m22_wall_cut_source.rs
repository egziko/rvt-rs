//! Independent exact public Villa current native door-cut owner witness.
//! Emits only aggregate dimensions/identity-link assertions and source hashes.
//! Not a converter; no reference IFC is opened.
use anyhow::{Context, Result, ensure};
use rvt::{RevitFile, research::{native_document, native_symbol_cuts}};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
const SOURCE: &str = "a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078";
const INSTANCE:u64=315758;
const HOST:u64=315659;
const MASTER:u64=315626;
const DRAWN:u64=315767;

fn id(v:&rvt::research::graph_value::Fv)->Option<i64>{v.pointer("/m_id/m_id64")?.as_i64()}
fn main()->Result<()> {
    let path=std::env::args().nth(1).context("SOURCE.rvt")?;
    ensure!(Sha256::digest(std::fs::read(&path)?).iter().map(|b|format!("{b:02x}")).collect::<String>()==SOURCE,"source SHA mismatch");
    let mut rf=RevitFile::open(&path)?;
    ensure!(rf.basic_file_info()?.version==2026&&rf.layout_release()?==2026,"layout/save release");
    let cuts=native_symbol_cuts::instance_cuts_and_symbols(&mut rf,&BTreeSet::from([INSTANCE]))?;
    ensure!(cuts.drawn_by.get(&INSTANCE)==Some(&DRAWN)&&cuts.hosts.get(&INSTANCE)==Some(&HOST),"native instance/host/drawn");
    let c=cuts.loops.get(&INSTANCE).context("native cut loop")?;
    let t=cuts.transforms.get(&INSTANCE).context("native transform")?;
    ensure!(t.axes==[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],"exact upright identity");
    // Independent exact channel-102 root records and owner linkage.
    let ids=BTreeSet::from([INSTANCE,MASTER,DRAWN]);
    let opts=native_document::Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]),
        releases:2026..=2026,record_extras:true,..Default::default()};
    let mut records=BTreeMap::new();
    let summary=native_document::extract_graphs(&mut rf,&opts,|r|{
        let k=r.identity.element_id;
        if ids.contains(&k) {ensure!(records.insert(k,r).is_none(),"duplicate current record");}
        Ok(())
    })?;
    ensure!(records.len()==3 && rf.unread_streams().is_empty()&&summary.unread_partitions.is_empty(),"current records complete");
    for (&k,r) in &records{
        let root=r.graph.as_ref().context("graph missing")?.objects.first().context("root missing")?;
        ensure!(r.channel==102&&r.status=="complete_bounded_graph"&&id(root.fields.get("m_id").context("root id")?)==Some(k as i64),"root current owner");
    }
    let g=|id:u64| records[&id].graph.as_ref().unwrap();
    let root=|id:u64| &g(id).objects[0];
    ensure!(root(INSTANCE).class_name=="FamilyInstance"&&root(MASTER).class_name=="FamilySymbol"&&root(DRAWN).class_name=="FamilySymbol","owner classes");
    ensure!(id(&root(INSTANCE).fields["m_masterSymbolId"])==Some(MASTER as i64)
        &&id(&root(INSTANCE).fields["m_hostId"])==Some(HOST as i64),"root instance links");
    let family=id(&root(MASTER).fields["m_familyId"]).filter(|&v|v>0).context("family")?;
    ensure!(id(&root(DRAWN).fields["m_familyId"])==Some(family)
        &&id(&root(MASTER).fields["m_masterId"])==Some(-1)
        &&id(&root(DRAWN).fields["m_masterId"])==Some(MASTER as i64),"master/drawn family alias");
    // Verify exact edge rather than unscoped first-token resolution.
    fn target(g:&rvt::research::native_parameters::ObjectGraph, src:usize,
        p:&rvt::research::graph_value::Fv, class:&str)->Result<usize> {
        let offset=p["offset"].as_u64().context("pointer offset")? as usize;
        let token=p["pointer_token"].as_u64().context("pointer token")? as u32;
        let tag=p["class_tag"].as_u64().context("class tag")? as u16;
        let edges:Vec<_>=g.edges.iter().filter(|e|e.source_object_index==src&&e.pointer_offset==offset).collect();
        ensure!(edges.len()==1&&edges[0].pointer_token==token&&edges[0].target_class_tag==tag,"exact pointer edge");
        let i=edges[0].target_object_index;
        let o=g.objects.get(i).context("target object")?;
        ensure!(i!=src&&o.token==token&&o.class_tag==tag&&o.class_name==class,"pointer target");
        Ok(i)
    }
    let n=target(g(INSTANCE),0,&root(INSTANCE).fields["m_pInstanceInfo"],"InstanceInfo")?;
    ensure!(id(&g(INSTANCE).objects[n].fields["m_symbolId"])==Some(DRAWN as i64),"exact InstanceInfo drawn id");
    let p=root(DRAWN).fields["m_pCutLoops"].as_array().context("cut loops")?;
    ensure!(p.len()==1 && root(DRAWN).fields["m_complexCutGeoms"].as_array().is_some_and(|x|x.is_empty()),"single clear native cut");
    let g=g(DRAWN); let i=target(g,0,&p[0],"CurveLoop")?;
    let lp=&g.objects[i].fields;
    ensure!(lp["m_open"].as_bool()==Some(false),"closed cut");
    let curves=lp["m_curves"].as_array().context("curves")?;
    ensure!(curves.len()==4,"four lines");
    let mut seen=BTreeSet::new();let mut endpoints=[[[0.;3];2];4];
    for (n,p) in curves.iter().enumerate(){
        let i=target(g,i,p,"GLine")?;ensure!(seen.insert(i),"unique lines");
        let f=&g.objects[i].fields;
        let origin=f["m_origin"].as_array().context("origin")?;
        let dir=f["m_dirVec"].as_array().context("direction")?;
        let params=f["m_endParams"].as_array().context("parameters")?;
        ensure!(origin.len()==3&&dir.len()==3&&params.len()==2,"line shape");
        for e in 0..2{for axis in 0..3{endpoints[n][e][axis]=origin[axis].as_f64().context("coordinate")?+params[e].as_f64().context("parameter")?*dir[axis].as_f64().context("vector")?;}}
    }
    let mut corners=BTreeSet::new();let near=|x:f64,y:f64|(x-y).abs()<1e-9;
    for n in 0..4 {
        ensure!((0..3).all(|i|near(endpoints[n][1][i],endpoints[(n+1)%4][0][i])),"loop endpoints do not join");
        let bits=|p:[f64;3]| -> Option<u8>{
            if !near(p[1],c.min[1]) {return None;}
            let bit=|i:usize|if near(p[i],c.min[i]){Some(0)}else if near(p[i],c.max[i]){Some(1)}else{None};
            Some(bit(0)?+2*bit(2)?)
        };
        let a=bits(endpoints[n][0]).context("corner")?;
        let b=bits(endpoints[n][1]).context("corner")?;
        ensure!(corners.insert(a)&& matches!(a^b,1|2),"rectangle sides");
    }
    ensure!(corners.len()==4,"four corners");
    println!("{}",serde_json::json!({"source_sha256":SOURCE,"saved_release":2026,
        "exact_current_owner_records":3,"exact_instance_info_pointer":true,"exact_master_drawn_family_link":true,
        "source_curves":4,"source_closed_rectangle":true,"source_transform_rigid_identity":true,
        "source_cut_width_m":c.width_feet()*0.3048,"source_cut_height_m":c.height_feet()*0.3048,
        "source_cut_base_m":(t.origin[2]+c.min[2])*0.3048,
        "native_loop_plane_relative_y_m":c.min[1]*0.3048,
        "current_record_body_sha256":records.values().map(|r|r.source.body_sha256.clone()).collect::<Vec<_>>() }));
    Ok(())
}
