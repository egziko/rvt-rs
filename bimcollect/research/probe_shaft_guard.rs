use anyhow::Result;
use rvt::RevitFile;
use rvt::elem_table;
use rvt::research::{partition_element_records as per,native_document as nd,element_record_plan_profiles as erpp,partition_beam_axes as axes};
use serde_json::json;
use std::collections::{BTreeSet,BTreeMap};
fn current_id(r:&elem_table::ElemRecord)->u32 {if r.raw.len()==40&&r.id_secondary!=0 {r.id_secondary}else{r.id_primary}}
fn main()->Result<()>{
 let a:Vec<_>=std::env::args().collect();
 let mut rf=RevitFile::open(&a[1])?;
 let table=elem_table::parse_records(&mut rf)?;
 let declared=elem_table::declared_ids(&table);
 println!("{}",json!({"stage":"table","records":table.len(),"ids":declared.len(),"widths":table.iter().map(|r|r.raw.len()).collect::<BTreeSet<_>>()}));
 let shafts=per::scan_category_records(&mut rf,2027,per::OST_SHAFT_OPENING,&declared)?;
 let rows=per::scan_category_records_multi(&mut rf,2027,&[per::OST_FLOORS,per::OST_SKETCH_LINES],&declared)?;
 let shaft_ids:BTreeSet<u32>=shafts.iter().map(|r|r.element_id).collect();
 println!("{}",json!({"stage":"shaft","ids":shaft_ids,"records":shafts.len()}));
 for shaft in shaft_ids {
  let sketches:Vec<_>=table.iter().filter(|r|r.owner_id==Some(shaft)).map(current_id).collect();
  println!("{}",json!({"stage":"sketch","count":sketches.len(),"ids":sketches}));
  for sketch in sketches {
    let curves:BTreeSet<u32>=table.iter().filter(|r|r.owner_id==Some(sketch)).map(current_id).collect();
    let hosts:BTreeSet<u32>=rows.iter().filter(|r|r.builtin_category==per::OST_FLOORS&&r.references.contains(&u64::from(shaft))&&r.references.contains(&u64::from(sketch))).map(|r|r.element_id).collect();
    println!("{}",json!({"stage":"selection","curves":curves,"hosts":hosts}));
    let ids:BTreeSet<u64>=hosts.iter().chain(&curves).copied().chain([shaft,sketch]).map(u64::from).collect();
    let mut route=BTreeMap::new();
    let summary=nd::extract_graphs(&mut rf,&nd::Options{selected_ids:ids.clone(),releases:2027..=2027,..Default::default()},|r|{
      println!("{}",json!({"stage":"graph","id":r.identity.element_id,"class":r.class_name,"owner":r.identity.owning_element_id,"status":r.status,"channel":r.channel,"stream":r.source.stream}));
      route.insert(r.identity.element_id,r.source.stream);
      Ok(())
    })?;
    println!("{}",json!({"stage":"summary","summary":summary}));
    let exact=|r:&&per::PartitionElementRecord| route.get(&u64::from(r.element_id)).is_some_and(|p|*p==r.stream);
    for r in shafts.iter().chain(&rows).filter(|r|ids.contains(&u64::from(r.element_id))).filter(exact) {
      println!("{}",json!({"stage":"frame","id":r.element_id,"category":r.builtin_category,"stream":r.stream,"exported":r.is_exported_instance(),"design_option":r.design_option,"has_volume":r.has_volume(),"owner_reference":r.owner_reference,"refs_has_shaft":r.references.contains(&u64::from(shaft)),"refs_has_sketch":r.references.contains(&u64::from(sketch)),"second_refs_has_sketch":r.second_references.contains(&u64::from(sketch)),"bbox":r.bbox_feet}));
    }
    let copies=erpp::sketch_curve_list_copies(&mut rf,2027,&curves);
    println!("{}",json!({"stage":"lists","copies":copies}));
    let lines=axes::scan_first_bounded_lines(&mut rf,2027,&curves)?;
    for (id,line) in lines {println!("{}",json!({"stage":"line","id":id,"start":line.start(),"end":line.end()}));}
  }
 }
 println!("{}",json!({"stage":"end","unread":rf.unread_streams().len()}));
 Ok(())
}
