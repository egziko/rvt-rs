//! M14 bounded source seam-conformance kernel, research-only.
//! A caller must first attest the collapsed strip and ordinary neighbor roles
//! from the native source witness. This code proves a geometric chain, not
//! native adjacency, closed-solid accuracy or IFC quantity authority.
//! Build: rustc --edition=2024 -O m14_generator_conformance.rs -o seam-audit
use std::{collections::{BTreeMap, BTreeSet}, io::{self, Read}};

type Point = [f64; 3];
type Key = [i64; 3];
type EdgeKey = [Key; 2];
type FacetKey = [Key; 3];
const EPS: f64 = 1e-8; // feet; matches the independent native node witness
const Q: f64 = 1e6; // topology bins; every alias is checked geometrically below
const MIN_NORMAL: f64 = 1e-12;
const MAX_TRIANGLES: usize = 100_000;
const MAX_PAIRS: usize = 2_000_000;
const MAX_INPUT: u64 = 32 * 1024 * 1024;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Role { Collapsed, Neighbor, Other }
#[derive(Clone, Copy, Debug, PartialEq)]
struct Triangle { p: [Point; 3], face: i64, role: Role }
#[derive(Clone, Copy, Debug)]
struct Use { tri: usize, edge: usize, forward: bool }
#[derive(Clone, Debug)]
struct Topology {
    edges: BTreeMap<EdgeKey, Vec<Use>>,
    bad: BTreeSet<EdgeKey>,
    duplicates: usize,
    area: f64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Refusal { BadInput, Budget, Alias, Degenerate, RoleConflict, Ambiguous, Area, Regression }
impl Refusal {
    fn name(self) -> &'static str {
        match self {
            Self::BadInput => "bad_input", Self::Budget => "budget", Self::Alias => "ambiguous_coordinate_alias",
            Self::Degenerate => "degenerate_triangle", Self::RoleConflict => "conflicting_face_roles",
            Self::Ambiguous => "ambiguous_seam_ownership", Self::Area => "area_or_orientation",
            Self::Regression => "topology_regression",
        }
    }
}
#[derive(Debug)]
struct Trial {
    triangles: Vec<Triangle>,
    before: Topology,
    after: Topology,
    seams: usize,
    segments: usize,
    max_perp: f64,
    max_area_rel: f64,
}
fn sub(a: Point, b: Point) -> Point { std::array::from_fn(|i| a[i] - b[i]) }
fn mul(a: Point, t: f64) -> Point { a.map(|v| v*t) }
fn dot(a: Point, b: Point) -> f64 { (0..3).map(|i| a[i]*b[i]).sum() }
fn cross(a: Point, b: Point) -> Point {
    [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
}
fn norm(a: Point) -> f64 { dot(a,a).sqrt() }
fn near(a: Point,b: Point) -> bool { norm(sub(a,b)) <= EPS }
fn normal(t: &Triangle) -> Point { cross(sub(t.p[1],t.p[0]),sub(t.p[2],t.p[0])) }
fn key(p: Point) -> Result<Key,Refusal> {
    if !p.iter().all(|x| x.is_finite() && x.abs() <= 1e8) { return Err(Refusal::BadInput); }
    Ok(p.map(|x| (x*Q).round() as i64))
}
fn edgekey(a: Key,b: Key) -> EdgeKey { if a < b { [a,b] } else { [b,a] } }
fn topology(ts: &[Triangle]) -> Result<Topology,Refusal> {
    if ts.is_empty() {return Err(Refusal::BadInput);}
    if ts.len()>MAX_TRIANGLES {return Err(Refusal::Budget);}
    // Store per-axis min/max per bin. Reject a bin whose entire bounding-box
    // diagonal exceeds EPS, ensuring all coordinate aliases are mutually near.
    let mut aliases = BTreeMap::<Key,(Point,Point)>::new();
    let mut roles = BTreeMap::<i64,Role>::new();
    let mut facets = BTreeSet::<FacetKey>::new();
    let mut duplicates=0;
    let mut edges = BTreeMap::<EdgeKey,Vec<Use>>::new();
    let mut area=0.;
    for (i,t) in ts.iter().enumerate() {
        if roles.insert(t.face,t.role).is_some_and(|r|r!=t.role) {return Err(Refusal::RoleConflict);}
        let ks=[key(t.p[0])?,key(t.p[1])?,key(t.p[2])?];
        for j in 0..3 {
            let p=t.p[j];
            let (lo,hi)=aliases.entry(ks[j]).or_insert((p,p));
            for k in 0..3 { lo[k]=lo[k].min(p[k]); hi[k]=hi[k].max(p[k]); }
            if norm(sub(*hi,*lo))>EPS {return Err(Refusal::Alias);}
        }
        let n=norm(normal(t));
        if !n.is_finite() || n<=MIN_NORMAL || ks[0]==ks[1] || ks[0]==ks[2] || ks[1]==ks[2] {
            return Err(Refusal::Degenerate);
        }
        area += n/2.;
        let mut f=ks; f.sort();
        duplicates+=usize::from(!facets.insert(f));
        for j in 0..3 {
            let a=ks[j];let b=ks[(j+1)%3];
            edges.entry(edgekey(a,b)).or_default().push(Use{tri:i,edge:j,forward:a<b});
        }
    }
    if !area.is_finite() {return Err(Refusal::BadInput);}
    let bad=edges.iter().filter_map(|(k,uses)|{
        (uses.len()!=2||uses[0].forward==uses[1].forward).then_some(*k)
    }).collect();
    Ok(Topology{edges,bad,duplicates,area})
}
#[derive(Clone, Copy)]
struct Span { lo: f64, hi: f64, start: Point, end: Point, edge: Use, face: i64, off: f64 }
struct Replacement { pieces: Vec<Triangle>, claims: Vec<(usize,usize)>, perp: f64, area_rel: f64 }

fn candidate(ts: &[Triangle], long: Use, edges: &BTreeMap<EdgeKey, Vec<Use>>) -> Result<Option<Replacement>,Refusal> {
    let t=ts[long.tri]; let a=t.p[long.edge]; let b=t.p[(long.edge+1)%3];let c=t.p[(long.edge+2)%3];
    let line=sub(b,a);let d=dot(line,line);let len=d.sqrt();
    if !d.is_finite() || len<=1e-7 {return Ok(None);}
    let param_eps=EPS/len;
    let measure=|p:Point| {
        let v=sub(p,a);let u=dot(v,line)/d;
        (u,norm(sub(v,mul(line,u))))
    };
    let mut spans=Vec::new();
    for uses in edges.values() {
        let e=uses[0];
        if e.tri==long.tri && e.edge==long.edge {continue;}
        let n=ts[e.tri];
        let s=n.p[e.edge];let f=n.p[(e.edge+1)%3];
        let (us,os)=measure(s);let (uf,of)=measure(f);
        if os>EPS || of>EPS {continue;}
        let overlap=us.max(uf).min(1.)-us.min(uf).max(0.);
        if overlap<=param_eps {continue;}
        // Search every geometric edge, not just qualified lone neighbors.
        // A third collinear contributor (even if already paired elsewhere)
        // makes the seam ambiguous; refuse rather than leave it unresolved.
        if uses.len()!=1 || n.role!=Role::Neighbor || n.face==t.face
            || us.min(uf)< -param_eps || us.max(uf)>1.+param_eps
            || !(us>uf+param_eps) {return Ok(None);}
        spans.push(Span{lo:uf,hi:us,start:f,end:s,edge:e,face:n.face,off:os.max(of)});
    }
    if spans.len()<2 {return Ok(None);}
    spans.sort_by(|x,y|x.lo.total_cmp(&y.lo));
    let first=spans[0];let last=*spans.last().unwrap();
    if first.lo.abs()>param_eps || (last.hi-1.).abs()>param_eps
        || !near(first.start,a) || !near(last.end,b)
        || key(first.start)?!=key(a)? || key(last.end)?!=key(b)?
        || spans.iter().any(|s|s.face!=first.face) {return Ok(None);}
    for w in spans.windows(2) {
        if (w[0].hi-w[1].lo).abs()>param_eps || !near(w[0].end,w[1].start)
            || key(w[0].end)? != key(w[1].start)? {return Ok(None);}
    }
    // Reuse the actual existing neighbor point for every interior node. The
    // original triangle's three vertices are kept bit-for-bit. No projection,
    // interpolation, snapping or vertex motion.
    let points: Vec<Point>=std::iter::once(a)
        .chain(spans.iter().take(spans.len()-1).map(|s|s.end))
        .chain(std::iter::once(b)).collect();
    let old=normal(&t);let old_area=norm(old)/2.;
    let mut sum=0.;
    let mut pieces=Vec::with_capacity(spans.len());
    for w in points.windows(2) {
        let q=Triangle{p:[w[0],w[1],c],..t};
        let n=normal(&q);let mag=norm(n);
        if !mag.is_finite()||mag<=MIN_NORMAL||dot(n,old)<=0. {return Err(Refusal::Area);}
        sum+=mag/2.;pieces.push(q);
    }
    let delta=(sum-old_area).abs();
    let rel=delta/old_area;
    if !rel.is_finite()||delta>1e-11||rel>1e-8 {return Err(Refusal::Area);}
    Ok(Some(Replacement{pieces,claims:spans.iter().map(|s|(s.edge.tri,s.edge.edge)).collect(),
        perp:spans.iter().map(|s|s.off).fold(0.,f64::max),area_rel:rel}))
}
fn conform(ts: &[Triangle]) -> Result<Trial,Refusal> {
    let before=topology(ts)?;
    let lone:Vec<_>=before.edges.values().filter_map(|u|(u.len()==1).then_some(u[0])).collect();
    let mut longs:Vec<_>=lone.iter().copied().filter(|u|ts[u.tri].role==Role::Collapsed).collect();
    if !lone.iter().any(|u|ts[u.tri].role==Role::Neighbor) {longs.clear();}
    if longs.len().checked_mul(before.edges.len()).is_none_or(|n|n>MAX_PAIRS) {return Err(Refusal::Budget);}
    let mut replacements=BTreeMap::new();
    let mut claims=BTreeSet::new();
    let mut segments=0;
    let mut added=0usize;
    let mut max_perp:f64=0.;let mut max_area_rel:f64=0.;
    for edge in longs {
        let Some(r)=candidate(ts,edge,&before.edges)? else{continue;};
        // Two mutations of one original triangle, or two long edges claiming
        // one short edge, have no uniquely proved combined reconstruction.
        if replacements.contains_key(&edge.tri)||r.claims.iter().any(|c|claims.contains(c)) {return Err(Refusal::Ambiguous);}
        claims.extend(r.claims.iter().copied());
        segments+=r.pieces.len();
        added=added.checked_add(r.pieces.len()-1).ok_or(Refusal::Budget)?;
        if ts.len().checked_add(added).is_none_or(|n|n>MAX_TRIANGLES) {return Err(Refusal::Budget);}
        max_perp=max_perp.max(r.perp);max_area_rel=max_area_rel.max(r.area_rel);
        replacements.insert(edge.tri,r.pieces);
    }
    let seams=replacements.len();
    let triangles=if seams==0 {ts.to_vec()} else {
        let mut out=Vec::with_capacity(ts.len()+added);
        for (i,t) in ts.iter().enumerate() {
            if let Some(parts)=replacements.remove(&i) {out.extend(parts);}else{out.push(*t);}
        }
        out
    };
    let after=topology(&triangles)?;
    if seams>0 {
        // A count improvement alone can hide new defects. Every remaining bad
        // edge must have been bad already; no new invalid edge is permitted.
        if after.bad.len()>=before.bad.len()||!after.bad.is_subset(&before.bad)
            ||after.duplicates>before.duplicates|| (after.area-before.area).abs()>1e-11*(seams as f64)+before.area*1e-12 {
            return Err(Refusal::Regression);
        }
    }
    Ok(Trial{triangles,before,after,seams,segments,max_perp,max_area_rel})
}
fn parse(data:&str)->Result<Vec<Triangle>,Refusal> {
    let mut lines=data.lines();
    if lines.next()!=Some("m14-generator-conformance-v1 units=ft") {return Err(Refusal::BadInput);}
    let mut ts=Vec::new();
    for row in lines {
        if ts.len()>=MAX_TRIANGLES {return Err(Refusal::Budget);}
        let parts:Vec<_>=row.split_ascii_whitespace().collect();
        if parts.len()!=11 {return Err(Refusal::BadInput);}
        let role=match parts[0] {"c"=>Role::Collapsed,"n"=>Role::Neighbor,"o"=>Role::Other,_=>return Err(Refusal::BadInput)};
        let face=parts[1].parse().map_err(|_|Refusal::BadInput)?;
        let mut p=[[0.;3];3];
        for i in 0..9 {p[i/3][i%3]=parts[i+2].parse().map_err(|_|Refusal::BadInput)?;}
        ts.push(Triangle{p,face,role});
    }
    Ok(ts)
}
fn main() {
    let mut raw=String::new();
    let result= if io::stdin().lock().take(MAX_INPUT+1).read_to_string(&mut raw).is_err() {Err(Refusal::BadInput)}
        else if raw.len() as u64>MAX_INPUT {Err(Refusal::Budget)}
        else {parse(&raw).and_then(|ts|conform(&ts))};
    match result {
        Err(e)=>println!("{{\"status\":\"refused\",\"reason\":\"{}\"}}",e.name()),
        Ok(t)=>println!("{{\"status\":\"{}\",\"seams\":{},\"segments\":{},\"triangles_before\":{},\"triangles_after\":{},\"bad_before\":{},\"bad_after\":{},\"duplicates_before\":{},\"duplicates_after\":{},\"area_before_sqft\":{},\"area_after_sqft\":{},\"max_perp_ft\":{},\"max_area_relative_error\":{},\"new_bad_edges\":0}}",
            if t.seams>0 {"accepted_research_only"}else{"unchanged"},t.seams,t.segments,
            t.before.edges.values().map(Vec::len).sum::<usize>()/3,t.triangles.len(),
            t.before.bad.len(),t.after.bad.len(),t.before.duplicates,t.after.duplicates,
            t.before.area,t.after.area,t.max_perp,t.max_area_rel),
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn p(x:f64,y:f64)->Point {[x,y,0.]}
    fn tri(p:[Point;3],face:i64,role:Role)->Triangle{Triangle{p,face,role}}
    fn fixture()->Vec<Triangle>{vec![
        tri([p(0.,0.),p(2.,0.),p(0.,1.)],1,Role::Collapsed),
        tri([p(1.,0.),p(0.,0.),p(0.,-1.)],2,Role::Neighbor),
        tri([p(2.,0.),p(1.,0.),p(2.,-1.)],2,Role::Neighbor),
        tri([p(3.,0.),p(4.,0.),p(3.,1.)],3,Role::Other),
    ]}
    #[test] fn complete_chain_preserves_vertices_area_orientation_no_new_bad_edges() {
        let ts=fixture();let r=conform(&ts).unwrap();
        assert_eq!(r.seams,1);assert_eq!(r.segments,2);assert_eq!(r.triangles.len(),ts.len()+1);
        assert_eq!(r.before.bad.len()-r.after.bad.len(),3);assert!(r.after.bad.is_subset(&r.before.bad));
        assert_eq!(r.before.area,r.after.area);
        assert_eq!(r.triangles.last(),ts.last());
        for t in &r.triangles {for v in t.p {assert!(ts.iter().any(|s|s.p.contains(&v)));}}
        assert!(r.triangles.iter().filter(|t|t.role==Role::Collapsed).all(|t|dot(normal(t),normal(&ts[0]))>0.));
    }
    #[test] fn partial_chain_unchanged() {let mut t=fixture();t.remove(1);assert_eq!(conform(&t).unwrap().triangles,t);}
    #[test] fn wrong_winding_unchanged() {let mut t=fixture();t[1].p.swap(0,1);assert_eq!(conform(&t).unwrap().triangles,t);}
    #[test] fn noncollinear_unchanged() {let mut t=fixture();t[1].p[0][1]=0.01;assert_eq!(conform(&t).unwrap().triangles,t);}
    #[test] fn unqualified_neighbor_unchanged() {let mut t=fixture();t[1].role=Role::Other;t[2].role=Role::Other;assert_eq!(conform(&t).unwrap().triangles,t);}
    #[test] fn unqualified_collinear_competitor_unchanged() {
        let mut t=fixture();t.push(tri([p(0.25,0.),p(0.75,0.),p(0.25,-0.5)],3,Role::Other));
        assert_eq!(conform(&t).unwrap().triangles,t);
    }
    #[test] fn already_paired_collinear_competitor_unchanged() {
        let mut t=fixture();t.extend([
            tri([p(0.5,0.),p(1.5,0.),p(0.5,-0.5)],4,Role::Other),
            tri([p(1.5,0.),p(0.5,0.),p(1.5,0.5)],4,Role::Other)]);
        assert_eq!(conform(&t).unwrap().triangles,t);
    }
    #[test] fn cross_face_neighbor_chain_unchanged() {let mut t=fixture();t[2].face=4;assert_eq!(conform(&t).unwrap().triangles,t);}
    #[test] fn alias_collision_refused() {
        let mut t=fixture();t[1].p[1][0]=2e-7;
        assert!(matches!(conform(&t),Err(Refusal::Alias)));
    }
    #[test] fn degenerate_refused() {let mut t=fixture();t[0].p[2]=p(1.,0.);assert!(matches!(conform(&t),Err(Refusal::Degenerate)));}
    #[test] fn nonfinite_refused() {let mut t=fixture();t[1].p[0][0]=f64::NAN;assert!(matches!(conform(&t),Err(Refusal::BadInput)));}
    #[test] fn conflicting_roles_refused() {let mut t=fixture();t[2].role=Role::Other;assert!(matches!(conform(&t),Err(Refusal::RoleConflict)));}
    #[test] fn two_proved_edges_on_one_triangle_are_ambiguous() {
        let mut t=fixture();
        t.extend([tri([p(0.,0.5),p(0.,1.),p(-1.,1.)],4,Role::Neighbor),
            tri([p(0.,0.),p(0.,0.5),p(-1.,0.)],4,Role::Neighbor)]);
        assert!(matches!(conform(&t),Err(Refusal::Ambiguous)));
    }
    #[test] fn input_protocol_is_bounded_and_strict() {
        assert!(parse("m14-generator-conformance-v1 units=m\nc 1 0 0 0 2 0 0 0 1 0\n").is_err());
        assert!(parse("m14-generator-conformance-v1 units=ft\nc 1 0 0 0 2 0 0 0 1\n").is_err());
        assert_eq!(parse("m14-generator-conformance-v1 units=ft\nc 1 0 0 0 2 0 0 0 1 0\n").unwrap().len(),1);
    }
}

