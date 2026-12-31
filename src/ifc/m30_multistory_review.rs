//! Opt-in, Revit 2024-only direct multistory-cell review (#1977, RE-642).
//!
//! A complete source plan is required before any copy is written. The narrow
//! profile is a straight stair carried by one run, two supports and two
//! single-symbol vertical-translation railings, with exact native owner IDs.
//! No standard base quantity is created for a copied occurrence. Unqualified
//! source/geometry, property/material/host dependencies or duplicate GUIDs
//! refuse the entire explicitly requested review, not an inferred fallback.
use anyhow::{Context, Result, ensure};
use std::collections::{BTreeMap, BTreeSet};

use super::IfcModel;
use super::entities::{BrepTriangle, IfcEntity, ProfileDef, Property, PropertySet, PropertyValue, SolidShape};
use super::multistory_stairs::MULTISTORY_COPY_PROPERTY;
use crate::RevitFile;
use crate::graph_value::Fv;
use crate::native_document::{Options, Record, extract_graphs};
use crate::native_graphics_traversal::select_graphics_with_resolver;
use crate::native_parameters::{GraphObject, ObjectGraph};
use crate::native_saved_mesh::{Primitive, graphics_with_resolver, pointer};

const MAX_STAIR_RECORDS: usize = 512;
const MAX_COPIES: usize = 256;
const MAX_PRODUCTS: usize = 4096;
const MAX_PRIMITIVES: usize = 4096;
const MAX_PROBE_BYTES: usize = 64 << 20;
const MAX_RAIL_VERTICES: usize = 100_000;
const MAX_COPY_SERIALIZED_BYTES: usize = 64 << 20;
const EPS_FT: f64 = 1e-7;

type Level = (u64, f64, usize); // native Level id, elevation feet, storey index
#[derive(Clone)]
struct Owner { id: u64, class: &'static str, guid: String }
struct Stair { owners: Vec<Owner>, levels: Vec<Level> }
struct Rail { full: Vec<Primitive>, single: Vec<Primitive> }
pub(super) struct Review { stairs: Vec<Stair>, rails: BTreeMap<u64,Rail> }

fn id(v: &Fv) -> Option<u64> {
    let n=v.get("m_id")?.get("m_id64")?.as_i64()?;
    u64::try_from(n).ok().filter(|v| *v>0)
}
fn one<'a>(g: &'a ObjectGraph, class: &str) -> Result<&'a GraphObject> {
    let mut found=g.objects.iter().filter(|o|o.class_name==class);
    let node=found.next().context("required native class missing")?;
    ensure!(found.next().is_none(),"ambiguous native class"); Ok(node)
}
fn graph<'a>(r:&'a Record, expected:u64, channel:u64) -> Result<&'a ObjectGraph> {
    ensure!(r.identity.element_id==expected && r.channel==channel && r.status=="complete_bounded_graph"
        && r.diagnostic.is_none() && r.source.body_sha256.len()==64,"unqualified native record");
    r.graph.as_ref().context("native graph missing")
}
fn owner(r:&Record, expected:u64, native:&str, class:&'static str) -> Result<Owner> {
    let g=graph(r,expected,102)?;
    let root=g.objects.first().context("native root missing")?;
    ensure!(root.class_name==native && r.class_name.as_deref()==Some(native)
        && root.fields.get("m_id").and_then(id)==Some(expected),"owner/root/class mismatch");
    let guid=crate::native_metadata::derive_default_ifc_guid(&r.identity.unique_id)?;
    Ok(Owner{id:expected,class,guid})
}
fn pairs(v:&Fv) -> Result<Vec<u64>> {
    let data=v.get("m_data").and_then(Fv::as_array).context("missing native pair array")?;
    ensure!(data.len()<=MAX_COPIES,"native pair budget");
    let mut ids=BTreeSet::new();let mut indexes=BTreeSet::new();let mut out=Vec::new();
    for p in data {
        let n=p.get("m_index").and_then(Fv::as_i64).filter(|n|*n>=0).context("bad native pair index")?;
        let member=p.get("m_elementId").and_then(id).context("bad native pair member")?;
        ensure!(ids.insert(member)&&indexes.insert(n),"duplicate native pair");out.push(member);
    }
    Ok(out)
}
fn consecutive(v:&Fv, first:i64, next:i64)->Result<()> {
    let data=v.get("m_data").and_then(Fv::as_array).context("missing native pair array")?;
    let idx=data.iter().map(|e|e.get("m_index").and_then(Fv::as_i64).context("missing pair index")).collect::<Result<BTreeSet<_>>>()?;
    ensure!(next==first+i64::try_from(data.len())? && idx==(first..next).collect(),"noncontiguous native repeat/group index profile");Ok(())
}
fn empty_pattern(g:&ObjectGraph, class:&str)->Result<()> {
    let h=one(g,class)?;
    for key in ["m_PatternPositionMap","m_substituteFaceMap"] {
        ensure!(h.fields.get(key).and_then(Fv::as_array).is_some_and(|a|a.is_empty()),"native stair pattern substitution unsupported");
    }
    Ok(())
}
fn direct_cell(g:&ObjectGraph) -> Result<&GraphObject> {
    let root=g.objects.first().context("stair root absent")?;
    let list=pointer(g,0,root.fields.get("m_cellList").context("cell list pointer absent")?)?.context("null cell list")?;
    let node=g.objects.get(list).context("cell list outside graph")?;
    ensure!(node.class_name=="CellList","wrong cell list class");
    let mut exact=None;
    for ptr in node.fields.get("m_cells").and_then(Fv::as_array).context("cell list absent")? {
        let target=pointer(g,list,ptr)?.context("unresolved cell pointer")?;
        let target=g.objects.get(target).context("cell target absent")?;
        if target.class_name=="MultistoryStairsDataCell" { ensure!(exact.replace(target).is_none(),"duplicate repeat cells"); }
    }
    let exact=exact.context("no direct multistory cell")?;
    ensure!(std::ptr::eq(exact,one(g,"MultistoryStairsDataCell")?),"ambiguous repeat cell ownership");Ok(exact)
}
fn read_records(rf:&mut RevitFile, options:&Options, max:usize) -> Result<BTreeMap<u64,Record>> {
    let mut records=BTreeMap::new(); let mut bytes=0usize;
    let summary=extract_graphs(rf,options,|r|{
        bytes=bytes.checked_add(r.source.body_bytes).context("M30 native byte budget overflow")?;
        ensure!(records.len()<max&&bytes<=MAX_PROBE_BYTES,"M30 native record budget");
        ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate native current owner");Ok(())
    })?;
    ensure!(summary.unread_partitions.is_empty()&&summary.routed_to_unread_partitions.is_empty()
        &&summary.selected_ids_without_records.is_empty()&&summary.requested_ids_absent_from_index.is_empty()
        &&summary.refused_graph_ids.is_empty()&&summary.unsupported_graph_records==0&&summary.current_records_outside_route==0
        &&summary.emitted_records==records.len(),"incomplete native source census");
    Ok(records)
}
fn get(map:&BTreeMap<u64,Record>, id:u64) -> Result<&Record> {map.get(&id).context("native owner not read")}

