//! Pinned public M19 sink loaded-family document census. No geometry export.
//! Exact current root InstanceInfo/master-symbol -> FamilySymbol family links;
//! inspect the corresponding embedded documents, not unrelated family records.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options,extract_graphs};
use rvt::research::native_family_forms::family_records_at;
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail,pointer};
use serde_json::json;
use sha2::{Digest,Sha256};
use std::collections::{BTreeMap,BTreeSet};
use std::io::Read;
fn id(v:&Fv)->Option<u64>{
 if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&n|n>0);}
 ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(id))
}
fn main()->Result<()> {rvt::research::native_parametric_surface::m18_with_nurbs_source_probe(run)}
fn run()->Result<()> {
 let p=std::env::args().nth(1).context("usage: pinned_public_model.rvt")?;
 let mut file=std::fs::File::open(&p)?;let mut buf=[0u8;65536];let mut acc=Sha256::new();
 loop {let n=file.read(&mut buf)?;if n==0{break} acc.update(&buf[..n]);}
 let sha:String=acc.finalize().iter().map(|b|format!("{b:02x}")).collect();
 let roots:BTreeSet<u64>=match sha.as_str(){
  "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906"=>[1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816].into_iter().collect(),
  "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c"=>[1496176,1550897,1566651,1715502,1961431,1974894,1975382].into_iter().collect(),
  _=>anyhow::bail!("public fixture SHA mismatch")
 };
 let mut rf=RevitFile::open(&p)?;ensure!(rf.basic_file_info()?.version==2024&&rf.layout_release()?==2024,"release mismatch");
 println!("{}",json!({"kind":"header","model_sha256":sha,"roots":roots}));
 let mut symbols=BTreeSet::new();let mut root_seen=BTreeSet::new();let mut actual_links=BTreeSet::new();
 let opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([102,103]),record_extras:true,..Options::default()};
 extract_graphs(&mut rf,&opts,|r|{
  ensure!(root_seen.insert((r.identity.element_id,r.channel)),"duplicate root channel");
  ensure!(r.status=="complete_bounded_graph"&&r.diagnostic.is_none(),"incomplete root record");
  let g=r.graph.as_ref().context("root graph missing")?;
  let first=g.objects.first().context("empty root graph")?;
  let links:BTreeSet<u64>=if r.channel==102 {
   ensure!(first.class_name=="FamilyInstance","expected placed family instance");
   [id(&first.fields["m_masterSymbolId"])].into_iter().flatten().collect()
  } else {
   ensure!(first.class_name=="GElement","expected root graphics");
   g.objects.iter().filter(|o|o.class_name=="InstanceInfo").filter_map(|o|id(&o.fields["m_symbolId"])).collect()
  };
  ensure!(!links.is_empty(),"missing family symbol identity");
  symbols.extend(links.iter().copied());for &s in &links{actual_links.insert((r.identity.element_id,r.channel,s));}
  println!("{}",json!({"kind":"root_links","root":r.identity.element_id,"channel":r.channel,"hash":r.source.body_sha256,"symbols":links}));
  Ok(())
 })?;
 ensure!(root_seen.len()==roots.len()*2,"missing root channel inventory");
 let mut family_of=BTreeMap::new();
 let opts=Options{selected_ids:symbols.clone(),channels:BTreeSet::from([102]),record_extras:true,..Options::default()};
 extract_graphs(&mut rf,&opts,|r|{
  ensure!(r.status=="complete_bounded_graph"&&r.diagnostic.is_none(),"incomplete current symbol");
  let g=r.graph.as_ref().context("symbol graph missing")?;let first=g.objects.first().context("empty symbol graph")?;
  ensure!(first.class_name=="FamilySymbol","not a current family symbol");
  let family=id(&first.fields["m_familyId"]).context("missing family id")?;
  ensure!(family_of.insert(r.identity.element_id,family).is_none(),"duplicate symbol");
  println!("{}",json!({"kind":"symbol_family","symbol":r.identity.element_id,"family":family,"hash":r.source.body_sha256}));
  Ok(())
 })?;
 ensure!(family_of.keys().copied().collect::<BTreeSet<_>>()==symbols,"missing exact symbol owner mapping");
 let families:BTreeSet<u64>=family_of.values().copied().collect();
 let (records,places)=family_records_at(&mut rf,&families,&BTreeSet::new(),&(2024..=2024),None,true)?;
 ensure!(rf.unread_streams().is_empty(),"unread stream");
 for &family in &families {
  let Some(rs)=records.get(&family) else{
   println!("{}",json!({"kind":"family","family":family,"present":false}));continue
  };
  let mut census=BTreeMap::<&str,usize>::new();
  let mut shapes=BTreeMap::<&str,usize>::new();
  let mut by_key=BTreeMap::<(u64,String),usize>::new();
  let mut import_ids=BTreeSet::new();let mut graphic_by_id=BTreeMap::new();let mut import_data_present=BTreeMap::new();
  for (record,g) in rs{
   let root=g.objects.first().context("empty family graph")?;
   if root.class_name=="MasterImportSymbol" {ensure!(import_ids.insert(*record),"duplicate master import symbol"); import_data_present.insert(*record,root.fields["m_pImportData"]["pointer_token"].as_u64().context("import data pointer token")?!=0);}
   if root.class_name=="GElement" {ensure!(graphic_by_id.insert(*record,g).is_none(),"duplicate current family-local graphics record");}
  }
  let resolver=|id:u64|graphic_by_id.get(&id).copied();
  for &record in &import_ids {
   let Some(g)=resolver(record) else {println!("{}",json!({"kind":"family_import_decode","family":family,"symbol":record,"missing_graphics":true}));continue};
   let selected=select_graphics_with_resolver_at_detail(g,&resolver,3);
   let decoded=graphics_with_resolver_at_detail(g,&resolver,3);
   let mut all_faces=BTreeSet::new();let mut shapes=Vec::new();let mut valid=true;
   for c in &selected.selected {
    let owner=c.source_owner_id.unwrap_or(record);let owner_graph=resolver(owner).context("family-local selected owner absent")?;
    let obj=&owner_graph.objects[c.object_index];
    if obj.class_name=="Geometry" {
     let f=obj.fields["m_pFaces"].as_array().context("import geometry faces")?;
     for ptr in f {
      let fi=pointer(owner_graph,c.object_index,ptr)?.context("null import face")?;
      let fo=&owner_graph.objects[fi];ensure!(fo.class_name=="Face","bad import face class");
      let tag=fo.fields["m_GInfo"]["m_tag"].as_i64().context("tag")?;
      ensure!(all_faces.insert((owner,c.object_index,tag)),"duplicate import face");
     }
     shapes.push(json!({"owner":owner,"carrier":c.object_index,"faces":f.len(),"matrix":c.world_transform}));
    } else {valid=false}
   }
   let mut have=BTreeSet::new();
   for p in &decoded.primitives {
    valid &= have.insert((p.source_owner_id.unwrap_or(record),p.object_index,p.face_tag))&&p.regions.is_empty()&&!p.vertices.is_empty()&&!p.triangles.is_empty();
   }
   let complete=valid&&!all_faces.is_empty()&&all_faces==have&&selected.diagnostics.is_empty()&&decoded.diagnostics.is_empty()&&decoded.unbounded_faces==0&&decoded.empty_trim_faces==0;
   println!("{}",json!({"kind":"family_import_decode","family":family,"symbol":record,"selected_shapes":shapes,
     "all_faces":all_faces.len(),"decoded_faces":have.len(),"complete":complete,
     "triangles":decoded.primitives.iter().map(|p|p.triangles.len()).sum::<usize>(),
     "unbounded":decoded.unbounded_faces,"empty_trim":decoded.empty_trim_faces,"diagnostics":decoded.diagnostics,"traversal_diagnostics":selected.diagnostics,
     "import_data_pointer_present":import_data_present[&record]}));
   // Source-local candidate arrays only; no instance mapping or body claim.
   if complete {
    for p in &decoded.primitives{
     println!("{}",json!({"kind":"family_import_primitive","family":family,"symbol":record,
       "carrier":p.object_index,"tag":p.face_tag,"vertices":p.vertices,"triangles":p.triangles,
       "coordinate_frame":"embedded family document feet"}));
    }
   }
  }
  for (record,g) in rs{
   let first=g.objects.first().context("empty family record")?;
   *census.entry(first.class_name.as_str()).or_default()+=1;
   *by_key.entry((*record,first.class_name.clone())).or_default()+=1;
   let mut shape_rows=Vec::new();
   for (i,o) in g.objects.iter().enumerate(){
    let class=o.class_name.as_str();
    if class=="Geometry"||class=="GPolyMesh"||class.contains("FacetedTopology")||class.contains("Tessell")||class.contains("TriangleMesh")||class.contains("Solid") {
     *shapes.entry(class).or_default()+=1;
     shape_rows.push(json!({"index":i,"class":class,"fields":o.fields.as_object().context("shape fields")?.keys().collect::<Vec<_>>(),
      "face_count":o.fields.get("m_pFaces").and_then(Fv::as_array).map(|a|a.len()),
      "points":o.fields.get("m_pointsArr").and_then(Fv::as_array).map(|a|a.len()),
      "facets":o.fields.get("m_facetsArr").and_then(Fv::as_array).map(|a|a.len())}));
    }
   }
   if !shape_rows.is_empty()||matches!(first.class_name.as_str(),"FreeFormElement"|"ExtrusionElem"|"SweepElem"|"RevolutionElem"|"BlendElem"|"SweptBlendElem"|"ImportInstance"|"MasterImportSymbol"|"FamilyInstance"|"Family"|"FamilySymbol"){
    let mut fields=Vec::new();let mut class_counts=BTreeMap::<&str,usize>::new();
    for (i,o) in g.objects.iter().enumerate(){
     *class_counts.entry(o.class_name.as_str()).or_default()+=1;
     if matches!(first.class_name.as_str(),"MasterImportSymbol"|"FamilySymbol"|"FamilyInstance") {
      fields.push(json!({"index":i,"class":o.class_name,"fields":o.fields.as_object().map(|x|x.iter().map(|(key,value)|{
       let v=if let Some(a)=value.as_array(){json!({"array_length":a.len()})} else if value.as_object().is_some(){json!({"object_fields":value.as_object().unwrap().keys().collect::<Vec<_>>()})} else if let Some(x)=value.as_str(){json!({"string_length":x.len()})} else {json!(value)};
       (key,v)
      }).collect::<BTreeMap<_,_>>())}));
     }
    }
    println!("{}",json!({"kind":"family_record","family":family,"record":record,"class":first.class_name,
     "last_copy_location":places.get(&(family,*record)),
     "root_fields":first.fields.as_object().context("root fields")?.keys().collect::<Vec<_>>(),
     "shapes":shape_rows,"object_count":g.objects.len(),"class_counts":class_counts,"field_census":fields}));
   }
  }
  println!("{}",json!({"kind":"family","family":family,"present":true,"decoded_records":rs.len(),"census":census,"shape_counts":shapes,
    "duplicate_record_class_copies":by_key.values().filter(|&&n|n>1).count()}));
 }
 Ok(())
}
