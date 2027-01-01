fn mutate(g:&ObjectGraph, i:usize,path:&str,v:serde_json::Value)->ObjectGraph{
    let mut g=g.clone();let mut f=g.objects[i].fields.to_json();*f.pointer_mut(path).expect(path)=v;g.objects[i].fields=Fv::from_value(&f);g
}
fn idx(g:&ObjectGraph,c:&str)->usize{g.objects.iter().position(|o|o.class_name==c).unwrap()}
fn checked(g:&ObjectGraph, cases:&[(usize,&str,serde_json::Value)], check:impl Fn(&ObjectGraph)->bool)->usize{
    assert!(check(g),"positive proof refused");
    for (i,p,v) in cases {assert!(!check(&mutate(g,*i,p,v.clone())),"false accept {p}");}
    cases.len()
}
fn main()->anyhow::Result<()>{
    use serde_json::json as j;
    let mut args=std::env::args().skip(1);
    let path=args.next().unwrap();let id:u64=args.next().unwrap().parse()?;
    let mut f=RevitFile::open(&path)?;
    let c=WalkerControl::default();let mut budget=AggregateBudget::default();
    let m=read_suppression_graphs(&mut f,[id].into(),102,&c,&mut budget).unwrap();
    let g=&m[&id];let p=native_l_profile(g,id).expect("native floor proof");
    let n1=checked(g,&[
        (0,"/m_id/m_id/m_id64",j!(id+1)),
        (0,"/m_dummy",j!(true)),(0,"/m_moribund",j!(true)),
        (0,"/m_docAccess/m_pDoc/pointer_token",j!(2)),(0,"/m_createdPhaseId/m_id/m_id64",j!(-1)),
        (0,"/m_designOptionId/m_id/m_id64",j!(2)),(0,"/m_demolishedPhaseId/m_id/m_id64",j!(2)),
        (0,"/m_oGeomToElemMap/pointer_token",j!(5)),(0,"/m_top",j!(1.0)),(0,"/m_bottom",j!(1.0)),
        (idx(g,"GeomStepList"),"/m_bRepCutOutGList",j!([{}])),
        (idx(g,"GeomStepList"),"/m_bRepAdjustSnapshot/pointer_token",j!(3)),
        (idx(g,"SlabShapeEditGStep"),"/m_dormant",j!(false)),
        (idx(g,"SlabShapeEditGStep"),"/m_cornerVertices",j!([{}])),
        (idx(g,"ExtrusionGStep"),"/m_faceHistTable/0/m_faceHist/m_keys/0",j!(9)),
        (idx(g,"ExtrusionGStep"),"/m_faceHistTable/1/m_id",j!(1)),
        (idx(g,"FloorExtrusionHelper"),"/m_complete",j!(false)),
        (idx(g,"CeilingAndFloorPatternHelper"),"/m_substituteFaceMap",j!([{}])),
        (idx(g,"CurveLoop"),"/m_open",j!(true)),(idx(g,"CurveLoop"),"/m_curves",j!([])),
        (idx(g,"GLine"),"/m_dirVec/2",j!(0.001)),(idx(g,"GLine"),"/m_endParams/0",j!(-10.0)),
    ],|g|native_l_profile(g,id).is_some());
    let aux=read_suppression_graphs(&mut f,[p.sketch,p.ty].into(),102,&c,&mut budget).unwrap();
    let sk=&aux[&p.sketch];
    let n2=checked(sk,&[
        (0,"/m_userId/m_id/m_id64",j!(id+1)),(0,"/m_docAccess/m_pDoc/pointer_token",j!(2)),
        (0,"/m_isEdited",j!(1)),(0,"/m_createdPhaseId/m_id/m_id64",j!(1)),
        (0,"/m_designOptionId/m_id/m_id64",j!(2)),(0,"/m_flipXY",j!(true)),
        (0,"/m_curveObjIdxMap/0/second",j!(1)),(0,"/m_curveObjIdxMap/0/first/m_id/m_id64",j!(id)),
        (idx(sk,"Plane"),"/m_origin/0",j!(1.0)),(idx(sk,"VarSketchLineSegObj"),"/m_unbounded",j!(true)),
        (idx(sk,"FloorCurveData"),"/m_definesHeight",j!(true)),(idx(sk,"FloorCurveData"),"/m_offset",j!(1.0)),
        (idx(sk,"JoistSystemDirSpanData"),"/m_bDirectionEdge",j!(false)),
        (idx(sk,"GLine"),"/m_endParams/1",j!(1.0)),
    ],|g|corroborate_sketch(g,id,&p).is_some());
    let ty=&aux[&p.ty];
    let n3=checked(ty,&[
        (0,"/m_id/m_id/m_id64",j!(p.ty+1)),(0,"/m_docAccess/m_pDoc/pointer_token",j!(2)),
        (0,"/m_dummy",j!(true)),(0,"/m_createdPhaseId/m_id/m_id64",j!(1)),
        (idx(ty,"CompoundStructure"),"/m_variableLayerIdx",j!(0)),
        (idx(ty,"CompoundStructure"),"/m_openingWrapping",j!(1)),
        (idx(ty,"CompoundStructure"),"/m_layers/0/m_layerWidth",j!(0.5)),
        (idx(ty,"CompoundStructure"),"/m_layers/0/m_profileId/m_id/m_id64",j!(42)),
    ],|g|corroborate_floor_type(g,&p).is_some());
    let raw=read_suppression_graphs(&mut f,[id].into(),103,&c,&mut budget).unwrap();
    let gg=&raw[&id];
    let mut f2=RevitFile::open(&path)?;
    let run=rvt::ifc::run_export(&mut f2,&rvt::ifc::ExportOptions::default().with_bimcollect_takeoff(true))?;
    let m=run.model;
    let (i,e)=m.entities.iter().enumerate().find(|(_,e)| matches!(e, IfcEntity::BuildingElement{type_guid:Some(t),..} if t==&id.to_string())).unwrap();
    let IfcEntity::BuildingElement{property_set:Some(s),extrusion:Some(ex),location_feet:Some(origin),rotation_radians,solid_shape:Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),..}=e else{panic!("model target");};
    let q=m.entities.iter().find_map(|s|match s{IfcEntity::ElementPropertySet{element,set} if *element==i&&set.name==QTO=>Some(set),_=>None}).unwrap();
    let prism=prism_measure(vertices_feet,triangles).expect("actual prewriter closed prism");
    let prior=unresolved_rectangle(s,ex,q,prism).expect("actual prior rectangle");
    let n4=checked(gg,&[
        (0,"/m_elementId",j!(id+1)),(0,"/m_GInfo/m_tag",j!(id+1)),(0,"/m_gElemType",j!(1)),(0,"/m_flags",j!(1)),
        (0,"/m_subNodes",j!([])),(idx(gg,"Geometry"),"/m_flags",j!(1)),
        (idx(gg,"Geometry"),"/m_geometryTag",j!(1)),(idx(gg,"Geometry"),"/m_pFaces",j!([])),
        (idx(gg,"Face"),"/m_GInfo/m_tag",j!(1)),
        (idx(gg,"Plane"),"/m_origin/0",j!(500.0)),
    ],|g|exact_source_graphics(g,id,&p,*origin,*rotation_radians,vertices_feet,triangles,prior,&mut AggregateBudget::default()).is_some());
    let mut n5=0;
    let mut ex_bad=ex.clone();ex_bad.width_feet*=2.0;assert!(unresolved_rectangle(s,&ex_bad,q,prism).is_none());n5+=1;
    let mut q_bad=q.clone();q_bad.properties.retain(|q|q.name!="GrossVolume");assert!(unresolved_rectangle(s,ex,&q_bad,prism).is_none());n5+=1;
    let mut q_bad=q.clone();q_bad.properties.push(q_bad.properties[0].clone());assert!(unresolved_rectangle(s,ex,&q_bad,prism).is_none());n5+=1;
    let mut s_bad=s.clone();for v in &mut s_bad.properties{if v.name=="ProfileResolved"{v.value=PropertyValue::Boolean(true);}}
    assert!(unresolved_rectangle(&s_bad,ex,q,prism).is_none());n5+=1;
    let mut prior_bad=prior;prior_bad.width_x+=1.0;assert!(exact_source_graphics(gg,id,&p,*origin,*rotation_radians,vertices_feet,triangles,prior_bad,&mut AggregateBudget::default()).is_none());n5+=1;
    let mut vbad=vertices_feet.clone();vbad[0][0]+=0.01;
    assert!(exact_source_graphics(gg,id,&p,*origin,*rotation_radians,&vbad,triangles,prior,&mut AggregateBudget::default()).is_none());n5+=1;
    let mut tbad=triangles.clone();tbad.pop();
    assert!(exact_source_graphics(gg,id,&p,*origin,*rotation_radians,vertices_feet,&tbad,prior,&mut AggregateBudget::default()).is_none());n5+=1;
    let mut m=m;
    let stale=RecoveryEntry{element_id:id.to_string(),qto_set:QTO,field:"NetVolume"};
    assert!(suppress_2024_unresolved_rectangles(&mut f2,&mut m,&[stale],&c).is_empty());n5+=1;
    for mode in 0..4 {
        let mut edited=m.clone();
        match mode {
            0=>{edited.entities.push(edited.entities[i].clone());},
            1=>{edited.entities.push(IfcEntity::Aggregate{whole:i,parts:vec![0]});},
            2=>{edited.element_type_ids.insert(id as u32,999_999);},
            3=>{edited.entities.push(IfcEntity::ElementPropertySet{element:i,set:PropertySet{name:QTO.into(),properties:vec![]}});},
            _=>unreachable!()
        }
        assert!(suppress_2024_unresolved_rectangles(&mut f2,&mut edited,&[],&c).is_empty(),"integrated adverse {mode}");
        n5+=1;
    }
    let entries=suppress_2024_unresolved_rectangles(&mut f2,&mut m,&[],&c);
    assert_eq!(entries.len(),3,"actual integrated source proof");
    assert!(entries.iter().all(|r|r.element_id==id.to_string()&&r.method==SUPPRESSION_METHOD));
    println!("{}",j!({"positive_native_graphs":4,"native_floor_mutations_refused":n1,"sketch_mutations_refused":n2,"type_mutations_refused":n3,"native_graphics_mutations_refused":n4,"consumer_mutations_refused":n5,
      "actual_source_area_m2":p.area*FT*FT,"actual_source_volume_m3":p.area*(p.top-p.bottom)*FT*FT*FT,
      "actual_prior_gross_area_m2":prior.area*FT*FT,"actual_prior_gross_volume_m3":prior.gross_volume*FT*FT*FT,"actual_prior_net_volume_m3":prior.net_volume*FT*FT*FT}));
    Ok(())
}
