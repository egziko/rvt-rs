use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::{native_document::{self,Options},graph_value::Fv,partition_ifc_export_overrides};
use serde_json::json;
use std::collections::{BTreeSet,BTreeMap};
fn id(v:&Fv)->Option<i64>{v.as_i64().or_else(||v.get("m_id").and_then(id)).or_else(||v.get("m_id64").and_then(id))}
fn fields(_: &str)->Option<&'static[&'static str]>{Some(&["m_id","m_masterSymbolId","m_pInstanceInfo","m_symbolId","m_familyId","m_masterId","m_categoryId","m_name","m_paramId","m_params","m_paramSet","m_str","m_value","m_int","m_elemId","m_instance","m_reporting","m_oExpression","m_pParamValueSetAString","m_pAStringParams","m_pFamilyParams","m_familyParams"])}
fn main()->Result<()>{
 let args:Vec<_>=std::env::args().collect();ensure!(args.len()==3,"args");
 let ids:BTreeSet<u64>=serde_json::from_str(&std::fs::read_to_string(&args[2])?)?;
 ensure!(ids.len()<=8000&&!ids.is_empty(),"scope");
 let mut rf=RevitFile::open(&args[1])?;let ver=rf.layout_release()?;ensure!(ver==2024&&rf.basic_file_info()?.version==2024,"ver");
 let decl=rvt::elem_table::declared_ids(&rvt::elem_table::parse_records(&mut rf)?);
 let scan=partition_ifc_export_overrides::scan_export_parameters(&mut rf,ver,&decl)?;
 let classes:BTreeSet<String>=["FamilyInstance","FamilySymbol","Family"].into_iter().map(str::to_owned).collect();
 let opts=Options{selected_ids:ids.clone(),selected_classes:["FamilySymbol","Family"].into_iter().map(str::to_owned).collect(),graph_classes:Some(classes),graph_fields:Some(fields),channels:BTreeSet::from([102]),record_extras:true,keep_body:true,..Default::default()};
 let mut count=BTreeMap::new();
 let summary=native_document::extract_graphs(&mut rf,&opts,|r|{
   let n=r.identity.element_id; *count.entry(n).or_insert(0usize)+=1;
   let scanrow=u32::try_from(n).ok().and_then(|n|scan.get(&n));
   let mut row=json!({"kind":"owner","id":n,"class":r.class_name,"status":r.status,"selected":ids.contains(&n),"channel":r.channel,
      "raw_body_sha256":r.source.body_sha256,"native_guid":rvt::research::native_metadata::derive_default_ifc_guid(&r.identity.unique_id).ok(),"scanner":scanrow});
   if let Some(g)=r.graph.as_ref(){
     let root=&g.objects[0];
     row["root_id"]=json!(root.fields.get("m_id").and_then(id));row["root_class"]=json!(root.class_name);
     for field in ["m_masterSymbolId","m_familyId","m_masterId","m_categoryId"]{row[field]=json!(root.fields.get(field).and_then(id));}
     row["names"]=json!(g.objects.iter().filter(|o|matches!(o.class_name.as_str(),"Family"|"SymbolInfo")).filter_map(|o|o.fields.get("m_name").and_then(Fv::as_str)).collect::<Vec<_>>());
     let infos:Vec<_>=g.objects.iter().enumerate().filter(|(_,o)|o.class_name=="InstanceInfo").collect();
     let pointer= root.fields.get("m_pInstanceInfo").and_then(|p|p["offset"].as_u64());
     let info_edge= pointer.and_then(|p|{let mut es=g.edges.iter().filter(|e|e.source_object_index==0&&e.pointer_offset==p as usize);let e=es.next()?;es.next().is_none().then_some(e.target_object_index)});
     row["drawn_id"]=json!(if infos.len()==1&&info_edge==Some(infos[0].0){infos[0].1.fields.get("m_symbolId").and_then(id)}else{None});
     let mut slots=Vec::new();
     for (i,o) in g.objects.iter().enumerate(){
        for member in ["m_params","m_paramSet"] {
           if let Some(list)=o.fields.get(member).and_then(Fv::as_array){
             for v in list { if let Some(k)=v.get("m_paramId").and_then(id) {if (-1019017..=-1019014).contains(&k){
                 slots.push(json!({"object":i,"class":o.class_name,"key":k,"slot":v,"direct_edges":g.edges.iter().filter(|e|e.source_object_index==0&&e.target_object_index==i).map(|e|e.pointer_offset).collect::<Vec<_>>() }));
             }}}
           }
        }
     }
     row["slots"]=json!(slots);
   }
   // Raw current body only: textual framing independent, do not confuse unframed hits with ownership.
   let mut hits=Vec::new();
   if let Some(b)=r.body.as_ref(){
     for k in -1019017_i64..=-1019014 { for p in 0..b.len().saturating_sub(7) {
        if b[p..p+8]!=k.to_le_bytes(){continue}
        let text=|at:usize|->Option<String>{let len=u32::from_le_bytes(b.get(at..at+4)?.try_into().ok()?) as usize;if len==0||len>80{return None}let chars=b.get(at+4..at+4+2*len)?.chunks_exact(2).map(|v|u16::from_le_bytes(v.try_into().unwrap())).collect::<Vec<_>>();let s=String::from_utf16(&chars).ok()?;s.chars().all(|c|c.is_ascii_alphanumeric()||c=='.'||c=='_'||c==' '||c=='-'||c==':').then_some(s)};
        let mut vals=Vec::new();
        if let Some(v)=text(p+8){vals.push(("after",v));}
        if let Some(end)=p.checked_sub(20){if b[end..p]==[0u8;12].into_iter().chain([255u8;8]).collect::<Vec<_>>(){for n in 1..=80 {if let Some(at)=end.checked_sub(4+2*n){if u32::from_le_bytes(b[at..at+4].try_into().unwrap())as usize==n{if let Some(s)=text(at){vals.push(("before",s));}}}}}}
        hits.push(json!({"key":k,"offset":p,"text":vals}));
     }}
   }
   row["raw_hits"]=json!(hits);
   println!("{}",row);Ok(())
 })?;
 println!("{}",json!({"kind":"summary","summary":summary,"unread_count":rf.unread_streams().len(),"declared":decl.len(),"scan_count":scan.len(),"duplicate_counts":count.values().filter(|&&x|x>1).count()}));
 Ok(())
}
