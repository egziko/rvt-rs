//! Selected Revit 2027 native MEP instance properties measured against the
//! publisher's same-save Autodesk IFC. This is not a Qto reader. Keep the
//! ordinary and older release property paths unchanged. The only admitted
//! labels are the exact named fields of current, unsplit pipe, rectangular
//! duct and cable-tray records; withheld evidence never becomes a guess.

use crate::RevitFile;
use crate::ifc::entities::{Property, PropertyValue};
use crate::research::graph_value::Fv;
use crate::research::native_document::{self, Options};
use crate::research::native_duct_shapes::DuctShape;
use crate::research::native_metadata::SavedMetadata;
use crate::research::native_parameters::ObjectGraph;
use anyhow::Result;
use std::collections::{BTreeMap, BTreeSet};

pub(super) type Groups = BTreeMap<&'static str, Vec<Property>>;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Class { Pipe, Duct, Tray }
impl Class {
    pub(super) fn ifc(s: &str) -> Option<Self> {
        match s {
            "IFCPIPESEGMENT" => Some(Self::Pipe),
            "IFCDUCTSEGMENT" => Some(Self::Duct),
            "IFCCABLECARRIERSEGMENT" => Some(Self::Tray),
            _ => None,
        }
    }
    fn native(self) -> &'static str {
        match self {Self::Pipe => "RbsPipeCurve", Self::Duct => "RbsDuctCurve", Self::Tray => "CableTray"}
    }
}

fn id(v: &Fv) -> Option<u64> {
    v.as_u64().or_else(|| v.get("m_id").and_then(id)).or_else(|| v.get("m_id64").and_then(id))
}

fn owned_target(graph: &ObjectGraph, owner: usize, field: &str, class: &str) -> Option<usize> {
    let pointer=graph.objects.get(owner)?.fields.get(field)?;
    let offset=usize::try_from(pointer.get("offset")?.as_u64()?).ok()?;
    let token=u32::try_from(pointer.get("pointer_token")?.as_u64()?).ok()?;
    if token==0 {return None;}
    let mut edges=graph.edges.iter().filter(|e| e.source_object_index==owner && e.pointer_offset==offset);
    let edge=edges.next()?;
    if edges.next().is_some() || edge.pointer_token!=token {return None;}
    let target=graph.objects.get(edge.target_object_index)?;
    (target.class_name==class && target.class_tag==edge.target_class_tag).then_some(edge.target_object_index)
}

fn raw_string<'a>(metadata: &'a SavedMetadata, target: usize, parameter_id: i64) -> Option<&'a str> {
    let mut values=metadata.parameter_sets.iter().filter(|s| s.source_object==target && s.root_pointer_field=="m_pParamValueSetAString")
        .flat_map(|s| s.parameters.iter()).filter(|p| p.serialized_parameter_id==parameter_id);
    let value=values.next()?;
    if values.next().is_some() || value.storage_type!="String" {return None;}
    value.raw_value.as_str().filter(|s| !s.is_empty())
}

fn positive(fields: &Fv, field: &str) -> Option<f64> {
    fields.get(field)?.as_f64().filter(|n|n.is_finite()&&*n>0.0)
}

fn finite_triple(v: &Fv) -> Option<[f64;3]> {
    let a=v.as_array()?;
    if a.len()!=3{return None;}
    let ans=[a[0].as_f64()?,a[1].as_f64()?,a[2].as_f64()?];
    ans.iter().all(|n| n.is_finite()).then_some(ans)
}

/// Own curve-driver -> GLine only, not an arbitrary graph line or a box.
fn line_length(graph: &ObjectGraph) -> Option<f64> {
    let driver=owned_target(graph,0,"m_pCurveDriver","RbsCurveDriver")?;
    let line=owned_target(graph,driver,"m_pCrv","GLine")?;
    let fields=&graph.objects.get(line)?.fields;
    let _origin=finite_triple(fields.get("m_origin")?)?;
    let direction=finite_triple(fields.get("m_dirVec")?)?;
    let norm=direction.into_iter().map(|x|x*x).sum::<f64>().sqrt();
    if !norm.is_finite() || (norm-1.0).abs()>1e-9 {return None;}
    let p=fields.get("m_endParams")?.as_array()?;
    if p.len()!=2{return None;}
    let length=(p[1].as_f64()?-p[0].as_f64()?).abs()*norm;
    (length.is_finite()&&length>0.0).then_some(length)
}
fn length(name: &str, value: f64) -> Property {
    Property{name:name.into(),value:PropertyValue::LengthFeet(value)}
}

struct Candidate { groups: Groups, duct_type: Option<u64>, rectangular_sizes: Vec<Property> }

