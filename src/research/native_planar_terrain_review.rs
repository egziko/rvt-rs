//! Explicit, source-only planar Toposolid review authority. Never consulted by
//! ordinary mesh recovery. No reference IFC, fixture identity, endpoint gap
//! relaxation or spatial welding enters this reader.
use anyhow::{Context, Result, ensure};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use crate::{RevitFile, control::WalkerControl, reader::OpenLimits};
use crate::research::{
    graph_value::Fv,
    native_document::{extract_graphs, read_single, Options, Record, Summary},
    native_parameters::{decode_object_fields_spanning, GraphLimits, ObjectGraph, Spans},
    native_saved_mesh::pointer,
    revit_global_ids::expand_ifc_guid,
    schema_registry::{parse, Registry},
};
pub(crate) const MAX_FILE: usize = 64 * 1024 * 1024;
const MAX_RECORD: usize = 4 * 1024 * 1024;
const MAX_GROUP: usize = 64 * 1024 * 1024;
const MAX_OBJECTS: usize = 16_384;
const MAX_VALUES: usize = 2_000_000;
const MAX_FACES: usize = 128;
const MAX_EDGES: usize = 512;
const MAX_RING: usize = 128;
const MAX_PATHS: usize = 256;
const MAX_HISTORY: usize = 32_768;
const AG: f64 = 1e-7; // Existing planar station/reciprocal agreement, not a gap allowance.
const WI: f64 = 1e-9; // Existing native corner witness.
const AREA_EPS: f64 = 1e-10;
type Xyz = [f64; 3];
type Uv = [f64; 2];
type End = (usize, usize);

#[derive(Debug, Clone, Serialize)]
pub(crate) struct RecordWitness {
    pub owner: u32,
    pub channel: u64,
    pub stream: String,
    pub group_marker_offset: usize,
    pub group_record_offset: usize,
    pub inflated_record_offset: Option<usize>,
    pub body_bytes: usize,
    pub body_sha256: String,
}
#[derive(Debug)]
pub(crate) struct PlanarTerrainProof {
    pub owner: u32,
    pub source_guid: String,
    pub source_sha256: String,
    pub registry_sha256: String,
    pub release: u32,
    pub phase: i64,
    pub vertices_feet: Vec<Xyz>,
    pub triangles: Vec<[u32; 3]>,
    pub record_witnesses: Vec<RecordWitness>,
    pub face_count: usize,
    pub edge_count: usize,
    pub corrected_corner_count: usize,
    _verified: (), // private constructor seal; never deserialized
}
pub(crate) struct VerifiedPlanarTerrain {
    file: RevitFile,
    proof: PlanarTerrainProof,
}
impl VerifiedPlanarTerrain {
    pub(crate) fn into_parts(self) -> (RevitFile, PlanarTerrainProof) { (self.file, self.proof) }
}

fn sha(bytes: &[u8]) -> String { Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect() }
fn id(v: &Fv) -> Option<i64> { v.get("m_id")?.get("m_id64").or_else(||v.get("m_id")?.get("m_id"))?.as_i64() }
fn positive_id(v: &Fv) -> Result<u32> { let n=u32::try_from(id(v).context("native linked id")?)?; ensure!(n>0,"zero native linked id"); Ok(n) }
fn arr(v: &Fv) -> Result<&[Fv]> { v.as_array().context("array absent") }
fn xy<const N:usize>(v:&Fv) -> Result<[f64;N]> {
    let a=arr(v)?; ensure!(a.len()==N,"coordinate arity");
    let mut p=[0.;N]; for (i,x) in a.iter().enumerate() {p[i]=x.as_f64().context("coordinate")?;}
    ensure!(p.iter().all(|v|v.is_finite()&&v.abs()<=1e6),"unbounded coordinate"); Ok(p)
}
fn sub(a:Xyz,b:Xyz)->Xyz { std::array::from_fn(|i|a[i]-b[i]) }
fn add(a:Xyz,b:Xyz)->Xyz { std::array::from_fn(|i|a[i]+b[i]) }
fn scale(a:Xyz,s:f64)->Xyz { a.map(|v|v*s) }
fn dot(a:Xyz,b:Xyz)->f64 { (0..3).map(|i|a[i]*b[i]).sum() }
fn cross(a:Xyz,b:Xyz)->Xyz { [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]] }
fn norm(a:Xyz)->f64 { dot(a,a).sqrt() }
fn dist(a:Xyz,b:Xyz)->f64 { norm(sub(a,b)) }
fn xy_dist(a:Xyz,b:Xyz)->f64 { (a[0]-b[0]).hypot(a[1]-b[1]) }
fn sub2(a:Uv,b:Uv)->Uv { [a[0]-b[0],a[1]-b[1]] }
fn cross2(a:Uv,b:Uv)->f64 { a[0]*b[1]-a[1]*b[0] }
fn orient2(a:Uv,b:Uv,c:Uv)->f64 { cross2(sub2(b,a),sub2(c,a)) }
fn segment_dist(p:Uv,a:Uv,b:Uv)->f64 {
    let v=sub2(b,a);let w=sub2(p,a);let d=v[0]*v[0]+v[1]*v[1];
    let t=if d>0.{((w[0]*v[0]+w[1]*v[1])/d).clamp(0.,1.)}else{0.};
    (w[0]-v[0]*t).hypot(w[1]-v[1]*t)
}
fn tag(f:&Fv)->Result<i64> { let t=f["m_GInfo"]["m_tag"].as_i64().context("source geometry tag")?;ensure!(t>=0,"negative source tag");Ok(t) }
fn graph_limits()->GraphLimits {GraphLimits{max_values:MAX_VALUES,max_objects:MAX_OBJECTS,max_depth:128}}

fn witness(r:&Record,owner:u32,channel:u64,class:&str)->Result<RecordWitness> {
    let body=r.body.as_ref().context("native body absent")?;
    let g=r.graph.as_ref().context("native graph absent")?;
    let s=&r.source;
    ensure!(r.status=="complete_bounded_graph" && r.diagnostic.is_none()
        && r.identity.element_id==u64::from(owner) && r.channel==channel
        && r.class_name.as_deref()==Some(class) && g.objects.first().is_some_and(|o|o.class_name==class)
        && !g.objects.is_empty() && g.objects.len()<=MAX_OBJECTS
        && g.consumed_bytes==body.len() && body.len()==s.body_bytes && body.len()<=MAX_RECORD
        && sha(body)==s.body_sha256 && s.group.channel==channel && s.group.content_key.is_none()
        && s.stream.starts_with("Partitions/"),"unproved bounded record");
    Ok(RecordWitness{owner,channel,stream:s.stream.clone(),group_marker_offset:s.group.first_marker_offset,
        group_record_offset:s.group_record_offset,inflated_record_offset:s.group.inflated_offset.and_then(|v|v.checked_add(s.group_record_offset)),
        body_bytes:s.body_bytes,body_sha256:s.body_sha256.clone()})
}
fn complete(s:&Summary,release:u32,n:usize,registry:&str)->Result<()> {
    // Graveyard consists of unrelated deleted identities; selected IDs are
    // independently required to resolve once in their CURRENT native route.
    ensure!(s.revit_version==release && s.schema_sha256==registry && s.complete_graph_records==n && s.emitted_records==n
        && s.current_records_outside_route==0 && s.unsupported_graph_records==0 && s.unsupported_metadata_records==0
        && s.unread_partitions.is_empty() && s.refused_graph_ids.is_empty() && s.refused_graph_classes.is_empty()
        && s.requested_ids_absent_from_index.is_empty() && s.routed_to_unread_partitions.is_empty()
        && s.selected_ids_without_records.is_empty(),"incomplete selected current record route");
    Ok(())
}
fn records(file:&mut RevitFile, ids:&[u32], channel:u64, release:u32, registry:&str, control:&WalkerControl)->Result<BTreeMap<u32,Record>>{
    control.check()?;
    let wanted:BTreeSet<u64>=ids.iter().map(|&id|u64::from(id)).collect();ensure!(wanted.len()==ids.len(),"duplicate source request");
    let opts=Options{selected_ids:wanted,channels:[channel].into(),keep_body:true,record_extras:true,
        max_group_bytes:MAX_GROUP,max_graph_values:MAX_VALUES,max_graph_objects:MAX_OBJECTS,..Default::default()};
    let mut found=BTreeMap::new();
    let summary=extract_graphs(file,&opts,|r|{control.check()?;
        let id=u32::try_from(r.identity.element_id)?;
        ensure!(ids.contains(&id)&&found.len()<ids.len()&&found.insert(id,r).is_none(),"ambiguous selected source"); Ok(())})?;
    control.check()?;complete(&summary,release,ids.len(),registry)?;
    ensure!(found.len()==ids.len(),"missing selected record"); Ok(found)
}

// Re-read every declaring class's field spans for the bounded selected object.
// An exact pointer must lie in that raw field span, not merely somewhere in
// the owner graph. Anonymous tokens resolve only through a unique owned edge.
struct Raw<'a> { graph:&'a ObjectGraph, body:&'a [u8], registry:&'a Registry, control:&'a WalkerControl,
    spans:BTreeMap<usize,BTreeMap<String,(usize,usize)>> }
