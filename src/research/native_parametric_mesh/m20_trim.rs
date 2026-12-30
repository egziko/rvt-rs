//! Exact-successor, bounded source-specific trim repair for the optional M20
//! visually reviewed source lane. Never called from ordinary native meshing.
use super::m20_mesher::Surface;
use crate::{graph_value::Fv, native_parameters::ObjectGraph,
    native_parametric_surface::ParametricSurface, native_saved_mesh::pointer,
    vector_math::{cross,dot,sub,distance}};
use anyhow::{Context,Result,ensure};
use std::collections::BTreeSet;
type UV=[f64;2]; type XYZ=[f64;3];
const JOIN_MAX_FT:f64=0.12/304.8;
const REL_JOIN_MAX:f64=0.02;
const MAX_FACE_EDGE_SAMPLES:usize=8192;
#[derive(Debug,Clone)] struct Edge { id:usize, side:usize, other:Option<usize>, uv:Vec<UV> }
fn uv(v:&Fv)->Result<UV>{let a=v.as_array().context("UV array")?;ensure!(a.len()==2,"UV dimension");let q=[a[0].as_f64().context("u")?,a[1].as_f64().context("v")?];ensure!(q.iter().all(|x|x.is_finite()),"nonfinite UV");Ok(q)}
fn p3(v:&Fv)->Result<XYZ>{let a=v.as_array().context("xyz array")?;ensure!(a.len()==3,"xyz dimension");let q=[a[0].as_f64().context("x")?,a[1].as_f64().context("y")?,a[2].as_f64().context("z")?];ensure!(q.iter().all(|x|x.is_finite()),"nonfinite xyz");Ok(q)}
fn target(g:&ObjectGraph,s:usize,v:&Fv,classes:&[&str])->Result<Option<usize>>{
    let p=pointer(g,s,v)?;if let Some(i)=p {ensure!(g.objects.get(i).is_some_and(|o|classes.contains(&o.class_name.as_str())),"unexpected exact trim pointer target");}Ok(p)
}
fn surface_index(g:&ObjectGraph,fi:usize)->Result<usize>{target(g,fi,&g.objects[fi].fields["m_pSurf"],&["Plane","CylSurf","ConeSurf","RuledSurf","SurfRev","HermiteSurf"])?.context("null source surface")}
fn tag(g:&ObjectGraph,fi:usize)->Result<i64>{g.objects[fi].fields["m_GInfo"]["m_tag"].as_i64().context("native face tag")}
fn carrier_faces(g:&ObjectGraph,carrier:usize)->Result<BTreeSet<usize>>{
    ensure!(matches!(carrier,384|417)&&g.objects.get(carrier).is_some_and(|o|o.class_name=="Geometry"),"unmeasured M20 trim carrier");
    let f=g.objects[carrier].fields["m_pFaces"].as_array().context("native carrier faces")?;
    ensure!(f.len()==if carrier==384{56}else{35},"M20 exact carrier census changed");
    let mut out=BTreeSet::new(); for p in f {ensure!(out.insert(target(g,carrier,p,&["Face"])?.context("null carrier face")?),"duplicate native carrier face");} Ok(out)
}
fn raw_loops(g:&ObjectGraph,fi:usize)->Result<Vec<Vec<Edge>>>{
    let f=g.objects.get(fi).context("source face")?;ensure!(f.class_name=="Face"&&f.fields["m_faceRegions"].as_array().is_some_and(|a|a.is_empty()),"unqualified face or regions");
    let loop_classes=["EdgeLoop","EdgeLoopWithChainEnvelopes"];
    let mut cur=target(g,fi,&f.fields["m_pFirstLoop"],&loop_classes)?;
    let mut loops=vec![];let mut seen=BTreeSet::new();let mut edges=BTreeSet::new();let mut samples=0;
    while let Some(li)=cur {
        ensure!(seen.insert(li)&&seen.len()<=32,"repeated/too many trim loops");let l=&g.objects[li];
        ensure!(l.fields["m_open"].as_bool()==Some(false)&&target(g,li,&l.fields["m_pFace"],&["Face"])?==Some(fi),"native loop open or owner mismatch");
        cur=target(g,li,&l.fields["m_nextLoop"],&loop_classes)?;
        let mut ei=target(g,li,&l.fields["m_next"],&["Edge"])?.context("empty native loop")?;let mut ring=vec![];
        while ei!=li {
            ensure!(edges.insert(ei)&&edges.len()<=4096,"native edge cycle/budget");let e=&g.objects[ei];
            let fs=e.fields["m_pFace"].as_array().context("native face pair")?;ensure!(fs.len()==2,"face pair count");
            let a=target(g,ei,&fs[0],&["Face"])?;let b=target(g,ei,&fs[1],&["Face"])?;
            ensure!((a==Some(fi))!=(b==Some(fi)),"ambiguous native edge side");let side=usize::from(b==Some(fi));let other=if side==0{b}else{a};
            let ns=e.fields["m_next"].as_array().context("edge next pair")?;ensure!(ns.len()==2,"next count");
            let next=target(g,ei,&ns[side],&["Edge","EdgeLoop","EdgeLoopWithChainEnvelopes"])?.context("null successor")?;
            ensure!(next==li||g.objects[next].class_name=="Edge","wrong successor loop");
            let ends=e.fields["m_firstAndLastEdgePnts"].as_array().context("edge end points")?;
            let mids=e.fields["m_interiorEdgePnts"].as_array().context("edge points")?;ensure!(ends.len()==2&&mids.len()<=4096,"edge station count");
            let mut points=vec![];for row in std::iter::once(&ends[0]).chain(mids.iter()).chain(std::iter::once(&ends[1])){
                let pair=row["uv"].as_array().context("UV pair")?;ensure!(pair.len()==2,"UV pair count");points.push(uv(&pair[side])?);
            }samples+=points.len();ensure!(samples<=MAX_FACE_EDGE_SAMPLES,"native trim station budget");
            ring.push(Edge{id:ei,side,other,uv:points});ei=next;
        }ensure!(!ring.is_empty(),"empty trim loop");loops.push(ring);
    }ensure!(!loops.is_empty(),"unbounded native face");Ok(loops)
}
fn eval(s:&Surface,p:UV)->Result<XYZ>{s.evaluate(p[0],p[1])}
fn mix(p:UV,q:UV,t:f64)->UV{[(1.-t)*p[0]+t*q[0],(1.-t)*p[1]+t*q[1]]}
fn norm(p:XYZ)->f64 {dot(p,p).sqrt()}
fn check_mate(g:&ObjectGraph,faces:&BTreeSet<usize>,fi:usize,e:&Edge)->Result<Option<Edge>>{
    if let Some(other)=e.other {
        ensure!(faces.contains(&other),"owning carrier does not contain exact adjacent face");
        let matches:Vec<_>=raw_loops(g,other)?.into_iter().flatten().filter(|m|m.id==e.id).collect();
        ensure!(matches.len()==1,"reciprocal raw edge not unique");let m=matches.into_iter().next().unwrap();
        ensure!(m.side==1-e.side&&m.other==Some(fi)&&m.uv.len()==e.uv.len(),"reciprocal edge side/sample census differs");Ok(Some(m))
    }else{Ok(None)}
}
// Bounded Bernstein polynomial composition for the numerical source Hermite
// connector arc-length witness, following M19's power/Bernstein evaluation.
// No global tolerance; conservative in exact arithmetic, f64 diagnostic.
fn binom(n:usize,k:usize)->f64{(0..k).fold(1.,|a,i|a*(n-i)as f64/(i+1)as f64)}
fn bprod(a:&[f64],b:&[f64])->Vec<f64>{let n=a.len()-1;let m=b.len()-1;let mut c=vec![0.;n+m+1];for i in 0..=n{for j in 0..=m{c[i+j]+=a[i]*b[j]*binom(n,i)*binom(m,j)/binom(n+m,i+j);}}c}
fn basis_line(x0:f64,x1:f64,m:usize)->Vec<f64>{let mut v=vec![binom(3,m)];for _ in 0..m{v=bprod(&v,&[x0,x1]);}for _ in m..3{v=bprod(&v,&[1.-x0,1.-x1]);}v}
fn hermite_bound(s:&Surface,a:UV,b:UV)->Result<f64>{
    let Surface::Parametric{surface:ParametricSurface::HermiteSurf{u,v,nodes,..},..}=s else{return Ok(0.)};
    let delta=[b[0]-a[0],b[1]-a[1]];let mut cuts=vec![0.,1.];
    for(axis,knots)in [u,v].into_iter().enumerate(){if delta[axis]!=0.{for x in knots{let t=(x-a[axis])/delta[axis];if t>0.&&t<1.{cuts.push(t);}}}}
    cuts.sort_by(f64::total_cmp);cuts.dedup();ensure!(cuts.len()<=513,"Hermite connector cell budget");let mut total=0.;
    for w in cuts.windows(2){let p=mix(a,b,w[0]);let q=mix(a,b,w[1]);let mid=mix(p,q,0.5);
        let i=u.partition_point(|x|*x<=mid[0]).saturating_sub(1).min(u.len()-2);let j=v.partition_point(|x|*x<=mid[1]).saturating_sub(1).min(v.len()-2);
        let du=u[i+1]-u[i];let dv=v[j+1]-v[j];let mut net=[[[0.;3];4];4];
        for aa in 0..2{for bb in 0..2{let n=nodes[(j+bb)*u.len()+i+aa];let x=3*aa;let y=3*bb;let x1=if aa==0{1}else{2};let y1=if bb==0{1}else{2};let dx=if aa==0{du/3.}else{-du/3.};let dy=if bb==0{dv/3.}else{-dv/3.};
            net[x][y]=n.point;net[x1][y]=std::array::from_fn(|k|n.point[k]+dx*n.tangent[0][k]);net[x][y1]=std::array::from_fn(|k|n.point[k]+dy*n.tangent[1][k]);net[x1][y1]=std::array::from_fn(|k|n.point[k]+dx*n.tangent[0][k]+dy*n.tangent[1][k]+dx*dy*n.mixed[k]);}}
        let origin=net[0][0];let mut ctl=[[0.;3];7];
        for m in 0..4{for n in 0..4{let f=bprod(&basis_line((p[0]-u[i])/du,(q[0]-u[i])/du,m),&basis_line((p[1]-v[j])/dv,(q[1]-v[j])/dv,n));for k in 0..7{for axis in 0..3{ctl[k][axis]+=f[k]*(net[m][n][axis]-origin[axis]);}}}}
        let len=ctl.windows(2).map(|w|distance(w[0],w[1])).sum::<f64>();ensure!(len.is_finite(),"nonfinite Hermite connector");total+=len;
    }Ok(total)
}
fn bisect(mut a:f64,mut b:f64,f:impl Fn(f64)->Result<f64>,tol:f64)->Result<f64>{let mut x=f(a)?;let y=f(b)?;ensure!(x.is_finite()&&y.is_finite(),"nonfinite inverse endpoints");if x==0.{return Ok(a);}if y==0.{return Ok(b);}ensure!(x.signum()!=y.signum(),"unbracketed native inverse");for _ in 0..128{let c=a.midpoint(b);if c==a||c==b||((b-a).abs()<=tol){return Ok(c);}let z=f(c)?;ensure!(z.is_finite(),"nonfinite inverse value");if z==0.{return Ok(c);}if z.signum()==x.signum(){a=c;x=z;}else{b=c;}}anyhow::bail!("native inverse iteration budget")}
// Rebuild the exact paired plane/Hermite trace from the native parameterized
// surfaces, keeping all original saved stations at the same positions.
fn plane_trace(g:&ObjectGraph,plane_f:usize,hermite_f:usize,plane_uv:&[UV],hermite_uv:&[UV])->Result<(Vec<UV>,Vec<UV>)>{
    let plane=Surface::read(g,plane_f)?;let hs=Surface::read(g,hermite_f)?;
    let po=&g.objects[surface_index(g,plane_f)?].fields;let o=p3(&po["m_origin"])?;let x=p3(&po["m_xVec"])?;let y=p3(&po["m_yVec"])?;
    let n=cross(x,y);let len=norm(n);ensure!(len>1e-12,"singular native plane");let n=n.map(|k|k/len);
    let xx=dot(x,x);let xy=dot(x,y);let yy=dot(y,y);let d=xx*yy-xy*xy;ensure!(d>1e-12,"singular plane inverse");
    let env=hs.bounds().context("Hermite envelope")?;let knots=hs.knots();
    ensure!(plane_uv.len()==3&&hermite_uv.len()==3,"unmeasured plane/Hermite station count");
    let mut pp=vec![];let mut hp=vec![];
    for i in 0..2 {let a=hermite_uv[i];let b=hermite_uv[i+1];pp.push(plane_uv[i]);hp.push(a);
        ensure!((b[1]-a[1]).abs()/(env[1][1]-env[0][1])>(b[0]-a[0]).abs()/(env[1][0]-env[0][0]),"unmeasured Hermite trace station axis");
        for j in 1..32 {let t=j as f64/32.;let c=mix(a,b,t);let mut scan:Vec<_>=(0..=300).map(|k|env[0][0]+(env[1][0]-env[0][0])*k as f64/300.).collect();scan.extend(knots[0].iter().copied().filter(|k|*k>=env[0][0]&&*k<=env[1][0]));scan.sort_by(f64::total_cmp);scan.dedup();
            let signed=|u|Ok(dot(sub(eval(&hs,[u,c[1]])?,o),n));let vals=scan.iter().map(|u|signed(*u)).collect::<Result<Vec<_>>>()?;let mut roots=vec![];
            for (k,w) in scan.windows(2).enumerate(){if vals[k]==0.{roots.push(w[0]);}if vals[k]*vals[k+1]<0.{roots.push(bisect(w[0],w[1],signed,1e-13)?);}}
            if *vals.last().unwrap()==0.{roots.push(*scan.last().unwrap());}roots.sort_by(f64::total_cmp);roots.dedup();ensure!(roots.len()==1,"ambiguous analytic source plane intersection");
            let uv=[roots[0],c[1]];let pos=eval(&hs,uv)?;let q=sub(pos,o);let px=dot(q,x);let py=dot(q,y);let puv=[(yy*px-xy*py)/d,(xx*py-xy*px)/d];
            ensure!(distance(eval(&plane,puv)?,pos)<1e-10&&distance(pos,eval(&hs,c)?)*304.8<0.31,"unqualified source plane intersection correction");pp.push(puv);hp.push(uv);
        }
    }pp.push(plane_uv[2]);hp.push(hermite_uv[2]);Ok((pp,hp))
}
fn rev_trace(g:&ObjectGraph,rev_f:usize,ruled_f:usize,rev_uv:&[UV],ruled_uv:&[UV])->Result<(Vec<UV>,Vec<UV>)>{
    let rev=Surface::read(g,rev_f)?;let ruled=Surface::read(g,ruled_f)?;let si=surface_index(g,rev_f)?;let surf=ParametricSurface::read(g,si)?;
    let ParametricSurface::SurfRev{center,x,y,z,profile,envelope:env,..}=surf else{anyhow::bail!("unqualified native revolution")};
    let profile_index=target(g,si,&g.objects[si].fields["m_pProfileCurve"],&["GNurbSpline"])?.context("missing revolution profile")?;
    ensure!(g.objects[profile_index].fields["m_Degree"].as_u64()==Some(2),"unqualified radial inverse profile");
    let rs=surface_index(g,ruled_f)?;let ri=target(g,rs,&g.objects[rs].fields["m_pProfileCurve1"],&["GNurbSpline"])?.context("missing adjacent ruled first profile")?;
    ensure!(g.objects[ri].fields["m_Degree"].as_u64()==Some(3),"unqualified source boundary curve");
    ensure!(rev_uv.len()==ruled_uv.len()&&matches!(rev_uv.len(),6|7)&&ruled_uv.iter().all(|p|p[1].abs()<1e-9),"not exact adjacent ruled first profile boundary");
    let a=env[0][1];let b=env[1][1];let radius=|t:f64|{let p=profile.eval(t);p[0].hypot(p[1])};let rad:Vec<_>=(0..=1024).map(|i|radius(a+(b-a)*i as f64/1024.)).collect();
    ensure!(rad.windows(2).all(|w|w[1]-w[0]<=1e-12)||rad.windows(2).all(|w|w[0]-w[1]<=1e-12),"nonmonotone native radial inverse");
    let inv=|q:XYZ|->Result<UV>{let local=sub(q,center);let lx=dot(x,local);let ly=dot(y,local);let _lz=dot(z,local);let r=lx.hypot(ly);let rr=|t:f64|Ok(radius(t)-r);
        let fa=rr(a)?;let fb=rr(b)?;let t=if fa*fb>0.{let t=if fa.abs()<=fb.abs(){a}else{b};ensure!(rr(t)?.abs()<1e-12,"source radius outside envelope");t}else{bisect(a,b,rr,1e-12)?};
        let p=profile.eval(t);let mut u=ly.atan2(lx)-p[1].atan2(p[0]);let tau=std::f64::consts::TAU;
        for _ in 0..8{if u>=env[0][0]-1e-9{break;}u+=tau;}for _ in 0..8{if u<=env[1][0]+1e-9{break;}u-=tau;}
        ensure!(u>=env[0][0]-1e-9&&u<=env[1][0]+1e-9&&t>=a-1e-9&&t<=b+1e-9,"inverse point outside native envelope");Ok([u,t])};
    for (p,q) in ruled_uv.iter().zip(rev_uv){let got=inv(eval(&ruled,*p)?)?;ensure!((got[0]-q[0]).hypot(got[1]-q[1])<1e-9,"source inverse does not preserve saved UV station");}
    let mut out1=vec![];let mut out2=vec![];
    for i in 0..rev_uv.len()-1{out1.push(rev_uv[i]);out2.push(ruled_uv[i]);for j in 1..32{let uv=mix(ruled_uv[i],ruled_uv[i+1],j as f64/32.);let pos=eval(&ruled,uv)?;let new=inv(pos)?;ensure!(distance(eval(&rev,new)?,pos)<1e-9,"native revolution inverse mismatch");out1.push(new);out2.push(uv);}}
    out1.push(*rev_uv.last().unwrap());out2.push(*ruled_uv.last().unwrap());Ok((out1,out2))
}
fn refine(g:&ObjectGraph,carrier:usize,fi:usize,e:&mut Edge,m:&Edge)->Result<()> {
    if carrier!=384{return Ok(());}let mytag=tag(g,fi)?;let other=e.other.context("missing measured peer")?;let othertag=tag(g,other)?;
    match e.id {
        760|763 if fi==663||other==663=>{let peer=if e.id==760{66}else{73};
            ensure!((mytag,othertag)==(67,peer)||(mytag,othertag)==(peer,67),"measured plane/Hermite peer mismatch");
            e.uv=if fi==663{plane_trace(g,fi,other,&e.uv,&m.uv)?.0}else{plane_trace(g,other,fi,&m.uv,&e.uv)?.1};
        }
        787|793=>{let (rt,lt)=if e.id==787{(146,139)}else{(140,141)};
            ensure!((mytag,othertag)==(rt,lt)||(mytag,othertag)==(lt,rt),"measured revolution/ruled peer mismatch");
            e.uv=if mytag==rt{rev_trace(g,fi,other,&e.uv,&m.uv)?.0}else{rev_trace(g,other,fi,&m.uv,&e.uv)?.1};
        }
        _=>{}
    }Ok(())
}
fn normuv(a:UV,b:UV,range:UV)->f64{((a[0]-b[0]).abs()/range[0]).max((a[1]-b[1]).abs()/range[1])}
fn range_of(r:&[Edge],s:&Surface)->UV{if let Some(b)=s.bounds(){return std::array::from_fn(|k|(b[1][k]-b[0][k]).max(1e-12));}let mut lo=[f64::INFINITY;2];let mut hi=[f64::NEG_INFINITY;2];for e in r{for p in &e.uv{for k in 0..2{lo[k]=lo[k].min(p[k]);hi[k]=hi[k].max(p[k]);}}}std::array::from_fn(|k|(hi[k]-lo[k]).max(1e-12))}
fn area(r:&[UV])->f64{r.iter().zip(r.iter().cycle().skip(1)).map(|(a,b)|a[0]*b[1]-a[1]*b[0]).sum::<f64>()*0.5}
fn orient(a:UV,b:UV,c:UV)->f64{(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])}
fn on(a:UV,b:UV,p:UV)->bool {orient(a,b,p)==0.&&(0..2).all(|k|p[k]>=a[k].min(b[k])&&p[k]<=a[k].max(b[k]))}
fn intersects(a:UV,b:UV,c:UV,d:UV)->bool {
    if (0..2).any(|k|a[k].max(b[k])<c[k].min(d[k])||c[k].max(d[k])<a[k].min(b[k])){return false;}
    let o=orient(a,b,c);let p=orient(a,b,d);let q=orient(c,d,a);let r=orient(c,d,b);
    (o.signum()!=p.signum()&&q.signum()!=r.signum()&&o!=0.&&p!=0.&&q!=0.&&r!=0.)||on(a,b,c)||on(a,b,d)||on(c,d,a)||on(c,d,b)
}
fn simple(r:&[UV])->bool {
    if r.len()<3||!area(r).is_finite()||area(r)==0.{return false;}
    for i in 0..r.len(){for j in i+2..r.len(){if i==0&&j==r.len()-1{continue;}if intersects(r[i],r[(i+1)%r.len()],r[j],r[(j+1)%r.len()]){return false;}}}true
}
fn inside(p:UV,r:&[UV])->bool{let mut hit=false;for (a,b) in r.iter().zip(r.iter().cycle().skip(1)){if on(*a,*b,p){return false;}if(a[1]>p[1])!=(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]{hit=!hit;}}hit}
fn orient_ring(g:&ObjectGraph,carrier:usize,fi:usize,edges:&[Edge],s:&Surface)->Result<Vec<UV>> {
    let mut end=vec![];for e in edges{end.push([eval(s,e.uv[0])?,eval(s,*e.uv.last().unwrap())?]);}
    let n=edges.len();let mut paths=vec![];
    for first in 0..=1 {let mut states=vec![(first,vec![first])];for i in 1..n{let mut next=vec![];for (prev,ds) in states{for d in 0..=1{if distance(end[i-1][1-prev],end[i][d])<=JOIN_MAX_FT{let mut row=ds.clone();row.push(d);next.push((d,row));}}}ensure!(next.len()<=64,"ambiguous source loop orientation budget");states=next;}
        for (prev,ds) in states{if distance(end[n-1][1-prev],end[0][first])<=JOIN_MAX_FT{paths.push(ds);}}
    }
    if paths.len()==2&&n<=2&&paths[0].iter().zip(&paths[1]).all(|(a,b)|a!=b){paths.truncate(1);}ensure!(paths.len()==1,"no unique native successor loop orientation");
    let mut arrays:Vec<_>=edges.iter().map(|e|e.uv.clone()).collect();for (a,d) in arrays.iter_mut().zip(&paths[0]){if *d==1{a.reverse();}}
    let range=range_of(edges,s);let mut joints=vec![];let mut poles=BTreeSet::new();let mut significant=vec![];
    for i in 0..n{let p=*arrays[i].last().unwrap();let q=arrays[(i+1)%n][0];let gap=normuv(p,q,range);
        if p!=q{let origin=eval(s,p)?;let mut diam=0.0_f64;for j in 0..=16{diam=diam.max(distance(origin,eval(s,mix(p,q,j as f64/16.))?));}diam=diam.max(hermite_bound(s,p,q)?);
            if gap>REL_JOIN_MAX&&matches!(s,Surface::Parametric{surface:ParametricSurface::SurfRev{..},..}){
                let Surface::Parametric{surface:ParametricSurface::SurfRev{profile,envelope:e,..},..}=s else{unreachable!()};let (v0,v1)=(p[1],q[1]);let a=profile.eval(v0);let b=profile.eval(v1);
                ensure!((v0-v1).abs()<=1e-11*v0.abs().max(1.)&&(v0-e[0][1]).abs().min((v0-e[1][1]).abs())<=1e-10*v0.abs().max(1.)&&a[0].hypot(a[1]).max(b[0].hypot(b[1]))<1e-12&&diam<=1e-10,"unqualified native revolution axis pole");poles.insert(i);
            }else{let ids=[edges[i].id,edges[(i+1)%n].id];let special=carrier==417&&fi==858&&tag(g,fi)?==61&&ids.contains(&917)&&ids.contains(&929)&&(p[0]-1.).abs()<1e-10&&(q[0]-1.).abs()<1e-10&&(0.03743211..=0.03743213).contains(&gap)&&diam*304.8<=0.052;
                ensure!((gap<=REL_JOIN_MAX||special)&&diam<=JOIN_MAX_FT,"unqualified native trim jump or gap");if special{poles.insert(i);}
            }
        }joints.push((p,q));if p!=q&&!poles.contains(&i)&&gap>1e-11{significant.push(i);}
    }
    ensure!(significant.len()<=12,"native corner choice budget");
    // Python itertools.product enumerates the last choice fastest. Preserve
    // deterministic same endpoint ordering, never average or move a sample.
    for bits in 0..(1usize<<significant.len()) {let mut ring=vec![];
        for i in 0..n{let prev=(i+n-1)%n;let (p,q)=joints[prev];if poles.contains(&prev){ring.extend([p,q]);}else{let choose=significant.iter().position(|k|*k==prev).is_some_and(|k|bits&(1<<(significant.len()-1-k))!=0);ring.push(if choose{q}else{p});}ring.extend_from_slice(&arrays[i][1..arrays[i].len()-1]);}
        ring.dedup();if ring.first()==ring.last(){ring.pop();}if ring.len()<3{continue;}
        let mut lo=[f64::INFINITY;2];let mut hi=[f64::NEG_INFINITY;2];for p in &ring{for k in 0..2{lo[k]=lo[k].min(p[k]);hi[k]=hi[k].max(p[k]);}}
        let nr:Vec<_>=ring.iter().map(|p|std::array::from_fn(|k|(p[k]-lo[k])/(hi[k]-lo[k]).max(1e-12))).collect();if simple(&nr){return Ok(ring);}
    }anyhow::bail!("no simple native trim using exact stored endpoint choices")
}
/// Source-specific recovery API. Carrier and owner must already be admitted by
/// the outer M20 review scope. This function does not change ordinary decoder.
pub(super) fn rings(g:&ObjectGraph,carrier:usize,fi:usize,surface:&Surface)->Result<Vec<Vec<UV>>> {
    let faces=carrier_faces(g,carrier)?;ensure!(faces.contains(&fi),"unselected source face");
    let mut loops=raw_loops(g,fi)?;
    for lp in &mut loops {for e in lp {if let Some(m)=check_mate(g,&faces,fi,e)? {
        // Verify the same raw paired stations before any source-only refinement.
        // The M19 independently measured maximum after scoped continuation is
        // 0.102219 mm; admit only pairs inside the 0.12 mm review cap.
        let peer=Surface::read(g,e.other.context("missing reciprocal face")?)?;
        for (p,q) in e.uv.iter().zip(&m.uv) {
            ensure!(distance(eval(surface,*p)?,eval(&peer,*q)?)<=JOIN_MAX_FT,
                "native reciprocal edge sample exceeds measured 0.12mm review cap");
        }
        refine(g,carrier,fi,e,&m)?;
    }}}
    let mut rings=loops.iter().map(|lp|orient_ring(g,carrier,fi,lp,surface)).collect::<Result<Vec<_>>>()?;
    let mut lo=[f64::INFINITY;2];let mut hi=[f64::NEG_INFINITY;2];for p in rings.iter().flatten(){for k in 0..2{lo[k]=lo[k].min(p[k]);hi[k]=hi[k].max(p[k]);}}ensure!((0..2).all(|k|hi[k]>lo[k]),"degenerate UV trim domain");
    let n:Vec<Vec<UV>>=rings.iter().map(|r|r.iter().map(|p|std::array::from_fn(|k|(p[k]-lo[k])/(hi[k]-lo[k]))).collect()).collect();
    let shell:Vec<_>=(0..n.len()).filter(|i|(0..n.len()).all(|j|*i==j||inside(n[j][0],&n[*i]))).collect();ensure!(shell.len()==1,"ambiguous native shell/hole containment");let i=shell[0];
    for a in 0..n.len(){for b in a+1..n.len(){ensure!(!n[a].iter().zip(n[a].iter().cycle().skip(1)).any(|(u,v)|n[b].iter().zip(n[b].iter().cycle().skip(1)).any(|(x,y)|intersects(*u,*v,*x,*y))),"native shell/hole intersection");if a!=i&&b!=i{ensure!(!inside(n[a][0],&n[b])&&!inside(n[b][0],&n[a]),"nested holes unqualified");}}}
    ensure!(area(&n[i]).abs()>1e-14,"degenerate native polygon area");rings.swap(0,i);Ok(rings)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn trim_simple_original_endpoints() {
        let sq=[[0.,0.],[1.,0.],[1.,1.],[0.,1.]];
        assert!(simple(&sq));assert!(inside([0.5,0.5],&sq));assert!(!inside([0.,0.5],&sq));
        assert!(!simple(&[[0.,0.],[1.,1.],[1.,0.],[0.,1.]]));
        assert!(!simple(&[[0.,0.],[1.,0.],[1.,1.],[0.,0.],[0.,1.]]));
    }
    #[test] fn bernstein_compostion_product() {
        // degree 1 product x*x has the degree 2 control polygon [0,0,1].
        assert_eq!(bprod(&[0.,1.],&[0.,1.]),vec![0.,0.,1.]);
        let controls=basis_line(0.,1.,3);assert_eq!(controls,vec![0.,0.,0.,1.]);
    }
    #[test] fn native_inverse_bracket_guard() {
        assert!((bisect(0.,1.,|x|Ok(x*x-0.25),1e-12).unwrap()-0.5).abs()<1e-12);
        assert!(bisect(0.,1.,|x|Ok(x*x+1.),1e-12).is_err());
    }
}
