use rvt::{RevitFile, compression};
use std::{time::Instant, path::Path};
fn main() {
 let path=std::env::args_os().nth(1).expect("path");
 let st=Instant::now(); let mut rf=RevitFile::open(Path::new(&path)).unwrap(); let open=st.elapsed(); let names=rf.partition_stream_names(); let st=Instant::now(); 
 let mut total_raw=0usize; let mut total_prepared=0usize; let mut total_decomp=0usize; let mut total_candidates=0usize; let mut total_members=0usize; let mut member_sizes=Vec::new(); let mut rows=Vec::new();
 for n in names.iter(){
  let t=Instant::now();let raw=rf.read_stream(n).unwrap();let read=t.elapsed();total_raw+=raw.len();
  let t=Instant::now(); let prep=compression::prepare_stream_for_inflate(n,&raw); let prepare=t.elapsed();total_prepared+=prep.len();
  let t=Instant::now(); let offsets=compression::find_gzip_offsets(&prep);let scan=t.elapsed();total_candidates+=offsets.len();
  let t=Instant::now();let (infl, shortfall)=compression::InflatedStream::from_stored_with_limits(n,&raw,Default::default());let inflate=t.elapsed();
  assert!(!shortfall.stopped_at_total && shortfall.members_over_limit==0);
  let max=infl.chunks().map(|x| x.len()).max().unwrap_or(0);total_decomp+=infl.bytes().len();total_members+=infl.chunk_count();
  member_sizes.extend(infl.chunks().map(|x|x.len()));
  rows.push((raw.len(), prep.len(), offsets.len(),infl.chunk_count(),infl.bytes().len(),max,read.as_secs_f64(),prepare.as_secs_f64(),scan.as_secs_f64(),inflate.as_secs_f64()));
 }
 member_sizes.sort_unstable();
 eprintln!("open={:?} elapsed={:?} streams={} raw={} prep={} decompressed={} candidates={} members={} p50={} p95={} max={}",open,st.elapsed(),names.len(),total_raw,total_prepared,total_decomp,total_candidates,total_members,member_sizes[member_sizes.len()/2],member_sizes[member_sizes.len()*95/100],member_sizes.iter().max().unwrap_or(&0));
 for r in rows {println!("{:?}",r);}
}
