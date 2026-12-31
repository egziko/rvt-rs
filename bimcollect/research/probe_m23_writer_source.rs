use anyhow::{Result,ensure,Context};
use rvt::{RevitFile,reader::OpenLimits,control::WalkerControl};
use rvt::research::native_saved_scene::m23_extract_selected_review;
use serde_json::{json,Value};
use sha2::{Digest,Sha256};
use std::collections::BTreeSet;
fn main()->Result<()>{
 let mut a=std::env::args().skip(1);
 let file=a.next().context("public HVAC RVT")?;
 let p:Value=serde_json::from_str(&std::fs::read_to_string(a.next().context("compact source pin manifest")?)?)?;
 let ids:BTreeSet<u64>=p["roots"].as_array().context("roots")?.iter().filter(|r|r["qualified_source_review_candidate"].as_bool()==Some(true)).map(|r|r["root_public_native_id"].as_u64().unwrap()).collect();
 ensure!(ids.len()==71,"exact cohort");
 let mut rf=RevitFile::open_m23_review_bytes_with_limits(std::fs::read(file)?,OpenLimits::default())?;
 let out=m23_extract_selected_review(&mut rf,&ids,3_000_000,&WalkerControl::new())?;
 println!("{}",json!({"kind":"header","source_sha":p["source_sha256"],"roots":ids,"coordinates":"world_feet"}));
 for e in out {
  let hashes=e.meshes.primitives.iter().map(|p| Ok(json!([p.object_index,p.face_tag,Sha256::digest(serde_json::to_vec(p)?).iter().map(|b|format!("{b:02x}")).collect::<String>()]))).collect::<Result<Vec<_>>>()?;
  println!("{}",json!({"kind":"source_element","root":e.id,"root_sha":e.source["body_sha256"],"owners":e.referenced_graph_sources,"status":e.status,"meshes":e.meshes,"primitive_sha256":hashes}));
 }
 println!("{}",json!({"kind":"footer","roots":ids}));
 Ok(())
}
