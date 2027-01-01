use std::{collections::BTreeSet,time::Instant};
use rvt::{RevitFile,research::partition_room_parameters::{self as p,RoomParameters}};
fn candidate(stream:&str,buf:&[u8],rooms:&BTreeSet<u32>)->Vec<RoomParameters>{
 if rooms.len()>16 { return p::find_room_parameters(stream,buf,rooms); }
 let mut out=Vec::new();
 for &id in rooms {
   if id==0 {continue}
   let needle=u64::from(id).to_le_bytes();
   let finder=memchr::memmem::Finder::new(&needle);
   let mut cursor=0;
   while cursor<buf.len() {
     let Some(relative)=finder.find(&buf[cursor..]) else {break};
     let at=cursor+relative;
     if let Some(block)=p::decode_at(stream,buf,at,id){out.push(block);}
     cursor=at+1;
   }
 }
 out.sort_by_key(|b|b.offset);
 out
}
fn main()->anyhow::Result<()>{
 let mut args=std::env::args().skip(1);
 let source=args.next().expect("public RVT");
 let ids=args.map(|x|x.parse::<u32>()).collect::<Result<BTreeSet<_>,_>>()?;
 anyhow::ensure!(!ids.is_empty(),"empty IDs");
 let mut f=RevitFile::open(source)?;
 let streams=f.partition_stream_names();
 let mut inputs=Vec::new();
 for s in &streams{ inputs.push(f.inflated_partition(s)?); }
 let bytes=inputs.iter().map(|x|x.bytes().len()).sum::<usize>();
 let mut controls=0usize;
 // random and byte-overlap controls; positive blocks using observed decoder
 // framing with wholly synthetic owner/confirmation and strings.
 let mut random=23u64;
 for n in 0..100 {
   let count=32+(n*17%1024);
   let mut buf=vec![0;count];
   for b in &mut buf{random^=random<<13;random^=random>>7;random^=random<<17;*b=random as u8;}
   let wanted=BTreeSet::from([0,1,0x01000000,0x00010000,1024,9999]);
   anyhow::ensure!(candidate("synthetic",&buf,&wanted)==p::find_room_parameters("synthetic",&buf,&wanted));
   controls+=1;
 }
 for &id in &[1u32,0x01000000,0x00010000,1024,65535] {
   let mut b=vec![0;1200];
   for at in [1usize,620] {
     b[at..at+8].copy_from_slice(&u64::from(id).to_le_bytes());
     b[at+p::OWNER_CONFIRM_OFFSET..at+p::OWNER_CONFIRM_OFFSET+8].copy_from_slice(&u64::from(id).to_le_bytes());
     b[at+p::LEVEL_OFFSET..at+p::LEVEL_OFFSET+8].copy_from_slice(&1u64.to_le_bytes());
     let k=at+p::NUMBER_LENGTH_OFFSET;b[k..k+4].copy_from_slice(&1u32.to_le_bytes());b[k+4..k+6].copy_from_slice(&49u16.to_le_bytes());
     let n=k+6+p::NAME_GAP_AFTER_NUMBER;b[n..n+4].copy_from_slice(&1u32.to_le_bytes());b[n+4..n+6].copy_from_slice(&65u16.to_le_bytes());
   }
   // second block would exceed length; truncate or corrupt controls safely below.
   let ids=BTreeSet::from([id,0]); 
   for end in [0,7,500,560,1199,1200] {
     let a=p::find_room_parameters("synthetic",&b[..end],&ids);
     let c=candidate("synthetic",&b[..end],&ids);
     anyhow::ensure!(a==c,"synthetic mismatch");
     if end==1200 { anyhow::ensure!(a.len()==2,"positive control not exercised"); }
     controls+=1;
   }
 }
 let mut counts=0;
 let mut reference=Vec::new();
 for (s,buf) in streams.iter().zip(&inputs){
   let a=p::find_room_parameters(s,buf.bytes(),&ids);let b=candidate(s,buf.bytes(),&ids);
   anyhow::ensure!(a==b,"actual mismatch");counts+=a.len();reference.push(a);
 }
 let mut pairs=Vec::new();
 for order in [[false,true],[true,false],[false,true],[true,false]] {
   let mut times=[0.0,0.0];
   for b in order {
     let start=Instant::now();
     for (idx,(s,buf)) in streams.iter().zip(&inputs).enumerate(){
       let v=if b {candidate(s,buf.bytes(),&ids)} else {p::find_room_parameters(s,buf.bytes(),&ids)};
       anyhow::ensure!(v==reference[idx],"repeat mismatch");
     }
     times[usize::from(b)]=start.elapsed().as_secs_f64()*1000.;
   }
   pairs.push(times);
 }
 println!("{{\"owners\":{},\"partitions\":{},\"bytes\":{},\"matched_blocks\":{},\"synthetic_controls\":{},\"paired_ms\":{:?}}}",ids.len(),streams.len(),bytes,counts,controls,pairs);
 Ok(())
}
