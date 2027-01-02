//! A single source-bound review quarantine of a demonstrably false NetVolume.
//! The ten complete canonical current native graphs are the exact source
//! evidence audited by bimcollect/research/m64-cut-slab/audit_native.py.
//! Nothing is generalized to another slab, source graph, or release. No
//! replacement quantity, geometry change, unit change or admission claim.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::RecoveryEntry,
    entities::{BrepTriangle, Extrusion, IfcEntity, PropertySet, PropertyValue, SolidShape},
    m34_modern_slab_recovery::SuppressionEntry,
    step_writer::{self, Placement},
};
use crate::{RevitFile, control::WalkerControl, native_document::{self, Options}, native_metadata,
    native_parameters::ObjectGraph, native_saved_mesh};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

const OWNER: u64 = 1240492;
const TYPE: u64 = 441449;
const GUID: &str = "0jRGB2RNfBfhazsHnJUe1G";
const LEVEL: i64 = 9946;
const QTO: &str = "Qto_SlabBaseQuantities";
const METHOD: &str = "native_2026_exact_current_project_opening_disproves_net_equals_gross";
const FT: f64 = 0.3048;
const EPS: f64 = 1e-7; // Existing native source-proof feet tolerance; no geometry adjustment.
const SCHEMA_SHA: &str = "6459a9a93ebde32c26e4190de2756bf7a4592e63a0d142feca43c392ecdf8ac2";
const RECORD_PINS: &[(u64, u64, &str, usize, &str)] = &[
    (441449, 102, "00f5714d2e38400d74ef693cfa0b7c85231b58a0c34486c0dba5a3aeba843f4b", 475, "071dcd53d0f7f4f3ef3c34afc762f0932b903cf4c96e9a08ade6bfca1f1fca5d"),
    (441449, 103, "6cd728dd4fae5b898a10aa70c2d4cf309cab6dac08053021ff58875c80261f10", 2, "834f6e0ef6f1005bc64ce90168844b4ac9618fb9e6b50e56bbfd8217babe816c"),
    (1240491, 102, "32a5cb1e0300ef8cd74377d0900ce4468bcc12e3f2fb4665f1ff742639c13f3b", 2807, "799810f42db4a5e4e05f939c8122ca874e09a1d1d0ddade6e0667c10114f60c6"),
    (1240491, 103, "02b5ab493f50804b23564a17bc5fff1825393256244fcbbe6f489ffa02937b7f", 588, "ee8411f9061549cbd1eac5bf843b2c656b3c9946ac98d0bdce442a5cb2a71a98"),
    (1240492, 102, "9deb1146bb98dbbe9ed161cac4152a9ada20da825f962157319fe19bf7eb7eec", 3939, "1a353664a16d7fd99dfff7299e80bde3100c5e8649b2aa0f8b900a68cda19ff0"),
    (1240492, 103, "46d821966ab3667a809f1361a3a8ddd19031f9e82472f8a2f6c2a1a9c09eba77", 7920, "70d46dc47ed66312bb8a0aa1bb1f0927f8cb303e2c59b487aaebcd6e0acd558a"),
    (1240518, 102, "f21ef9ed20b97f4b42174bb2f2c2d5ca48403e9b502fae3a2815474dbd7bae9a", 2018, "7f48cce9fe97e693bce644ae093cd0e0de827c0c290975b0e0798afc9ff6dfac"),
    (1240518, 103, "f985b2cfe617bd7186e3735c15310aea0ebf61ea539d14d93c5ac7e510490f0f", 498, "2f62d853759f4e33fe1c45bae8fbfedfcbb10db7872646cf47bffca09678cad4"),
    (1240523, 102, "b970d9ee3288d9135927d83a2e30a6c7162715abaef7f9aed5f013fc0715fe44", 132, "e81241a9bce98e1e2fdd1ff78d81ed8a6eaac55b93fa11af6443bf6e8b21e8ea"),
    (1240523, 103, "27598706282210e2c9677b2b8e80535e321d8bdd8637958baf1a2e7166a0aa72", 1218, "5f064ae33715802acf1f38c613e0004d26b96521d5921af8d31f27143ff517ee"),
];
fn near(a: f64, b: f64) -> bool { a.is_finite() && b.is_finite() && (a-b).abs()<=EPS }
fn nearpt(a: [f64;3],b:[f64;3])->bool { (0..3).all(|k|near(a[k],b[k])) }
fn positive(a:f64)->bool { a.is_finite()&&a>0. }
fn unique<'a>(s:&'a PropertySet,k:&str)->Option<&'a PropertyValue> {
    let mut p=s.properties.iter().filter(|x|x.name==k);let v=&p.next()?.value;p.next().is_none().then_some(v)
}
fn stamp<'a>(s:&'a PropertySet,k:&str)->Option<&'a str>{
    match unique(s,k)?{ PropertyValue::Text(v)=>Some(v),_=>None }
}
fn qvalue(q:&PropertySet,name:&str,dim:u8)->Option<f64>{
    let v=match(unique(q,name)?,dim){
        (PropertyValue::LengthFeet(v)|PropertyValue::PositiveLengthFeet(v),1)
        |(PropertyValue::AreaSquareFeet(v),2)|(PropertyValue::VolumeCubicFeet(v),3)=>*v,
        _=>return None,
    };positive(v).then_some(v)
}
fn candidate_stamp(s:&PropertySet)->bool{
    s.name=="RvtElementRecordGeometry"&&stamp(s,"BodySource")==Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
    &&stamp(s,"RevitClass")==Some("Floor")
    &&matches!(unique(s,"ProfileResolved"),Some(PropertyValue::Boolean(false)))
    &&matches!(unique(s,"ThicknessResolved"),Some(PropertyValue::Boolean(true)))
    &&matches!(unique(s,"LevelBindResolved"),Some(PropertyValue::Boolean(true)))
    &&matches!(unique(s,"LevelElementId"),Some(PropertyValue::Integer(v)) if *v==LEVEL)
    &&matches!(unique(s,"Thickness"),Some(PropertyValue::LengthFeet(x)) if near(*x,1.))
}
/// The exact prior unresolved outer rectangle, not an independent authored
/// NetVolume. A present NetArea of any variant, duplicate leaves or any
/// different quantity are refused, not corrected by this measured rule.
fn held(q:&PropertySet,ex:&Extrusion)->Option<f64>{
    if q.name!=QTO||q.properties.len()!=4||ex.profile_override.is_some()||q.properties.iter().any(|p|p.name=="NetArea")
      || ![ex.width_feet,ex.depth_feet,ex.height_feet].iter().all(|&v|positive(v))
      || !near(ex.width_feet,12./FT)||!near(ex.depth_feet,8./FT)||!near(ex.height_feet,1.) {return None;}
    let area=qvalue(q,"GrossArea",2)?;let depth=qvalue(q,"Depth",1)?;
    let gross=qvalue(q,"GrossVolume",3)?;let net=qvalue(q,"NetVolume",3)?;
    let envelope=ex.width_feet*ex.depth_feet;
    let net_source=(96.-6.58)/(FT*FT)*ex.height_feet;
    (near(area,envelope)&&near(depth,1.)&&near(gross,envelope*depth)&&near(net,gross)
      &&positive(net_source)&&net>net_source*1.01).then_some(net)
}
fn graph_digest(r:&native_document::Record)->Option<String>{
    let guid=native_metadata::derive_default_ifc_guid(&r.identity.unique_id).ok()?;
    let graph=r.graph.as_ref()?;
    // Exact canonical serde_json serialization of the offline selected graph
    // probe's tuple, not a content-blind owner allowlist or approximate match.
    // Serialize all ordered objects/edges/fields; never store raw graph data.
    let data=serde_json::to_vec(&serde_json::json!({"id":r.identity.element_id,"class":r.class_name,
        "status":r.status,"channel":r.channel,"default_guid":guid,"edges":&graph.edges,
        "objects":graph.objects.iter().map(|o|serde_json::json!({"class":o.class_name,"token":o.token,
            "class_tag":o.class_tag,"fields":o.fields})).collect::<Vec<_>>() })).ok()?;
    Some(Sha256::digest(data).iter().map(|b|format!("{b:02x}")).collect())
}
fn pins_match(seen:&BTreeSet<(u64,u64)>)->bool {
    seen.len()==RECORD_PINS.len()&&RECORD_PINS.iter().all(|(i,c,_,_,_)|seen.contains(&(*i,*c)))
}
fn matching_pin(id:u64,ch:u64,digest:&str,body_bytes:usize,body_sha:&str)->bool {
    RECORD_PINS.iter().any(|(i,c,h,n,b)|*i==id&&*c==ch&&*h==digest&&*n==body_bytes&&*b==body_sha)
}
fn current_graph(rf:&mut RevitFile,control:&WalkerControl)->Option<ObjectGraph>{
    let ids=RECORD_PINS.iter().map(|v|v.0).collect::<BTreeSet<_>>();
    let options=Options{selected_ids:ids.clone(),channels:[102,103].into(),releases:2026..=2026,
        record_extras:true,max_graph_objects:1024,max_graph_values:40_000,..Default::default()};
    let mut seen=BTreeSet::new();let mut graphics=None;let mut body_bytes=0usize;
    let summary=native_document::extract_graphs(rf,&options,|r|{
        control.check()?;
        let id=r.identity.element_id;let ch=r.channel;
        anyhow::ensure!(r.status=="complete_bounded_graph"&&r.diagnostic.is_none()&&ids.contains(&id)
            && r.source.group.content_key.is_none()&&r.source.stream=="Partitions/0"&&seen.insert((id,ch)),"M64 exact current graph record refusal");
        body_bytes=body_bytes.checked_add(r.source.body_bytes).ok_or_else(||anyhow::anyhow!("M64 graph budget"))?;
        anyhow::ensure!(body_bytes<=4*1024*1024,"M64 graph budget");
        let digest=graph_digest(&r).ok_or_else(||anyhow::anyhow!("M64 canonical graph refusal"))?;
        anyhow::ensure!(matching_pin(id,ch,&digest,r.source.body_bytes,&r.source.body_sha256),"M64 canonical graph pin mismatch");
        if id==OWNER&&ch==103{graphics=r.graph;}
        Ok(())
    }).ok()?;
    (pins_match(&seen)&&summary.schema_sha256==SCHEMA_SHA&&summary.revit_version==2026&&summary.selected_indexed_elements==ids.len()&&summary.emitted_records==RECORD_PINS.len()
        && summary.complete_graph_records==RECORD_PINS.len()&&summary.unsupported_graph_records==0
        && summary.current_records_outside_route==0&&summary.graveyard_records==0
        && summary.unread_partitions.is_empty()&&summary.routed_to_unread_partitions.is_empty()
        && summary.selected_ids_without_records.is_empty()&&summary.requested_ids_absent_from_index.is_empty()
        && summary.refused_graph_ids.is_empty()&&rf.unread_streams().is_empty()&&control.check().is_ok())
        .then_some(graphics).flatten()
}
/// Independently bind actual retained decoded physical geometry to the
/// exact proven graph. The two dormant ghost faces have no emitted surface;
/// ten active planar faces and all ordered local vertices/triangles match.
fn physical_body(g:&ObjectGraph,origin:[f64;3],rot:Option<f64>,vertices:&[[f64;3]],triangles:&[BrepTriangle])->Option<()> {
    // The generic decoder counts the two known null-boundary historical
    // faces as unbounded rather than recognized empty trims. The exact raw
    // source/semantic pins and this explicit ghost/edge census are required
    // before treating their absence as accounted for in this measured lane.
    super::m64_cut_ghosts::explicit_dormant_faces(g)?;
    let m=native_saved_mesh::graphics(g);
    if m.has_collapsed_ruled_profile||m.unbounded_faces!=2||m.empty_trim_faces!=0
        ||m.quantity_auxiliary_faces!=0||!m.diagnostics.is_empty()||m.rejected_filters!=0
        ||m.excluded_visibility_branches!=0||m.excluded_non_surface_branches!=0||m.excluded_rendered_assets!=0
        ||m.primitives.len()!=10{return None;}
    let mut tags=BTreeSet::new();
    for p in &m.primitives{
        if p.source_owner_id.is_some()||p.object_index!=1||p.hidden||p.filtered||!p.regions.is_empty()
            ||!tags.insert(p.face_tag)||p.vertices.is_empty()||p.triangles.is_empty()
            ||p.vertices.iter().flatten().any(|v|!v.is_finite())
            ||p.triangles.iter().flatten().any(|&i|i as usize>=p.vertices.len()){return None;}
    }
    if tags!=BTreeSet::from([0,1,2,5,9,13,48,51,53,55]){return None;}
    let (v,t)=super::saved_meshes::local_mesh(&m.primitives,origin,rot);
    if v!=vertices||t!=triangles||v.len()!=48||t.len()!=32{return None;}
    // Both expected authored native rings' sixteen actual world vertices
    // are present with no extra vertex candidates. Tolerance is the existing
    // source-proof bound, never used to move or weld a vertex.
    let mut corners=Vec::new();
    for (x0,y0,x1,y1) in [(0.,0.,12.,8.),(0.9,1.4,2.3,6.1)]{
        for x in [x0,x1]{for y in [y0,y1]{for z in [3.-FT,3.]{corners.push([x/FT,y/FT,z/FT]);}}}
    }
    let mut present=BTreeSet::new();
    for p in m.primitives.iter().flat_map(|p|&p.vertices){
        let hits=corners.iter().enumerate().filter(|(_,q)|nearpt(*p,**q)).map(|(i,_)|i).collect::<Vec<_>>();
        if hits.len()!=1{return None;}present.insert(hits[0]);
    }
    (present.len()==corners.len()).then_some(())
}
pub(super) fn suppress(rf:&mut RevitFile,model:&mut IfcModel,recovered:&[RecoveryEntry],control:&WalkerControl)->Vec<SuppressionEntry>{
    if model.global_ids.revit_version!=Some(2026)||rf.layout_release().ok()!=Some(2026)||rf.export_phase().is_some()||control.check().is_err(){return Vec::new();}
    // Cheap exact native owner prefilter before any source reads/allocation.
    let target_tag=OWNER.to_string();
    let mut targets=model.entities.iter().enumerate().filter(|(_,e)|matches!(e,
        IfcEntity::BuildingElement{type_guid:Some(tag),..} if tag==&target_tag));
    let Some((target,e))=targets.next()else{return Vec::new();};if targets.next().is_some(){return Vec::new();}
    let IfcEntity::BuildingElement{ifc_type,predefined_type,property_set:Some(s),location_feet:Some(origin),rotation_radians:rot,
        extrusion:Some(ex),solid_shape:Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),
        representation_map_index:None,host_element_index:None,..}=e else{return Vec::new();};
    if ifc_type!="IFCSLAB"||predefined_type.as_deref()!=Some("FLOOR")||!candidate_stamp(s)
        ||rot.is_some_and(|v|v!=0.)||vertices_feet.len()!=48||triangles.len()!=32
        ||!nearpt(*origin,[6./FT,4./FT,(3.-FT)/FT])||recovered.iter().any(|r|r.element_id==target_tag)
        ||model.body_pieces.contains_key(&target)||model.body_pieces.values().flatten().any(|&i|i==target)
        ||model.opening_cuts.contains_key(&target)||model.opening_solids.contains_key(&target)
        ||model.quantity_opening_cut_overrides.contains_key(&target)
        ||!matches!(step_writer::placements(model).get(target),Some(Some(Placement::OnStorey(_)))){return Vec::new();}
    if model.element_type_ids.get(&(OWNER as u32)).copied()!=Some(TYPE as u32){return Vec::new();}
    let Some(layers)=model.element_layers.get(&(OWNER as u32))else{return Vec::new();};
    if !layers.stacked||layers.layers.len()!=1||!near(layers.layers[0].width_feet,1.){return Vec::new();}
    let mut qpos=None;
    for (i,e) in model.entities.iter().enumerate(){match e{
        IfcEntity::VoidOpening{host,..}|IfcEntity::HostedCutOpening{host,..}|IfcEntity::WallProfileOpening{host,..}
        |IfcEntity::WallProfilePocket{host,..}|IfcEntity::WallCutOpening{host,..}
        |IfcEntity::BuildingElement{host_element_index:Some(host),..} if *host==target=>return Vec::new(),
        IfcEntity::Aggregate{whole,parts} if *whole==target||parts.contains(&target)=>return Vec::new(),
        IfcEntity::ElementPropertySet{element,set} if *element==target&&set.name==QTO=>{
            if qpos.replace(i).is_some(){return Vec::new();}
        },_=>{}}}
    let Some(pos)=qpos else{return Vec::new();};let IfcEntity::ElementPropertySet{set:q,..}=&model.entities[pos]else{return Vec::new();};
    let Some(prior)=held(q,ex)else{return Vec::new();};
    let guids=step_writer::element_global_ids(model);
    if guids.get(target).and_then(|v|v.as_deref())!=Some(GUID)||guids.iter().filter(|g|g.as_deref()==Some(GUID)).count()!=1{return Vec::new();}
    let Some(g)=current_graph(rf,control)else{return Vec::new();};
    if physical_body(&g,*origin,*rot,vertices_feet,triangles).is_none()||control.check().is_err(){return Vec::new();}
    let IfcEntity::ElementPropertySet{set,..}=&mut model.entities[pos]else{return Vec::new();};
    set.properties.retain(|p|p.name!="NetVolume");
    vec![SuppressionEntry{element_id:target_tag,ifc_global_id:GUID.into(),ifc_class:"IFCSLAB",qto_set:QTO,
        field:"NetVolume",prior_value:prior*FT*FT*FT,unit:"m3",method:METHOD}]
}

