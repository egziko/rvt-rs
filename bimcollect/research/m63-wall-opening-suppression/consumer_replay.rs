pub use rvt::{RevitFile,control};
pub use rvt::research::{graph_value,native_parameters,native_document,native_metadata};
mod harness {
 pub use rvt::ifc::{IfcModel,entities,step_writer};
 pub mod bimcollect_quantity_recovery { #[derive(Clone)]pub struct RecoveryEntry{pub element_id:String} }
 pub mod m34_modern_slab_recovery { #[derive(Debug,Clone)]pub struct SuppressionEntry{pub element_id:String,pub ifc_global_id:String,pub ifc_class:&'static str,pub qto_set:&'static str,pub field:&'static str,pub prior_value:f64,pub unit:&'static str,pub method:&'static str} }
 #[path="@WALL_SOURCE@"] mod m62_wall_source;
 #[path="@WRAPPER_REPLAY@"] mod wall_suppression;
 pub fn run(p:&str,baseline:&str)->anyhow::Result<()>{let mut rf=rvt::RevitFile::open(p)?;let run=rvt::ifc::run_export(&mut rf,&rvt::ifc::ExportOptions::default().with_bimcollect_takeoff(true).with_recover_quantities(false))?;let mut m=run.model;let q:serde_json::Value=serde_json::from_reader(std::fs::File::open(baseline)?)?;let recovered=q["recovered_quantities"].as_array().unwrap().iter().map(|x|bimcollect_quantity_recovery::RecoveryEntry{element_id:x["element_id"].as_str().unwrap().into()}).collect::<Vec<_>>(); let checks=wall_suppression::actual_controls(&m,p,&recovered)?;eprintln!("controls={}",serde_json::to_string(&checks)?);assert!(checks.iter().all(|(_,x)|*x));let rows=wall_suppression::suppress(&mut rf,&mut m,&recovered,&rvt::control::WalkerControl::default()); for r in rows {println!("{} {} {} {} {} {} {} {}",r.element_id,r.ifc_global_id,r.ifc_class,r.qto_set,r.field,r.prior_value,r.unit,r.method);}Ok(())}
}
fn main()->anyhow::Result<()>{harness::run(&std::env::args().nth(1).unwrap(),&std::env::args().nth(2).unwrap())}
