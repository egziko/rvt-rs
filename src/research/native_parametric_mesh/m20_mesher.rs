//! Scoped native trim meshing. No writer admission, quantity or solid claim.
//! The caller must establish exact current owner and selected carrier scope.
use super::{m20_trim, ParametricMesh, face_from_mesh};
use crate::graph_value::Fv;
use crate::native_parameters::ObjectGraph;
use crate::native_parametric_surface::ParametricSurface;
use crate::native_saved_mesh::{FaceMesh,pointer};
use crate::vector_math::{cross,dot,distance,sub};
use anyhow::{Context,Result,ensure};
use std::collections::{BTreeMap,BTreeSet};
type UV=[f64;2];
type XYZ=[f64;3];
const SAG_FT:f64=0.0005;
const MAX_TRIANGLES:usize=200_000;
const MAX_CELLS:usize=65_536;
const MAX_BOUNDARY:usize=4096;
const MAX_WORK:usize=50_000_000;

fn point<const N:usize>(v:&Fv)->Result<[f64;N]>{
    let a=v.as_array().context("M20 surface point")?;
    ensure!(a.len()==N,"M20 point dimension");
    let mut p=[0.;N];for (i,x) in a.iter().enumerate(){p[i]=x.as_f64().context("M20 point coordinate")?;}
    ensure!(p.iter().all(|x|x.is_finite()&&x.abs()<1e8),"M20 invalid point");Ok(p)
}
fn unit(p:XYZ)->Result<XYZ>{
    let n=p[0].hypot(p[1]).hypot(p[2]);
    ensure!(n.is_finite()&&n>1e-12,"M20 singular normal");Ok(p.map(|x|x/n))
}
fn add(a:XYZ,b:XYZ)->XYZ{std::array::from_fn(|i|a[i]+b[i])}
fn mul(a:XYZ,t:f64)->XYZ{a.map(|x|x*t)}
#[derive(Debug)]
pub(super) enum Surface{
    Plane{origin:XYZ,x:XYZ,y:XYZ,normal:XYZ},
    Cylinder{center:XYZ,x:XYZ,y:XYZ,z:XYZ,radius:f64,env:[[f64;2];2],orient:bool},
    Parametric{surface:ParametricSurface,flip:bool},
}
impl Surface{
    pub(super) fn read(g:&ObjectGraph,fi:usize)->Result<Self>{
        let f=g.objects.get(fi).context("M20 face")?;ensure!(f.class_name=="Face","M20 not face");
        let si=pointer(g,fi,&f.fields["m_pSurf"])?.context("M20 missing surface")?;
        let s=g.objects.get(si).context("M20 surface index")?;let o=&s.fields;
        let flip=f.fields["m_faceFlags_v9"].as_u64().context("M20 face flags")?&2!=0;
        let orient=o["m_orientFlag"].as_bool().context("M20 orientation")? ^ flip;
        match s.class_name.as_str(){
            "Plane"=>{
                let x=point::<3>(&o["m_xVec"])?;let y=point::<3>(&o["m_yVec"])?;
                let normal=mul(unit(cross(x,y))?,if orient{1.}else{-1.});
                Ok(Self::Plane{origin:point(&o["m_origin"])?,x,y,normal})
            }
            "CylSurf"=>{
                let x=point::<3>(&o["m_xVec"])?;let y=point::<3>(&o["m_yVec"])?;let z=point::<3>(&o["m_zVec"])?;
                for k in [x,y,z]{ensure!((dot(k,k)-1.).abs()<1e-8,"M20 cylinder basis norm");}
                ensure!(dot(x,y).abs()<1e-8&&dot(x,z).abs()<1e-8&&dot(y,z).abs()<1e-8,"M20 cylinder basis");
                let radius=o["m_radius"].as_f64().context("M20 cylinder radius")?;
                ensure!(radius.is_finite()&&radius>0.,"M20 radius");
                let e=o["m_Envelope"]["m_corners"].as_array().context("M20 cylinder envelope")?;
                ensure!(e.len()==2,"M20 envelope corners");let env=[point::<2>(&e[0])?,point::<2>(&e[1])?];
                ensure!(env[0][0]<=env[1][0]&&env[0][1]<=env[1][1],"M20 reversed envelope");
                Ok(Self::Cylinder{center:point(&o["m_center"])?,x,y,z,radius,env,orient})
            }
            "HermiteSurf"|"RuledSurf"|"SurfRev"|"ConeSurf"=>Ok(Self::Parametric{surface:ParametricSurface::read(g,si)?,flip}),
            _=>anyhow::bail!("M20 unsupported surface {}",s.class_name),
        }
    }
    pub(super) fn bounds(&self)->Option<[[f64;2];2]>{
        match self{Self::Plane{..}=>None,Self::Cylinder{env,..}=>Some(*env),Self::Parametric{surface,..}=>Some(surface.bounds())}
    }
    pub(super) fn knots(&self)->[Vec<f64>;2]{
        match self{
            Self::Parametric{surface:ParametricSurface::HermiteSurf{u,v,..},..}=>[u.clone(),v.clone()],
            Self::Parametric{surface:ParametricSurface::RuledSurf{profile1,profile2,..},..}=>{
                let mut u=vec![0.,1.];for p in [profile1,profile2]{let r=p.range();u.extend(p.native_knots().into_iter().map(|t|(t-r[0])/(r[1]-r[0])));}
                u.sort_by(f64::total_cmp);u.dedup();[u,vec![]]
            }
            Self::Parametric{surface:ParametricSurface::SurfRev{profile,..},..}=>[vec![],profile.native_knots()],
            _=>[vec![],vec![]],
        }
    }
    pub(super) fn evaluate(&self,u:f64,v:f64)->Result<XYZ>{
        ensure!(u.is_finite()&&v.is_finite(),"M20 nonfinite UV");
        if let Some(e)=self.bounds(){ensure!(u>=e[0][0]-1e-9&&u<=e[1][0]+1e-9&&v>=e[0][1]-1e-9&&v<=e[1][1]+1e-9,"M20 UV outside envelope");}
        let p=match self{
            Self::Plane{origin,x,y,..}=>add(*origin,add(mul(*x,u),mul(*y,v))),
            Self::Cylinder{center,x,y,z,radius,..}=>add(*center,add(mul(add(mul(*x,u.cos()),mul(*y,u.sin())),*radius),mul(*z,v))),
            Self::Parametric{surface,..}=>surface.evaluate(u,v)?,
        };ensure!(p.iter().all(|x|x.is_finite()&&x.abs()<1e8),"M20 nonfinite source coordinate");Ok(p)
    }
    pub(super) fn normal(&self,u:f64,v:f64)->Result<XYZ>{
        match self{
            Self::Plane{normal,..}=>Ok(*normal),
            Self::Cylinder{x,y,z,radius,orient,..}=>{
                let tu=mul(add(mul(*x,-u.sin()),mul(*y,u.cos())),*radius);
                Ok(mul(unit(cross(tu,*z))?,if *orient{1.}else{-1.}))
            }
            Self::Parametric{surface,flip}=>Ok(mul(surface.normal(u,v)?,if *flip{-1.}else{1.})),
        }
    }
}
fn area2(a:UV,b:UV,c:UV)->f64{(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])}
fn ring_area(a:&[UV])->f64{a.iter().zip(a.iter().cycle().skip(1)).take(a.len()).map(|(p,q)|p[0]*q[1]-p[1]*q[0]).sum::<f64>()*0.5}
fn key(p:UV)->[u64;2]{p.map(|x|if x==0.{0}else{x.to_bits()})}
fn equal(p:UV,q:UV)->bool{p==q}
fn inside(poly:&[UV],p:UV)->bool{
    let mut inside=false;
    for (&a,&b) in poly.iter().zip(poly.iter().cycle().skip(1)).take(poly.len()){
        if (a[1]>p[1])!=(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]{inside=!inside}
    }inside
}
fn segment_distance(p:UV,a:UV,b:UV)->f64{
    let d=[b[0]-a[0],b[1]-a[1]];let l=d[0]*d[0]+d[1]*d[1];let t=if l>0.{((p[0]-a[0])*d[0]+(p[1]-a[1])*d[1])/l}else{0.};
    (p[0]-a[0]-t.clamp(0.,1.)*d[0]).hypot(p[1]-a[1]-t.clamp(0.,1.)*d[1])
}
fn inside_or_boundary(poly:&[UV],p:UV)->bool{
    inside(poly,p)||poly.iter().zip(poly.iter().cycle().skip(1)).take(poly.len()).any(|(&a,&b)|segment_distance(p,a,b)<=1e-12)
}
fn valid_region(rings:&[Vec<UV>],p:UV)->bool{
    inside_or_boundary(&rings[0],p)&&!rings[1..].iter().any(|r|inside(r,p)&&r.iter().zip(r.iter().cycle().skip(1)).take(r.len()).all(|(&a,&b)|segment_distance(p,a,b)>1e-12))
}
fn midpoint(a:UV,b:UV)->UV{[a[0].midpoint(b[0]),a[1].midpoint(b[1])]}
fn initial_triangles(rings:&[Vec<UV>])->Result<(Vec<[UV;3]>,f64)>{
    let mut p=vec![];let mut holes=vec![];
    for (i,r) in rings.iter().enumerate(){ensure!(r.len()>=3,"M20 short ring");if i>0{holes.push(p.len());}p.extend(r.iter().copied());}
    ensure!(p.len()<=MAX_BOUNDARY,"M20 boundary budget");
    let area=ring_area(&rings[0]).abs()-rings[1..].iter().map(|r|ring_area(r).abs()).sum::<f64>();
    ensure!(area>1e-14,"M20 empty/invalid trim area");
    let mut flat=vec![];earcut::Earcut::new().earcut(p.iter().copied(),&holes,&mut flat);
    ensure!(!flat.is_empty()&&flat.len()%3==0&&flat.iter().all(|&i|i<p.len()),"M20 earcut failure");
    let mut tris=Vec::with_capacity(flat.len()/3);
    for t in flat.chunks_exact(3){
        let mut a=[t[0],t[1],t[2]];
        let s=area2(p[a[0]],p[a[1]],p[a[2]]);
        ensure!(s.is_finite(),"M20 nonfinite UV triangle");
        if s==0.{continue} if s<0.{a.swap(1,2)} tris.push(a);
    }
    // Earcut may discard an original collinear boundary station. Restore it only
    // to the exact boundary where it belongs; never fit or drop a distinct station.
    let mut used:BTreeSet<[u64;2]>=tris.iter().flatten().map(|&i|key(p[i])).collect();
    for (index,&q) in p.iter().enumerate(){
        if used.contains(&key(q)){continue}
        let mut edges=BTreeMap::<(usize,usize),Vec<(usize,usize)>>::new();
        for (ti,t) in tris.iter().enumerate(){for e in 0..3{
            let a=t[e];let b=t[(e+1)%3];edges.entry((a.min(b),a.max(b))).or_default().push((ti,e));
        }}
        let candidates:Vec<_>=edges.iter().filter_map(|(&(a,b),s)|{
            if s.len()!=1||equal(q,p[a])||equal(q,p[b]){return None}
            let a=p[a];let b=p[b];let d=[b[0]-a[0],b[1]-a[1]];let ll=d[0]*d[0]+d[1]*d[1];
            let t=((q[0]-a[0])*d[0]+(q[1]-a[1])*d[1])/ll;
            (t>0.&&t<1.&&segment_distance(q,a,b)<=1e-12).then_some(s[0])
        }).collect();
        ensure!(candidates.len()==1,"M20 omitted or ambiguous native boundary station");
        let (ti,e)=candidates[0];let t=tris[ti];let a=t[e];let b=t[(e+1)%3];let c=t[(e+2)%3];
        ensure!(area2(p[a],q,p[c])>0.&&area2(q,p[b],p[c])>0.,"M20 invalid station split");
        tris[ti]=[a,index,c];tris.push([index,b,c]);used.insert(key(q));
    }
    let out:Vec<_>=tris.iter().map(|t|t.map(|i|p[i])).collect();
    let actual=out.iter().map(|t|area2(t[0],t[1],t[2])*0.5).sum::<f64>();
    ensure!((actual-area).abs()<=1e-12_f64.max(area*1e-9),"M20 initial trimmed area mismatch");
    // All centers and edge midpoints must lie in the declared shell with no holes.
    for [a,b,c] in &out{
        let center=[(a[0]+b[0]+c[0])/3.,(a[1]+b[1]+c[1])/3.];
        ensure!([center,midpoint(*a,*b),midpoint(*b,*c),midpoint(*c,*a)].into_iter().all(|q|valid_region(rings,q)),"M20 triangulation outside trim");
    }
    Ok((out,area))
}
// Convex clipping uses deterministic endpoint ordering so neighboring triangles
// calculate the same cut vertex. Original inside corners preserved exactly.
fn clip(poly:&[UV],axis:usize,at:f64,is_lower:bool)->Vec<UV>{
    if poly.is_empty(){return vec![]}
    let inside=|p:UV|if is_lower{p[axis]>=at}else{p[axis]<=at};
    let mut out=vec![];for (&a,&b) in poly.iter().zip(poly.iter().cycle().skip(1)).take(poly.len()){
        if inside(a){out.push(a);}
        if inside(a)!=inside(b)&&a[axis]!=at&&b[axis]!=at{
            let (a,b)=if a[axis]<b[axis]{(a,b)}else{(b,a)};
            let t=(at-a[axis])/(b[axis]-a[axis]);let mut q=a;
            q[axis]=at;q[1-axis]=a[1-axis]+t*(b[1-axis]-a[1-axis]);out.push(q);
        }
    }
    out.dedup_by(|a,b|*a==*b);
    if out.len()>1&&out.first()==out.last(){out.pop();}
    out
}
fn clip_grid(initial:&[[UV;3]],axes:[&[f64];2],expected_area:f64)->Result<Vec<[UV;3]>>{
    let [xs,ys]=axes;ensure!((xs.len()-1).saturating_mul(ys.len()-1)<=MAX_CELLS,"M20 grid budget");
    let mut out=vec![];let mut work=0usize;
    for t in initial{
        let lo=[0,1].map(|j|t.iter().map(|p|p[j]).fold(f64::INFINITY,f64::min));
        let hi=[0,1].map(|j|t.iter().map(|p|p[j]).fold(f64::NEG_INFINITY,f64::max));
        let bounds=|ax:&[f64],i:usize|{
            let left=ax.partition_point(|v|*v<=lo[i]).saturating_sub(1).min(ax.len()-2);
            let right=ax.partition_point(|v|*v<hi[i]).min(ax.len()-1);
            left..right
        };
        for i in bounds(xs,0){
            let piece=clip(&clip(t,0,xs[i],true),0,xs[i+1],false);
            if piece.len()<3{continue}
            for j in bounds(ys,1){
                work=work.saturating_add(1);ensure!(work<=MAX_WORK,"M20 clipping work budget");
                let p=clip(&clip(&piece,1,ys[j],true),1,ys[j+1],false);
                if p.len()<3{continue}
                for k in 1..p.len()-1{
                    let a=area2(p[0],p[k],p[k+1]);
                    ensure!(a>=-1e-14,"M20 inverted clipped UV triangle");
                    if a>0.{out.push([p[0],p[k],p[k+1]])}
                }
                ensure!(out.len()<=MAX_TRIANGLES,"M20 triangle budget");
            }
        }
    }
    let a=out.iter().map(|t|area2(t[0],t[1],t[2])*0.5).sum::<f64>();
    ensure!(!out.is_empty()&&(a-expected_area).abs()<=1e-12_f64.max(expected_area*1e-9),"M20 clipped area mismatch");
    Ok(out)
}
// The compact path changes only cells proved to be entirely within the
// original trim and untouched by every authored boundary segment. Partial
// cells retain the original clipping triangles. Grid interfaces next to
// partial cells preserve all exact clipped vertices on that side.
fn clip_grid_compact(initial:&[[UV;3]],rings:&[Vec<UV>],axes:[&[f64];2],expected_area:f64)->Result<Option<Vec<[UV;3]>>>{
    let [xs,ys]=axes;
    let nx=xs.len()-1;let ny=ys.len()-1;
    ensure!(nx.saturating_mul(ny)<=MAX_CELLS,"M21 grid budget");
    let ci=|i:usize,j:usize|i*ny+j;
    let mut full=vec![true;nx*ny];
    let mut work=0usize;
    let boundary_points=rings.iter().map(Vec::len).sum::<usize>();
    let axis_cells=|ax:&[f64],lo:f64,hi:f64|{
        // Inclusive intersection with each closed grid cell. A cell whose
        // AABB merely touches the trim segment is conservatively excluded.
        let left=ax.partition_point(|v|*v<lo).saturating_sub(1).min(ax.len()-2);
        let right=ax.partition_point(|v|*v<=hi).min(ax.len()-1);
        left..right
    };
    for r in rings {
        for (&a,&b) in r.iter().zip(r.iter().cycle().skip(1)).take(r.len()){
            for i in axis_cells(xs,a[0].min(b[0]),a[0].max(b[0])){
                for j in axis_cells(ys,a[1].min(b[1]),a[1].max(b[1])){
                    work=work.saturating_add(1);ensure!(work<=MAX_WORK,"M21 classification work budget");
                    full[ci(i,j)]=false;
                }
            }
        }
    }
    for i in 0..nx{for j in 0..ny{
        if full[ci(i,j)]{
            work=work.saturating_add(boundary_points);ensure!(work<=MAX_WORK,"M21 membership work budget");
            let m=[xs[i].midpoint(xs[i+1]),ys[j].midpoint(ys[j+1])];
            // No trim edge's closed bounding rectangle intersects the cell.
            // Membership cannot change within that connected rectangle.
            full[ci(i,j)]=inside(&rings[0],m)&&!rings[1..].iter().any(|r|inside(r,m));
        }
    }}
    if !full.iter().any(|&x|x){return Ok(None)}
    let mut partial=vec![Vec::<[UV;3]>::new();nx*ny];
    let mut count=0usize;let mut old_full_count=0usize;let mut compact_full_count=0usize;
    for t in initial{
        let lo=[0,1].map(|j|t.iter().map(|p|p[j]).fold(f64::INFINITY,f64::min));
        let hi=[0,1].map(|j|t.iter().map(|p|p[j]).fold(f64::NEG_INFINITY,f64::max));
        let bounds=|ax:&[f64],i:usize|{
            let left=ax.partition_point(|v|*v<=lo[i]).saturating_sub(1).min(ax.len()-2);
            let right=ax.partition_point(|v|*v<hi[i]).min(ax.len()-1);
            left..right
        };
        for i in bounds(xs,0){
            let piece=clip(&clip(t,0,xs[i],true),0,xs[i+1],false);
            if piece.len()<3{continue}
            for j in bounds(ys,1){
                work=work.saturating_add(1);ensure!(work<=MAX_WORK,"M21 clipping work budget");
                let p=clip(&clip(&piece,1,ys[j],true),1,ys[j+1],false);
                if p.len()<3{continue}
                for k in 1..p.len()-1{
                    let a=area2(p[0],p[k],p[k+1]);
                    ensure!(a>=-1e-14,"M21 inverted clipped UV triangle");
                    if a>0.{
                        if full[ci(i,j)]{old_full_count+=1;}
                        else{partial[ci(i,j)].push([p[0],p[k],p[k+1]]);count+=1;}
                    }
                }
                ensure!(count.saturating_add(old_full_count)<=MAX_TRIANGLES,"M21 original triangle budget");
            }
        }
    }
    let mut out=Vec::new();
    for i in 0..nx{for j in 0..ny{
        if !full[ci(i,j)]{continue}
        let mut r=Vec::new();
        let corners=[[xs[i],ys[j]],[xs[i+1],ys[j]],[xs[i+1],ys[j+1]],[xs[i],ys[j+1]]];
        let neighbors=[
            j.checked_sub(1).map(|q|(i,q)),(i+1<nx).then_some((i+1,j)),
            (j+1<ny).then_some((i,j+1)),i.checked_sub(1).map(|q|(q,j))];
        for k in 0..4 {
            let a=corners[k];let b=corners[(k+1)%4];r.push(a);
            let axis=k%2;let fixed=1-axis;
            if let Some((ni,nj))=neighbors[k]{
                if full[ci(ni,nj)]{continue}
                let lo=a[axis].min(b[axis]);let hi=a[axis].max(b[axis]);let at=a[fixed];
                let side=&partial[ci(ni,nj)];
                // A proved interior cell implies its entire neighboring
                // side must be covered. Require exact corner witnesses and
                // preserve every partial-cell vertex strictly within it.
                work=work.saturating_add(side.len().saturating_mul(3));ensure!(work<=MAX_WORK,"M21 interface work budget");
                let mut side_edges=BTreeSet::<(u64,u64)>::new();
                let scalar_key=|x:f64|if x==0.{0}else{x.to_bits()};
                for t in side {
                    for e in 0..3 {
                        let p=t[e];let q=t[(e+1)%3];
                        if p[fixed]!=at||q[fixed]!=at||p[axis]==q[axis]{continue}
                        ensure!(p[axis]>=lo&&p[axis]<=hi&&q[axis]>=lo&&q[axis]<=hi,"M21 partial side outside grid");
                        // Partial triangles are CCW. Their side direction
                        // must be opposite the new full-cell boundary.
                        ensure!((p[axis]<q[axis])!=(a[axis]<b[axis]),"M21 reversed partial-cell side");
                        let edge=(scalar_key(p[axis].min(q[axis])),scalar_key(p[axis].max(q[axis])));
                        ensure!(side_edges.insert(edge),"M21 duplicate partial-cell side");
                    }
                }
                let mut points:Vec<f64>=side.iter().flatten().filter(|p|p[fixed]==at&&p[axis]>=lo&&p[axis]<=hi)
                    .map(|p|p[axis]).collect();
                points.sort_by(f64::total_cmp);points.dedup();
                ensure!(points.first()==Some(&lo)&&points.last()==Some(&hi),"M21 partial-cell corner witness");
                ensure!(side_edges.len()==points.len()-1&&points.windows(2).all(|p|side_edges.contains(&(scalar_key(p[0]),scalar_key(p[1])))),"M21 partial-cell side partition");
                if a[axis]>b[axis]{points.reverse();}
                for v in points.into_iter().filter(|v|*v>lo&&*v<hi){
                    let mut p=a;p[axis]=v;r.push(p);
                }
            }else{anyhow::bail!("M21 interior reaches outer grid edge")}
        }
        let t=if r.len()==4 {vec![[r[0],r[1],r[2]],[r[0],r[2],r[3]]]}else{
            // Each rectangle side is exactly axis aligned. Fan from an
            // interior center retains every interface station and gives
            // one positive UV triangle per side segment.
            let center=[xs[i].midpoint(xs[i+1]),ys[j].midpoint(ys[j+1])];
            let t:Vec<_>=r.iter().zip(r.iter().cycle().skip(1)).take(r.len()).map(|(&a,&b)|[center,a,b]).collect();
            ensure!(t.iter().all(|t|area2(t[0],t[1],t[2])>0.),"M21 invalid interior fan");
            t
        };
        count+=t.len();compact_full_count+=t.len();ensure!(count<=MAX_TRIANGLES,"M21 triangle budget");
        out.extend(t);
    }}
    if compact_full_count>=old_full_count{return Ok(None)}
    for t in partial{out.extend(t)}
    let a=out.iter().map(|t|area2(t[0],t[1],t[2])*0.5).sum::<f64>();
    ensure!(!out.is_empty()&&(a-expected_area).abs()<=1e-12_f64.max(expected_area*1e-9),"M21 compact area mismatch");
    Ok(Some(out))
}

