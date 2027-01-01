//! Directed interval certificate for the outer skin of the uncut extrusion
//! profile accepted by M57. No underside, shell area or solid volume claim.
use super::{I, Fv, ObjectGraph, Roof, point, edge_side, edge_faces,
    allowed_rect_side, eval_interval};
use anyhow::{Result, Context, ensure};
use std::collections::{BTreeMap, BTreeSet};

// Tighter numeric corroboration for the NetArea lane. This does not change
// the M57 projected-area eligibility. No curve evaluation outside node range.
const TRIM_TOL: f64 = 1e-12;
const PLANE_TOL_FT: f64 = 1e-10;
const MIN_X_SPEED: f64 = 1e-3; // already proved strictly by M57
const REL_WIDTH: f64 = 2e-6;
const MAX_DEPTH: usize = 16;
const MAX_LEAVES: usize = 32768;

type P = [I; 2];
type Curve = [P; 4];

fn finite(i: I) -> bool { i.0.is_finite() && i.1.is_finite() && i.0 <= i.1 }

fn square(i: I) -> I {
    let a=i.0.abs(); let b=i.1.abs();
    let low=if i.0<=0. && i.1>=0. { 0. } else { a.min(b) };
    let high=a.max(b);
    I((low*low).next_down().max(0.),(high*high).next_up())
}

fn norm(a: P, b: P) -> Result<I> {
    let s=square(a[0].sub(b[0])).add(square(a[1].sub(b[1])));
    ensure!(finite(s) && s.1 >= 0., "finite squared chord");
    let out=I(s.0.max(0.).sqrt().next_down().max(0.),s.1.sqrt().next_up());
    ensure!(finite(out),"finite chord");
    Ok(out)
}

fn split(c: Curve, d: [I;4]) -> ((Curve,[I;4]),(Curve,[I;4])) {
    let mid=|a:P,b:P| std::array::from_fn(|k|a[k].midpoint(b[k]));
    let p=mid(c[0],c[1]); let q=mid(c[1],c[2]); let r=mid(c[2],c[3]);
    let s=mid(p,q); let t=mid(q,r); let u=mid(s,t);
    let a=d[0].midpoint(d[1]); let b=d[1].midpoint(d[2]); let e=d[2].midpoint(d[3]);
    let f=a.midpoint(b); let g=b.midpoint(e); let h=f.midpoint(g);
    (([c[0],p,s,u],[d[0],a,f,h]),([u,t,r,c[3]],[h,g,e,d[3]]))
}

// A ruled patch with common transverse (x,z) rails has area integrand
// d(t)*hypot(x',z'). The y derivative cancels in the cross product even
// on the negative-v strip. d(t)>0 is enclosed by Bernstein controls.
// Chord and control-polygon arc lengths bound the exact cubic from below
// and above. Subdivision splits the cubic and d jointly.
fn bound(c: Curve, d: [I;4], tolerance:f64, depth:usize, leaves:&mut usize)->Result<I>{
    ensure!(c.iter().flatten().all(|x|finite(*x))&&d.iter().all(|x|finite(*x)&&x.0>0.) && tolerance.is_finite()&&tolerance>0.,"positive finite area controls");
    let sep=I(d.iter().map(|x|x.0).fold(f64::INFINITY,f64::min),
              d.iter().map(|x|x.1).fold(f64::NEG_INFINITY,f64::max));
    let chord=norm(c[0],c[3])?;
    let mut poly=I::x(0.);for p in c.windows(2){ poly=poly.add(norm(p[0],p[1])?); }
    let len=I(chord.0,poly.1);
    ensure!(finite(len) && len.0>=0.,"length enclosure");
    let area=len.mul(sep);
    ensure!(finite(area),"area enclosure");
    if (area.1-area.0).next_up()<=tolerance {
        *leaves=leaves.checked_add(1).context("area budget")?;
        ensure!(*leaves<=MAX_LEAVES,"area subdivision budget");
        return Ok(area);
    }
    ensure!(depth<MAX_DEPTH && *leaves<MAX_LEAVES,"area subdivision depth/budget");
    let ((a,b),(x,y))=split(c,d);
    let left=bound(a,b,tolerance*0.5,depth+1,leaves)?;
    let right=bound(x,y,tolerance*0.5,depth+1,leaves)?;
    Ok(left.add(right))
}

fn hermite(points:[f64;2], tangents:[f64;2], dt:I)->[I;4] {
    [I::x(points[0]), I::x(points[0]).add(dt.mul(I::x(tangents[0]))),
     I::x(points[1]).sub(dt.mul(I::x(tangents[1]))), I::x(points[1])]
}

