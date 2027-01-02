//! Extra explicit accounting for the *exact pinned* M64 public cut slab.
//! Caller must first verify the ten current raw and canonical graph pins.
//! Never used to change the generic native empty-face classifier or geometry.
use crate::{graph_value::Fv,native_parameters::ObjectGraph,native_saved_mesh};
use std::collections::BTreeSet;
fn null(v:&Fv)->bool{v["pointer_token"].as_u64()==Some(0)&&v["class_tag"].is_null()}
fn empty(v:&Fv)->bool{v.as_array().is_some_and(|a|a.is_empty())}
fn tag(v:&Fv)->Option<i64>{v["m_GInfo"]["m_tag"].as_i64()}
fn link(g:&ObjectGraph,i:usize,v:&Fv,c:&str)->Option<usize>{let j=native_saved_mesh::pointer(g,i,v).ok().flatten()?;(g.objects.get(j)?.class_name==c).then_some(j)}
fn links(g:&ObjectGraph,i:usize,v:&Fv,c:&str,n:usize)->Option<BTreeSet<usize>>{
    let a=v.as_array()?;if a.len()!=n{return None;}let s=a.iter().map(|v|link(g,i,v,c)).collect::<Option<BTreeSet<_>>>()?;(s.len()==n).then_some(s)
}
pub(super) fn explicit_dormant_faces(g:&ObjectGraph)->Option<()>{
    let root=g.objects.first()?;if root.class_name!="GElement"||root.fields["m_elementId"].as_u64()!=Some(1240492){return None;}
    let geo=links(g,0,&root.fields["m_subNodes"],"Geometry",1)?.into_iter().next()?;
    if geo!=1||g.objects.iter().filter(|o|o.class_name=="Geometry").count()!=1{return None;}
    let f=&g.objects[geo].fields;if f["m_flags"].as_i64()!=Some(7)||!empty(&f["m_sharedSurfInfo"]){return None;}
    let faces=links(g,geo,&f["m_pFaces"],"Face",12)?;let edges=links(g,geo,&f["m_pEdges"],"Edge",32)?;
    if g.objects.iter().filter(|o|o.class_name=="Face").count()!=12||g.objects.iter().filter(|o|o.class_name=="Edge").count()!=32{return None;}
    let mut ghost=BTreeSet::new();let mut active=BTreeSet::new();let mut ghost_tokens=BTreeSet::new();let mut active_tokens=BTreeSet::new();
    for i in faces{
        let o=&g.objects[i];let f=&o.fields;let t=tag(f)?;
        if !empty(&f["m_faceRegions"])||!null(&f["m_oBackgroundFilling"])||f["m_cutType"].as_i64()!=Some(0)
            ||link(g,i,&f["m_pSurf"],"Plane").is_none(){return None;}
        if null(&f["m_pFirstLoop"]){
            if !matches!(t,38|43)||f["m_faceFlags_v9"].as_i64()!=Some(6)||f["m_GInfo"]["m_flags"].as_i64()!=Some(33284)
                ||!null(&f["m_pGFilling"])||!ghost.insert(t)||!ghost_tokens.insert(o.token){return None;}
        }else{
            if !matches!(f["m_faceFlags_v9"].as_i64(),Some(4|6))||f["m_GInfo"]["m_flags"].as_i64()!=Some(557572)
                ||link(g,i,&f["m_pFirstLoop"],"EdgeLoop").is_none()||link(g,i,&f["m_pGFilling"],"GFilling").is_none()
                ||!active.insert(t)||!active_tokens.insert(o.token){return None;}
        }
    }
    if ghost!=BTreeSet::from([38,43])||active!=BTreeSet::from([0,1,2,5,9,13,48,51,53,55])||!ghost_tokens.is_disjoint(&active_tokens){return None;}
    let mut dormant=BTreeSet::new();let mut live=BTreeSet::new();
    for i in edges{
        let f=&g.objects[i].fields;let t=tag(f)?;
        if !empty(&f["m_interiorEdgePnts"])||f["m_GInfo"]["m_flags"].as_i64()!=Some(557572){return None;}
        let next=f["m_next"].as_array()?;let prev=f["m_prev"].as_array()?;let p=f["m_pFace"].as_array()?;
        if next.len()!=2||prev.len()!=2||p.len()!=2{return None;}
        let p=p.iter().map(|x|x["pointer_token"].as_u64()?.try_into().ok()).collect::<Option<BTreeSet<u32>>>()?;
        if p.len()!=2{return None;}
        if next.iter().chain(prev).all(null){
            if f["m_flags"].as_i64()!=Some(7)||!dormant.insert(t)
                ||p.intersection(&ghost_tokens).count()!=1||p.intersection(&active_tokens).count()!=1{return None;}
        }else{
            if !matches!(f["m_flags"].as_i64(),Some(6|7))||!live.insert(t)||next.iter().chain(prev).any(null)
                ||!p.is_subset(&active_tokens){return None;}
        }
    }
    (dormant==BTreeSet::from([39,40,41,42,44,45,46,47])&&live.len()==24&&live.is_disjoint(&dormant)).then_some(())
}
