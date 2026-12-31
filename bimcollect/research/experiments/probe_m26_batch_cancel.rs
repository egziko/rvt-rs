//! Hash native record emission in actual order, all graph/metadata fields,
//! and the independent native Summary. Emits no raw record or owner IDs.
//! Compile against the exact M26 feature rlib, run in separate processes
//! with RVT_PERF_NATIVE_WORKERS=1/2/4 and identical args; compare digest fields.
//! args: FILE CHANNEL graphs|extract full|projected [cancel_after|-] [ids.json|-]
use anyhow::{Result,bail,ensure};
use rvt::{RevitFile,research::native_document::{self,Options,Record}};
use sha2::{Digest,Sha256};
use serde::Serialize;
use serde_json::json;
use std::{io::{self,Write},collections::BTreeSet};

struct HashSink(Sha256);
impl Write for HashSink {
    fn write(&mut self, bytes: &[u8])->io::Result<usize>{
        self.0.update(bytes);
        Ok(bytes.len())
    }
    fn flush(&mut self)->io::Result<()> { Ok(()) }
}
fn finish(h:HashSink)->String{
    h.0.finalize().iter().map(|b|format!("{b:02x}")).collect()
}
fn digest(v:&impl Serialize)->Result<String>{
    let mut h=HashSink(Sha256::new());
    serde_json::to_writer(&mut h,v)?;
    Ok(finish(h))
}
fn projected(_: &str)->Option<&'static [&'static str]>{
    // Always include owner ID for channel 102's existing identity check.
    Some(&["m_id","m_pGeometry","m_pLocation","m_pParamDef"])
}
fn main()->Result<()> {
    let a:Vec<_>=std::env::args().collect();
    ensure!((5..=7).contains(&a.len()),"FILE CHANNEL graphs|extract full|projected [cancel_after|-] [ids.json|-]");
    let channel:u64=a[2].parse()?;
    ensure!(matches!(channel,102|103),"scope is native channels 102/103");
    let mode=a[3].as_str();ensure!(matches!(mode,"graphs"|"extract"),"unknown mode");
    let projection=a[4].as_str();ensure!(matches!(projection,"full"|"projected"),"unknown scope");
    let cancel=a.get(5).filter(|s|s.as_str()!="-").map(|s|s.parse::<usize>()).transpose()?;
    ensure!(cancel!=Some(0),"cancel_after must be positive");
    let ids:BTreeSet<u64>=match a.get(6).filter(|s|s.as_str()!="-"){
        Some(p)=>serde_json::from_reader(std::fs::File::open(p)?)?,
        None=>BTreeSet::new(),
    };
    let mut options=Options{
        channels:BTreeSet::from([channel]),selected_ids:ids,
        graph_fields:(projection=="projected").then_some(projected as native_document::GraphFields),
        keep_body:false,record_extras:false,..Default::default()
    };
    if let Ok(v)=std::env::var("M26_PROBE_GRAPH_LIMIT") {
        options.max_graph_values=v.parse()?;
        options.max_graph_objects=v.parse()?;
    }
    if let Ok(v)=std::env::var("M26_PROBE_GROUP_LIMIT") {
        options.max_group_bytes=v.parse()?;
    }
    options.keep_body=std::env::var("M26_PROBE_KEEP_BODY").as_deref()==Ok("1");
    options.record_extras=std::env::var("M26_PROBE_EXTRAS").as_deref()==Ok("1");
    let mut file=RevitFile::open(&a[1])?;
    let mut h=HashSink(Sha256::new());let mut count=0usize;
    let cancel_first_batch=std::env::var("M26_PROBE_CANCEL_FIRST_BATCH").as_deref()==Ok("1");
    let mut observed_batches=0usize;
    native_document::record_passes();
    let mut emit=|r:Record|->Result<()>{
        serde_json::to_writer(&mut h,&r)?;
        h.write_all(b"\n")?;
        count+=1;
        if cancel_first_batch {
            observed_batches+=native_document::take_passes().iter().filter(|p|p.kind=="parallel native graph batch").count();
            native_document::record_passes();
            if observed_batches>0 {bail!("M26 probe requested cancellation");}
        }
        if cancel==Some(count){bail!("M26 probe requested cancellation");}
        Ok(())
    };
    let result=if mode=="graphs"{
        native_document::extract_graphs(&mut file,&options,&mut emit)
    }else{
        native_document::extract(&mut file,&options,&mut emit)
    };
    let passes=native_document::take_passes();
    let workers=std::env::var("RVT_PERF_NATIVE_WORKERS").ok();
    let batches=observed_batches+passes.iter().filter(|p|p.kind=="parallel native graph batch").count();
    let (summary_hash,status)=match result{
        Ok(s)=>(Some(digest(&s)?),"completed".to_string()),
        Err(e)=>(None,e.to_string()),
    };
    let record_hash=finish(h);
    println!("{}",json!({"worker_request":workers,"channel":channel,"mode":mode,"projection":projection,
        "emitted_records":count,"ordered_record_sha256":record_hash,"summary_sha256":summary_hash,
        "status":status,"cancel_after":cancel,"parallel_batches":batches}));
    Ok(())
}
