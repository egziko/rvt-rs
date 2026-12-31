//! Explicit pinned public HVAC valve review only. No ordinary or Qto admission.
use super::{m23_valve_shell as shell, SavedElement, saved_element_status};
use crate::{
    RevitFile,
    control::{Stage, WalkerControl},
    native_document::{self, Options, Record},
    native_graphics_traversal::select_graphics_with_resolver_at_detail,
    native_parameters::ObjectGraph,
    native_saved_mesh::{self, GraphicsMeshes, Primitive, recovery::SavedMeshRecovery},
    schema_registry::{self, Registry},
};
use anyhow::{Context, Result, ensure};
use std::collections::{BTreeMap, BTreeSet};

pub(super) const SOURCE_SHA: &str = shell::SOURCE_SHA;
const PINS: &str = include_str!("M23-VALVE-OWNER-PINS-COMPACT.json");

pub(super) fn expected_file_sha(ids: &BTreeSet<u64>) -> Option<&'static str> {
    // Exact complete selected cohort only. No new path for subsets or other IDs.
    if ids.len() != 71 { return None; }
    let manifest: serde_json::Value = serde_json::from_str(PINS).ok()?;
    if manifest["source_sha256"].as_str()? != SOURCE_SHA { return None; }
    let roots = manifest["roots"].as_array()?;
    let admitted: BTreeSet<_> = roots.iter()
        .filter(|r| r["qualified_source_review_candidate"].as_bool()==Some(true))
        .map(|r| r["root_public_native_id"].as_u64())
        .collect::<Option<_>>()?;
    (admitted.len()==71 && &admitted==ids).then_some(SOURCE_SHA)
}

fn id(v: &crate::graph_value::Fv) -> Option<u64> {
    if let Some(n) = v.as_i64() { return u64::try_from(n).ok().filter(|&i| i>0); }
    ["m_id", "m_id64"].iter().find_map(|k| v.get(k).and_then(id))
}

fn valid(p: &Primitive) -> bool {
    !p.hidden && !p.filtered && p.regions.is_empty()
        && !p.vertices.is_empty() && p.vertices.len()<=100_000
        && !p.triangles.is_empty() && p.triangles.len()<=100_000
        && p.vertices.iter().flatten().all(|v|v.is_finite())
        && p.normals.len()==p.vertices.len()
        && p.normals.iter().flatten().all(|v|v.is_finite())
        && p.triangles.iter().all(|t| t[0]!=t[1]&&t[1]!=t[2]&&t[2]!=t[0]
            && t.iter().all(|&i|(i as usize)<p.vertices.len()))
}

// Independent native face census on both drawn owners; excludes carrier93
// (replaced as a whole) and the exact empty carrier7. All other faces must
// decode normally, not be guessed or remeshed.
fn expected_faces(owner: u64) -> Result<BTreeMap<(usize,i64),usize>> {
    ensure!(matches!(owner,5918188|5982769),"unexpected valve owner");
    let mut out=BTreeMap::new();
    let side=if owner==5918188{36}else{24};
    let rim=if owner==5918188{30}else{34};
    let curved=if owner==5918188{32}else{36};
    for (carrier, tags, counts) in [
        (89,vec![13,18,23,25,27,29],vec![2*side,2*side,side,side,side,side]),
        (90,vec![32,37,42,44,46,48],vec![64,64,32,32,32,32]),
        (91,vec![51,54,57,59],vec![34,34,36,36]),
        (92,vec![62,65,68,70],vec![rim,rim,curved,curved]),
        (94,vec![92,95,98,100],vec![34,34,36,36]),
        (95,vec![103,106,109,111],vec![42,42,44,44]),
        (96,vec![114,121,128,130,132,134,136,138],vec![4,4,2,2,2,2,2,2]),
    ] {
        for (tag,n) in tags.into_iter().zip(counts) {
            ensure!(out.insert((carrier,tag),n).is_none(),"duplicate retained face");
        }
    }
    Ok(out)
}

