//! Isolated prototype harness. No ordinary export call site.
mod m23_valve_shell;
use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{Options, Record, extract_graphs, read_single};
use rvt::research::schema_registry::parse;
use sha2::{Digest,Sha256};
use serde_json::json;
use std::collections::{BTreeSet,BTreeMap};
fn main()->Result<()>{
 let path=std::env::args().nth(1).expect("pinned public HVAC source");
 let bytes=std::fs::read(&path)?;
 let sha:String=Sha256::digest(&bytes).iter().map(|b|format!("{b:02x}")).collect();drop(bytes);
 ensure!(sha=="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba","source pin");
 let mut rf=RevitFile::open(&path)?;let reg=parse(&read_single(&mut rf,"Formats/Latest")?)?;
 let saved_ids=BTreeSet::from([4982631,4983294,5219301,5849714,5893461,5923431,5949022,5949379,5949761,5950129,5951048,5951204,5952141,5991551,6020662,6021106]);
 let ids=BTreeSet::from([5918188,5982769,4931787,4926263,5852712,4933798,5850083,5852710]).union(&saved_ids).copied().collect::<BTreeSet<_>>();
 let mut records=BTreeMap::<u64,Record>::new();
 let summary=extract_graphs(&mut rf,&Options{selected_ids:ids.clone(),channels:BTreeSet::from([103]),keep_body:true,record_extras:true,..Options::default()},|r|{
  ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate current owner");Ok(())
 })?;
 ensure!(summary.unread_partitions.is_empty()&&rf.unread_streams().is_empty()&&records.len()==ids.len(),"source coverage");
 for (&id,r) in &mut records{
  if saved_ids.contains(&id){
   ensure!(m23_valve_shell::review_annular_carrier(&sha,r,&reg,93).is_err(),"saved negative root admitted");
   println!("{}",json!({"owner":id,"carrier":93,"negative_kind":"ordinary_saved_root","refused":true}));continue;
  }
  for carrier in if matches!(id,5918188|5982769){vec![93]}else if matches!(id,4931787|5852712|5852710){vec![11,12]}else{vec![28,29]}{
   let result=m23_valve_shell::review_annular_carrier(&sha,r,&reg,carrier);
   if matches!(id,5918188|5982769){
     let q=result?;
     ensure!(m23_valve_shell::review_annular_carrier("not-source",r,&reg,carrier).is_err(),"wrong source admitted");
     ensure!(m23_valve_shell::review_annular_carrier(&sha,r,&reg,carrier+1).is_err(),"wrong carrier admitted");
     let old=std::mem::replace(&mut r.source.body_sha256,"wrong".into());
     ensure!(m23_valve_shell::review_annular_carrier(&sha,r,&reg,carrier).is_err(),"wrong owner SHA admitted");
     r.source.body_sha256=old;
     let old=std::mem::replace(&mut r.status,"incomplete".into());
     ensure!(m23_valve_shell::review_annular_carrier(&sha,r,&reg,carrier).is_err(),"incomplete record admitted");
     r.status=old;
     r.body.as_mut().unwrap()[0]^=1;
     ensure!(m23_valve_shell::review_annular_carrier(&sha,r,&reg,carrier).is_err(),"mutated raw bytes admitted");
     r.body.as_mut().unwrap()[0]^=1;
     println!("{}",json!({"owner":id,"carrier":carrier,"mutation_refusals":5}));
     println!("{}",json!({"owner":q.owner,"carrier":q.carrier,"native_rays":q.native_rays,"common_stations":q.common_stations,"native_station_error_ft":q.max_native_station_error_feet,"analytic_chord_bound_ft":q.analytic_angular_chord_bound_feet,"triangles":q.faces.iter().map(|f|f.triangles.len()).sum::<usize>(),"faces":q.faces.iter().map(|f|json!({"face_index":f.face_index,"face_tag":f.face_tag,"native_style":f.render_style_id,"triangles":f.triangles.len()})).collect::<Vec<_>>()}));
   }else{ensure!(result.is_err(),"negative scope admitted");println!("{}",json!({"owner":id,"carrier":carrier,"negative_kind":"disconnected_source","refused":true}));}
  }
 }
 Ok(())
}
