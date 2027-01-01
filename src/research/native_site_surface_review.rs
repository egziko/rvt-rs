//! Exact, opt-in source reader for the two licensed M36 legacy-terrain pairs.
//! Owns the very bytes it validates; cannot be applied to an independently
//! opened handle. No IFC writer, quantity, colour or production integration.
use anyhow::{Context, Result, ensure};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use crate::{RevitFile, control::WalkerControl, reader::OpenLimits};
use crate::research::{
    graph_value::Fv,
    native_document::{extract_graphs, Options, Record, Summary},
    native_graphics_traversal::select_graphics,
    native_parameters::ObjectGraph,
    native_saved_mesh::pointer,
    revit_global_ids::{expand_ifc_guid, sub_element_global_id, stored_global_ids, project_guid_of, revit_ifc_global_id, SITE_ELEMENT_ID},
};
const PIN_2024: &str = "b8649916734ffbaf5eec0a0c374836c9021b65804194bc0efa3886ce796be794";
const PIN_2026: &str = "c3805c523b5bec657ac651e2c37e4bbf631df031bd600480316e183643188b0c";
pub(crate) const MAX_FILE: usize = 512 * 1024;
const MAX_MESH: usize = 1000;
const MAX_RECORD: usize = 64 * 1024;
const IDENTITY: [[f64; 4]; 4] = [[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,0.],[0.,0.,0.,1.]];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub(crate) enum Role { Ground, Subregion { host: u32 }, Underpad { host: u32, pad: u32 } }
#[derive(Debug, Clone, Serialize)]
pub(crate) struct RecordWitness {
    pub stream: String,
    pub channel: u64,
    pub group_marker_offset: usize,
    pub group_record_offset: usize,
    pub inflated_record_offset: Option<usize>,
    pub body_bytes: usize,
    pub body_sha256: String,
}
#[derive(Debug, Serialize)]
pub(crate) struct OpenMesh {
    /// Project-local feet; writer localises only geographic occurrences.
    pub vertices_feet: Vec<[f64;3]>,
    pub normals: Vec<[f64;3]>,
    pub triangles: Vec<[u32;3]>,
    pub source_path: [usize;5],
    pub graphics_path: [usize;3],
}
#[derive(Debug, Serialize)]
pub(crate) enum Carrier {
    SiteItems { first: usize, count: usize },
    Geographic { occurrence_guid: String, type_guid: String, origin_feet: [f64;3], storey_index: usize },
}
#[derive(Debug, Serialize)]
pub(crate) struct Owner {
    pub id: u32,
    pub source_guid: String,
    pub name: String,
    pub role: Role,
    pub source: RecordWitness,
    pub graphics: RecordWitness,
    pub meshes: Vec<OpenMesh>,
    pub carrier: Carrier,
}
#[derive(Debug, Serialize)]
pub(crate) struct TerrainRegistry {
    pub release: u32,
    pub source_sha256: String,
    pub phase: i64,
    pub primary_owner: u32,
    pub existing_site_guid: String,
    pub owners: BTreeMap<u32, Owner>,
}
/// The only result from a successful read. Future STEP-only caller must
/// consume this pair, never blend registry with another parsed handle.
/// Model attachment still verifies site/Level1/pad and GUID collisions.
pub(crate) struct VerifiedTerrain { file: RevitFile, registry: TerrainRegistry }
impl VerifiedTerrain {
    pub(crate) fn into_parts(self) -> (RevitFile, TerrainRegistry) { (self.file, self.registry) }
}
fn sha(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}
fn identify(bytes: &[u8], limits: OpenLimits) -> Result<(u32,String)> {
    ensure!(bytes.len() <= MAX_FILE && bytes.len() as u64 <= limits.max_file_bytes, "terrain review input budget");
    let digest = sha(bytes);
    let release = match (bytes.len(), digest.as_str()) {
        (454656, PIN_2024) => 2024, (471040, PIN_2026) => 2026,
        _ => anyhow::bail!("terrain review requires exact pinned public source bytes"),
    };
    Ok((release,digest))
}
fn id(v: &Fv) -> Option<i64> {
    v.get("m_id")?.get("m_id64").or_else(||v.get("m_id")?.get("m_id"))?.as_i64()
}
fn positive(v: i64) -> Result<u32> { ensure!(v > 0,"invalid owner/link id"); Ok(u32::try_from(v)?) }
fn ids(v: &Fv) -> Result<BTreeSet<u32>> {
    let a=v.as_array().context("expected id list")?;
    let mut out=BTreeSet::new();
    for x in a { ensure!(out.insert(positive(id(x).context("link id absent")?)?),"duplicate link"); }
    Ok(out)
}
fn exact_ptr(g: &ObjectGraph, body: &[u8], source: usize, p: &Fv, expected: &str) -> Result<usize> {
    let off = usize::try_from(p["offset"].as_u64().context("pointer offset")?)?;
    let tok = p["pointer_token"].as_u64().context("pointer token")?;
    ensure!(tok != 0 && tok <= u32::MAX as u64, "null/sentinel pointer");
    let end=off.checked_add(4).context("pointer overflow")?;
    ensure!(u32::from_le_bytes(body.get(off..end).context("pointer outside body")?.try_into()?) as u64==tok,"raw token mismatch");
    let t=pointer(g,source,p)?.context("missing target")?;
    let obj=g.objects.get(t).context("target index")?;
    ensure!(obj.class_name==expected,"unexpected pointer class");
    let edges=g.edges.iter().filter(|e|e.source_object_index==source&&e.pointer_offset==off).collect::<Vec<_>>();
    if edges.len()==1 {
        let e=edges[0];
        ensure!(e.target_object_index==t&&e.pointer_token as u64==tok&&e.target_class_tag==obj.class_tag,"exact graph edge mismatch");
    } else {
        ensure!(edges.is_empty()&&tok!=u32::MAX as u64&&g.objects.iter().filter(|x|x.token as u64==tok).count()==1&&obj.token as u64==tok,"unproved reference pointer");
    }
    if let Some(tag)=p["class_tag"].as_u64(){
        ensure!(tag==obj.class_tag as u64&&u16::from_le_bytes(body.get(end..end.checked_add(2).context("tag overflow")?).context("tag outside body")?.try_into()?) as u64==tag,"raw pointer tag mismatch");
    } else {
        ensure!(p["class_tag"].is_null(),"invalid pointer tag kind");
    }
    Ok(t)
}
fn witness(r: &Record, channel: u64) -> Result<RecordWitness> {
    let s=&r.source;
    let body=r.body.as_ref().context("body absent")?;
    ensure!(r.channel==channel && s.group.channel==channel && s.group.content_key.is_none() &&
        body.len()==s.body_bytes && body.len()<=MAX_RECORD && sha(body)==s.body_sha256 &&
        s.stream.starts_with("Partitions/"), "invalid record source witness");
    Ok(RecordWitness { stream:s.stream.clone(), channel, group_marker_offset:s.group.first_marker_offset,
        group_record_offset:s.group_record_offset, inflated_record_offset:s.group.inflated_offset.and_then(|v|v.checked_add(s.group_record_offset)),
        body_bytes:s.body_bytes, body_sha256:s.body_sha256.clone() })
}
fn complete(s: &Summary, release: u32, n: usize) -> Result<()> {
    ensure!(s.revit_version==release && s.complete_graph_records==n && s.emitted_records==n &&
        s.current_records_outside_route==0 && s.unsupported_graph_records==0 && s.unsupported_metadata_records==0 &&
        s.unread_partitions.is_empty() && s.refused_graph_ids.is_empty() && s.refused_graph_classes.is_empty() &&
        s.requested_ids_absent_from_index.is_empty() && s.routed_to_unread_partitions.is_empty() &&
        s.selected_ids_without_records.is_empty() && s.skipped_historical_records==0 && s.graveyard_records==0 && s.skipped_embedded_content_groups==0,
        "incomplete current source/graphics census");
    Ok(())
}
type Census = BTreeMap<u32,(String,Option<usize>)>;
// BEGIN M35_SCOPE_ADAPTER
// This is the sole crate-internal dependency unavailable in the retained older rlib.
fn scope_census(rf: &mut RevitFile, release: u32, control: &WalkerControl) -> Result<(i64,Census)> {
    control.check()?;
    ensure!(rf.export_phase().is_none(),"alternate phase is not qualified");
    let phase=rf.phase_filter();
    let design=crate::research::partition_design_options::compute_design_options(rf)?;
    control.check()?;
    ensure!(!phase.terrain_census_unproven(Some(release)), "terrain census unproven");
    let chosen=phase.export_phase().context("phase missing")?;
    ensure!(phase.order.last()==Some(&chosen),"not last phase");
    let (known,uncertain)=phase.terrain_omissions(&design);
    ensure!(uncertain.is_empty(),"terrain scope unproven");
    let mut out=Census::new();
    for owner in known {
        ensure!(out.insert(owner.element_id.context("owner id missing")?,(owner.stream.context("stream missing")?,owner.offset)).is_none(),"duplicate census owner");
    }
    Ok((chosen,out))
}
// END M35_SCOPE_ADAPTER