fn current_owner(graph: &ObjectGraph, expected_id: u64, class: &str) -> bool {
    graph.objects.first().is_some_and(|root|
        root.class_name==class && root.fields.get("m_id").and_then(id)==Some(expected_id))
}

fn candidate(graph: &ObjectGraph, metadata: &SavedMetadata, class: Class, owner:u64)->Option<Candidate> {
    if !current_owner(graph,owner,class.native()) {return None;}
    let fields=&graph.objects.first()?.fields;
    let mut groups=Groups::new();
    if let Some(target)=owned_target(graph,0,"m_pParamValueSetAString","ParamValueSetAString") {
        for (id,name) in [(-1001203,"Mark"),(-1010106,"Comments")] {
            if let Some(value)=raw_string(metadata,target,id) {
                groups.entry("Identity Data").or_default().push(Property{name:name.into(),value:PropertyValue::Text(value.into())});
            }
        }
    }
    let mut dims=Vec::new(); let mut rectangular_sizes=Vec::new();
    match class {
        Class::Pipe => {
            if let Some(nominal)=positive(fields,"m_dWidthOrDiameter") {
                // Equal native diameter and height corroborate the round
                // source field. Never derive a pipe size from an IFC box.
                if positive(fields,"m_dHeight")==Some(nominal) {
                    dims.push(length("Diameter",nominal));
                    if let Some(manager)=owned_target(graph,0,"m_pDesignPropManager","PipeDomainDesignPropertyManager") {
                        let f=&graph.objects.get(manager)?.fields;
                        if let (Some(inner),Some(outer))=(positive(f,"m_dInnerDiameter"),positive(f,"m_dOuterDiameter")) {
                            if inner<nominal && nominal<=outer {
                                dims.push(length("Inside Diameter",inner));
                                dims.push(length("Outside Diameter",outer));
                            }
                        }
                    }
                }
            }
        }
        Class::Duct | Class::Tray => {
            if let (Some(width),Some(height))=(positive(fields,"m_dWidthOrDiameter"),positive(fields,"m_dHeight")) {
                // Duct width/height are only added after a separately
                // decoded exact rectangular type profile. Round/oval and
                // ambiguous profiles do not authorize these labels.
                let target=if class==Class::Duct {&mut rectangular_sizes} else {&mut dims};
                target.extend([length("Width",width),length("Height",height)]);
            }
        }
    }
    if let Some(v)=line_length(graph) {dims.push(length("Length",v));}
    if !dims.is_empty() {groups.insert("Dimensions",dims);}
    Some(Candidate{
        groups,
        duct_type: if class==Class::Duct {fields.get("m_idType").and_then(id)} else {None},
        rectangular_sizes,
    })
}