fn area_for_native(a:&Fv,b:&Fv,r:&Roof,tolerance:f64)->Result<(I,I,I)>{
    let aa=a["m_NodeArray"].as_array().context("area nodes")?;
    let bb=b["m_NodeArray"].as_array().context("area nodes")?;
    ensure!(aa.len()==bb.len()&&(2..=16).contains(&aa.len()),"bounded paired top nodes");
    let [lo,hi]=point::<2>(&a["m_endParams"])?;
    ensure!([lo,hi]==point::<2>(&b["m_endParams"])?&&aa[0]["m_iParametr"].as_f64()==Some(lo)&&aa.last().unwrap()["m_iParametr"].as_f64()==Some(hi),"exact native top domain");
    let mut spans=Vec::new();
    for (p,q) in aa.iter().zip(bb) {
        let t=p["m_iParametr"].as_f64().context("area time")?;
        let v=point::<3>(&p["m_iPoint"])?;let w=point::<3>(&q["m_iPoint"])?;
        let m=point::<3>(&p["m_iTangent"])?;let n=point::<3>(&q["m_iTangent"])?;
        ensure!(t.is_finite()&&Some(t)==q["m_iParametr"].as_f64()&&[0,2].into_iter().all(|k|v[k].to_bits()==w[k].to_bits()&&m[k].to_bits()==n[k].to_bits()),"native area rail ownership");
        spans.push((t,v,w,m,n));
    }
    let mut sum=I::x(0.);let mut leaves=0;let mut speed=I::x(0.);
    let mut separation=I(f64::INFINITY,f64::NEG_INFINITY);
    for s in spans.windows(2){
        let(t,p,q,m,n)=s[0];let(u,x,y,j,k)=s[1];
        ensure!(u>t,"area time ordering");
        let dt=I::x(u).sub(I::x(t)).div(I::x(3.))?;
        let xc=hermite([p[0],x[0]],[m[0],j[0]],dt);
        let z=hermite([p[2],x[2]],[m[2],j[2]],dt);
        let y1=hermite([p[1],x[1]],[m[1],j[1]],dt);
        let y2=hermite([q[1],y[1]],[n[1],k[1]],dt);
        let d=std::array::from_fn(|i|y2[i].sub(y1[i]));
        // M57 independently requires the rails stay in the authored
        // parallel run planes. Repeat the stronger narrow check here.
        let y=r.shape.pts[0][1];let expected=[y+r.run,y+2.*r.run];
        for (controls,plane) in [(y1,expected[0]),(y2,expected[1])] {
            ensure!(controls.iter().all(|x|x.0>=plane-PLANE_TOL_FT&&x.1<=plane+PLANE_TOL_FT),"actual rail escapes tight authored run plane");
        }
        ensure!(d.iter().all(|x|x.0>r.run-PLANE_TOL_FT&&x.1<r.run+PLANE_TOL_FT),"area separation disagrees with authored run");
        let c=std::array::from_fn(|i|[xc[i],z[i]]);
        // All Hermite time derivative vectors lie in the convex hull
        // of these derivative controls. Bound their norms for any
        // in-domain trim strip, not by finite-difference sampling.
        for pair in c.windows(2) {
            let v=norm(pair[0],pair[1])?.div(dt)?;
            speed.1=speed.1.max(v.1);
        }
        separation.0=separation.0.min(d.iter().map(|x|x.0).fold(f64::INFINITY,f64::min));
        separation.1=separation.1.max(d.iter().map(|x|x.1).fold(f64::NEG_INFINITY,f64::max));
        sum=sum.add(bound(c,d,tolerance/(aa.len()-1) as f64,0,&mut leaves)?);
    }
    ensure!(finite(sum)&&sum.0>0.,"native canonical upper-skin enclosure");
    ensure!(finite(speed)&&speed.1>0.&&finite(separation)&&separation.0>0.,"bounded derivative/separation");
    Ok((sum,speed,separation))
}

fn area_for_authored(r:&Roof,tolerance:f64)->Result<I>{
    let s=&r.shape;let k=&s.knots;let n=s.pts.len();
    let coord=|axis:usize|s.pts.iter().map(|p|I::x(p[axis])).collect::<Vec<_>>();
    let deriv=|axis:usize|s.pts.windows(2).enumerate().map(|(i,w)|I::x(3.).mul(I::x(w[1][axis]).sub(I::x(w[0][axis]))).div(I::x(k[i+4]).sub(I::x(k[i+1])))).collect::<Result<Vec<_>>>();
    let p=[coord(0),coord(2)];let d=[deriv(0)?,deriv(2)?];let ks=&k[1..k.len()-1];
    let mut sum=I::x(0.);let mut leaves=0;
    for j in 3..n{
        let a=I::x(k[j]);let b=I::x(k[j+1]);let dt=b.sub(a).div(I::x(3.))?;
        let controls=|axis:usize|->Result<[I;4]>{
            let x=eval_interval(a,j,k,3,&p[axis])?;let y=eval_interval(b,j,k,3,&p[axis])?;
            let u=eval_interval(a,j-1,ks,2,&d[axis])?;let v=eval_interval(b,j-1,ks,2,&d[axis])?;
            Ok([x,x.add(dt.mul(u)),y.sub(dt.mul(v)),y])
        };
        let x=controls(0)?;let z=controls(1)?;
        sum=sum.add(bound(std::array::from_fn(|i|[x[i],z[i]]),[I::x(r.run);4],tolerance/(n-3) as f64,0,&mut leaves)?);
    }
    ensure!(finite(sum)&&sum.0>0.,"authored upper-skin enclosure");
    Ok(sum)
}