fn finite3(v:&Fv)->Option<[f64;3]> {
    let a=v.as_array()?; let [x,y,z]=a else {return None};
    let p=[x.as_f64()?,y.as_f64()?,z.as_f64()?];p.iter().all(|x|x.is_finite()).then_some(p)
}
fn translation(v:&Fv)->Option<f64>{
    let a=v.get("m_3x3")?.as_array()?;let [x,y,z]=a else{return None};
    if finite3(x)?!=[1.,0.,0.]||finite3(y)?!=[0.,1.,0.]||finite3(z)?!=[0.,0.,1.]{return None}
    let [x,y,z]=finite3(v.get("m_or")?)?;
    (x.abs()<EPS_FT&&y.abs()<EPS_FT).then_some(z)
}
fn match_shift(shifts:&[f64],actual:f64)->Result<usize>{
    ensure!(actual.is_finite(),"nonfinite rail shift");
    let mut found=shifts.iter().enumerate().filter(|(_,s)|(**s-actual).abs()<EPS_FT);
    let (index,_)=found.next().context("unlisted rail shift")?;
    ensure!(found.next().is_none(),"ambiguous rail shift");Ok(index)
}
fn equal_primitive(a:&Primitive,b:&Primitive,shift:f64)->bool {
    a.source_owner_id==b.source_owner_id&&a.object_index==b.object_index&&a.face_tag==b.face_tag
    &&a.render_style_id==b.render_style_id&&a.material_id==b.material_id&&a.triangles==b.triangles&&a.normals==b.normals
    &&a.vertices.len()==b.vertices.len()&&a.vertices.iter().zip(&b.vertices).all(|(x,y)|{
        (0..3).all(|i|(x[i]-y[i]-if i==2{shift}else{0.}).abs()<EPS_FT)
    })
}
fn valid_primitive(p:&Primitive,symbol:u64,carrier:usize)->bool {
    p.source_owner_id==Some(symbol)&&p.object_index==carrier&&!p.hidden&&!p.filtered&&p.regions.is_empty()
    &&!p.vertices.is_empty()&&!p.triangles.is_empty()&&p.vertices.iter().flatten().all(|v|v.is_finite())
    &&p.normals.iter().flatten().all(|v|v.is_finite())&&p.triangles.iter().all(|t|{
        t[0]!=t[1]&&t[1]!=t[2]&&t[0]!=t[2]&&t.iter().all(|i|(*i as usize)<p.vertices.len())
    })
}
fn instances(g:&ObjectGraph)->Result<Vec<(u64,f64)>> {
    let mut out=Vec::new();
    for o in g.objects.iter().filter(|o|o.class_name=="InstanceInfo") {
        ensure!(o.fields.get("m_GRepId").and_then(Fv::as_i64)==Some(0),"unsupported rail representation");
        let symbol=o.fields.get("m_symbolId").and_then(id).context("missing native rail symbol")?;
        let shift=o.fields.get("m_Trf").and_then(translation).context("nonvertical or scaled rail transform")?;
        out.push((symbol,shift));
        ensure!(out.len()<=MAX_COPIES+1,"rail instance budget");
    }
    ensure!(!out.is_empty(),"no rail instance evidence"); Ok(out)
}
fn rail_proof(r:&Record,sym:&Record,shifts:&[f64])->Result<Rail> {
    let id=r.identity.element_id;let symbol=sym.identity.element_id;
    let g=graph(r,id,103)?;let sg=graph(sym,symbol,103)?;
    let placements=instances(g)?;
    ensure!(placements.len()==shifts.len()&&placements.iter().all(|(s,_)|*s==symbol),"rail symbol/coverage mismatch");
    let mut seen=BTreeSet::new();
    for (_,z) in placements {ensure!(seen.insert(match_shift(shifts,z)?),"duplicate rail instance shift");}
    let resolve=|sid| (sid==symbol).then_some(sg);
    let selection=select_graphics_with_resolver(g,&resolve);
    ensure!(selection.diagnostics.is_empty(),"incomplete rail traversal");
    let mut selected=Vec::new(); let mut root_count=0;
    for c in &selection.selected {
        if c.source_owner_id.is_none(){root_count+=1; continue}
        ensure!(c.source_owner_id==Some(symbol)&&!c.hidden&&!c.filtered,"foreign rail carrier");
        let m=c.world_transform;let z=m[2][3];
        let exact=[[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,z],[0.,0.,0.,1.]];
        ensure!((0..4).all(|i|(0..4).all(|j|(m[i][j]-exact[i][j]).abs()<EPS_FT)),"nonvertical selected carrier");
        selected.push((c.object_index,match_shift(shifts,z)?,z));
    }
    ensure!(root_count==1&&selected.len()==shifts.len(),"unqualified carrier layout");
    let carrier=selected[0].0;
    ensure!(selected.iter().all(|x|x.0==carrier)&&selected.iter().map(|x|x.1).collect::<BTreeSet<_>>().len()==shifts.len(),"unqualified rail carrier partition");
    let meshes=graphics_with_resolver(g,&resolve);
    ensure!(meshes.diagnostics.is_empty()&&meshes.unbounded_faces==0&&!meshes.has_collapsed_ruled_profile
        &&!meshes.primitives.is_empty()&&meshes.primitives.len()<=MAX_PRIMITIVES&&meshes.primitives.len()%shifts.len()==0&&meshes.primitives.iter().try_fold(0usize,|n,p|n.checked_add(p.vertices.len())).is_some_and(|n|n<=MAX_RAIL_VERTICES),"incomplete or oversized rail mesh");
    let n=meshes.primitives.len()/shifts.len();let mut base=None;
    for (i,(_,idx,z)) in selected.iter().enumerate(){
        let p=&meshes.primitives[i*n..(i+1)*n];
        ensure!(p.iter().all(|p|valid_primitive(p,symbol,carrier)),"foreign or invalid rail primitive");
        let first=&meshes.primitives[..n];let shift=*z-selected[0].2;
        ensure!(p.iter().zip(first).all(|(a,b)|equal_primitive(a,b,shift)),"rail primitive translation mismatch");
        if *idx==0 {ensure!(base.replace(p.to_vec()).is_none(),"duplicate own-level rail primitive");}
    }
    Ok(Rail{full:meshes.primitives,single:base.context("missing own-level rail mesh")?})
}