impl<'a> Raw<'a> {
    fn new(r:&'a Record,registry:&'a Registry,control:&'a WalkerControl)->Result<Self> {
        Ok(Self{graph:r.graph.as_ref().context("graph")?,body:r.body.as_deref().context("body")?,registry,control,spans:BTreeMap::new()})
    }
    fn f(&self,i:usize)->Result<&'a Fv> {Ok(&self.graph.objects.get(i).context("object index")?.fields)}
    fn class(&self,i:usize)->Result<&'a str> {Ok(&self.graph.objects.get(i).context("object index")?.class_name)}
    fn only(&self,class:&str)->Result<usize> {
        let ids=self.graph.objects.iter().enumerate().filter(|(_,o)|o.class_name==class).map(|(i,_)|i).collect::<Vec<_>>();
        ensure!(ids.len()==1,"missing or ambiguous {class}");Ok(ids[0])
    }
    fn absent(&self,class:&str)->bool {self.graph.objects.iter().all(|o|o.class_name!=class)}
    fn span(&mut self,i:usize,name:&str)->Result<(usize,usize)> {
        if !self.spans.contains_key(&i) {
            let o=self.graph.objects.get(i).context("span object")?;
            let mut spans=BTreeMap::new();let mut visited=BTreeSet::new();let mut ct=o.class_tag;
            while ct>=12 {
                self.control.check()?; ensure!(visited.insert(ct)&&visited.len()<=64,"class chain cycle");
                let c=self.registry.class(ct).context("schema class")?;
                let re=decode_object_fields_spanning(self.body,self.registry,o.start,o.class_tag,&graph_limits(),Spans::Class(ct))?;
                ensure!(re.end==o.fields_end&&re.fields==o.fields,"source re-read mismatch");
                for s in re.field_spans.iter().filter(|s|s.class_tag==ct) {
                    ensure!(s.start>=o.start&&s.end<=o.fields_end&&s.start<=s.end&&spans.insert(s.name.clone(),(s.start,s.end)).is_none(),"ambiguous source field span");
                }
                ct=c.parent_reference.tag;
            }
            self.spans.insert(i,spans);
        }
        self.spans[&i].get(name).copied().context("missing raw field span")
    }
    fn ptr(&mut self,i:usize,key:&str,p:&Fv)->Result<Option<usize>> {
        let (lo,hi)=self.span(i,key)?;
        exact_pointer(self.graph,self.body,(lo,hi),i,p)
    }
    fn one(&mut self,i:usize,key:&str)->Result<Option<usize>> {let val=&self.f(i)?[key];self.ptr(i,key,val)}
    fn list(&mut self,i:usize,key:&str)->Result<Vec<usize>> {
        let vals=arr(&self.f(i)?[key])?;ensure!(vals.len()<=MAX_OBJECTS,"pointer list budget");
        vals.iter().map(|v|self.ptr(i,key,v)?.context("null list pointer")).collect()
    }
    fn need(&mut self,i:usize,key:&str,cls:&str)->Result<usize> {
        let t=self.one(i,key)?.context("missing owned pointer")?;ensure!(self.class(t)?==cls,"wrong owned pointer class");Ok(t)
    }
    fn exact_list(&mut self,i:usize,key:&str,cls:&str)->Result<Vec<usize>> {
        let l=self.list(i,key)?;let set:BTreeSet<_>=l.iter().copied().collect();
        ensure!(!l.is_empty()&&set.len()==l.len()&&l.iter().all(|&j|self.class(j).ok()==Some(cls)),"duplicate or foreign list member");Ok(l)
    }
}
fn exact_pointer(graph:&ObjectGraph,body:&[u8],(lo,hi):(usize,usize),i:usize,p:&Fv)->Result<Option<usize>> {
        let off=usize::try_from(p["offset"].as_u64().context("raw pointer offset")?)?;
        let tok=u32::try_from(p["pointer_token"].as_u64().context("raw pointer token")?)?;
        let end=off.checked_add(4).context("pointer overflow")?;
        ensure!(lo<=off&&end<=hi&&u32::from_le_bytes(body.get(off..end).context("raw pointer bounds")?.try_into()?)==tok,"pointer outside raw source field");
        let edges=graph.edges.iter().filter(|e|e.source_object_index==i&&e.pointer_offset==off).collect::<Vec<_>>();
        if tok==0 {
            ensure!(edges.is_empty()&&p["class_tag"].is_null(),"ambiguous null pointer");return Ok(None);
        }
        let t=pointer(graph,i,p)?.context("missing local graph target")?;
        let o=graph.objects.get(t).context("pointer target")?;
        if let Some(tag)=p["class_tag"].as_u64(){
            ensure!(end.checked_add(2).context("class tag overflow")?<=hi
                && body.get(end..end+2).is_some_and(|b|u16::from_le_bytes([b[0],b[1]]) as u64==tag)
                && tag==u64::from(o.class_tag)&&edges.len()==1
                && edges[0].target_object_index==t&&edges[0].target_class_tag==o.class_tag&&edges[0].pointer_token==tok
                && (tok==u32::MAX||o.token==tok),"owning native pointer mismatch");
        }else{
            ensure!(p["class_tag"].is_null()&&edges.is_empty()&&tok!=u32::MAX&&o.token==tok
                && graph.objects.iter().filter(|o|o.token==tok).count()==1,"ambiguous native reference token");
        }
        Ok(Some(t))
}

fn scope(v:&Fv,owner:u32,phase:i64)->Result<()> {
    ensure!(id(&v["m_id"])==Some(i64::from(owner))&&id(&v["m_unplacedOwnerId"])==Some(-1)
        &&id(&v["m_famId"])==Some(-1)&&id(&v["m_ownerDBViewId"])==Some(-1)
        &&v["m_dummy"].as_bool()==Some(false)&&v["m_moribund"].as_bool()==Some(false)
        &&v["m_docAccess"]["m_pDoc"]["pointer_token"].as_u64()==Some(1)
        &&id(&v["m_createdPhaseId"])==Some(phase)&&id(&v["m_demolishedPhaseId"])==Some(-1)
        &&matches!(id(&v["m_designOptionId"]),Some(-1|-4)),"unqualified placed scope");
    Ok(())
}
fn line(v:&Fv)->Result<[Xyz;3]> {
    let o=xy::<3>(&v["m_origin"])?;let d=xy::<3>(&v["m_dirVec"])?;let e=xy::<2>(&v["m_endParams"])?;
    ensure!(norm(d)>1e-8&&(e[1]-e[0]).abs()>1e-8,"degenerate authored line");
    let out=[add(o,scale(d,e[0])),add(o,scale(d,(e[0]+e[1])/2.)),add(o,scale(d,e[1]))];
    ensure!(out.iter().flatten().all(|v|v.is_finite()&&v.abs()<=1e6),"authored curve overflow");Ok(out)
}
fn history<const N:usize>(v:&Fv,key:&str)->Result<BTreeMap<i64,[i64;N]>> {
    let a=arr(v)?;ensure!(!a.is_empty()&&a.len()<=MAX_HISTORY,"history budget");
    let mut out=BTreeMap::new();for e in a {
        let n=e["m_id"].as_i64().context("history tag")?;let a=arr(&e[key]["m_keys"])?;
        ensure!(a.len()==N,"history key arity");let mut keys=[0;N];for i in 0..N{keys[i]=a[i].as_i64().context("history key")?;}
        ensure!(n>=0&&out.insert(n,keys).is_none(),"ambiguous history tag");
    }Ok(out)
}
struct Authority { sketch: Vec<[Xyz;3]>, edges:BTreeMap<i64,[i64;4]>, faces:BTreeMap<i64,[i64;3]> }
impl Authority {
    fn authored_corner(&self,c:Xyz)->bool {
        // Exactly two distinct authored lines, each having one endpoint at
        // the corner. A duplicated anchor, interior line or competing end
        // cannot become an authority merely by proximity.
        let mut found=0;
        for line in &self.sketch {
            let a=xy_dist(c,line[0])<=WI;let b=xy_dist(c,line[2])<=WI;
            if a&&b{return false}
            if a||b{found+=1;}
        }found==2
    }
}
fn sketch_scope(v:&Fv,owner:u32,sketch_id:u32,option:i64)->Result<()> {
    ensure!(id(&v["m_id"])==Some(i64::from(sketch_id))&&positive_id(&v["m_userId"])?==owner
        &&id(&v["m_unplacedOwnerId"])==Some(-1)&&id(&v["m_famId"])==Some(-1)&&id(&v["m_ownerDBViewId"])==Some(-1)
        &&id(&v["m_createdPhaseId"])==Some(-1)&&id(&v["m_demolishedPhaseId"])==Some(-1)
        &&matches!(option,-1|-4)&&id(&v["m_designOptionId"])==Some(option)
        &&v["m_docAccess"]["m_pDoc"]["pointer_token"].as_u64()==Some(1)&&v["m_docAccess"]["m_pDoc"]["class_tag"].is_null()
        &&v["m_dummy"].as_bool()==Some(false)&&v["m_moribund"].as_bool()==Some(false),
        "foreign authored sketch scope or owner");
    Ok(())
}

