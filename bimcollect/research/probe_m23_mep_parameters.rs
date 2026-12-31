use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::native_element_parameters::read_own_defined;
use serde_json::{Value,json};
use std::collections::BTreeSet;
fn filter(s:&str)->bool {matches!(s,"magiPartTypeId"|"MC Product Code"|"MC Product Description"|"MC Connection Size"|"IFC Export As"|"IFC Export Type"|"Export to IFC As"|"Export to IFC"|"IFC Predefined Type"|"IfcExportAs"|"IfcExportType")||s.starts_with("MC National Classification")}
fn main()->Result<()>{
 let args:Vec<_>=std::env::args().collect();ensure!(args.len()==3,"args");
 let ids:BTreeSet<u64>=serde_json::from_str(&std::fs::read_to_string(&args[2])?)?;
 let mut rf=RevitFile::open(&args[1])?;
 ensure!(ids.len()<=9000&&rf.layout_release()?==2024&&rf.basic_file_info()?.version==2024,"scope");
 let result=read_own_defined(&mut rf,&ids,Some(filter))?;
 for (&id,rows) in &result.elements {
   let rows:Vec<Value>=rows.iter().filter(|v|v.name.as_deref().is_some_and(filter)).map(|v|serde_json::to_value(v).unwrap()).collect();
   if !rows.is_empty(){println!("{}",json!({"kind":"owner","id":id,"params":rows}));}
 }
 println!("{}",json!({"kind":"summary","ids":ids.len(),"returned":result.elements.len(),"unresolved_slots":result.unresolved_family_slots,"instance_defaults":result.instance_parameters_without_value,"unread":rf.unread_streams().len()}));
 Ok(())
}
