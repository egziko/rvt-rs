use rvt::{RevitFile, research::{native_document::{self,Options},native_metadata,native_saved_mesh}};
use sha2::{Digest,Sha256};
use std::collections::BTreeSet;
fn main()->anyhow::Result<()>{
 let mut rf=RevitFile::open(std::env::args().nth(1).unwrap())?;
 let mut opt=rvt::ifc::ExportOptions::default().with_bimcollect_takeoff(true);opt.recover_quantities=true;let run=rvt::ifc::run_export(&mut rf,&opt)?;let model=run.model;
 let options=Options{selected_ids:[1240492,1240491,1240518,1240523,441449].into(),channels:[102,103].into(),releases:2026..=2026,record_extras:true,max_graph_objects:1024,max_graph_values:40_000,..Default::default()};
 let sum=native_document::extract_graphs(&mut rf,&options,|r|{
 let graph=r.graph.as_ref().unwrap();let d=serde_json::to_vec(&serde_json::json!({"id":r.identity.element_id,"class":r.class_name,"status":r.status,"channel":r.channel,"default_guid":native_metadata::derive_default_ifc_guid(&r.identity.unique_id).ok(),"edges":&graph.edges,"objects":graph.objects.iter().map(|o|serde_json::json!({"class":o.class_name,"token":o.token,"class_tag":o.class_tag,"fields":o.fields})).collect::<Vec<_>>()}))?;
 let digest:String=Sha256::digest(d).iter().map(|b|format!("{b:02x}")).collect();println!("record {} {} {} {} {} stream={} keyed={:?}",r.identity.element_id,r.channel,digest,r.source.body_bytes,r.source.body_sha256,r.source.stream,r.source.group.content_key.is_some());
 if r.identity.element_id==1240492&&r.channel==103 {
  let m=native_saved_mesh::graphics(graph);println!("diagnostics={:?} unbounded={} empty={} aux={} collapsed={} rejected={} excl={}/{}/{}",m.diagnostics,m.unbounded_faces,m.empty_trim_faces,m.quantity_auxiliary_faces,m.has_collapsed_ruled_profile,m.rejected_filters,m.excluded_visibility_branches,m.excluded_non_surface_branches,m.excluded_rendered_assets);
  let mut tags=BTreeSet::new();let (origin,rot,verts,tris)=model.entities.iter().find_map(|e|match e{rvt::ifc::entities::IfcEntity::BuildingElement{type_guid:Some(tag),location_feet:Some(origin),rotation_radians:rot,solid_shape:Some(rvt::ifc::entities::SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),..} if tag=="1240492"=>Some((*origin,*rot,vertices_feet,triangles)),_=>None}).unwrap();
  let(s,c)=(-rot.unwrap_or(0.)).sin_cos();let mut v=Vec::new();let mut t=Vec::new();for p in m.primitives{println!("primitive source={:?} carrier={} tag={} verts={} tris={} hidden={} filtered={} regions={}",p.source_owner_id,p.object_index,p.face_tag,p.vertices.len(),p.triangles.len(),p.hidden,p.filtered,p.regions.len());tags.insert(p.face_tag);let base=v.len() as u32;v.extend(p.vertices.iter().map(|p|{let(dx,dy)=(p[0]-origin[0],p[1]-origin[1]);[dx*c-dy*s,dx*s+dy*c,p[2]-origin[2]]}));t.extend(p.triangles.iter().map(|&[a,b,c]|rvt::ifc::entities::BrepTriangle(a+base,b+base,c+base)));}
  println!("tags={tags:?} vertices exact={} triangles exact={} vertex count={} triangle count={}",v==*verts,t==*tris,v.len(),t.len());println!("origin={origin:?}");
 }
 Ok(())})?;eprintln!("summary {}",serde_json::to_string(&sum)?);Ok(())}
