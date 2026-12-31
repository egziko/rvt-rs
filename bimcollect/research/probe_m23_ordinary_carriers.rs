#[path="../m23-valves/m23_valve_shell.rs"] mod m23_valve_shell;
use anyhow::{Result,Context,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{Options,Record,extract_graphs,read_single};
use rvt::research::schema_registry::parse;
use rvt::research::graph_value::Fv;
use serde_json::json;
use sha2::{Digest,Sha256};
use std::collections::{BTreeSet,BTreeMap};
fn id(v:&Fv)->Option<u64>{
 if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&i|i>0)}
 ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(id))
}
fn main()->Result<()>{
 let file=std::env::args().nth(1).context("pinned public HVAC source")?;
 let bytes=std::fs::read(&file)?;let sha:String=Sha256::digest(&bytes).iter().map(|b|format!("{b:02x}")).collect();drop(bytes);
 ensure!(sha=="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba","source pin");
 let mut rf=RevitFile::open(&file)?;let reg=parse(&read_single(&mut rf,"Formats/Latest")?)?;
 let manifest:serde_json::Value=serde_json::from_str(include_str!("../m23-valves/M23-VALVE-OWNER-PINS-COMPACT.json"))?;
 let rs=manifest["roots"].as_array().context("pins")?;
 let targets=rs.iter().map(|r|r["root_public_native_id"].as_u64().unwrap()).collect::<BTreeSet<_>>();
 let mut records=BTreeMap::<u64,Record>::new();let mut attempted=BTreeSet::new();
 let mut opts=Options{selected_ids:targets.clone(),channels:BTreeSet::from([103]),keep_body:true,record_extras:true,max_graph_values:3_000_000,max_graph_objects:1_000_000,..Options::default()};
 for depth in 0..=8{
  attempted.extend(opts.selected_ids.iter().copied());ensure!(attempted.len()<=256,"owner budget");
  let summary=extract_graphs(&mut rf,&opts,|r|{ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate current owner");Ok(())})?;
  ensure!(summary.unread_partitions.is_empty()&&rf.unread_streams().is_empty(),"unread source");
  let wanted=records.values().filter_map(|r|r.graph.as_ref()).flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo").filter_map(|o|id(&o.fields["m_symbolId"])).filter(|n|!attempted.contains(n)).collect::<BTreeSet<_>>();
  if wanted.is_empty(){break;}ensure!(depth<8,"owner depth budget");opts.selected_ids=wanted;
 }
 let mut shells=BTreeMap::new();let(mut accepted,mut held,mut negative)=(0,0,0);let mut placed=0;
 for pin in rs{
  let id=pin["root_public_native_id"].as_u64().unwrap();
  let r=m23_valve_shell::validate_root_review(&sha,id,&reg,&records);
  if pin["qualified_source_review_candidate"].as_bool()==Some(true){
   let v=r?;ensure!(v.root_id==id&&v.carrier_index==93,"validated placement mismatch");
   if !shells.contains_key(&v.owner_id){
    let shell=m23_valve_shell::review_annular_carrier(&sha,&records[&v.owner_id],&reg,v.carrier_index)?;
    shells.insert(v.owner_id,shell);
   }
   let root=&records[&id];let owner=&records[&v.owner_id];
   let og=owner.graph.as_ref().unwrap();let rg=root.graph.as_ref().unwrap();
   let res=|i|if i==v.owner_id {Some(og)}else{None};
   let old=rvt::research::native_saved_mesh::graphics_with_resolver_at_detail(rg,&res,3);
   let r=&og.objects[7];
   let emp=[r.fields["m_pFaces"].as_array().map(|a|a.len()),r.fields["m_pEdges"].as_array().map(|a|a.len()),r.fields["m_sharedSurfInfo"].as_array().map(|a|a.len())];
   println!("{}",json!({"kind":"ordinary","root":id,"owner":v.owner_id,"diagnostics":old.diagnostics,"counts":[old.unbounded_faces,old.empty_trim_faces,old.quantity_auxiliary_faces,old.excluded_rendered_assets],"collapsed":old.has_collapsed_ruled_profile,"empty":emp,"primitives":old.primitives.iter().map(|p|json!([p.object_index,p.face_tag,p.vertices.len(),p.normals.len(),p.triangles.len(),p.render_style_id,p.regions.len(),p.source_owner_id,p.hidden,p.filtered,p.material_id])).collect::<Vec<_>>(),"primitive_sha256":old.primitives.iter().map(|p|json!([p.object_index,p.face_tag,Sha256::digest(serde_json::to_vec(p).unwrap()).iter().map(|b|format!("{b:02x}")).collect::<String>()])).collect::<Vec<_>>(),"vectors": ([89,90,91,92,94,95,96]).iter().map(|&i|og.objects[i].fields["m_pFaces"].as_array().unwrap().iter().map(|fp|{let fi=rvt::research::native_saved_mesh::pointer(og,i,fp).unwrap().unwrap();og.objects[fi].fields["m_GInfo"]["m_tag"].as_i64().unwrap()}).collect::<Vec<_>>()).collect::<Vec<_>>()}));
   placed+=shells[&v.owner_id].faces.iter().map(|f|f.triangles.len()).sum::<usize>();
   ensure!(v.world_transform.iter().flatten().all(|x|x.is_finite()),"transform nonfinite");
   println!("{}",json!({"root":id,"owner":v.owner_id,"carrier":v.carrier_index,"placement_index":v.placement_index,"accepted_source_review":true}));
   accepted+=1;
  }else{
   ensure!(r.is_err(),"held/control root unexpectedly accepted");
   if pin["group"].as_str()==Some("disconnected_hold"){held+=1;}else{negative+=1;}
  }
 }
 ensure!((accepted,held,negative)==(71,15,16)&&shells.len()==2,"root counts");
 ensure!(m23_valve_shell::validate_root_review("bad",targets.iter().next().copied().unwrap(),&reg,&records).is_err(),"wrong file accepted");
 println!("{}",json!({"accepted_source_review":accepted,"held":held,"ordinary_negative":negative,"unique_local_carriers":shells.len(),"repair_carrier_placed_triangles":placed,"native_owner_records":records.len(),"ifc_written":false}));
 Ok(())
}