fn authority(root:&mut Raw<'_>,sketch:&mut Raw<'_>,owner:u32,sketch_id:u32)->Result<Authority>{
    ensure!(root.absent("Geometry")&&root.absent("GPoint")&&root.absent("SlabShapeEditGStep"),"alternative source carrier");
    ensure!(arr(&root.f(0)?["m_pRefFaces"])?.is_empty() && root.one(0,"m_oGeomToElemMap")?.is_none(),"alternate geometry authority");
    let helper=root.only("ToposolidExtrusionHelper")?;
    let cell=root.need(0,"m_cellList","CellList")?;
    ensure!(root.list(cell,"m_cells")?.iter().filter(|&&x|x==helper).count()==1,"helper not owned by selected root");
    ensure!(root.f(helper)?["m_complete"].as_bool()==Some(true)&&positive_id(&root.f(helper)?["m_sketchId"])?==sketch_id,
        "incomplete reciprocal helper");
    let steps=root.need(0,"m_geomSteps","GeomStepList")?;ensure!(root.only("GeomStepList")?==steps,"duplicate step list");
    for key in ["m_bRepFormSnapshot","m_bRepAdjustSnapshot","m_bRepCutOutSnapshot","m_bRepPostCutOutSnapshot"] {
        ensure!(root.one(steps,key)?.is_none(),"alternate BRep snapshot");
    }
    for key in ["m_bRepAdjustGList","m_bRepCutOutGList","m_bRepPostCutOutGList","m_bRepTweakGList"] {
        ensure!(arr(&root.f(steps)?[key])?.is_empty(),"unsupported competing BRep step");
    }
    let ext=root.exact_list(steps,"m_bRepFormGList","ExtrusionGStep")?;
    ensure!(ext.len()==1&&root.only("ExtrusionGStep")?==ext[0],"extrusion history scope");
    root.span(ext[0],"m_edgeHistTable")?;root.span(ext[0],"m_faceHistTable")?;
    let edges=history::<4>(&root.f(ext[0])?["m_edgeHistTable"],"m_edgeHist")?;
    let faces=history::<3>(&root.f(ext[0])?["m_faceHistTable"],"m_faceHist")?;
    let loops=root.exact_list(helper,"m_pCurveLoops","CurveLoop")?;
    ensure!(loops.len()==1&&root.only("CurveLoop")?==loops[0],"ambiguous authored profile");
    let profile=root.exact_list(loops[0],"m_curves","GLine")?;
    let option=id(&root.f(0)?["m_designOptionId"]).context("owner design scope")?;
    sketch_scope(sketch.f(0)?,owner,sketch_id,option)?;
    let (lo,hi)=sketch.span(0,"m_docAccess")?;
    ensure!(hi-lo==4&&sketch.body.get(lo..hi)==Some(&[1,0,0,0])
        &&sketch.f(0)?["m_docAccess"]["m_pDoc"]["offset"].as_u64()==Some(lo as u64),"sketch raw local document authority");
    let absorbed=sketch.exact_list(0,"m_absorbedCurves","GLine")?;
    ensure!(profile.len()>=3&&profile.len()<=MAX_RING&&profile.len()==absorbed.len(),"authored profile census");
    let mut p=BTreeMap::new();for i in profile {root.span(i,"m_endParams")?;let f=root.f(i)?;ensure!(p.insert(tag(f)?,line(f)?).is_none(),"duplicate helper curve tag");}
    let mut s=BTreeMap::new();for i in absorbed {sketch.span(i,"m_endParams")?;let f=sketch.f(i)?;ensure!(s.insert(tag(f)?,line(f)?).is_none(),"duplicate sketch curve tag");}
    ensure!(p.keys().eq(s.keys()),"helper/sketch tag mismatch");
    for (t,a) in &p {let b=&s[t];let same=(0..3).all(|i|dist(a[i],b[i])<=AG);
        let rev=(0..3).all(|i|dist(a[i],b[2-i])<=AG);ensure!(same^rev,"ambiguous independent authored line");}
    let sketch=s.into_values().collect::<Vec<_>>();
    for (i,l) in sketch.iter().enumerate(){
        ensure!(xy_dist(l[0],l[2])>1e-8,"vertical sketch edge");
        for k in [0,2] {ensure!(sketch.iter().enumerate().filter(|(j,m)|*j!=i&&(xy_dist(l[k],m[0])<=WI||xy_dist(l[k],m[2])<=WI)).count()==1,
            "not uniquely connected authored corner");}
    }
    // Follow the unique authored endpoint incidence graph as one connected
    // horizontal polygon. The corner proof is XY, but an unrelated vertical,
    // crossing, branched or duplicate loop must not stand in for that profile.
    let z=sketch[0][0][2];
    ensure!(sketch.iter().flatten().all(|p|(p[2]-z).abs()<=WI),"not a horizontal authored sketch");
    let mut used=BTreeSet::from([0usize]);let mut ring=vec![[sketch[0][0][0],sketch[0][0][1]]];
    let mut cur=sketch[0][2];
    while used.len()<sketch.len(){
        let next=sketch.iter().enumerate().filter(|(i,_)|!used.contains(i))
            .flat_map(|(i,l)|[0usize,2].into_iter().filter_map(move |k|(xy_dist(l[k],cur)<=WI).then_some((i,k)))).collect::<Vec<_>>();
        ensure!(next.len()==1,"not one connected authored sketch loop");
        let (i,k)=next[0];used.insert(i);ring.push([cur[0],cur[1]]);cur=sketch[i][2-k];
    }
    ensure!(xy_dist(cur,sketch[0][0])<=WI,"authored sketch does not close");
    simple_polygon(&ring)?;
    Ok(Authority{sketch,edges,faces})
}
#[derive(Clone,Debug)]
struct Plane {
    origin:Xyz, x:Xyz, y:Xyz, normal:Xyz, d:f64, orient:bool,
    surface:[Uv;2], envelope:[Uv;2],
}
impl Plane {
    fn from(face:&Fv,p:&Fv,lp:&Fv)->Result<Self> {
        let origin=xy::<3>(&p["m_origin"])?;let x=xy::<3>(&p["m_xVec"])?;let y=xy::<3>(&p["m_yVec"])?;
        let n=cross(x,y);let len=norm(n);ensure!(len>1e-8&&len.is_finite(),"singular source plane");
        let normal=scale(n,1./len);
        let orient=p["m_orientFlag"].as_bool().context("plane orientation")?^(face["m_faceFlags_v9"].as_u64().context("face flags")?&2!=0);
        fn bounds(v:&Fv)->Result<[Uv;2]> {let b=arr(&v["m_corners"])?;ensure!(b.len()==2,"source envelope");let lo=xy::<2>(&b[0])?;let hi=xy::<2>(&b[1])?;
            ensure!(lo[0]<=hi[0]&&lo[1]<=hi[1],"inverted envelope");Ok([lo,hi])}
        Ok(Self{origin,x,y,normal,d:dot(origin,normal),orient,surface:bounds(&p["m_Envelope"])?,
            envelope:bounds(&lp["m_Envelope"])?})
    }
    fn xyz(&self,uv:Uv)->Xyz {add(self.origin,add(scale(self.x,uv[0]),scale(self.y,uv[1])))}
    fn residual(&self,p:Xyz)->f64 {dot(self.normal,p)-self.d}
    fn uv(&self,p:Xyz)->Result<Uv>{
        let w=sub(p,self.origin);
        let xx=dot(self.x,self.x);let yy=dot(self.y,self.y);let xy=dot(self.x,self.y);
        let d=dot(cross(self.x,self.y),cross(self.x,self.y));
        ensure!(d>1e-16,"singular UV plane");
        let u=[(dot(w,self.x)*yy-dot(w,self.y)*xy)/d,(dot(w,self.y)*xx-dot(w,self.x)*xy)/d];
        ensure!(dist(self.xyz(u),p)<=AG,"source station outside incident plane");Ok(u)
    }
    fn bounded_uv(&self,uv:Uv)->bool {
        [&self.surface,&self.envelope].iter().all(|b|(0..2).all(|i|uv[i]>=b[0][i]-AG&&uv[i]<=b[1][i]+AG))
    }
}
#[derive(Debug)]
struct Edge { faces:[usize;2], ends:[[Xyz;2];2], tag:i64 } // ends[end][incident side]
#[derive(Debug)]
struct Face { plane:Plane, ring:Vec<usize> }
struct Carrier {faces:BTreeMap<usize,Face>,edges:BTreeMap<usize,Edge>}

fn visible_direct_carrier(selected:&crate::research::native_graphics_traversal::GraphicsSelection,geom:usize)->Result<()> {
    ensure!(selected.diagnostics.is_empty()&&selected.rejected_filters==0&&selected.excluded_visibility_branches==0
        &&selected.excluded_rendered_assets==0&&selected.excluded_non_surface_branches==0
        &&selected.selected.len()==1,"ordinary graphics visibility/selection not proven");
    let sel=&selected.selected[0];
    const IDENTITY:[[f64;4];4]=[[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,0.],[0.,0.,0.,1.]];
    ensure!(sel.object_index==geom&&sel.path==[0,geom]&&sel.world_transform==IDENTITY
        &&sel.source_owner_id.is_none()&&!sel.hidden&&!sel.filtered&&!sel.rendered_asset_mesh,
        "ordinary carrier is not direct visible untransformed own geometry");
    Ok(())
}

