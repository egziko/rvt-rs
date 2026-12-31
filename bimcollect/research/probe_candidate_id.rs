use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::{revit_global_ids,partition_ifc_export_overrides};
use std::collections::{BTreeSet};
use serde_json::json;
fn main()->Result<()> {
 let a:Vec<_>=std::env::args().collect();ensure!(a.len()==3,"arguments");
 let ids:BTreeSet<u32>=serde_json::from_str(&std::fs::read_to_string(&a[2])?)?;
 let mut f=RevitFile::open(&a[1])?;
 let info=f.basic_file_info()?;
 let release=f.layout_release()?;
 let recs=rvt::elem_table::parse_records(&mut f)?;
 let declared=rvt::elem_table::declared_ids(&recs);
 let hist=rvt::research::native_document::read_single(&mut f,"Global/History")?;
 let legacy_history_ok=revit_global_ids::EpisodeHistory::parse(&hist).is_some();
 let le=|at:usize|hist.get(at..at+4).map(|s|u32::from_le_bytes(s.try_into().unwrap()));
 let old_episode_count=le(0x0e);
 let old_skips=le(0x66);
 let old_list_count=old_skips.and_then(|v|le(0x6a+4*v as usize));
 let native=revit_global_ids::revit_global_ids(&mut f);
 let stored=partition_ifc_export_overrides::scan_element_global_ids(&mut f,release,&declared);
 let native_err=native.as_ref().err().map(ToString::to_string);
 let stored_err=stored.as_ref().err().map(ToString::to_string);
 let n=native.unwrap_or_default();let s=stored.unwrap_or_default();
 println!("{}",json!({"kind":"summary","doc_guid":info.document_guid(),"release":release,"legacy_records":recs.len(),"legacy_record_lengths":recs.iter().map(|r|r.raw.len()).collect::<BTreeSet<_>>(),"legacy_declared":declared.len(),"legacy_selected_in_declared":ids.intersection(&declared).count(),"history_bytes":hist.len(),"legacy_history_ok":legacy_history_ok,"old_episode_count":old_episode_count,"old_skips":old_skips,"old_list_count":old_list_count,"native_reader_count":n.len(),"stored_reader_count":s.len(),"native_error":native_err,"stored_error":stored_err,"unread_count":f.unread_streams().len()}));
 for id in ids { println!("{}",json!({"kind":"owner","id":id,"legacy_derived":n.get(&id),"stored":s.get(&id)})); }
 Ok(())
}
