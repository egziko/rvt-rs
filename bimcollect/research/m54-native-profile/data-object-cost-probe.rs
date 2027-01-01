use std::time::Instant;
use rvt::RevitFile;
fn main()->anyhow::Result<()> {
 let mut f=RevitFile::open(std::env::args().nth(1).expect("fixture"))?;
 let names=f.partition_stream_names();
 let mut bytes=0usize;
 for n in &names {bytes+=f.inflated_partition(n)?.bytes().len();}
 let start=Instant::now(); let mut copies=Vec::new();
 for n in &names {copies.push(f.partition_data_objects(n)?);}
 let cold=start.elapsed().as_secs_f64()*1000.;
 let start=Instant::now();
 let mut rows=0usize;
 for (n,cached) in names.iter().zip(&copies) {
   let held=f.partition_data_objects(n)?;
   anyhow::ensure!(std::sync::Arc::ptr_eq(&held,cached),"different memoized table");
   rows+=held.len();
 }
 let warm=start.elapsed().as_secs_f64()*1000.;
 println!("{{\"partitions\":{},\"bytes\":{},\"data_objects\":{},\"cold_ms\":{},\"warm_ms\":{}}}",names.len(),bytes,rows,cold,warm);
 Ok(())
}
