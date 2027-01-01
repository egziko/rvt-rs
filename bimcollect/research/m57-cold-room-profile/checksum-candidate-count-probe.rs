use rvt::{RevitFile,research::partition_room_parameters::{data_objects,DATA_OBJECT_HEADER}};
fn read32(b:&[u8],p:usize)->u32 {b.get(p..p+4).map(|s|u32::from_le_bytes(s.try_into().unwrap())).unwrap_or(0)}
fn direct_shape(buf:&[u8])->(u128,u128,usize,usize,usize) {
 let mut p=0;let mut checksum=0;let mut valid=0;let mut failed=0;let mut success=0;let mut largest=0;
 let original=data_objects(buf);
 let mut current=original.iter().peekable();
 while p+DATA_OBJECT_HEADER<=buf.len() {
  let size=read32(buf,p+12) as usize;
  let end=(p+DATA_OBJECT_HEADER).checked_add(size);
  if let Some(end)=end.filter(|&end| read32(buf,p+4)==0 && size>=4 && end<=buf.len() &&read32(buf,end-4)as usize==size) {
   checksum+=size as u128;
   largest=largest.max(size);
   if current.peek().is_some_and(|x|x.0==p) {
    valid+=size as u128;success+=1;p=end;current.next();continue;
   }
   failed+=1;
  }
  p+=1;
 }
 assert!(current.next().is_none());
 (checksum,valid,failed,success,largest)
}
fn main()->anyhow::Result<()> {
 let mut f=RevitFile::open(std::env::args().nth(1).expect("fixture"))?;
 let mut totals=[0u128;6];let mut ratios = Vec::new();
 for stream in f.partition_stream_names(){
  let inflated=f.inflated_partition(&stream)?;let b=inflated.bytes();
  let (checksum,valid,failed,success,largest)=direct_shape(b);
  totals[0]+=b.len()as u128;totals[1]+=checksum;totals[2]+=valid;totals[3]+=failed as u128;totals[4]+=success as u128;totals[5]=totals[5].max(largest as u128);
  ratios.push(checksum as f64/(b.len().max(1)as f64));
 }
 println!("{{\"bytes\":{},\"sum_checksum\":{},\"valid_checksum\":{},\"false_candidates\":{},\"true_candidates\":{},\"max_candidate_size\":{},\"max_partition_ratio\":{}}}",totals[0],totals[1],totals[2],totals[3],totals[4],totals[5],ratios.into_iter().fold(0.0f64,|a,b|a.max(b)));
 Ok(())
}
