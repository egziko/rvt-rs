use std::{io::{Cursor,Read},fs,collections::BTreeSet};
fn main(){
 let args:Vec<_>=std::env::args().collect();
 let mut orig=cfb::CompoundFile::open_strict(Cursor::new(fs::read(&args[1]).unwrap())).or_else(|_|cfb::CompoundFile::open(Cursor::new(fs::read(&args[1]).unwrap()))).unwrap();
 let mut clean=cfb::CompoundFile::open_strict(Cursor::new(fs::read(&args[2]).unwrap())).unwrap();
 let roots=|f:&cfb::CompoundFile<Cursor<Vec<u8>>>|f.walk().filter(|e|e.is_stream()).map(|e|e.path().to_path_buf()).collect::<BTreeSet<_>>();
 let names=roots(&orig);let out=roots(&clean);
 let pad=std::path::PathBuf::from("/Padding");
 assert!(!names.contains(&pad));assert_eq!(out.difference(&names).cloned().collect::<Vec<_>>(),vec![pad]);
 let mut bytes=0usize;
 for p in &names{
  let mut a=vec![];let mut b=vec![];
  orig.open_stream(p).unwrap().read_to_end(&mut a).unwrap();
  clean.open_stream(p).unwrap().read_to_end(&mut b).unwrap();
  assert_eq!(a,b);bytes+=a.len();
 }
 println!("{{\"source_native_streams\":{},\"source_stream_bytes_exact\":{},\"clean_streams\":{},\"added_padding_bytes\":{}}}",names.len(),bytes,out.len(),16<<20);
}
