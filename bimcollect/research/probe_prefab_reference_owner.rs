use anyhow::{Context,Result,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{self,Options};
use serde_json::json;
use std::collections::{BTreeSet,BTreeMap};
fn main()->Result<()> {
 let a:Vec<_>=std::env::args().collect();ensure!(a.len()==3,"arguments");
 let pairs:BTreeMap<u64,String>=serde_json::from_str(&std::fs::read_to_string(&a[2])?)?;
 ensure!(pairs.len()<=8000,"bounded");
 let ids:BTreeSet<_>=pairs.keys().copied().collect();
 let mut f=RevitFile::open(&a[1])?;
 let summary=native_document::extract(&mut f,&Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]),record_extras:true,..Default::default()},|r|{
  let id=r.identity.element_id;let target=pairs.get(&id).context("unknown selected id")?;
  let mut found=vec![];let mut values=vec![];
  if let Some(m)=r.saved_metadata.as_ref(){for s in &m.parameter_sets{
   for p in &s.parameters {if let Some(v)=p.raw_value.as_str(){
    if v==target{found.push(json!({"id":p.serialized_parameter_id,"pointer":s.root_pointer_field,"source_object":s.source_object}));}
    if p.serialized_parameter_id== -1019000 || v.len()==22 && v.as_bytes().iter().all(|c|c.is_ascii_alphanumeric() || matches!(c,b'_'|b'$')){values.push(json!([p.serialized_parameter_id,v]));}
   }}
  }}
  println!("{}",json!({"kind":"owner","id":id,"status":r.status,"class":r.class_name,"matched":found,"guid_candidates":values,"default":r.derived_default_ifc_guid}));
  Ok(())
 })?;
 println!("{}",json!({"kind":"summary","summary":summary,"unread_stream_count":f.unread_streams().len()}));Ok(())
}
