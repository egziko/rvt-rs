//! Source-pinned M20 sanitary review extraction, never ordinary geometry or Qto.
//! Exact public fixture native record pins and complete selected carrier census.
//! Reference geometry is never read.
use super::{SavedElement,saved_element_status};
use crate::{RevitFile,control::{Stage,WalkerControl},native_document::{self,Options,Record},
 native_parameters::ObjectGraph,native_saved_mesh::{self,GraphicsMeshes,Primitive},
 native_graphics_traversal::select_graphics_with_resolver_at_detail};
use anyhow::{Context,Result,ensure};
use std::collections::{BTreeMap,BTreeSet};

pub(super) const OFFICE_IDS:&[u64]=&[1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816];
pub(super) const HOUSING_IDS:&[u64]=&[1496176,1550897,1566651,1715502,1961431,1974894,1975382];
pub(super) fn expected_file_sha(ids:&BTreeSet<u64>)->Option<&'static str>{
    if ids.iter().copied().eq(OFFICE_IDS.iter().copied()){
        Some("747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906")
    }else if ids.iter().copied().eq(HOUSING_IDS.iter().copied()){
        Some("b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c")
    }else{None}
}
#[derive(Clone,Copy)]
struct Pin{root:u64,root_sha:&'static str,owner:u64,owner_sha:&'static str,has_417:bool}
const PINS:&[Pin]=&[
    Pin{root:1448650,root_sha:"9fdc78b125c6b069bdfb0bc7004da41c9e923cf539845692e3150b4879c38943",owner:1409529,owner_sha:"a7a235b8d88dcecaf5488db900254bc1d15e40f9261358b3cea81fdb0ea0d3c3",has_417:true},
    Pin{root:1764626,root_sha:"cfc3b6bf949e2bc1cc6d654dce8f334f4d15fbbeeb970b5bea926cdbad6ab6fd",owner:1764667,owner_sha:"49cf5804e73998645012ea6522783d50f5f9bd8957a87aac8e1b4ed4c1b031b4",has_417:true},
    Pin{root:1764999,root_sha:"18709a7b9db9ad34f00ca2f572e3bc69949592a7072f6d40b84437ee2c703082",owner:1764667,owner_sha:"49cf5804e73998645012ea6522783d50f5f9bd8957a87aac8e1b4ed4c1b031b4",has_417:true},
    Pin{root:2318627,root_sha:"c314a8bf93bd486be6abad0dabccceb3412b85787e9cddb3c69bdf53b3c9216e",owner:2320247,owner_sha:"4f2d001f300b936201464c5e3bbc167ecadc5d997a63f4e26801aa0bf68edd05",has_417:false},
    Pin{root:2607190,root_sha:"7cf32d58f4e4b6761c763b37f7de12ff166549b00e4d5e6981f91c3a8aa24933",owner:1448640,owner_sha:"c557072f38ee902f1ecb718978956e5ab32aea475c15feb6c6e4586f36022118",has_417:true},
    Pin{root:2634594,root_sha:"0a0cff00a8f0b5fd2fefadc36d06e66ed6d3985601489d484a6de4fd48cb316b",owner:3436315,owner_sha:"a0bc814f2838669682aac9fca84b80db33de05405a30c6ec22ed0a7685201e0b",has_417:true},
    Pin{root:2634765,root_sha:"b3843885ae7f5b7798e1a391e69192741e82ac325afcff911cd3672fd90e7619",owner:3436315,owner_sha:"a0bc814f2838669682aac9fca84b80db33de05405a30c6ec22ed0a7685201e0b",has_417:true},
    Pin{root:3117816,root_sha:"b1116724571ff0a9c0f9b8f4fec681abb1d12e6bd3285ea790ebf5d498e8132a",owner:1448640,owner_sha:"c557072f38ee902f1ecb718978956e5ab32aea475c15feb6c6e4586f36022118",has_417:true},
    Pin{root:1496176,root_sha:"9ef2d035240386d225b2beb9b667ce29793d4d1f36970dec0e97001f81d82667",owner:1496147,owner_sha:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",has_417:true},
    Pin{root:1550897,root_sha:"3283cb0ab2a49d2ba24421844a9b54a78bbda6ea4e0225bce89bad0666436d3d",owner:1496147,owner_sha:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",has_417:true},
    Pin{root:1566651,root_sha:"16a2385a797e6022199847dfa27e8bc1d0978446a7ac8c2979279b628cd38b84",owner:1496147,owner_sha:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",has_417:true},
    Pin{root:1715502,root_sha:"8558b07818194c7684bc1bb3da5170401db627b1042734d7f3c35a2a3e781c71",owner:1715573,owner_sha:"10b532074d6db75d1c896a920b75b0dcce33f631165228c0077e277228b298cb",has_417:true},
    Pin{root:1961431,root_sha:"d190a0e27d707ed21a5426d853cc434b8d2090bcc815e6d941724a97af1f23d5",owner:1496147,owner_sha:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",has_417:true},
    Pin{root:1974894,root_sha:"36181b1fa9a7f9e1ea3b89f47d4a5013996462e55c42d8c8372ebf2f175c8a46",owner:1496147,owner_sha:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",has_417:true},
    Pin{root:1975382,root_sha:"693836067a819d303b74a075765e19136e75d9fa8ee6704338a6f20b62d8018c",owner:1496147,owner_sha:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",has_417:true},
];
fn pin(root:u64)->Result<Pin>{PINS.iter().copied().find(|p|p.root==root).context("not a measured M20 source root")}
fn expected_faces(p:Pin)->BTreeMap<usize,usize>{
    let mut counts=BTreeMap::from([(7,0),(148,8),(149,19),(384,56)]);
    if p.has_417 {counts.insert(417,35);}
    counts
}
fn check_record(record:&Record,id:u64,digest:&str)->Result<()>{
    let graph=record.graph.as_ref().context("M20 current native source graph absent")?;
    ensure!(record.identity.element_id==id && record.channel==103
        && record.status=="complete_bounded_graph" && record.diagnostic.is_none()
        && record.source.body_sha256==digest
        && graph.consumed_bytes==record.source.body_bytes
        && graph.objects.first().is_some_and(|o|o.class_name=="GElement"),
        "M20 source owner identity, bounded graph, or digest mismatch");
    Ok(())
}

/// Transform only exact finite orthonormal source axes; reflection is supported
/// by the native saved graphics transform, which swaps winding.
fn rigid(m:&[[f64;4];4])->bool{
    m.iter().flatten().all(|x|x.is_finite())
        && (0..3).all(|i| m[3][i].abs()<=1e-10)
        && (m[3][3]-1.).abs()<=1e-10
        && (0..3).all(|i|(0..3).all(|j|{
            ((0..3).map(|k|m[k][i]*m[k][j]).sum::<f64>()-if i==j{1.}else{0.}).abs()<=1e-8
        }))
}
fn validate_primitive(p:&Primitive)->bool{
    !p.hidden && !p.filtered && p.regions.is_empty()
        && !p.vertices.is_empty() && p.vertices.len()<=600_000
        && !p.triangles.is_empty() && p.triangles.len()<=200_000
        && p.vertices.iter().flatten().all(|x|x.is_finite())
        && p.normals.len()==p.vertices.len()
        && p.normals.iter().flatten().all(|x|x.is_finite())
        && p.triangles.iter().all(|t|t[0]!=t[1]&&t[1]!=t[2]&&t[2]!=t[0]
            && t.iter().all(|&i|(i as usize)<p.vertices.len()))
}
fn selected_tags(g:&ObjectGraph,carrier:usize,count:usize)->Result<BTreeMap<i64,usize>>{
    let o=g.objects.get(carrier).context("M20 carrier absent")?;
    ensure!(o.class_name=="Geometry","M20 selected carrier not native Geometry");
    let fs=o.fields["m_pFaces"].as_array().context("M20 exact face vector absent")?;
    ensure!(fs.len()==count,"M20 native carrier face count differs");
    if count==0 {
        ensure!(carrier==7 && o.fields["m_GInfo"]["m_tag"].as_i64()==Some(-1)
            && o.fields["m_geometryTag"].as_i64()==Some(-1)
            && o.fields["m_pEdges"].as_array().is_some_and(|a|a.is_empty())
            && o.fields["m_sharedSurfInfo"].as_array().is_some_and(|a|a.is_empty()),
            "M20 empty carrier witness differs");
    }
    let mut out=BTreeMap::new();
    let mut seen=BTreeSet::new();
    for f in fs {
        let i=native_saved_mesh::pointer(g,carrier,f)?.context("M20 null face pointer")?;
        let face=g.objects.get(i).context("M20 face index outside owner")?;
        ensure!(face.class_name=="Face"&&seen.insert(i),"M20 selected face class or duplicate");
        let tag=face.fields["m_GInfo"]["m_tag"].as_i64().context("M20 missing native face tag")?;
        let surface=native_saved_mesh::pointer(g,i,&face.fields["m_pSurf"])?.context("M20 null native surface")?;
        ensure!(g.objects.get(surface).is_some_and(|s|matches!(s.class_name.as_str(),"Plane"|"CylSurf"|"ConeSurf"|"SurfRev"|"RuledSurf"|"HermiteSurf")),
            "M20 unmeasured native surface type");
        ensure!(face.fields["m_faceRegions"].as_array().is_some_and(|a|a.is_empty()),"M20 unmeasured face regions");
        ensure!(native_saved_mesh::pointer(g,i,&face.fields["m_pFirstLoop"])?.is_some(),"M20 selected face lacks native trim");
        ensure!(out.insert(tag,i).is_none(),"M20 ambiguous native face tag");
    }
    Ok(out)
}
#[derive(Default)]
struct LocalFaceCache {
    entries:BTreeMap<(u64,usize,usize),native_saved_mesh::FaceMesh>,
    triangles:usize,vertices:usize,
}
fn complete_graphics(root:&Record,owner:&Record,p:Pin,control:&WalkerControl,cache:&mut Option<LocalFaceCache>)->Result<GraphicsMeshes>{
    check_record(root,p.root,p.root_sha)?;
    check_record(owner,p.owner,p.owner_sha)?;
    let rg=root.graph.as_ref().unwrap();
    let og=owner.graph.as_ref().unwrap();
    let resolver=|id| if id==p.owner {Some(og)} else {None};
    let selection=select_graphics_with_resolver_at_detail(rg,&resolver,3);
    let expected=expected_faces(p);
    ensure!(selection.diagnostics.is_empty() && selection.excluded_rendered_assets==0
        && selection.selected.len()==expected.len(),"M20 incomplete source selection");
    let mut witness=BTreeMap::new();
    for s in &selection.selected {
        ensure!(s.source_owner_id==Some(p.owner) && !s.hidden && !s.filtered
            && !s.rendered_asset_mesh && rigid(&s.world_transform)
            && expected.contains_key(&s.object_index),"M20 unexpected source carrier, visibility or pose");
        ensure!(witness.insert(s.object_index,selected_tags(og,s.object_index,expected[&s.object_index])?).is_none(),
            "M20 repeated native carrier");
    }
    ensure!(witness.keys().eq(expected.keys()),"M20 source census mismatch");

    // Preserve the old successful 148/149 meshes from the original native
    // reader. Only the scoped Hermite switch is enabled, not other lab flags.
    // Unchanged source 384/417 partial results are never consumed.
    let old=native_saved_mesh::m20_retained_graphics(rg,&resolver);
    ensure!(old.unbounded_faces==0 && old.empty_trim_faces==0,"M20 old decoder unbounded source");
    let mut retained=BTreeMap::<(usize,i64),Primitive>::new();
    for q in old.primitives {
        if matches!(q.object_index,148|149) {
            ensure!(q.source_owner_id==Some(p.owner)&&validate_primitive(&q)
                && witness[&q.object_index].contains_key(&q.face_tag)
                && retained.insert((q.object_index,q.face_tag),q).is_none(),"M20 invalid retained source primitive");
        }
    }
    ensure!(retained.len()==27,"M20 incomplete retained carrier face controls");
    let mut out=GraphicsMeshes {
        m12_review_faceted_surface:true,
        m12_review_faceted_carriers:expected.len(),
        m20_review_sink_surface:true,
        unbounded_faces:0,
        diagnostics:Vec::new(),
        excluded_non_surface_branches:selection.excluded_non_surface_branches,
        rejected_filters:selection.rejected_filters,
        excluded_visibility_branches:selection.excluded_visibility_branches,
        excluded_rendered_assets:selection.excluded_rendered_assets,
        profile_observations:selection.profile_observations,
        ..GraphicsMeshes::default()
    };
    for s in &selection.selected {
        control.check()?;
        let carrier=s.object_index;
        if matches!(carrier,148|149) {
            for &tag in witness[&carrier].keys() {
                let q=retained.remove(&(carrier,tag)).context("M20 retained source face missing")?;
                ensure!(validate_primitive(&q),"M20 invalid retained placed native mesh");
                out.primitives.push(q);
            }
            continue;
        }
        if carrier==7 { continue; }
        // Current owner pin and complete native face census were checked
        // above for every occurrence. Scope is exact per carrier, and the
        // only cache entries are successful source-local FaceMesh values;
        // each occurrence still applies its own proven native transform.
        crate::native_parametric_surface::m20_with_review_surface_scope(og,p.owner_sha,carrier,||{
            for (&tag,&fi) in &witness[&carrier] {
                control.check()?;
                let key=(p.owner,carrier,fi);
                let m=if let Some(mesh)=cache.as_ref().and_then(|c|c.entries.get(&key)){
                    mesh.clone()
                }else{
                    crate::native_parametric_mesh::m20_mesher::face(og,carrier,fi)
                        .with_context(||format!("M20 owner {} carrier {carrier} face {fi} tag {tag}",p.owner))?
                };
                ensure!(m.face_index==fi&&m.face_tag==tag,"M20 recovered face provenance mismatch");
                let normals=if m.normals.len()==m.vertices.len(){m.normals.clone()}else if m.normals.is_empty(){
                    vec![m.normal;m.vertices.len()]
                }else{anyhow::bail!("M20 invalid source face normal count")};
                let mut q=Primitive {
                    source_owner_id:Some(p.owner),object_index:carrier,face_tag:tag,
                    render_style_id:m.render_style_id,material_id:None,vertices:m.vertices.clone(),
                    normals,triangles:m.triangles.clone(),hidden:false,filtered:false,regions:Vec::new(),
                };
                ensure!(validate_primitive(&q),"M20 invalid source local mesh");
                if let Some(c)=cache.as_mut() {
                    if !c.entries.contains_key(&key) {
                        let triangles=c.triangles.checked_add(m.triangles.len()).context("M20 cache triangle count overflow")?;
                        let vertices=c.vertices.checked_add(m.vertices.len()).context("M20 cache vertex count overflow")?;
                        ensure!(c.entries.len()<1024 && triangles<=2_000_000 && vertices<=2_000_000,
                            "M20 source face cache budget");
                        c.entries.insert(key,m);
                        c.triangles=triangles;c.vertices=vertices;
                    }
                }
                native_saved_mesh::transform(&mut q,s.world_transform)?;
                ensure!(validate_primitive(&q),"M20 invalid placed native mesh");
                out.primitives.push(q);
            }
            Ok(())
        }).with_context(||format!("M20 owner {} carrier {carrier}",p.owner))?;
    }
    ensure!(retained.is_empty() && out.primitives.len()==expected.values().sum::<usize>(),
        "M20 incomplete assembled native face census");
    let mut triangles=0usize;let mut vertices=0usize;
    for q in &out.primitives{
        triangles=triangles.checked_add(q.triangles.len()).context("M20 triangle count overflow")?;
        vertices=vertices.checked_add(q.vertices.len()).context("M20 vertex count overflow")?;
    }
    ensure!((13..=200_000).contains(&triangles)&&vertices<=600_000,"M20 bounded body mesh budget");
    Ok(out)
}

/// Separate full-graph source read only for the explicit complete public 2024
/// root set. The normal projected pass and its budget stay untouched.
pub fn extract(file:&mut RevitFile,ids:&BTreeSet<u64>,max_graph_values:usize,control:&WalkerControl)->Result<Vec<SavedElement>>{
    ensure!(expected_file_sha(ids).is_some() && file.basic_file_info()?.version==2024
        && file.layout_release()?==2024,"M20 selected public sink review scope refused");
    control.check()?;
    let source_ids=ids.iter().copied().chain(ids.iter().filter_map(|id|pin(*id).ok().map(|p|p.owner))).collect::<BTreeSet<_>>();
    ensure!(source_ids.len()<=32,"M20 bounded selected graph owners");
    let opts=Options {
        selected_ids:source_ids.clone(),channels:BTreeSet::from([103]),record_extras:true,
        graph_fields:None,max_graph_values,max_graph_objects:1_000_000,
        value_source:None,releases:2024..=2024,..Options::default()
    };
    let mut records=BTreeMap::<u64,Record>::new();
    native_document::extract_graphs(file,&opts,|r|{
        control.check()?;
        ensure!(source_ids.contains(&r.identity.element_id)&&records.insert(r.identity.element_id,r).is_none(),
            "M20 duplicate or unexpected current native graph owner");
        Ok(())
    })?;
    ensure!(records.keys().copied().eq(source_ids.iter().copied()),"M20 one or more source owners absent");
    ensure!(file.unread_streams().is_empty(),"M20 source read incomplete");
    // The timing control may be read only after every exact pinned source
    // root and owner is present and its current bounded record validated.
    for id in ids {
        let p=pin(*id)?;
        check_record(&records[id],p.root,p.root_sha)?;
        check_record(&records[&p.owner],p.owner,p.owner_sha)?;
    }
    let mut result=Vec::new();
    let mut cache=(std::env::var_os("RVT_M20_REVIEW_NO_CACHE").as_deref()!=Some(std::ffi::OsStr::new("1")))
        .then(LocalFaceCache::default);
    control.report(Stage::SavedMeshes,0,Some(ids.len() as u64));
    for id in ids{
        control.check()?;
        let p=pin(*id)?;
        let r=&records[id];let owner=&records[&p.owner];
        let meshes=complete_graphics(r,owner,p,control,&mut cache).with_context(||format!("M20 source review root {id}"))?;
        result.push(SavedElement{
            id:*id,identity:r.identity.clone(),source:serde_json::to_value(&r.source)?,
            referenced_graph_sources:BTreeMap::from([(p.owner,serde_json::to_value(&owner.source)?)]),
            status:saved_element_status(&meshes).into(),meshes,site_markings:Vec::new(),
        });
        control.report(Stage::SavedMeshes,result.len() as u64,Some(ids.len() as u64));
    }
    Ok(result)
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn exact_sets_and_pins(){
        let office=OFFICE_IDS.iter().copied().collect::<BTreeSet<_>>();
        let housing=HOUSING_IDS.iter().copied().collect::<BTreeSet<_>>();
        assert!(expected_file_sha(&office).is_some()&&expected_file_sha(&housing).is_some());
        let mut bad=office.clone();bad.remove(&1448650);assert!(expected_file_sha(&bad).is_none());
        bad.insert(1496176);assert!(expected_file_sha(&bad).is_none());
        assert_eq!(PINS.len(),15);
        for id in office.iter().chain(&housing){let p=pin(*id).unwrap();
            assert!(p.root_sha.len()==64 && p.owner_sha.len()==64);
            assert_eq!(expected_faces(p).values().sum::<usize>(),if *id==2318627{83}else{118});
        }
    }
    #[test]fn rigid_pose_gate(){
        let mut m=[[1.,0.,0.,2.],[0.,1.,0.,3.],[0.,0.,1.,4.],[0.,0.,0.,1.]];
        assert!(rigid(&m));m[0][0]=-1.;assert!(rigid(&m));
        m[0][0]=2.;assert!(!rigid(&m));m[0][0]=f64::NAN;assert!(!rigid(&m));
    }
}