pub(super) fn read(rf:&mut RevitFile,model:&IfcModel)->Result<Review>{
    ensure!(rf.basic_file_info()?.version==2024&&rf.layout_release()?==2024,"M30 review supports Revit 2024 only");
    let options=Options{ selected_classes:["StairsElement","StairsRun","StairsSupport","BaseRailing"].into_iter().map(str::to_owned).collect(),
        releases:crate::native_document::NATIVE_RELEASES,index_records:false,record_extras:true,max_graph_values:400_000,max_graph_objects:100_000,..Options::default()};
    let records=read_records(rf,&options,MAX_STAIR_RECORDS)?;
    let native_stairs=records.iter().filter_map(|(&id,r)|(r.class_name.as_deref()==Some("StairsElement")).then_some(id)).collect::<BTreeSet<_>>();
    let model_stairs=model.entities.iter().filter_map(|e|match e {
        IfcEntity::BuildingElement{ifc_type,type_guid,..} if ifc_type=="IFCSTAIR"=>Some(type_guid.as_deref().and_then(|s|s.parse::<u64>().ok()).context("model stair owner not native")),
        _=>None,
    }).collect::<Result<Vec<_>>>()?;
    ensure!(model_stairs.len()==native_stairs.len()&&model_stairs.iter().copied().collect::<BTreeSet<_>>()==native_stairs,"native/model stair census mismatch");
    let mut levels=BTreeMap::new();
    for l in crate::partition_level_records::recover_partition_levels(rf,2024)? {
        if l.building_story!=Some(true)||!l.elevation_feet.is_finite(){continue}
        let mut stores=model.building_storeys.iter().enumerate().filter(|(_,s)|s.name==l.name&&(s.elevation_feet-l.elevation_feet).abs()<EPS_FT);
        let Some((storey,_))=stores.next()else{continue};ensure!(stores.next().is_none(),"duplicate matching storey");
        let key=u64::from(l.element_id);ensure!(levels.insert(key,(key,l.elevation_feet,storey)).is_none(),"duplicate native level");
    }
    let mut plans=Vec::new();let mut rail_shifts:BTreeMap<u64,Vec<f64>>=BTreeMap::new();let mut used=BTreeSet::new();let mut copies=0;
    for (&sid,r) in &records {
        if r.class_name.as_deref()!=Some("StairsElement"){continue}
        let g=graph(r,sid,102)?;let root=g.objects.first().context("missing native stair")?;
        // A stair without a repeat cell is not in this measured review profile.
        // Never infer missing cells from storey gaps; explicit review refuses.
        let cell=direct_cell(g)?;
        let pair_set=cell.fields.get("m_levelIdIndexPairSet").context("missing repeat pair set")?;
        let mut on=pairs(pair_set)?;
        consecutive(pair_set,1,cell.fields.get("m_nextIndex").and_then(Fv::as_i64).context("missing repeat next index")?)?;
        if on.is_empty(){continue}
        let base=root.fields.get("m_baseLevelId").and_then(id).context("missing native base level")?;
        ensure!(!on.contains(&base),"base Level repeated in native copy set");on.sort_unstable();
        let mut at=vec![*levels.get(&base).context("native base level not bound")?];
        let top=root.fields.get("m_topLevelId").and_then(id).context("native stair top level missing")?;
        let top=*levels.get(&top).context("native top level not bound")?;
        let height=root.fields.get("m_stairsHeight").and_then(Fv::as_f64).context("native stair height absent")?;
        ensure!(height.is_finite()&&height>0.&&(top.1-at[0].1-height).abs()<EPS_FT
            &&["m_baseLevelOffset","m_topLevelOffset"].into_iter().all(|k|root.fields.get(k).and_then(Fv::as_f64)==Some(0.)),"unsupported native stair vertical profile");
        empty_pattern(g,"StairsElementPatternHelper")?;
        for k in on {at.push(*levels.get(&k).context("native copy level not bound")?);}
        ensure!((0..at.len()).all(|i|(0..i).all(|j|(at[i].1-at[j].1).abs()>EPS_FT)),"coincident native levels");
        let shifts=at.iter().map(|l|l.1-at[0].1).collect::<Vec<_>>();
        copies+=at.len()-1;ensure!(copies.checked_mul(6).is_some_and(|n|n<=MAX_PRODUCTS),"stair copy product budget");
        let mut owners=vec![owner(r,sid,"StairsElement","IFCSTAIR")?];
        let pair_node=one(g,"ElementIdIndexPairSet")?;
        let helper=one(g,"StairsElementGroupHelper")?;
        let helper_index=g.objects.iter().position(|o|std::ptr::eq(o,helper)).context("group helper not in owner graph")?;
        let pair_index=pointer(g,helper_index,helper.fields.get("m_pElemIdsPairSet").context("group helper pointer missing")?)?.context("unresolved group helper pair pointer")?;
        ensure!(g.objects.get(pair_index).is_some_and(|p|std::ptr::eq(p,pair_node)),"group helper pair ownership mismatch");
        consecutive(&pair_node.fields,0,helper.fields.get("m_nextIndex").and_then(Fv::as_i64).context("missing group helper next index")?)?;
        let members=pairs(&pair_node.fields)?;ensure!(members.len()==3,"unsupported aggregate part profile");
        let helper_runs=helper.fields.get("m_runAndLandings").and_then(Fv::as_array).context("native run list missing")?.iter().map(|v|id(v).context("invalid run list id")).collect::<Result<BTreeSet<_>>>()?;
        let helper_supports=helper.fields.get("m_supports").and_then(Fv::as_array).context("native support list missing")?.iter().map(|v|id(v).context("invalid support list id")).collect::<Result<BTreeSet<_>>>()?;
        ensure!(helper_runs.len()==1&&helper_supports.len()==2&&helper_runs.is_disjoint(&helper_supports)&&helper_runs.union(&helper_supports).copied().collect::<BTreeSet<_>>()==members.iter().copied().collect(),"native group helper member mismatch");
        let mut runs=0;let mut supports=0;
        for member in members {
            let mr=get(&records,member)?;let mg=graph(mr,member,102)?;
            ensure!(one(mg,"StairsElementMembership")?.fields.get("m_groupId").and_then(id)==Some(sid),"native part owner mismatch");
            let (native,class)=match mr.class_name.as_deref(){Some("StairsRun")=>{ensure!(helper_runs.contains(&member),"run helper owner mismatch");one(mg,"StairsStraightRunCell")?;empty_pattern(mg,"StairsRunAndLandingPatternHelper")?;runs+=1;( "StairsRun","IFCSTAIRFLIGHT")},Some("StairsSupport")=>{ensure!(helper_supports.contains(&member),"support helper owner mismatch");supports+=1;( "StairsSupport","IFCMEMBER")},_=>anyhow::bail!("unsupported stair part")};
            owners.push(owner(mr,member,native,class)?);
        }
        ensure!(runs==1&&supports==2,"unsupported stair member signature");
        let railings=root.fields.get("m_registeredRailings").and_then(Fv::as_array).context("missing native railing list")?;
        ensure!(railings.len()==2,"unsupported stair railing profile");
        for v in railings {
            let rid=id(v).context("bad railing id")?;let rr=get(&records,rid)?;let rg=graph(rr,rid,102)?;
            ensure!(one(rg,"BaseRailing")?.fields.get("m_stairsId").and_then(id)==Some(sid),"native rail owner mismatch");
            owners.push(owner(rr,rid,"BaseRailing","IFCRAILING")?);
            ensure!(rail_shifts.insert(rid,shifts.clone()).is_none(),"duplicate railing owner");
        }
        ensure!(owners.iter().all(|o|used.insert(o.id)),"overlapping stair native owners");
        plans.push(Stair{owners,levels:at});
    }
    ensure!(!plans.is_empty(),"no source-qualified repeated stair");
    let rail_ids=rail_shifts.keys().copied().collect::<BTreeSet<_>>();
    let options=Options{selected_ids:rail_ids.clone(),channels:[103].into(),record_extras:true,index_records:false,max_graph_values:400_000,max_graph_objects:100_000,..Options::default()};
    let roots=read_records(rf,&options,MAX_STAIR_RECORDS)?;
    ensure!(roots.keys().copied().collect::<BTreeSet<_>>()==rail_ids,"missing native rail graphics owner");
    let mut symbols=BTreeMap::new();
    for (&rid,r) in &roots {
        let g=graph(r,rid,103)?;let inst=instances(g)?;let symbol=inst[0].0;
        ensure!(inst.iter().all(|(s,_)|*s==symbol),"mixed rail symbols");symbols.insert(rid,symbol);
    }
    let symbol_ids=symbols.values().copied().collect::<BTreeSet<_>>();
    ensure!(symbol_ids.is_disjoint(&rail_ids),"self-referential rail symbol");
    let options=Options{selected_ids:symbol_ids.clone(),..options};
    let held=read_records(rf,&options,MAX_STAIR_RECORDS)?;
    ensure!(held.keys().copied().collect::<BTreeSet<_>>()==symbol_ids,"missing native rail symbol");
    let mut rails=BTreeMap::new();
    for (id,symbol) in symbols {rails.insert(id,rail_proof(get(&roots,id)?,get(&held,symbol)?,&rail_shifts[&id])?);}
    Ok(Review{stairs:plans,rails})
}

