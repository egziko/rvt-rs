//! Revit 2025 complete native extrusion roof projected area, opt-in only.
use super::{IfcModel,bimcollect_quantity_recovery::Proposal,entities::{IfcEntity,PropertySet,PropertyValue,SolidShape,BrepTriangle},step_writer::{self,Placement}};
use crate::RevitFile;
use std::collections::{BTreeMap,BTreeSet};
#[path="m57_roof_source.rs"] mod source;
const QTO:&str="Qto_RoofBaseQuantities";
pub(super) const METHOD:&str="native_2025_complete_extrusion_roof_projected_top";
pub(super) const NET_METHOD:&str="native_2025_complete_extrusion_roof_outer_skin";
fn stamp<'a>(s:&'a PropertySet,n:&str)->Option<&'a str>{if s.name!="RvtElementRecordGeometry"{return None;}let mut p=s.properties.iter().filter(|x|x.name==n);let PropertyValue::Text(v)=&p.next()?.value else{return None;};p.next().is_none().then_some(v)}
fn positive(a:f64)->bool{a.is_finite()&&a>0.}
fn agrees(a:f64,b:f64)->bool{positive(a)&&positive(b)&&(a-b).abs()<=1e-8*a.min(b).max(1.)}
fn model_target(model:&IfcModel)->Option<(u64,usize)> {if model.global_ids.revit_version!=Some(2025){return None;}let mut selected=None;let mut counts=BTreeMap::new();let mut disqualified=BTreeSet::new();for e in &model.entities {match e{IfcEntity::BuildingElement{type_guid:Some(tag),..}=>{*counts.entry(tag.as_str()).or_insert(0usize)+=1;},IfcEntity::Aggregate{whole,parts}=>{disqualified.insert(*whole);disqualified.extend(parts.iter().copied());},IfcEntity::ElementPropertySet{element,set} if set.name==QTO=>{disqualified.insert(*element);},_=>()}}
 let opened=super::saved_meshes::opened_hosts(&model.entities);let places=step_writer::placements(model);
 for(i,e)in model.entities.iter().enumerate(){let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),property_set:Some(p),location_feet:Some(_),rotation_radians,solid_shape:Some(SolidShape::FacetedBrep{..}),host_element_index:None,representation_map_index:None,..}=e else{continue;};
 if ifc_type!="IFCROOF"||stamp(p,"BodySource")!=Some(super::export_content::ROOF_EXTRUSION_BODY_SOURCE)||stamp(p,"RevitClass")!=Some("Roof")||rotation_radians.is_some_and(|r|r!=0.)||counts.get(tag.as_str())!=Some(&1)||!matches!(places.get(i),Some(Some(Placement::OnStorey(_)|Placement::InBuilding)))||opened.contains(&i)||model.body_pieces.contains_key(&i)||model.opening_cuts.contains_key(&i)||model.opening_solids.contains_key(&i)||disqualified.contains(&i){continue;}
 let id=tag.parse::<u32>().ok()?;if id==0||selected.is_some(){return None;}selected=Some((u64::from(id),i));}selected}
