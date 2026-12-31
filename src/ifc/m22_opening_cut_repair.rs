//! Source-witnessed correction of a destructive rectangular door fallback.
//!
//! On a Revit 2026 holdout a door's record box includes its frame and swing,
//! extending 0.196736 m below the actual cut-loop base. The existing ordinary
//! type cut rejects this as too much trim, leaving a fallback that erases the
//! entire host wall. Do not widen that tolerance: independently resolve the
//! current instance's exact four-line native cut and prove both that the old
//! cut covers a simple host and that the new cut stays inside it.

use super::entities::{IfcEntity, OpeningCut, Property, PropertyValue};
use crate::graph_value::Fv;
use crate::native_document::{self, Record};
use crate::native_parameters::ObjectGraph;
use crate::RevitFile;
use std::collections::{BTreeMap, BTreeSet};

const EPS: f64 = 1e-6; // Existing source cut-loop join tolerance (feet).
const RECT_EPS: f64 = 1e-9; // Exact axis alignment, feet/rotation.
const MAX_CANDIDATES: usize = 1024;

#[derive(Clone, Copy, Debug)]
struct Box3 {
    lo: [f64; 3],
    hi: [f64; 3],
}

impl Box3 {
    fn valid(self) -> bool {
        (0..3).all(|i| self.lo[i].is_finite() && self.hi[i].is_finite()
            && self.hi[i] - self.lo[i] > 2.0 * EPS)
    }
    fn contains(self, other: Self) -> bool {
        (0..3).all(|i| self.lo[i] <= other.lo[i] + EPS && self.hi[i] >= other.hi[i] - EPS)
    }
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Witness {
    host: u64,
    drawn: u64,
    origin: [f64; 3],
    // world X and Z extents, single world Y cut plane
    x: [f64; 2],
    z: [f64; 2],
    y: f64,
}

fn close(a: f64, b: f64) -> bool {
    a.is_finite() && b.is_finite() && (a - b).abs() <= EPS
}

/// Strict current owner edge, not token-only fallback. Anonymous pointer
/// tokens are accepted only with an exact unique source-offset edge.
fn exact_target(g: &ObjectGraph, src: usize, p: &Fv, class: &str) -> Option<usize> {
    let offset = usize::try_from(p["offset"].as_u64()?).ok()?;
    let token = u32::try_from(p["pointer_token"].as_u64()?).ok()?;
    let tag = u16::try_from(p["class_tag"].as_u64()?).ok()?;
    if token == 0 { return None; }
    let mut found = g.edges.iter().filter(|e| e.source_object_index == src && e.pointer_offset == offset);
    let e = found.next()?;
    if found.next().is_some() || e.pointer_token != token || e.target_class_tag != tag { return None; }
    let obj = g.objects.get(e.target_object_index)?;
    (e.target_object_index != src && obj.token == token && obj.class_tag == tag
        && obj.class_name == class).then_some(e.target_object_index)
}

fn id(v: &Fv) -> Option<u64> {
    let id = u64::try_from(v.pointer("/m_id/m_id64")?.as_i64()?).ok()?;
    (id > 0).then_some(id)
}

fn finite_triple(v:&Fv)->Option<[f64;3]> {
    let [a,b,c]=v.as_array()? else{return None;};
    let p=[a.as_f64()?,b.as_f64()?,c.as_f64()?];
    p.iter().all(|v|v.is_finite()).then_some(p)
}

fn record_graph<'a>(r: &'a Record, class: &str) -> Option<&'a ObjectGraph> {
    let g = r.graph.as_ref()?;
    (r.channel == 102 && r.class_name.as_deref() == Some(class)
        && r.status == "complete_bounded_graph" && g.objects.first()?.class_name == class
        && id(g.objects.first()?.fields.get("m_id")?) == Some(r.identity.element_id)).then_some(g)
}

fn instance(r: &Record) -> Option<(u64, u64, u64, [f64; 3])> {
    let g = record_graph(r, "FamilyInstance")?;
    let root = g.objects.first()?;
    let host = id(root.fields.get("m_hostId")?)?;
    let master = id(root.fields.get("m_masterSymbolId")?)?;
    let k = exact_target(g, 0, root.fields.get("m_pInstanceInfo")?, "InstanceInfo")?;
    // Only the exact instance-owned info, never another graph object's transform.
    if g.objects.iter().filter(|o| o.class_name == "InstanceInfo").count() != 1 { return None; }
    let info = &g.objects[k].fields;
    let drawn = id(info.get("m_symbolId")?)?;
    if host == r.identity.element_id || drawn == r.identity.element_id || master == r.identity.element_id
        || master == drawn { return None; }
    let rows = info.pointer("/m_Trf/m_3x3")?.as_array()?;
    let [a, b, c] = rows else { return None; };
    let rows = [finite_triple(a)?, finite_triple(b)?, finite_triple(c)?];
    // Deliberately measured axis-aligned, upright, non-reflected scope.
    if !(0..3).all(|i| (0..3).all(|j| (rows[i][j] - if i==j {1.0} else {0.0}).abs() <= RECT_EPS)) {
        return None;
    }
    Some((host, master, drawn, finite_triple(info.pointer("/m_Trf/m_or")?)?))
}

