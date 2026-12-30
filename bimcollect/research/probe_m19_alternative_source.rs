//! M19 pinned public sink alternative detail/hidden/current data source census.
//! Source-only: report exact geometry alternatives, never copy reference vertices.
//! Raw output is local-only, selected public input SHA + exact occurrence selection.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs};
use rvt::research::native_graphics_traversal::{select_graphics_with_resolver_at_detail,select_graphics_including_hidden_at_detail,select_graphics_including_filtered_at_detail,select_rendered_assets_with_resolver_at_detail};
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail,pointer};
use serde_json::json;
use sha2::{Digest,Sha256};
use std::collections::{BTreeMap,BTreeSet};
use std::io::Read;
const OFFICE:&str="747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906";
const HOUSING:&str="b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c";
const O_IDS:&[u64]=&[1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816];
const H_IDS:&[u64]=&[1496176,1550897,1566651,1715502,1961431,1974894,1975382];
fn id(v:&Fv)->Option<u64>{
 if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&n|n>0);}
 ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(id))
}
fn main()->Result<()> {
 rvt::research::native_parametric_surface::m18_with_nurbs_source_probe(run)
}
fn run()->Result<()>{
 let args:Vec<String>=std::env::args().skip(1).collect();
 ensure!(args.len()==1,"usage: PUBLIC_PINNED_MODEL.rvt (all exact targets automatically)");
 let mut input=std::fs::File::open(&args[0])?;
 let mut sum=Sha256::new();let mut buf=[0u8;65536];
 loop {let n=input.read(&mut buf)?; if n==0{break} sum.update(&buf[..n]);}
 let sha:String=sum.finalize().iter().map(|b|format!("{b:02x}")).collect();
 let roots:BTreeSet<u64>=match sha.as_str(){OFFICE=>O_IDS,HOUSING=>H_IDS,_=>anyhow::bail!("public fixture SHA mismatch")}.iter().copied().collect();
 let mut rf=RevitFile::open(&args[0])?;
 let saved=rf.basic_file_info()?.version;let layout=rf.layout_release()?;
 let stream_census: Vec<_>=rf.stream_names().iter().map(|name|json!({"name":name,"stored_bytes":rf.stream_size(name)})).collect();
 ensure!(saved==2024 && layout==2024,"release/layout mismatch");
 let mut opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([102,103]),record_extras:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
 let mut records=BTreeMap::<(u64,u64),Record>::new();let mut attempted=BTreeSet::new();
 for depth in 0..=128{
  ensure!(!opts.selected_ids.is_empty(),"empty owner scan");
  attempted.extend(opts.selected_ids.iter().copied());ensure!(attempted.len()<=4096,"owner budget");
  extract_graphs(&mut rf,&opts,|r|{
   ensure!(matches!(r.channel,102|103),"unexpected record channel");
   let key=(r.identity.element_id,r.channel);ensure!(records.insert(key,r).is_none(),"duplicate current owner/channel");
   Ok(())
  })?;
  let needed:BTreeSet<_>=records.values().filter(|r|r.channel==103).filter_map(|r|r.graph.as_ref())
   .flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo")
   .filter_map(|o|id(&o.fields["m_symbolId"])).filter(|n|!attempted.contains(n)).collect();
  if needed.is_empty(){break} ensure!(depth<128,"symbol nesting budget");opts.selected_ids=needed;
 }
 ensure!(rf.unread_streams().is_empty(),"unread source stream");
 let resolver=|owner:u64| records.get(&(owner,103)).filter(|r|r.status=="complete_bounded_graph"&&r.diagnostic.is_none()&&r.source.body_sha256.len()==64)
  .and_then(|r|r.graph.as_ref()).filter(|g|g.objects.first().is_some_and(|o|o.class_name=="GElement"));
 println!("{}",json!({"kind":"header","model_sha256":sha,"roots":roots,"saved":saved,"layout":layout,
  "coordinate_frame":"world_feet","details":[1,2,3],"streams":stream_census, "hermite_switch":std::env::var_os("RVT_2085_HERMITE_RECOVERY").is_some(),
  "nurbs_switch":std::env::var("RVT_M18_DIRECT_NURBS_PROBE").as_deref()==Ok("1")}));
 for (&(owner,ch),r) in &records{
  let mut classes=BTreeMap::<&str,usize>::new();let mut shape_objects=Vec::new();let mut root_fields=Vec::new();
  if let Some(g)=r.graph.as_ref(){
   if let Some(first)=g.objects.first(){root_fields.extend(first.fields.as_object().context("root fields absent")?.keys().map(|s|s.to_string()));}
   for (i,o) in g.objects.iter().enumerate(){
    *classes.entry(&o.class_name).or_default()+=1;
    let c=o.class_name.as_str();
    if c=="Geometry"||c=="GPolyMesh"||c.contains("FacetedTopology")||c.contains("Tessell")||c.contains("TriangleMesh")||c.contains("Solid") {
     shape_objects.push(json!({"index":i,"class":c,"field_names":o.fields.as_object().context("shape fields absent")?.keys().collect::<Vec<_>>(),
      "face_count":o.fields.get("m_pFaces").and_then(Fv::as_array).map(|a|a.len()),
      "points":o.fields.get("m_pointsArr").and_then(Fv::as_array).map(|a|a.len()),
      "facets":o.fields.get("m_facetsArr").and_then(Fv::as_array).map(|a|a.len())}));
    }
   }
  }
  println!("{}",json!({"kind":"owner","owner":owner,"channel":ch,"owner_sha":r.source.body_sha256,"status":r.status,
   "class":r.class_name,"diagnostic":r.diagnostic,"root_fields":root_fields,"class_counts":classes,"shape_objects":shape_objects}));
 }
 for &root in &roots {
  let rr=records.get(&(root,103)).context("missing selected root record")?;
  let graph=resolver(root).context("missing complete selected root graph")?;
  for detail in [1,2,3] {
   let standard=select_graphics_with_resolver_at_detail(graph,&resolver,detail);
   let hidden=select_graphics_including_hidden_at_detail(graph,&resolver,detail);
   let filtered=select_graphics_including_filtered_at_detail(graph,&resolver,detail);
   let rendered=select_rendered_assets_with_resolver_at_detail(graph,&resolver,detail);
   let decoded=graphics_with_resolver_at_detail(graph,&resolver,detail);
   let mut all_faces=BTreeMap::<(u64,usize,i64),usize>::new();
   let mut carrier_keys=BTreeSet::new();let mut carrier_transforms=BTreeMap::new();
   let mut full=true;
   for s in &standard.selected {
    let owner=s.source_owner_id.unwrap_or(root);
    ensure!(carrier_keys.insert((owner,s.object_index)),"duplicate selected carrier");
    carrier_transforms.insert((owner,s.object_index),s.world_transform);
    let g=resolver(owner).context("unresolved selected owner")?;
    let o=&g.objects[s.object_index];
    let mut faces=Vec::new();
    if o.class_name=="Geometry" {
     for p in o.fields["m_pFaces"].as_array().context("faces absent")? {
      let fi=pointer(g,s.object_index,p)?.context("null face")?;
      let f=&g.objects[fi];ensure!(f.class_name=="Face","face class");
      let tag=f.fields["m_GInfo"]["m_tag"].as_i64().context("face tag")?;
      ensure!(all_faces.insert((owner,s.object_index,tag),fi).is_none(),"duplicate face tag");
      faces.push(json!({"face_index":fi,"tag":tag}));
     }
    } else { full=false; } // generic GPolyMesh leaf needs dedicated assigned-surface witness
    println!("{}",json!({"kind":"carrier","detail":detail,"root":root,"owner":owner,
      "owner_sha":records[&(owner,103)].source.body_sha256,"carrier":s.object_index,
      "class":o.class_name,"transform":s.world_transform,"hidden":s.hidden,"filtered":s.filtered,
      "face_count":faces.len(),"faces":faces}));
   }
   let mut primitives=Vec::new();let mut represented=BTreeSet::new();
   for p in &decoded.primitives {
    let owner=p.source_owner_id.unwrap_or(root);
    let key=(owner,p.object_index,p.face_tag);
    let valid=p.vertices.iter().flatten().all(|x|x.is_finite())&&p.triangles.iter().flatten().all(|&i|(i as usize)<p.vertices.len());
    ensure!(valid,"invalid primitive source array");
    full &= !p.hidden&&!p.filtered&&!p.vertices.is_empty()&&!p.triangles.is_empty()&&p.regions.is_empty()&&represented.insert(key);
    primitives.push(json!({"owner":owner,"carrier":p.object_index,"tag":p.face_tag,
     "vertices":p.vertices.len(),"triangles":p.triangles.len(),"regions":p.regions.len()}));
   }
   full &= !all_faces.is_empty()&&represented==all_faces.keys().copied().collect() && decoded.diagnostics.is_empty() && standard.diagnostics.is_empty()
      && decoded.unbounded_faces==0 && decoded.empty_trim_faces==0 && !decoded.has_collapsed_ruled_profile;
   let route=|name:&str,s:rvt::research::native_graphics_traversal::GraphicsSelection|->Result<serde_json::Value>{
    let mut rows=Vec::new();
    for c in s.selected{
     let owner=c.source_owner_id.unwrap_or(root);let g=resolver(owner).context("unresolved alternate owner")?;
     let o=&g.objects[c.object_index];
     rows.push(json!({"owner":owner,"carrier":c.object_index,"class":o.class_name,
      "hidden":c.hidden,"filtered":c.filtered,"is_standard_carrier":carrier_keys.contains(&(owner,c.object_index)),
      "path":c.path,"transform":c.world_transform}));
    }
    Ok(json!({"name":name,"selected":rows,"diagnostics":s.diagnostics,"rejected_filters":s.rejected_filters,
      "excluded_non_surface":s.excluded_non_surface_branches,"excluded_visibility":s.excluded_visibility_branches,
      "excluded_rendered_assets":s.excluded_rendered_assets}))
   };
   println!("{}",json!({"kind":"selection","root":root,"root_sha":rr.source.body_sha256,"detail":detail,
    "selected_carriers":standard.selected.len(),"traversal_diagnostics":standard.diagnostics,"diagnostics":decoded.diagnostics,
    "unbounded":decoded.unbounded_faces,"empty_trim":decoded.empty_trim_faces,"primitives":primitives,
    "complete_candidate":full,"alternate_routes":[route("include_hidden",hidden)?,route("include_filtered",filtered)?,route("rendered_assets",rendered)?]}));
   // For a partially refused root, emit a clearly separate complete-carrier
   // diagnostic for all pinned public roots at detail 3. Nothing here
   // qualifies an incomplete body. The oracle may independently compare
   // a carrier with a native Body leaf, without fitted registration.
   let witness=detail==3;
   let complete_carriers:BTreeSet<_>=carrier_keys.iter().filter(|&&(owner,carrier)|{
    let expected: BTreeSet<_>=all_faces.keys().filter(|k|k.0==owner&&k.1==carrier).copied().collect();
    let found:BTreeSet<_>=represented.iter().filter(|k|k.0==owner&&k.1==carrier).copied().collect();
    !expected.is_empty()&&found==expected&&decoded.primitives.iter().filter(|p|p.source_owner_id.unwrap_or(root)==owner&&p.object_index==carrier)
      .all(|p|!p.hidden&&!p.filtered&&!p.vertices.is_empty()&&!p.triangles.is_empty()&&p.regions.is_empty())
   }).copied().collect();
   if full||witness {
    for p in &decoded.primitives {
     let owner=p.source_owner_id.unwrap_or(root);
     if !full && !complete_carriers.contains(&(owner,p.object_index)) {continue}
     println!("{}",json!({"kind":if full{"primitive"}else{"complete_carrier_primitive"},"detail":detail,"root":root,"owner":owner,
       "carrier":p.object_index,"face_index":all_faces[&(owner,p.object_index,p.face_tag)],
       "tag":p.face_tag,"vertices":p.vertices,"triangles":p.triangles,
       "coordinate_frame":"world_feet","transform":carrier_transforms[&(owner,p.object_index)]}));
    }
   }
  }
 }
 Ok(())
}
