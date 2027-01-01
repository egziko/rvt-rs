use std::{sync::Arc, time::Instant};
use rvt::{RevitFile,research::partition_type_materials::type_material_names};
fn main() -> anyhow::Result<()> {
 let path=std::env::args().nth(1).expect("fixture");
 let mut file=RevitFile::open(&path)?;
 let release=file.layout_release()?;
 let start=Instant::now();
 let first=type_material_names(&mut file,release);
 let first_ms=start.elapsed().as_secs_f64()*1000.;
 let names=file.partition_stream_names();
 let mut before=Vec::new();
 for name in &names {before.push(file.inflated_partition(name)?);}
 let bytes=before.iter().map(|x|x.bytes().len()).sum::<usize>();
 let mut times=Vec::new();
 for _ in 0..4 {
     let start=Instant::now();
     let next=type_material_names(&mut file,release);
     times.push(start.elapsed().as_secs_f64()*1000.);
     anyhow::ensure!(next==first,"raw map changes");
     for (name,ref old) in names.iter().zip(&before) {
        anyhow::ensure!(Arc::ptr_eq(&file.inflated_partition(name)?,old),"allocation changes");
     }
 }
 println!("{{\"release\":{},\"partitions\":{},\"partition_bytes\":{},\"raw_owners\":{},\"named_owners\":{},\"unread_streams\":{},\"first_ms\":{},\"repeat_ms\":{:?}}}",release,names.len(),bytes,first.len(),first.values().filter(|v|!v.is_empty()).count(),file.unread_streams().len(),first_ms,times);
 Ok(())
}
