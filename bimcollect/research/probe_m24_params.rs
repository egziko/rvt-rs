use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{self,Options};
use rvt::research::native_element_parameters::{read,read_own_defined};
use rvt::research::builtin_parameter_names::lookup;
use serde_json::{Value,json};
use std::collections::BTreeSet;
fn main()->Result<()> {
 let a:Vec<_>=std::env::args().collect(); ensure!(a.len()==3,"RVT, selected IDs");
 let j:Value=serde_json::from_str(&std::fs::read_to_string(&a[2])?)?;
 let ids:BTreeSet<u64>=j.as_object().unwrap().keys().map(|k|k.parse().unwrap()).collect();
 ensure!(ids.len()<=100&&ids.len()>0,"scope");
 let mut f=RevitFile::open(&a[1])?;
 ensure!(f.layout_release()?==2027&&f.basic_file_info()?.version==2027,"scope");
 let params=read(&mut f,&ids)?;
 for (id,vals) in params.elements {println!("{}",json!({"kind":"element_params","id":id,"params":vals}));}
 let own=read_own_defined(&mut f,&ids,None)?;
 for (id,vals) in own.elements {println!("{}",json!({"kind":"own_params","id":id,"params":vals}));}
 let o=Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]),record_extras:true,..Default::default()};
 let summary=native_document::extract(&mut f,&o,|r|{
 let graph=r.graph.as_ref();
 let mut row=json!({"kind":"owner","id":r.identity.element_id,"class":r.class_name,"status":r.status,"metadata_diagnostic":r.metadata_diagnostic,"channel":r.channel,"sha":r.source.body_sha256,"metadata":r.saved_metadata});
 if let Some(g)=graph {row["root"]=json!(g.objects.first());row["objects"]=json!(g.objects);row["edges"]=json!(g.edges);}
 println!("{}",row); Ok(())
 })?;
 println!("{}",json!({"kind":"summary","summary":summary,"unread":f.unread_streams().len()})); 
 for i in [-1140225,-1140212,-1140238,-1114000,-1114002,-1114003,-1012100,-1012101,-1002000]{
 println!("{}",json!({"kind":"builtin","id":i,"lookup":lookup(i).map(|n|format!("{:?}",n))}));
 }
 Ok(())
}
