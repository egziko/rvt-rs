use rvt::{RevitFile, ifc::{run_export, ExportOptions, ExportQualityMode, entities::{IfcEntity, SolidShape, BrepTriangle, PropertyValue}}};
use std::collections::{BTreeMap,BTreeSet};
use serde_json::{json,Value};
fn topology(v:&[[f64;3]], tris:&[BrepTriangle], quantized:bool)->Value {
 if v.is_empty()||tris.is_empty()||v.iter().flatten().any(|x|!x.is_finite()){return json!({"valid":false})}
 let bits=|p:[f64;3]|p.map(|x| if quantized{(x/1e-6).round() as i64 as u64}else if x==0.{0}else{x.to_bits()});
 let mut points=BTreeMap::new(); let mut positions=BTreeMap::<[u64;3],Vec<[f64;3]>>::new();let mut ids=Vec::new();
 for p in v { let n=points.len(); ids.push(*points.entry(bits(*p)).or_insert(n)); positions.entry(bits(*p)).or_default().push(*p);}
 let mut max_alias_gap_feet:f64=0.;
 for group in positions.values(){
   for a in group{for b in group{
      max_alias_gap_feet=max_alias_gap_feet.max((0..3).map(|i|(a[i]-b[i]).powi(2)).sum::<f64>().sqrt());
   }}
 }

 let mut edges=BTreeMap::<(usize,usize),(usize,i32)>::new();
 let mut neighbors=BTreeMap::<usize,BTreeSet<usize>>::new();
 let mut uses=BTreeSet::new();let mut vol=0.;let mut zero=0usize;
 let origin=v[0];
 for &BrepTriangle(a,b,c) in tris {
   let t=[a as usize,b as usize,c as usize];
   if t.iter().any(|&i|i>=v.len()){return json!({"valid":false})}
   let [a,b,c]=t.map(|i|ids[i]);
   if a==b||b==c||a==c{zero+=1;continue}
   let [p,q,r]=t.map(|i|std::array::from_fn::<_,3,_>(|j|v[i][j]-origin[j]));
   let cross=[(q[1]-p[1])*(r[2]-p[2])-(q[2]-p[2])*(r[1]-p[1]),(q[2]-p[2])*(r[0]-p[0])-(q[0]-p[0])*(r[2]-p[2]),(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])];
   if cross.iter().all(|&x|x==0.) {zero+=1;continue}
   vol+=(p[0]*(q[1]*r[2]-q[2]*r[1])+p[1]*(q[2]*r[0]-q[0]*r[2])+p[2]*(q[0]*r[1]-q[1]*r[0]))/6.;
   uses.extend([a,b,c]);
   for (a,b) in [(a,b),(b,c),(c,a)] {
     let e=edges.entry((a.min(b),a.max(b))).or_default();e.0+=1;e.1+=if a<b{1}else{-1};
     neighbors.entry(a).or_default().insert(b);
     neighbors.entry(b).or_default().insert(a);
   }
 }
 let bad=edges.values().filter(|&&(count,sign)|count!=2||sign!=0).count();
 let mut seen=BTreeSet::new();let mut comps=0;
 for &a in &uses {if seen.insert(a){comps+=1;let mut q=vec![a];while let Some(x)=q.pop(){for &y in neighbors.get(&x).into_iter().flatten(){if seen.insert(y){q.push(y)}}}}}
 json!({"valid":zero==0&&bad==0&&comps==1&&vol.abs()>0.,"source_vertices":v.len(),"unique_positions":points.len(),"weld_grid_feet":if quantized{Some(1e-6)}else{None},"max_position_alias_gap_feet":max_alias_gap_feet,"triangles":tris.len(),"zero_triangles":zero,"bad_directed_edge_incidence":bad,"connected_components":comps,"signed_volume_m3":vol*0.3048_f64.powi(3)})
}
fn main()->Result<(),Box<dyn std::error::Error>>{
 let path=std::env::args().nth(1).ok_or("path")?;
 let mut rf=RevitFile::open(&path)?;
 let opts=ExportOptions::default().with_mode(ExportQualityMode::Geometry).with_revit_property_sets(true).with_recover_quantities(true).with_bimcollect_takeoff(true).with_export_decisions(true).with_element_provenance(true);
 let run=run_export(&mut rf,&opts)?;
 let mut rows=vec![];
 let tags=["315926","315934","315941","316045","316053","316060","315572","315579","315594","315613","316926","316933","316940","316947"];
 for (index,e) in run.model.entities.iter().enumerate(){
   let IfcEntity::BuildingElement{ifc_type, type_guid:Some(tag), solid_shape, representation_map_index, property_set,..}=e else{continue};
   if !tags.contains(&tag.as_str()){continue}
   let shape=if let Some(i)=representation_map_index{run.model.representation_maps.get(*i).map(|m|&m.shape)}else{solid_shape.as_ref()};
   let body=property_set.as_ref().and_then(|s|s.properties.iter().find_map(|p|if p.name=="BodySource"{if let PropertyValue::Text(t)=&p.value{Some(t.as_str())}else{None}}else{None}));
   let witness=match shape{
      Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}|SolidShape::FacetedBrep{vertices_feet,triangles})=>json!({"exact":topology(vertices_feet,triangles,false),"bounded_grid_diagnostic":topology(vertices_feet,triangles,true)}),
      _=>json!({"valid":false,"reason":"not direct triangular source shape"})
   };
   rows.push(json!({"tag":tag,"ifc_type":ifc_type,"global_id":run.model.global_ids.elements.get(&index),"body_source":body,"mapped":representation_map_index.is_some(),"type_guid":run.model.global_ids.types.get(&315441),"per_instance_type_guid":tag.parse::<u32>().ok().and_then(|id|run.model.global_ids.element_types.get(&id)),"source_topology":witness}));
 }
 // Independently read the saved source scene without IFC, then classify
 // actual primitive carrier classes by source graph owner. Do not claim
 // every primitive is a planar authored Face unless separate exact pointer
 // linkage of each selected primitive and its native surface succeeds.
 let selected=BTreeSet::from([315926u64,315934,315941,316045,316053,316060]);
 let mut sf=RevitFile::open(&path)?;
 let mut scene_opts=rvt::research::native_document::Options::default();
 scene_opts.selected_ids=selected.clone();
 scene_opts.channels=BTreeSet::from([103u64]);
 scene_opts.record_extras=true;
 let scene=rvt::research::native_saved_scene::extract(&mut sf,&scene_opts)?;
 let mut owners=selected.clone();
 for e in &scene.elements {
   owners.extend(e.referenced_graph_sources.keys().copied());
   owners.extend(e.meshes.primitives.iter().filter_map(|p|p.source_owner_id));
 }
 let mut graph_opts=scene_opts.clone();graph_opts.selected_ids=owners;
 let mut graphs=BTreeMap::new();
 rvt::research::native_document::extract_graphs(&mut sf,&graph_opts,|record|{
   if let Some(g)=record.graph {graphs.insert(record.identity.element_id,g);}
   Ok(())
 })?;
 let mut scenes=vec![];
 for e in &scene.elements {
  let mut prim=vec![];
  for p in &e.meshes.primitives{
   let owner=p.source_owner_id.unwrap_or(e.id);
   let g=graphs.get(&owner);
   let carrier=g.and_then(|g|g.objects.get(p.object_index)).map(|o|o.class_name.as_str());
   let carrier_faces=g.and_then(|g|g.objects.get(p.object_index).and_then(|o|o.fields["m_pFaces"].as_array()).map(|ptrs|(g,ptrs))).map(|(g,ptrs)| {
    ptrs.iter().map(|ptr| {
     let fi=rvt::research::native_saved_mesh::pointer(g,p.object_index,ptr).ok().flatten()?;
     let face=g.objects.get(fi)?;
     if face.class_name!="Face"{return None}
     let tag=face.fields["m_GInfo"]["m_tag"].as_i64()?;
     let si=rvt::research::native_saved_mesh::pointer(g,fi,&face.fields["m_pSurf"]).ok().flatten()?;
     let surface=g.objects.get(si)?;
     Some((tag,surface.class_name.as_str()))
    }).collect::<Vec<_>>()
   });
   let exact_surface_matches=carrier_faces.as_ref().map(|faces|faces.iter().flatten().filter(|(t,_)|*t==p.face_tag).map(|(_,s)|*s).collect::<Vec<_>>());
   let all_carrier_faces_planar=carrier_faces.as_ref().is_some_and(|fs|!fs.is_empty()&&fs.iter().all(|f|f.as_ref().is_some_and(|(_,s)|*s=="Plane")));
   prim.push(json!({"owner":owner,"carrier":p.object_index,"carrier_class":carrier,"face_tag":p.face_tag,"exact_carrier_face_surface_matches":exact_surface_matches,"all_carrier_faces_planar":all_carrier_faces_planar,"carrier_face_count":carrier_faces.as_ref().map(Vec::len),"carrier_faces":carrier_faces,"triangle_count":p.triangles.len(),"hidden":p.hidden,"filtered":p.filtered}));
  }
  scenes.push(json!({"id":e.id,"status":e.status,"primitives":prim,"source_decoder_diagnostics":e.meshes.diagnostics,"unbounded_faces":e.meshes.unbounded_faces,"empty_trim_faces":e.meshes.empty_trim_faces,"source_digest":e.source.get("body_sha256").and_then(Value::as_str)}));
 }
 println!("{}",serde_json::to_string_pretty(&json!({"rows":rows,"unread_streams":run.unread.len(),"raw_scene":scenes,"scene_unread_streams":sf.unread_streams().len()}))?);
 Ok(())
}
