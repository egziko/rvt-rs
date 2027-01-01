//! Local bounded current owner graph dump (raw IDs and coordinate fields; never publish stdout).
use std::collections::BTreeSet;
use rvt::{RevitFile,research::native_document::{self,Options}};
fn main()->anyhow::Result<()> {
 let mut args=std::env::args().skip(1);let p=args.next().unwrap();let ids:BTreeSet<u64>=args.map(|s|s.parse().unwrap()).collect(); let mut f=RevitFile::open(p)?;
 anyhow::ensure!(!ids.is_empty() && ids.len()<=64,"bounded explicit selection");
 anyhow::ensure!(f.basic_file_info()?.version==2025 && f.layout_release()?==2025,"measured scope Revit 2025");
 let opt=Options{selected_ids:ids.clone(),channels:BTreeSet::from([102]), releases:2025..=2025, max_graph_objects:1024,max_graph_values:20_000,..Default::default()};
 let summary=native_document::extract_graphs(&mut f,&opt,|r|{ let graph=r.graph.as_ref(); println!("{}",serde_json::json!({"id":r.identity.element_id,"class":r.class_name,"status":r.status,"channel":r.channel,"default_guid":rvt::research::native_metadata::derive_default_ifc_guid(&r.identity.unique_id).ok(),"edges":graph.map(|g|&g.edges),"objects": graph.map(|g|g.objects.iter().map(|o|serde_json::json!({"class":o.class_name,"token":o.token,"class_tag":o.class_tag,"fields":o.fields})).collect::<Vec<_>>())}));Ok(())})?;
 eprintln!("{}",serde_json::to_string(&summary)?); Ok(())
}
