use rvt::{RevitFile, walker::{iter_elements, InstanceField}};
use rvt::research::partition_ifc_export_overrides as ieo;
use rvt::research::partition_schema_mvp as mvp;
use serde_json::json;
fn main() -> Result<(),Box<dyn std::error::Error>> {
 let path=std::env::args().nth(1).ok_or("path")?;
 let mut rf=RevitFile::open(&path)?;
 let rel=rf.basic_file_info()?.version;
 let declared=rvt::elem_table::declared_ids(&rvt::elem_table::parse_records(&mut rf)?);
 let params=ieo::scan_export_parameters(&mut rf,rel,&declared)?;
 let mut all=vec![];
 let mut raw=vec![];
 let target=[315926u32,315934,315941,316045,316053,316060,315441,316926,316933,316940,316947,315437];
 for stream in rf.partition_stream_names() {
     let buf=rf.inflated_partition(&stream)?;
     for (start,obj) in rf.partition_data_objects(&stream)?.iter() {
       if !target.contains(&obj.element_id) {continue}
       let Some(verified)=rvt::research::partition_room_parameters::verified_data_object(buf.bytes(),*start) else {continue};
       if &verified!=obj {continue}
       let payload=&buf.bytes()[start+20..obj.end];
       for key in [ieo::IFC_EXPORT_ELEMENT_AS,ieo::IFC_EXPORT_PREDEFINEDTYPE,ieo::IFC_EXPORT_ELEMENT_TYPE_AS,ieo::IFC_EXPORT_PREDEFINEDTYPE_TYPE] {
        let keybytes=key.to_le_bytes();
        for j in 0..payload.len().saturating_sub(12) {
         if payload[j..j+8]!=keybytes {continue}
         let n=u32::from_le_bytes(payload[j+8..j+12].try_into().unwrap()) as usize;
         if n==0||n>64||j+12+n*2>payload.len(){continue}
         let units=payload[j+12..j+12+n*2].chunks_exact(2).map(|b|u16::from_le_bytes([b[0],b[1]])).collect::<Vec<_>>();
         let Ok(value)=String::from_utf16(&units) else {continue};
         if value.chars().all(|c|c.is_ascii_alphanumeric()||c=='.'||c=='_'||c==' ') {
          raw.push(json!({"stream":stream,"owner":obj.element_id,"parameter":key,"object_start":start,"offset":start+20+j,"value":value}));
         }
        }
       }
     }
 }

 for e in iter_elements(&mut rf)? {
   let Some(id)=e.id else {continue};
   let tid=e.fields.iter().find_map(|(name,v)|match v {
     InstanceField::ElementId{id,..} if name==mvp::TYPE_ID_FIELD=> Some(*id),_=>None,
   });
   let own=params.get(&id);
   let tp=tid.and_then(|id|params.get(&id));
   let effective=own.cloned().unwrap_or_default().effective_export_as(tp);
   let relevant=e.class=="StructuralFoundation" || effective.as_deref().is_some_and(|s|s.eq_ignore_ascii_case("IfcRampFlight"));
   if relevant {
     let fields=e.fields.iter().filter(|(k,_)| [mvp::REVIT_CLASS_FIELD,mvp::NATIVE_RECORD_CLASS_FIELD,mvp::TYPE_ID_FIELD,mvp::TYPE_NAME_FIELD,mvp::IFC_EXPORT_AS_FIELD,mvp::IFC_PREDEFINED_TYPE_FIELD].contains(&k.as_str())).map(|(k,v)|(k.clone(),format!("{v:?}"))).collect::<Vec<_>>();
     all.push(json!({"id":id,"class":e.class,"type_id":tid,"own":own,"type_parameters":tp,"effective":effective,"fields":fields}));
   }
 }
 println!("{}",serde_json::to_string_pretty(&json!({"release":rel,"raw_checksum_verified":raw,"all_relevant":all,"unread_streams":rf.unread_streams().len()}))?);
 Ok(())
}
