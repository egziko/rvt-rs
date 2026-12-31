use anyhow::{Context,Result,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{self,Options};
use rvt::research::native_parameters::ObjectGraph;
use rvt::research::graph_value::Fv;
use serde_json::json;
use std::collections::BTreeSet;
use std::io::{self,Write};
fn fields(c:&str)->Option<&'static[&'static str]> { Some(match c {
    "RbsPipeCurve"|"RbsDuctCurve"=> &["m_id","m_idType","m_assocLevelId","m_idLevelStart","m_dOuterDiameter","m_dWidthOrDiameter","m_dHeight","m_vNormal","m_origin","m_dirVec","m_endParams"],
    "RbsPipeType"|"AbsDuctType"=> &["m_id","m_name"],
    _=> &["m_id"],
})}
fn unique<'a>(g:&'a ObjectGraph,c:&str)->Option<&'a rvt::research::native_parameters::GraphObject>{
 let mut v=g.objects.iter().filter(|o|o.class_name==c);let a=v.next()?; if v.next().is_some(){return None} Some(a)
}
fn finite(v:&Fv)->Option<f64>{v.as_f64().filter(|n|n.is_finite())}
fn triple(v:&Fv)->Option<[f64;3]>{ let a=v.as_array()?; if a.len()!=3{return None} Some([finite(&a[0])?,finite(&a[1])?,finite(&a[2])?])}
fn id(v:&Fv)->Option<i64>{v.pointer("/m_id/m_id64")?.as_i64()}
fn main()->Result<()>{
 let args:Vec<_>=std::env::args().collect();ensure!(args.len()==3,"RVT and exact selected ID file");
 let ids:BTreeSet<u64>=serde_json::from_str(&std::fs::read_to_string(&args[2])?)?;
 ensure!(!ids.is_empty()&&ids.len()<=8000,"bounded owner count");
 let mut file=RevitFile::open(&args[1])?;
 ensure!(file.basic_file_info()?.version==2024&&file.layout_release()?==2024,"wrong release");
 let classes:BTreeSet<String>=["RbsPipeCurve","RbsDuctCurve","RbsPipeType","AbsDuctType"].into_iter().map(str::to_owned).collect();
 let mut out=io::BufWriter::new(io::stdout().lock());
 let options=Options{selected_ids:ids.clone(),selected_classes:["RbsPipeType","AbsDuctType"].into_iter().map(str::to_owned).collect(),channels:BTreeSet::from([102]),graph_classes:Some(classes),graph_fields:Some(fields),record_extras:true,..Default::default()};
 let summary=native_document::extract_graphs(&mut file,&options,|r|{
  let owner=r.identity.element_id;
  let mut row=json!({"kind":"owner","id":owner,"class":r.class_name,"status":r.status,"channel":r.channel,"partition":r.identity.partition_id,"native_default_guid":rvt::research::native_metadata::derive_default_ifc_guid(&r.identity.unique_id).ok(),"selected":ids.contains(&owner),"raw_body_sha256":r.source.body_sha256});
  if let Some(b)=r.base.as_ref(){row["base_id"]=json!(b.id);row["base_moribund"]=json!(b.moribund);row["base_level_id"]=json!(b.associated_level_id);}
  if let Some(g)=r.graph.as_ref(){
    let root=g.objects.first().context("missing root")?;
    row["root_id"]=json!(root.fields.get("m_id").and_then(id));row["root_class"]=json!(root.class_name);
    if root.class_name=="RbsPipeCurve"||root.class_name=="RbsDuctCurve"{
      let line=unique(g,"GLine").and_then(|l|{
       let o=triple(l.fields.get("m_origin")?)?;let d=triple(l.fields.get("m_dirVec")?)?;
       let t=l.fields.get("m_endParams")?.as_array()?;if t.len()!=2{return None}
       let p=[finite(&t[0])?,finite(&t[1])?];
       let ends:[ [f64;3];2]=std::array::from_fn(|j|std::array::from_fn(|i|o[i]+d[i]*p[j]));
       ends.iter().flatten().all(|v|v.is_finite()).then_some(ends)
      });
      row["line_ends_ft"]=json!(line);row["type_id"]=json!(root.fields.get("m_idType").and_then(id));
      row["level_id"]=json!(root.fields.get("m_idLevelStart").and_then(id).or_else(||root.fields.get("m_assocLevelId").and_then(id)));
      row["diameter_ft"]=json!(unique(g,"PipeDomainDesignPropertyManager").and_then(|p|p.fields.get("m_dOuterDiameter")).and_then(finite));
      row["duct_width_ft"]=json!(g.objects.iter().filter_map(|p|p.fields.get("m_dWidthOrDiameter").and_then(finite)).collect::<Vec<_>>());
      row["duct_height_ft"]=json!(g.objects.iter().filter_map(|p|p.fields.get("m_dHeight").and_then(finite)).collect::<Vec<_>>());
    } else {
      let names:Vec<_>=g.objects.iter().filter_map(|o|o.fields.get("m_name").and_then(Fv::as_str)).collect();
      row["names"]=json!(names);
    }
  }
  writeln!(out,"{}",row)?;Ok(())
 })?;
 writeln!(out,"{}",json!({"kind":"summary","summary":summary,"unread_stream_count":file.unread_streams().len()}))?;
 Ok(())
}
