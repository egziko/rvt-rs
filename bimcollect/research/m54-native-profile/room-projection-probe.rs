use std::{collections::BTreeSet,time::Instant};
use rvt::{RevitFile,research::native_document::{self,Options}};
fn fields(_: &str)->Option<&'static [&'static str]> { Some(&["m_id","m_height"]) }
fn run(file:&mut RevitFile,ids:&BTreeSet<u64>,project:bool)->anyhow::Result<(Vec<serde_json::Value>,usize,usize,f64)> {
 let opts=Options {selected_ids:ids.clone(),graph_fields:if project {Some(fields)}else{None},..Options::default()};
 let start=Instant::now();
 let mut rows=Vec::new();
 let summary=native_document::extract_graphs(file,&opts,|record|{
    let graph=record.graph.as_ref().map(|graph|{
       let faces=graph.objects.iter().filter(|o|o.class_name=="Face").count();
       let height=graph.objects.iter().find(|o|o.class_name=="RoomElem")
         .and_then(|o|o.fields.get("m_height")).and_then(|v|v.as_f64())
         .filter(|h|h.is_finite()&&*h>0.0).map(f64::to_bits);
       let classes:Vec<_>=graph.objects.iter().map(|o|(&o.class_name,o.class_tag,o.start,o.fields_end,o.token)).collect();
       serde_json::json!({"consumed":graph.consumed_bytes,"classes":classes,"edges":graph.edges,"faces":faces,"height_bits":height})
    });
    rows.push(serde_json::json!({"id":record.identity.element_id,"status":record.status,"diagnostic":record.diagnostic,"graph":graph}));
    Ok(())
 })?;
 let elapsed=start.elapsed().as_secs_f64()*1000.;
 Ok((rows,summary.complete_graph_records,summary.unsupported_graph_records,elapsed))
}
fn main()->anyhow::Result<()> {
 let mut args=std::env::args().skip(1);let path=args.next().expect("fixture");
 let ids=args.map(|x|x.parse::<u64>()).collect::<Result<BTreeSet<_>,_>>()?;
 anyhow::ensure!(!ids.is_empty(),"no room IDs");
 let mut f=RevitFile::open(path)?;
 let a=run(&mut f,&ids,false)?;
 let b=run(&mut f,&ids,true)?;
 anyhow::ensure!((&a.0,a.1,a.2)==(&b.0,b.1,b.2),"projected graph differs");
 let mut pairs=Vec::new();let mut faces=0usize;
 for row in &a.0 {faces+=row["graph"]["faces"].as_u64().unwrap_or(0) as usize;}
 for order in [[false,true],[true,false],[false,true],[true,false]] {
    let mut times=[0.0,0.0];
    for projected in order {
       let result=run(&mut f,&ids,projected)?;
       anyhow::ensure!((&result.0,result.1,result.2)==(&a.0,a.1,a.2),"repeated projection differs");
       times[usize::from(projected)]=result.3;
    }
    pairs.push(times);
 }
 println!("{{\"owners\":{},\"records\":{},\"complete\":{},\"refused\":{},\"faces\":{},\"warmup_full_ms\":{},\"warmup_projected_ms\":{},\"pairs_ms\":{:?}}}",ids.len(),a.0.len(),a.1,a.2,faces,a.3,b.3,pairs);
 Ok(())
}
