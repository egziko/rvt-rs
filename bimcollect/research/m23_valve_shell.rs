//! Research-only exact-source carrier prototype. No writer or default export.
use anyhow::{Context, Result, ensure};
use rvt::research::graph_value::Fv;
use rvt::research::native_document::Record;
use rvt::research::native_parameters::{GraphLimits, ObjectGraph, Spans, decode_object_fields_spanning};
use rvt::research::schema_registry::Registry;
use rvt::research::native_saved_mesh::FaceMesh;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap,BTreeSet};
use std::sync::atomic::{AtomicUsize,Ordering};
static RAW_OWNING:AtomicUsize=AtomicUsize::new(0);
static RAW_EXTERNAL:AtomicUsize=AtomicUsize::new(0);
static RAW_NULL:AtomicUsize=AtomicUsize::new(0);

fn resolve(
    _owner:u64, body:&[u8], reg:&Registry, g:&ObjectGraph, source:usize, name:&str,
    item:Option<usize>, expected:&[&str],
) -> Result<Option<usize>> {
    let o=g.objects.get(source).context("source outside graph")?;
    let mut current=o.class_tag;
    let mut declarations=Vec::new();
    for _ in 0..128 {
        let c=reg.class(current).context("source class outside registry")?;
        for f in &c.fields {
            if f.name==name && f.uninterpreted_flags & 2 == 0 {
                declarations.push((c,f));
            }
        }
        current=c.parent_reference.tag;
        if current<12 { break; }
    }
    ensure!(declarations.len()==1,"ambiguous exact field {}.{name}",o.class_name);
    let (decl,desc)=declarations[0];
    ensure!(desc.base==14 && matches!(desc.modifier,1..=3|0x11..=0x13|0x51..=0x53),
        "not a measured pointer descriptor {}.{name}: {:#x}",decl.name,desc.raw_descriptor);
    let re=decode_object_fields_spanning(body,reg,o.start,o.class_tag,
        &GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(decl.tag))?;
    ensure!(re.start==o.start && re.end==o.fields_end && re.fields[name]==o.fields[name],
        "independent source object field reread disagreement");
    let spans:Vec<_>=re.field_spans.iter().filter(|s|s.class_tag==decl.tag && s.name==name).collect();
    ensure!(spans.len()==1,"missing/ambiguous exact source field span");
    let span=spans[0];
    ensure!(span.start>=o.start && span.end<=o.fields_end && span.end<=body.len(),"field span outside bounded object");
    let (p,seq_start,seq_count)=match item {
        None => {
            ensure!(desc.modifier<16,"array pointer read as scalar");
            (&o.fields[name],span.start,1)
        }
        Some(i) => {
            let arr=o.fields[name].as_array().context("pointer array absent")?;
            let start=if desc.modifier>=0x50 {
                let count=u32::from_le_bytes(body.get(span.start..span.start+4).context("vector count span")?.try_into()?);
                ensure!(count as usize==arr.len(),"vector count mismatch");
                span.start+4
            } else {
                ensure!(desc.array_count.map(|x|x as usize)==Some(arr.len()),"array schema count mismatch");
                span.start
            };
            (arr.get(i).context("array pointer index")?,start,arr.len())
        }
    };
    let off=p["offset"].as_u64().context("pointer offset missing")? as usize;
    let token=p["pointer_token"].as_u64().context("pointer token missing")? as u32;
    let tag=p["class_tag"].as_u64();
    let external=(desc.modifier&0xf)==3;
    let edges:Vec<_>=g.edges.iter().filter(|e|e.source_object_index==source && e.pointer_offset==off).collect();
    let width=if external||token==0 {4} else {6};
    ensure!(off>=seq_start && off+width<=span.end,"pointer outside exact span");
    ensure!(u32::from_le_bytes(body[off..off+4].try_into()?)==token,"raw pointer token mismatch");
    // Prove all member offsets and lengths; no byte-name or token scan.
    let vals:Vec<&Fv>=if item.is_some() {o.fields[name].as_array().unwrap().iter().collect()} else {vec![&o.fields[name]]};
    ensure!(vals.len()==seq_count,"pointer count mismatch");
    let mut cursor=seq_start;
    for v in vals {
        let t=v["pointer_token"].as_u64().context("member token missing")?;
        ensure!(v["offset"].as_u64()==Some(cursor as u64),"pointer is not at exact sequential field member offset");
        cursor+=if external||t==0 {4} else {6};
    }
    ensure!(cursor==span.end,"pointer span length mismatch");
    let (target,proof)=if token==0 {
        ensure!(edges.is_empty() && tag.is_none(),"null relation has target");
        (None,"null")
    } else if external {
        // Native schema says this member is a 4-byte external/backreference token.
        // Resolve only a unique named object token within this complete bounded owner.
        ensure!(edges.is_empty() && tag.is_none() && token!=u32::MAX,"invalid external pointer encoding");
        let matches:Vec<_>=g.objects.iter().enumerate().filter(|(_,o)|o.token==token).map(|(i,_)|i).collect();
        ensure!(matches.len()==1,"external token is not uniquely current in same owner");
        (Some(matches[0]),"schema_external_same_owner_unique_token")
    } else {
        ensure!(edges.len()==1,"missing or ambiguous owning pointer GraphEdge");
        let e=edges[0];
        let t=tag.context("class tag absent on owning pointer")?;
        ensure!(u64::from(u16::from_le_bytes(body[off+4..off+6].try_into()?))==t,
            "raw pointer class mismatch");
        ensure!(e.pointer_token==token && u64::from(e.target_class_tag)==t &&
            g.objects.get(e.target_object_index).is_some_and(|x|x.class_tag==e.target_class_tag && x.token==token),
            "owning pointer edge token/class mismatch");
        (Some(e.target_object_index),"schema_owning_exact_graph_edge")
    };
    if let Some(i)=target {
        let t=&g.objects[i];
        ensure!(expected.contains(&t.class_name.as_str()),"unexpected target class {} from {}.{name}",t.class_name,o.class_name);
    }
    match proof {
        "null"=>{RAW_NULL.fetch_add(1,Ordering::Relaxed);},
        "schema_external_same_owner_unique_token"=>{RAW_EXTERNAL.fetch_add(1,Ordering::Relaxed);},
        "schema_owning_exact_graph_edge"=>{RAW_OWNING.fetch_add(1,Ordering::Relaxed);},
        _=>unreachable!()
    }
    Ok(target)
}

