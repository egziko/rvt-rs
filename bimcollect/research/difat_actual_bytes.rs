#[path="difat-strict/src/difat.rs"] mod difat;
use std::fs;
fn main(){
 let root=std::env::args().nth(1).unwrap();
 let clean=fs::read(format!("{root}/clean/synthetic.rvt")).unwrap();
 let mut count=0;
 for dir in fs::read_dir(&root).unwrap(){
  let d=dir.unwrap();let label=d.file_name();let label=label.to_str().unwrap();
  let before=fs::read(d.path().join("synthetic.rvt")).unwrap();
  let mut after=before.clone();difat::end_chain(&mut after);
  if label=="repairable"{assert!(before!=after&&after==clean);}else{assert_eq!(before,after,"{label}");}
  count+=1;
 }
 println!("all {count} real synthetic CFB exact byte controls pass");
}