fn symbol_owner(r:&Record)->Option<(u64,i64,Option<Box3>)> {
    let g=record_graph(r,"FamilySymbol")?;
    let root=g.objects.first()?;
    let family=id(root.fields.get("m_familyId")?)?;
    let master=root.fields.get("m_masterId")?.pointer("/m_id/m_id64")?.as_i64()?;
    if family==r.identity.element_id {return None;}
    Some((family,master,rectangle(r)))
}

fn rectangle(r: &Record) -> Option<Box3> {
    let g = record_graph(r, "FamilySymbol")?;
    let root = g.objects.first()?;
    let [p] = root.fields.get("m_pCutLoops")?.as_array()? else { return None; };
    if !root.fields.get("m_complexCutGeoms")?.as_array()?.is_empty() { return None; }
    let k = exact_target(g, 0, p, "CurveLoop")?;
    let lp = &g.objects[k];
    if lp.fields.get("m_open")?.as_bool() != Some(false) { return None; }
    let [a,b,c,d] = lp.fields.get("m_curves")?.as_array()? else { return None; };
    let mut ends = [[[0.; 3]; 2]; 4];
    let mut seen = BTreeSet::new();
    for (i,p) in [a,b,c,d].into_iter().enumerate() {
        let j = exact_target(g,k,p,"GLine")?;
        if !seen.insert(j) { return None; }
        let l = &g.objects[j].fields;
        let o = finite_triple(l.get("m_origin")?)?;
        let v = finite_triple(l.get("m_dirVec")?)?;
        let [u,t] = l.get("m_endParams")?.as_array()? else { return None; };
        let params=[u.as_f64()?,t.as_f64()?];
        for (n,t) in params.into_iter().enumerate() {
            for k in 0..3 { ends[i][n][k]=o[k]+t*v[k]; }
        }
    }
    rectangular_ends(ends)
}

/// Exactly four distinct ordered XZ rectangle sides, not a bounding box of
/// an arbitrary closed loop. No snapping or tolerance-based widening.
fn rectangular_ends(ends: [[[f64;3];2];4]) -> Option<Box3> {
    let mut b = Box3{lo:[f64::INFINITY;3],hi:[f64::NEG_INFINITY;3]};
    let near=|a:f64,b:f64| a.is_finite() && b.is_finite() && (a-b).abs()<=RECT_EPS;
    for (i,e) in ends.iter().enumerate() {
        if !(0..3).all(|j| near(e[1][j],ends[(i+1)%4][0][j])) { return None; }
        for p in e {
            for j in 0..3 {
                if !p[j].is_finite() { return None; }
                b.lo[j]=b.lo[j].min(p[j]); b.hi[j]=b.hi[j].max(p[j]);
            }
        }
    }
    if !near(b.lo[1],b.hi[1]) || b.hi[0]-b.lo[0]<=2.*EPS || b.hi[2]-b.lo[2]<=2.*EPS { return None; }
    let mut corners = BTreeSet::new();
    let mut last=None;
    for e in ends {
        let corner=|p:[f64;3]| -> Option<u8> {
            let bit=|j:usize| if near(p[j],b.lo[j]) {Some(0)} else if near(p[j],b.hi[j]) {Some(1)} else {None};
            near(p[1],b.lo[1]).then_some(bit(0)?+2*bit(2)?)
        };
        let (a,z)=(corner(e[0])?,corner(e[1])?);
        let side=a^z;
        if !matches!(side,1|2) || last==Some(side) || !corners.insert(a) { return None; }
        last=Some(side);
    }
    (corners.len()==4).then_some(b)
}