const LOOPS:&[&str]=&["EdgeLoop","EdgeLoopWithChainEnvelopes"];
const NEXT:&[&str]=&["Edge","EdgeLoop","EdgeLoopWithChainEnvelopes"];
fn checked_owner(r:&Record)->Result<(&[u8],&ObjectGraph)>{
    ensure!(r.channel==103 && r.status=="complete_bounded_graph" && r.diagnostic.is_none(),"owner not exact current graph");
    let body=r.body.as_ref().context("missing current raw bytes")?;
    let g=r.graph.as_ref().context("missing graph")?;
    ensure!(g.consumed_bytes==body.len()&&body.len()==r.source.body_bytes,"bounded graph consumption mismatch");
    let hash:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();
    ensure!(hash==r.source.body_sha256,"owner digest mismatch");
    Ok((body,g))
}
fn verify_fields(body:&[u8],reg:&Registry,g:&ObjectGraph,i:usize,names:&[&str])->Result<usize>{
    let o=&g.objects[i];
    let mut n=0;
    for name in names{
        let mut current=o.class_tag;
        let mut classes=Vec::new();
        for _ in 0..128{
            let c=reg.class(current).context("class absent")?;
            if c.fields.iter().any(|f|f.name==*name&&f.uninterpreted_flags&2==0){classes.push(c.tag);}
            current=c.parent_reference.tag;
            if current<12{break;}
        }
        ensure!(classes.len()==1,"ambiguous field {}.{name}",o.class_name);
        let tag=classes[0];
        let re=decode_object_fields_spanning(body,reg,o.start,o.class_tag,
            &GraphLimits{max_values:8_000_000,max_objects:8_000_000,max_depth:128},Spans::Class(tag))?;
        ensure!(re.start==o.start&&re.end==o.fields_end&&re.fields[*name]==o.fields[*name],"raw field reread differs");
        let sp:Vec<_>=re.field_spans.iter().filter(|s|s.class_tag==tag&&s.name==*name).collect();
        ensure!(sp.len()==1&&sp[0].start>=o.start&&sp[0].end<=o.fields_end&&sp[0].end<=body.len(),"field span invalid");
        n+=1;
    }
    Ok(n)
}
const SOURCE_SHA:&str="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba";
const PINS:[(u64,&str);2]=[(5918188,"cacaade7b9366dbbb1526f8b660c9574f06900726dfab4d9ea5130104ed91b63"),(5982769,"a548e02e02043b28a9816fe49ea5ace2b450b9beaf2f3879e34b814a7c730d5e")];
const EPS:f64=1e-10;
const AE:f64=1e-12;
const SAG:f64=0.0005;
const PI:f64=std::f64::consts::PI;
const TAU:f64=std::f64::consts::TAU;
type P=[f64;3];
type UV=[f64;2];
fn vecn<const N:usize>(f:&Fv)->Result<[f64;N]>{
 let a=f.as_array().context("point")?;ensure!(a.len()==N,"point dimension");
 let mut out=[0.;N];for i in 0..N{out[i]=a[i].as_f64().context("coordinate")?;}
 ensure!(out.iter().all(|x|x.is_finite()),"nonfinite point");Ok(out)
}
fn add(a:P,b:P)->P{std::array::from_fn(|i|a[i]+b[i])}
fn sub(a:P,b:P)->P{std::array::from_fn(|i|a[i]-b[i])}
fn mul(a:P,v:f64)->P{a.map(|a|a*v)}
fn dot(a:P,b:P)->f64{(0..3).map(|i|a[i]*b[i]).sum()}
fn cross(a:P,b:P)->P{[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
fn norm(a:P)->f64{dot(a,a).sqrt()}
fn unit(a:P)->Result<P>{let n=norm(a);ensure!(n>0.&&n.is_finite(),"invalid normal");Ok(mul(a,1./n))}
fn dist(a:P,b:P)->f64{norm(sub(a,b))}
fn radius(p:P,c:[f64;2])->f64{(p[0]-c[0]).hypot(p[1]-c[1])}
fn ang(p:P,c:[f64;2])->f64{(p[1]-c[1]).atan2(p[0]-c[0]).rem_euclid(TAU)}
fn ad(a:f64,b:f64)->f64{((a-b+PI).rem_euclid(TAU)-PI).abs()}
#[derive(Clone,Debug)]
struct Surface{origin:P,x:P,y:P,z:Option<P>,half:f64,bounds:[UV;2]}
impl Surface{
 fn eval(&self,[u,v]:UV)->P{
  if let Some(z)=self.z{add(self.origin,mul(add(mul(z,self.half.cos()),mul(add(mul(self.x,u.cos()),mul(self.y,u.sin())),self.half.sin())),v))}
  else{add(self.origin,add(mul(self.x,u),mul(self.y,v)))}
 }
 fn normal(&self,p:P,positive:bool)->Result<P>{
  let n=if let Some(z)=self.z{
   let q=sub(p,self.origin);let rad=unit(sub(q,mul(z,dot(q,z))))?;
   let a=dot(rad,self.y).atan2(dot(rad,self.x));
   cross(add(mul(self.x,-a.sin()),mul(self.y,a.cos())),add(mul(z,self.half.cos()),mul(rad,self.half.sin())))
  }else{cross(self.x,self.y)};
  unit(mul(n,if positive{1.}else{-1.}))
 }
}
#[derive(Clone,Debug)]
struct Edge{id:usize,faces:[usize;2],side:usize,uv:Vec<UV>,p:Vec<P>}
#[derive(Clone,Debug)]
struct Face{id:usize,tag:i64,positive:bool,s:Surface,loops:Vec<Vec<Edge>>}
fn read_face(owner:u64,body:&[u8],reg:&Registry,g:&ObjectGraph,fi:usize)->Result<Face>{
 let f=&g.objects[fi];ensure!(f.class_name=="Face","face class");
 verify_fields(body,reg,g,fi,&["m_faceFlags_v9","m_faceRegions","m_GInfo","m_renderStyleId"])?;
 ensure!(f.fields["m_faceRegions"].as_array().is_some_and(|a|a.is_empty()),"native regions");
 ensure!(f.fields["m_renderStyleId"].pointer("/m_id/m_id64").and_then(Fv::as_i64)==Some(-1),"native style not unassigned");
 let flags=f.fields["m_faceFlags_v9"].as_u64().context("flags")?;ensure!(matches!(flags,4|6),"flags scope");
 let si=resolve(owner,body,reg,g,fi,"m_pSurf",None,&["Plane","ConeSurf"])?.context("null surface")?;
 let s=&g.objects[si];let p=&s.fields;let x=vecn(&p["m_xVec"])?;let y=vecn(&p["m_yVec"])?;
 let so=p["m_orientFlag"].as_bool().context("orient")?;
 let surface=if s.class_name=="Plane"{
  verify_fields(body,reg,g,si,&["m_origin","m_xVec","m_yVec","m_orientFlag"])?;
  ensure!(x[2].abs()<=EPS&&y[2].abs()<=EPS,"plane not horizontal");
  Surface{origin:vecn(&p["m_origin"])?,x,y,z:None,half:0.,bounds:[[0.;2];2]}
 }else{
  verify_fields(body,reg,g,si,&["m_Envelope","m_center","m_xVec","m_yVec","m_zVec","m_halfAngle","m_orientFlag"])?;
  let z=vecn(&p["m_zVec"])?;ensure!(dist(z,[0.,0.,-1.])<=EPS,"cone not vertical");
  let half=p["m_halfAngle"].as_f64().context("half angle")?;ensure!(0.<half&&half<PI/2.,"half angle");
  let [a,b]=p["m_Envelope"]["m_corners"].as_array().context("bounds")? else{anyhow::bail!("bounds")};
  Surface{origin:vecn(&p["m_center"])?,x,y,z:Some(z),half,bounds:[vecn(a)?,vecn(b)?]}
 };
 let mut axes=vec![x,y];if let Some(z)=surface.z{axes.push(z);}
 for (i,&a) in axes.iter().enumerate(){for (j,&b) in axes.iter().enumerate(){ensure!((dot(a,b)-if i==j{1.}else{0.}).abs()<=EPS,"nonorthonormal axes");}}
 let mut cur_loop=resolve(owner,body,reg,g,fi,"m_pFirstLoop",None,LOOPS)?;
 let mut loops=Vec::new();let mut seen=BTreeSet::new();let mut visited=BTreeSet::new();
 while let Some(li)=cur_loop{
  ensure!(seen.insert(li)&&seen.len()<=2,"loop cycle/budget");
  let lp=&g.objects[li];ensure!(lp.fields["m_open"].as_bool()==Some(false),"open loop");
  ensure!(resolve(owner,body,reg,g,li,"m_pFace",None,&["Face"])?==Some(fi),"loop owner");
  cur_loop=resolve(owner,body,reg,g,li,"m_nextLoop",None,LOOPS)?;
  let mut cur=resolve(owner,body,reg,g,li,"m_next",None,&["Edge"])?.context("empty loop")?;let mut es=Vec::new();
  while cur!=li{
   ensure!(visited.insert(cur)&&visited.len()<=8,"edge revisit/budget");
   let a=resolve(owner,body,reg,g,cur,"m_pFace",Some(0),&["Face"])?.context("unpaired edge")?;
   let b=resolve(owner,body,reg,g,cur,"m_pFace",Some(1),&["Face"])?.context("unpaired edge")?;
   ensure!((a==fi)!=(b==fi),"ambiguous face-side");
   let side=usize::from(b==fi);let next=resolve(owner,body,reg,g,cur,"m_next",Some(side),NEXT)?.context("null successor")?;
   verify_fields(body,reg,g,cur,&["m_firstAndLastEdgePnts","m_interiorEdgePnts"])?;
   let ef=&g.objects[cur].fields;
   let [first,last]=ef["m_firstAndLastEdgePnts"].as_array().context("endpoints")? else{anyhow::bail!("endpoints")};
   let interior=ef["m_interiorEdgePnts"].as_array().context("interior")?;ensure!(interior.len()<=64,"station budget");
   let uv:Vec<UV>=std::iter::once(first).chain(interior.iter()).chain(std::iter::once(last)).map(|v|vecn(&v["uv"][side])).collect::<Result<_>>()?;
   let points:Vec<P>=uv.iter().map(|&v|surface.eval(v)).collect();ensure!(points.iter().flatten().all(|v|v.is_finite()),"nonfinite source");
   es.push(Edge{id:cur,faces:[a,b],side,uv,p:points});cur=next;
  }
  ensure!(!es.is_empty(),"empty loop");loops.push(es);
 }
 Ok(Face{id:fi,tag:f.fields["m_GInfo"]["m_tag"].as_i64().context("face tag")?,positive:so==(flags&2==0),s:surface,loops})
}
fn chain(edges:&[Edge])->Result<(f64,Vec<P>)>{
 let mut opts=Vec::new();
 for rev in [false,true]{
  let mut first=edges[0].p.clone();if rev{first.reverse();}
  let mut parts=vec![first];let mut widest=0f64;let mut ok=true;
  for e in &edges[1..]{
   let p=*parts.last().unwrap().last().unwrap();let d0=dist(p,e.p[0]);let d1=dist(p,*e.p.last().unwrap());
   if (d0-d1).abs()<=EPS{ok=false;break;}
   widest=widest.max(d0.min(d1));let mut q=e.p.clone();if d1<d0{q.reverse();}parts.push(q);
  }
  if ok{
   widest=widest.max(dist(*parts.last().unwrap().last().unwrap(),parts[0][0]));
   opts.push((widest,parts.iter().flat_map(|p|p[..p.len()-1].iter().copied()).collect::<Vec<_>>()));
  }
 }
 ensure!(!opts.is_empty(),"ambiguous loop order");opts.sort_by(|a,b|a.0.total_cmp(&b.0));
 if opts.len()>1&&opts[1].0-opts[0].0<=EPS{
  let a=&opts[0].1;let b=&opts[1].1;
  ensure!(a.len()==b.len()&&(0..a.len()).any(|k|(0..a.len()).all(|j|dist(a[j],b[(a.len()-1-j+k)%a.len()])<=EPS)),"different ambiguous loop");
 }
 Ok(opts.remove(0))
}
#[derive(Debug)]
pub struct ReviewCarrier{pub owner:u64,pub carrier:usize,pub faces:Vec<FaceMesh>,pub native_rays:usize,pub common_stations:usize,pub max_native_station_error_feet:f64,pub analytic_angular_chord_bound_feet:f64}
/// Exact review-only scope. Caller computes source SHA from actual input;
/// record is current channel 103 full graph; raw body digest and fields reread.
pub fn review_annular_carrier(source_sha:&str,record:&Record,reg:&Registry,carrier:usize)->Result<ReviewCarrier>{
 ensure!(source_sha==SOURCE_SHA&&carrier==93,"outside review file/carrier");
 let owner=record.identity.element_id;
 let expected=PINS.iter().find(|(i,_)|*i==owner).map(|(_,s)|*s).context("owner outside review scope")?;
 ensure!(record.source.body_sha256==expected,"owner digest outside scope");
 let (body,g)=checked_owner(record)?;
 let root=g.objects.first().context("graphics root")?;ensure!(root.class_name=="GElement","graphics root class");
 let key=if root.fields.get("m_elementId").is_some(){"m_elementId"}else{"m_GInfo"};
 let id=if key=="m_elementId"{root.fields[key].as_u64()}else{root.fields[key]["m_tag"].as_u64()};
 ensure!(id==Some(owner),"native owner mismatch");verify_fields(body,reg,g,0,&[key])?;
 let o=g.objects.get(carrier).context("carrier")?;ensure!(o.class_name=="Geometry","carrier class");
 let raw=o.fields["m_pFaces"].as_array().context("face list")?;ensure!(raw.len()==6,"six face carrier");
 let ids=(0..raw.len()).map(|i|resolve(owner,body,reg,g,carrier,"m_pFaces",Some(i),&["Face"])?.context("null face")).collect::<Result<BTreeSet<_>>>()?;
 ensure!(ids==BTreeSet::from([263,264,265,266,267,268]),"face census differs");
 let faces=ids.into_iter().map(|fi|read_face(owner,body,reg,g,fi)).collect::<Result<Vec<_>>>()?;
 ensure!(faces.iter().map(|f|f.tag).collect::<Vec<_>>()==[73,76,79,84,87,90],"face tags differ");
 let mut by_edge=BTreeMap::<usize,Vec<&Edge>>::new();
 for f in &faces{for lp in &f.loops{ensure!(chain(lp)?.0<=EPS,"disconnected native loop");for e in lp{by_edge.entry(e.id).or_default().push(e);}}}
 ensure!(by_edge.len()==12,"native edge count");
 for es in by_edge.values(){
  let [a,b]=es.as_slice() else{anyhow::bail!("edge incidence")};
  ensure!(a.faces==b.faces&&a.side!=b.side&&a.p.len()==b.p.len(),"reciprocal source edge identity");
  let maxd=|rev:bool|(0..a.p.len()).map(|i|dist(a.p[i],b.p[if rev{b.p.len()-1-i}else{i}])).fold(0f64,f64::max);
  ensure!(maxd(false).min(maxd(true))<=EPS,"reciprocal physical source stations differ");
 }
 let mut planes=faces.iter().filter(|f|f.s.z.is_none()).collect::<Vec<_>>();
 let cones=faces.iter().filter(|f|f.s.z.is_some()).collect::<Vec<_>>();
 ensure!(planes.len()==2&&cones.len()==4,"surface census");
 planes.sort_by(|a,b|a.s.origin[2].total_cmp(&b.s.origin[2]));let p0=planes[0].s.origin;let c=[p0[0],p0[1]];let z=[p0[2],planes[1].s.origin[2]];
 ensure!(z[1]-z[0]>EPS,"zero axial span");
 let mut radii=[[0f64;2];2];let mut classes:[[BTreeSet<usize>;2];2]=std::array::from_fn(|_|std::array::from_fn(|_|BTreeSet::new()));
 let mut native_angles=Vec::new();
 for (k,p) in planes.iter().enumerate(){
  ensure!((p.s.origin[0]-c[0]).hypot(p.s.origin[1]-c[1])<=EPS,"different planar centres");
  ensure!(p.loops.len()==2&&p.loops.iter().all(|l|l.len()==2),"not two two-edge rings");
  let mut rings=Vec::new();
  for lp in &p.loops{
   let pts=lp.iter().flat_map(|e|e.p.iter().copied()).collect::<Vec<_>>();
   let rr=pts.iter().map(|&q|radius(q,c)).collect::<Vec<_>>();let mean=rr.iter().sum::<f64>()/rr.len() as f64;
   ensure!(mean>EPS&&rr.iter().all(|r|(r-mean).abs()<=EPS)&&pts.iter().all(|q|(q[2]-z[k]).abs()<=EPS),"not circular planar ring");
   let (_,seq)=chain(lp)?;let ds=seq.iter().zip(seq.iter().cycle().skip(1)).map(|(&a,&b)|(ang(b,c)-ang(a,c)+PI).rem_euclid(TAU)-PI).collect::<Vec<_>>();
   ensure!((ds.iter().sum::<f64>().abs()-TAU).abs()<=EPS&&ds.iter().all(|v|v.abs()<PI/2.)&&(ds.iter().all(|v|*v>AE)||ds.iter().all(|v|*v< -AE)),"ring not one complete circle");
   let adjacent=lp.iter().map(|e|e.faces[1-e.side]).collect::<BTreeSet<_>>();
   ensure!(adjacent.len()==2&&adjacent.iter().all(|id|cones.iter().any(|f|f.id==*id)),"unqualified ring cone pair");
   native_angles.extend(pts.iter().map(|&q|ang(q,c)));rings.push((mean,adjacent));
  }
  rings.sort_by(|a,b|a.0.total_cmp(&b.0));ensure!(rings[1].0-rings[0].0>EPS,"zero/inverted shell");
  for role in 0..2{radii[k][role]=rings[role].0;classes[k][role]=rings[role].1.clone();}
 }
 ensure!(classes[0]==classes[1],"cone role differs across rings");
 let mut half0:Option<f64>=None;
 for f in &cones{
  let s=&f.s;ensure!((s.origin[0]-c[0]).hypot(s.origin[1]-c[1])<=EPS,"different cone axes");
  if let Some(a)=half0{ensure!((s.half-a).abs()<=EPS,"different cone angles");}half0=Some(s.half);
  let role=if classes[0][0].contains(&f.id){0}else{ensure!(classes[0][1].contains(&f.id),"cone role");1};
  ensure!(f.loops.len()==1&&f.loops[0].len()==4,"cone trim rectangle");
  let mut rings=BTreeSet::new();let mut seams=0;
  for e in &f.loops[0]{
   let other=e.faces[1-e.side];let span=|a:usize|e.uv.iter().map(|uv|uv[a]).fold(f64::NEG_INFINITY,f64::max)-e.uv.iter().map(|uv|uv[a]).fold(f64::INFINITY,f64::min);
   if planes.iter().any(|p|p.id==other){
    ensure!(span(1)<=EPS&&(span(0)-PI).abs()<=EPS&&rings.insert(other),"nonsemicircle trim");
    let d=e.uv.windows(2).map(|v|v[1][0]-v[0][0]).collect::<Vec<_>>();
    ensure!(d.iter().all(|x|*x>AE)||d.iter().all(|x|*x< -AE),"nonmonotonic cone trim");
   }else{ensure!(classes[0][role].contains(&other)&&other!=f.id&&span(0)<=EPS&&e.uv.len()==2,"unqualified seam");seams+=1;}
  }
  ensure!(rings.len()==2&&seams==2,"cone edge census");
  for k in 0..2{ensure!(((s.origin[2]-z[k])*s.half.tan()-radii[k][role]).abs()<=EPS,"analytic cone ring mismatch");}
 }
 // Only analytic ray equivalence (machine-level angular residual), not
 // physical polygon welding. Every raw station is rechecked below.
 for a in &mut native_angles{if ad(*a,0.)<=AE{*a=0.;}}
 native_angles.sort_by(f64::total_cmp);let mut rays=Vec::new();
 for a in native_angles{if rays.last().is_none_or(|last|a-last>AE){rays.push(a);}}
 ensure!(rays.first()==Some(&0.)&&rays.len()<=256,"native rays budget");
 let mr=radii.iter().flatten().copied().fold(0f64,f64::max);let mut angles=Vec::new();
 for (i,&a) in rays.iter().enumerate(){
  let b=rays.get(i+1).copied().unwrap_or(TAU);let mut n=1usize;
  while mr*(1.-((b-a)/(2.*n as f64)).cos())>SAG{n*=2;ensure!(n<=64,"chord refinement budget");}
  angles.extend((0..n).map(|j|a+(b-a)*j as f64/n as f64));
 }
 let n=angles.len();ensure!((8..=4096).contains(&n),"angular station budget");
 let idx=|k:usize,role:usize,i:usize|(2*k+role)*n+i%n;
 let mut verts=Vec::with_capacity(4*n);
 for k in 0..2{for r in radii[k]{for &a in &angles{verts.push([c[0]+r*a.cos(),c[1]+r*a.sin(),z[k]]);}}}
 let sag=(0..n).map(|i|mr*(1.-((angles.get(i+1).copied().unwrap_or(TAU)-angles[i])/2.).cos())).fold(0f64,f64::max);ensure!(sag<=SAG,"analytic angular chord");
 let half=|role:usize,a:f64|->Result<&Face>{
  let radial=[a.cos(),a.sin(),0.];let mut which=None;
  for &f in &cones{if classes[0][role].contains(&f.id){
   let u=dot(radial,f.s.y).atan2(dot(radial,f.s.x));
   if f.s.bounds[0][0]<u&&u<f.s.bounds[1][0]{ensure!(which.is_none(),"overlapping half");which=Some(f);}
  }}
  which.context("unmapped half")
 };
 let mut by_face=BTreeMap::<usize,Vec<[usize;3]>>::new();
 let mut add_tri=|mut t:[usize;3],f:&Face|->Result<()>{
  let q=t.map(|i|verts[i]);let w=cross(sub(q[1],q[0]),sub(q[2],q[0]));ensure!(norm(w)>0.,"zero new facet");
  let score=dot(w,f.s.normal(mul(add(add(q[0],q[1]),q[2]),1./3.),f.positive)?);
  ensure!(score.is_finite()&&score!=0.,"orientation ambiguous");if score<0.{t.swap(1,2);}
  by_face.entry(f.id).or_default().push(t);Ok(())
 };
 for (i,&a) in angles.iter().enumerate(){
  let j=(i+1)%n;let mid=(a+angles.get(i+1).copied().unwrap_or(TAU))/2.;
  for (k,p) in planes.iter().enumerate(){
   let [a,b,c,d]=[idx(k,0,i),idx(k,1,i),idx(k,1,j),idx(k,0,j)];add_tri([a,b,c],p)?;add_tri([a,c,d],p)?;
  }
  for role in 0..2{let f=half(role,mid)?;
   let [a,b,c,d]=[idx(0,role,i),idx(0,role,j),idx(1,role,j),idx(1,role,i)];add_tri([a,b,c],f)?;add_tri([a,c,d],f)?;
  }
 }
 ensure!(by_face.len()==6,"lost native face");
 let max_station_error=faces.iter().flat_map(|f|f.loops.iter()).flat_map(|lp|lp.iter()).flat_map(|e|e.p.iter()).map(|&p|verts.iter().map(|&q|dist(p,q)).fold(f64::INFINITY,f64::min)).fold(0f64,f64::max);
 ensure!(max_station_error<=EPS,"native source station missing");
 let mut incidence=BTreeMap::<(usize,usize),usize>::new();
 for t in by_face.values().flatten(){for e in [(t[0],t[1]),(t[1],t[2]),(t[2],t[0])]{*incidence.entry(e).or_default()+=1;}}
 ensure!(incidence.iter().all(|(&(a,b),&v)|v==1&&incidence.get(&(b,a))==Some(&1)),"new internal carrier edge not opposite-paired");
 // Internal tessellation proof only, not a closed-solid/Qto assertion.
 let mut meshes=Vec::new();
 for f in &faces{
  let ts=by_face.remove(&f.id).unwrap();let used=ts.iter().flatten().copied().collect::<BTreeSet<_>>();
  let map=used.iter().enumerate().map(|(i,&v)|(v,i as u32)).collect::<BTreeMap<_,_>>();
  let vv=used.iter().map(|&v|verts[v]).collect::<Vec<_>>();let normals=vv.iter().map(|&v|f.s.normal(v,f.positive)).collect::<Result<Vec<_>>>()?;
  let tt=ts.iter().map(|t|t.map(|v|map[&v])).collect::<Vec<_>>();
  meshes.push(FaceMesh{face_index:f.id,face_tag:f.tag,render_style_id:-1,vertices:vv,triangles:tt,normal:normals[0],normals,analytic_surface:None,trim_uv:Vec::new()});
 }
 Ok(ReviewCarrier{owner,carrier,faces:meshes,native_rays:rays.len(),common_stations:n,max_native_station_error_feet:max_station_error,analytic_angular_chord_bound_feet:sag})
}

/// Exact root admission for the isolated review prototype. Scope manifest is
/// embedded from the independently pinned public root census, not client input.
/// This returns one source placement and does not attach or write any geometry.
#[derive(Debug)]
pub struct ReviewPlacement {
 pub root_id:u64,
 pub owner_id:u64,
 pub carrier_index:usize,
 pub placement_index:usize,
 pub world_transform:[[f64;4];4],
}
fn sha_bytes(b:&[u8])->String{Sha256::digest(b).iter().map(|v|format!("{v:02x}")).collect()}
fn sha_decode(s:&str)->Result<[u8;32]>{ensure!(s.len()==64,"invalid SHA length");let mut b=[0;32];for i in 0..32{b[i]=u8::from_str_radix(&s[2*i..2*i+2],16)?;}Ok(b)}
fn transform_sha(m:&[[f64;4];4])->String{
 let mut b=Vec::with_capacity(128);for x in m.iter().flatten(){b.extend(x.to_le_bytes());}sha_bytes(&b)
}
fn inspect_current(id:u64,r:&Record,reg:&Registry)->Result<()> {
 let (raw,g)=checked_owner(r)?;
 let root=g.objects.first().context("empty native graphics owner")?;
 ensure!(root.class_name=="GElement"&&r.identity.element_id==id,"graphics owner mismatch");
 let key=if root.fields.get("m_elementId").is_some(){"m_elementId"}else{"m_GInfo"};
 let native=if key=="m_elementId"{root.fields[key].as_u64()}else{root.fields[key]["m_tag"].as_u64()};
 ensure!(native==Some(id),"native source GElement owner mismatch");verify_fields(raw,reg,g,0,&[key])?;
 Ok(())
}
pub fn validate_root_review(source_sha:&str,root_id:u64,reg:&Registry,records:&BTreeMap<u64,Record>)->Result<ReviewPlacement>{
 use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
 ensure!(source_sha==SOURCE_SHA,"wrong public review file");
 let pins:serde_json::Value=serde_json::from_str(include_str!("M23-VALVE-OWNER-PINS-COMPACT.json"))?;
 ensure!(pins["source_sha256"].as_str()==Some(source_sha)&&pins["source_schema_sha256"].as_str()==Some(reg.source_sha256.as_str()),"wrong review schema");
 let rs=pins["roots"].as_array().context("pinned root list")?;
 let mut found=rs.iter().filter(|r|r["root_public_native_id"].as_u64()==Some(root_id));
 let pin=found.next().context("root outside exact source scope")?;
 ensure!(found.next().is_none()&&pin["qualified_source_review_candidate"].as_bool()==Some(true),"outside admitted review roots");
 let root=records.get(&root_id).context("missing current root record")?;
 inspect_current(root_id,root,reg)?;
 ensure!(pin["root_graph_body_sha256"].as_str()==Some(root.source.body_sha256.as_str()),"pinned root digest mismatch");
 // Every resolver input must be current and independently complete, and
 // selected related owners additionally bound in the ordered sequence digest.
 let valid=records.iter().filter_map(|(&id,r)|inspect_current(id,r,reg).ok().map(|_|id)).collect::<BTreeSet<_>>();
 let resolver=|id:u64|if valid.contains(&id){records.get(&id).and_then(|r|r.graph.as_ref())}else{None};
 let s=select_graphics_with_resolver_at_detail(root.graph.as_ref().unwrap(),&resolver,3);
 ensure!(s.diagnostics.is_empty()&&s.selected.len()<=64&&pin["selected_placements"].as_u64()==Some(s.selected.len() as u64),"native selected carrier census differs");
 let mut hash=Sha256::new();hash.update(b"M23-selected-v1\0");hash.update((s.selected.len() as u32).to_le_bytes());
 let mut found=None;
 for (i,v) in s.selected.iter().enumerate(){
  ensure!(!v.hidden&&!v.filtered&&v.world_transform.iter().flatten().all(|x|x.is_finite()),"hidden/filtered/nonfinite placement");
  let m=&v.world_transform;ensure!(dist([m[3][0],m[3][1],m[3][2]],[0.;3])<=EPS&&(m[3][3]-1.).abs()<=EPS,"nonaffine placement");
  let rows=[[m[0][0],m[0][1],m[0][2]],[m[1][0],m[1][1],m[1][2]],[m[2][0],m[2][1],m[2][2]]];
  for j in 0..3{for k in 0..3{ensure!((dot(rows[j],rows[k])-if j==k{1.}else{0.}).abs()<=EPS,"nonrigid native placement");}}
  ensure!((dot(rows[0],cross(rows[1],rows[2])).abs()-1.).abs()<=EPS,"native determinant");
  let owner=v.source_owner_id.unwrap_or(root_id);let r=records.get(&owner).context("missing current selected owner")?;
  ensure!(valid.contains(&owner)&&r.graph.as_ref().unwrap().objects.get(v.object_index).is_some_and(|o|o.class_name=="Geometry"),"unqualified selected native owner/carrier");
  let ts=transform_sha(m);
  hash.update(owner.to_le_bytes());hash.update(sha_decode(&r.source.body_sha256)?);
  hash.update((v.object_index as u64).to_le_bytes());hash.update(sha_decode(&ts)?);
  if PINS.iter().any(|(o,sha)|*o==owner&&*sha==r.source.body_sha256)&&v.object_index==93{
   ensure!(found.is_none(),"target selected more than once");
   ensure!(pin["target_placement_indices"].as_array().is_some_and(|a|a.len()==1&&a[0].as_u64()==Some(i as u64)),"target placement index mismatch");
   ensure!(pin["target"]["native_owner_id"].as_u64()==Some(owner)&&pin["target"]["carrier_index"].as_u64()==Some(93)&&pin["target"]["native_owner_body_sha256"].as_str()==Some(r.source.body_sha256.as_str())&&pin["target"]["rigid_transform_binary64_le_sha256"].as_str()==Some(ts.as_str()),"target placement pin mismatch");
   found=Some(ReviewPlacement{root_id,owner_id:owner,carrier_index:v.object_index,placement_index:i,world_transform:v.world_transform});
  }
 }
 let digest:String=hash.finalize().iter().map(|b|format!("{b:02x}")).collect();
 ensure!(pin["selected_placement_sequence_sha256"].as_str()==Some(digest.as_str()),"ordered selected placement digest differs");
 found.context("review target not selected")
}
