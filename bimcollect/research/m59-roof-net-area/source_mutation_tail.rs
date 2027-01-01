// Appended to the exact source module by generate_replays.py; public fixture only.
fn mutate(g:&ObjectGraph,i:usize,path:&str,value:serde_json::Value)->ObjectGraph{let mut g=g.clone();let mut f=g.objects[i].fields.to_json();*f.pointer_mut(path).unwrap()=value;g.objects[i].fields=Fv::from_value(&f);g}
fn index(g:&ObjectGraph,cls:&str)->usize{let n=g.objects.iter().position(|x|x.class_name==cls).unwrap();n}
fn mutation_check(g:&ObjectGraph,changes:Vec<(usize,&'static str,serde_json::Value)>,test:impl Fn(&ObjectGraph)->bool)->usize {assert!(test(g));for(i,path,val)in &changes{assert!(!test(&mutate(g,*i,path,val.clone())),"mutation passed: {:?}",path);}changes.len()}
pub(crate) fn replay(rf:&mut RevitFile,id_:u64)->Result<()> {use serde_json::json as j;
 let rs=read(rf,&[id_],102)?;let g=graph(&rs[&id_])?;let r=roof(g,id_)?;let idx=|c:&str| index(g,c);let native_count=mutation_check(g,vec![
 (0,"/m_id/m_id/m_id64",j!(id_+1)),(0,"/m_extrusionDepth/0",j!(0.1)),(0,"/m_extrusionDepthAuto",j!(true)),(0,"/m_baseOffset",j!(1.)),(0,"/m_cutSketchId/m_id/m_id64",j!(123)),(0,"/m_designOptionId/m_id/m_id64",j!(123)),(0,"/m_demolishedPhaseId/m_id/m_id64",j!(123)),(0,"/m_pRefFaces",j!([1])),(0,"/m_curtainAuxData/m_mullionTdFlags",j!(1)),
 (idx("RoofExtrusionHelper"),"/m_complete",j!(false)),(idx("CurveLoop"),"/m_open",j!(false)),(idx("GeomStepList"),"/m_bRepCutOutGList",j!([{}])),(idx("GeomStepList"),"/m_bRepAdjustSnapshot/pointer_token",j!(1)),(idx("CutSweepGStep"),"/m_faceHistTable",j!([{}])),(idx("SlabShapeEditGStep"),"/m_dormant",j!(false)),(idx("SlabShapeEditGStep"),"/m_cornerVertices",j!([{}])),(idx("ExtrusionGStep"),"/m_edgeHistTable/0/m_edgeHist/m_keys/0",j!(19)),(idx("ExtrusionGStep"),"/m_faceHistTable/0/m_faceHist/m_keys/0",j!(19)),(idx("GeomTable"),"/m_table/0/m_geomGeneratorId",j!(13)),(idx("CutSweepGStep"),"/m_pElem/pointer_token",j!(77)),(idx("GNurbSpline"),"/m_Rational",j!(true)),(idx("GNurbSpline"),"/m_ctrlPoints/0/m_w",j!(2.0)),(idx("GNurbSpline"),"/m_ctrlPoints/2/m_Point/1",j!(999.)),(idx("GNurbSpline"),"/m_ctrlPoints/2/m_Point/0",j!(-999.)),(idx("GNurbSpline"),"/m_Knots",j!([]))],|g|roof(g,id_).is_ok());
 let aux=read(rf,&[r.sketch,r.ty],102)?;let sk=graph(&aux[&r.sketch])?;let(line,pl)=sketch(sk,r.sketch,&r,id_)?;let n2=mutation_check(sk,vec![(0,"/m_userId/m_id/m_id64",j!(id_+1)),(0,"/m_isEdited",j!(1)),(0,"/m_curveObjIdxMap/0/second",j!(1)),(index(sk,"GNurbSpline"),"/m_ctrlPoints/2/m_Point/2",j!(999.)),(index(sk,"Plane"),"/m_origin/1",j!(999.))],|sk|sketch(sk,r.sketch,&r,id_).is_ok());
 let ty=graph(&aux[&r.ty])?;let thick=type_thickness(ty,r.ty)?;let n3=mutation_check(ty,vec![(index(ty,"CompoundStructure"),"/m_variableLayerIdx",j!(0)),(index(ty,"CompoundStructure"),"/m_endCap",j!(1)),(index(ty,"CompoundStructure"),"/m_layers/0/m_layerWidth",j!(0.0)),(index(ty,"CompoundStructure"),"/m_layers/0/m_profileId/m_id/m_id64",j!(22))],|ty|type_thickness(ty,r.ty).is_ok());
 let cr=read(rf,&[line,pl],102)?;let cv=graph(&cr[&line])?;let n4=mutation_check(cv,vec![(index(cv,"SketchMembership"),"/m_groupId/m_id/m_id64",j!(r.sketch+1)),(0,"/m_sketchPlaneId/m_id/m_id64",j!(pl+1)),(index(cv,"CurveElemDriver"),"/m_flip",j!(true)),(index(cv,"GNurbSpline"),"/m_ctrlPoints/2/m_Point/2",j!(999.))],|cv|curve(cv,line,&r,pl).is_ok());let pg=graph(&cr[&pl])?;let n5=mutation_check(pg,vec![(0,"/m_userId/m_id/m_id64",j!(r.sketch+1)),(index(pg,"Trf"),"/m_or/1",j!(999.)),(index(pg,"Trf"),"/m_3x3/2/1",j!(-1.))],|pg|plane(pg,pl,&r).is_ok());
 let geom=read(rf,&[id_],103)?;let gg=graph(&geom[&id_])?;let n6=mutation_check(gg,vec![(0,"/m_elementId",j!(id_+1)),(0,"/m_flags",j!(1)),(0,"/m_gElemType",j!(2)),(0,"/m_tightbBox/1/1",j!(999.)),(index(gg,"Geometry"),"/m_flags",j!(1)),(index(gg,"Face"),"/m_cutType",j!(1)),(index(gg,"EdgeLoop"),"/m_open",j!(true)),(index(gg,"EdgeLoop"),"/m_nextLoop/pointer_token",j!(1)),(index(gg,"Edge"),"/m_firstAndLastEdgePnts/0/uv/1/0",j!(0.1)),(index(gg,"RuledSurf"),"/m_orientFlag",j!(false)),(index(gg,"GHermiteSpline"),"/m_NodeArray/0/m_iTangent/0",j!(-999.)),(index(gg,"RuledSurf"),"/m_Envelope/m_corners/1/0",j!(0.5)),(index(gg,"Plane"),"/m_origin/0",j!(999.)),(index(gg,"Geometry"),"/m_pFaces",j!([]))],|gg|graphics(gg,id_,&r,thick).is_ok());
 // Individually matching knot/tangent within EPS is insufficient for the
 // paired ruled Jacobian. Refuse a sub-EPS x difference and a small y
 // tangent difference whose Bezier control escapes the admitted strip.
 let first=index(gg,"GHermiteSpline");let second=first+1;
 let x=gg.objects[second].fields["m_NodeArray"][0]["m_iPoint"][0].as_f64().unwrap();
 assert!(graphics(&mutate(gg,second,"/m_NodeArray/0/m_iPoint/0",j!(x+1e-10)),id_,&r,thick).is_err());
 assert!(graphics(&mutate(gg,second,"/m_NodeArray/0/m_iTangent/1",j!(7e-9)),id_,&r,thick).is_err());
 // Construct a new reciprocal linked ring with opposite UV sides adjacent,
 // while preserving the same four native edges/face assignments.
 let carrier=index(gg,"Geometry");let fs=list(gg,carrier,&gg.objects[carrier].fields["m_pFaces"],"Face",6)?;let es=list(gg,carrier,&gg.objects[carrier].fields["m_pEdges"],"Edge",12)?.into_iter().collect::<BTreeSet<_>>();
 let top=*fs.iter().find(|&&f|{let s=ref_index(gg,f,&gg.objects[f].fields["m_pSurf"]).unwrap();if gg.objects[s].class_name!="RuledSurf"{return false;}let q=ref_index(gg,s,&gg.objects[s].fields["m_pProfileCurve1"]).unwrap();top_profile(&gg.objects[q].fields,&r.shape,r.shape.pts[0][1]+r.run).is_ok()}).unwrap();let l=ref_index(gg,top,&gg.objects[top].fields["m_pFirstLoop"])?;let cr=ring(gg,top,&es)?;let wrong_order=[cr[0],cr[2],cr[1],cr[3]];let mut changed=gg.clone();for i in 0..4{let e=wrong_order[i];let prior=if i==0{l}else{wrong_order[i-1]};let next=if i==3{l}else{wrong_order[i+1]};let side=edge_side(gg,e,top)?;changed=mutate(&changed,e,&format!("/m_prev/{side}/pointer_token"),j!(gg.objects[prior].token));changed=mutate(&changed,e,&format!("/m_next/{side}/pointer_token"),j!(gg.objects[next].token));}assert_eq!(ring(&changed,top,&es)?,wrong_order);assert!(graphics(&changed,id_,&r,thick).is_err());
 let bottom=first+2;assert!(graphics(&mutate(gg,bottom,"/m_NodeArray/1/m_iPoint/2",j!(99.)),id_,&r,thick).is_err());assert!(graphics(&mutate(gg,bottom,"/m_NodeArray/1/m_iTangent/0",j!(-9.)),id_,&r,thick).is_err());let bottom_surf=gg.objects.iter().enumerate().filter(|(_,o)|o.class_name=="RuledSurf").nth(1).unwrap().0;assert!(graphics(&mutate(gg,bottom_surf,"/m_orientFlag",j!(false)),id_,&r,thick).is_err());assert!(graphics(gg,id_,&r,thick+0.01).is_err());let mut wrong=r.clone();wrong.run+=0.01;assert!(graphics(gg,id_,&wrong,thick).is_err());let mut wrong=r.clone();wrong.shape.pts[2][2]+=1.;assert!(graphics(gg,id_,&wrong,thick).is_err());
 // NetArea-specific negative controls, with the M58 projected proof
 // intentionally retained on these sub-EPS source geometry changes.
 let witness=graphics(gg,id_,&r,thick)?;
 let net=witness.2.context("actual projected positive lacked net area")?;
 assert!(net[0]>0. && net[1]>net[0]);
 let mut net_refused=0;
 let check_net_refusal=|changed:&ObjectGraph| {
     let w=graphics(changed,id_,&r,thick).expect("M58 refusal instead of isolated M59 refusal");
     assert!(w.2.is_none(),"unexpected native net area admission");
 };
 let top_s=ref_index(gg,top,&gg.objects[top].fields["m_pSurf"])?;
 let ta=ref_index(gg,top_s,&gg.objects[top_s].fields["m_pProfileCurve1"])?;
 let tb=ref_index(gg,top_s,&gg.objects[top_s].fields["m_pProfileCurve2"])?;
 let native_x=gg.objects[ta].fields["m_NodeArray"][0]["m_iPoint"][0].as_f64().unwrap();
 let both=mutate(&mutate(gg,ta,"/m_NodeArray/0/m_iPoint/0",j!(native_x+1e-9)),tb,"/m_NodeArray/0/m_iPoint/0",j!(native_x+1e-9));
 check_net_refusal(&both);net_refused+=1;
 let ya=gg.objects[ta].fields["m_NodeArray"][0]["m_iPoint"][1].as_f64().unwrap();
 let yb=gg.objects[tb].fields["m_NodeArray"][0]["m_iPoint"][1].as_f64().unwrap();
 let both=mutate(&mutate(gg,ta,"/m_NodeArray/0/m_iPoint/1",j!(ya+1e-9)),tb,"/m_NodeArray/0/m_iPoint/1",j!(yb+1e-9));
 check_net_refusal(&both);net_refused+=1;
 let envelope=gg.objects[top_s].fields["m_Envelope"]["m_corners"][0][0].as_f64().unwrap();
 check_net_refusal(&mutate(gg,top_s,"/m_Envelope/m_corners/0/0",j!(envelope-1e-10)));net_refused+=1;
 let e=*cr.iter().find(|&&e|{let side=edge_side(gg,e,top).unwrap();let f=&gg.objects[e].fields;let p=point::<2>(&f["m_firstAndLastEdgePnts"][0]["uv"][side]).unwrap();let q=point::<2>(&f["m_firstAndLastEdgePnts"][1]["uv"][side]).unwrap();allowed_rect_side(p,q).unwrap().0==1}).unwrap();
 let side=edge_side(gg,e,top)?;let f=&gg.objects[e].fields;let old=point::<2>(&f["m_firstAndLastEdgePnts"][0]["uv"][side])?[1];
 let shift=if old< -0.5{5e-11}else{-5e-11};
 check_net_refusal(&mutate(gg,e,&format!("/m_firstAndLastEdgePnts/0/uv/{side}/1"),j!(old+shift)));net_refused+=1;
 println!("net_native_positive=1 net_specific_refusals={net_refused} net_bounds_ft2={net:?}");
 println!("source_mutations_refused={} source_group_counts={:?}",native_count+n2+n3+n4+n5+n6+9,[native_count,n2,n3,n4,n5,n6,9]);Ok(())}
