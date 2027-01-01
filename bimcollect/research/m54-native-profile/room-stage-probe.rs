use std::{collections::{BTreeMap,BTreeSet},time::Instant};
use rvt::{RevitFile,walker::InstanceField,research::{partition_schema_mvp as m, partition_room_parameters as p,partition_room_boundaries as b}};
fn main()->anyhow::Result<()> {
 let mut f=RevitFile::open(std::env::args().nth(1).expect("public fixture"))?;
 let version=f.layout_release()?;
 let levels=m::level_element_ids(&mut f,version)?;
 let rooms=m::rooms_from_partition_category_records(&mut f,version,&levels)?;
 let ids:BTreeSet<u32>=rooms.iter().filter_map(|r|r.id).collect();
 let mut wanted:BTreeMap<String,BTreeSet<u64>>=BTreeMap::new();
 let mut boxes=Vec::new();
 for room in &rooms {
   let stream=room.fields.iter().find_map(|(n,v)| match v{InstanceField::String(s) if n=="m_source_stream"=>Some(s.clone()),_=>None});
   let Some((id,stream))=room.id.zip(stream) else{continue};
   wanted.entry(stream.clone()).or_default().insert(u64::from(id));
   let float=|wanted:&str| room.fields.iter().find_map(|(n,v)|match v{InstanceField::Float{value,..} if n==wanted=>Some(*value),_=>None});
   if let (Some(x),Some(y),Some(z),Some(dx),Some(dy),Some(dz))=(float("m_locationX"),float("m_locationY"),float("m_locationZ"),float("m_bboxWidth"),float("m_bboxDepth"),float("m_bboxHeight")){
      boxes.push((id,stream,[x-dx/2.,y-dy/2.,z,x+dx/2.,y+dy/2.,z+dz]));
   }
 }
 let mut result=Vec::new();
 // After the first call warms categories, native definitions and inflated buffers.
 for _ in 0..3 {
   let mut times=[0.0f64;7];
   let start=Instant::now();let _all=m::rooms_from_partition_category_records(&mut f,version,&levels)?;times[0]=start.elapsed().as_secs_f64()*1000.;
   let start=Instant::now();let _blocks=p::scan_room_parameters(&mut f,version,&ids)?;times[1]=start.elapsed().as_secs_f64()*1000.;
   let start=Instant::now();let _entries=p::scan_room_parameter_entries(&mut f,version,&ids);times[2]=start.elapsed().as_secs_f64()*1000.;
   let start=Instant::now();let _finish=p::scan_room_text_parameter(&mut f,version,&ids,p::ROOM_FINISH_FLOOR_PARAMETER);times[3]=start.elapsed().as_secs_f64()*1000.;
   let start=Instant::now();let mut solids=BTreeMap::new();
   for (stream,ids) in &wanted {let bytes=f.inflated_partition(stream)?;let headers=b::solid_headers_for(bytes.bytes(),ids);solids.insert(stream.clone(),(bytes,headers));}
   times[4]=start.elapsed().as_secs_f64()*1000.;
   let mut count=0;
   for (id,stream,box_) in &boxes {
     let (bytes,headers)=&solids[stream];let Some(headers)=headers.get(&u64::from(*id)) else{continue};
     let start=Instant::now();
     let walked=b::outline_of_solids_at(bytes.bytes(),headers,*box_,true);
     let walk=walked.is_some();
     let outline=walk||b::resolved_outline_of_solids_at(bytes.bytes(),headers,*box_,true).is_some()
         || (b::ROOM_SOLID_EDGES_REVIT_VERSIONS.contains(&version)&&b::edge_outline_of_solids_at(bytes.bytes(),headers,*box_,true).is_some());
     times[5]+=start.elapsed().as_secs_f64()*1000.;
     if outline {
       count+=1;let start=Instant::now();
       let _uneven=b::solids_are_uneven(bytes.bytes(),headers,*box_);
       if walk {let _prism=b::prism_of_solids(bytes.bytes(),headers,*box_);}
       times[6]+=start.elapsed().as_secs_f64()*1000.;
     }
   }
   result.push(serde_json::json!({"rooms":rooms.len(),"owners":ids.len(),"outlines":count,"ms":times}));
 }
 println!("{}",serde_json::to_string(&result)?);
 Ok(())
}