fn witnesses(rf:&mut RevitFile, ids:&BTreeSet<u64>) -> anyhow::Result<BTreeMap<u64,Witness>> {
    let options=|ids:BTreeSet<u64>| native_document::Options{
        selected_ids:ids, channels:BTreeSet::from([102]), releases:2026..=2026, ..Default::default()
    };
    let mut owners=BTreeMap::new();
    let mut duplicate=BTreeSet::new();
    let summary=native_document::extract_graphs(rf,&options(ids.clone()),|r| {
        let id=r.identity.element_id;
        if ids.contains(&id) && owners.insert(id,instance(&r)).is_some() { duplicate.insert(id); }
        Ok(())
    })?;
    if !summary.unread_partitions.is_empty() || !rf.unread_streams().is_empty() { return Ok(BTreeMap::new()); }
    for id in duplicate { owners.remove(&id); }
    let symbols:BTreeSet<_>=owners.values().flatten().flat_map(|&(_,master,drawn,_)|[master,drawn]).collect();
    if symbols.is_empty() { return Ok(BTreeMap::new()); }
    let mut loops=BTreeMap::new(); let mut duplicate=BTreeSet::new();
    let summary=native_document::extract_graphs(rf,&options(symbols.clone()),|r| {
        let id=r.identity.element_id;
        if symbols.contains(&id) && loops.insert(id,symbol_owner(&r)).is_some() { duplicate.insert(id); }
        Ok(())
    })?;
    if !summary.unread_partitions.is_empty() || !rf.unread_streams().is_empty() { return Ok(BTreeMap::new()); }
    for id in duplicate {loops.remove(&id);}
    Ok(owners.into_iter().filter_map(|(id,v)| {
        let (host,master,drawn,origin)=v?;
        let (master_family,master_parent,_)=loops.get(&master)?.as_ref()?;
        let (drawn_family,drawn_parent,b)=loops.get(&drawn)?.as_ref()?;
        let b=b.as_ref()?;
        // Exact alias relationship as measured: current master is a root
        // symbol (-1); the independent drawn symbol names that same master
        // and belongs to its family. No inferred aliases or missing owners.
        if *master_parent != -1 || *drawn_parent != i64::try_from(master).ok()? || master_family != drawn_family {
            return None;
        }
        Some((id,Witness{host,drawn,origin,
            x:[origin[0]+b.lo[0],origin[0]+b.hi[0]],
            z:[origin[2]+b.lo[2],origin[2]+b.hi[2]],
            y:origin[1]+b.lo[1]}))
    }).collect())
}

fn simple_box(e:&IfcEntity, class:&str)->Option<(u64,[f64;3],Box3)> {
    let IfcEntity::BuildingElement{ifc_type,type_guid:Some(tag),location_feet:Some(loc),rotation_radians,
        extrusion:Some(body),solid_shape:None,representation_map_index:None,..}=e else {return None;};
    let angle=rotation_radians.unwrap_or(0.);
    if !ifc_type.eq_ignore_ascii_case(class) || !angle.is_finite() || angle.abs()>RECT_EPS
        || body.profile_override.is_some() { return None; }
    let id=tag.parse::<u64>().ok().filter(|&id|id>0)?;
    let b=Box3{lo:[loc[0]-body.width_feet/2.,loc[1]-body.depth_feet/2.,loc[2]],
        hi:[loc[0]+body.width_feet/2.,loc[1]+body.depth_feet/2.,loc[2]+body.height_feet]};
    b.valid().then_some((id,*loc,b))
}

#[derive(Clone,Copy)]
struct Candidate { id:u64, host:u64, location:[f64;3], door:Box3, wall:Box3, old:OpeningCut }

fn erased_candidate(e:&IfcEntity, all:&[IfcEntity], old:OpeningCut)->Option<Candidate> {
    let (id,location,door)=simple_box(e,"IFCDOOR")?;
    let IfcEntity::BuildingElement{host_element_index:Some(h),..}=e else {return None;};
    let (host,_,wall)=simple_box(all.get(*h)?,"IFCWALL")?;
    if old.z_range_feet.is_some() || !close(old.x_dim_feet,door.hi[0]-door.lo[0])
        || !close(old.centre_feet[0],0.)
        || !close(old.y_dim_feet,wall.hi[1]-wall.lo[1]) {return None;}
    let y=location[1]+old.centre_feet[1];
    let old_box=Box3{lo:[location[0]-old.x_dim_feet/2.,y-old.y_dim_feet/2.,door.lo[2]],
        hi:[location[0]+old.x_dim_feet/2.,y+old.y_dim_feet/2.,door.hi[2]]};
    // Only an unrefined full-box cut that completely covers a simple host.
    if !old_box.valid() || !old_box.contains(wall) || !close(old_box.lo[1],wall.lo[1])
        || !close(old_box.hi[1],wall.hi[1])
        || ![0,2].into_iter().any(|i|old_box.lo[i]<wall.lo[i]-EPS||old_box.hi[i]>wall.hi[i]+EPS) {
        return None;
    }
    Some(Candidate{id,host,location,door,wall,old})
}

