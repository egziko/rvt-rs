//! Internal STEP-only attachment for the exact, verified M36 source registry.
//! No public review loader, no default behavior, no Qto or materials.
use anyhow::{Context, Result, ensure};
use serde::Serialize;
use sha2::{Digest,Sha256};
use std::collections::{BTreeMap,BTreeSet};
use super::{IfcModel,entities::{BrepTriangle,IfcEntity,SolidShape},step_writer};
use crate::{research::native_site_surface_review::{TerrainRegistry,Role,RecordWitness,Carrier,OpenMesh},
    research::revit_global_ids::expand_ifc_guid};

#[derive(Debug,Clone,Serialize)]
pub(crate) struct MeshWitness {
    pub vertex_count:usize,
    pub triangle_count:usize,
    pub source_path:[usize;5],
    pub graphics_path:[usize;3],
    /// Digest of actual writer-local mesh, not a source record digest.
    pub geometry_sha256:String,
}
#[derive(Debug,Clone,Serialize)]
pub(crate) enum AttachedCarrier {
    SiteItems{first:usize,count:usize},
    Geographic{entity_index:usize,occurrence_guid:String,type_guid:String,origin_feet:[f64;3],storey_index:usize},
}
#[derive(Debug,Clone,Serialize)]
pub(crate) struct AttachedOwner {
    pub id:u32,
    pub source_guid:String,
    pub name:String,
    pub role:Role,
    pub source:RecordWitness,
    pub graphics:RecordWitness,
    pub meshes:Vec<MeshWitness>,
    pub carrier:AttachedCarrier,
}
#[derive(Debug,Clone,Serialize)]
pub(crate) struct SiteMesh {
    pub vertices_feet:Vec<[f64;3]>,
    pub triangles:Vec<BrepTriangle>,
}
/// Public type only to preserve struct-update compatibility of the public
/// IfcModel under unstable-research. Fields and attachment stay internal.
/// Not deserializable: registry can be created only by verified attachment.
#[derive(Debug,Clone,Serialize)]
pub struct AttachedTerrain {
    pub(crate) release:u32,
    pub(crate) source_sha256:String,
    pub(crate) phase:i64,
    pub(crate) primary_owner:u32,
    pub(crate) existing_site_guid:String,
    pub(crate) owners:BTreeMap<u32,AttachedOwner>,
    pub(crate) site_meshes:Vec<SiteMesh>,
    pub(crate) ordinary_entity_count:usize,
    /// Digest of the actual ordinary STEP graph at a fixed timestamp.
    pub(crate) ordinary_step_sha256:String,
}
impl AttachedTerrain {
    pub(crate) fn geographic_owner(&self,index:usize)->Option<&AttachedOwner> {
        self.owners.values().find(|o|matches!(o.carrier,AttachedCarrier::Geographic{entity_index,..} if entity_index==index))
    }
}
/// The review model is intentionally not a JSON interchange format. Ordinary
/// models omit this field entirely; a caller must choose checked STEP.
pub(super) fn refuse_model_serialization<S:serde::Serializer>(
    value:&Option<AttachedTerrain>, serializer:S,
)->std::result::Result<S::Ok,S::Error> {
    if value.is_some() {Err(serde::ser::Error::custom("terrain review model is STEP-only"))}
    else {serializer.serialize_none()}
}
fn step_digest(step:&str)->String {
    Sha256::digest(step.as_bytes()).iter().map(|b|format!("{b:02x}")).collect()
}
fn mesh_digest(vertices:&[[f64;3]],triangles:&[BrepTriangle])->String {
    let mut h=Sha256::new();
    h.update((vertices.len() as u64).to_le_bytes());h.update((triangles.len() as u64).to_le_bytes());
    for p in vertices {for f in p {h.update(f.to_bits().to_le_bytes());}}
    for BrepTriangle(a,b,c) in triangles {for i in [a,b,c] {h.update(i.to_le_bytes());}}
    h.finalize().iter().map(|b|format!("{b:02x}")).collect()
}
fn mesh_part(m:OpenMesh,origin:[f64;3])->(SiteMesh,MeshWitness) {
    let vertices_feet=m.vertices_feet.into_iter().map(|p|std::array::from_fn(|i|p[i]-origin[i])).collect::<Vec<_>>();
    let triangles=m.triangles.into_iter().map(|[a,b,c]|BrepTriangle(a,b,c)).collect::<Vec<_>>();
    let witness=MeshWitness { vertex_count:vertices_feet.len(),triangle_count:triangles.len(),
        source_path:m.source_path,graphics_path:m.graphics_path,geometry_sha256:mesh_digest(&vertices_feet,&triangles) };
    (SiteMesh{vertices_feet,triangles},witness)
}
pub(crate) type MeshSlice<'a>=(&'a [[f64;3]],&'a [BrepTriangle]);
/// The only review geometry path: open tessellated items; never CSG.
pub(crate) fn open_shape_items(shape:&SolidShape)->Option<Vec<MeshSlice<'_>>> {
    fn item(shape:&SolidShape)->Option<MeshSlice<'_>> {
        if let SolidShape::TriangulatedFaceSet{vertices_feet,triangles}=shape {
            Some((vertices_feet,triangles))
        } else {None}
    }
    match shape {
        SolidShape::Compound(items) if !items.is_empty() =>items.iter().map(item).collect(),
        shape=>Some(vec![item(shape)?]),
    }
}
fn reviewed_product(name:String,id:u32,origin:[f64;3],storey:usize,meshes:Vec<SiteMesh>)->IfcEntity {
    let mut shapes=meshes.into_iter().map(|m|SolidShape::TriangulatedFaceSet{vertices_feet:m.vertices_feet,triangles:m.triangles}).collect::<Vec<_>>();
    let solid_shape=if shapes.len()==1{shapes.pop().unwrap()}else{SolidShape::Compound(shapes)};
    IfcEntity::BuildingElement{
        ifc_type:"IFCGEOGRAPHICELEMENT".into(),name,type_guid:Some(id.to_string()),predefined_type:Some("NOTDEFINED".into()),
        storey_index:Some(storey),material_index:None,property_set:None,location_feet:Some(origin),rotation_radians:None,
        extrusion:None,host_element_index:None,material_layer_set_index:None,material_profile_set_index:None,
        solid_shape:Some(solid_shape),representation_map_index:None,
    }
}
/// Read root-like first quoted arguments from the exact ordinary STEP
/// serialization. All IFC4 IfcRoot subtypes put GlobalId first. Treat any
/// other 22-character compressed-GUID argument conservatively as occupied.
/// This preflight is bounded to the two small pinned inputs, review only.
fn root_like_guids(step:&str)->Result<BTreeMap<String,String>> {
    ensure!(step.len()<=2*1024*1024,"ordinary STEP preflight budget");
    let mut out=BTreeMap::new();
    for line in step.lines().filter(|l|l.starts_with('#')) {
        let Some((_,rhs))=line.split_once('=') else {continue};
        let Some((class,rest))=rhs.split_once("('") else {continue};
        let Some((id,_))=rest.split_once('\'') else {continue};
        if expand_ifc_guid(id).is_some() {
            ensure!(out.insert(id.to_owned(),class.to_owned()).is_none(),"ordinary root-like GUID collision");
        }
    }
    Ok(out)
}
fn ordinary_scope(model:&IfcModel,registry:&TerrainRegistry)->Result<String> {
    ensure!(model.review_terrain.is_none() && model.global_ids.revit_version==Some(registry.release) &&
        model.global_ids.site.as_ref()==Some(&registry.existing_site_guid) &&
        model.site_reference.is_none() && model.site_footprints.is_empty(),"ordinary site/model mismatch");
    ensure!(model.building_storeys.len()==1 && model.building_storeys[0].name=="Level 1" && model.building_storeys[0].elevation_feet==0.,
        "qualified Level 1 identity frame missing");
    ensure!(model.entities.len()<=256,"ordinary product budget");
    let pad=registry.owners.values().find_map(|o|if let Role::Underpad{pad,..}=o.role {Some(pad)}else{None}).context("source pad missing")?;
    let tag=pad.to_string();
    let mut pad_index=None;
    for (i,e) in model.entities.iter().enumerate() {
        if let IfcEntity::BuildingElement{ifc_type,name,type_guid,storey_index,location_feet,extrusion,solid_shape,representation_map_index,property_set,..}=e {
            ensure!(!ifc_type.eq_ignore_ascii_case("IFCSITE")&&!ifc_type.eq_ignore_ascii_case("IFCGEOGRAPHICELEMENT"),"ordinary site/geographic collision");
            if let Some(id)=type_guid.as_deref().and_then(|t|t.parse::<u32>().ok()) {
                ensure!(!registry.owners.contains_key(&id),"ordinary owner tag collision");
            }
            if type_guid.as_deref()==Some(tag.as_str()) {
                ensure!(pad_index.replace(i).is_none() && ifc_type=="IFCSLAB" && name.starts_with("Pad:") &&
                    *storey_index==Some(0) && location_feet.is_some() && (extrusion.is_some()||solid_shape.is_some()||representation_map_index.is_some()) &&
                    property_set.as_ref().is_some_and(|set|set.properties.iter().any(|p|p.name=="RevitClass"&&matches!(&p.value,super::entities::PropertyValue::Text(class) if class=="BuildingPad"))),
                    "distinct ordinary BuildingPad geometry missing");
            }
        }
    }
    let pad_index=pad_index.context("ordinary pad missing")?;
    let baseline=step_writer::write_step_with_options(model,&step_writer::StepOptions{timestamp:Some(0)});
    let occupied=root_like_guids(&baseline)?;
    let check=|guid:&str,class:&str|occupied.get(guid).is_some_and(|s|s==class);
    let storey_gid=model.global_ids.storeys.get(&0).context("storey GUID missing")?;
    let pad_gid=model.global_ids.elements.get(&pad_index).context("pad GUID missing")?;
    ensure!(check(&registry.existing_site_guid,"IFCSITE") && check(storey_gid,"IFCBUILDINGSTOREY") && check(pad_gid,"IFCSLAB") &&
        occupied.values().filter(|c|c.as_str()=="IFCSITE").count()==1 && occupied.values().filter(|c|c.as_str()=="IFCBUILDINGSTOREY").count()==1,
        "ordinary STEP spatial/pad identity mismatch");
    let mut new=BTreeSet::new();
    let mut unique_new=|gid:String|->Result<()> {
        ensure!(expand_ifc_guid(&gid).is_some()&&!occupied.contains_key(&gid)&&new.insert(gid),"terrain GUID collision");Ok(())
    };
    for owner in registry.owners.values() {
        // Even a source owner mapped into a site is not an existing standalone product.
        ensure!(!occupied.contains_key(&owner.source_guid),"native source GUID collision");
        let id=owner.id;
        ensure!(!model.element_type_ids.contains_key(&id) && !model.element_type_ids.values().any(|&v|v==id) &&
            !model.global_ids.types.contains_key(&id) && !model.global_ids.element_types.contains_key(&id) &&
            !model.element_layers.contains_key(&id) && !model.element_type_materials.contains_key(&id),
            "ordinary type/material owner collision");
        if let Carrier::Geographic{occurrence_guid,type_guid,..}=&owner.carrier {
            unique_new(occurrence_guid.clone())?;unique_new(type_guid.clone())?;
            unique_new(step_writer::stable_guid(type_guid,&["defines-by-type",type_guid]))?;
        }
    }
    if registry.release==2024 {
        unique_new(step_writer::stable_guid(&registry.existing_site_guid,&["terrain-review-pset","Pset_SiteCommon"]))?;
        unique_new(step_writer::stable_guid(&registry.existing_site_guid,&["terrain-review-rel","Pset_SiteCommon"]))?;
    }
    Ok(step_digest(&baseline))
}
/// Attach only to the final ordinary model from the same verified input.
/// The caller must run ordinary quantity/provenance/decision passes first
/// and finalise dedicated terrain sidecars after this call. No flag/public
/// entry until all sidecars and production refusal are wired.
pub(crate) fn attach(model:&mut IfcModel,registry:TerrainRegistry)->Result<()> {
    let ordinary_step_sha256=ordinary_scope(model,&registry)?;
    let mut candidate=model.clone();
    let ordinary_entity_count=candidate.entities.len();
    let mut attached=AttachedTerrain{release:registry.release,source_sha256:registry.source_sha256,
        phase:registry.phase,primary_owner:registry.primary_owner,existing_site_guid:registry.existing_site_guid,
        owners:BTreeMap::new(),site_meshes:Vec::new(),ordinary_entity_count,ordinary_step_sha256};
    for (id,o) in registry.owners {
        ensure!(id==o.id,"owner key mismatch");
        let origin=match &o.carrier{Carrier::SiteItems{..}=>[0.;3],Carrier::Geographic{origin_feet,..}=>*origin_feet};
        let (meshes,witnesses):(Vec<_>,Vec<_>)=o.meshes.into_iter().map(|m|mesh_part(m,origin)).unzip();
        let carrier=match o.carrier {
            Carrier::SiteItems{first,count}=>{
                ensure!(first==attached.site_meshes.len()&&count==meshes.len(),"site item mapping mismatch");
                attached.site_meshes.extend(meshes);
                AttachedCarrier::SiteItems{first,count}
            }
            Carrier::Geographic{occurrence_guid,type_guid,origin_feet,storey_index}=>{
                let entity_index=candidate.entities.len();
                candidate.entities.push(reviewed_product(o.name.clone(),id,origin_feet,storey_index,meshes));
                ensure!(candidate.global_ids.elements.insert(entity_index,occurrence_guid.clone()).is_none(),"occupied entity index");
                AttachedCarrier::Geographic{entity_index,occurrence_guid,type_guid,origin_feet,storey_index}
            }
        };
        attached.owners.insert(id,AttachedOwner{id,source_guid:o.source_guid,name:o.name,role:o.role,source:o.source,graphics:o.graphics,meshes:witnesses,carrier});
    }
    candidate.review_terrain=Some(attached);
    validate(&candidate)?;
    *model=candidate;
    Ok(())
}
/// Validate again at STEP emission. A later altered or partial review model
/// must not produce silent fallback or a body with Closed=$.
pub(crate) fn validate(model:&IfcModel)->Result<()> {
    let r=model.review_terrain.as_ref().context("review registry absent")?;
    ensure!(matches!(r.release,2024|2026)&&r.owners.len()==4 && model.global_ids.revit_version==Some(r.release) &&
        model.global_ids.site.as_ref()==Some(&r.existing_site_guid) && model.site_reference.is_none() && model.site_footprints.is_empty() &&
        model.building_storeys.len()==1 && model.building_storeys[0].name=="Level 1" && model.building_storeys[0].elevation_feet==0.,"review scope changed");
    ensure!(model.entities.len()==r.ordinary_entity_count+if r.release==2024{0}else{3},"post-attachment entity count changed");
    let mut first=0usize;let mut geo=r.ordinary_entity_count;let mut vertices=0usize;let mut triangles=0usize;let mut mesh_count=0usize;
    for (&id,o) in &r.owners {
        ensure!(o.id==id && o.source.channel==102 && o.graphics.channel==103 && !o.meshes.is_empty(),"owner provenance changed");
        let items:Vec<MeshSlice<'_>>=match &o.carrier {
            AttachedCarrier::SiteItems{first:start,count}=>{
                ensure!((r.release==2024||id==r.primary_owner)&&*start==first&&*count==o.meshes.len(),"site carrier changed");
                first=first.checked_add(*count).context("site item overflow")?;
                r.site_meshes.get(*start..first).context("site items absent")?.iter().map(|m|(m.vertices_feet.as_slice(),m.triangles.as_slice())).collect()
            }
            AttachedCarrier::Geographic{entity_index,occurrence_guid,type_guid,origin_feet,storey_index}=>{
                ensure!(r.release==2026 && id!=r.primary_owner && *entity_index==geo && *storey_index==0 &&
                    occurrence_guid==&o.source_guid && crate::research::revit_global_ids::sub_element_global_id(occurrence_guid,2048).as_ref()==Some(type_guid) &&
                    model.global_ids.elements.get(entity_index)==Some(occurrence_guid),"geographic identity changed");
                let Some(IfcEntity::BuildingElement{ifc_type,name,type_guid:tag,predefined_type,storey_index:storey,material_index:None,property_set:None,
                    location_feet:Some(origin),rotation_radians:None,extrusion:None,host_element_index:None,material_layer_set_index:None,
                    material_profile_set_index:None,solid_shape:Some(shape),representation_map_index:None})=model.entities.get(*entity_index) else {anyhow::bail!("geographic product changed")};
                ensure!(ifc_type=="IFCGEOGRAPHICELEMENT"&&name==&o.name&&tag.as_deref()==Some(id.to_string().as_str())&&predefined_type.as_deref()==Some("NOTDEFINED")&&
                    *storey==Some(*storey_index)&&origin==origin_feet &&
                    !model.element_type_ids.contains_key(&id)&&!model.element_layers.contains_key(&id)&&!model.element_type_materials.contains_key(&id)&&
                    !model.part_materials.contains_key(entity_index)&&!model.material_constituent_sets.iter().any(|s|s.elements.contains(entity_index)),
                    "review geography material/placement/type changed");
                geo+=1;
                open_shape_items(shape).context("review geographic is not open tessellation")?
            }
        };
        ensure!(items.len()==o.meshes.len(),"review carrier item count changed");
        for ((v,t),w) in items.into_iter().zip(&o.meshes) {
            ensure!(v.len()==w.vertex_count&&t.len()==w.triangle_count&&mesh_digest(v,t)==w.geometry_sha256,"review mesh changed");
            vertices+=v.len();triangles+=t.len();mesh_count+=1;
        }
    }
    ensure!(first==r.site_meshes.len()&&first==if r.release==2024{5}else{1},"site item census changed");
    ensure!(geo==model.entities.len()&&mesh_count==5&&vertices==132&&triangles==140,"review geometry census changed");
    // Clone and remove only our exact additions. At a fixed timestamp the
    // ordinary writer must still emit its identical pre-attachment graph.
    let mut ordinary=model.clone();
    ordinary.review_terrain=None;
    ordinary.entities.truncate(r.ordinary_entity_count);
    for owner in r.owners.values() {
        if let AttachedCarrier::Geographic{entity_index,..}=owner.carrier {
            ordinary.global_ids.elements.remove(&entity_index);
        }
    }
    let step=step_writer::write_step_with_options(&ordinary,&step_writer::StepOptions{timestamp:Some(0)});
    ensure!(step.len()<=2*1024*1024&&step_digest(&step)==r.ordinary_step_sha256,"ordinary STEP graph changed after attachment");
    Ok(())
}