fn complete_graphics(
    id:u64, reg:&Registry, records:&BTreeMap<u64,Record>,
    cache:&mut BTreeMap<u64,shell::ReviewCarrier>,
    control:&WalkerControl,
)->Result<(GraphicsMeshes,u64)>{
    control.check()?;
    let v=shell::validate_root_review(SOURCE_SHA,id,reg,records)?;
    let r=&records[&id];
    let owner=&records[&v.owner_id];
    let og=owner.graph.as_ref().context("missing drawn valve owner")?;
    let rg=r.graph.as_ref().context("missing valve root")?;
    let resolver=|i| if i==v.owner_id {Some(og)} else {None};
    let s=select_graphics_with_resolver_at_detail(rg,&resolver,3);
    ensure!(s.diagnostics.is_empty() && s.excluded_rendered_assets==0
        && s.selected.len()==9 && s.selected.iter().all(|p|
            p.source_owner_id==Some(v.owner_id) && !p.hidden && !p.filtered
            && !p.rendered_asset_mesh)
        && s.selected.iter().map(|p|p.object_index)
           .eq([89,90,91,92,93,94,95,96,7]),
        "M23 exact ordered valve carrier census differs");
    ensure!(v.carrier_index==93 && v.placement_index==4
        && s.selected[4].world_transform==v.world_transform,
        "M23 selected carrier placement differs");
    let empty=og.objects.get(7).context("missing empty carrier")?;
    ensure!(empty.class_name=="Geometry"
        && empty.fields["m_pFaces"].as_array().is_some_and(|a|a.is_empty())
        && empty.fields["m_pEdges"].as_array().is_some_and(|a|a.is_empty())
        && empty.fields["m_sharedSurfInfo"].as_array().is_some_and(|a|a.is_empty()),
        "M23 ninth carrier not the witnessed empty geometry");

    // Run the actual ordinary face decoder. Only the exact pinned
    // failed carrier may have been discarded by that decoder. No broad
    // diagnostic waiver and no Hermite/planar/chord environment switches.
    let mut meshes=native_saved_mesh::recovery::with_recovery(
        Some(SavedMeshRecovery::Standard), ||native_saved_mesh::graphics_with_resolver_at_detail(rg,&resolver,3));
    let refusal=if v.owner_id==5918188 {
        "object 93: triangulated area mismatch: 0.00029813256836361447 vs 0.00027894587572249024"
    } else {
        "object 93: triangulated area mismatch: 0.00029813256836362277 vs 0.00027894587572249024"
    };
    ensure!(meshes.diagnostics.len()==1 && meshes.diagnostics[0]==refusal
        && meshes.unbounded_faces==0 && meshes.empty_trim_faces==0
        && meshes.quantity_auxiliary_faces==0 && !meshes.has_collapsed_ruled_profile
        && !meshes.m12_review_faceted_surface && !meshes.m20_review_sink_surface
        && meshes.excluded_rendered_assets==0,
        "M23 ordinary decoder did not reproduce the sole pinned refusal");
    let mut expected=expected_faces(v.owner_id)?;
    let mut retained=BTreeMap::<(usize,i64),Primitive>::new();
    for p in std::mem::take(&mut meshes.primitives) {
        let key=(p.object_index,p.face_tag);
        ensure!(p.source_owner_id==Some(v.owner_id) && valid(&p)
            && expected.remove(&key)==Some(p.triangles.len())
            && retained.insert(key,p).is_none(),
            "M23 retained ordinary source face or triangle census differs");
    }
    ensure!(expected.is_empty() && retained.len()==36,"M23 retained native geometry incomplete");
    if !cache.contains_key(&v.owner_id) {
        ensure!(cache.len()<2,"M23 local carrier cache bound");
        cache.insert(v.owner_id,shell::review_annular_carrier(SOURCE_SHA,owner,reg,93)?);
    }
    let repaired=&cache[&v.owner_id];
    ensure!(repaired.faces.len()==6 && repaired.faces.iter().map(|f|f.triangles.len()).sum::<usize>()==384
        && repaired.faces.iter().map(|f|f.face_tag).eq([73,76,79,84,87,90]),
        "M23 replacement source carrier census differs");
    // Preserve ordinary face ordering within each source carrier.
    // In the actual selected graph the face vector is ordered by these tags;
    // verify independently before consuming the retained map.
    for p in &s.selected[..8] {
        control.check()?;
        if p.object_index==93 {
            for f in &repaired.faces {
                ensure!(f.render_style_id == -1,"M23 analytic face style differs");
                let mut q=Primitive{
                    source_owner_id:Some(v.owner_id),object_index:93,face_tag:f.face_tag,
                    render_style_id:f.render_style_id,material_id:None,
                    vertices:f.vertices.clone(), normals:if f.normals.len()==f.vertices.len(){
                        f.normals.clone()
                    }else{vec![f.normal;f.vertices.len()]},
                    triangles:f.triangles.clone(),hidden:false,filtered:false,regions:Vec::new(),
                };
                ensure!(valid(&q),"M23 invalid local replacement primitive");
                native_saved_mesh::transform(&mut q,v.world_transform)?;
                ensure!(valid(&q),"M23 invalid placed replacement primitive");
                meshes.primitives.push(q);
            }
        }else{
            let g=&og.objects[p.object_index];
            let mut last=None;
            for fp in g.fields["m_pFaces"].as_array().context("M23 ordinary carrier face vector absent")? {
                let fi=native_saved_mesh::pointer(og,p.object_index,fp)?.context("null ordinary face pointer")?;
                let tag=og.objects.get(fi).context("ordinary face absent")?.fields["m_GInfo"]["m_tag"].as_i64().context("ordinary face tag absent")?;
                ensure!(last.is_none_or(|t| tag>t),"M23 ordinary face ordering differs");
                last=Some(tag);
                meshes.primitives.push(retained.remove(&(p.object_index,tag)).context("M23 ordinary face not retained")?);
            }
        }
    }
    ensure!(retained.is_empty() && meshes.primitives.len()==42,"M23 whole valve source face census differs");
    // The sole expected refusal has now been replaced by the independently
    // validated complete source carrier. These surfaces may only go to the
    // separate review writer branch, never any ordinary quantity collector.
    meshes.diagnostics.clear();
    meshes.m23_review_valve_surface=true;
    meshes.m12_review_faceted_carriers=9;
    Ok((meshes,v.owner_id))
}