fn exact_handoff(h:&[Property], name:&str, expected:f64)->bool {
    let mut v=h.iter().filter(|p|p.name==name);
    let Some(p)=v.next() else {return false;};
    if v.next().is_some() {return false;}
    let value=match (name,&p.value) {
        ("OpeningAxisX"|"OpeningAxisY", PropertyValue::Real(v)) => *v,
        ("OpeningCentreX"|"OpeningCentreY"|"OpeningBaseElevation", PropertyValue::LengthFeet(v)) => *v,
        ("OpeningWidth"|"OpeningHeight"|"CutWidth"|"CutHeight", PropertyValue::PositiveLengthFeet(v))=>*v,
        _=>return false
    };
    close(value,expected)
}

fn replacement(c:Candidate,w:Witness,h:&[Property])->Option<OpeningCut>{
    if w.host!=c.host || w.drawn==0 {return None;}
    let width=w.x[1]-w.x[0]; let height=w.z[1]-w.z[0]; let centre=(w.x[0]+w.x[1])/2.;
    let source=Box3{lo:[w.x[0],c.wall.lo[1],w.z[0]],hi:[w.x[1],c.wall.hi[1],w.z[1]]};
    // Exact cut plane is one of the wall faces. Both the wall and the actual
    // door frame contain the cut (the latter checked along width/height).
    // At least two side strips remain; a true full-width wall opening is not
    // presumed erroneous. No positive width/height is fabricated.
    if !source.valid() || !c.wall.contains(source) || !c.door.contains(source)
        || !(close(w.y,c.wall.lo[1])||close(w.y,c.wall.hi[1]))
        || w.x[0]<=c.wall.lo[0]+EPS || w.x[1]>=c.wall.hi[0]-EPS
        || !(w.z[0]>c.wall.lo[2]+EPS||w.z[1]<c.wall.hi[2]-EPS) {return None;}
    let values=[centre,w.origin[1],1.,0.,w.z[0],width,height];
    if !super::export_content::FILLER_OPENING_PROPERTIES.into_iter().zip(values)
        .all(|(k,v)|exact_handoff(h,k,v))
        || !super::export_content::CUT_LOOP_SIZE_PROPERTIES.into_iter().zip([width,height]).all(|(k,v)|exact_handoff(h,k,v)){
        return None;
    }
    Some(OpeningCut{x_dim_feet:width, y_dim_feet:c.old.y_dim_feet,
        centre_feet:[centre-c.location[0],c.old.centre_feet[1]],
        z_range_feet:Some([w.z[0]-c.location[2],height])})
}

pub(super) fn repair_erasing_door_cuts(rf:&mut RevitFile, all:&[IfcEntity],
    handoffs:&BTreeMap<usize,Vec<Property>>, cuts:&mut BTreeMap<usize,OpeningCut>) -> BTreeMap<usize,OpeningCut> {
    let mut previous=BTreeMap::new();
    // Only the actual measured saved/current layout release; unsupported or
    // partial reads retain the prior cut. No new source scan without a
    // destructive old fallback candidate.
    if rf.basic_file_info().ok().map(|i|i.version)!=Some(2026) || rf.layout_release().ok()!=Some(2026) {return previous;}
    let candidates:BTreeMap<_,_>=cuts.iter().filter_map(|(&i,&old)|
        erased_candidate(all.get(i)?,all,old).map(|c|(i,c))).collect();
    if candidates.is_empty() || candidates.len()>MAX_CANDIDATES {return previous;}
    let ids:BTreeSet<_>=candidates.values().map(|c|c.id).collect();
    if ids.len()!=candidates.len() {return previous;}
    // The actual IFC occurrence/host numeric Tag must also be unique, not
    // just the set of destructive candidates. Never rebind relationships.
    let owners:BTreeSet<_>=candidates.values().flat_map(|c|[c.id,c.host]).collect();
    let mut counts=BTreeMap::<u64,usize>::new();
    for e in all {
        if let IfcEntity::BuildingElement{type_guid:Some(tag),..}=e {
            if let Ok(id)=tag.parse::<u64>() {
                if owners.contains(&id) {*counts.entry(id).or_default()+=1;}
            }
        }
    }
    if owners.iter().any(|id|counts.get(id)!=Some(&1)){return previous;}
    let Ok(witnesses)=witnesses(rf,&ids) else {return previous;};
    for (i,c) in candidates {
        if let Some(new)=witnesses.get(&c.id).and_then(|&w|replacement(c,w,handoffs.get(&i)?)) {
            previous.insert(i,c.old);
            cuts.insert(i,new);
        }
    }
    previous
}

