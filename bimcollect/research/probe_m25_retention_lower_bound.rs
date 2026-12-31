use rvt::research::native_document::{self, Options};
use rvt::RevitFile;
use std::collections::BTreeMap;
fn never(_: &str) -> bool { false }
fn main()->anyhow::Result<()> {
 let a:Vec<String>=std::env::args().collect();
 anyhow::ensure!(a.len()==2,"source path required");
 let mut rf=RevitFile::open_with_limits(&a[1],rvt::cli::open_limits(None,None,false))?;
 let opts=Options{ releases:rvt::research::native_element_parameters::PARAMETER_RELEASES,definition_filter:Some(never),..Default::default()};
 let sum=native_document::extract(&mut rf,&opts, |_|Ok(()))?;
 let mut bytes=BTreeMap::new();
 bytes.insert("definitions",serde_json::to_vec(&sum.parameter_definitions)?.len());
 bytes.insert("unit_formats",serde_json::to_vec(&sum.unit_formats)?.len());
 bytes.insert("definition_diagnostics",serde_json::to_vec(&sum.definition_diagnostics)?.len());
 for key in ["bindings","family_categories","symbol_families"] { bytes.insert(key,serde_json::to_vec(&sum.parameter_binding_context[key])?.len()); }
 let total:usize=bytes.values().sum();
 let grouped:BTreeMap<(i64,i64),usize>={
    let mut g=BTreeMap::new();
    for v in sum.parameter_binding_context["bindings"].as_object().into_iter().flatten().map(|(_,v)|v) {
        *g.entry((v["category_id"].as_i64().unwrap(),v["elem_or_symbol"].as_i64().unwrap())).or_insert(0)+=1;
    } g
 };
 let sealed_lower=grouped.len()*2048;
 let lower=total*64+sealed_lower;
 println!("{}",serde_json::json!({"release":sum.revit_version,"definition_count":sum.parameter_definitions.len(),"serialized_lower_bound_bytes":total,"components":bytes,"sealed_group_count":grouped.len(),"sealed_proxy_lower_bound_bytes":sealed_lower,"retention_proxy_lower_bound_bytes":lower,"retention_proxy_budget_bytes":64*1024*1024,"budget_exceeded_proven":lower>64*1024*1024,"unread_partitions":sum.unread_partitions.len(),"selected_emitted":sum.emitted_records}));
 Ok(())
}