pub fn extract(
    file:&mut RevitFile, ids:&BTreeSet<u64>, max_graph_values:usize,control:&WalkerControl,
)->Result<Vec<SavedElement>>{
    ensure!(expected_file_sha(ids)==Some(SOURCE_SHA) && file.m23_review_source_verified()
        && file.basic_file_info()?.version==2024 && file.layout_release()?==2024,
        "M23 exact pinned public valve source scope refused");
    // Refuse ambient research switches in this explicit review only.
    ensure!(!std::env::vars_os().any(|(k,_)|k.to_string_lossy().starts_with("RVT_")),
        "M23 review requires ordinary saved graphics without ambient RVT_ switches");
    control.check()?;
    let reg=schema_registry::parse(&native_document::read_single(file,"Formats/Latest")?)?;
    let mut records=BTreeMap::<u64,Record>::new();
    let mut attempted=BTreeSet::new();
    let mut opts=Options{
        selected_ids:ids.clone(),channels:BTreeSet::from([103]),keep_body:true,record_extras:true,
        graph_fields:None,max_graph_values:max_graph_values.min(3_000_000),max_graph_objects:1_000_000,
        value_source:None,releases:2024..=2024,..Options::default()
    };
    for depth in 0..=8 {
        control.check()?;
        attempted.extend(opts.selected_ids.iter().copied());
        ensure!(attempted.len()<=256,"M23 owner closure budget");
        let summary=native_document::extract_graphs(file,&opts,|r|{
            control.check()?;
            ensure!(opts.selected_ids.contains(&r.identity.element_id)
                && records.insert(r.identity.element_id,r).is_none(),"M23 duplicate/unexpected native owner");
            Ok(())
        })?;
        ensure!(summary.unread_partitions.is_empty() && file.unread_streams().is_empty(),
            "M23 unread current source");
        ensure!(opts.selected_ids.iter().all(|id|records.contains_key(id)),"M23 missing current source owner");
        let wanted=records.values().filter_map(|r|r.graph.as_ref())
            .flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo")
            .filter_map(|o|id(&o.fields["m_symbolId"])).filter(|n|!attempted.contains(n))
            .collect::<BTreeSet<_>>();
        if wanted.is_empty(){break;}
        ensure!(depth<8,"M23 owner closure depth bound");
        opts.selected_ids=wanted;
    }
    let mut out=Vec::new();let mut cache=BTreeMap::new();
    control.report(Stage::SavedMeshes,0,Some(ids.len() as u64));
    for &id in ids{
        let r=&records[&id];
        let (meshes,owner_id)=complete_graphics(id,&reg,&records,&mut cache,control)?;
        out.push(SavedElement{
            id,identity:r.identity.clone(),source:serde_json::to_value(&r.source)?,
            referenced_graph_sources:BTreeMap::from([(owner_id,serde_json::to_value(&records[&owner_id].source)?)]),
            status:saved_element_status(&meshes).into(),meshes,site_markings:Vec::new(),
        });
        control.report(Stage::SavedMeshes,out.len() as u64,Some(ids.len() as u64));
    }
    ensure!(out.len()==71 && cache.len()==2,"M23 exact source cohort incomplete");
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_m23_scope_and_negative_sets() {
        let p:serde_json::Value=serde_json::from_str(PINS).unwrap();
        let mut ids:BTreeSet<_>=p["roots"].as_array().unwrap().iter().filter(|r|r["qualified_source_review_candidate"].as_bool()==Some(true)).map(|r|r["root_public_native_id"].as_u64().unwrap()).collect();
        assert_eq!(ids.len(),71); assert_eq!(expected_file_sha(&ids),Some(SOURCE_SHA));
        ids.pop_first();assert!(expected_file_sha(&ids).is_none());
        ids.insert(4982631);assert!(expected_file_sha(&ids).is_none());
        ids.insert(0);assert!(expected_file_sha(&ids).is_none());
        assert!(expected_file_sha(&BTreeSet::new()).is_none());
    }
    #[test]
    fn exact_nonreplacement_face_counts(){
        assert_eq!(expected_faces(5918188).unwrap().len(),36);
        assert_eq!(expected_faces(5982769).unwrap().len(),36);
        assert!(expected_faces(0).is_err());
    }
}