// The existing M57 graph proof establishes the entire rectangular top, one
// loop, four reciprocal straight side planes, no cuts or other top faces.
// For NetArea require additionally actual axis-aligned cap/run-plane
// witnesses, tight source UV rectangle residuals, and exact declared native
// node domain. We do not infer hidden curves from sparse stations.
fn check_trim(g:&ObjectGraph,face:usize,surf:usize,edges:&[usize],surfaces:&BTreeMap<usize,usize>,r:&Roof,a:&Fv,b:&Fv)->Result<I>{
    let c=g.objects[surf].fields["m_Envelope"]["m_corners"].as_array().context("area domain")?;
    ensure!(c.len()==2,"area envelope");
    let near=|a:f64,b:f64|(a-b).abs()<=TRIM_TOL;
    let lo=point::<2>(&c[0])?;let hi=point::<2>(&c[1])?;
    ensure!(near(lo[0],0.)&&near(lo[1],-1.)&&near(hi[0],1.)&&near(hi[1],0.),"tight canonical area envelope");
    let start=r.shape.pts[0];let end=*r.shape.pts.last().context("last authored point")?;
    let native_endpoints=|f:&Fv|->Result<[f64;2]>{
        let v=f["m_NodeArray"].as_array().context("trim rail nodes")?;
        let lo=point::<3>(&v.first().context("trim rail start")?["m_iPoint"])?[0];
        let hi=point::<3>(&v.last().context("trim rail end")?["m_iPoint"])?[0];
        Ok([lo,hi])
    };
    let xa=native_endpoints(a)?;let xb=native_endpoints(b)?;
    let mut labels=BTreeSet::new();let mut yplanes=[None;2];
    for &e in edges{
        let side=edge_side(g,e,face)?;let fs=edge_faces(g,e)?;
        let p=&g.objects[*surfaces.get(&fs[1-side]).context("neighbor plane")?];
        ensure!(p.class_name=="Plane","area neighbor plane");
        let f=&g.objects[e].fields;
        let ends=f["m_firstAndLastEdgePnts"].as_array().context("area edge ends")?;
        let stations=f["m_interiorEdgePnts"].as_array().context("area stations")?;
        ensure!(ends.len()==2&&stations.len()<=512,"bounded area trim stations");
        let a=point::<2>(&ends[0]["uv"][side])?;let b=point::<2>(&ends[1]["uv"][side])?;
        let(fixed,constant,label)=allowed_rect_side(a,b)?;
        ensure!(labels.insert(label),"duplicate area side");
        let v=1-fixed;let l=if v==0{0.}else{-1.};let h=l+1.;
        ensure!(near(a[v].min(b[v]),l)&&near(a[v].max(b[v]),h),"tight whole edge");
        for station in std::iter::once(&ends[0]).chain(stations).chain(std::iter::once(&ends[1])){
            let uv=point::<2>(&station["uv"][side])?;
            ensure!(near(uv[fixed],constant)&&uv[v]>=l-TRIM_TOL&&uv[v]<=h+TRIM_TOL,"area edge leaves nominal rectangle");
        }
        let origin=point::<3>(&p.fields["m_origin"])?;
        let u=point::<3>(&p.fields["m_xVec"])?;
        let v=point::<3>(&p.fields["m_yVec"])?;
        let (axis,coord)=match label{0=>(0,end[0]),1=>(0,start[0]),2=>(1,start[1]),3=>(1,start[1]+r.run),_=>unreachable!()};
        // u=0 is authored LAST x; native reversed orientation. The run
        // strip v=-1..0 is authored y..y+run.
        ensure!(u[axis]==0.&&v[axis]==0.&&(origin[axis]-coord).abs()<=PLANE_TOL_FT,"area side/cap plane does not corroborate authored bounds");
        if label>=2 { yplanes[label-2]=Some(origin[axis]); }
        else {
            ensure!((origin[axis]-xa[label]).abs()<=PLANE_TOL_FT&&(origin[axis]-xb[label]).abs()<=PLANE_TOL_FT,"actual native cap/endpoint mismatch");
        }
    }
    ensure!(labels.len()==4,"complete area planes");
    let width=I::x(yplanes[1].context("upper run plane")?).sub(I::x(yplanes[0].context("lower run plane")?));
    ensure!(finite(width)&&width.0>0.,"positive actual run");Ok(width)
}