fn carrier(g:&mut Raw<'_>,owner:u32,auth:&Authority)->Result<Carrier>{
    ensure!(g.f(0)?["m_elementId"].as_u64()==Some(u64::from(owner))&&tag(g.f(0)?)?==i64::from(owner),
        "graphics root owner mismatch");
    let geom=g.exact_list(0,"m_subNodes","Geometry")?;
    ensure!(geom.len()==1&&g.only("Geometry")?==geom[0],"not one direct graphics carrier");
    let geom=geom[0];
    // The ordinary visibility/context selector, not a bypassing raw graph
    // walk, must independently select exactly this direct native carrier.
    let selected=crate::research::native_graphics_traversal::select_graphics(g.graph);
    visible_direct_carrier(&selected,geom)?;
    let fs=g.exact_list(geom,"m_pFaces","Face")?;let es=g.exact_list(geom,"m_pEdges","Edge")?;
    ensure!(fs.len()<=MAX_FACES&&es.len()<=MAX_EDGES&&fs.len()>=4&&es.len()>=6,"carrier face/edge budget");
    ensure!(g.graph.objects.iter().filter(|o|o.class_name=="Face").count()==fs.len()
        &&g.graph.objects.iter().filter(|o|o.class_name=="Edge").count()==es.len()
        &&g.graph.objects.iter().filter(|o|o.class_name=="Plane").count()==fs.len()
        &&g.graph.objects.iter().filter(|o|o.class_name=="EdgeLoop").count()==fs.len(),"alternate or missing carrier member");
    let mut faces=BTreeMap::new();let mut loops=BTreeSet::new();let mut surfaces=BTreeSet::new();let mut face_tags=BTreeSet::new();
    let edge_set:BTreeSet<_>=es.iter().copied().collect();
    for &fi in &fs {
        g.control.check()?;
        let f=g.f(fi)?;let t=tag(f)?;
        ensure!(auth.faces.contains_key(&t)&&face_tags.insert(t)&&arr(&f["m_faceRegions"])?.is_empty(),"unproved face history or regions");
        let p=g.need(fi,"m_pSurf","Plane")?;let lp=g.need(fi,"m_pFirstLoop","EdgeLoop")?;
        ensure!(loops.insert(lp)&&surfaces.insert(p),"shared or duplicate source plane/loop");
        let l=g.f(lp)?;ensure!(l["m_open"].as_bool()==Some(false)&&g.one(lp,"m_nextLoop")?.is_none()
            &&g.one(lp,"m_pFace")?==Some(fi),"not one reciprocal closed trim loop");
        let plane=Plane::from(f,g.f(p)?,l)?;
        let mut ring=Vec::new();let mut prev=lp;
        let mut current=g.one(lp,"m_next")?.context("missing first face edge")?;
        while current!=lp {
            ensure!(edge_set.contains(&current)&&!ring.contains(&current)&&ring.len()<MAX_RING,"open repeated or foreign edge loop");
            let incident=g.exact_list(current,"m_pFace","Face")?;
            ensure!(incident.len()==2&&incident.contains(&fi),"edge incident ownership");
            let s=incident.iter().position(|&x|x==fi).context("edge side")?;
            // m_prev/next contain one native loop pointer when the side
            // terminates, hence cannot demand Edge class here.
            let prevs=g.list(current,"m_prev")?;let nexts=g.list(current,"m_next")?;
            ensure!(prevs.len()==2&&nexts.len()==2&&prevs[s]==prev,"nonreciprocal loop previous");
            ring.push(current);prev=current;current=nexts[s];
        }
        ensure!(ring.len()>=3&&g.one(lp,"m_prev")?==Some(prev),"bad final loop edge");
        faces.insert(fi,Face{plane,ring});
    }
    let mut edges=BTreeMap::new();let mut tags=BTreeSet::new();
    for e in es {
        g.control.check()?;
        let f=g.f(e)?;let t=tag(f)?;ensure!(auth.edges.contains_key(&t)&&tags.insert(t),"missing or duplicate native edge history");
        let l=g.exact_list(e,"m_pFace","Face")?;
        ensure!(l.len()==2&&l.iter().all(|i|faces.contains_key(i)&&faces[i].ring.contains(&e))
            &&faces.values().filter(|f|f.ring.contains(&e)).count()==2,"nonreciprocal edge census");
        let (a,b)=g.span(e,"m_firstAndLastEdgePnts")?;let (c,d)=g.span(e,"m_interiorEdgePnts")?;
        ensure!(b-a==64&&d-c==4&&arr(&f["m_interiorEdgePnts"])?.is_empty()
            &&g.body.get(c..d)==Some(&[0,0,0,0]),"not straight two-station native edge");
        let pts=arr(&f["m_firstAndLastEdgePnts"])?;ensure!(pts.len()==2,"edge station arity");
        let mut ends=[[[0.;3];2];2];
        for k in 0..2 {
            let uv=arr(&pts[k]["uv"])?;ensure!(uv.len()==2,"edge sample arity");
            for s in 0..2 {
                let u=xy::<2>(&uv[s])?;
                // Independently check the literal 2x2 UV station bytes, not a
                // synthetic graph interpretation. Field span pins offset.
                for j in 0..2 {
                    let o=a+((k*2+s)*2+j)*8;
                    let raw=f64::from_le_bytes(g.body.get(o..o+8).context("raw UV bytes")?.try_into()?);
                    ensure!(raw.to_bits()==u[j].to_bits(),"raw UV station mismatch");
                }
                let pl=&faces[&l[s]].plane;ensure!(pl.bounded_uv(u),"native edge station outside envelope");ends[k][s]=pl.xyz(u);
            }
            ensure!(dist(ends[k][0],ends[k][1])<=AG,"shared edge saved reciprocal disagreement");
        }
        ensure!(dist(ends[0][0],ends[1][0])>1e-8&&dist(ends[0][1],ends[1][1])>1e-8,"collapsed native edge");
        edges.insert(e,Edge{faces:[l[0],l[1]],ends,tag:t});
    }
    Ok(Carrier{faces,edges})
}

fn intersection(a:&Plane,b:&Plane,c:&Plane)->Option<Xyz> {
    let det=dot(a.normal,cross(b.normal,c.normal));if !det.is_finite()||det.abs()<=1e-8{return None}
    // Work about a source origin, avoiding a large cancellation between
    // global coordinates. Only the stored witnessed endpoint is selected.
    let o=a.origin;let d=[a.d-dot(a.normal,o),b.d-dot(b.normal,o),c.d-dot(c.normal,o)];
    let p=add(o,scale(add(add(scale(cross(b.normal,c.normal),d[0]),scale(cross(c.normal,a.normal),d[1])),
        scale(cross(a.normal,b.normal),d[2])),1./det));
    if p.iter().all(|v|v.is_finite()&&v.abs()<=1e6)&&[a,b,c].iter().all(|x|x.residual(p).abs()<=WI){Some(p)}else{None}
}
#[derive(Debug)]
struct Rule { pairs:Vec<(usize,usize)>, witnessed:bool }
fn allowed(c:&Carrier,auth:&Authority,a:usize,b:usize,face:usize)->Result<Rule>{
    let e=&c.edges[&a];let f=&c.edges[&b];
    let mut strict=Vec::new();for i in 0..2{for j in 0..2{if dist(e.ends[i][0],f.ends[j][0])<=AG{strict.push((i,j))}}}
    if !strict.is_empty(){ensure!(strict.len()==1,"ambiguous ordinary endpoint adjacency");return Ok(Rule{pairs:strict,witnessed:false})}
    let o=*e.faces.iter().find(|&&x|x!=face).context("edge adjacent face")?;
    let p=*f.faces.iter().find(|&&x|x!=face).context("edge adjacent face")?;
    ensure!(o!=p,"not three independently incident planes");
    let v=intersection(&c.faces[&face].plane,&c.faces[&o].plane,&c.faces[&p].plane).context("no unique three-plane corner")?;
    ensure!(auth.authored_corner(v),"no unique authored sketch corner");
    let mut pairs=Vec::new();
    for i in 0..2{for j in 0..2{if e.ends[i].iter().all(|&x|dist(x,v)<=WI)||f.ends[j].iter().all(|&x|dist(x,v)<=WI){pairs.push((i,j))}}}
    ensure!(!pairs.is_empty(),"no reciprocal stored witness");
    Ok(Rule{pairs,witnessed:true})
}
struct Repair { group:BTreeSet<End>, witness:Vec<End> }
struct Topology {vertices:Vec<Xyz>, index:BTreeMap<End,usize>, rings:BTreeMap<usize,Vec<End>>, corrected:usize}
fn topology(c:&Carrier,auth:&Authority,control:&WalkerControl)->Result<Topology>{
    let mut rings=BTreeMap::new();let mut contacts:BTreeMap<End,Vec<End>>=BTreeMap::new();
    let mut special=Vec::new();
    for (&fi,f) in &c.faces {
        control.check()?;
        let n=f.ring.len();let rules=(0..n).map(|i|allowed(c,auth,f.ring[i],f.ring[(i+1)%n],fi)).collect::<Result<Vec<_>>>()?;
        let mut paths=vec![vec![0usize],vec![1usize]];
        for r in &rules[..n-1] {
            let mut next=Vec::new();
            for p in &paths{for &(i,j) in &r.pairs{if i==1-p[p.len()-1]{
                ensure!(next.len()<MAX_PATHS,"face orientation path budget");let mut q=p.clone();q.push(j);next.push(q);
            }}}
            paths=next;
        }
        paths.retain(|p|rules[n-1].pairs.contains(&(1-p[n-1],p[0])));
        ensure!(paths.len()==1,"ambiguous global directed ring");
        let ring=f.ring.iter().copied().zip(paths.pop().unwrap()).collect::<Vec<_>>();
        for i in 0..n {let (a,s)=ring[i];let b=ring[(i+1)%n];let a=(a,1-s);
            contacts.entry(a).or_default().push(b);contacts.entry(b).or_default().push(a);
            if rules[i].witnessed {special.push((a,b));}
        }
        rings.insert(fi,ring);
    }
    ensure!(contacts.len()==c.edges.len()*2&&contacts.values().all(|v|v.len()==2&&v[0]!=v[1]),"not two topological corner contacts per native endpoint");
    let mut vertices=Vec::new();let mut index=BTreeMap::new();let mut repairs=Vec::<Repair>::new();
    for &root in contacts.keys() {
        control.check()?;if index.contains_key(&root){continue}
        let mut group=BTreeSet::new();let mut pending=vec![root];
        while let Some(x)=pending.pop(){if group.insert(x){pending.extend(&contacts[&x]);}}
        ensure!(group.len()>=3&&group.len()<=MAX_EDGES,"invalid vertex link loop");
        let samples=group.iter().flat_map(|&(e,i)|c.edges[&e].ends[i]).collect::<Vec<_>>();
        let incident:BTreeSet<_>=group.iter().flat_map(|(e,_)|c.edges[e].faces).collect();
        let exact=samples.iter().all(|&p|samples.iter().all(|&q|dist(p,q)<=AG));
        let pos=if exact{samples[0]}else{
            ensure!(group.len()==3&&incident.len()==3,"witness exception requires three edges and planes");
            let p=incident.iter().map(|i|&c.faces[i].plane).collect::<Vec<_>>();
            let v=intersection(p[0],p[1],p[2]).context("unproved three-plane corner")?;
            let wit=group.iter().copied().filter(|&(e,i)|c.edges[&e].ends[i].iter().all(|&x|dist(x,v)<=WI)).collect::<Vec<_>>();
            ensure!(wit.len()==2,"missing two reciprocal source witnesses");
            let v=c.edges[&wit[0].0].ends[wit[0].1][0];
            ensure!(wit.iter().all(|&(e,i)|c.edges[&e].ends[i].iter().all(|&x|dist(x,v)<=WI))
                &&auth.authored_corner(v)&&p.iter().all(|x|x.residual(v).abs()<=WI),"canonical point not jointly witnessed");
            let alt=group.iter().copied().find(|x|!wit.contains(x)).context("alternate endpoint")?;
            let e=&c.edges[&alt.0];let alternate=e.ends[alt.1][0];
            ensure!(e.faces.iter().all(|i|c.faces[i].plane.residual(alternate).abs()<=AG&&c.faces[i].plane.residual(v).abs()<=AG)
                &&p.iter().any(|x|x.residual(alternate).abs()>AG),"alternate does not uniquely contradict third plane");
            ensure!(group.iter().all(|&(e,i)|{let x=&c.edges[&e];dist(v,x.ends[i][0])<0.5*dist(x.ends[i][0],x.ends[1-i][0])}),"corner extension overtakes native station");
            repairs.push(Repair{group:group.clone(),witness:wit});v
        };
        ensure!(vertices.iter().all(|&q|dist(q,pos)>WI),"distinct source topology shares duplicate coordinates");
        for &e in &group{ensure!(index.insert(e,vertices.len()).is_none(),"duplicate topology assignment");}
        vertices.push(pos);
    }
    // This narrow source-authority contract is a pair of repaired vertex
    // groups at both ends of one generated edge, explicitly linked by native
    // history. It is not a generic rule for arbitrary mismatched endpoints.
    ensure!(repairs.len()==2&&special.len()==4,"not one supported generated-edge corner pair");
    for &(a,b) in &special{ensure!(index[&a]==index[&b]&&repairs.iter().filter(|r|r.group.contains(&a)&&r.group.contains(&b)).count()==1,"unwitnessed exceptional adjacency")}
    let common=repairs[0].witness.iter().filter(|&&(e,_)|repairs[1].witness.iter().any(|&(f,_)|f==e)).copied().collect::<Vec<_>>();
    ensure!(common.len()==1,"ambiguous shared generated edge");
    let (e,end)=common[0];ensure!(repairs[1].witness.contains(&(e,1-end)),"generated edge witnesses not opposite ends");
    let h0:BTreeSet<_>=repairs[0].group.iter().filter(|&&(i,_)|i!=e).map(|&(i,_)|c.edges[&i].tag).collect();
    let h1:BTreeSet<_>=repairs[1].group.iter().filter(|&&(i,_)|i!=e).map(|&(i,_)|c.edges[&i].tag).collect();
    let h=auth.edges[&c.edges[&e].tag];
    let linked=|a:&BTreeSet<i64>,b:&BTreeSet<i64>|BTreeSet::from([h[1],h[2]])==*a
        &&b.iter().map(|t|auth.edges[t][1]).collect::<BTreeSet<_>>()==*a;
    ensure!(h0.len()==2&&h1.len()==2&&(linked(&h0,&h1)^linked(&h1,&h0)),"native history does not uniquely link both generated-edge ends");
    ensure!(vertices.len()+c.faces.len()==c.edges.len()+2,"native shell Euler characteristic");
    for (&i,e) in &c.edges {
        let a=vertices[index[&(i,0)]];let b=vertices[index[&(i,1)]];ensure!(dist(a,b)>1e-8,"canonical edge collapse");
        for s in 0..2 {
            let p=e.ends[0][s];let q=e.ends[1][s];let d=sub(q,p);let unit=scale(d,1./norm(d));
            ensure!(dot(sub(b,a),unit)>0.,"canonical edge reverses native trace");
            for (old,new) in [(p,a),(q,b)]{let d=sub(new,old);
                ensure!(norm(sub(d,scale(unit,dot(d,unit))))<=AG,"canonical point leaves exact native line");
            }
        }
    }
    Ok(Topology{vertices,index,rings,corrected:repairs.len()})
}
// Return all segment intersections in the source plane. Parallel collinear
// contacts are represented by the endpoints of their overlap. A nonshared
// coincident edge is consequently not mistaken for an empty intersection.
fn segment_contacts(a:Uv,b:Uv,c:Uv,d:Uv)->Vec<Uv>{
    let r=sub2(b,a);let s=sub2(d,c);let det=cross2(r,s);
    if det.abs()>1e-15 {
        let q=sub2(c,a);let t=cross2(q,s)/det;let u=cross2(q,r)/det;
        let l=r[0].hypot(r[1]);let m=s[0].hypot(s[1]);
        if t>=-AG/l&&t<=1.+AG/l&&u>=-AG/m&&u<=1.+AG/m {
            let t=t.clamp(0.,1.);return vec![[a[0]+r[0]*t,a[1]+r[1]*t]]
        }
        Vec::new()
    } else {
        [a,b,c,d].into_iter().filter(|&p|segment_dist(p,a,b)<=AG&&segment_dist(p,c,d)<=AG).collect()
    }
}
fn polygon_area(p:&[Uv])->f64 {
    // Relative to the first point, to avoid subtracting large products of
    // absolute UV coordinates.
    if p.len()<3{return 0.}
    (1..p.len()-1).map(|i|orient2(p[0],p[i],p[i+1])*0.5).sum()
}
fn point_in_triangle(p:Uv,t:[Uv;3])->bool {
    let sign=orient2(t[0],t[1],t[2]).signum();
    (0..3).all(|i|orient2(t[i],t[(i+1)%3],p)*sign>=-AG*sub2(t[i],t[(i+1)%3])[0].hypot(sub2(t[i],t[(i+1)%3])[1]))
}
fn simple_polygon(p:&[Uv])->Result<()> {
    ensure!(p.len()>=3&&polygon_area(p).abs()>1e-12,"degenerate polygon area");
    for i in 0..p.len() {
        let a=p[i];let b=p[(i+1)%p.len()];
        ensure!(sub2(a,b)[0].hypot(sub2(a,b)[1])>1e-8,"collapsed polygon edge");
        for j in i+1..p.len(){
            if j==i+1||(i==0&&j==p.len()-1){continue}
            ensure!(segment_contacts(a,b,p[j],p[(j+1)%p.len()]).is_empty(),"self-intersecting native face");
        }
    }Ok(())
}