#[cfg(test)]mod tests{
    use super::*;use super::super::entities::Property;
    #[test]fn pins_require_every_exact_pair_and_digest(){
        let mut seen=BTreeSet::new();for &(id,ch,h,n,b) in RECORD_PINS{
            assert!(matching_pin(id,ch,h,n,b));assert!(!matching_pin(id,ch,"00",n,b));assert!(!matching_pin(id,104,h,n,b));assert!(!matching_pin(id+1,ch,h,n,b));assert!(!matching_pin(id,ch,h,n+1,b));assert!(!matching_pin(id,ch,h,n,"00"));assert!(seen.insert((id,ch)));
        }
        assert!(pins_match(&seen));seen.remove(&(OWNER,103));assert!(!pins_match(&seen));seen.insert((OWNER,103));seen.insert((OWNER,104));assert!(!pins_match(&seen));
    }
    #[test]fn held_requires_exact_unresolved_rectangle_and_no_independent_net(){
        let ex=Extrusion::rectangle(12./FT,8./FT,1.);let area=ex.width_feet*ex.depth_feet;
        let q=PropertySet{name:QTO.into(),properties:[("GrossArea",PropertyValue::AreaSquareFeet(area)),
            ("Depth",PropertyValue::PositiveLengthFeet(1.)),("GrossVolume",PropertyValue::VolumeCubicFeet(area)),
            ("NetVolume",PropertyValue::VolumeCubicFeet(area))].into_iter().map(|(name,value)|Property{name:name.into(),value}).collect()};
        assert_eq!(held(&q,&ex),Some(area));
        for i in 0..4{let mut bad=q.clone();bad.properties.push(bad.properties[i].clone());assert!(held(&bad,&ex).is_none());
            let mut bad=q.clone();bad.properties[i].value=PropertyValue::Real(1.);assert!(held(&bad,&ex).is_none());}
        let mut bad=q.clone();bad.properties[3].value=PropertyValue::VolumeCubicFeet((96.-6.58)/(FT*FT));assert!(held(&bad,&ex).is_none());
        let mut bad=q.clone();bad.properties[3].name="NetArea".into();assert!(held(&bad,&ex).is_none());
        assert!(held(&q,&Extrusion::rectangle(11./FT,8./FT,1.)).is_none());
        assert!(held(&q,&Extrusion::rectangle(12./FT,8./FT,0.)).is_none());
    }
    #[test]fn positive_typed_unique_quantity_only(){
        let mut q=PropertySet{name:QTO.into(),properties:vec![Property{name:"NetVolume".into(),value:PropertyValue::VolumeCubicFeet(5.)}]};
        assert_eq!(qvalue(&q,"NetVolume",3),Some(5.));assert!(qvalue(&q,"NetVolume",2).is_none());q.properties.push(q.properties[0].clone());assert!(qvalue(&q,"NetVolume",3).is_none());q.properties.pop();q.properties[0].value=PropertyValue::VolumeCubicFeet(f64::NAN);assert!(qvalue(&q,"NetVolume",3).is_none());
    }
}