#[cfg(test)]
mod tests {
    use super::*;
    fn ring()->[[[f64;3];2];4] {
        let x=[[-4.,-0.2,0.],[4.,-0.2,0.],[4.,-0.2,9.],[-4.,-0.2,9.]];
        std::array::from_fn(|i|[x[i],x[(i+1)%4]])
    }
    #[test]
    fn m22_cut_rectangle_exact_ordered_sides() {
        let r=ring(); let b=rectangular_ends(r).unwrap();
        assert_eq!(b.lo,[-4.,-0.2,0.]); assert_eq!(b.hi,[4.,-0.2,9.]);
        let mut x=r; x[0][1][0]-=0.001; assert!(rectangular_ends(x).is_none());
        let mut x=r; x[1][1][1]+=0.001; x[2][0][1]+=0.001; assert!(rectangular_ends(x).is_none());
        let mut x=r; x[0][1][0]=f64::NAN; assert!(rectangular_ends(x).is_none());
        let x=[r[0], [r[0][1],r[2][1]], r[2], [r[2][1],r[0][0]]];
        assert!(rectangular_ends(x).is_none());
    }
    fn fixture()->(Candidate,Witness,Vec<Property>){
        let c=Candidate{id:1,host:2,location:[0.,0.,-0.7],
            door:Box3{lo:[-5.,-2.,-0.7],hi:[5.,2.,10.]},
            wall:Box3{lo:[-4.9,-0.2,0.],hi:[4.9,0.2,10.]},
            old:OpeningCut{x_dim_feet:10.,y_dim_feet:0.4,centre_feet:[0.,0.],z_range_feet:None}};
        let w=Witness{host:2,drawn:3,origin:[0.,0.,1.],x:[-4.,4.],z:[1.,10.],y:-0.2};
        let mut h=Vec::new();
        for (i,(name,v)) in super::super::export_content::FILLER_OPENING_PROPERTIES.iter().zip([0.,0.,1.,0.,1.,8.,9.]).enumerate(){
            h.push(Property{name:(*name).into(),value:match i{
                2|3=>PropertyValue::Real(v),5|6=>PropertyValue::PositiveLengthFeet(v),_=>PropertyValue::LengthFeet(v)}});
        }
        for (name,v) in super::super::export_content::CUT_LOOP_SIZE_PROPERTIES.iter().zip([8.,9.]) {
            h.push(Property{name:(*name).into(),value:PropertyValue::PositiveLengthFeet(v)});
        }
        (c,w,h)
    }
    #[test]
    fn m22_cut_preserves_wall_depth_and_requires_source_containment() {
        let (c,w,h)=fixture(); let n=replacement(c,w,&h).unwrap();
        assert_eq!(n.x_dim_feet,8.); assert_eq!(n.y_dim_feet,c.old.y_dim_feet);
        assert_eq!(n.centre_feet,[0.,0.]); assert_eq!(n.z_range_feet,Some([1.7,9.]));
        let mut w1=w; w1.host=3; assert!(replacement(c,w1,&h).is_none());
        let mut w1=w; w1.y=0.; assert!(replacement(c,w1,&h).is_none());
        let mut w1=w; w1.x=[-5.,5.]; assert!(replacement(c,w1,&h).is_none());
        let mut w1=w; w1.z=[-0.1,10.]; assert!(replacement(c,w1,&h).is_none());
        let mut w1=w; w1.z=[1.,10.1]; assert!(replacement(c,w1,&h).is_none());
        let mut c1=c; c1.door.hi[2]=9.; assert!(replacement(c1,w,&h).is_none());
    }
    #[test]
    fn m22_cut_refuses_conflicting_or_untyped_handoffs(){
        let(c,w,mut h)=fixture();
        h[5].value=PropertyValue::Real(8.); assert!(replacement(c,w,&h).is_none());
        h[5].value=PropertyValue::PositiveLengthFeet(8.5); assert!(replacement(c,w,&h).is_none());
        h[5].value=PropertyValue::PositiveLengthFeet(8.); h.push(h[5].clone()); assert!(replacement(c,w,&h).is_none());
        h.pop();h.pop();assert!(replacement(c,w,&h).is_none());
    }
}