// Triangle intersection in a common plane by convex clipping. Exact contacts
// are separately checked against the native topological shared edge/vertex;
// area test prevents a shared boundary from hiding a coincident face.
fn clip_triangle(a:[Uv;3],b:[Uv;3])->Vec<Uv> {
    let mut p=a.to_vec();let sign=orient2(b[0],b[1],b[2]).signum();
    for i in 0..3 {
        let x=b[i];let y=b[(i+1)%3];let mut out=Vec::new();
        if p.is_empty(){break}
        let mut prev=p[p.len()-1];let mut vp=orient2(x,y,prev)*sign;
        for cur in p {
            let vc=orient2(x,y,cur)*sign;
            if (vc>=0.)!=(vp>=0.){let q=vp/(vp-vc);out.push([prev[0]+(cur[0]-prev[0])*q,prev[1]+(cur[1]-prev[1])*q]);}
            if vc>=0.{out.push(cur)}
            prev=cur;vp=vc;
        }
        p=out;
    }p
}
fn allowed_point(p:Uv,points:&[Uv],edges:&[(Uv,Uv)])->bool{
    points.iter().any(|&q|sub2(p,q)[0].hypot(sub2(p,q)[1])<=AG)
        ||edges.iter().any(|&(a,b)|segment_dist(p,a,b)<=AG)
}
fn coplanar_check(a:[Uv;3],b:[Uv;3],points:&[Uv],edges:&[(Uv,Uv)])->Result<()>{
    let clip=clip_triangle(a,b);
    ensure!(polygon_area(&clip).abs()<=AREA_EPS,"coplanar face overlap");
    for p in clip.into_iter().chain(a.into_iter().filter(|&p|point_in_triangle(p,b)))
        .chain(b.into_iter().filter(|&p|point_in_triangle(p,a))){
        ensure!(allowed_point(p,points,edges),"unexpected shared coplanar point");
    }
    for i in 0..3{for j in 0..3 {
        for p in segment_contacts(a[i],a[(i+1)%3],b[j],b[(j+1)%3]){
            ensure!(allowed_point(p,points,edges),"unexpected coplanar segment intersection");
        }
    }}Ok(())
}
fn triangle_plane_interval(t:[Xyz;3],p:&Plane,origin:Xyz,direction:Xyz)->Option<(f64,f64)>{
    let d=t.map(|v|p.residual(v));let mut coords=Vec::new();
    let proj=|v:Xyz|dot(sub(v,origin),direction);
    for i in 0..3 {
        let j=(i+1)%3;
        if d[i].abs()<=AG {coords.push(proj(t[i]));}
        if (d[i]>AG&&d[j] < -AG)||(d[i] < -AG&&d[j]>AG) {
            let u=d[i]/(d[i]-d[j]);coords.push(proj(add(t[i],scale(sub(t[j],t[i]),u))));
        }
    }
    if coords.is_empty(){None}
    else {Some((coords.iter().copied().fold(f64::INFINITY,f64::min),coords.iter().copied().fold(f64::NEG_INFINITY,f64::max)))}
}
#[derive(Debug, PartialEq, Eq)]
enum NearParallel { Disjoint, Coplanar }
fn classify_near_parallel(a:&[f64],b:&[f64])->Result<NearParallel>{
    ensure!(!a.is_empty()&&!b.is_empty()&&a.iter().chain(b).all(|d|d.is_finite()),"empty or nonfinite plane witness");
    let separated=|x:&[f64]|x.iter().all(|&d|d>AG)||x.iter().all(|&d|d < -AG);
    if separated(a)||separated(b){return Ok(NearParallel::Disjoint)}
    ensure!(a.iter().chain(b).all(|d|d.abs()<=AG),"near-parallel planes have unresolved crossing");
    Ok(NearParallel::Coplanar)
}
struct MeshFace {ids:Vec<usize>,triangles:Vec<[usize;3]>}
fn nondegenerate_ears(p:&[Uv],work:&mut usize,control:&WalkerControl)->Result<Vec<u32>>{
    ensure!(p.len()<=MAX_RING,"ear clipping ring budget");
    simple_polygon(p)?;
    let sign=polygon_area(p).signum();
    ensure!(sign!=0.,"no polygon orientation");
    let mut ring=(0..p.len()).collect::<Vec<_>>();
    let mut indices=Vec::new();
    while ring.len()>3 {
        control.check()?;
        let mut found=None;
        for i in 0..ring.len() {
            // Count both station and diagonal/edge tests before they run.
            // Refusal is conservative even if a particular candidate exits early.
            *work=work.checked_add(2*ring.len()).context("ear clipping work overflow")?;
            ensure!(*work<=4_000_000,"constrained ear clipping work budget");
            let a=ring[(i+ring.len()-1)%ring.len()];let b=ring[i];let c=ring[(i+1)%ring.len()];
            if orient2(p[a],p[b],p[c])*sign<=2e-12{continue}
            let tri=[p[a],p[b],p[c]];
            if ring.iter().any(|&k|k!=a&&k!=b&&k!=c&&point_in_triangle(p[k],tri)){continue}
            // A diagonal cannot discard a collinear station or touch
            // a nonincident ring edge. Only original native indices emitted.
            if (0..ring.len()).any(|j|{
                let u=ring[j];let v=ring[(j+1)%ring.len()];
                u!=a&&u!=c&&v!=a&&v!=c&&!segment_contacts(p[a],p[c],p[u],p[v]).is_empty()
            }){continue}
            found=Some((i,[a,b,c]));break
        }
        let (i,tri)=found.context("no nondegenerate constrained ear")?;
        indices.extend(tri.map(|i|i as u32));ring.remove(i);
    }
    ensure!(orient2(p[ring[0]],p[ring[1]],p[ring[2]])*sign>2e-12,"degenerate final constrained ear");
    indices.extend(ring.into_iter().map(|i|i as u32));Ok(indices)
}
fn tri_mesh(c:&Carrier,t:&Topology,control:&WalkerControl)->Result<Vec<[u32;3]>>{
    let mut mesh=BTreeMap::<usize,MeshFace>::new();let mut ear_work=0usize;
    for (&fi,ring) in &t.rings{
        control.check()?;
        let plane=&c.faces[&fi].plane;
        let ids=ring.iter().map(|x|t.index[x]).collect::<Vec<_>>();
        ensure!(ids.iter().copied().collect::<BTreeSet<_>>().len()==ids.len(),"repeated vertex in source polygon");
        let uv=ids.iter().map(|&i|{let p=plane.uv(t.vertices[i])?;ensure!(plane.bounded_uv(p),"canonical corner outside saved envelope");Ok(p)}).collect::<Result<Vec<_>>>()?;
        let indices=nondegenerate_ears(&uv,&mut ear_work,control)?;
        ensure!(indices.len()==(ids.len()-2)*3,"triangulation omitted native boundary station");
        let mut triangles=Vec::new();let mut total=0.;
        let wanted=if plane.orient{1.}else{-1.};
        for i in indices.chunks_exact(3){
            let v=[i[0] as usize,i[1] as usize,i[2] as usize];
            ensure!(v.iter().all(|&j|j<ids.len()),"triangulation produced foreign vertex");
            let area=orient2(uv[v[0]],uv[v[1]],uv[v[2]])*0.5;ensure!(area.abs()>1e-12,"degenerate planar triangle");
            total+=area.abs();
            let mut tri=v.map(|j|ids[j]);let [a,b,c]=tri.map(|j|t.vertices[j]);
            let normal=dot(cross(sub(b,a),sub(c,a)),plane.normal)*wanted;
            ensure!(normal.abs()>1e-12,"degenerate native triangle");
            if normal<0.{tri.swap(1,2)}
            triangles.push(tri);
        }
        ensure!((total-polygon_area(&uv).abs()).abs()<=AREA_EPS,"triangle coverage differs from native polygon");
        // Boundary edges must be used once by this face, interior diagonals
        // twice with opposite direction. No hole/Steiner/new station.
        let mut inc=BTreeMap::<(usize,usize),usize>::new();
        for tri in &triangles{for i in 0..3 { *inc.entry((tri[i],tri[(i+1)%3])).or_default()+=1; }}
        let boundary=(0..ids.len()).map(|i|{
            let a=ids[i];let b=ids[(i+1)%ids.len()];(a.min(b),a.max(b))
        }).collect::<BTreeSet<_>>();
        let singles=inc.iter().filter(|&((a,b),_)|!inc.contains_key(&(*b,*a))).map(|(&(a,b),_)|(a.min(b),a.max(b))).collect::<BTreeSet<_>>();
        ensure!(inc.values().all(|&n|n==1)&&singles==boundary,"triangulation boundary topology");
        // Internal triangles are independently checked for overlap and for
        // contacts only at their exact shared triangulation stations/edges.
        for i in 0..triangles.len(){for j in i+1..triangles.len(){
            let a=triangles[i];let b=triangles[j];let shared=a.iter().filter(|x|b.contains(x)).copied().collect::<Vec<_>>();
            let pts=shared.iter().map(|&k|plane.uv(t.vertices[k])).collect::<Result<Vec<_>>>()?;
            let es=if pts.len()==2{vec![(pts[0],pts[1])]}else{Vec::new()};
            let aa=[plane.uv(t.vertices[a[0]])?,plane.uv(t.vertices[a[1]])?,plane.uv(t.vertices[a[2]])?];
            let bb=[plane.uv(t.vertices[b[0]])?,plane.uv(t.vertices[b[1]])?,plane.uv(t.vertices[b[2]])?];
            coplanar_check(aa,bb,&pts,&es)?;
        }}
        mesh.insert(fi,MeshFace{ids,triangles});
    }
    // Independent face-pair intersection checks over exact native triangle
    // partitions, rather than a blanket watertightness test. No snapping.
    let face_ids=mesh.keys().copied().collect::<Vec<_>>();let mut pairs=0usize;
    for (i,&fi) in face_ids.iter().enumerate(){for &fj in &face_ids[i+1..]{
        control.check()?;
        let p=&c.faces[&fi].plane;let q=&c.faces[&fj].plane;
        let a=&mesh[&fi];let b=&mesh[&fj];
        let shared=a.ids.iter().filter(|x|b.ids.contains(x)).copied().collect::<Vec<_>>();
        let ed=c.edges.iter().filter(|(_,e)|e.faces.contains(&fi)&&e.faces.contains(&fj))
            .map(|(&e,_)|(t.index[&(e,0)],t.index[&(e,1)])).collect::<Vec<_>>();
        let v=cross(p.normal,q.normal);let n=norm(v);
        if n<=1e-8 {
            let a_dist=a.ids.iter().map(|&k|q.residual(t.vertices[k])).collect::<Vec<_>>();
            let b_dist=b.ids.iter().map(|&k|p.residual(t.vertices[k])).collect::<Vec<_>>();
            if classify_near_parallel(&a_dist,&b_dist)?==NearParallel::Disjoint {
                ensure!(shared.is_empty()&&ed.is_empty(),"parallel source planes share impossible topology");continue
            }
            let pts=shared.iter().map(|&k|p.uv(t.vertices[k])).collect::<Result<Vec<_>>>()?;
            let es=ed.iter().map(|&(i,j)|Ok((p.uv(t.vertices[i])?,p.uv(t.vertices[j])?))).collect::<Result<Vec<_>>>()?;
            for x in &a.triangles{for y in &b.triangles{
                pairs+=1;ensure!(pairs<=4_000_000,"intersection budget");
                let xx=[p.uv(t.vertices[x[0]])?,p.uv(t.vertices[x[1]])?,p.uv(t.vertices[x[2]])?];
                let yy=[p.uv(t.vertices[y[0]])?,p.uv(t.vertices[y[1]])?,p.uv(t.vertices[y[2]])?];
                coplanar_check(xx,yy,&pts,&es)?;
            }}
        }else{
            let direction=scale(v,1./n);let origin=t.vertices[a.ids[0]];
            // Use scalar projection along the intersection direction.
            // Both triangles' common points lie on the same intersection
            // line, so no fitted origin or reference alignment is needed.
            let proj=|k:usize|dot(sub(t.vertices[k],origin),direction);
            let mut allowed=shared.iter().map(|&k|(proj(k)-AG,proj(k)+AG)).collect::<Vec<_>>();
            allowed.extend(ed.iter().map(|&(i,j)|{let a=proj(i);let b=proj(j);(a.min(b)-AG,a.max(b)+AG)}));
            for x in &a.triangles{for y in &b.triangles{
                pairs+=1;ensure!(pairs<=4_000_000,"intersection budget");
                if let (Some((a,b)),Some((c,d)))=(triangle_plane_interval(x.map(|k|t.vertices[k]),q,origin,direction),
                    triangle_plane_interval(y.map(|k|t.vertices[k]),p,origin,direction)){
                    let lo=a.max(c);let hi=b.min(d);
                    if hi>=lo {ensure!(allowed.iter().any(|&(l,h)|l<=lo&&hi<=h),"unexpected noncoplanar source face intersection");}
                }
            }}
        }
    }}
    let triangles=mesh.values().flat_map(|f|f.triangles.iter().copied()).collect::<Vec<_>>();
    let mut inc=BTreeMap::<(usize,usize),usize>::new();
    let mut links=BTreeMap::<usize,BTreeMap<usize,Vec<usize>>>::new();
    for tri in &triangles {for i in 0..3 {
        let a=tri[i];let b=tri[(i+1)%3];let d=tri[(i+2)%3];
        *inc.entry((a,b)).or_default()+=1;
        let link=links.entry(a).or_default();link.entry(b).or_default().push(d);link.entry(d).or_default().push(b);
    }}
    ensure!(inc.iter().all(|(&(a,b),&n)|n==1&&inc.get(&(b,a))==Some(&1)),"shell not closed/opposite oriented");
    ensure!(t.vertices.len()+triangles.len()==inc.len()/2+2,"triangle shell Euler");
    ensure!(links.len()==t.vertices.len(),"unused source corner");
    for link in links.values(){
        ensure!(link.values().all(|v|v.len()==2&&v[0]!=v[1]),"nonmanifold vertex link");
        let mut seen=BTreeSet::new();let mut todo=vec![*link.keys().next().context("empty link")?];
        while let Some(i)=todo.pop(){if seen.insert(i){todo.extend(&link[&i]);}}
        ensure!(seen.len()==link.len(),"disconnected vertex link");
    }
    // Connected shell via each face's explicit edge adjacency.
    let mut seen=BTreeSet::new();let mut todo=vec![face_ids[0]];
    while let Some(i)=todo.pop(){if seen.insert(i){for e in &c.faces[&i].ring{todo.extend(c.edges[e].faces);}}}
    ensure!(seen.len()==face_ids.len(),"disconnected source shell");
    let origin=t.vertices[0];
    let vol: f64=triangles.iter().map(|tri|{
        let [a,b,c]=tri.map(|k|sub(t.vertices[k],origin));dot(a,cross(b,c))/6.
    }).sum();
    ensure!(vol.is_finite()&&vol>1e-12,"nonpositive native oriented shell volume");
    triangles.into_iter().map(|tri|Ok([u32::try_from(tri[0])?,u32::try_from(tri[1])?,u32::try_from(tri[2])?])).collect()
}
/// Feature-only entry point: consumes exactly the caller-digested immutable
/// source bytes, binds every recovered station to a source-owned native record,
/// and returns the sole parsed handle used by the eventual review renderer.
pub(crate) fn read_verified(bytes:Vec<u8>,expected_sha256:&str,owner:u32,mut limits:OpenLimits,
    control:&WalkerControl)->Result<VerifiedPlanarTerrain>{
    control.check()?;
    ensure!(owner>0&&!bytes.is_empty()&&bytes.len()<=MAX_FILE&&bytes.len() as u64<=limits.max_file_bytes,"planar review input budget or owner");
    ensure!(expected_sha256.len()==64&&expected_sha256.as_bytes().iter().all(|&x|x.is_ascii_digit()||matches!(x,b'a'..=b'f')),
        "expected lowercase source sha256");
    let digest=sha(&bytes);ensure!(digest==expected_sha256,"planar review source digest mismatch");
    ensure!(!std::env::vars_os().any(|(k,_)|k.to_string_lossy().starts_with("RVT_")),"ambient review flags");
    limits.max_file_bytes=limits.max_file_bytes.min(MAX_FILE as u64);
    limits.max_stream_bytes=limits.max_stream_bytes.min(128*1024*1024);
    limits.inflate_limits.max_output_bytes=limits.inflate_limits.max_output_bytes.min(128*1024*1024);
    let mut file=RevitFile::open_bytes_with_limits(bytes,limits)?;
    control.check()?;
    let release=file.basic_file_info()?.version;ensure!(release==2024&&file.layout_release()?==release,"unqualified planar terrain layout");
    // Only 2024 has the measured complete source authority in this lane.
    // A same-shaped record in other layouts is not an independent witness.
    let phase=file.phase_filter();control.check()?;
    let chosen=phase.export_phase().context("export phase absent")?;
    ensure!(file.export_phase().is_none()&&phase.order.last()==Some(&chosen)&&phase.read_error.is_none()
        &&!phase.terrain_census_incomplete&&!phase.excluded.contains_key(&u64::from(owner)),
        "current phase/source census unproven");
    ensure!(phase.phased.iter().filter(|&&(i,t,d)|i==u64::from(owner)&&t==chosen&&d==-1).count()==1
        &&phase.phased.iter().filter(|&&(i,_,_)|i==u64::from(owner)).count()==1,
        "selected terrain's phase is not uniquely current");
    control.check()?;
    let design=crate::research::partition_design_options::compute_design_options(&mut file)?;
    ensure!(design.unresolved_sets.is_empty(),"unproven local design option scope");
    let registry_bytes=read_single(&mut file,"Formats/Latest")?;
    ensure!(!registry_bytes.is_empty()&&registry_bytes.len()<=8*1024*1024,"source registry byte budget");
    let reg=parse(&registry_bytes)?;
    ensure!(reg.consumed_bytes==registry_bytes.len()&&reg.source_sha256==sha(&registry_bytes),"schema source not exact");
    let registry_sha256=reg.source_sha256.clone();
    let mut roots=records(&mut file,&[owner],102,release,&registry_sha256,control)?;
    let r=roots.remove(&owner).context("owner not present")?;
    let owner_w=witness(&r,owner,102,"Toposolid")?;
    let mut raw=Raw::new(&r,&reg,control)?;
    let root=raw.f(0)?;scope(root,owner,chosen)?;
    raw.span(0,"m_id")?; // exact re-read of the selected root record's fields
    ensure!(id(&root["m_TypeId"])==Some(-1)&&id(&root["m_asIsTopoId"])==Some(-1),"unsupported Toposolid role");
    let host=positive_id(&root["m_hostTopoId"])?;ensure!(host!=owner,"self-hosted terrain");
    let helper=raw.only("ToposolidExtrusionHelper")?;
    let sk=positive_id(&raw.f(helper)?["m_sketchId"])?;
    ensure!(sk!=owner&&sk!=host,"duplicate native linked authority");
    let linked=records(&mut file,&[host,sk],102,release,&registry_sha256,control)?;
    let h=linked.get(&host).context("terrain host absent")?;
    let s=linked.get(&sk).context("authored sketch absent")?;
    let host_w=witness(h,host,102,"Toposolid")?;let sketch_w=witness(s,sk,102,"VarSketch")?;
    let mut hr=Raw::new(h,&reg,control)?;let host_root=hr.f(0)?;scope(host_root,host,chosen)?;
    hr.span(0,"m_id")?;
    ensure!(id(&host_root["m_hostTopoId"])==Some(-1)&&id(&host_root["m_asIsTopoId"])==Some(-1)
        &&positive_id(&host_root["m_TypeId"])?!=host&&!phase.excluded.contains_key(&u64::from(host))
        &&phase.phased.iter().filter(|&&(i,t,d)|i==u64::from(host)&&t==chosen&&d==-1).count()==1
        &&phase.phased.iter().filter(|&&(i,_,_)|i==u64::from(host)).count()==1,"unqualified placed source host");
    // Native document identity rows are corroborative: a conflicting
    // positive owner is forbidden; the reciprocal sketch user relation and
    // child host link are read from the exact source graphs, not inferred.
    ensure!(r.identity.owning_element_id==i64::from(host)&&h.identity.owning_element_id==-1,"unproved reciprocal child/host identity row");
    ensure!(s.identity.owning_element_id==i64::from(owner),"unproved reciprocal sketch/owner identity row");
    let mut sr=Raw::new(s,&reg,control)?;sr.span(0,"m_id")?;
    let auth=authority(&mut raw,&mut sr,owner,sk)?;
    let source_guid=r.derived_default_ifc_guid.clone().context("missing selected source IFC identity")?;
    let host_guid=h.derived_default_ifc_guid.as_ref().context("missing host source identity")?;
    let sketch_guid=s.derived_default_ifc_guid.as_ref().context("missing sketch source identity")?;
    ensure!(r.derived_identifier_diagnostic.is_none()&&h.derived_identifier_diagnostic.is_none()&&s.derived_identifier_diagnostic.is_none()
        &&[&source_guid,host_guid,sketch_guid].iter().all(|v|expand_ifc_guid(v).is_some())
        &&source_guid.as_str()!=host_guid.as_str()&&source_guid.as_str()!=sketch_guid.as_str()&&host_guid!=sketch_guid,"ambiguous source occurrence/sketch/host identity");
    let mut graphics=records(&mut file,&[owner],103,release,&registry_sha256,control)?;
    let gr=graphics.remove(&owner).context("saved graphics source absent")?;
    let graphics_w=witness(&gr,owner,103,"GElement")?;
    ensure!(gr.derived_identifier_diagnostic.is_none()&&gr.derived_default_ifc_guid.as_ref()==Some(&source_guid)
        &&gr.identity.unique_id==r.identity.unique_id&&gr.identity.owning_element_id==i64::from(host),"graphics occurrence identity conflict");
    let mut gg=Raw::new(&gr,&reg,control)?;
    let c=carrier(&mut gg,owner,&auth)?;
    let t=topology(&c,&auth,control)?;
    let triangles=tri_mesh(&c,&t,control)?;
    control.check()?;ensure!(file.unread_streams().is_empty(),"unread source streams");
    Ok(VerifiedPlanarTerrain{file,proof:PlanarTerrainProof{owner,source_guid,source_sha256:digest,registry_sha256,release,phase:chosen,
        vertices_feet:t.vertices,triangles,record_witnesses:vec![owner_w,sketch_w,host_w,graphics_w],
        face_count:c.faces.len(),edge_count:c.edges.len(),corrected_corner_count:t.corrected,_verified:()}})
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn authored_corner_needs_two_distinct_line_endpoints() {
        let p=[0.,0.,0.];
        let mut a=Authority{sketch:vec![[p,[0.5,0.,0.],[1.,0.,0.]],[[0.,1.,0.],[0.,0.5,0.],p]],edges:BTreeMap::new(),faces:BTreeMap::new()};
        assert!(a.authored_corner(p));
        assert!(!a.authored_corner([0.5,0.,0.]));
        a.sketch.push([p,[0.5,0.5,0.],[1.,1.,0.]]);
        assert!(!a.authored_corner(p));
    }
    #[test]
    fn face_pair_rejects_unowned_contact_and_area_overlap() {
        let a=[[0.,0.],[1.,0.],[0.,1.]];
        let b=[[1.,0.],[1.,1.],[0.,1.]];
        let shared=[([1.,0.],[0.,1.])];
        assert!(coplanar_check(a,b,&[],&shared).is_ok());
        assert!(coplanar_check(a,b,&[],&[]).is_err());
        assert!(coplanar_check(a,a,&[],&shared).is_err());
    }
    #[test]
    fn thin_tilted_crossing_is_not_misclassified_as_disjoint() {
        // The first endpoint is beyond the agreement on both faces, while
        // the far endpoint crosses the other plane; checking only the first
        // endpoint would silently skip this intersection.
        assert!(classify_near_parallel(&[2.*AG,-2.*AG],&[-2.*AG,2.*AG]).is_err());
        assert_eq!(classify_near_parallel(&[2.*AG,3.*AG],&[-2.*AG,-3.*AG]).unwrap(),NearParallel::Disjoint);
        assert_eq!(classify_near_parallel(&[0.,AG/2.],&[0.,-AG/2.]).unwrap(),NearParallel::Coplanar);
    }
    #[test]
    fn invalid_profile_loop_refuses_crossing() {
        assert!(simple_polygon(&[[0.,0.],[1.,1.],[0.,1.],[1.,0.]]).is_err());
    }
    #[test]
    fn schema_history_rows_are_unique_and_have_exact_arity() {
        let face=Fv::from_value(&serde_json::json!([{"m_id":1,"m_faceHist":{"m_keys":[1,2,3]}}]));
        assert!(history::<3>(&face,"m_faceHist").is_ok());
        assert!(history::<4>(&face,"m_faceHist").is_err());
        let duplicate=Fv::from_value(&serde_json::json!([
            {"m_id":2,"m_edgeHist":{"m_keys":[1,2,3,4]}},
            {"m_id":2,"m_edgeHist":{"m_keys":[1,2,9,4]}}]));
        assert!(history::<4>(&duplicate,"m_edgeHist").is_err());
    }
    #[test]
    fn raw_pointer_provenance_refuses_wrong_token_span_tag_and_duplicate_edge() {
        use crate::research::native_parameters::{GraphObject,GraphEdge};
        let p=Fv::from_value(&serde_json::json!({"offset":0,"pointer_token":2,"class_tag":20}));
        let edge=GraphEdge{source_object_index:0,pointer_offset:0,pointer_token:2,target_object_index:1,target_class_tag:20};
        let objects=vec![
            GraphObject{class_tag:19,class_name:"Owner".into(),token:1,start:0,fields_end:6,fields:Fv::Null},
            GraphObject{class_tag:20,class_name:"Target".into(),token:2,start:6,fields_end:6,fields:Fv::Null}];
        let g=ObjectGraph{consumed_bytes:6,objects:objects.clone(),edges:vec![edge.clone()],lookup:Default::default()};
        let body=[2,0,0,0,20,0];
        assert_eq!(exact_pointer(&g,&body,(0,6),0,&p).unwrap(),Some(1));
        assert!(exact_pointer(&g,&body,(1,6),0,&p).is_err());
        assert!(exact_pointer(&g,&[3,0,0,0,20,0],(0,6),0,&p).is_err());
        assert!(exact_pointer(&g,&[2,0,0,0,21,0],(0,6),0,&p).is_err());
        let duplicate=ObjectGraph{consumed_bytes:6,objects,edges:vec![edge.clone(),edge],lookup:Default::default()};
        assert!(exact_pointer(&duplicate,&body,(0,6),0,&p).is_err());
    }
    #[test]
    fn selected_visibility_requires_one_direct_own_untransformed_carrier() {
        use crate::research::native_graphics_traversal::{GraphicsSelection,SelectedGraphics};
        let sel=SelectedGraphics{object_index:7,source_owner_id:None,world_transform:[[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,0.],[0.,0.,0.,1.]],
            path:vec![0,7],hidden:false,filtered:false,rendered_asset_mesh:false};
        let make=|s:SelectedGraphics|GraphicsSelection{selected:vec![s],..Default::default()};
        assert!(visible_direct_carrier(&make(sel.clone()),7).is_ok());
        for change in 0..5{
            let mut invalid=sel.clone();match change{0=>invalid.hidden=true,1=>invalid.filtered=true,2=>invalid.source_owner_id=Some(5),
                3=>invalid.path.push(1),_=>invalid.world_transform[0][3]=1.}
            assert!(visible_direct_carrier(&make(invalid),7).is_err());
        }
        let mut two=make(sel.clone());two.selected.push(sel);
        assert!(visible_direct_carrier(&two,7).is_err());
    }
    #[test]
    fn reciprocal_sketch_scope_rejects_foreign_document_view_design_phase() {
        let v=serde_json::json!({"m_id":{"m_id":{"m_id64":2}},"m_userId":{"m_id":{"m_id64":1}},
            "m_unplacedOwnerId":{"m_id":{"m_id64":-1}},"m_famId":{"m_id":{"m_id64":-1}},"m_ownerDBViewId":{"m_id":{"m_id64":-1}},
            "m_createdPhaseId":{"m_id":{"m_id64":-1}},"m_demolishedPhaseId":{"m_id":{"m_id64":-1}},
            "m_designOptionId":{"m_id":{"m_id64":-4}},"m_docAccess":{"m_pDoc":{"pointer_token":1,"class_tag":null}},
            "m_dummy":false,"m_moribund":false});
        assert!(sketch_scope(&Fv::from_value(&v),1,2,-4).is_ok());
        assert!(sketch_scope(&Fv::from_value(&v),3,2,-4).is_err());
        for key in ["m_ownerDBViewId","m_createdPhaseId","m_demolishedPhaseId","m_designOptionId"] {
            let mut bad=v.clone();bad[key]["m_id"]["m_id64"]=serde_json::json!(5);
            assert!(sketch_scope(&Fv::from_value(&bad),1,2,-4).is_err());
        }
        let mut bad=v;bad["m_docAccess"]["m_pDoc"]["pointer_token"]=serde_json::json!(7);
        assert!(sketch_scope(&Fv::from_value(&bad),1,2,-4).is_err());
    }
    fn test_plane(n:Xyz)->Plane {
        let (x,y)=if n[0]!=0.{([0.,1.,0.],[0.,0.,1.])}else if n[1]!=0.{([0.,0.,1.],[1.,0.,0.])}
            else{([1.,0.,0.],[0.,1.,0.])};
        Plane{origin:[0.;3],x,y,normal:n,d:0.,orient:true,surface:[[-10.;2],[10.;2]],envelope:[[-10.;2],[10.;2]]}
    }
    #[test]
    fn corner_exception_needs_two_reciprocal_coordinates_and_three_planes() {
        let p=[0.;3];let a=[0.,1.,0.];let b=[1.,0.,0.];let alt=[0.1,0.,0.];
        let faces=BTreeMap::from([(0,Face{plane:test_plane([0.,0.,1.]),ring:vec![0,1]}),
            (1,Face{plane:test_plane([1.,0.,0.]),ring:vec![0]}),(2,Face{plane:test_plane([0.,1.,0.]),ring:vec![1]})]);
        let mut c=Carrier{faces,edges:BTreeMap::from([(0,Edge{faces:[0,1],ends:[[p,p],[a,a]],tag:1}),
            (1,Edge{faces:[0,2],ends:[[alt,alt],[b,b]],tag:2})])};
        let mut auth=Authority{sketch:vec![[p,[0.,0.5,0.],a],[p,[0.5,0.,0.],b]],edges:BTreeMap::new(),faces:BTreeMap::new()};
        assert!(allowed(&c,&auth,0,1,0).unwrap().witnessed);
        auth.sketch.push([p,[0.5,0.5,0.],[1.,1.,0.]]);
        assert!(allowed(&c,&auth,0,1,0).is_err());
        auth.sketch.pop();
        c.edges.get_mut(&0).unwrap().ends[0][1]=[0.,2.*WI,0.];
        assert!(allowed(&c,&auth,0,1,0).is_err());
        c.edges.get_mut(&0).unwrap().ends[0][1]=p;
        c.faces.get_mut(&2).unwrap().plane=test_plane([1.,0.,0.]);
        assert!(allowed(&c,&auth,0,1,0).is_err());
    }
    #[test]
    fn constrained_ears_keep_collinear_and_concave_indices_and_refuse_invalid_rings() {
        let ctl=WalkerControl::default();let mut work=0;
        for polygon in [vec![[0.,0.],[0.5,0.],[1.,0.],[1.,1.],[0.,1.]],
            vec![[0.,0.],[3.,0.],[3.,3.],[1.5,1.5],[0.,3.]]] {
            let t=nondegenerate_ears(&polygon,&mut work,&ctl).unwrap();
            assert_eq!(t.len(),(polygon.len()-2)*3);
            assert_eq!(t.iter().copied().collect::<BTreeSet<_>>(),(0..polygon.len() as u32).collect::<BTreeSet<_>>());
            assert!(t.chunks_exact(3).all(|x|orient2(polygon[x[0] as usize],polygon[x[1] as usize],polygon[x[2] as usize]).abs()>2e-12));
        }
        for polygon in [vec![[0.,0.],[1.,1.],[0.,1.],[1.,0.]],vec![[0.,0.],[1.,0.],[2.,0.]],
            vec![[0.,0.],[1.3e-6,0.],[1.3e-6,1.3e-6],[0.,1.3e-6]]] {
            assert!(nondegenerate_ears(&polygon,&mut work,&ctl).is_err());
        }
        let square=[[0.,0.],[1.,0.],[1.,1.],[0.,1.]];
        let mut exhausted=4_000_000;
        assert!(nondegenerate_ears(&square,&mut exhausted,&ctl).is_err());
    }
    #[test]
    fn input_digest_and_empty_refuse_before_parse() {
        let mut bytes=vec![0u8;512];bytes[0]=1;
        assert!(read_verified(bytes,&"0".repeat(64),1,OpenLimits::default(),&WalkerControl::default()).is_err());
        assert!(read_verified(Vec::new(),&"0".repeat(64),1,OpenLimits::default(),&WalkerControl::default()).is_err());
    }
}
