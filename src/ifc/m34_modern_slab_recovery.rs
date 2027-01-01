//! Complete, direct native planar Floor prisms. Measured 2026/27 only.
//! Existing 2027 uncut single-layer provisional rectangle quantities are
//! corrected separately from missing-only opt-in proposals. No geometry or
//! identity changes, no partial body volume, no inferred gross for cut slabs.
use super::{
    IfcModel,
    bimcollect_quantity_recovery::Proposal,
    entities::{BrepTriangle, IfcEntity, PropertySet, PropertyValue, SolidShape},
    step_writer::{self, Placement},
};
use crate::{RevitFile, control::WalkerControl, native_document::{self, Options, Summary}, native_parameters::ObjectGraph, native_saved_mesh::{self, Primitive}};
use std::collections::{BTreeMap, BTreeSet};

const FT: f64 = 0.3048;
const QTO: &str = "Qto_SlabBaseQuantities";
pub(super) const METHOD: &str = "native_modern_complete_planar_floor_prism";
const GRID: f64 = 1e-8; // feet; topology uses exact original coordinate bits
const MAX_CANDIDATES: usize = 64;
const MAX_RECORD_GRAPH_OBJECTS: usize = 1024;
const MAX_RECORD_GRAPH_VALUES: usize = 20_000;
const MAX_AGGREGATE_BODY_BYTES: usize = 32 * 1024 * 1024;
const MAX_AGGREGATE_OBJECTS: usize = 16_384;
const MAX_AGGREGATE_VALUES: usize = 256_000;
const MAX_AGGREGATE_VERTICES: usize = 100_000;
const MAX_AGGREGATE_TRIANGLES: usize = 20_000;
type XY = [i64; 2];
type Edge = (XY, XY);

