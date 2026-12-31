use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{self,Options};
use serde_json::json;
use std::collections::BTreeSet;
fn main()->Result<()> {
    let a:Vec<_>=std::env::args().collect();
    ensure!(a.len()==3,"RVT and selected IDs");
    let ids:BTreeSet<u64>=serde_json::from_str(&std::fs::read_to_string(&a[2])?)?;
    ensure!(!ids.is_empty()&&ids.len()<=1000,"bounded selection");
    let mut f=RevitFile::open(&a[1])?;
    ensure!(f.basic_file_info()?.version==2027 && f.layout_release()?==2027,"2027 scope");
    let o=Options{selected_ids:ids, channels:BTreeSet::from([102]), record_extras:true, ..Default::default()};
    let summary=native_document::extract_graphs(&mut f,&o,|r|{println!("{}",serde_json::to_string(&r)?);Ok(())})?;
    println!("{}",json!({"summary":summary,"unread":f.unread_streams().len()}));Ok(())
}