fn copy_guid(original:&str,class:&str,number:usize)->Result<String>{
    ensure!(number>=2,"bad copy number");
    let key=match class{
        "IFCSTAIR"=>format!("{original}Sub-element:IfcStair Copy: {number}"),
        "IFCSTAIRFLIGHT"=>format!("{original}Sub-element:IfcStairFlight: {}",number-2),
        "IFCMEMBER"=>format!("{original}Sub-element:IfcMember: {}",number-2),
        "IFCRAILING"=>format!("IfcRailing:{}:{original}",number-1),
        _=>anyhow::bail!("unqualified copy class"),
    };
    Ok(crate::revit_global_ids::hashed_global_id(&key))
}
struct SizeCounter(usize);
impl std::io::Write for SizeCounter {
    fn write(&mut self,data:&[u8])->std::io::Result<usize>{
        self.0=self.0.checked_add(data.len()).filter(|n|*n<=MAX_COPY_SERIALIZED_BYTES)
            .ok_or_else(||std::io::Error::other("M30 copy geometry byte budget"))?;Ok(data.len())
    }
    fn flush(&mut self)->std::io::Result<()>{Ok(())}
}
fn encoded_size<T:serde::Serialize>(v:&T)->Result<usize>{
    let mut count=SizeCounter(0);serde_json::to_writer(&mut count,v)?;Ok(count.0)
}
/// A copy is not a new geometry recovery: admit only the already measured
/// nonfallback single-body shape and its exact unambiguous source mark.
fn exact_body_source(set:Option<&PropertySet>,expected:&str)->bool{
    let Some(set)=set else{return false};
    if set.name!="RvtElementRecordGeometry" {return false}
    let mut values=set.properties.iter().filter(|p|p.name=="BodySource");
    matches!(values.next().map(|p|&p.value),Some(PropertyValue::Text(v)) if v==expected)
        &&values.next().is_none()
}
fn finite_nonzero(v:[f64;3])->bool{
    let n=v.iter().map(|x|x*x).sum::<f64>();n.is_finite()&&n>0.
}
fn cross(a:[f64;3],b:[f64;3])->[f64;3]{[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
fn admitted_mesh(vertices:&[[f64;3]],triangles:&[BrepTriangle])->bool{
    vertices.len()>=3&&!triangles.is_empty()&&vertices.iter().flatten().all(|v|v.is_finite())
        &&triangles.iter().all(|t|{
            let [i,j,k]=[t.0 as usize,t.1 as usize,t.2 as usize];
            if i==j||i==k||j==k{return false}
            let (Some(a),Some(b),Some(c))=(vertices.get(i),vertices.get(j),vertices.get(k))else{return false};
            let u=std::array::from_fn(|i|b[i]-a[i]);let v=std::array::from_fn(|i|c[i]-a[i]);
            finite_nonzero(cross(u,v))
        })
}
fn admitted_body(class:&str,set:Option<&PropertySet>,shape:Option<&SolidShape>)->bool{
    match (class,shape){
        ("IFCMEMBER"|"IFCRAILING",Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}))=>
            exact_body_source(set,"saved_graphics_mesh")&&admitted_mesh(vertices_feet,triangles),
        ("IFCSTAIRFLIGHT",Some(SolidShape::PlacedExtrusion{profile:ProfileDef::ArbitraryClosed{points},origin_feet,axis,ref_direction,depth_feet}))=>{
            let area=points.iter().zip(points.iter().cycle().skip(1)).take(points.len())
                .map(|(a,b)|a.0*b.1-a.1*b.0).sum::<f64>();
            exact_body_source(set,"partition_stair_run_sketch")&&points.len()>=3
                &&points.iter().all(|p|p.0.is_finite()&&p.1.is_finite())&&points.windows(2).all(|p|p[0]!=p[1])
                &&area.is_finite()&&area.abs()>0.&&origin_feet.iter().all(|x|x.is_finite())
                &&finite_nonzero(*axis)&&finite_nonzero(*ref_direction)&&finite_nonzero(cross(*axis,*ref_direction))
                &&depth_feet.is_finite()&&*depth_feet>0.
        }
        _=>false,
    }
}
fn independent(model:&IfcModel,index:usize)->bool{
    !model.body_pieces.contains_key(&index)&&!model.body_pieces.values().any(|v|v.contains(&index))
    &&!model.material_layer_usages.contains_key(&index)&&!model.opening_cuts.contains_key(&index)
    &&!model.opening_solids.contains_key(&index)&&!model.filler_sizes.contains_key(&index)
    &&!model.part_materials.contains_key(&index)&&!model.site_footprints.contains_key(&index)
    &&!model.ramp_flight_widths.contains_key(&index)
}
fn mark(p:&mut IfcEntity,owner:u64,stair:u64,level:u64,copy:bool)->Result<()> {
    let IfcEntity::BuildingElement{property_set:Some(set),..}=p else{anyhow::bail!("missing record property set")};
    ensure!(!set.name.starts_with("Qto_"),"quantity set cannot carry copy identity");
    if copy {
        // Keep just source class/type/body evidence, never a retained level,
        // unmeasured copied native constraint or standard IFC quantity.
        set.properties.retain(|v|matches!(v.name.as_str(),"FamilyName"|"TypeName"|"RevitClass"|"BodySource"));
        set.properties.push(Property{name:MULTISTORY_COPY_PROPERTY.into(),value:PropertyValue::Integer(i64::try_from(stair)?)});
        set.properties.push(Property{name:"MultistoryNativeOwner".into(),value:PropertyValue::Integer(i64::try_from(owner)?)});
        set.properties.push(Property{name:"MultistoryNativeLevel".into(),value:PropertyValue::Integer(i64::try_from(level)?)});
    }else{
        set.properties.push(Property{name:"MultistoryOwnLevelSource".into(),value:PropertyValue::Integer(i64::try_from(level)?)});
    }
    Ok(())
}

