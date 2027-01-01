// Aggregate native phase cohort census, no model identifiers or phase names.
use rvt::{RevitFile,research::{partition_schema_mvp as mvp,native_phases},walker::WalkerLimits};
fn main() {
 let mut rf=RevitFile::open(std::env::args().nth(1).unwrap()).unwrap();
 let f=native_phases::compute_phase_filter(&mut rf).unwrap();
  assert!(f.read_error.is_none());
 let o=mvp::recover_partition_schema_mvp(&mut rf,2025,WalkerLimits::default()).unwrap();
 let ids:std::collections::BTreeSet<_>=o.walls.iter().map(|w|u64::from(w.id.unwrap())).collect();
 assert_eq!(ids.len(),o.walls.len());assert!(rf.unread_streams().is_empty());
 let default=f.export_phase();
 println!("native_project_phase_count={}",f.order.len());
 for (i,p) in f.order.iter().enumerate(){
    let x=f.with_export_phase(*p);
    println!("phase_ordinal={} default={} all_source_walls_present={}",i+1,Some(*p)==default,ids.iter().filter(|id|!x.excluded.contains_key(id)).count());
 }
}