fn vec3(v: &Fv) -> Result<[f64;3]> {
    let a=v.as_array().context("expected xyz")?;
    ensure!(a.len()==3,"expected 3 coordinates");
    let p=[a[0].as_f64().context("x")?,a[1].as_f64().context("y")?,a[2].as_f64().context("z")?];
    ensure!(p.iter().all(|v|v.is_finite()&&v.abs()<=1e6),"unbounded xyz");
    Ok(p)
}
fn sub(a:[f64;3],b:[f64;3])->[f64;3] { std::array::from_fn(|i|a[i]-b[i]) }
fn cross(a:[f64;3],b:[f64;3])->[f64;3] { [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]] }
fn dot(a:[f64;3],b:[f64;3])->f64 { (0..3).map(|i|a[i]*b[i]).sum() }
fn mesh(fields:&Fv, source_path:[usize;5], graphics_path:[usize;3])->Result<OpenMesh> {
    ensure!(fields["m_normalsFlag"].as_u64()==Some(0),"unsupported normal binding");
    let p=fields["m_pointsArr"].as_array().context("points")?;
    let n=fields["m_normalsArr"].as_array().context("normals")?;
    let f=fields["m_facetsArr"].as_array().context("facets")?;
    ensure!(!p.is_empty() && p.len()<=MAX_MESH && n.len()==p.len() && !f.is_empty() && f.len()<=MAX_MESH,"mesh budget or binding");
    let vertices_feet=p.iter().map(vec3).collect::<Result<Vec<_>>>()?;
    let normals=n.iter().map(vec3).collect::<Result<Vec<_>>>()?;
    ensure!(normals.iter().all(|&n| (0.999f64.powi(2)..1.001f64.powi(2)).contains(&dot(n,n))),"nonunit normal");
    let mut triangles=Vec::new();let mut seen=BTreeSet::new();
    for t in f {
        let a=t.as_array().context("facet")?;
        ensure!(a.len()==3,"facet arity");
        let mut index=[0u32;3];
        for i in 0..3 { index[i]=u32::try_from(a[i].as_u64().context("facet index")?)?;ensure!((index[i] as usize)<p.len(),"facet index out of range"); }
        let mut key=index;key.sort_unstable();ensure!(seen.insert(key),"duplicate facet");
        let [u,v,w]=index.map(|i|i as usize);
        let normal=cross(sub(vertices_feet[v],vertices_feet[u]),sub(vertices_feet[w],vertices_feet[u]));
        ensure!(dot(normal,normal)>1e-24 && [u,v,w].iter().any(|&i|dot(normal,normals[i])>0.),"degenerate or inverted facet");
        triangles.push(index);
    }
    Ok(OpenMesh { vertices_feet,normals,triangles,source_path,graphics_path })
}
fn bounds(meshes:&[OpenMesh])->Result<[[f64;3];2]> {
    let mut b=[[f64::INFINITY;3],[f64::NEG_INFINITY;3]];
    for p in meshes.iter().flat_map(|m|&m.vertices_feet) {for i in 0..3 {b[0][i]=b[0][i].min(p[i]);b[1][i]=b[1][i].max(p[i]);}}
    ensure!(b.iter().flatten().all(|v|v.is_finite()),"empty or nonfinite body");
    Ok(b)
}
fn bbox(v:&Fv)->Result<[[f64;3];2]> {
    let a=v.as_array().context("bbox")?;ensure!(a.len()==2,"bbox arity");Ok([vec3(&a[0])?,vec3(&a[1])?])
}
fn graph<'a>(r:&'a Record, class:&str, owner:u64, channel:u64)->Result<&'a ObjectGraph> {
    ensure!(r.status=="complete_bounded_graph" && r.channel==channel && r.class_name.as_deref()==Some(class) &&
        r.identity.element_id==owner && r.diagnostic.is_none(),"incomplete owner graph");
    let g=r.graph.as_ref().context("graph absent")?;
    ensure!(g.objects.first().is_some_and(|o|o.class_name==class),"wrong root class");
    Ok(g)
}
fn roles(records:&BTreeMap<u64,Record>,phase:i64)->Result<BTreeMap<u32,Role>> {
    let mut out=BTreeMap::new();
    for (&owner,r) in records {
        let g=graph(r,"SiteSurface",owner,102)?;
        let s=&g.objects[0].fields;
        ensure!(id(&s["m_id"])==Some(owner as i64) && id(&s["m_unplacedOwnerId"])==Some(-1) &&
            id(&s["m_famId"])==Some(-1) && id(&s["m_ownerDBViewId"])==Some(-1) &&
            s["m_dummy"].as_bool()==Some(false) && s["m_moribund"].as_bool()==Some(false) &&
            s["m_docAccess"]["m_pDoc"]["pointer_token"].as_u64()==Some(1) &&
            id(&s["m_createdPhaseId"])==Some(phase) && id(&s["m_demolishedPhaseId"])==Some(-1) &&
            matches!(id(&s["m_designOptionId"]),Some(-1|-4)), "unqualified placed scope");
        let link=|key:&str|id(&s[key]).with_context(||format!("missing {key}"));
        let host=link("m_hostId")?;let top=link("m_hostTopId")?;let constr=link("m_constrainingSurfaceId")?;
        let role=if s["m_isSiteArea"].as_bool().context("site area flag")? {
            let host=positive(host)?;
            ensure!(top==host as i64 && constr==-1,"subregion role");
            let h=&graph(records.get(&(host as u64)).context("subregion host absent")?,"SiteSurface",host as u64,102)?.objects[0].fields;
            ensure!(h["m_isSiteArea"].as_bool()==Some(false) && ids(&h["m_siteAreas"])?.contains(&(owner as u32)) && r.identity.owning_element_id==host as i64,"subregion reciprocal link");
            Role::Subregion{host}
        } else if constr>0 {
            let host=positive(constr)?;let pad=positive(link("m_boundaryElemId")?)?;
            let h=&graph(records.get(&(host as u64)).context("pad host absent")?,"SiteSurface",host as u64,102)?.objects[0].fields;
            ensure!(h["m_isSiteArea"].as_bool()==Some(false) && ids(&h["m_dividingBoundaries"])?.contains(&pad) && host as u64!=owner && !records.contains_key(&(pad as u64)) && r.identity.owning_element_id==pad as i64,"underpad reciprocal link");
            Role::Underpad{host,pad}
        } else {
            ensure!(constr==-1 && host==-1 && top==-1 && r.identity.owning_element_id==-1,"ground reciprocal role");
            Role::Ground
        };
        out.insert(positive(owner as i64)?,role);
    }
    ensure!(out.values().filter(|r|matches!(r,Role::Ground)).count()==2 && out.values().filter(|r|matches!(r,Role::Subregion{..})).count()==1 && out.values().filter(|r|matches!(r,Role::Underpad{..})).count()==1,"role census");
    for r in out.values() {match r {Role::Subregion{host}|Role::Underpad{host,..}=>ensure!(out.get(host)==Some(&Role::Ground),"host is not direct ground"),_=>{}}}
    Ok(out)
}
fn owner_meshes(r:&Record,gr:&Record,owner:u64,role:Role,control:&WalkerControl)->Result<Vec<OpenMesh>> {
    let g=graph(r,"SiteSurface",owner,102)?;let gg=graph(gr,"GElement",owner,103)?;
    let body=r.body.as_ref().context("source body")?;let gb=gr.body.as_ref().context("graphics body")?;
    ensure!(gg.objects[0].fields["m_elementId"].as_u64()==Some(owner),"graphics owner identity");
    let mut paths=Vec::new();
    let drivers=g.objects[0].fields["m_drivers"].as_array().context("drivers")?;
    ensure!(!drivers.is_empty()&&drivers.len()<=8,"driver budget");
    for ptr in drivers {
        control.check()?;
        let d=exact_ptr(g,body,0,ptr,"TriangulationDriver")?;
        let mem=g.objects[d].fields["m_pMementos"].as_array().context("mementos")?;
        ensure!(!mem.is_empty()&&mem.len()<=8,"memento budget");
        for mp in mem {
            let m=exact_ptr(g,body,d,mp,"TriangulationDriverMemento")?;
            let q=exact_ptr(g,body,m,&g.objects[m].fields["m_pMesh"],"GPolyMesh")?;
            let t=exact_ptr(g,body,q,&g.objects[q].fields["m_pFacetedTopology"],"FacetedTopology0")?;
            paths.push([0,d,m,q,t]);
        }
    }
    ensure!(paths.len()==paths.iter().collect::<BTreeSet<_>>().len(),"duplicate source path");
    let selection=select_graphics(gg);
    let expected=if matches!(role,Role::Underpad{..}){2}else{1};
    ensure!(selection.diagnostics.is_empty() && selection.rejected_filters==0 && selection.excluded_visibility_branches==0 &&
        selection.excluded_rendered_assets==0 && selection.selected.len()==expected,"graphics selection incomplete");
    let mut used=BTreeSet::new();let mut meshes=Vec::new();
    for sel in &selection.selected {
        control.check()?;
        ensure!(sel.source_owner_id.is_none()&&!sel.hidden&&!sel.filtered&&sel.path==[0,sel.object_index]&&sel.world_transform==IDENTITY,"not a direct own graphic carrier");
        let o=gg.objects.get(sel.object_index).context("graphics mesh index")?;
        ensure!(o.class_name=="GPolyMesh"&&id(&o.fields["m_materialID"])==Some(-1),"unqualified mesh/material");
        let links=gg.objects[0].fields["m_subNodes"].as_array().context("subnodes")?.iter().filter(|p|pointer(gg,0,p).ok().flatten()==Some(sel.object_index)).collect::<Vec<_>>();
        ensure!(links.len()==1&&exact_ptr(gg,gb,0,links[0],"GPolyMesh")?==sel.object_index,"unproved direct graphics path");
        let t=exact_ptr(gg,gb,sel.object_index,&o.fields["m_pFacetedTopology"],"FacetedTopology0")?;
        let topology=&gg.objects[t].fields;
        let matches=paths.iter().filter(|p|g.objects[p[4]].fields==*topology).collect::<Vec<_>>();
        ensure!(matches.len()==1 && used.insert(*matches[0]),"ambiguous/repeated own source memento");
        meshes.push(mesh(topology,*matches[0],[0,sel.object_index,t])?);
    }
    let b=bounds(&meshes)?;
    ensure!(bbox(&gg.objects[0].fields["m_tightbBox"])?==b && bbox(&gg.objects[0].fields["m_bBox"])?==b,"source graphic extent mismatch");
    Ok(meshes)
}
/// Only entry: owns and verifies bytes before parsing, then returns the
/// corresponding handle/registry together. Caller must refuse incompatible
/// options and still establish real model site, storey, pad and GUID mapping.
pub(crate) fn read_verified(bytes:Vec<u8>,mut limits:OpenLimits,control:&WalkerControl)->Result<VerifiedTerrain> {
    control.check()?;
    let (release,source_sha256)=identify(&bytes,limits)?;
    ensure!(!std::env::vars_os().any(|(k,_)|k.to_string_lossy().starts_with("RVT_")),"ambient research switches");
    limits.max_file_bytes=limits.max_file_bytes.min(MAX_FILE as u64);
    limits.max_stream_bytes=limits.max_stream_bytes.min(4*1024*1024);
    limits.inflate_limits.max_output_bytes=limits.inflate_limits.max_output_bytes.min(4*1024*1024);
    let mut file=RevitFile::open_bytes_with_limits(bytes,limits)?;
    ensure!(file.basic_file_info()?.version==release&&file.layout_release()?==release,"save/layout mismatch");
    let (phase,census)=scope_census(&mut file,release,control)?;
    ensure!(census.len()==4,"placed owner census mismatch");
    let mut records=BTreeMap::new();
    let opts=Options {selected_classes:BTreeSet::from(["SiteSurface".to_owned()]),channels:[102].into(),record_extras:true,keep_body:true,max_group_bytes:2*1024*1024,max_graph_values:10000,max_graph_objects:256,..Default::default()};
    control.check()?;
    let summary=extract_graphs(&mut file,&opts,|r| {
        control.check()?;
        ensure!(records.len()<4 && records.insert(r.identity.element_id,r).is_none(),"duplicate or excessive source owners");
        Ok(())
    })?;
    control.check()?;
    complete(&summary,release,4)?;
    ensure!(records.keys().copied().eq(census.keys().map(|id|*id as u64)),"graph/census owner mismatch");
    let mut graphics=BTreeMap::new();
    let opts=Options {selected_ids:records.keys().copied().collect(),channels:[103].into(),record_extras:true,keep_body:true,max_group_bytes:2*1024*1024,max_graph_values:10000,max_graph_objects:256,..Default::default()};
    let summary=extract_graphs(&mut file,&opts,|r| {
        control.check()?;
        ensure!(graphics.len()<4&&graphics.insert(r.identity.element_id,r).is_none(),"duplicate or excessive graphics owners");
        Ok(())
    })?;
    control.check()?;
    complete(&summary,release,4)?;
    ensure!(graphics.keys().eq(records.keys()),"graphics owner census mismatch");
    let roles=roles(&records,phase)?;
    let primary=*roles.iter().find(|(_,r)|**r==Role::Ground).context("primary ground missing")?.0;
    ensure!(roles.keys().next()==Some(&primary),"ambiguous primary ground");
    let stored=stored_global_ids(&mut file,&BTreeSet::new());
    let existing_site_guid=stored.site.or_else(||project_guid_of(&mut file).map(|guid|revit_ifc_global_id(guid,SITE_ELEMENT_ID as u32))).context("site GUID absent")?;
    ensure!(expand_ifc_guid(&existing_site_guid).is_some(),"invalid site GUID");
    let mut unique_guids=BTreeSet::from([existing_site_guid.clone()]);
    let mut owners=BTreeMap::new();let mut first=0usize;
    for (&owner,r) in &records {
        control.check()?;
        let id=u32::try_from(owner)?;
        let gr=&graphics[&owner];let role=roles[&id];
        let source=witness(r,102)?;let gw=witness(gr,103)?;
        let (stream,offset)=&census[&id];
        ensure!(source.stream==*stream && source.inflated_record_offset==*offset && offset.is_some(),"phase/source record location mismatch");
        let source_guid=r.derived_default_ifc_guid.clone().context("owner GUID missing")?;
        ensure!(r.derived_identifier_diagnostic.is_none() && gr.derived_identifier_diagnostic.is_none() && expand_ifc_guid(&source_guid).is_some() && unique_guids.insert(source_guid.clone()) && gr.derived_default_ifc_guid.as_ref()==Some(&source_guid),"ambiguous owner GUID");
        let meshes=owner_meshes(r,gr,owner,role,control)?;
        let name=format!("{}:{id}",if matches!(role,Role::Subregion{..}) {"Subregion"} else {"Surface"});
        let carrier=if release==2024||id==primary {
            let start=first;first+=meshes.len();Carrier::SiteItems{first:start,count:meshes.len()}
        } else {
            let type_guid=sub_element_global_id(&source_guid,2048).context("instance type GUID")?;
            ensure!(unique_guids.insert(type_guid.clone()),"type GUID collision");
            Carrier::Geographic{occurrence_guid:source_guid.clone(),type_guid,origin_feet:bounds(&meshes)?[0],storey_index:0}
        };
        owners.insert(id,Owner{id,source_guid,name,role,source,graphics:gw,meshes,carrier});
    }
    let meshes=owners.values().flat_map(|o|&o.meshes).collect::<Vec<_>>();
    ensure!(meshes.len()==5 && meshes.iter().map(|m|m.vertices_feet.len()).sum::<usize>()==132 &&
        meshes.iter().map(|m|m.triangles.len()).sum::<usize>()==140 &&
        first==if release==2024{5}else{1},"qualified topology census mismatch");
    ensure!(file.unread_streams().is_empty(),"unread source streams");
    control.check()?;
    Ok(VerifiedTerrain {file,registry:TerrainRegistry {release,source_sha256,phase,primary_owner:primary,existing_site_guid,owners}})
}