fn positive(v: f64) -> bool { v.is_finite() && v > 0.0 }
fn agrees(a: f64,b:f64)->bool { positive(a) && positive(b) && (a-b).abs() <= (1e-8*a.min(b)).max(1e-7) }
fn sub(a:[f64;3],b:[f64;3])->[f64;3]{std::array::from_fn(|i|a[i]-b[i])}
fn cross(a:[f64;3],b:[f64;3])->[f64;3]{[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
fn dot(a:[f64;3],b:[f64;3])->f64{(0..3).map(|i|a[i]*b[i]).sum()}
fn norm(a:[f64;3])->f64{dot(a,a).sqrt()}
fn bit(p:[f64;3])->[u64;3]{p.map(|x|if x==0.0 {0}else{x.to_bits()})}
fn projected(a:XY,b:XY,c:XY)->i128{
    i128::from(b[0]-a[0])*i128::from(c[1]-a[1])-i128::from(b[1]-a[1])*i128::from(c[0]-a[0])
}
fn area2(r:&[XY])->i128{
    r.iter().zip(r.iter().cycle().skip(1)).map(|(a,b)|i128::from(a[0])*i128::from(b[1])-i128::from(a[1])*i128::from(b[0])).sum()
}
fn len(a:XY,b:XY)->f64{((b[0]-a[0]).abs()+(b[1]-a[1]).abs()) as f64*GRID}
fn on(a:XY,b:XY,p:XY)->bool{
    projected(a,b,p)==0 && (0..2).all(|i|p[i]>=a[i].min(b[i])&&p[i]<=a[i].max(b[i]))
}
fn intersects(a:XY,b:XY,c:XY,d:XY)->bool{
    let (u,v,w,z)=(projected(a,b,c),projected(a,b,d),projected(c,d,a),projected(c,d,b));
    on(a,b,c)||on(a,b,d)||on(c,d,a)||on(c,d,b)||(u.signum()*v.signum()<0&&w.signum()*z.signum()<0)
}
fn inside(p:XY, ring:&[XY])->bool{
    let mut crossings=false;
    for (&a,&b) in ring.iter().zip(ring.iter().cycle().skip(1)) {
        if on(a,b,p){return false;}
        // A simple rectilinear ring: only vertical edges cross a horizontal ray.
        if a[0]==b[0] && a[0]>p[0] && ((a[1]>p[1])!=(b[1]>p[1])){crossings=!crossings;}
    }
    crossings
}
#[derive(Clone,Copy,Debug)]
struct BoundaryMeasure { area:f64, outer:f64, all:f64, holes:usize, outer_edges:usize }
/// Directed cap boundary loops: each vertex has exactly one incoming/outgoing
/// edge. Require a simple rectilinear exterior and disjoint interior holes.
fn boundary_measure(edges:&BTreeSet<Edge>)->Option<BoundaryMeasure>{
    if !(4..=1024).contains(&edges.len()){return None;}
    let mut next=BTreeMap::new();
    let mut incoming=BTreeSet::new();
    for &(a,b) in edges {
        if a==b || (a[0]!=b[0]&&a[1]!=b[1]) || next.insert(a,b).is_some() || !incoming.insert(b){return None;}
    }
    if next.keys().any(|a|!incoming.contains(a)){return None;}
    let mut rings=Vec::new(); let mut seen=BTreeSet::new();
    for &start in next.keys(){
        if seen.contains(&start){continue;}
        let mut ring=Vec::new();let mut x=start;
        loop {
            if !seen.insert(x){return None;} ring.push(x);x=*next.get(&x)?;
            if x==start{break;}
        }
        // Remove straight subdivisions only if they continue, never retrace.
        loop {
            let n=ring.len(); if n<4{return None;}
            let removable=(0..n).find(|&i|{let a=ring[(i+n-1)%n];let b=ring[i];let c=ring[(i+1)%n]; on(a,c,b)&&a!=c});
            if let Some(i)=removable{ring.remove(i);}else{break;}
        }
        if area2(&ring)==0{return None;}
        rings.push(ring);
    }
    if rings.is_empty() || rings.len()>32{return None;}
    let outer_index=rings.iter().enumerate().max_by_key(|(_,r)|area2(r).abs())?.0;
    for (i,r) in rings.iter().enumerate(){
        for a in 0..r.len(){
            // Adjacent edges meet at a proper orthogonal turn after removing
            // straight subdivisions. Reject any backtrack or collinear retrace.
            let prev=r[(a+r.len()-1)%r.len()];let p=r[a];let q=r[(a+1)%r.len()];
            if projected(prev,p,q)==0{return None;}
            for (j,s) in rings.iter().enumerate().skip(i){
                for b in 0..s.len(){
                    if i==j && (a==b || (a+1)%r.len()==b || (b+1)%r.len()==a){continue;}
                    if intersects(p,q,s[b],s[(b+1)%s.len()]){return None;}
                }
            }
        }
    }
    let outer=&rings[outer_index];let sign=area2(outer).signum();
    for (i,r) in rings.iter().enumerate(){
        if i==outer_index{continue;}
        if area2(r).signum()==sign || !inside(r[0],outer){return None;}
        for (j,s) in rings.iter().enumerate(){
            if j!=outer_index && j!=i && inside(r[0],s){return None;}
        }
    }
    let area=rings.iter().map(|r|area2(r)).sum::<i128>().abs() as f64*GRID*GRID*0.5;
    let perimeter=|r:&Vec<XY>|r.iter().zip(r.iter().cycle().skip(1)).map(|(&a,&b)|len(a,b)).sum::<f64>();
    let all=rings.iter().map(perimeter).sum::<f64>();let out=perimeter(outer);
    (positive(area)&&positive(all)&&positive(out)).then_some(BoundaryMeasure{area,outer:out,all,holes:rings.len()-1,outer_edges:outer.len()})
}

#[derive(Clone,Copy,Debug)]
struct Prism { area:f64, depth:f64, volume:f64, perimeter:f64, holes:usize, outer_edges:usize, face_count:usize }
/// Exact source topology, opposed level caps, orthogonal non-self-intersecting
/// rings and matching lateral surfaces. Projected winding of every cap
/// triangle must agree, so cancellation of shared internal edges plus simple
/// rings proves no positive-area overlap or omitted cap regions.
fn prism_measure(vertices:&[[f64;3]],triangles:&[BrepTriangle])->Option<Prism>{
    if !(8..=20000).contains(&vertices.len()) || !(12..=4096).contains(&triangles.len())
        || vertices.iter().flatten().any(|x|!x.is_finite()||x.abs()>1e6){return None;}
    let origin=vertices[0];
    let lo=vertices.iter().map(|p|p[2]).fold(f64::INFINITY,f64::min);
    let hi=vertices.iter().map(|p|p[2]).fold(f64::NEG_INFINITY,f64::max);
    let depth=hi-lo;
    if depth<1e-4 || !positive(depth){return None;}
    let mut exact=BTreeMap::new(); let mut ids=Vec::new();
    let mut xy=Vec::new();let mut levels=Vec::new();
    for &p in vertices {
        let next=exact.len();ids.push(*exact.entry(bit(p)).or_insert(next));
        let lev=if (p[2]-lo).abs()<=1e-7 {0} else if (p[2]-hi).abs()<=1e-7 {1}else{return None;};
        levels.push(lev);
        xy.push([( (p[0]-origin[0])/GRID).round() as i64,((p[1]-origin[1])/GRID).round() as i64]);
    }
    let mut directed=BTreeMap::<(usize,usize),usize>::new();
    let mut seen_tri=BTreeSet::new();let mut caps=[BTreeMap::<Edge,u8>::new(),BTreeMap::new()];
    let mut signs=[0i128;2];let mut areas=[0.0;2];let mut side=0.0;let mut volume=0.0;
    for (k,&BrepTriangle(a,b,c)) in triangles.iter().enumerate(){
        let idx=[a as usize,b as usize,c as usize];
        let [a,b,c]=[*ids.get(idx[0])?,*ids.get(idx[1])?,*ids.get(idx[2])?];
        if a==b||b==c||a==c{return None;}
        let mut sorted=[a,b,c];sorted.sort_unstable();
        if !seen_tri.insert(sorted){return None;}
        for (a,b) in [(a,b),(b,c),(c,a)] {if directed.insert((a,b),k).is_some(){return None;}}
        let [p,q,r]=[*vertices.get(idx[0])?,*vertices.get(idx[1])?,*vertices.get(idx[2])?];
        let normal=cross(sub(q,p),sub(r,p));let twice=norm(normal);
        if twice<=1e-12 || !positive(twice){return None;}
        volume += dot(sub(p,origin),cross(sub(q,origin),sub(r,origin)))/6.0;
        let [la,lb,lc]=idx.map(|i|levels[i]);
        if la==lb&&lb==lc{
            let cap=la;let [a,b,c]=idx.map(|i|xy[i]);let sign=projected(a,b,c).signum();
            if sign==0 || (signs[cap]!=0&&signs[cap]!=sign) || normal[0].hypot(normal[1])>1e-7*twice{return None;}
            signs[cap]=sign;areas[cap]+=twice*0.5;
            for e in [(a,b),(b,c),(c,a)] { if caps[cap].insert(e,1).is_some(){return None;} }
        }else{
            if normal[2].abs()>1e-7*twice {return None;}
            side+=twice*0.5;
        }
    }
    // Closed and edge-connected exact source mesh, not merely vertex touching.
    let mut neighbors=vec![Vec::new();triangles.len()];
    for (&(a,b),&i) in &directed{let j=*directed.get(&(b,a))?;if i==j{return None;}neighbors[i].push(j);}
    let mut seen=BTreeSet::new();let mut todo=vec![0usize];
    while let Some(i)=todo.pop(){if seen.insert(i){todo.extend(neighbors.get(i)?.iter().copied());}}
    if seen.len()!=triangles.len()||signs[0]*signs[1]!=-1{return None;}
    let boundary=|cap:&BTreeMap<Edge,u8>|->BTreeSet<Edge>{
        cap.keys().filter(|&&(a,b)|!cap.contains_key(&(b,a))).copied().collect()
    };
    let low=boundary(&caps[0]);let high=boundary(&caps[1]);
    let high_reversed=high.iter().map(|&(a,b)|(b,a)).collect::<BTreeSet<_>>();
    if low!=high_reversed{return None;}
    let outline=boundary_measure(&low)?;
    if !agrees(outline.area,areas[0])||!agrees(outline.area,areas[1])
        || !agrees(areas[0]*depth,volume.abs()) || !agrees(outline.all*depth,side){return None;}
    Some(Prism{area:areas[0],depth,volume:volume.abs(),perimeter:outline.outer,holes:outline.holes,outer_edges:outline.outer_edges,face_count:low.len()+2})
}

#[derive(Default)]
struct AggregateBudget{body:usize,objects:usize,values:usize,vertices:usize,triangles:usize}
impl AggregateBudget{
    fn graph(&mut self,bytes:usize,g:&ObjectGraph)->anyhow::Result<()>{
        self.body=self.body.saturating_add(bytes);
        self.objects=self.objects.saturating_add(g.objects.len());
        self.values=self.values.saturating_add(g.objects.iter().map(|o|o.fields.node_count()).sum::<usize>());
        anyhow::ensure!(self.body<=MAX_AGGREGATE_BODY_BYTES&&self.objects<=MAX_AGGREGATE_OBJECTS&&self.values<=MAX_AGGREGATE_VALUES,"M34 slab source aggregate graph budget");
        Ok(())
    }
    fn mesh(&mut self,vertices:usize,triangles:usize)->anyhow::Result<()>{
        self.vertices=self.vertices.saturating_add(vertices);
        self.triangles=self.triangles.saturating_add(triangles);
        anyhow::ensure!(self.vertices<=MAX_AGGREGATE_VERTICES&&self.triangles<=MAX_AGGREGATE_TRIANGLES,"M34 slab source aggregate mesh budget");
        Ok(())
    }
}
fn complete_summary(s:&Summary, n:usize)->bool {
    s.selected_indexed_elements==n && s.emitted_records==n && s.complete_graph_records==n
        && s.unsupported_graph_records==0 && s.current_records_outside_route==0
        && s.unread_partitions.is_empty() && s.routed_to_unread_partitions.is_empty()
        && s.selected_ids_without_records.is_empty() && s.requested_ids_absent_from_index.is_empty() && s.refused_graph_ids.is_empty()
}
fn owner_id(g:&ObjectGraph,id:u64)->Option<u64>{
    let root=g.objects.first()?;
    (root.class_name=="Floor" && root.fields["m_id"]["m_id"]["m_id64"].as_u64()==Some(id)).then_some(())?;
    root.fields["m_floorAttributesId"]["m_id"]["m_id64"].as_u64().filter(|n|*n>0)
}
/// For a gross correction (never on a cut or edited floor), require current
/// direct GeomStepList, no cut/tweak/adjustment lists, null snapshots, exactly
/// one extrusion plus dormant empty shape edit in the form list and exactly
/// one reference-plane step. Native extrusion face history corroborates the
/// actual closed source carrier size, rather than inferring no cuts from a box.
#[derive(Clone,Debug,PartialEq,Eq)]
struct UncutHistory { tags:BTreeSet<i64>, caps:BTreeSet<i64> }
/// Each retained native extrusion face has exactly one unique measured history
/// key: the two caps and consecutive straight sides. Decline a same-count
/// different-tag carrier, duplicate keys, sparse side index or any other key.
fn history_from_rows(rows:&[(i64,[i64;3])])->Option<UncutHistory>{
    if !(6..=128).contains(&rows.len()){return None;}
    let mut tags=BTreeSet::new();let mut caps=BTreeSet::new();let mut cap_keys=BTreeSet::new();let mut side_indices=BTreeSet::new();
    for &(id,key) in rows{
        if id<0 || !tags.insert(id){return None;}
        match key{
            [k @ (1|2),-1,-1]=>{ if !cap_keys.insert(k)||!caps.insert(id){return None;} },
            [3,i,-1] if (0..126).contains(&i)=>{ if !side_indices.insert(i){return None;} },
            _=>return None,
        }
    }
    if cap_keys!=BTreeSet::from([1,2])||side_indices.len()+2!=tags.len()
        || side_indices.iter().copied().ne(0..side_indices.len() as i64){return None;}
    Some(UncutHistory{tags,caps})
}
fn uncut_2027_history(g:&ObjectGraph,id:u64)->Option<UncutHistory>{
    owner_id(g,id)?;
    let root=&g.objects[0];let list=native_saved_mesh::pointer(g,0,&root.fields["m_geomSteps"]).ok().flatten()?;
    let o=g.objects.get(list)?; if o.class_name!="GeomStepList"{return None;}
    let token=o.fields["m_pElem"]["pointer_token"].as_u64().filter(|&t|t>0&&t<u32::MAX as u64)?;
    for field in ["m_bRepAdjustGList","m_bRepCutOutGList","m_bRepPostCutOutGList","m_bRepTweakGList"]{
        if !o.fields[field].as_array()?.is_empty(){return None;}
    }
    for field in ["m_bRepAdjustSnapshot","m_bRepCutOutSnapshot","m_bRepPostCutOutSnapshot","m_bRepFormSnapshot"]{
        if o.fields[field]["pointer_token"].as_u64()!=Some(0){return None;}
    }
    let form=o.fields["m_bRepFormGList"].as_array()?;if form.len()!=2{return None;}
    let f=form.iter().map(|v|native_saved_mesh::pointer(g,list,v).ok().flatten()).collect::<Option<Vec<_>>>()?;
    if f[0]==f[1]{return None;}
    let a=g.objects.get(f[0])?;let b=g.objects.get(f[1])?;
    if a.class_name!="ExtrusionGStep"||b.class_name!="SlabShapeEditGStep"||b.fields["m_dormant"].as_bool()!=Some(true){return None;}
    for field in ["m_cornerVertices","m_interiorVertices","m_edgeVertices","m_explicitCreases","m_gPoints"]{
        if !b.fields[field].as_array()?.is_empty(){return None;}
    }
    let n=o.fields["m_nonBRepGList"].as_array()?;if n.len()!=1{return None;}
    let n=native_saved_mesh::pointer(g,list,&n[0]).ok().flatten()?;let c=g.objects.get(n)?;
    if c.class_name!="FloorRefPlanesGStep"{return None;}
    for x in [a,b,c]{if x.fields["m_pElem"]["pointer_token"].as_u64()!=Some(token){return None;}}
    // Additional graph steps, even if not referenced by this list, are not a
    // measured uncut profile.
    let mut count=0;
    for (i,x) in g.objects.iter().enumerate(){
        if x.class_name.ends_with("GStep"){count+=1;if i!=f[0]&&i!=f[1]&&i!=n{return None;}}
    }
    if count!=3{return None;}
    let mut history=Vec::new();
    for h in a.fields["m_faceHistTable"].as_array()?{
        let k=h["m_faceHist"]["m_keys"].as_array()?;
        if k.len()!=3{return None;}
        history.push((h["m_id"].as_i64()?,[k[0].as_i64()?,k[1].as_i64()?,k[2].as_i64()?]));
    }
    history_from_rows(&history)
}
#[derive(Clone,Debug,PartialEq,Eq)]
struct FaceCensus { tags:BTreeSet<i64>, caps:BTreeSet<i64> }
fn history_matches_faces(h:&UncutHistory,f:&FaceCensus)->bool{h.tags==f.tags&&h.caps==f.caps}
/// Verify the whole direct carrier before tessellation. Never expand a shared
/// symbol or curved surface in this quantity-only lane. The exact selected
/// graphics record, not an inferred count, must own the complete face list.
fn direct_planar_carrier(g:&ObjectGraph)->Option<(usize,BTreeSet<i64>)>{
    if g.objects.iter().any(|x|x.class_name=="InstanceInfo"){return None;}
    let mut carriers=g.objects.iter().enumerate().filter(|(_,x)|x.class_name=="Geometry");
    let (carrier,object)=carriers.next()?;
    if carriers.next().is_some(){return None;}
    let faces=object.fields["m_pFaces"].as_array()?;
    if !(4..=128).contains(&faces.len()){return None;}
    let mut expected=BTreeSet::new();let mut face_indices=BTreeSet::new();
    for f in faces{
        let fi=native_saved_mesh::pointer(g,carrier,f).ok().flatten()?;
        if !face_indices.insert(fi){return None;}
        let face=g.objects.get(fi)?;if face.class_name!="Face"{return None;}
        let tag=face.fields["m_GInfo"]["m_tag"].as_i64()?;
        let si=native_saved_mesh::pointer(g,fi,&face.fields["m_pSurf"]).ok().flatten()?;
        if g.objects.get(si)?.class_name!="Plane"||!expected.insert(tag){return None;}
    }
    Some((carrier,expected))
}
fn complete_own_planes(carrier:usize,expected:&BTreeSet<i64>,primitives:&[Primitive],id:u64,bottom:f64,top:f64)->Option<FaceCensus>{
    if primitives.len()!=expected.len(){return None;}
    let mut seen=BTreeSet::new();let mut caps=BTreeSet::new();let mut levels=BTreeSet::new();
    for p in primitives {
        if p.source_owner_id.is_some_and(|x|x!=id) || p.object_index!=carrier || p.hidden||p.filtered||!p.regions.is_empty()
            || !seen.insert(p.face_tag) || p.vertices.is_empty()||p.triangles.is_empty()
            || p.normals.len()!=p.vertices.len() || p.triangles.iter().flatten().any(|&i|i as usize>=p.vertices.len())
        {return None;}
        let first=p.normals.first()?;
        if norm(*first)<=0.0 || p.normals.iter().any(|n|n.iter().zip(first).any(|(a,b)|!a.is_finite()||(a-b).abs()>1e-9)){return None;}
        let is_bottom=p.vertices.iter().all(|v|(v[2]-bottom).abs()<=1e-6);
        let is_top=p.vertices.iter().all(|v|(v[2]-top).abs()<=1e-6);
        if is_bottom||is_top{
            if is_bottom==is_top||!levels.insert(is_top)||!caps.insert(p.face_tag){return None;}
        }
    }
    (seen==*expected&&caps.len()==2).then_some(FaceCensus{tags:seen,caps})
}
fn stamp<'a>(s:Option<&'a PropertySet>,name:&str)->Option<&'a str>{
    let s=s?;if s.name!="RvtElementRecordGeometry"{return None;}
    let mut p=s.properties.iter().filter(|p|p.name==name);
    let PropertyValue::Text(value)=&p.next()?.value else{return None;};
    p.next().is_none().then_some(value)
}
fn held(q:Option<&PropertySet>,name:&str,dim:u8)->Option<Option<f64>>{
    let Some(q)=q else{return Some(None);};
    let mut rows=q.properties.iter().filter(|x|x.name==name);
    let Some(p)=rows.next() else{return Some(None);};
    if rows.next().is_some(){return None;}
    let v=match (&p.value,dim){
      (PropertyValue::LengthFeet(v)|PropertyValue::PositiveLengthFeet(v),1)=>*v,
      (PropertyValue::AreaSquareFeet(v),2)=>*v,
      (PropertyValue::VolumeCubicFeet(v),3)=>*v,
      _=>return None,
    };
    positive(v).then_some(Some(v))
}
/// Correction provenance is intentionally separate from newly added fields.
#[derive(Debug, Clone, serde::Serialize)]
pub struct CorrectionEntry {
    pub element_id: String,
    pub ifc_global_id: String,
    pub ifc_class: &'static str,
    pub qto_set: &'static str,
    pub field: &'static str,
    pub prior_value: f64,
    pub value: f64,
    pub unit: &'static str,
    pub method: &'static str,
}
#[derive(Default)]
pub(super) struct Review {
    pub proposals:Vec<Proposal>,
    pub corrected:usize,
    pub corrections:Vec<CorrectionEntry>,
    pub scope_refusal:Option<&'static str>,
}
/// Called before final diagnostics/provenance. Safety corrections are not
/// missing-only recovery entries. On a conflict outside the exact measured
/// original uncut one-layer fallback, never add quantities or replace values.
pub(super) fn reconcile(rf:&mut RevitFile,model:&mut IfcModel,recover:bool,control:&WalkerControl)->Review{
    let mut review=Review::default();
    let Some(release @ (2026|2027))=model.global_ids.revit_version else{return review;};
    if rf.layout_release().ok()!=Some(release) || (release==2026&&!recover) {return review;}
    let placements=step_writer::placements(model);
    let mut tags=BTreeMap::<u32,usize>::new();let mut qtos=BTreeMap::<usize,Vec<usize>>::new();
    let mut void_hosts=BTreeSet::new();
    for (i,e) in model.entities.iter().enumerate() {
        if let IfcEntity::VoidOpening{host,..}|IfcEntity::HostedCutOpening{host,..}|IfcEntity::WallProfileOpening{host,..}|IfcEntity::WallCutOpening{host,..}
        |IfcEntity::BuildingElement{host_element_index:Some(host),..}=e {void_hosts.insert(*host);}
        match e{
            IfcEntity::BuildingElement{type_guid:Some(t),..}=>if let Ok(id)=t.parse::<u32>(){*tags.entry(id).or_default()+=1;},
            IfcEntity::ElementPropertySet{element,set} if set.name==QTO=>qtos.entry(*element).or_default().push(i),
            _=>{}
        }
    }
    let mut targets=BTreeMap::new();
    for (i,e) in model.entities.iter().enumerate(){
        let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),predefined_type,property_set,location_feet:Some(_),solid_shape:Some(SolidShape::TriangulatedFaceSet{..}),representation_map_index:None,host_element_index:None,..}=e else{continue;};
        if ifc_type!="IFCSLAB"||stamp(property_set.as_ref(),"RevitClass")!=Some("Floor")
            || stamp(property_set.as_ref(),"BodySource")!=Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
            || property_set.as_ref().is_some_and(|s|s.name==QTO)
            || !matches!(placements.get(i),Some(Some(Placement::OnStorey(_)|Placement::InBuilding)))
            || void_hosts.contains(&i) || model.body_pieces.contains_key(&i)
            || model.opening_cuts.contains_key(&i) || model.opening_solids.contains_key(&i){continue;}
        if release==2026&&!matches!(predefined_type.as_deref(),Some("BASESLAB"|"LANDING")){continue;}
        let Ok(id)=tag.parse::<u32>()else{continue;}; if tags.get(&id)!=Some(&1){continue;}
        if qtos.get(&i).is_some_and(|v|v.len()!=1){continue;}
        if release==2027&&qtos.get(&i).is_none(){continue;}
        targets.insert(u64::from(id),i);
    }
    if targets.is_empty(){return review;}
    if targets.len()>MAX_CANDIDATES{
        review.scope_refusal=Some("modern_slab_candidate_budget");
        return review;
    }
    let ids=targets.keys().copied().collect::<BTreeSet<_>>();
    let options=Options{selected_ids:ids.clone(),channels:[102].into(),record_extras:true,max_graph_objects:MAX_RECORD_GRAPH_OBJECTS,max_graph_values:MAX_RECORD_GRAPH_VALUES,..Default::default()};
    let mut owners=BTreeMap::new();
    let mut budget=AggregateBudget::default();
    let read=native_document::extract_graphs(rf,&options,|record|{
        control.check()?;
        if record.channel==102 && record.status=="complete_bounded_graph" {
            if let Some(g)=record.graph.as_ref(){
                budget.graph(record.source.body_bytes,g)?;
                if let Some(ty)=owner_id(g,record.identity.element_id){
                    // Independently authored physical slab elevations, not a
                    // thickness inferred from a containing record box.
                    let root=&g.objects[0];
                    if let (Some(bottom),Some(top))=(root.fields["m_bottom"].as_f64(),root.fields["m_top"].as_f64())
                        && bottom.is_finite() && top.is_finite() && top>bottom
                    {
                        owners.insert(record.identity.element_id,(ty,uncut_2027_history(g,record.identity.element_id),bottom,top));
                    }
                }
            }
        }
        Ok(())
    });
    if !read.as_ref().is_ok_and(|s|complete_summary(s,ids.len()))||owners.is_empty()||control.check().is_err(){
        review.scope_refusal=Some("modern_slab_incomplete_or_bounded_native_owner_read");
        return review;
    }
    // Direct owner only: decode one full current channel-103 graph per
    // callback, match its exact source body against the model's shape in the
    // known placement frame, and retain only small scalar/tag witnesses.
    // No aggregate retained native graphs, shared symbol closure or meshes.
    let graphics=Options{channels:[103].into(),..options};
    let mut witnesses=BTreeMap::<u64,(Prism,FaceCensus,f64)>::new();
    let read=native_document::extract_graphs(rf,&graphics,|record|{
        control.check()?;
        if record.channel!=103 || record.status!="complete_bounded_graph"{return Ok(());}
        let Some(g)=record.graph.as_ref()else{return Ok(());};
        budget.graph(record.source.body_bytes,g)?;
        let id=record.identity.element_id;
        let Some(&element)=targets.get(&id)else{return Ok(());};
        let Some((ty,_,bottom,top))=owners.get(&id)else{return Ok(());};
        if u64::from(*model.element_type_ids.get(&(id as u32)).unwrap_or(&0))!=*ty{return Ok(());}
        let Some((carrier,expected))=direct_planar_carrier(g)else{return Ok(());};
        let m=native_saved_mesh::graphics(g);
        control.check()?;
        if m.has_collapsed_ruled_profile||m.unbounded_faces!=0||m.empty_trim_faces!=0
            || !m.diagnostics.is_empty()||m.rejected_filters!=0||m.excluded_visibility_branches!=0
            || m.excluded_non_surface_branches!=0||m.excluded_rendered_assets!=0{return Ok(());}
        let nv=m.primitives.iter().map(|p|p.vertices.len()).sum::<usize>();
        let nt=m.primitives.iter().map(|p|p.triangles.len()).sum::<usize>();
        budget.mesh(nv,nt)?;
        if nv>20000||nt>4096{return Ok(());}
        let Some(census)=complete_own_planes(carrier,&expected,&m.primitives,id,*bottom,*top)else{return Ok(());};
        let (source_vertices,source_triangles)=super::saved_meshes::local_mesh(&m.primitives,[0.;3],None);
        let Some(p)=prism_measure(&source_vertices,&source_triangles)else{return Ok(());};
        let measured_bottom=source_vertices.iter().map(|v|v[2]).fold(f64::INFINITY,f64::min);
        let measured_top=source_vertices.iter().map(|v|v[2]).fold(f64::NEG_INFINITY,f64::max);
        if (measured_bottom-bottom).abs()>1e-6||(measured_top-top).abs()>1e-6||!agrees(top-bottom,p.depth){return Ok(());}
        let IfcEntity::BuildingElement{location_feet:Some(origin),rotation_radians,solid_shape:Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),..}=&model.entities[element]else{return Ok(());};
        let (local,local_triangles)=super::saved_meshes::local_mesh(&m.primitives,*origin,*rotation_radians);
        if &local!=vertices_feet||&local_triangles!=triangles{return Ok(());}
        let mut lo=[f64::INFINITY;2];let mut hi=[f64::NEG_INFINITY;2];
        for v in &source_vertices {for j in 0..2{lo[j]=lo[j].min(v[j]);hi[j]=hi[j].max(v[j]);}}
        let rectangle=(hi[0]-lo[0])*(hi[1]-lo[1]);
        anyhow::ensure!(witnesses.insert(id,(p,census,rectangle)).is_none(),"duplicate modern slab witness");
        Ok(())
    });
    if !read.as_ref().is_ok_and(|s|complete_summary(s,ids.len()))||control.check().is_err(){
        review.scope_refusal=Some("modern_slab_incomplete_or_bounded_graphics_read");
        return review;
    }
    // Only after the complete bounded source census succeeded may quantities
    // mutate; all retained data here are scalar/tag witnesses, not native meshes.
    for (id,(p,census,rectangle)) in witnesses{
        let Some(&element)=targets.get(&id)else{continue;};
        let Some((_,uncut_history,_,_))=owners.get(&id)else{continue;};
        let id=id as u32;
        let face_count=census.tags.len();
        let IfcEntity::BuildingElement{property_set,..}=&model.entities[element]else{continue;};
        let pos=qtos.get(&element).and_then(|v|v.first()).copied();
        let q=pos.and_then(|i|match &model.entities[i]{IfcEntity::ElementPropertySet{set,..}=>Some(set),_=>None});
        let Some(depth)=held(q,"Depth",1) else{continue;};
        let Some(area)=held(q,"NetArea",2) else{continue;};
        let Some(net)=held(q,"NetVolume",3) else{continue;};
        if depth.is_some_and(|v|!agrees(v,p.depth)) || area.is_some_and(|v|!agrees(v,p.area)) {continue;}
        let mut push=|field,value,unit|review.proposals.push(Proposal{element,qto_set:QTO,field,value,unit,method:METHOD});
        if release==2026{
            if !recover||net.is_some_and(|v|!agrees(v,p.volume)){continue;}
            if depth.is_none(){push("Depth",p.depth*FT,"m");}
            if area.is_none(){push("NetArea",p.area*FT*FT,"m2");}
            if net.is_none(){push("NetVolume",p.volume*FT*FT*FT,"m3");}
            continue;
        }
        // Exact uncut 2027 own extrusion, single native layer, no voids. The
        // complete native profile faces agree with extrusion face history.
        if p.holes!=0 || !uncut_history.as_ref().is_some_and(|h|history_matches_faces(h,&census))
            || p.outer_edges+2!=face_count || p.face_count!=face_count {continue;}
        let Some(layers)=model.element_layers.get(&id)else{continue;};
        if !layers.stacked || layers.layers.len()!=1 || !agrees(layers.layers[0].width_feet,p.depth){continue;}
        let Some(Some(thickness))=held(property_set.as_ref(),"Thickness",1)else{continue;};
        if !agrees(thickness,p.depth)||depth.is_none(){continue;}
        let Some(Some(gross))=held(q,"GrossArea",2)else{continue;};
        let Some(Some(gross_volume))=held(q,"GrossVolume",3)else{continue;};
        let Some(net_volume)=net else{continue;};
        let Some(perimeter)=held(q,"Perimeter",1)else{continue;};
        if perimeter.is_some_and(|v|!agrees(v,p.perimeter)){continue;}
        let conflict=!agrees(gross,p.area)||!agrees(gross_volume,p.volume)||!agrees(net_volume,p.volume);
        if conflict {
            // Confirm those existing fields are exactly the provisional record
            // rectangular envelope's area and volume; do not overwrite authored
            // or otherwise contradictory values. The measured L-shaped uncut
            // direct extrusion replaces only these three erroneous fields.
            if p.outer_edges<=4||!agrees(gross,rectangle)||!agrees(gross_volume,rectangle*p.depth)||!agrees(net_volume,rectangle*p.depth)||gross<=p.area{continue;}
            let Some(pos)=pos else{continue;};
            let Some(guid)=step_writer::element_global_ids(model).get(element).and_then(|g|g.clone()) else{continue;};
            let IfcEntity::ElementPropertySet{set,..}=&mut model.entities[pos] else{continue;};
            for (field,prior,value,unit) in [
                ("GrossArea",gross*FT*FT,p.area*FT*FT,"m2"),
                ("GrossVolume",gross_volume*FT*FT*FT,p.volume*FT*FT*FT,"m3"),
                ("NetVolume",net_volume*FT*FT*FT,p.volume*FT*FT*FT,"m3"),
            ]{
                review.corrections.push(CorrectionEntry {
                    element_id:id.to_string(),ifc_global_id:guid.clone(),ifc_class:"IFCSLAB",
                    qto_set:QTO,field,prior_value:prior,value,unit,
                    method:"native_2027_uncut_floor_complete_profile_corrected_provisional_rectangle",
                });
            }
            for property in &mut set.properties{
                match property.name.as_str(){
                    "GrossArea"=>{property.value=PropertyValue::AreaSquareFeet(p.area);review.corrected+=1;},
                    "GrossVolume"|"NetVolume"=>{property.value=PropertyValue::VolumeCubicFeet(p.volume);review.corrected+=1;},
                    _=>{}
                }
            }
            // The original held fields conflicted. Do not add other fields in
            // this same pass; correction and missing-only recovery stay separate.
            continue;
        }
        if recover {
            if area.is_none(){push("NetArea",p.area*FT*FT,"m2");}
            if perimeter.is_none(){push("Perimeter",p.perimeter*FT,"m");}
        }
    }
    review
}