// Exact expansion recomputation for tiny 3D cross products in the bounded
// binary64 source coordinates. No length/area tolerance culling.
fn two_sum(a:f64,b:f64)->(f64,f64){let x=a+b;let bv=x-a;let y=(a-(x-bv))+(b-bv);(x,y)}
fn grow(e:&mut Vec<f64>,mut q:f64){let mut next=Vec::with_capacity(e.len()+1);for &a in e.iter(){let (x,y)=two_sum(q,a);if y!=0.{next.push(y)}q=x;}if q!=0.{next.push(q)}*e=next;}
fn exact_diff(a:f64,b:f64)->[f64;2]{let (hi,lo)=two_sum(a,-b);[lo,hi]}
fn exact_cross(a:XYZ,b:XYZ,c:XYZ)->XYZ{
    let d:[[_;2];3]=std::array::from_fn(|i|exact_diff(b[i],a[i]));
    let e:[[_;2];3]=std::array::from_fn(|i|exact_diff(c[i],a[i]));
    std::array::from_fn(|k|{
        let i=(k+1)%3;let j=(k+2)%3;let mut x=vec![];
        for (s,p,q) in [(1.,d[i],e[j]),(-1.,d[j],e[i])]{for a in p{for b in q{
            let hi=a*b;let lo=a.mul_add(b,-hi);grow(&mut x,s*lo);grow(&mut x,s*hi);
        }}}
        let v=x.iter().sum::<f64>();if v==0.{x.last().copied().unwrap_or(0.)}else{v}
    })
}
fn triangulate(surface:&Surface,rings:&[Vec<UV>])->Result<ParametricMesh>{
    ensure!(!rings.is_empty()&&rings.len()<=64,"M20 no trim/loop budget");
    let lo:[f64;2]=std::array::from_fn(|i|rings.iter().flatten().map(|p|p[i]).fold(f64::INFINITY,f64::min));
    let hi:[f64;2]=std::array::from_fn(|i|rings.iter().flatten().map(|p|p[i]).fold(f64::NEG_INFINITY,f64::max));
    let sc=[hi[0]-lo[0],hi[1]-lo[1]];ensure!(sc.iter().all(|x|x.is_finite()&&*x>0.),"M20 invalid trim bounds");
    let normalizer=|p:UV|->UV{std::array::from_fn(|i|((p[i]-lo[i])/sc[i]).clamp(0.,1.))};
    let uv=|p:UV|->UV{std::array::from_fn(|i|if p[i]==0.{lo[i]}else if p[i]==1.{hi[i]}else{p[i].mul_add(sc[i],lo[i])})};
    let nr:Vec<Vec<UV>>=rings.iter().map(|r|r.iter().map(|&p|normalizer(p)).collect()).collect();
    let (tri,area)=initial_triangles(&nr)?;
    let knots=surface.knots();
    const BARY:[[f64;3];7]=[[0.5,0.5,0.],[0.5,0.,0.5],[0.,0.5,0.5],[1./3.,1./3.,1./3.],[0.5,0.25,0.25],[0.25,0.5,0.25],[0.25,0.25,0.5]];
    for n in [1,2,4,8,16,32,64,128]{
        let axes:[Vec<f64>;2]=std::array::from_fn(|i|{
            // Algorithm-created regular cuts must not form a micro-strip
            // beside an authored knot or UV station due to roundoff. Omit
            // the regular cut (never a native knot or trim station) if it
            // would lie within the measured binary64 neighborhood.
            // Native vertices are already retained by exact edge splitting.
            let native:Vec<_>=knots[i].iter().filter(|&&k|k>lo[i]&&k<hi[i]).map(|k|(k-lo[i])/sc[i]).collect();
            let mut a=vec![0.,1.];
            for k in 1..n{
                let x=k as f64/n as f64;
                let near=nr.iter().flatten().map(|p|p[i]).chain(native.iter().copied())
                    .any(|v|v!=x&&(v-x).abs()<=1e-12);
                if !near {a.push(x)}
            }
            a.extend(native);a.sort_by(f64::total_cmp);a.dedup();a
        });
        let validate=|clipped:Vec<[UV;3]>|->Result<Option<ParametricMesh>>{
        let station:BTreeSet<_>=clipped.iter().flatten().map(|&p|key(p)).collect();
        // A station cannot vanish by clipping; numerical intersections can
        // produce the same point a few ULPs away but no coarse quantization.
        ensure!(nr.iter().flatten().all(|&p|station.contains(&key(p))||clipped.iter().flatten().any(|q|(p[0]-q[0]).hypot(p[1]-q[1])<=1e-10)),"M20 saved UV station omitted");
        let mut cache=BTreeMap::<[u64;2],XYZ>::new();let mut eval=|p:UV|->Result<XYZ>{
            if let Some(&x)=cache.get(&key(p)){return Ok(x)}let q=uv(p);let x=surface.evaluate(q[0],q[1])?;cache.insert(key(p),x);Ok(x)
        };
        let mut output=ParametricMesh{vertices:vec![],normals:vec![],triangles:vec![]};
        let mut vertices=BTreeMap::<[u64;2],u32>::new();
        for t in clipped{
            let mut v=[eval(t[0])?,eval(t[1])?,eval(t[2])?];
            for weights in BARY{
                let p:UV=std::array::from_fn(|j|(0..3).map(|i|weights[i]*t[i][j]).sum::<f64>().clamp(0.,1.));
                let r=uv(p);let a=surface.evaluate(r[0],r[1])?;
                let b:XYZ=std::array::from_fn(|j|(0..3).map(|i|weights[i]*v[i][j]).sum());
                if distance(a,b)>SAG_FT{return Ok(None)}
            }
            let mut cr=cross(sub(v[1],v[0]),sub(v[2],v[0]));
            if cr.iter().all(|x|x.abs()<=1e-12){cr=exact_cross(v[0],v[1],v[2]);}
            if cr==[0.;3]{continue}
            ensure!(cr.iter().all(|x|x.is_finite()),"M20 nonfinite facet");
            let r=uv(std::array::from_fn(|j|(t[0][j]+t[1][j]+t[2][j])/3.));
            let n=surface.normal(r[0],r[1])?;
            let sign=dot(cr,n);ensure!(sign.is_finite()&&sign!=0.,"M20 ambiguous facet orientation");
            let mut t=t;if sign<0.{v.swap(1,2);t.swap(1,2);}
            let mut idx=[0;3];for i in 0..3{
                let p=t[i];let k=key(p);
                idx[i]=if let Some(&a)=vertices.get(&k){a}else{
                    let actual=uv(p);
                    let norm=surface.normal(actual[0],actual[1])?;let a=u32::try_from(output.vertices.len())?;
                    output.vertices.push(v[i]);output.normals.push(norm);vertices.insert(k,a);a
                };
            }
            output.triangles.push(idx);
        }
        ensure!(!output.triangles.is_empty(),"M20 no physical triangles");Ok(Some(output))

        };
        // M21 compact geometry is accepted only after passing all original
        // station, exact nonzero facet, source normal and chord checks.
        // Any refusal or failed bound retries the byte-compatible M20 path
        // at the same grid resolution before increasing subdivision.
        if let Ok(Some(candidate))=clip_grid_compact(&tri,&nr,[&axes[0],&axes[1]],area){
            if let Ok(Some(m))=validate(candidate){return Ok(m)}
        }
        let clipped=clip_grid(&tri,[&axes[0],&axes[1]],area)?;
        if let Some(m)=validate(clipped)?{return Ok(m)}
    }
    anyhow::bail!("M20 sampled chord bound not met within grid budget")
}
pub(crate) fn face(g:&ObjectGraph,carrier:usize,fi:usize)->Result<FaceMesh>{
    ensure!(crate::native_parametric_surface::m20_review_face_active(g,carrier,fi),"M20 exact source face scope");
    inner_face(g,carrier,fi).with_context(||format!("M20 carrier {carrier} face {fi}"))
}
fn inner_face(g:&ObjectGraph,carrier:usize,fi:usize)->Result<FaceMesh>{
    let f=g.objects.get(fi).context("M20 face index")?;
    ensure!(matches!(carrier,384|417)&&f.class_name=="Face","M20 unqualified face");
    ensure!(f.fields["m_faceRegions"].as_array().is_some_and(|v|v.is_empty()),"M20 face regions unavailable");
    if carrier==384&&fi==653&&f.fields["m_GInfo"]["m_tag"].as_i64()==Some(14){return super::m19_pole::m20_scoped_face(g,fi)}
    let s=Surface::read(g,fi)?;
    let rings=m20_trim::rings(g,carrier,fi,&s)?;
    let m=triangulate(&s,&rings)?;
    face_from_mesh(g,fi,rings.into_iter().flatten().collect(),m)
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn hole_area_and_station(){
        let rings=vec![vec![[0.,0.],[0.4,0.],[1.,0.],[1.,1.],[0.,1.]],vec![[0.2,0.2],[0.2,0.8],[0.8,0.8],[0.8,0.2]]];
        let (t,a)=initial_triangles(&rings).unwrap();assert!((a-0.64).abs()<1e-12);
        let out=clip_grid(&t,[&[0.,0.25,0.5,0.75,1.],&[0.,0.25,0.5,0.75,1.]],a).unwrap();
        assert!(out.iter().flatten().any(|&p|p==[0.4,0.]));
        assert!(out.iter().all(|[a,b,c]|valid_region(&rings,[(a[0]+b[0]+c[0])/3.,(a[1]+b[1]+c[1])/3.])));
    }
    #[test]fn m21_interior_cells_compact_without_dropping_station_or_hole(){
        let rings=vec![vec![[0.,0.],[0.4,0.],[1.,0.],[1.,1.],[0.,1.]],vec![[0.2,0.2],[0.2,0.8],[0.8,0.8],[0.8,0.2]]];
        let (t,a)=initial_triangles(&rings).unwrap();
        let ax:Vec<_>=(0..=64).map(|i|f64::from(i)/64.).collect();
        let old=clip_grid(&t,[&ax,&ax],a).unwrap();
        let out=clip_grid_compact(&t,&rings,[&ax,&ax],a).unwrap().unwrap();
        assert!(out.len()<old.len());
        assert!(out.iter().flatten().any(|&p|p==[0.4,0.]));
        assert!(out.iter().all(|[a,b,c]|valid_region(&rings,[(a[0]+b[0]+c[0])/3.,(a[1]+b[1]+c[1])/3.])));
        assert!((out.iter().map(|t|area2(t[0],t[1],t[2])*0.5).sum::<f64>()-a).abs()<1e-12);
    }
    #[test]fn m21_no_native_boundary_cell_optimization(){
        let rings=vec![vec![[0.,0.],[0.4,0.],[1.,0.],[1.,1.],[0.,1.]]];
        let (t,a)=initial_triangles(&rings).unwrap();
        assert!(clip_grid_compact(&t,&rings,[&[0.,1.],&[0.,1.]],a).unwrap().is_none());
    }
    #[test]fn tiny_nonzero_cross(){
        let a=[0.,0.,0.];let b=[1.,1.,0.];let c=[1.,f64::from_bits(1f64.to_bits()+1),0.];
        assert!(exact_cross(a,b,c)[2]>0.);assert_eq!(exact_cross(a,b,b),[0.;3]);
    }
    #[test]fn planar_grid(){
        let p=Surface::Plane{origin:[0.;3],x:[1.,0.,0.],y:[0.,1.,0.],normal:[0.,0.,1.]};
        let m=triangulate(&p,&[vec![[0.,0.],[1.,0.],[1.,1.],[0.,1.]]]).unwrap();
        assert_eq!(m.triangles.len(),2);assert!(m.normals.iter().all(|n|*n==[0.,0.,1.]));
    }
}
