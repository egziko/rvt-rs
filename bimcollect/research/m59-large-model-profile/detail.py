"""Add aggregate nested detail probes to measured M58 section probe, no runtime candidate."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'source'
def edit(path,a,b,count=1,first=False):
 p=ROOT/path;s=p.read_text(); assert s.count(a)==count,(path,s.count(a),count,a[:100]);p.write_text(s.replace(a,b,1 if first else -1))
edit('src/lib.rs','pub use reader::RevitFile;','pub use reader::RevitFile;\nmod m59_detail;')
(ROOT/'src/m59_detail.rs').write_text('''// Research-only aggregate nested spans. No native values or names are logged.
use std::{cell::RefCell,collections::BTreeMap,time::Instant};
thread_local! { static ACTIVE:RefCell<Option<(&'static str,BTreeMap<&'static str,(u128,u64)>)>>=const{RefCell::new(None)}; }
pub(crate) struct Group;
impl Group {
    pub(crate) fn start(name:&'static str)->Self {
        ACTIVE.with(|a| { assert!(a.borrow().is_none()); *a.borrow_mut()=Some((name,BTreeMap::new())); });
        Self
    }
}
impl Drop for Group {
    fn drop(&mut self){
        if let Some((name, sums))=ACTIVE.with(|a|a.borrow_mut().take()){
            let out=sums.into_iter().map(|(n,(ns,c))|(n,serde_json::json!({"ms":ns as f64/1e6,"calls":c}))).collect::<BTreeMap<_,_>>();
            eprintln!("m59-detail: {}",serde_json::json!({"name":name,"spans":out}));
        }
    }
}
pub(crate) struct Span(&'static str, Option<Instant>);
impl Drop for Span { fn drop(&mut self){if let Some(t)=self.1 {let ns=t.elapsed().as_nanos();ACTIVE.with(|a|if let Some((_,s))=&mut *a.borrow_mut(){let n=s.entry(self.0).or_default();n.0+=ns;n.1+=1;});}} }
pub(crate) fn span(name:&'static str)->Span{Span(name,ACTIVE.with(|a|a.borrow().is_some()).then(Instant::now))}
''')
p='src/research/partition_schema_mvp.rs'
edit(p,'    rf.report_recovery_section(0, RECOVERY_SECTIONS);','    rf.report_recovery_section(0, RECOVERY_SECTIONS);\n    let m59_group=crate::m59_detail::Group::start("section0");\n    let m59_strings=crate::m59_detail::span("strings");')
edit(p,'    let string_values: Vec<&str> = strings.iter().map(|r| r.value.as_str()).collect();','    drop(m59_strings);\n    let m59_names=crate::m59_detail::span("names");\n    let string_values: Vec<&str> = strings.iter().map(|r| r.value.as_str()).collect();')
edit(p,'    let arc_walls = rf.memoised_arc_wall_scan(revit_version, limits);','    drop(m59_names);\n    let m59_arcs=crate::m59_detail::span("arc_walls");\n    let arc_walls = rf.memoised_arc_wall_scan(revit_version, limits);\n    drop(m59_arcs);\n    let m59_mats=crate::m59_detail::span("material_records");')
edit(p,'    m59_section.boundary(1);','    drop(m59_mats);\n    drop(m59_group);\n    m59_section.boundary(1);')
edit(p,'    rf.report_recovery_section(65, RECOVERY_SECTIONS);','    rf.report_recovery_section(65, RECOVERY_SECTIONS);\n    let m59_group=crate::m59_detail::Group::start("section65");\n    let m59_map=crate::m59_detail::span("raw_material_map");')
edit(p,'        crate::partition_type_materials::type_material_names(rf, revit_version);','        crate::partition_type_materials::type_material_names(rf, revit_version);\n    drop(m59_map);\n    let m59_refine=crate::m59_detail::span("refine_total");')
edit(p,'    } = refine_type_materials(rf, revit_version, &mut type_materials, &out);','    } = refine_type_materials(rf, revit_version, &mut type_materials, &out);\n    drop(m59_refine);\n    let m59_apply=crate::m59_detail::span("refined_apply");')
edit(p,'    m59_section.boundary(66);','    drop(m59_apply);\n    drop(m59_group);\n    m59_section.boundary(66);')
p='src/research/partition_schema_mvp/materials.rs'
edit(p,'    let Ok(records) = crate::elem_table::parse_records(rf) else {','    let m59_names=crate::m59_detail::span("material_names");\n    let Ok(records) = crate::elem_table::parse_records(rf) else {',count=2,first=True)
edit(p,'    let materials: BTreeSet<u32> = names.keys().copied().collect();','    drop(m59_names);\n    let m59_geometry=crate::m59_detail::span("geometry_maps");\n    let materials: BTreeSet<u32> = names.keys().copied().collect();',count=3,first=True)
edit(p,'    let forms = crate::native_family_forms::family_forms(rf, &families).unwrap_or_default();','    drop(m59_geometry);\n    let m59_forms=crate::m59_detail::span("family_forms");\n    let forms = crate::native_family_forms::family_forms(rf, &families).unwrap_or_default();\n    drop(m59_forms);')
p='src/research/native_family_forms.rs'
edit(p,'    let mut documents: BTreeMap<u64, Document> = BTreeMap::new();','    let _m59_docs=crate::m59_detail::span("family_read_documents");\n    let mut documents: BTreeMap<u64, Document> = BTreeMap::new();')
edit(p,'    let blocks = blocks_of(&bodies, families, &keys);','    let m59_blocks=crate::m59_detail::span("family_blocks_of");\n    let blocks = blocks_of(&bodies, families, &keys);\n    drop(m59_blocks);')
edit(p,'                    let Ok(graph) = native_parameters::decode_graph(body, registry) else {','                    let m59_graph=crate::m59_detail::span("family_document_graph");\n                    let Ok(graph) = native_parameters::decode_graph(body, registry) else {')
edit(p,'                    let Some(root) = graph.objects.first() else {','                    drop(m59_graph);\n                    let Some(root) = graph.objects.first() else {')
p='src/reader.rs'
edit(p,'        let raw = self.read_stream(name)?;\n        let stored_len = raw.len();','        let m59_read=crate::m59_detail::span("partition_read");\n        let raw = self.read_stream(name)?;\n        drop(m59_read);\n        let m59_inflate=crate::m59_detail::span("partition_inflate");\n        let stored_len = raw.len();')
edit(p,'        let inflated = Arc::new(inflated);\n        let added = inflated.bytes().len() as u64;','        drop(m59_inflate);\n        let inflated = Arc::new(inflated);\n        let added = inflated.bytes().len() as u64;')
edit(p,'        Ok(compression::prepare_stream_owned(\n            name,\n            self.read_stream(name)?,\n        ))','        let _m59=crate::m59_detail::span("prepared_stream_read");\n        Ok(compression::prepare_stream_owned(\n            name,\n            self.read_stream(name)?,\n        ))')
p='src/ifc/revit_property_sets.rs'
edit(p,'    let saved = crate::research::native_element_parameters::read(file, &ids)?;','    let m59_group=crate::m59_detail::Group::start("native_psets");\n    let m59_read=crate::m59_detail::span("native_parameter_read");\n    let saved = crate::research::native_element_parameters::read(file, &ids)?;\n    drop(m59_read);\n    let m59_apply=crate::m59_detail::span("pset_apply");')
edit(p,'    Ok((report, local_only_values))\n}','    drop(m59_apply);\n    drop(m59_group);\n    Ok((report, local_only_values))\n}')
p='src/research/native_element_parameters.rs'
edit(p,'        |records: &mut BTreeMap<i64, RecordParameters>, record: native_document::Record| {','        |records: &mut BTreeMap<i64, RecordParameters>, record: native_document::Record| {\n            let _m59_visit=crate::m59_detail::span("parameter_record_visit");')
edit(p,'    let mut result = ElementParameters::default();\n    for &element_id in ids {','    let _m59_result=crate::m59_detail::span("parameter_result_assemble");\n    let mut result = ElementParameters::default();\n    for &element_id in ids {')
p='src/research/native_document.rs'
edit(p,'    let pass = definition_pass(file, options, caller)?;','    let m59_def=crate::m59_detail::span("definition_pass");\n    let pass = definition_pass(file, options, caller)?;\n    drop(m59_def);')
edit(p,'    let mut summary = extract_records(file, &nothing, false, definitions, needles.as_ref(), emit)?;','    let m59_extract=crate::m59_detail::span("extract_records");\n    let mut summary = extract_records(file, &nothing, false, definitions, needles.as_ref(), emit)?;\n    drop(m59_extract);\n    let _m59_summary=crate::m59_detail::span("unused_summary_build");')
edit(p,'                    let decoded = native_parameters::decode_graph_cached(','                    let m59_decode=crate::m59_detail::span("decode_graph");\n                    let decoded = native_parameters::decode_graph_cached(')
edit(p,'                    let decoded = decoded.and_then(|(graph, usage)| {','                    drop(m59_decode);\n                    let decoded = decoded.and_then(|(graph, usage)| {')
edit(p,'                            crate::native_metadata::project_with_definitions(graph, definitions)','                            let _m59_project=crate::m59_detail::span("metadata_project");\n                            crate::native_metadata::project_with_definitions(graph, definitions)')
p='src/research/native_metadata.rs'
edit(p,'    let mut result = project(graph)?;\n    let root = &graph.objects[0];','    let m59_project=crate::m59_detail::span("metadata_base_project");\n    let mut result = project(graph)?;\n    drop(m59_project);\n    let root = &graph.objects[0];')
edit(p,'    result.builtin_parameter_definitions = ids','    let m59_clone=crate::m59_detail::span("metadata_def_clone1");\n    result.builtin_parameter_definitions = ids')
edit(p,'    let root = &graph.objects[0];\n    let owner_field = match root.class_name.as_str() {','    drop(m59_clone);\n    let root = &graph.objects[0];\n    let owner_field = match root.class_name.as_str() {')
edit(p,'        result.parameter_definitions = ids\n            .iter()','        let _m59_clone=crate::m59_detail::span("metadata_def_clone2");\n        result.parameter_definitions = ids\n            .iter()')