/// Explicit review-only suppression: existing provisional envelope values were
/// disproved by a complete uncut native extrusion. No replacement Qto value is
/// asserted from a different saved revision. Default output is not touched.
#[derive(Debug, Clone, serde::Serialize)]
pub struct SuppressionEntry {
    pub element_id: String,
    pub ifc_global_id: String,
    pub ifc_class: &'static str,
    pub qto_set: &'static str,
    pub field: &'static str,
    pub prior_value: f64,
    pub unit: &'static str,
    pub method: &'static str,
}
const SUPPRESSION_METHOD: &str = "native_2024_uncut_floor_disproves_provisional_rectangle";
const MAX_SUPPRESSION_CANDIDATES: usize = 4;
const PROFILE_EDGES: usize = 6;
type ExactPoint = [u64; 2];
type ExactEdge = (ExactPoint, ExactPoint);
#[derive(Clone)]
struct NativeLProfile {
    segments: BTreeSet<ExactEdge>,
    area: f64,
    perimeter: f64,
    bottom: f64,
    top: f64,
    sketch: u64,
    ty: u64,
    history: UncutHistory,
}
fn exact_xy(p: [f64; 3]) -> ExactPoint {
    let b = bit(p);
    [b[0], b[1]]
}
fn unordered_edge(a: ExactPoint, b: ExactPoint) -> ExactEdge {
    (a.min(b), a.max(b))
}
fn native_id(f: &crate::graph_value::Fv) -> Option<i64> { f["m_id"]["m_id64"].as_i64() }
fn null_field(f: &crate::graph_value::Fv) -> bool {
    f["pointer_token"].as_u64() == Some(0) && f["class_tag"].is_null()
}
fn owned_metadata(g: &ObjectGraph, id: u64, class: &str) -> bool {
    g.objects.first().is_some_and(|o| o.class_name == class &&
        native_id(&o.fields["m_id"]) == i64::try_from(id).ok()
        && o.fields["m_dummy"].as_bool() == Some(false)
        && o.fields["m_moribund"].as_bool() == Some(false)
        && native_id(&o.fields["m_ownerDBViewId"]) == Some(-1)
        && native_id(&o.fields["m_unplacedOwnerId"]) == Some(-1)
        && native_id(&o.fields["m_designOptionId"]) == Some(if class=="VarSketch"{-4}else{-1})
        && native_id(&o.fields["m_demolishedPhaseId"]) == Some(-1)
        && o.fields["m_constrInfo"].as_array().is_some_and(|a| a.is_empty())
        && o.fields["m_docAccess"]["m_pDoc"]["pointer_token"].as_u64()==Some(1))
}
fn forward_object(g: &ObjectGraph, i: usize, f: &crate::graph_value::Fv, class: &str) -> Option<usize> {
    let j = native_saved_mesh::pointer(g, i, f).ok().flatten()?;
    if g.objects.get(j)?.class_name != class { return None; }
    let off: usize = f["offset"].as_u64()?.try_into().ok()?;
    (g.edges.iter().filter(|e| e.source_object_index == i && e.pointer_offset == off
        && e.target_object_index == j).count() == 1).then_some(j)
}
fn unique_objects(g: &ObjectGraph, i: usize, field: &str, class: &str, n: usize) -> Option<Vec<usize>> {
    let pointers = g.objects.get(i)?.fields[field].as_array()?;
    if pointers.len() != n {return None;}
    let js = pointers.iter().map(|v|forward_object(g,i,v,class)).collect::<Option<Vec<_>>>()?;
    (js.iter().copied().collect::<BTreeSet<_>>().len()==n).then_some(js)
}
fn point<const N: usize>(v: &crate::graph_value::Fv) -> Option<[f64;N]> {
    let a=v.as_array()?;
    if a.len()!=N{return None;}
    let mut p=[0.0;N];
    for (i,x) in a.iter().enumerate() {p[i]=x.as_f64()?; if !p[i].is_finite()||p[i].abs()>100_000.0{return None;}}
    Some(p)
}
fn line_segment(g: &ObjectGraph, j: usize, z: f64) -> Option<[[f64;3];2]> {
    let o=g.objects.get(j)?;
    if o.class_name!="GLine"{return None;}
    let f=&o.fields;
    let p=point::<3>(&f["m_origin"])?;
    let d=point::<3>(&f["m_dirVec"])?;
    let [t0,t1]=point::<2>(&f["m_endParams"])?;
    if p[2]!=z || d[2]!=0.0 || !((d[0].abs()==1.0&&d[1]==0.0)||(d[1].abs()==1.0&&d[0]==0.0))
        || t1-t0<1e-3 {return None;}
    Some([t0,t1].map(|t|std::array::from_fn(|k|p[k]+t*d[k])))
}
/// A complete closed six-edge orthogonal L ring. Native segments are retained
/// exactly; the existing integer boundary check independently rejects loops
/// with crossing/retrace/degeneracy. No curved/edited or inferred bbox profile.
fn l_measure(lines: &[[[f64;3];2]]) -> Option<(BTreeSet<ExactEdge>,BoundaryMeasure)> {
    if lines.len()!=PROFILE_EDGES{return None;}
    let mut edges=BTreeSet::new();
    let mut directed=BTreeSet::new();
    let z=lines[0][0][2];
    let origin=lines[0][0];
    for (i,&[a,b]) in lines.iter().enumerate() {
        if a.iter().chain(&b).any(|v|!v.is_finite()||v.abs()>100_000.0) || a[2]!=z || b[2]!=z
            || (a[0]==b[0])==(a[1]==b[1]) || b!=lines[(i+1)%lines.len()][0] {return None;}
        if !edges.insert(unordered_edge(exact_xy(a),exact_xy(b))){return None;}
        let xy=|v:[f64;3]|->XY {std::array::from_fn(|i|((v[i]-origin[i])/GRID).round() as i64)};
        if !directed.insert((xy(a),xy(b))){return None;}
    }
    let measure=boundary_measure(&directed)?;
    if measure.holes!=0||measure.outer_edges!=PROFILE_EDGES{return None;}
    Some((edges,measure))
}
fn native_l_profile(g:&ObjectGraph,id:u64)->Option<NativeLProfile>{
    if !owned_metadata(g,id,"Floor"){return None;}
    let root=&g.objects[0].fields;
    let ty=owner_id(g,id)?;
    let bottom=root["m_bottom"].as_f64()?;
    let top=root["m_top"].as_f64()?;
    if !bottom.is_finite()||!top.is_finite()||top<=bottom||native_id(&root["m_createdPhaseId"])?<=0
      || ["m_hostObjMiscData","m_oGeomToElemMap","m_oDefiningFaceRefs","m_oUserData"].iter().any(|k|!null_field(&root[*k])){return None;}
    let history=uncut_2027_history(g,id)?;
    if history.tags.len()!=PROFILE_EDGES+2{return None;}
    let cell=forward_object(g,0,&root["m_cellList"],"CellList")?;
    let rows=g.objects[cell].fields["m_cells"].as_array()?;
    let known=["FloorExtrusionHelper","AnalyticalElementParametersCell","AnalyticalSpaceBoundingCell","LineSystemCell","CeilingAndFloorPatternHelper"];
    if rows.len()!=known.len(){return None;}
    let cells=rows.iter().zip(known).map(|(r,c)|forward_object(g,cell,r,c)).collect::<Option<Vec<_>>>()?;
    let h=&g.objects[cells[0]].fields;
    if h["m_complete"].as_bool()!=Some(true){return None;}
    let pattern=&g.objects[cells[4]].fields;
    if ["m_PatternPositionMap","m_substituteFaceMap"].iter().any(|k|!pattern[*k].as_array().is_some_and(|a|a.is_empty())){return None;}
    let sketch=u64::try_from(native_id(&h["m_sketchId"])?).ok().filter(|n|*n>0)?;
    let [loop_idx]=unique_objects(g,cells[0],"m_pCurveLoops","CurveLoop",1)?.try_into().ok()?;
    if g.objects[loop_idx].fields["m_open"].as_bool()!=Some(false){return None;}
    let curves=unique_objects(g,loop_idx,"m_curves","GLine",PROFILE_EDGES)?;
    let lines=curves.iter().map(|&j|line_segment(g,j,top)).collect::<Option<Vec<_>>>()?;
    let (segments,outline)=l_measure(&lines)?;
    Some(NativeLProfile{segments,area:outline.area,perimeter:outline.outer,bottom,top,sketch,ty,history})
}
/// Corroborate the exact authored source outline on the separately saved own
/// VarSketch. Six typed FloorCurveData boundary objects and one separately
/// typed JoistSystemDirSpanData line (not a boundary) must match the helper.
fn corroborate_sketch(g:&ObjectGraph,id:u64,p:&NativeLProfile)->Option<()>{
    if !owned_metadata(g,p.sketch,"VarSketch"){return None;}
    let r=&g.objects[0].fields;
    if native_id(&r["m_userId"])?!=i64::try_from(id).ok()?||r["m_isEdited"].as_i64()!=Some(0)
      || native_id(&r["m_createdPhaseId"])!=Some(-1)
      || ["m_isSuspendedNew","m_flipXY","m_flipZ"].iter().any(|k|r[*k].as_bool()!=Some(false)){return None;}
    let plane=forward_object(g,0,&r["m_pPlane"],"Plane")?;
    let f=&g.objects[plane].fields;
    if point::<3>(&f["m_origin"])?!=[0.,0.,p.top]||point::<3>(&f["m_xVec"])?!=[1.,0.,0.]||point::<3>(&f["m_yVec"])?!=[0.,1.,0.]{return None;}
    let curves=unique_objects(g,0,"m_absorbedCurves","GLine",PROFILE_EDGES+1)?;
    let data=unique_objects(g,0,"m_absorbedCurvesData","CurveElemData",PROFILE_EDGES+1)?;
    let recs=unique_objects(g,0,"m_elemRecs","VarSketchLineSegObj",PROFILE_EDGES+1)?;
    let map=r["m_curveObjIdxMap"].as_array()?;
    if map.len()!=PROFILE_EDGES+1{return None;}
    let mut owner_ids=BTreeSet::new();
    let mut boundary=BTreeSet::new();
    let mut span_count=0;
    for i in 0..curves.len(){
        let f=&g.objects[recs[i]].fields;
        let cid=native_id(&f["m_objId"])?;
        if cid<=0||!owner_ids.insert(cid)||f["m_unbounded"].as_bool()!=Some(false)
           || map[i]["second"].as_i64()!=Some(i as i64)||native_id(&map[i]["first"])?!=cid{return None;}
        let row=&g.objects[data[i]].fields;
        let target=native_saved_mesh::pointer(g,data[i],&row["m_oUserData"]).ok().flatten()?;
        let kind=g.objects.get(target)?.class_name.as_str();
        let target=forward_object(g,data[i],&row["m_oUserData"],kind)?;
        let u=&g.objects[target].fields;
        let [a,b]=line_segment(g,curves[i],p.top)?;
        let edge=unordered_edge(exact_xy(a),exact_xy(b));
        match kind{
          "FloorCurveData" if u["m_bDirectionEdge"].as_bool()==Some(false)&&u["m_definesHeight"].as_bool()==Some(false)
              && u["m_offset"].as_f64()==Some(0.)&&u["m_concreteCantilever"].as_f64()==Some(0.)
              && u["m_steelCantilever"].as_f64()==Some(0.)=>{if !boundary.insert(edge){return None;}},
          "JoistSystemDirSpanData" if u["m_bDirectionEdge"].as_bool()==Some(true)&&!p.segments.contains(&edge)=>{span_count+=1;},
          _=>return None,
        }
    }
    (span_count==1&&boundary==p.segments).then_some(())
}
fn corroborate_floor_type(g:&ObjectGraph,p:&NativeLProfile)->Option<f64>{
    let root=g.objects.first()?;
    if !owned_metadata(g,p.ty,"FloorAttributes")||native_id(&root.fields["m_createdPhaseId"])!=Some(-1){return None;}
    let structure=forward_object(g,0,&root.fields["m_pCompoundStructure"],"CompoundStructure")?;
    let f=&g.objects[structure].fields;
    if !null_field(&f["m_oVertRegStructure"])||f["m_variableLayerIdx"].as_i64()!=Some(-1)
        || f["m_openingWrapping"].as_i64()!=Some(0)||f["m_endCap"].as_i64()!=Some(3){return None;}
    let [layer]=f["m_layers"].as_array()? else{return None;};
    let thick=layer["m_layerWidth"].as_f64()?;
    (native_id(&layer["m_profileId"])?==-1&&agrees(thick,p.top-p.bottom)).then_some(thick)
}
/// Require exactly the authored L boundary on both opposite caps, with no
/// new/missing vertices. Pairing by exact native binary64 coordinates (not a
/// spatial weld) and the full prism topology proof is independent of Qto.
fn exact_caps_match_profile(m:&[Primitive], profile:&NativeLProfile)->bool {
    let cap=|z:f64|->Option<BTreeSet<ExactEdge>>{
        let mut prim=m.iter().filter(|p|p.vertices.iter().all(|v|v[2]==z));
        let p=prim.next()?;
        if prim.next().is_some()||p.vertices.len()!=PROFILE_EDGES||p.triangles.len()!=PROFILE_EDGES-2{return None;}
        let expected_vertices=profile.segments.iter().flat_map(|&(a,b)|[a,b]).collect::<BTreeSet<_>>();
        if p.vertices.iter().map(|&v|exact_xy(v)).collect::<BTreeSet<_>>()!=expected_vertices{return None;}
        let mut directed=BTreeSet::new();
        for tri in &p.triangles {
            let [a,b,c]=tri.map(|i|p.vertices.get(i as usize).copied()).into_iter().collect::<Option<Vec<_>>>()?.try_into().ok()?;
            for (u,v) in [(a,b),(b,c),(c,a)] {if !directed.insert((exact_xy(u),exact_xy(v))){return None;}}
        }
        Some(directed.iter().filter(|&&(a,b)|!directed.contains(&(b,a))).map(|&(a,b)|unordered_edge(a,b)).collect())
    };
    [profile.bottom,profile.top].into_iter().all(|z|cap(z).as_ref()==Some(&profile.segments))
}
fn direct_owned_graphics(g:&ObjectGraph,id:u64,carrier:usize)->bool{
    let Some(root)=g.objects.first()else{return false;};
    root.class_name=="GElement"&&root.fields["m_elementId"].as_u64()==Some(id)
       &&root.fields["m_gElemType"].as_i64()==Some(3)&&root.fields["m_flags"].as_i64()==Some(0)
       &&root.fields["m_GInfo"]["m_tag"].as_u64()==Some(id)
       &&unique_objects(g,0,"m_subNodes","Geometry",1)==Some(vec![carrier])
       &&g.objects[carrier].fields["m_flags"].as_i64()==Some(7)
       &&g.objects[carrier].fields["m_geometryTag"].as_i64()==Some(-1)
       &&g.objects[carrier].fields["m_sharedSurfInfo"].as_array().is_some_and(|a|a.is_empty())
}
#[derive(Clone,Copy)]
struct ProvisionalRectangle {area:f64, gross_volume:f64, net_volume:f64, depth:f64, width_x:f64,width_y:f64}
fn unresolved_rectangle(s:&PropertySet, e:&super::entities::Extrusion,q:&PropertySet,p:Prism)->Option<ProvisionalRectangle>{
    if s.name!="RvtElementRecordGeometry"||e.profile_override.is_some()||!positive(e.width_feet)||!positive(e.depth_feet)
       ||p.holes!=0||p.outer_edges!=PROFILE_EDGES||p.face_count!=PROFILE_EDGES+2{return None;}
    let profile_flags=s.properties.iter().filter(|p|p.name=="ProfileResolved").collect::<Vec<_>>();
    if !matches!(profile_flags.as_slice(),[p] if matches!(p.value,PropertyValue::Boolean(false))){return None;}
    let rectangle=e.width_feet*e.depth_feet;
    let volume=rectangle*e.height_feet;
    // Suppression requires a material, not roundoff-sized, contradiction.
    if !agrees(e.height_feet,p.depth)||rectangle<=p.area*1.01||volume<=p.volume*1.01{return None;}
    let depth=held(Some(q),"Depth",1)??;
    let area=held(Some(q),"GrossArea",2)??;
    let gross=held(Some(q),"GrossVolume",3)??;
    let net=held(Some(q),"NetVolume",3)??;
    if !agrees(depth,p.depth)||!agrees(area,rectangle)||!agrees(net,volume)||!agrees(gross,volume)
        || held(Some(q),"NetArea",2)?.is_some(){return None;}
    Some(ProvisionalRectangle{area,gross_volume:gross,net_volume:net,depth,width_x:e.width_feet,width_y:e.depth_feet})
}
fn exact_source_graphics(
    g:&ObjectGraph,id:u64,p:&NativeLProfile,origin:[f64;3],rotation:Option<f64>,
    vertices:&[[f64;3]],triangles:&[BrepTriangle],prior:ProvisionalRectangle,
    budget:&mut AggregateBudget
)->Option<()>{
    let (carrier,expected)=direct_planar_carrier(g)?;
    if !direct_owned_graphics(g,id,carrier){return None;}
    let m=native_saved_mesh::graphics(g);
    if m.has_collapsed_ruled_profile||m.unbounded_faces!=0||m.empty_trim_faces!=0||!m.diagnostics.is_empty()
        ||m.rejected_filters!=0||m.excluded_visibility_branches!=0||m.excluded_non_surface_branches!=0||m.excluded_rendered_assets!=0{return None;}
    budget.mesh(m.primitives.iter().map(|p|p.vertices.len()).sum(),m.primitives.iter().map(|p|p.triangles.len()).sum()).ok()?;
    let census=complete_own_planes(carrier,&expected,&m.primitives,id,p.bottom,p.top)?;
    if !history_matches_faces(&p.history,&census)||!exact_caps_match_profile(&m.primitives,p){return None;}
    let(v,t)=super::saved_meshes::local_mesh(&m.primitives,[0.;3],None);
    let measured=prism_measure(&v,&t)?;
    if !agrees(measured.area,p.area)||!agrees(measured.perimeter,p.perimeter)||!agrees(measured.depth,p.top-p.bottom)
       ||!agrees(measured.depth,prior.depth)||measured.holes!=0||measured.outer_edges!=PROFILE_EDGES
       || measured.face_count!=expected.len()||prior.area<=measured.area*1.01
       ||prior.gross_volume<=measured.volume*1.01||prior.net_volume<=measured.volume*1.01{return None;}
    let bounds=|axis:usize|v.iter().map(|p|p[axis]).fold(f64::NEG_INFINITY,f64::max)
        -v.iter().map(|p|p[axis]).fold(f64::INFINITY,f64::min);
    if !agrees(bounds(0),prior.width_x)||!agrees(bounds(1),prior.width_y){return None;}
    let(v,t)=super::saved_meshes::local_mesh(&m.primitives,origin,rotation);
    (v==vertices&&t==triangles).then_some(())
}
/// Bounded current source read that retains only the selected small graphs.
fn read_suppression_graphs(
    rf:&mut RevitFile,ids:BTreeSet<u64>,channel:u64,control:&WalkerControl,budget:&mut AggregateBudget
)->Option<BTreeMap<u64,ObjectGraph>>{
    if ids.is_empty()||ids.len()>2*MAX_SUPPRESSION_CANDIDATES{return None;}
    let mut rows=BTreeMap::new();
    let options=Options{selected_ids:ids.clone(),channels:[channel].into(),releases:2024..=2024,record_extras:true,
        max_graph_objects:MAX_RECORD_GRAPH_OBJECTS,max_graph_values:MAX_RECORD_GRAPH_VALUES,..Default::default()};
    let s=native_document::extract_graphs(rf,&options,|r|{
        control.check()?;
        anyhow::ensure!(r.channel==channel&&r.status=="complete_bounded_graph"&&ids.contains(&r.identity.element_id),"current complete 2024 source record");
        let Some(g)=r.graph else{return Err(anyhow::anyhow!("missing current graph"));};
        budget.graph(r.source.body_bytes,&g)?;
        anyhow::ensure!(rows.insert(r.identity.element_id,g).is_none(),"duplicate current graph");
        Ok(())
    }).ok()?;
    (complete_summary(&s,ids.len())&&rows.len()==ids.len()&&control.check().is_ok()&&rf.unread_streams().is_empty()).then_some(rows)
}
/// Post-recovery, opt-in only. The ordinary exporter and all new-quantity
/// proposal paths finish first, so suppressed leaves cannot be repopulated.
pub(super) fn suppress_2024_unresolved_rectangles(rf:&mut RevitFile,model:&mut IfcModel,recovered:&[super::bimcollect_quantity_recovery::RecoveryEntry],control:&WalkerControl)->Vec<SuppressionEntry>{
    if model.global_ids.revit_version!=Some(2024)||rf.layout_release().ok()!=Some(2024){return Vec::new();}
    // Most models (notably large MEP models) contain no exact small L
    // candidate. Avoid owner/Qto maps, placements and native reads entirely.
    let potential=|e:&IfcEntity|matches!(e,
        IfcEntity::BuildingElement{ifc_type,extrusion:Some(ex),solid_shape:Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),property_set:Some(s),..}
        if ifc_type=="IFCSLAB"&&ex.profile_override.is_none()&&vertices_feet.len()==36&&triangles.len()==20
        &&stamp(Some(s),"RevitClass")==Some("Floor")&&stamp(Some(s),"BodySource")==Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
        &&s.properties.iter().any(|p|p.name=="ProfileResolved"&&matches!(p.value,PropertyValue::Boolean(false))));
    if !model.entities.iter().any(potential){return Vec::new();}
    let recently_recovered=recovered.iter().filter(|r|r.qto_set==QTO&&matches!(r.field,"GrossArea"|"GrossVolume"|"NetVolume")).map(|r|r.element_id.as_str()).collect::<BTreeSet<_>>();
    let placements=step_writer::placements(model);
    let mut tags=BTreeMap::<u32,usize>::new();
    let mut qtos=BTreeMap::<usize,Vec<usize>>::new();
    let mut void_hosts=BTreeSet::new();
    let mut aggregated=BTreeSet::new();
    for (i,e) in model.entities.iter().enumerate(){
        if let IfcEntity::VoidOpening{host,..}|IfcEntity::HostedCutOpening{host,..}|IfcEntity::WallProfileOpening{host,..}
          |IfcEntity::WallCutOpening{host,..}|IfcEntity::WallProfilePocket{host,..}
          |IfcEntity::BuildingElement{host_element_index:Some(host),..}=e{void_hosts.insert(*host);}
        if let IfcEntity::Aggregate{whole,parts}=e {aggregated.insert(*whole);aggregated.extend(parts.iter().copied());}
        match e{
            IfcEntity::BuildingElement{type_guid:Some(t),..}=>if let Ok(id)=t.parse::<u32>(){*tags.entry(id).or_default()+=1;},
            IfcEntity::ElementPropertySet{element,set} if set.name==QTO=>qtos.entry(*element).or_default().push(i),
            _=>{}
        }
    }
    let mut targets=BTreeMap::<u64,(usize,usize,ProvisionalRectangle)>::new();
    for (i,e) in model.entities.iter().enumerate(){
        let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),property_set:Some(s),location_feet:Some(_),
           rotation_radians,extrusion:Some(ex),solid_shape:Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),
           representation_map_index:None,host_element_index:None,..}=e else{continue;};
        if ifc_type!="IFCSLAB"||stamp(Some(s),"RevitClass")!=Some("Floor")
          ||stamp(Some(s),"BodySource")!=Some(super::saved_meshes::SAVED_MESH_BODY_SOURCE)
          ||rotation_radians.is_some_and(|v|v!=0.0)||vertices_feet.len()!=36||triangles.len()!=20
          ||!matches!(placements.get(i),Some(Some(Placement::OnStorey(_)|Placement::InBuilding)))
          ||void_hosts.contains(&i)||aggregated.contains(&i)||model.body_pieces.contains_key(&i)||model.opening_cuts.contains_key(&i)||model.opening_solids.contains_key(&i){continue;}
        let Ok(id)=tag.parse::<u32>()else{continue;};
        if tags.get(&id)!=Some(&1)||recently_recovered.contains(tag.as_str()){continue;}
        let Some([pos])=qtos.get(&i).map(Vec::as_slice)else{continue;};
        let IfcEntity::ElementPropertySet{set:q,..}=&model.entities[*pos]else{continue;};
        let Some(p)=prism_measure(vertices_feet,triangles)else{continue;};
        let Some(prior)=unresolved_rectangle(s,ex,q,p)else{continue;};
        let Some(layers)=model.element_layers.get(&id)else{continue;};
        if !layers.stacked||layers.layers.len()!=1||!agrees(layers.layers[0].width_feet,p.depth){continue;}
        let Some(Some(thickness))=held(Some(s),"Thickness",1)else{continue;};
        if !agrees(thickness,p.depth){continue;}
        targets.insert(u64::from(id),(i,*pos,prior));
        if targets.len()>MAX_SUPPRESSION_CANDIDATES{return Vec::new();}
    }
    if targets.is_empty(){return Vec::new();}
    let mut budget=AggregateBudget::default();
    let ids=targets.keys().copied().collect::<BTreeSet<_>>();
    let Some(meta)=read_suppression_graphs(rf,ids.clone(),102,control,&mut budget)else{return Vec::new();};
    let mut profiles=BTreeMap::new();
    let mut linked=BTreeSet::new();
    for (id,g) in meta{
        let Some(p)=native_l_profile(&g,id)else{continue;};
        if model.element_type_ids.get(&(id as u32)).map(|&v|u64::from(v))!=Some(p.ty)
           || p.sketch==p.ty||ids.contains(&p.sketch)||ids.contains(&p.ty){continue;}
        linked.insert(p.sketch);linked.insert(p.ty);
        profiles.insert(id,p);
    }
    if profiles.is_empty(){return Vec::new();}
    let Some(owners)=read_suppression_graphs(rf,linked,102,control,&mut budget)else{return Vec::new();};
    profiles.retain(|id,p|owners.get(&p.sketch).and_then(|g|corroborate_sketch(g,*id,p)).is_some()
        &&owners.get(&p.ty).and_then(|g|corroborate_floor_type(g,p)).is_some());
    if profiles.is_empty(){return Vec::new();}
    let Some(graphics)=read_suppression_graphs(rf,profiles.keys().copied().collect(),103,control,&mut budget)else{return Vec::new();};
    let mut proven=Vec::new();
    for (id,p) in profiles{
        let (element,pos,prior)=targets[&id];
        let IfcEntity::BuildingElement{location_feet:Some(origin),rotation_radians,solid_shape:Some(SolidShape::TriangulatedFaceSet{vertices_feet,triangles}),..}=&model.entities[element]else{continue;};
        if exact_source_graphics(&graphics[&id],id,&p,*origin,*rotation_radians,vertices_feet,triangles,prior,&mut budget).is_some() {
            proven.push((id,element,pos,prior));
        }
    }
    if control.check().is_err(){return Vec::new();}
    let guids=step_writer::element_global_ids(model);
    let mut entries=Vec::new();
    for (id,element,pos,prior) in proven{
        let Some(guid)=guids.get(element).and_then(|g|g.clone())else{continue;};
        let IfcEntity::ElementPropertySet{set,..}=&mut model.entities[pos]else{continue;};
        // Never remove an independently recovered alternative: all three
        // prior quantities remain present and typed exactly as the fallback.
        for (field,value,unit) in [("GrossArea",prior.area*FT*FT,"m2"),("GrossVolume",prior.gross_volume*FT*FT*FT,"m3"),("NetVolume",prior.net_volume*FT*FT*FT,"m3")] {
            entries.push(SuppressionEntry{element_id:id.to_string(),ifc_global_id:guid.clone(),ifc_class:"IFCSLAB",
             qto_set:QTO,field,prior_value:value,unit,method:SUPPRESSION_METHOD});
        }
        set.properties.retain(|p|!matches!(p.name.as_str(),"GrossArea"|"GrossVolume"|"NetVolume"));
    }
    entries
}

