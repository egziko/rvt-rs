use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::{native_document::{self,Options},native_parameter_definitions};
use serde_json::json;
use std::collections::BTreeSet;
fn main()->Result<()>{
 let args:Vec<_>=std::env::args().collect();ensure!(args.len()==2,"args");
 let mut rf=RevitFile::open(&args[1])?;ensure!(rf.layout_release()?==2024,"scope");
 let ids=BTreeSet::from([1868749,1868751]);
 let opts=Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]),record_extras:true,keep_body:true,..Default::default()};
 let mut seen=BTreeSet::new();
 let summary=native_document::extract_graphs(&mut rf,&opts,|r|{
    ensure!(ids.contains(&r.identity.element_id)&&seen.insert(r.identity.element_id),"record identity");
    let g=r.graph.as_ref().ok_or_else(||anyhow::anyhow!("missing definition graph"))?;
    let d=native_parameter_definitions::project(g)?.ok_or_else(||anyhow::anyhow!("definition missing"))?;
    ensure!(d.parameter_id==r.identity.element_id as i64,"definition identity");
    println!("{}",json!({"kind":"definition","definition":d,"class":r.class_name,"status":r.status,"body_sha256":r.source.body_sha256}));
    Ok(())
 })?;
 ensure!(seen==ids,"definitions not seen");
 println!("{}",json!({"kind":"summary","unread":rf.unread_streams().len(),"emitted_records":summary.emitted_records}));
 Ok(())
}
