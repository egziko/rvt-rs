//! Standalone source-only aggregate replay for exact selected licensed owner.
use rvt::{RevitFile,research::{graph_value,native_document,native_parameters,native_saved_mesh,native_parametric_surface}};
// Copy the exact candidate source module beside this probe before compiling.
mod roof_source;
fn main()->anyhow::Result<()> {let mut args=std::env::args().skip(1);let mut rf=RevitFile::open(args.next().unwrap())?;let id=args.next().unwrap().parse()?;let w=roof_source::collect(&mut rf,id)?;let ph=rf.phase_filter();anyhow::ensure!(ph.read_error.is_none()&&ph.order.contains(&w.phase),"complete phase source");let present:Vec<_>=ph.order.iter().map(|p|!ph.with_export_phase(*p).excluded.contains_key(&id)).collect();println!("{}",serde_json::json!({"projected_area_m2":w.area_ft2*0.3048_f64.powi(2),"top_paired_stations":w.top_stations,"phase_presence":present,"selected_default_phase_matches_roof":ph.export_phase()==Some(w.phase),"full_bottom_domain_claimed":false}));Ok(())}
