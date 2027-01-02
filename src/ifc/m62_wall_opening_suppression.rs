//! Opt-in quarantine of two demonstrably wrong existing gross wall leaves.
//! IFC4 gross side area/volume exclude openings. This source-positive narrow
//! lane does not add quantities, correct geometry, or claim general wall or
//! native reference qualification. The acceptance gate refuses the marker.
use super::{IfcModel,entities::{IfcEntity,PropertySet,PropertyValue},step_writer::{self,Placement},
  bimcollect_quantity_recovery::RecoveryEntry,m34_modern_slab_recovery::SuppressionEntry,m62_wall_source::{self as wall_source,SourceWall,Notch}};
use crate::{RevitFile,control::WalkerControl,native_document::{self,Options},native_parameters::ObjectGraph,native_metadata};
use std::collections::{BTreeMap,BTreeSet};
const FT:f64=0.3048;
const QTO:&str="Qto_WallBaseQuantities";
const METHOD:&str="native_2026_unjoined_single_door_notch_disproves_gross_equals_net";
const MAX_CANDIDATES:usize=16;
const MAX_GRAPH_OBJECTS:usize=1024;
const MAX_GRAPH_VALUES:usize=40_000;
const MAX_BODY_BYTES:usize=16*1024*1024;
const MAX_AGG_OBJECTS:usize=32_768;
const MAX_AGG_VALUES:usize=2_000_000;
fn positive(v:f64)->bool{v.is_finite()&&v>0.}
fn near(a:f64,b:f64)->bool{a.is_finite()&&b.is_finite()&&(a-b).abs()<=1e-7}
fn nearpt(a:[f64;3],b:[f64;3])->bool{(0..3).all(|k|near(a[k],b[k]))}
fn qvalue(q:&PropertySet,name:&str,dim:u8)->Option<f64>{let mut rows=q.properties.iter().filter(|p|p.name==name);let v=match(&rows.next()?.value,dim){(PropertyValue::PositiveLengthFeet(v),1)|(PropertyValue::AreaSquareFeet(v),2)|(PropertyValue::VolumeCubicFeet(v),3)=>*v,_=>return None};(rows.next().is_none()&&v.is_finite()&&v>0.).then_some(v)}
fn unique<'a>(s:&'a PropertySet,k:&str)->Option<&'a PropertyValue>{let mut p=s.properties.iter().filter(|x|x.name==k);let v=&p.next()?.value;p.next().is_none().then_some(v)}
fn source_level(s:&PropertySet,w:&SourceWall)->bool{s.name=="RvtElementRecordGeometry"&&matches!(unique(s,"LevelBindResolved"),Some(PropertyValue::Boolean(true)))&&matches!(unique(s,"LevelElementId"),Some(PropertyValue::Integer(id)) if *id==w.level)}
fn stamp<'a>(s:&'a PropertySet,k:&str)->Option<&'a str>{let mut p=s.properties.iter().filter(|p|p.name==k);let PropertyValue::Text(v)=&p.next()?.value else{return None};p.next().is_none().then_some(v)}
#[derive(Clone,Copy)]struct Existing{gross_area:f64,gross_volume:f64,net_area:f64,net_volume:f64,width:f64,height:f64}
fn prior(q:&PropertySet)->Option<Existing>{let v=Existing{gross_area:qvalue(q,"GrossSideArea",2)?,gross_volume:qvalue(q,"GrossVolume",3)?,net_area:qvalue(q,"NetSideArea",2)?,net_volume:qvalue(q,"NetVolume",3)?,width:qvalue(q,"Width",1)?,height:qvalue(q,"Height",1)?};(near(v.gross_area,v.net_area)&&near(v.gross_volume,v.net_volume)&&near(v.net_volume,v.net_area*v.width)).then_some(v)}
fn global(origin:[f64;3],rot:Option<f64>,p:[f64;3])->Option<[f64;3]>{let r=rot.unwrap_or(0.);if !r.is_finite()||!origin.iter().chain(&p).all(|x|x.is_finite()&&x.abs()<=100_000.){return None;}let(s,c)=r.sin_cos();Some([origin[0]+c*p[0]-s*p[1],origin[1]+s*p[0]+c*p[1],origin[2]+p[2]])}
fn corner_match(actual:&[[f64;3]],expected:&[[f64;3]])->bool{if actual.len()!=expected.len(){return false;}let mut used=BTreeSet::new();for &a in actual{let v=expected.iter().enumerate().filter_map(|(i,&b)|nearpt(a,b).then_some(i)).collect::<Vec<_>>();if v.len()!=1||!used.insert(v[0]){return false;}}true}
fn box_corners(origin:[f64;3],rot:Option<f64>,x:(f64,f64),y:(f64,f64),z:(f64,f64),w:&SourceWall)->Option<Vec<[f64;3]>>{let mut a=Vec::new();for p in [x.0,x.1]{for q in [y.0,y.1]{for r in [z.0,z.1]{a.push(w.local(global(origin,rot,[p,q,r])?));}}}Some(a)}
fn expected_box(lo:f64,hi:f64,width:f64,height:f64)->Vec<[f64;3]>{let mut a=Vec::new();for x in [lo,hi]{for y in [-width/2.,width/2.]{for z in [0.,height]{a.push([x,y,z]);}}}a}
/// Prove the actual prewriter base and host cut are the same physical source
/// rectangle and one notch. A shared/mapped solid, additional wall cut,
/// folded body or arbitrary profile is never treated as this prism.
fn model_agrees(model:&IfcModel,wall:usize,door:usize,w:&SourceWall,n:Notch,prior:Existing)->Option<()>{
 let gross_area=w.length*w.height;let net_area=gross_area-(n.hi-n.lo)*n.height;let gross_volume=gross_area*w.width;let net_volume=net_area*w.width;
 if !near(prior.width,w.width)||!near(prior.height,w.height)||!near(prior.net_area,net_area)||!near(prior.net_volume,net_volume)||gross_area<=prior.gross_area*1.01||gross_volume<=prior.gross_volume*1.01{return None;}
 if model.element_type_ids.get(&(w.id as u32)).copied()!=Some(w.ty as u32){return None;}
 let ty=model.element_layers.get(&(w.id as u32))?;if ty.stacked||ty.layers.len()!=1||!near(ty.layers[0].width_feet,w.width){return None;}
 let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),location_feet:Some(origin),rotation_radians:rot,extrusion:Some(ex),solid_shape:None,representation_map_index:None,host_element_index:None,property_set:Some(s),..}=model.entities.get(wall)? else{return None;};
 if ifc_type!="IFCWALL"||!source_level(s,w)||!matches!(unique(s,"ThicknessResolved"),Some(PropertyValue::Boolean(true)))||!matches!(unique(s,"Thickness"),Some(PropertyValue::LengthFeet(x)) if near(*x,w.width))||!matches!(unique(s,"JoinTrimStart"),Some(PropertyValue::LengthFeet(x)) if near(*x,0.))||!matches!(unique(s,"JoinTrimEnd"),Some(PropertyValue::LengthFeet(x)) if near(*x,0.))||tag.parse::<u64>().ok()!=Some(w.id)||![ex.width_feet,ex.depth_feet,ex.height_feet].iter().all(|&v|positive(v))||ex.profile_override.is_some()||!near(ex.height_feet,w.height)||!corner_match(&box_corners(*origin,*rot,(-ex.width_feet/2.,ex.width_feet/2.),(-ex.depth_feet/2.,ex.depth_feet/2.),(0.,ex.height_feet),w)?,&expected_box(0.,w.length,w.width,w.height)){return None;}
 let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),location_feet:Some(origin),rotation_radians:rot,host_element_index:Some(host),extrusion:Some(ex),representation_map_index:None,property_set:Some(s),..}=model.entities.get(door)? else{return None;};if ifc_type!="IFCDOOR"||!source_level(s,w)||![ex.width_feet,ex.depth_feet,ex.height_feet].iter().all(|&v|positive(v))||tag.parse::<u64>().ok()!=Some(w.door)||*host!=wall||model.opening_solids.contains_key(&door)||model.quantity_opening_cut_overrides.contains_key(&door){return None;}
 let c=model.opening_cuts.get(&door)?;let [z,h]=c.z_range_feet?;if ![h,c.x_dim_feet,c.y_dim_feet].iter().all(|&v|positive(v)){return None;}
 let actual=box_corners(*origin,*rot,(c.centre_feet[0]-c.x_dim_feet/2.,c.centre_feet[0]+c.x_dim_feet/2.),(c.centre_feet[1]-c.y_dim_feet/2.,c.centre_feet[1]+c.y_dim_feet/2.),(z,z+h),w)?;
 if !corner_match(&actual,&expected_box(n.lo,n.hi,w.width,n.height)){return None;}
 Some(())
}
struct GraphWitness{graph:ObjectGraph,guid:String}
#[derive(Default)]struct Budget{body:usize,objects:usize,values:usize}
fn read(rf:&mut RevitFile,ids:BTreeSet<u64>,ch:u64,control:&WalkerControl,b:&mut Budget)->Option<BTreeMap<u64,GraphWitness>>{
 if ids.is_empty()||ids.len()>MAX_CANDIDATES*3{return None;}
 let opt=Options{selected_ids:ids.clone(),channels:[ch].into(),releases:2026..=2026,record_extras:true,max_graph_objects:MAX_GRAPH_OBJECTS,max_graph_values:MAX_GRAPH_VALUES,..Default::default()};let mut out=BTreeMap::new();let summary=native_document::extract_graphs(rf,&opt,|r|{
  control.check()?;let id=r.identity.element_id;anyhow::ensure!(r.channel==ch&&r.status=="complete_bounded_graph"&&ids.contains(&id),"unresolved wall source route");let graph=r.graph.ok_or_else(||anyhow::anyhow!("unresolved wall graph"))?;
  b.body=b.body.checked_add(r.source.body_bytes).ok_or_else(||anyhow::anyhow!("source budget"))?;b.objects=b.objects.checked_add(graph.objects.len()).ok_or_else(||anyhow::anyhow!("object budget"))?;
  // Per-graph value budget is enforced by the native parser; charge that
  // whole declared upper bound to aggregate allowance rather than count an
  // untrusted tree after allocation.
  b.values=b.values.checked_add(MAX_GRAPH_VALUES).ok_or_else(||anyhow::anyhow!("value budget"))?;
  anyhow::ensure!(b.body<=MAX_BODY_BYTES&&b.objects<=MAX_AGG_OBJECTS&&b.values<=MAX_AGG_VALUES,"bounded wall graph budget");let guid=native_metadata::derive_default_ifc_guid(&r.identity.unique_id)?;
  anyhow::ensure!(out.insert(id,GraphWitness{graph,guid}).is_none(),"duplicate current wall graph");Ok(())}).ok()?;
 let n=ids.len();(summary.selected_indexed_elements==n&&summary.emitted_records==n&&summary.complete_graph_records==n&&summary.unsupported_graph_records==0&&summary.current_records_outside_route==0&&summary.unread_partitions.is_empty()&&summary.routed_to_unread_partitions.is_empty()&&summary.selected_ids_without_records.is_empty()&&summary.requested_ids_absent_from_index.is_empty()&&summary.refused_graph_ids.is_empty()&&out.len()==n&&rf.unread_streams().is_empty()&&control.check().is_ok()).then_some(out)
}
#[derive(Clone,Copy)]struct Target{wall:usize,door:usize,pos:usize,door_id:u64,ty:u64,prior:Existing}
pub(super) fn suppress(rf:&mut RevitFile,model:&mut IfcModel,recovered:&[RecoveryEntry],control:&WalkerControl)->Vec<SuppressionEntry>{
 if model.global_ids.revit_version!=Some(2026)||rf.layout_release().ok()!=Some(2026)||control.check().is_err(){return Vec::new();}
 // Cheap prefilter: potential exact one-opening walls with all four quantities
 // already present, no recovered leaves and a plain rectangular source body.
 if !model.entities.iter().any(|e|match e{IfcEntity::ElementPropertySet{element,set} if set.name==QTO&&prior(set).is_some()=>matches!(model.entities.get(*element),Some(IfcEntity::BuildingElement{ifc_type,extrusion:Some(ex),solid_shape:None,representation_map_index:None,..}) if ifc_type=="IFCWALL"&&ex.profile_override.is_none()),_=>false}){return Vec::new();}
 let recently=recovered.iter().map(|r|r.element_id.as_str()).collect::<BTreeSet<_>>();let mut tags=BTreeMap::<u64,usize>::new();let mut hosted=BTreeMap::<usize,Vec<usize>>::new();let mut voids=BTreeSet::new();let mut aggregate=BTreeSet::new();let mut qtos=BTreeMap::<usize,Vec<usize>>::new();
 for(i,e)in model.entities.iter().enumerate(){match e{
  IfcEntity::BuildingElement{type_guid:Some(tag),host_element_index,..}=>{if let Ok(id)=tag.parse::<u64>(){*tags.entry(id).or_default()+=1;}if let Some(h)=host_element_index{hosted.entry(*h).or_default().push(i);}},
  IfcEntity::BuildingElement{host_element_index:Some(h),..}=>{hosted.entry(*h).or_default().push(i);},
  IfcEntity::VoidOpening{host,..}|IfcEntity::HostedCutOpening{host,..}|IfcEntity::WallProfileOpening{host,..}|IfcEntity::WallProfilePocket{host,..}|IfcEntity::WallCutOpening{host,..}=>{voids.insert(*host);},
  IfcEntity::Aggregate{whole,parts}=>{aggregate.insert(*whole);aggregate.extend(parts.iter().copied());},
  IfcEntity::ElementPropertySet{element,set} if set.name==QTO=>qtos.entry(*element).or_default().push(i),_=>{}}}
 let folded=model.body_pieces.values().flatten().copied().collect::<BTreeSet<_>>();let placements=step_writer::placements(model);let mut targets=BTreeMap::new();
 for(i,e)in model.entities.iter().enumerate(){let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),property_set:Some(s),location_feet:Some(_),extrusion:Some(ex),solid_shape:None,representation_map_index:None,host_element_index:None,..}=e else{continue;};
  if ifc_type!="IFCWALL"||s.name==QTO||stamp(s,"RevitClass")!=Some("SWall")||stamp(s,"BodySource")!=Some("partition_element_record_join_trimmed")||ex.profile_override.is_some()||recently.contains(tag.as_str())||voids.contains(&i)||aggregate.contains(&i)||model.body_pieces.contains_key(&i)||folded.contains(&i)||model.opening_cuts.contains_key(&i)||model.opening_solids.contains_key(&i)||!matches!(placements.get(i),Some(Some(Placement::OnStorey(_)))){continue;}
  let Ok(id)=tag.parse::<u64>()else{continue};if id==0||id>u32::MAX as u64||tags.get(&id)!=Some(&1){continue;}let Some([door])=hosted.get(&i).map(Vec::as_slice) else{continue;};let door=*door;let IfcEntity::BuildingElement{ifc_type,type_guid:Some(dtag),property_set:Some(dset),host_element_index:Some(h),extrusion:Some(_),representation_map_index:None,location_feet:Some(_),..}=&model.entities[door]else{continue;};if ifc_type!="IFCDOOR"||*h!=i||stamp(dset,"RevitClass")!=Some("FamilyInstance")||aggregate.contains(&door)||model.body_pieces.contains_key(&door)||folded.contains(&door)||!model.opening_cuts.contains_key(&door)||model.opening_solids.contains_key(&door)||model.quantity_opening_cut_overrides.contains_key(&door)||!matches!((placements.get(i),placements.get(door)),(Some(Some(Placement::OnStorey(a))),Some(Some(Placement::OnStorey(b)))) if a==b){continue;}let Ok(door_id)=dtag.parse::<u64>()else{continue;};if door_id==0||door_id>u32::MAX as u64||tags.get(&door_id)!=Some(&1)||door_id==id{continue;}
  let Some([pos])=qtos.get(&i).map(Vec::as_slice)else{continue;};let IfcEntity::ElementPropertySet{set:q,..}=&model.entities[*pos]else{continue;};let Some(prior)=prior(q)else{continue;};if !(near(prior.height,ex.height_feet)&&near(prior.width,ex.width_feet.min(ex.depth_feet))&&prior.gross_volume*1.01<ex.width_feet*ex.depth_feet*ex.height_feet){continue;}
  let Some(ty)=model.element_type_ids.get(&(id as u32)).map(|v|u64::from(*v)).filter(|v|*v>0&&*v!=id&&*v!=door_id)else{continue;};targets.insert(id,Target{wall:i,door,pos:*pos,door_id,ty,prior});if targets.len()>MAX_CANDIDATES{return Vec::new();}
 }
 if targets.is_empty(){return Vec::new();}let guids=step_writer::element_global_ids(model);let mut b=Budget::default();
 // All candidate type and door identifiers come from the already bounded
 // prewriter model. Read each current metadata owner exactly once, then
 // independently corroborate native source references before any geometry read.
 let wall_ids=targets.keys().copied().collect::<BTreeSet<_>>();let door_ids=targets.values().map(|t|t.door_id).collect::<BTreeSet<_>>();let type_ids=targets.values().map(|t|t.ty).collect::<BTreeSet<_>>();if door_ids.len()!=targets.len()||!wall_ids.is_disjoint(&door_ids)||!wall_ids.is_disjoint(&type_ids)||!door_ids.is_disjoint(&type_ids){return Vec::new();}
 let ids=wall_ids.iter().chain(&door_ids).chain(&type_ids).copied().collect::<BTreeSet<_>>();let Some(meta)=read(rf,ids,102,control,&mut b)else{return Vec::new();};let mut profiles=BTreeMap::new();let mut mids=BTreeMap::new();
 for (&id,t) in &targets{let g=&meta[&id];let Some(w)=wall_source::native_wall(&g.graph,id)else{continue;};if guids.get(t.wall).and_then(|x|x.as_deref())!=Some(g.guid.as_str())||w.door!=t.door_id||w.ty!=t.ty{continue;}let door=&meta[&w.door];if guids.get(t.door).and_then(|o|o.as_deref())!=Some(door.guid.as_str())||wall_source::wall_type(&meta[&w.ty].graph,&w).is_none(){continue;}if let Some(m)=wall_source::door_midpoint(&door.graph,&w){mids.insert(id,m);profiles.insert(id,w);}}
 if profiles.is_empty(){return Vec::new();}let Some(graphics)=read(rf,profiles.keys().copied().collect(),103,control,&mut b)else{return Vec::new();};let mut proven=Vec::new();
 for (id,w) in profiles{let t=targets[&id];let g=&graphics[&id];if guids.get(t.wall).and_then(|x|x.as_deref())!=Some(g.guid.as_str()){continue;}let Some(n)=wall_source::native_notch(&g.graph,&w,mids[&id])else{continue;};if model_agrees(model,t.wall,t.door,&w,n,t.prior).is_some(){proven.push((id,t));}}
 if control.check().is_err(){return Vec::new();}let mut out=Vec::new();for (id,t) in proven{let Some(guid)=guids.get(t.wall).and_then(|v|v.clone())else{continue;};let IfcEntity::ElementPropertySet{set,..}=&mut model.entities[t.pos]else{continue;};for(field,value,unit)in [("GrossSideArea",t.prior.gross_area*FT*FT,"m2"),("GrossVolume",t.prior.gross_volume*FT*FT*FT,"m3")]{out.push(SuppressionEntry{element_id:id.to_string(),ifc_global_id:guid.clone(),ifc_class:"IFCWALL",qto_set:QTO,field,prior_value:value,unit,method:METHOD});}set.properties.retain(|p|!matches!(p.name.as_str(),"GrossSideArea"|"GrossVolume"));}out
}
#[cfg(test)] mod tests {
 use super::*;use super::super::entities::Property;
 fn set()->PropertySet{PropertySet{name:QTO.into(),properties:vec![("Width",PropertyValue::PositiveLengthFeet(0.5)),("Height",PropertyValue::PositiveLengthFeet(3.)),("GrossSideArea",PropertyValue::AreaSquareFeet(10.)),("NetSideArea",PropertyValue::AreaSquareFeet(10.)),("GrossVolume",PropertyValue::VolumeCubicFeet(5.)),("NetVolume",PropertyValue::VolumeCubicFeet(5.))].into_iter().map(|(n,v)|Property{name:n.into(),value:v}).collect()}}
 #[test] fn gross_equal_net_only_exact_typed_and_unique(){let q=set();assert!(prior(&q).is_some());let mut a=q.clone();a.properties.push(a.properties[2].clone());assert!(prior(&a).is_none());let mut a=q.clone();a.properties[2].value=PropertyValue::AreaSquareFeet(11.);assert!(prior(&a).is_none());let mut a=q.clone();a.properties[2].value=PropertyValue::VolumeCubicFeet(10.);assert!(prior(&a).is_none());let mut a=q.clone();a.properties[4].value=PropertyValue::VolumeCubicFeet(f64::NAN);assert!(prior(&a).is_none());}
 #[test] fn corners_require_bijection(){let a=expected_box(1.,3.,0.5,2.);assert!(corner_match(&a,&a));let mut b=a.clone();b[0]=b[1];assert!(!corner_match(&a,&b));assert!(!corner_match(&b,&a));assert!(!corner_match(&a[..7],&a));}
}
