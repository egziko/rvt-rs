//! Local explicit bounded source probe for the 2025 public room review.
//! This outputs native owner identifiers and local geometry: never publish stdout.
use std::collections::{BTreeMap,BTreeSet};
use rvt::{RevitFile,research::{native_document::{self,Options}, partition_room_boundaries as prb}};

fn main()->anyhow::Result<()> {
 let mut args=std::env::args().skip(1);
 let p=args.next().ok_or_else(||anyhow::anyhow!("MODEL.rvt required"))?;
 let ids=args.map(|s|s.parse::<u64>()).collect::<std::result::Result<BTreeSet<_>,_>>()?;
 anyhow::ensure!(!ids.is_empty()&&ids.len()<=64,"bounded explicit selection");
 let mut f=RevitFile::open(p)?;
 anyhow::ensure!(f.basic_file_info()?.version==2025 && f.layout_release()?==2025,"exact measured Revit 2025 scope");
 let opt=Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]),releases:2025..=2025,max_graph_objects:1024,max_graph_values:20_000,..Default::default()};
 let mut owners:BTreeMap<u64,Vec<(String,Option<f64>,String,Option<String>,Option<String>,u64,Option<String>,usize)>>=BTreeMap::new();
 let summary=native_document::extract_graphs(&mut f,&opt,|r|{
   let mut room=r.graph.as_ref().into_iter().flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="RoomElem");
   let h=room.next().and_then(|o|o.fields.get("m_height")).and_then(rvt::research::graph_value::Fv::as_f64);
   let root_room=r.graph.as_ref().and_then(|g|g.objects.first()).is_some_and(|o|o.class_name=="RoomElem");
   let h=h.filter(|_|root_room&&room.next().is_none());
   let faces=r.graph.as_ref().map(|g|g.objects.iter().filter(|o|o.class_name=="Face").count()).unwrap_or(0);
   owners.entry(r.identity.element_id).or_default().push((r.source.stream.clone(),h,r.status.clone(),r.class_name.clone(),r.diagnostic.clone(),r.channel,rvt::research::native_metadata::derive_default_ifc_guid(&r.identity.unique_id).ok(),faces));
   Ok(())
 })?;
 eprintln!("{}",serde_json::to_string(&summary)?);
 for id in ids {
   let Some(entries)=owners.get(&id) else {println!("{}",serde_json::json!({"id":id,"missing_owner":true}));continue};
   let [(stream,height,status,class,diagnostic,channel,guid,source_faces)] = entries.as_slice() else {println!("{}",serde_json::json!({"id":id,"owner_count":entries.len()}));continue};
   let raw=f.inflated_partition(stream)?;let bytes=raw.bytes();
   let headers=prb::solid_headers_for(bytes,&BTreeSet::from([id]));
   let mut solids=vec![];
   for &header in headers.get(&id).into_iter().flatten() {
      let direct=bytes.get(header+8..header+12)==Some(prb::ROOM_SOLID_TAG.as_slice());
      let faces=prb::solid_faces(bytes,header).into_iter().map(|x| serde_json::json!({"uv_box":x.uv_box,"origin":x.origin,"u":x.u,"v":x.v,"cylinder":x.cylinder.is_some()})).collect::<Vec<_>>();
      let topology=prb::solid_topology(bytes,header).map(|t| {
        let ff:Vec<_>=t.faces.iter().map(|(i,f)|serde_json::json!({"index":i,"face":f.map(|x|serde_json::json!({"uv_box":x.uv_box,"origin":x.origin,"u":x.u,"v":x.v,"cylinder":x.cylinder.is_some()}))})).collect();
        let ee:Vec<_>=t.edges.iter().map(|e|serde_json::json!({"faces":e.faces,"uv":e.uv})).collect();
        serde_json::json!({"faces":ff,"edges":ee})
      });
      solids.push(serde_json::json!({"direct_tag":direct,"faces":faces,"topology":topology}));
   }
   println!("{}",serde_json::json!({"id":id,"owner_count":entries.len(),"height":height,"status":status,"class":class,"diagnostic":diagnostic,"channel":channel,"guid":guid,"source_graph_faces":source_faces,"solids":solids}));
 }
 Ok(())
}