pub(super) fn certificate(g:&ObjectGraph,face:usize,surf:usize,edges:&[usize],surfaces:&BTreeMap<usize,usize>,r:&Roof,a:&Fv,b:&Fv)->Result<[f64;2]>{
    let width=check_trim(g,face,surf,edges,surfaces,r,a,b)?;
    let projected=(r.shape.pts.last().unwrap()[0]-r.shape.pts[0][0])*r.run;
    ensure!(projected.is_finite()&&projected>0.,"positive projected area");
    let tolerance=projected*REL_WIDTH*0.5;
    let (native,speed,separation)=area_for_native(a,b,r,tolerance)?;
    // In-plane cap rounding may clip the exact node interval. The
    // monotonic x proof bounds any *in-domain* end strip in time by
    // dx / min |x'|. The tiny normalized UV residuals provide another
    // conservative strip allowance. No endpoint extrapolation.
    let t=point::<2>(&a["m_endParams"])?;
    let trim_time=I::x(2.*PLANE_TOL_FT).div(I::x(MIN_X_SPEED))?
        .add(I::x(2.*TRIM_TOL).mul(I::x(t[1]).sub(I::x(t[0]))));
    let y_width=I::x(width.1.max(separation.1));
    let clip=trim_time.mul(speed).mul(y_width);
    // Exact axis plane separation rather than assuming v is literal -1..0
    // on either edge. Multiply the native weighted area by a conservative
    // bound for physical run-plane width / local separation.
    let physical=native.mul(width.div(separation)?);
    let native=I((native.0.min(physical.0)-clip.1).next_down(),
                 (native.1.max(physical.1)+clip.1).next_up());
    let authored=area_for_authored(r,tolerance)?;
    // Separate continuous authored and actual saved top profiles. The
    // native top rectangle has tiny UV/plane residuals (numeric witness,
    // not authority for extrapolation). Do not extend the spline. Allow
    // only the common bounded complete-authored-span measurement.
    ensure!(native.0<=authored.1&&authored.0<=native.1,"authored and native area envelopes disagree");
    let lo=native.0.min(authored.0);let hi=native.1.max(authored.1);
    ensure!(lo>=projected*(1.-1e-8)&&hi>=lo&&(hi-lo).next_up()<=projected*REL_WIDTH,"bounded common surface area");
    Ok([lo,hi])
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn straight_and_weighted_exact(){
        let c=std::array::from_fn(|i|[I::x(i as f64),I::x(0.)]);let mut leaves=0;
        let a=bound(c,[I::x(4.);4],1e-9,0,&mut leaves).unwrap();assert!(a.0<=12.&&a.1>=12.&&a.1-a.0<1e-9);
        let mut leaves=0;let a=bound(c,[I::x(1.),I::x(2.),I::x(3.),I::x(4.)],1e-3,0,&mut leaves).unwrap();
        assert!(a.0<=7.5&&a.1>=7.5&&a.1-a.0<=1.001e-3);
    }
    #[test]
    fn cubic_refined_against_known_smooth_arc(){
        // Bezier (t, t²), independent exact antiderivative.
        let c=[[I::x(0.),I::x(0.)],[I::x(1.).div(I::x(3.)).unwrap(),I::x(0.)],[I::x(2.).div(I::x(3.)).unwrap(),I::x(1.).div(I::x(3.)).unwrap()],[I::x(1.),I::x(1.)]];
        let expect=5f64.sqrt()/2.+2f64.asinh()/4.;
        let mut leaves=0;let a=bound(c,[I::x(1.);4],1e-6,0,&mut leaves).unwrap();
        assert!(a.0<=expect&&a.1>=expect&&a.1-a.0<=1.001e-6);
    }
    #[test]
    fn refusals(){
        let c=std::array::from_fn(|i|[I::x(i as f64),I::x(0.)]);
        assert!(bound(c,[I::x(0.);4],1e-6,0,&mut 0).is_err());
        assert!(bound(c,[I::x(-1.);4],1e-6,0,&mut 0).is_err());
        assert!(bound(c,[I::x(f64::NAN);4],1e-6,0,&mut 0).is_err());
        assert!(bound(c,[I::x(1.);4],1e-30,MAX_DEPTH,&mut 0).is_err());
        let mut leaves=MAX_LEAVES;assert!(bound(c,[I::x(1.);4],1e-6,0,&mut leaves).is_err());
    }
}