/// Later missing-only recovery must never manufacture a quantity on a copied
/// occurrence. Refuse the whole selected review if this invariant is violated.
pub(super) fn verify_no_copied_qto(model:&IfcModel)->Result<()> {
    let copied=model.entities.iter().enumerate().filter_map(|(i,e)| match e {
        IfcEntity::BuildingElement{property_set:Some(set),..} if set.properties.iter().any(|p|p.name==MULTISTORY_COPY_PROPERTY)=>Some(i),
        _=>None,
    }).collect::<BTreeSet<_>>();
    ensure!(!copied.is_empty(),"no retained copied occurrence marker");
    ensure!(!model.entities.iter().any(|e|match e {
        IfcEntity::ElementPropertySet{element,set}=>copied.contains(element)&&set.name.starts_with("Qto_")&&!set.properties.is_empty(),
        _=>false,
    }),"standard quantity on unqualified copied occurrence");Ok(())
}

/// Return added stair copies and building products after all source/geometry
/// checks. No model mutation occurs until *all* selected plans are staged.
pub(super) fn attach(model:&mut IfcModel, review:Review)->Result<(usize,usize)> {
    let requested=review.stairs.iter().flat_map(|s|s.owners.iter().map(|o|o.id)).collect::<BTreeSet<_>>();
    let mut indexes=BTreeMap::new();
    for (i,e) in model.entities.iter().enumerate(){
        if let IfcEntity::BuildingElement{type_guid:Some(tag),..}=e {
            if let Ok(id)=tag.parse::<u64>(){if requested.contains(&id){ensure!(indexes.insert(id,i).is_none(),"duplicate candidate native owner");}}
        }
    }
    ensure!(indexes.keys().copied().collect::<BTreeSet<_>>()==requested,"native part absent from candidate");
    let gids=super::step_writer::element_global_ids(model);let mut seen=BTreeSet::new();
    for g in gids.into_iter().flatten(){ensure!(seen.insert(g),"candidate duplicate GlobalId");}
    let mut property_sets:BTreeMap<usize,Vec<&super::entities::PropertySet>>=BTreeMap::new();
    let owner_indexes=indexes.values().copied().collect::<BTreeSet<_>>();
    let mut aggregate_owners:BTreeMap<usize,usize>=BTreeMap::new();
    let wholes=review.stairs.iter().map(|s|indexes[&s.owners[0].id]).collect::<BTreeSet<_>>();
    let contains=|ids:&[usize]|ids.iter().any(|i|owner_indexes.contains(i));
    for e in &model.entities {
        match e {
            IfcEntity::ElementPropertySet{element,set} if owner_indexes.contains(element)&&matches!(set.name.as_str(),"Pset_StairCommon"|"Pset_StairFlightCommon"|"Pset_MemberCommon"|"Pset_RailingCommon")=>property_sets.entry(*element).or_default().push(set),
            IfcEntity::Aggregate{whole,parts}=>{
                ensure!(!owner_indexes.contains(whole)||wholes.contains(whole),"selected part is another aggregate whole");
                for i in parts {if owner_indexes.contains(i){*aggregate_owners.entry(*i).or_default()+=1;}}
            },
            IfcEntity::BuildingElement{host_element_index:Some(host),..} |
            IfcEntity::VoidOpening{host,..} | IfcEntity::WallProfileOpening{host,..} |
            IfcEntity::HostedCutOpening{host,..} | IfcEntity::WallProfilePocket{host,..} =>ensure!(!owner_indexes.contains(host),"incoming opening/host dependency"),
            IfcEntity::WallCutOpening{host,reference_from,..}=>ensure!(!owner_indexes.contains(host)&&!owner_indexes.contains(reference_from),"wall cut dependency"),
            IfcEntity::Port{element,..}|IfcEntity::CutterOpeningSet{element,..}=>ensure!(!owner_indexes.contains(element),"port/cutter dependency"),
            IfcEntity::PortConnection{a,b,..}=>ensure!(!owner_indexes.contains(a)&&!owner_indexes.contains(b),"port connection dependency"),
            IfcEntity::System{members,..}|IfcEntity::DistributionSystem{members,..}|IfcEntity::Group{members,..}=>ensure!(!contains(members),"system/group dependency"),
            IfcEntity::SpaceContainment{space,elements}=>ensure!(!owner_indexes.contains(space)&&!contains(elements),"space dependency"),
            IfcEntity::HostCoverings{host,coverings}=>ensure!(!owner_indexes.contains(host)&&!contains(coverings),"covering dependency"),
            IfcEntity::Zone{spaces,..}=>ensure!(!contains(spaces),"zone dependency"),
            IfcEntity::DoorOperations{operations}=>ensure!(!operations.iter().any(|(i,_)|owner_indexes.contains(i)),"opening operation dependency"),
            _=>{},
        }
    }
    let mut changed=BTreeMap::new();let mut additions=Vec::new();let mut new_ids=Vec::new();let mut copies=0;let mut products=0;let mut copy_bytes=0usize;
    for stair in &review.stairs {
        let base=stair.levels[0];let original=stair.owners[0].id;let whole=indexes[&original];
        let parts:Vec<_>=stair.owners[1..].iter().map(|o|indexes[&o.id]).collect();
        ensure!(!aggregate_owners.contains_key(&whole)&&parts.iter().all(|i|aggregate_owners.get(i)==Some(&1)),"shared or nested stair aggregate unsupported");
        let mut aggs=model.entities.iter().filter_map(|e|match e{IfcEntity::Aggregate{whole:w,parts:p} if *w==whole=>Some(p),_=>None});
        let p=aggs.next().context("missing original stair aggregate")?;
        ensure!(aggs.next().is_none()&&p.len()==parts.len()&&p.iter().copied().collect::<BTreeSet<_>>()==parts.iter().copied().collect::<BTreeSet<_>>(),"native/model aggregate disagreement");
        for (pos,o) in stair.owners.iter().enumerate(){
            let i=indexes[&o.id];ensure!(independent(model,i),"indexed body dependency not supported");
            ensure!(model.global_ids.elements.get(&i)==Some(&o.guid),"candidate native GUID mismatch");
            let cost=encoded_size(&model.entities[i])?;
            let extra=property_sets.get(&i).into_iter().flatten().try_fold(0usize,|n,p|->Result<usize>{n.checked_add(encoded_size(*p)?).context("property set byte budget")})?;
            copy_bytes=copy_bytes.checked_add(cost.checked_add(extra).and_then(|n|n.checked_mul(stair.levels.len())).context("stair geometry byte budget overflow")?).context("stair geometry byte budget overflow")?;
            ensure!(copy_bytes<=MAX_COPY_SERIALIZED_BYTES,"stair copy amplification budget");
            let mut e=model.entities[i].clone();
            if pos!=0 {
                let IfcEntity::BuildingElement{property_set,solid_shape,..}=&e else{anyhow::bail!("missing original stair part")};
                ensure!(admitted_body(o.class,property_set.as_ref(),solid_shape.as_ref()),"original stair part missing measured nonfallback body");
            }
            let IfcEntity::BuildingElement{ifc_type,storey_index,location_feet:Some(origin),rotation_radians,host_element_index,representation_map_index,
                solid_shape,extrusion,material_layer_set_index,material_profile_set_index,..}=&mut e else{anyhow::bail!("unqualified original stair part")};
            ensure!(ifc_type==o.class&&origin.iter().all(|x|x.is_finite())&&rotation_radians.is_none_or(f64::is_finite)
                &&host_element_index.is_none()&&representation_map_index.is_none()&&material_layer_set_index.is_none()&&material_profile_set_index.is_none(),"unqualified original body dependencies");
            *storey_index=Some(base.2);
            if pos==0 {
                ensure!(solid_shape.is_none()&&extrusion.is_none(),"stair whole already carries a body");
                // The original stair may be bound by its multi-floor AABB to
                // the lowest copy. Restore native base; children keep world poses.
                origin[2]=base.1;
            }else if o.class=="IFCRAILING" {
                let rail=review.rails.get(&o.id).context("missing rail proof")?;
                let Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles})=solid_shape else{anyhow::bail!("ordinary rail mesh not present")};
                let full=super::saved_meshes::local_mesh(&rail.full,*origin,*rotation_radians);
                ensure!(full.0==*vertices_feet&&full.1==*triangles,"ordinary rail body differs from source proof");
                let (vertices_feet,triangles)=super::saved_meshes::local_mesh(&rail.single,*origin,*rotation_radians);
                ensure!(admitted_mesh(&vertices_feet,&triangles),"invalid original-level rail");
                *solid_shape=Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles});
            }
            mark(&mut e,o.id,original,base.0,false)?;
            ensure!(changed.insert(i,e).is_none(),"duplicate original replacement");
        }
        for (n,level) in stair.levels.iter().enumerate().skip(1){
            let number=n+1;let shift=level.1-base.1;let start=model.entities.len()+additions.len();
            for (offset,o) in stair.owners.iter().enumerate(){
                let i=indexes[&o.id];let mut e=changed[&i].clone();
                let IfcEntity::BuildingElement{name,storey_index,location_feet:Some(origin),predefined_type,..}=&mut e else{anyhow::bail!("copy body missing placement")};
                origin[2]+=shift;ensure!(origin.iter().all(|x|x.is_finite()),"invalid shifted origin");*storey_index=Some(level.2);
                if o.class!="IFCRAILING"{name.push_str(&format!(":{number}"));}
                if o.class=="IFCSTAIRFLIGHT"{*predefined_type=Some("NOTDEFINED".into());}
                mark(&mut e,o.id,original,level.0,true)?;
                let guid=copy_guid(&o.guid,o.class,number)?;ensure!(seen.insert(guid.clone()),"duplicate copy GlobalId");
                new_ids.push((start+offset,guid));additions.push(e);products+=1;
            }
            additions.push(IfcEntity::Aggregate{whole:start,parts:(1..stair.owners.len()).map(|i|start+i).collect()});
            // Keep only translation-invariant stair common property sets;
            // occurrence quantities and source-level constraints stay unreported.
            for (offset,o) in stair.owners.iter().enumerate(){
                let original=indexes[&o.id];
                for set in property_sets.get(&original).into_iter().flatten(){
                    additions.push(IfcEntity::ElementPropertySet{element:start+offset,set:(*set).clone()});
                }
            }
            copies+=1;
        }
    }
    ensure!(copies>0&&products<=MAX_PRODUCTS,"no qualified copies or exceeded product limit");
    for (i,e) in changed{model.entities[i]=e;}
    for (i,g) in new_ids{model.global_ids.elements.insert(i,g);}
    model.entities.extend(additions);Ok((copies,products))
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn copy_identity_key_namespaces(){
        let own="0123456789ABCDEFGHIJKL";
        let ids=["IFCSTAIR","IFCMEMBER","IFCSTAIRFLIGHT","IFCRAILING"].into_iter().map(|c|copy_guid(own,c,2).unwrap()).collect::<BTreeSet<_>>();
        assert_eq!(ids.len(),4);assert_ne!(copy_guid(own,"IFCSTAIR",2).unwrap(),copy_guid(own,"IFCSTAIR",3).unwrap());
        assert!(copy_guid(own,"IFCSTAIR",1).is_err());assert!(copy_guid(own,"IFCWALL",2).is_err());
    }
    fn source(value:&str)->PropertySet{PropertySet{name:"RvtElementRecordGeometry".into(),properties:vec![Property{name:"BodySource".into(),value:PropertyValue::Text(value.into())}]}}
    #[test] fn exact_nonfallback_member_shape(){
        let mut mesh=SolidShape::TriangulatedFaceSet{vertices_feet:vec![[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],triangles:vec![BrepTriangle(0,1,2)]};
        let mut mark=source("saved_graphics_mesh");
        assert!(admitted_body("IFCMEMBER",Some(&mark),Some(&mesh)));
        assert!(!admitted_body("IFCMEMBER",Some(&source("partition_element_record_bbox")),Some(&mesh)));
        mark.properties.push(mark.properties[0].clone());assert!(!admitted_body("IFCMEMBER",Some(&mark),Some(&mesh)));
        let SolidShape::TriangulatedFaceSet{triangles,..}=&mut mesh else{unreachable!()};triangles[0]=BrepTriangle(0,1,99);
        assert!(!admitted_body("IFCMEMBER",Some(&source("saved_graphics_mesh")),Some(&mesh)));
    }
    #[test] fn exact_nonfallback_flight_shape(){
        let mut shape=SolidShape::PlacedExtrusion{profile:ProfileDef::ArbitraryClosed{points:vec![(0.,0.),(1.,0.),(1.,1.)]},origin_feet:[0.;3],axis:[0.,1.,0.],ref_direction:[1.,0.,0.],depth_feet:1.};
        let mark=source("partition_stair_run_sketch");assert!(admitted_body("IFCSTAIRFLIGHT",Some(&mark),Some(&shape)));
        assert!(!admitted_body("IFCSTAIRFLIGHT",Some(&source("partition_element_record_bbox")),Some(&shape)));
        assert!(!admitted_body("IFCSTAIRFLIGHT",Some(&mark),None));
        let SolidShape::PlacedExtrusion{depth_feet,..}=&mut shape else{unreachable!()};*depth_feet=f64::NAN;
        assert!(!admitted_body("IFCSTAIRFLIGHT",Some(&mark),Some(&shape)));
    }
    #[test] fn strict_shift_match(){
        assert_eq!(match_shift(&[0.,-10.,20.,10.],-9.999999999).unwrap(),1);
        assert!(match_shift(&[0.,10.,20.],-10.).is_err());assert!(match_shift(&[0.,1e-8],0.).is_err());assert!(match_shift(&[0.],f64::NAN).is_err());
    }
}