#[cfg(test)]
mod tests {
    use super::*;
    fn cells(cells:&[(i32,i32)])->(Vec<[f64;3]>,Vec<BrepTriangle>){
        let set=cells.iter().copied().collect::<BTreeSet<_>>();
        let mut vertices=Vec::new();let mut triangles=Vec::new();
        let mut quad=|q:[[f64;3];4]|{
            let b=vertices.len() as u32;vertices.extend(q);triangles.extend([BrepTriangle(b,b+1,b+2),BrepTriangle(b,b+2,b+3)]);
        };
        for &(x,y) in cells {
            let ring=[[x,y],[x+1,y],[x+1,y+1],[x,y+1]];
            let z=|k:usize,h:f64|[f64::from(ring[k][0]),f64::from(ring[k][1]),h];
            quad([z(0,1.),z(1,1.),z(2,1.),z(3,1.)]);
            quad([z(0,0.),z(3,0.),z(2,0.),z(1,0.)]);
            for (i,neighbor) in [(0,(x,y-1)),(1,(x+1,y)),(2,(x,y+1)),(3,(x-1,y))] {
                if !set.contains(&neighbor){let j=(i+1)%4;quad([z(i,0.),z(j,0.),z(j,1.),z(i,1.)]);}
            }
        }
        (vertices,triangles)
    }
    #[test] fn exact_history_tags_caps_and_measured_side_keys(){
        let rows=[(1,[1,-1,-1]),(0,[2,-1,-1]),(2,[3,0,-1]),(5,[3,1,-1]),(9,[3,2,-1]),(13,[3,3,-1])];
        let history=history_from_rows(&rows).unwrap();
        let positive=FaceCensus{tags:[0,1,2,5,9,13].into(),caps:[0,1].into()};
        assert!(history_matches_faces(&history,&positive));
        let wrong=FaceCensus{tags:[0,1,2,5,9,14].into(),caps:[0,1].into()};
        assert!(!history_matches_faces(&history,&wrong));
        let wrong_caps=FaceCensus{tags:positive.tags.clone(),caps:[2,5].into()};
        assert!(!history_matches_faces(&history,&wrong_caps));
        let mut bad=rows;bad[5].1=[3,4,-1];assert!(history_from_rows(&bad).is_none());
        let mut bad=rows;bad[5].0=9;assert!(history_from_rows(&bad).is_none());
        let mut bad=rows;bad[5].1=[3,2,-1];assert!(history_from_rows(&bad).is_none());
    }
    #[test] fn aggregate_mesh_and_graph_work_is_bounded(){
        let mut b=AggregateBudget::default();
        assert!(b.mesh(MAX_AGGREGATE_VERTICES,1).is_ok());
        assert!(b.mesh(1,1).is_err());
    }
    #[test] fn uncut_l_is_not_bbox(){
        let(v,t)=cells(&[(0,0),(1,0),(0,1)]);let p=prism_measure(&v,&t).unwrap();
        assert_eq!(p.holes,0);assert_eq!(p.outer_edges,6);assert!(agrees(p.area,3.));assert!(agrees(p.depth,1.));assert!(agrees(p.volume,3.));assert!(agrees(p.perimeter,8.));
    }
    #[test] fn same_closed_through_hole_removes_area(){
        let c=(0..3).flat_map(|x|(0..3).map(move|y|(x,y))).filter(|&p|p!=(1,1)).collect::<Vec<_>>();
        let(v,t)=cells(&c);let p=prism_measure(&v,&t).unwrap();
        assert_eq!(p.holes,1);assert!(agrees(p.area,8.));assert!(agrees(p.volume,8.));assert!(agrees(p.perimeter,12.));
    }
    #[test] fn open_duplicate_flipped_and_disconnected_refuse(){
        let(v,t)=cells(&[(0,0)]);
        assert!(prism_measure(&v,&t[..t.len()-1]).is_none());
        let mut copy=t.clone();copy.push(t[0]);assert!(prism_measure(&v,&copy).is_none());
        let mut copy=t.clone();let BrepTriangle(a,b,c)=copy[0];copy[0]=BrepTriangle(a,c,b);assert!(prism_measure(&v,&copy).is_none());
        let(v,t)=cells(&[(0,0),(2,0)]);assert!(prism_measure(&v,&t).is_none());
    }
    #[test] fn suppression_closed_six_native_edges_only(){
        let points=[[0.,0.,0.],[16.,0.,0.],[16.,6.,0.],[7.,6.,0.],[7.,14.,0.],[0.,14.,0.]];
        let ring=(0..6).map(|i|[points[i],points[(i+1)%6]]).collect::<Vec<_>>();
        let (_,m)=l_measure(&ring).unwrap();assert!(agrees(m.area,152.)&&agrees(m.outer,60.));
        let mut bad=ring.clone();bad[1][1][0]+=0.01;assert!(l_measure(&bad).is_none());
        let mut bad=ring.clone();bad[2][1][2]=0.1;assert!(l_measure(&bad).is_none());
        let mut bad=ring.clone();bad[3]=bad[0];assert!(l_measure(&bad).is_none());
        assert!(l_measure(&ring[..5]).is_none());
    }
    #[test] fn suppression_requires_exact_provisional_quantity_bundle(){
        use super::super::entities::{Extrusion,Property};
        let s=PropertySet{name:"RvtElementRecordGeometry".into(),properties:vec![
            Property{name:"ProfileResolved".into(),value:PropertyValue::Boolean(false)}]};
        let ex=Extrusion::rectangle(16.,14.,1.);
        let p=Prism{area:152.,depth:1.,volume:152.,perimeter:60.,holes:0,outer_edges:6,face_count:8};
        let mut q=PropertySet{name:QTO.into(),properties:vec![
            Property{name:"GrossArea".into(),value:PropertyValue::AreaSquareFeet(224.)},
            Property{name:"GrossVolume".into(),value:PropertyValue::VolumeCubicFeet(224.)},
            Property{name:"NetVolume".into(),value:PropertyValue::VolumeCubicFeet(224.)},
            Property{name:"Depth".into(),value:PropertyValue::PositiveLengthFeet(1.)}]};
        assert!(unresolved_rectangle(&s,&ex,&q,p).is_some());
        q.properties[0].value=PropertyValue::AreaSquareFeet(152.);assert!(unresolved_rectangle(&s,&ex,&q,p).is_none());
        q.properties[0].value=PropertyValue::AreaSquareFeet(224.);
        q.properties.push(q.properties[0].clone());assert!(unresolved_rectangle(&s,&ex,&q,p).is_none());q.properties.pop();
        q.properties[1].value=PropertyValue::VolumeCubicFeet(152.);assert!(unresolved_rectangle(&s,&ex,&q,p).is_none());
    }
    #[test] fn wrong_thickness_sloped_or_diagonal_refuse(){
        let(mut v,t)=cells(&[(0,0)]);for p in &mut v { if p[0]==1.0&&p[2]==1.0{p[2]=1.2;} }
        assert!(prism_measure(&v,&t).is_none());
        let(mut v,t)=cells(&[(0,0)]);for p in &mut v { if p[2]==1.0{p[0]+=0.25;} }
        assert!(prism_measure(&v,&t).is_none());
        let(mut v,t)=cells(&[(0,0)]);for p in &mut v {if p[0]==1.0&&p[1]==1.0{p[1]=1.2;}}
        assert!(prism_measure(&v,&t).is_none());
    }
}
