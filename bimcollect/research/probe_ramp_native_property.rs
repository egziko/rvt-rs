use rvt::{RevitFile,research::native_element_parameters::read};
use std::collections::BTreeSet;
fn main()->Result<(),Box<dyn std::error::Error>>{
 let mut rf=RevitFile::open(std::env::args().nth(1).ok_or("source path")?)?;
 let ids=BTreeSet::from([315926u64,315934,315941,316045,316053,316060,316926,316933,316940,316947]);
 let saved=read(&mut rf,&ids)?;
 let selected:Vec<_>=saved.elements.iter().map(|(id,values)|serde_json::json!({"id":id,"offset_parameters":values.iter().filter(|p|p.parameter_id==-1001951).collect::<Vec<_>>() })).collect();
 println!("{}",serde_json::to_string_pretty(&serde_json::json!({"selected":selected,"unread":rf.unread_streams().len()}))?);
 Ok(())
}
