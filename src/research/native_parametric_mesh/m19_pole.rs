//! M19 bounded source-only port of the independently proved M18 Hermite pole.
use super::{ParametricMesh,face_from_mesh,uv_point};
use crate::{native_parameters::ObjectGraph,native_parametric_surface::{ParametricSurface,HermiteNode},native_saved_mesh::{FaceMesh,pointer},vector_math::{cross,dot,sub}};
use anyhow::{Context,Result,ensure};
use std::{cell::Cell,collections::{BTreeMap,BTreeSet}};
thread_local! {static ACTIVE: Cell<bool> = const {Cell::new(false)};}
pub(super) fn active() -> bool {ACTIVE.get()}
pub fn scoped<T>(f:impl FnOnce()->T)->T {
    if std::env::var("RVT_M19_DIRECT_POLE_PROBE").as_deref()!=Ok("1") {return f();}
    struct Reset(bool);
    impl Drop for Reset {fn drop(&mut self){ACTIVE.set(self.0);}}
    let _reset=Reset(ACTIVE.replace(true)); f()
}
// M20 native selected review: activate the existing proved pole rule only
// inside the exact current owner, carrier and face scope. No env switch.
pub(super) fn m20_scoped_face(g:&ObjectGraph,fi:usize)->Result<FaceMesh>{
    ensure!(fi==653 && crate::native_parametric_surface::m20_review_face_active(g,384,fi),"M20 pole exact source scope");
    struct Reset(bool);
    impl Drop for Reset{fn drop(&mut self){ACTIVE.set(self.0);}}
    let _reset=Reset(ACTIVE.replace(true));
    face(g,fi)
}
type P=[f64;3];
type UV=[f64;2];
type Net=[[P;4];4];
const EPS:f64=1e-12;
const TARGET:f64=0.0005;
fn mul(a:P,s:f64)->P {a.map(|x|x*s)}
fn add(a:P,b:P)->P {std::array::from_fn(|i|a[i]+b[i])}
fn l1(a:P)->f64 {a.iter().map(|x|x.abs()).sum()}
fn norm(a:P)->f64 {dot(a,a).sqrt()}
fn unit(a:P)->Result<P> {
    let d=norm(a); ensure!(d.is_finite()&&d>0.,"pole normal singular");Ok(mul(a,1./d))
}
fn net(u:&[f64],v:&[f64],nodes:&[HermiteNode],i:usize,j:usize)->Net {
    let du=u[i+1]-u[i];let dv=v[j+1]-v[j];
    let mut n=[[[0.;3];4];4];
    for a in 0..2 {for b in 0..2 {
        let x=3*a;let y=3*b;
        let x1=if a==0{1}else{2};let y1=if b==0{1}else{2};
        let sx=if a==0{1.}else{-1.};let sy=if b==0{1.}else{-1.};
        let d=nodes[(j+b)*u.len()+i+a];
        let pu=mul(d.tangent[0],sx*du/3.);let pv=mul(d.tangent[1],sy*dv/3.);
        let mix=mul(d.mixed,sx*sy*du*dv/9.);
        n[x][y]=d.point;n[x1][y]=add(d.point,pu);n[x][y1]=add(d.point,pv);
        n[x1][y1]=add(add(add(d.point,pu),pv),mix);
    }}
    n
}
fn binom(n:usize,k:usize)->f64 {
    (0..k).fold(1.,|a,i| a*(n-i) as f64/(i+1) as f64)
}
fn bez(c:&[P],t:f64)->P {
    let n=c.len()-1;
    c.iter().enumerate().fold([0.;3],|a,(k,p)|
        add(a,mul(*p,binom(n,k)*t.powi(k as i32)*(1.-t).powi((n-k) as i32))))
}
fn normal_controls(n:Net,du:f64,dv:f64)->[P;6] {
    let a:[P;4]=std::array::from_fn(|j|mul(sub(n[1][j],n[0][j]),3./du));
    let b:[P;3]=std::array::from_fn(|j|mul(sub(a[j+1],a[j]),3./dv));
    let mut c=[[0.;3];6];
    for i in 0..4 {for j in 0..3 {
        c[i+j]=add(c[i+j],mul(cross(a[i],b[j]),binom(3,i)*binom(2,j)/binom(5,i+j)));
    }}
    c
}
fn extend(mut n:Net,t:f64)->Net {
    for c in &mut n {
        let d:[P;3]=std::array::from_fn(|j|mul(sub(c[j+1],c[j]),3.));
        let end=bez(c,t);
        *c=[c[0],add(c[0],mul(d[0],t/3.)),sub(end,mul(bez(&d,t),t/3.)),end];
    }n
}
fn bounds(n:&Net,du:f64,dv:f64)->[f64;3] {
    let mut b=[0.0_f64;3];
    for i in 0..2 {for j in 0..4 {
        b[0]=b[0].max(l1(mul(add(sub(n[i+2][j],mul(n[i+1][j],2.)),n[i][j]),6./du.powi(2))));
    }}
    for i in 0..4 {for j in 0..2 {
        b[1]=b[1].max(l1(mul(add(sub(n[i][j+2],mul(n[i][j+1],2.)),n[i][j]),6./dv.powi(2))));
    }}
    for i in 0..3 {for j in 0..3 {
        b[2]=b[2].max(l1(mul(sub(sub(n[i+1][j+1],n[i+1][j]),sub(n[i][j+1],n[i][j])),9./(du*dv))));
    }} b
}
fn monotone(x:&[f64])->bool {
    x.windows(2).all(|w|w[0]<=w[1]+EPS)||x.windows(2).all(|w|w[1]<=w[0]+EPS)
}
fn stations(knots:&[f64],count:&[usize],extra:&[f64])->Vec<f64> {
    let mut x=vec![];
    for (w,&n) in knots.windows(2).zip(count) {
        for k in 0..n {x.push(w[0]+(w[1]-w[0])*(k as f64/n as f64));}
    }x.push(*knots.last().unwrap());
    for &e in extra {
        let e=e.clamp(knots[0],*knots.last().unwrap());
        if !x.iter().any(|&k|(k-e).abs()<=EPS){x.push(e);}
    }
    x.sort_by(f64::total_cmp);x
}
fn raw_edges(g:&ObjectGraph,fi:usize)->Result<Vec<Vec<UV>>> {
    let f=&g.objects[fi];let carrier=g.objects.get(384).context("pole carrier")?;
    ensure!(carrier.class_name=="Geometry","pole carrier class");
    let mut faces=BTreeSet::new();
    for r in carrier.fields["m_pFaces"].as_array().context("pole carrier faces")? {
        let q=pointer(g,384,r)?.context("null carrier face")?;
        ensure!(faces.insert(q),"duplicate carrier face");
    }
    ensure!(faces.len()==56&&faces.contains(&fi),"unmeasured source pole carrier");
    let li=pointer(g,fi,&f.fields["m_pFirstLoop"])?.context("missing loop")?;
    let lp=&g.objects[li];
    ensure!(matches!(lp.class_name.as_str(),"EdgeLoop"|"EdgeLoopWithChainEnvelopes")
        &&lp.fields["m_open"].as_bool()==Some(false)
        &&pointer(g,li,&lp.fields["m_pFace"])?==Some(fi)
        &&pointer(g,li,&lp.fields["m_nextLoop"])?.is_none(),"pole loop signature");
    let mut cur=pointer(g,li,&lp.fields["m_next"])?.context("empty pole loop")?;
    let mut seen=BTreeSet::new();let mut out=vec![];
    while cur!=li {
        ensure!(seen.insert(cur)&&seen.len()<=3,"unexpected pole edge census");
        let e=&g.objects[cur];
        ensure!(e.class_name=="Edge","pole loop nonedge");
        let pair=e.fields["m_pFace"].as_array().context("pole edge face pair")?;
        ensure!(pair.len()==2,"pole face pair length");
        let a=pointer(g,cur,&pair[0])?.context("pole edge missing face")?;
        let b=pointer(g,cur,&pair[1])?.context("pole edge missing face")?;
        ensure!((a==fi)!=(b==fi)&&faces.contains(&a)&&faces.contains(&b),"pole edge other face");
        let side=usize::from(b==fi);
        let ends=e.fields["m_firstAndLastEdgePnts"].as_array().context("pole endpoints")?;
        let inner=e.fields["m_interiorEdgePnts"].as_array().context("pole inner points")?;
        ensure!(ends.len()==2&&inner.len()<=128,"pole sample budget");
        let uv=std::iter::once(&ends[0]).chain(inner).chain(std::iter::once(&ends[1]))
            .map(|s|uv_point(&s["uv"][side])).collect::<Result<Vec<_>>>()?;
        out.push(uv);
        cur=pointer(g,cur,&e.fields["m_next"][side])?.context("pole null successor")?;
    }
    ensure!(out.len()==3,"pole loop must contain three edges");
    Ok(out)
}
fn area(a:UV,b:UV,c:UV)->f64 {
    ((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2.
}
fn uvclose(a:UV,b:UV)->bool {(a[0]-b[0]).abs()<=1e-15&&(a[1]-b[1]).abs()<=1e-15}
fn append_unique(out:&mut Vec<UV>,p:UV) {
    if !out.iter().any(|&q|uvclose(p,q)){out.push(p);}
}
fn vertex(surface:&ParametricSurface,v:&[f64],limits:&[[P;6];2],pole:P,uv:UV,flip:f64,
    ix:&mut BTreeMap<[u64;2],u32>,mesh:&mut ParametricMesh)->Result<u32>{
    let key=uv.map(|x|if x==0.{0}else{x.to_bits()});
    if let Some(&i)=ix.get(&key){return Ok(i);}
    ensure!(mesh.vertices.len()<1024,"pole vertex budget");
    let (p,n)=if uv[0]==0. {
        ensure!(uv[1]>=0.&&uv[1]<=1.,"pole outside measured limit");
        let j=usize::from(uv[1]>=v[1]);
        let t=(uv[1]-v[j])/(v[j+1]-v[j]);
        (pole,unit(bez(&limits[j],t))?)
    }else{(surface.evaluate(uv[0],uv[1])?,surface.normal(uv[0],uv[1])?)};
    ensure!(p.iter().chain(n.iter()).all(|x|x.is_finite()),"pole nonfinite mesh");
    let i=mesh.vertices.len() as u32;ix.insert(key,i);mesh.vertices.push(p);mesh.normals.push(mul(n,flip));Ok(i)
}
pub(super) fn face(g:&ObjectGraph,fi:usize)->Result<FaceMesh> {
    ensure!(active()&&fi==653,"pole scope");
    let f=&g.objects[fi];
    ensure!(f.class_name=="Face"&&f.fields["m_GInfo"]["m_tag"].as_i64()==Some(14),"pole face identity");
    let si=pointer(g,fi,&f.fields["m_pSurf"])?.context("pole surface")?;
    ensure!(g.objects[si].fields["m_constructedOK"].as_bool()==Some(true),"pole construction flag");
    let surface=ParametricSurface::read(g,si)?;
    let ParametricSurface::HermiteSurf{u,v,nodes,orient,envelope}= &surface else{anyhow::bail!("not Hermite");};
    ensure!(*orient&&u.len()==4&&v.len()==3&&u[0]==0.&&v[0]==0.&&v[2]==1.&&nodes.len()==12,"unmeasured pole source grid");
    let pole=nodes[0].point;
    for j in 0..3 {
        let n=nodes[j*4];
        ensure!(n.point.map(f64::to_bits)==pole.map(f64::to_bits)&&n.tangent[1]==[0.;3],"pole not exactly constant");
    }
    let limits:[[P;6];2]=std::array::from_fn(|j|normal_controls(net(u,v,nodes,0,j),u[1]-u[0],v[j+1]-v[j]));
    for c in limits.iter().flatten() {
        ensure!(c.iter().all(|x|x.is_finite())&&c[1]>1e-6&&c[0].abs()+c[2].abs()<0.1*c[1],"pole limit outside measured cone");
    }
    ensure!(l1(sub(limits[0][5],limits[1][0]))<=1e-16,"pole limit knot mismatch");
    // Read every saved edge station; classify exactly two isoparametric sides and the
    // third monotone bowed side. Never substitute a rectangle for the measured top.
    let U=u[3];let mut sides:[Option<Vec<f64>>;2]=[None,None];let mut top=None;
    for mut uv in raw_edges(g,fi)? {
        let mut possible=vec![];
        for (s,axis,fixed,maximum) in [(0,1,0.,U),(1,0,U,1.)] {
            let x:Vec<_>=uv.iter().map(|p|p[1-axis]).collect();
            let lo=x.iter().copied().fold(f64::INFINITY,f64::min);
            let hi=x.iter().copied().fold(f64::NEG_INFINITY,f64::max);
            let res=uv.iter().map(|p|(p[axis]-fixed).abs()).fold((hi-maximum).abs().max(lo.abs()),f64::max);
            if res<=EPS&&monotone(&x){possible.push((s,x,maximum));}
        }
        if possible.len()==1 {
            let (s,x,m)=possible.pop().unwrap();ensure!(sides[s].is_none(),"duplicate pole side");
            sides[s]=Some(x.into_iter().map(|a|a.clamp(0.,m)).collect());
        }else{
            ensure!(possible.is_empty()&&top.is_none(),"ambiguous bowed side");
            if uv[0][0]>uv.last().unwrap()[0]{uv.reverse();}
            let n=uv.len()-1;
            ensure!(uv[0][0].abs()<=EPS&&(uv[n][0]-U).abs()<=EPS
                &&(uv[0][1]-1.).abs()<=EPS&&(uv[n][1]-1.).abs()<=EPS
                &&uv.windows(2).all(|w|w[0][0]<w[1][0])
                &&uv.iter().all(|p|p[1]>=1.-EPS&&p[1]<=envelope[1][1]),"unmeasured bowed trim");
            uv[0]=[0.,1.];uv[n]=[U,1.];top=Some(uv);
        }
    }
    let lower=sides[0].take().context("pole lower trim")?;let right=sides[1].take().context("pole right trim")?;
    let top=top.context("pole bowed trim")?;
    let vmax=top.iter().map(|p|p[1]).fold(0.,f64::max);
    ensure!(vmax>1.&&vmax<=envelope[1][1],"pole upper trim envelope");
    let vcover=[v[0],v[1],vmax];let nu=[6,6,5];let nv=[3,4];
    let mut sag=0.0_f64;
    for i in 0..3 {for j in 0..2 {
        let du=u[i+1]-u[i];let dv=v[j+1]-v[j];
        let mut n=net(u,v,nodes,i,j);let width=vcover[j+1]-vcover[j];
        if j==1 {n=extend(n,width/dv);}
        let b=bounds(&n,du,width);let a=du/nu[i] as f64;let c=width/nv[j] as f64;
        sag=sag.max((a*a*b[0]+2.*a*c*b[2]+c*c*b[1])/8.);
    }}
    ensure!(sag.is_finite()&&sag<TARGET,"pole measured subdivision inadequate");
    let mut ug=stations(u,&nu,&lower);
    for &p in &top {if !ug.contains(&p[0]){ug.push(p[0]);}}
    ug.sort_by(f64::total_cmp);ug.dedup();
    let mut right=right;right.push(1.);
    let vg=stations(&vcover,&nv,&right);
    ensure!(ug.len()*vg.len()<2048,"pole grid budget");
    let flip=if f.fields["m_faceFlags_v9"].as_u64().context("pole flags")?&2==0{1.}else{-1.};
    let mut mesh=ParametricMesh{vertices:vec![],normals:vec![],triangles:vec![]};
    let mut ix=BTreeMap::new();let mut uv_area=0.;let mut omitted=0;
    for uw in ug.windows(2) {
        let seg=top.windows(2).find(|seg|seg[0][0]<=uw[0]&&uw[1]<=seg[1][0]).context("pole strip crosses trim knot")?;
        let top_at=|x:f64|if x==seg[0][0]{seg[0][1]}else if x==seg[1][0]{seg[1][1]}else{seg[0][1]+(seg[1][1]-seg[0][1])*(x-seg[0][0])/(seg[1][0]-seg[0][0])};
        let at=|p:UV|p[1]-top_at(p[0]);
        for vw in vg.windows(2) {
            let poly=[[uw[0],vw[0]],[uw[1],vw[0]],[uw[1],vw[1]],[uw[0],vw[1]]];
            let mut clipped=vec![];
            for k in 0..4 {
                let a=poly[k];let b=poly[(k+1)%4];let da=at(a);let db=at(b);
                if da<=0. {append_unique(&mut clipped,a);}
                if (da<0.&&db>0.)||(db<0.&&da>0.) {
                    // The intersection lies on a rectangle side. Construct the fixed side
                    // coordinate exactly, and preserve top endpoints at trim knots.
                    let t=da/(da-db);
                    let p=if a[0]==b[0]{[a[0],top_at(a[0])]}else{[a[0]+t*(b[0]-a[0]),a[1]]};
                    append_unique(&mut clipped,p);
                }
            }
            if clipped.len()<3 {continue;}
            for k in 1..clipped.len()-1 {
                let uv=[clipped[0],clipped[k],clipped[k+1]];
                let a=area(uv[0],uv[1],uv[2]);
                ensure!(a>=-1e-16,"pole UV winding");
                if a<=0. {continue;}
                uv_area+=a;
                let mut t=[0;3];
                for (i,&p) in uv.iter().enumerate(){t[i]=vertex(&surface,v,&limits,pole,p,flip,&mut ix,&mut mesh)?;}
                if flip<0.{t.swap(1,2);}
                let [x,y,z]=t.map(|q|mesh.vertices[q as usize]);
                let n=cross(sub(y,x),sub(z,x));
                if uv.iter().filter(|p|p[0]==0.).count()==2 {
                    ensure!(n==[0.;3],"pole triangle not intrinsically zero");omitted+=1;continue;
                }
                let n=unit(n)?;
                ensure!(t.iter().all(|&q|dot(n,mesh.normals[q as usize])>0.8),"pole triangle/corner normal mismatch");
                mesh.triangles.push(t);
            }
        }
    }
    let goal:f64=top.windows(2).map(|w|(w[1][0]-w[0][0])*(w[0][1]+w[1][1])/2.).sum();
    ensure!((uv_area-goal).abs()<=1e-12*goal,"pole UV coverage mismatch");
    ensure!(omitted==15&&mesh.triangles.len()==719,"pole tessellation differs from pinned M18 proof");
    let mut trim=vec![[0.,0.],[U,0.]];trim.extend(top.into_iter().rev());
    face_from_mesh(g,fi,trim,mesh)
}

