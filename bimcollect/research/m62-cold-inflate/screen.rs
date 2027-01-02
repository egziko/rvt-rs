use rvt::{RevitFile,compression};
use flate2::read::DeflateDecoder;
use std::{time::Instant,io::{self,Read,BufRead}};
#[derive(Clone,Copy,Debug)] struct SliceChunks<'a>{bytes:&'a [u8],pos:usize,end:usize}
impl<'a> SliceChunks<'a>{fn new(bytes:&'a [u8])->Self{Self{bytes,pos:0,end:0}}}
impl BufRead for SliceChunks<'_>{fn fill_buf(&mut self)->io::Result<&[u8]>{if self.pos==self.end{self.end=self.pos.saturating_add(32*1024).min(self.bytes.len());}Ok(&self.bytes[self.pos..self.end])}fn consume(&mut self,n:usize){self.pos=self.pos.saturating_add(n).min(self.end);}}
impl Read for SliceChunks<'_>{fn read(&mut self,buf:&mut [u8])->io::Result<usize>{let data=self.fill_buf()?;let n=data.len().min(buf.len());buf[..n].copy_from_slice(&data[..n]);self.consume(n);Ok(n)}}
fn decode_zero<'a>(data:&'a [u8],offset:usize,cap:usize,out:&mut Vec<u8>,dec:&mut flate2::bufread::DeflateDecoder<SliceChunks<'a>>)->Result<usize,ErrKind>{let h=compression::gzip_header_len(data,offset).ok_or(ErrKind::Head)?;dec.reset(SliceChunks::new(data.get(offset+h..).ok_or(ErrKind::Head)?));let base=out.len();let mut buf=[0u8;8192];loop{let n=dec.read(&mut buf).map_err(|_|ErrKind::Body)?;if n==0{break}if out.len()-base+n>cap{return Err(ErrKind::Limit)}out.extend_from_slice(&buf[..n]);}Ok(h+dec.total_in() as usize)}
#[derive(Debug,Clone,PartialEq,Eq)] enum ErrKind { Head, Body, Limit }
fn decode<'a>(data:&'a [u8], offset:usize, cap:usize, out:&mut Vec<u8>, decoder:&mut DeflateDecoder<&'a [u8]>, reuse:bool)->Result<usize,ErrKind>{
 let h=compression::gzip_header_len(data,offset).ok_or(ErrKind::Head)?;
 let body=data.get(offset+h..).ok_or(ErrKind::Head)?;
 if reuse{decoder.reset(body);}else{*decoder=DeflateDecoder::new(body);}
 let base=out.len(); let mut buf=[0u8;8192];
 loop{
  let n=decoder.read(&mut buf).map_err(|_|ErrKind::Body)?;
  if n==0{break}
  if out.len()-base+n>cap {return Err(ErrKind::Limit)}
  out.extend_from_slice(&buf[..n]);
 }
 Ok(h+decoder.total_in() as usize)
}
fn perform(data:&[u8], offsets:&[usize], mode:&str, cap:usize, aggregate:usize)->(Vec<u8>,Vec<(usize,usize,usize)>,usize,bool){
 let reuse=mode!="fresh"; let reserve=match mode {"reserve"=>data.len().saturating_mul(6).min(aggregate),"reserve8"=>data.len().saturating_mul(8).min(aggregate),"reserve64"=>(64*1024*1024).min(aggregate),_=>0};
 let mut concat=Vec::with_capacity(reserve);
 let mut members=Vec::new(); let mut over=0; let mut stopped=false;
 let mut decoder=DeflateDecoder::new(&[][..]); let mut zero=flate2::bufread::DeflateDecoder::new(SliceChunks::new(&[][..]));
 'outer: for batch in offsets.chunks(if mode.starts_with("parallel"){128}else{1}){
  let pre=if mode.starts_with("parallel") {
    let workers=if mode=="parallel2"{2}else{4};
    std::thread::scope(|scope|{
     let handles:Vec<_>=batch.chunks(batch.len().div_ceil(workers)).map(|offs| scope.spawn(move||{
      let mut dec=DeflateDecoder::new(&[][..]); let mut results=vec![];
      for &off in offs{
       let mut out=Vec::new();
       let result=decode(data,off,cap.min(256*1024),&mut out,&mut dec,true);
       if result.is_err(){out.clear();}
       results.push((off,result,out));
      }
      results
     })).collect();
     handles.into_iter().flat_map(|h|h.join().expect("worker")).collect::<Vec<_>>()
    })
  }else{batch.iter().map(|&x|(x,Err(ErrKind::Limit),Vec::new())).collect()};
  for (off,pre_result,pre_bytes) in pre{
    let start=concat.len();
    let got=match pre_result{
     Ok(c)=>{concat.extend_from_slice(&pre_bytes);Ok(c)}
     Err(ErrKind::Limit)=>if mode=="zero"{decode_zero(data,off,cap,&mut concat,&mut zero)}else{decode(data,off,cap,&mut concat,&mut decoder,reuse)},
     Err(e)=>Err(e)
    };
    match got {
     Ok(consumed)=>{if concat.len()>aggregate{concat.truncate(start);stopped=true;break 'outer;} members.push((off,consumed,concat.len()));},
     Err(e)=>{concat.truncate(start);if e==ErrKind::Limit{over+=1}}
    }
  }
 }
 concat.shrink_to_fit();
 (concat,members,over,stopped)
}
fn main(){
 let args:Vec<_>=std::env::args().collect(); let mut rf=RevitFile::open(&args[1]).unwrap(); let names=rf.partition_stream_names();
 let n=names.iter().max_by_key(|n|rf.stream_size(n)).unwrap(); let raw=rf.read_stream(n).unwrap(); let prep=compression::prepare_stream_for_inflate(n,&raw);
 let offsets=compression::find_gzip_offsets(&prep); let l=compression::InflateLimits::default();
 let t=Instant::now(); let (base,short)=compression::InflatedStream::from_stored_with_limits(n,&raw,l); eprintln!("reference {:?}",t.elapsed()); 
 for mode in args[2..].iter(){ let t=Instant::now(); let (bytes,rows,over,stopped)=perform(&prep,&offsets,mode,l.max_output_bytes,l.max_stream_total_bytes_for(raw.len()));let dur=t.elapsed();
 assert_eq!(bytes,base.bytes(),"bytes"); assert_eq!(rows.len(),base.chunk_count()); assert_eq!(over,short.members_over_limit);assert_eq!(stopped,short.stopped_at_total);
 for (i,((off,consumed,end),chunk)) in rows.iter().zip(base.chunks()).enumerate(){ assert_eq!(*end,base.chunk_ends()[i]);let (b,c)=base.member_at(*off).expect("offset"); assert_eq!(c,*consumed); assert_eq!(b,chunk);}
 println!("{mode} {}",dur.as_secs_f64());
 }
}
