fn main()->anyhow::Result<()> {let mut a=std::env::args().skip(1);let mut f=RevitFile::open(a.next().unwrap())?;let run=rvt::ifc::run_export(&mut f,&rvt::ifc::ExportOptions::default().with_bimcollect_takeoff(true))?;let m=run.model;let(id,i)=model_target(&m).unwrap();let w=source::collect(&mut f,id)?;anyhow::ensure!(geometry_matches(&m,i,id,&w),"actual mesh mismatch");let ph=f.phase_filter();assert!(ph.read_error.is_none()&&ph.export_phase()==Some(w.phase));let mut seen=0;
 let target_mutation=|edit:&dyn Fn(&mut IfcModel)|{let mut x=m.clone();edit(&mut x);assert!(model_target(&x).is_none());};
 let body_mutation=|edit:&dyn Fn(&mut IfcModel)|{let mut x=m.clone();edit(&mut x);assert!(!geometry_matches(&x,i,id,&w));};
 target_mutation(&|x|{if let IfcEntity::BuildingElement{ifc_type,..}=&mut x.entities[i]{*ifc_type="IFCWALL".into();}});seen+=1;
 target_mutation(&|x|{if let IfcEntity::BuildingElement{property_set,..}=&mut x.entities[i]{*property_set=None;}});seen+=1;
 target_mutation(&|x|{if let IfcEntity::BuildingElement{rotation_radians,..}=&mut x.entities[i]{*rotation_radians=Some(0.1);}});seen+=1;
 target_mutation(&|x|{if let IfcEntity::BuildingElement{representation_map_index,..}=&mut x.entities[i]{*representation_map_index=Some(0);}});seen+=1;
 target_mutation(&|x|{if let IfcEntity::BuildingElement{host_element_index,..}=&mut x.entities[i]{*host_element_index=Some(0);}});seen+=1;
 target_mutation(&|x|{x.entities.push(x.entities[i].clone());});seen+=1;
 target_mutation(&|x|{x.entities.push(IfcEntity::Aggregate{whole:i,parts:vec![0]});});seen+=1;
 target_mutation(&|x|{x.entities.push(IfcEntity::ElementPropertySet{element:i,set:PropertySet{name:QTO.into(),properties:Vec::new()}});});seen+=1;
 target_mutation(&|x|{x.global_ids.revit_version=Some(2026);});seen+=1;
 body_mutation(&|x|{x.global_ids.elements.insert(i,"bad".into());});seen+=1;
 body_mutation(&|x|{x.element_type_ids.insert(id as u32,99999);});seen+=1;
 body_mutation(&|x|{if let IfcEntity::BuildingElement{location_feet,..}=&mut x.entities[i]{location_feet.as_mut().unwrap()[1]+=0.01;}});seen+=1;
 body_mutation(&|x|{if let IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{triangles,..}),..}=&mut x.entities[i]{triangles.pop();}});seen+=1;
 body_mutation(&|x|{if let IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{triangles,..}),..}=&mut x.entities[i]{triangles.push(triangles[0].clone());}});seen+=1;
 body_mutation(&|x|{if let IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{vertices_feet,..}),..}=&mut x.entities[i]{vertices_feet[0][0]+=100.;}});seen+=1;
 body_mutation(&|x|{if let IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{vertices_feet,..}),..}=&mut x.entities[i]{vertices_feet[0][1]=f64::NAN;}});seen+=1;
 let mut bad=w.clone();bad.area_ft2+=0.1;assert!(!geometry_matches(&m,i,id,&bad));seen+=1;let mut bad=w.clone();bad.top_stations=0;assert!(!geometry_matches(&m,i,id,&bad));seen+=1;let mut bad=w.clone();bad.bounds[0][0]+=0.01;assert!(!geometry_matches(&m,i,id,&bad));seen+=1;
 let v=net_value(&m,i,&w).expect("missing actual net consumer positive");
 let mut net_refused=0;
 let mut bad=w.clone();bad.net_bounds_ft2=None;assert!(net_value(&m,i,&bad).is_none());net_refused+=1;
 let mut bad=w.clone();bad.net_bounds_ft2=Some([10000.,10001.]);assert!(net_value(&m,i,&bad).is_none());net_refused+=1;
 let mut bad=w.clone();bad.net_bounds_ft2=Some([f64::NAN,100.]);assert!(net_value(&m,i,&bad).is_none());net_refused+=1;
 let mut bad=w.clone();bad.net_bounds_ft2=Some([w.area_ft2*0.90,w.area_ft2*0.90]);assert!(net_value(&m,i,&bad).is_none());net_refused+=1;
 let mut bad=w.clone();let [lo,hi]=w.net_bounds_ft2.unwrap();bad.net_bounds_ft2=Some([lo*1.02,hi*1.02]);assert!(net_value(&m,i,&bad).is_none());net_refused+=1;
 // Closed reciprocal geometry with unchanged projected area can still have
 // distorted top skin. Search actual interior vertices for one witness.
 let IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{vertices_feet,..}),location_feet:Some(origin),..}=&m.entities[i]else{panic!()};
 let mut witness=false;for (j,pt) in vertices_feet.iter().enumerate(){
    if pt[2]+origin[2]+0.1>=w.bounds[1][2]||pt[2]+origin[2]<w.bounds[0][2]+0.1{continue;}
    let mut x=m.clone();if let IfcEntity::BuildingElement{solid_shape:Some(SolidShape::FacetedBrep{vertices_feet,..}),..}=&mut x.entities[i]{vertices_feet[j][2]+=0.1;}
    if geometry_matches(&x,i,id,&w)&&net_value(&x,i,&w).is_none(){witness=true;break;}
 }
 assert!(witness,"missing projected-correct distorted skin negative");net_refused+=1;
 println!("net_consumer_positive=1 net_specific_refusals={net_refused} net_value_m2={v}");
 println!("consumer_positive=1 consumer_adverse_refused={seen}");Ok(())}