fn geometry_matches(model:&IfcModel,element:usize,id:u64,w:&source::Witness)->bool {let Some(IfcEntity::BuildingElement{location_feet:Some(origin),rotation_radians,solid_shape:Some(SolidShape::FacetedBrep{vertices_feet:v,triangles:t}),type_guid:Some(tag),representation_map_index:None,host_element_index:None,..})=model.entities.get(element)else{return false;};if rotation_radians.is_some_and(|r|r!=0.)||tag.parse::<u64>().ok()!=Some(id)||model.global_ids.elements.get(&element)!=Some(&w.guid)||model.element_type_ids.get(&(id as u32)).map(|x|u64::from(*x))!=Some(w.type_id)||!(8..=20_000).contains(&v.len())||!(12..=40_000).contains(&t.len())||w.top_stations<8||!positive(w.thickness)||origin.iter().any(|x|!x.is_finite()){return false;}
 let mut low=[f64::INFINITY;3];let mut high=[f64::NEG_INFINITY;3];for p in v{for k in 0..3{let x=p[k]+origin[k];if !x.is_finite()||x.abs()>1e5{return false;}low[k]=low[k].min(x);high[k]=high[k].max(x);}}
 // Plan and source top must agree; the existing underside is approximate,
 // and may differ within the original roof section tolerance (not measured).
 if (0..2).any(|k|(low[k]-w.bounds[0][k]).abs()>1e-8||(high[k]-w.bounds[1][k]).abs()>1e-8)||(high[2]-w.bounds[1][2]).abs()>1e-3||(low[2]-w.bounds[0][2]).abs()>1e-3{return false;}
 let mut edges=BTreeMap::<(u32,u32),usize>::new();let mut seen=BTreeSet::new();let mut used=BTreeSet::new();let mut areas=[0.,0.];for (i,&BrepTriangle(a,b,c))in t.iter().enumerate(){let Some(p)=v.get(a as usize)else{return false;};let Some(q)=v.get(b as usize)else{return false;};let Some(r)=v.get(c as usize)else{return false;};if a==b||b==c||a==c{return false;}let mut x=[a,b,c];x.sort_unstable();if !seen.insert(x){return false;}used.extend(x);for key in [(a,b),(b,c),(c,a)]{if edges.insert(key,i).is_some(){return false;}}
 let x:[f64;3]=std::array::from_fn(|k|q[k]-p[k]);let y:[f64;3]=std::array::from_fn(|k|r[k]-p[k]);let n=[x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0]];if n.iter().any(|q|!q.is_finite())||n.iter().map(|q|q*q).sum::<f64>()<=1e-24{return false;}if n[2]>0.{areas[0]+=n[2]*0.5;}else{areas[1]-=n[2]*0.5;}}
 if used.len()!=v.len()||edges.keys().any(|&(a,b)|!edges.contains_key(&(b,a)))||!agrees(areas[0],w.area_ft2)||!agrees(areas[1],w.area_ft2){return false;}
 // One connected closed triangulated body, not summed separate pieces.
 let mut seen=BTreeSet::new();let mut stack=vec![0usize];while let Some(i)=stack.pop(){if !seen.insert(i){continue;}let BrepTriangle(a,b,c)=t[i];for k in [(b,a),(c,b),(a,c)]{stack.push(edges[&k]);}}seen.len()==t.len()}
// This is corroboration only. Source interval, not mesh triangles, determines
// the quantity. Caller already checked complete, closed, reciprocal,
// connected mesh and owner/placement/phase. Vertical sides/underside do
// not contribute to the roof skin. Refuse materially discrepant geometry.
fn net_value(model:&IfcModel,element:usize,w:&source::Witness)->Option<f64>{
 let [lo,hi]=w.net_bounds_ft2?;
 if !positive(lo)||!positive(hi)||lo>hi||(hi-lo)>w.area_ft2*2e-6||lo<w.area_ft2*(1.-1e-8){return None;}
 let Some(IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{vertices_feet:v,triangles:t}),..})=model.entities.get(element)else{return None;};
 let mut area=0.;for &BrepTriangle(a,b,c) in t {
   let (a,b,c)=(v.get(a as usize)?,v.get(b as usize)?,v.get(c as usize)?);
   let x:[f64;3]=std::array::from_fn(|k|b[k]-a[k]);let y:[f64;3]=std::array::from_fn(|k|c[k]-a[k]);
   let n=[x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0]];
   let l=n[0].hypot(n[1]).hypot(n[2]);if !positive(l){return None;}
   if n[2]>l*1e-10 {area+=l*0.5;}
 }
 // 0.02% independent mesh agreement, narrower than the reference
 // acceptance threshold. Refuse even a geometrically plausible
 // projected-area-only surface when its skin area differs materially.
 if !positive(area)||area<lo*(1.-2e-4)||area>hi*(1.+2e-4){return None;}
 let v=(lo+hi)*0.5*0.3048_f64.powi(2);
 positive(v).then_some(v)
}
pub(super) fn propose(rf:&mut RevitFile,model:&IfcModel)->Vec<Proposal>{let Some((id,element))=model_target(model)else{return Vec::new();};if !rf.unread_streams().is_empty()||!rf.budget_stops().is_empty(){return Vec::new();}let Ok(w)=source::collect(rf,id)else{return Vec::new();};let phase=rf.memoised_phase_filter();if phase.read_error.is_some()||phase.export_phase()!=Some(w.phase)||!phase.order.contains(&w.phase)||phase.excluded.contains_key(&id)||!rf.unread_streams().is_empty()||!rf.budget_stops().is_empty()||!geometry_matches(model,element,id,&w){return Vec::new();}let mut p=vec![Proposal{element,qto_set:QTO,field:"ProjectedArea",value:w.area_ft2*0.3048_f64.powi(2),unit:"m2",method:METHOD}];if let Some(value)=net_value(model,element,&w){p.push(Proposal{element,qto_set:QTO,field:"NetArea",value,unit:"m2",method:NET_METHOD});}p}
