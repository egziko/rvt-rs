//! Standalone review-only identity alias evidence, starting with 2024 only.
//! No IFC writer, source edit, or change to existing export GUID policy.
use anyhow::{Context,Result,ensure};
use rvt::RevitFile;
use rvt::research::{native_document::{self,Options},native_metadata::derive_default_ifc_guid,revit_global_ids,partition_ifc_export_overrides};
use serde_json::json;
use std::collections::{BTreeMap,BTreeSet};
use std::io::{self,Write};
const MAX_SELECTED:usize=20_000;
fn main()->Result<()>{
 let args:Vec<_>=std::env::args().collect();
 ensure!(args.len()==3,"RVT and JSON unique positive ElementId array required");
 let selected:Vec<u64>=serde_json::from_str(&std::fs::read_to_string(&args[2])?)?;
 ensure!(!selected.is_empty() && selected.len()<=MAX_SELECTED,"bounded requested product count");
 let ids:BTreeSet<u64>=selected.iter().copied().collect();
 ensure!(ids.len()==selected.len()&&ids.iter().all(|v|*v>0&&*v<=u32::MAX as u64),"duplicate/invalid requested id");
 let mut f=RevitFile::open(&args[1])?;
 let info=f.basic_file_info()?;
 let release=f.layout_release()?;
 ensure!(info.version==2024&&release==2024,"unmeasured source layout/release");
 let document=info.document_guid().context("document identity absent")?.to_owned();
 let recs=rvt::elem_table::parse_records(&mut f)?;
 let declared=rvt::elem_table::declared_ids(&recs);
 // Stored scanner is an independent DataObject reading, not an authority
 // until the current root's bounded parameter set also agrees.
 let legacy=revit_global_ids::revit_global_ids(&mut f);
 let scan=partition_ifc_export_overrides::scan_element_global_ids(&mut f,release,&declared);
 let legacy_ok=legacy.is_ok();let scanner_ok=scan.is_ok();
 let legacy=legacy.unwrap_or_default();let scanned=scan.unwrap_or_default();
 let mut current:BTreeMap<u64,Vec<serde_json::Value>>=BTreeMap::new();
 let s=native_document::extract_graphs(&mut f,&Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]),graph_classes:Some(BTreeSet::new()),releases:2024..=2024,..Default::default()},|r|{
  let i=r.identity.element_id;
  let ok=r.channel==102 && r.status=="element_base" && r.base.as_ref().is_some_and(|b|b.id==i as i64 && !b.moribund && !b.dummy && r.class_name.as_deref()==Some(b.class_name.as_str()));
  let g=if ok {derive_default_ifc_guid(&r.identity.unique_id).ok()}else{None};
  current.entry(i).or_default().push(json!({"base_owner_verified":ok,"native_class":r.class_name,"source_record_status":r.status,"current_partition":r.identity.partition_id,"native_default_ifc_guid":g,"native_unique_id":if ok{Some(r.identity.unique_id)}else{None}}));
  Ok(())
 })?;
 ensure!(s.unread_partitions.is_empty()&&f.unread_streams().is_empty(),"incomplete current source scan");
 ensure!(s.routed_to_unread_partitions.is_empty(),"requested owner routed to unread partition");
 // Independently reread exactly the current native root's string parameter
 // set for candidate stored own GUIDs detected by the DataObject scanner.
 let stored_ids:BTreeSet<u64>=ids.iter().filter(|i|scanned.contains_key(&(**i as u32))).copied().collect();
 let mut stored_witness:BTreeMap<u64,Vec<Option<String>>>=BTreeMap::new();
 if !stored_ids.is_empty(){
  let t=native_document::extract(&mut f,&Options{selected_ids:stored_ids.clone(),channels:BTreeSet::from([102]),releases:2024..=2024,record_extras:true,..Default::default()},|r|{
   let i=r.identity.element_id;
   let expected=scanned.get(&(i as u32));
   // parameter_sets emitted exclusively from actual owning root edges.
   let witness=(||{
    if r.status!="complete_bounded_graph"||r.channel!=102||r.source.body_sha256.len()!=64{return None}
    let source=r.graph.as_ref()?.objects.first()?;
    if source.fields.get("m_id")?.pointer("/m_id/m_id64")?.as_i64()!=Some(i as i64){return None}
    let md=r.saved_metadata.as_ref()?;
    let mut ps=md.parameter_sets.iter().flat_map(|p|p.parameters.iter().filter(|x|x.serialized_parameter_id==-1019000).map(move|q|(p,q)));
    let (set,p)=ps.next()?;
    if ps.next().is_some()||set.root_pointer_field!="m_pParamValueSetAString"||p.storage_type!="String"{return None}
    let v=p.raw_value.as_str()?;
    (Some(v)==expected.map(String::as_str)&&revit_global_ids::expand_ifc_guid(v).is_some()).then(||v.to_owned())
   })();
   stored_witness.entry(i).or_default().push(witness);Ok(())
  })?;
  ensure!(t.unread_partitions.is_empty()&&t.routed_to_unread_partitions.is_empty()&&f.unread_streams().is_empty(),"incomplete stored-owner verification");
 }
 let mut multiplicity:BTreeMap<&String,usize>=BTreeMap::new();for v in scanned.values(){*multiplicity.entry(v).or_default()+=1;}
 let duplicate_stored=multiplicity.values().filter(|v|**v>1).count();
 let mut out=io::BufWriter::new(io::stdout().lock());
 writeln!(out,"{}",json!({"kind":"summary","schema_version":1,"release":release,"document_guid":document,"requested":ids.len(),"declared_count":declared.len(),"legacy_map_count":legacy.len(),"legacy_reader_ok":legacy_ok,"stored_scanner_ok":scanner_ok,"stored_full_declared_count":scanned.len(),"stored_full_declared_duplicate_values":duplicate_stored,"stored_selected_count":stored_ids.len(),"unread_stream_count":f.unread_streams().len()}))?;
 for i in ids{
  let rows=current.remove(&i).unwrap_or_default();
  let stored_rows=stored_witness.remove(&i).unwrap_or_default();
  let unique_stored=if let [Some(v)] = stored_rows.as_slice(){if scanned.values().filter(|x|*x==v).count()==1{Some(v)}else{None}}else{None};
  writeln!(out,"{}",json!({"kind":"owner","id":i,"declared":declared.contains(&(i as u32)),"current_records":rows.len(),"current_owner":if rows.len()==1{Some(&rows[0])}else{None},"legacy_default_ifc_guid":legacy.get(&(i as u32)),"stored_scan_present":scanned.contains_key(&(i as u32)),"stored_owner_records":stored_rows.len(),"stored_own_ifc_guid":unique_stored}))?;
 }
 Ok(())
}