/// Read current owners only. All source and layout gates are explicit.
/// A refused or ambiguous supplemental owner/type leaves the existing
/// ordinary properties alone, rather than using another graph's fields.
pub(super) fn read(file:&mut RevitFile, selected:&BTreeMap<u64,Class>)->Result<BTreeMap<u64,Groups>> {
    if selected.is_empty() || file.layout_release()?!=2027 || file.basic_file_info()?.version!=2027 {
        return Ok(BTreeMap::new());
    }
    let opts=Options{selected_ids:selected.keys().copied().collect(),
        selected_classes:if selected.values().any(|c|*c==Class::Duct) { BTreeSet::from(["AbsDuctType".to_owned()]) } else { BTreeSet::new() },
        channels:BTreeSet::from([102]),releases:2027..=2027,..Default::default()};
    let mut owners:BTreeMap<u64,Option<Candidate>>=BTreeMap::new();
    let mut types:BTreeMap<u64,Option<DuctShape>>=BTreeMap::new();
    let summary=native_document::extract_graphs(file,&opts,|record|{
        let owner=record.identity.element_id;
        let graph=record.graph.as_ref().filter(|_| record.status=="complete_bounded_graph"&&record.channel==102);
        if let Some(class)=selected.get(&owner) {
            let value=graph.zip(record.saved_metadata.as_ref()).and_then(|(g,m)|candidate(g,m,*class,owner));
            match owners.entry(owner) {std::collections::btree_map::Entry::Vacant(e)=>{e.insert(value);},std::collections::btree_map::Entry::Occupied(mut e)=>{e.insert(None);}}
        } else if record.class_name.as_deref()==Some("AbsDuctType") {
            let shape=graph.filter(|g|current_owner(g,owner,"AbsDuctType")).and_then(|g|{
                let mut shapes=g.objects.iter().filter_map(|o|DuctShape::of_profile(&o.class_name));
                let one=shapes.next()?;
                shapes.next().is_none().then_some(one)
            });
            match types.entry(owner) {std::collections::btree_map::Entry::Vacant(e)=>{e.insert(shape);},std::collections::btree_map::Entry::Occupied(mut e)=>{e.insert(None);}}
        }
        Ok(())
    })?;
    if !summary.unread_partitions.is_empty() || !summary.routed_to_unread_partitions.is_empty() || summary.current_records_outside_route!=0 {
        return Ok(BTreeMap::new());
    }
    let mut out=BTreeMap::new();
    for (id,value) in owners {
        let Some(mut candidate)=value else {continue};
        if candidate.duct_type.and_then(|t|types.get(&t).copied().flatten())==Some(DuctShape::Rectangular) {
            candidate.groups.entry("Dimensions").or_default().append(&mut candidate.rectangular_sizes);
        }
        if !candidate.groups.is_empty() {out.insert(id,candidate.groups);}
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use crate::research::native_metadata;
    fn graph()->ObjectGraph {
        serde_json::from_value(json!({"consumed_bytes":200,"objects":[
          {"class_tag":1,"class_name":"CableTray","token":0,"start":0,"fields_end":30,"fields":{"m_id":{"m_id":{"m_id64":12}},"m_dWidthOrDiameter":2.0,"m_dHeight":1.0,"m_pCurveDriver":{"offset":8,"pointer_token":3,"class_tag":2}}},
          {"class_tag":2,"class_name":"RbsCurveDriver","token":3,"start":30,"fields_end":60,"fields":{"m_pCrv":{"offset":38,"pointer_token":4,"class_tag":3}}},
          {"class_tag":3,"class_name":"GLine","token":4,"start":60,"fields_end":100,"fields":{"m_origin":[0.0,0.0,0.0],"m_dirVec":[0.0,0.0,1.0],"m_endParams":[0.0,5.0]}}
        ],"edges":[{"source_object_index":0,"pointer_offset":8,"pointer_token":3,"target_object_index":1,"target_class_tag":2},{"source_object_index":1,"pointer_offset":38,"pointer_token":4,"target_object_index":2,"target_class_tag":3}]})).unwrap()
    }
    #[test]
    fn own_line_and_direct_dimensions() {
        let g=graph(); let m=native_metadata::project(&g).unwrap();
        let c=candidate(&g,&m,Class::Tray,12).unwrap();
        assert_eq!(c.groups["Dimensions"].iter().map(|p|p.name.as_str()).collect::<Vec<_>>(),vec!["Width","Height","Length"]);
        assert_eq!(line_length(&g),Some(5.0));
    }
    #[test]
    fn typed_strings_require_one_nonempty_value_on_exact_owner_set() {
        use crate::research::native_metadata::SavedParameterSet;
        use crate::research::native_parameters::Parameter;
        let g=graph();let mut m=native_metadata::project(&g).unwrap();
        let p=||Parameter{serialized_parameter_id:-1001203,storage_type:"String".into(),raw_value:Fv::from("test".to_owned())};
        m.parameter_sets.push(SavedParameterSet{source_object:3,root_pointer_field:"m_pParamValueSetAString".into(),parameters:vec![p()]});
        assert_eq!(raw_string(&m,3,-1001203),Some("test"));
        assert_eq!(raw_string(&m,4,-1001203),None);
        m.parameter_sets[0].parameters.push(p());
        assert_eq!(raw_string(&m,3,-1001203),None);
        m.parameter_sets[0].parameters.pop();
        m.parameter_sets[0].parameters[0].storage_type="Double".into();
        assert_eq!(raw_string(&m,3,-1001203),None);
        m.parameter_sets[0].parameters[0].storage_type="String".into();
        m.parameter_sets[0].parameters[0].raw_value=Fv::from(String::new());
        assert_eq!(raw_string(&m,3,-1001203),None);
    }
    #[test]
    fn rejects_wrong_owner_class_or_id() {
        let g=graph(); let m=native_metadata::project(&g).unwrap();
        assert!(candidate(&g,&m,Class::Duct,12).is_none());
        assert!(candidate(&g,&m,Class::Tray,13).is_none());
        assert_eq!(Class::ifc("IFCPIPEFITTING"),None);
    }
    #[test]
    fn rejects_unowned_or_ambiguous_line() {
        let mut g=graph();g.edges.pop();
        assert_eq!(line_length(&g),None);
        let mut g=graph();g.edges.push(g.edges.last().unwrap().clone());
        assert_eq!(line_length(&g),None);
        let mut g=graph();g.edges[1].pointer_token=5;
        assert_eq!(line_length(&g),None);
    }
}
