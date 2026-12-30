//! Research-only census of native saved view-setting objects and their
//! owning current records. These are serialized field values, not effective
//! Revit view visibility, category membership, or plotted linework.
//!
//! cargo run --locked --profile ci -p rvt-probes --example probe_m12_view_context -- MODEL.rvt [OWNER_ID...]
use anyhow::{Result, ensure};
use rvt::RevitFile;
use rvt::research::native_document::{Options, extract_graphs, NATIVE_RELEASES};
use serde_json::{Value, json, Map};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::{io::Read, path::{Path, PathBuf}};

const RECORD_CLASSES: &[&str] = &[
    "DBViewPlan", "DBView3d", "DBViewSection", "DBViewDrafting",
    "DBViewLegend", "Viewer", "Viewer3d", "Section", "InteriorElevArrow",
    "ParameterFilterElement", "SelectionFilterElement", "AllViewFiltersAppInfo",
    "HiddenElementsViewSettings", "ForeignHiddenElements", "GraphicOverrides",
    "OverrideGraphicSettings",
];

fn setting_name(name: &str) -> bool {
    let n = name.to_ascii_lowercase();
    [
        "visibility", "visible", "hidden", "override", "graphic", "filter", "template",
        "discipline", "detaillevel", "phase", "designoption", "category", "displaystyle",
        "viewtype", "viewname", "viewerid", "viewerflags", "renderstyle", "transparency",
        "halftone", "crop", "reflected", "rule", "displaymode", "hideelements",
    ]
    .iter()
    .any(|part| n.contains(part))
        || name == "m_id"
        || matches!(name, "m_name" | "m_scale" | "m_genElemId" | "m_cutPlaneElev" | "m_bottomClipElev" | "m_topClipElev" | "m_boundedSpace" | "m_primaryViewId" | "m_dependentViewIds" | "m_pViewDisplayMgr" | "m_pParamValueSetInt" | "m_pParamValueSetElementId")
}

fn setting_class(name: &str) -> bool {
    let n = name.to_ascii_lowercase();
    [
        "visibility", "hiddenelement", "override", "overrider", "filter", "discipline",
        "detaillevel", "designoption", "viewtemplate", "hideelements",
    ]
    .iter()
    .any(|part| n.contains(part))
        || matches!(name, "AdHocGraphicSettings" | "ParamValueSetInt" | "ParamValueSetElementId")
}

fn projected(fields: &Value) -> Value {
    let Some(fields) = fields.as_object() else { return Value::Null; };
    let out: Map<_, _> = fields.iter()
        .filter(|(key, _)| setting_name(key))
        .map(|(key, value)| (key.clone(), value.clone()))
        .collect();
    Value::Object(out)
}

// Autodesk BuiltInParameter enum IDs (not display names). Keep only these
// view-context rows of each parameter set and retain its total row count.
// The Python auditor still requires the exact owner pointer and uniqueness.
const VIEW_PARAMS: &[i64] = &[-1_011_002, -1_005_163, -1_012_102, -1_012_103];
fn raw_id(v: &Value) -> Option<i64> {
    if let Some(n) = v.as_i64() { return Some(n); }
    let map = v.as_object()?;
    match (map.get("m_id"), map.get("m_id64")) {
        (Some(inner), None) | (None, Some(inner)) => raw_id(inner),
        _ => None,
    }
}
fn selected_object_fields(class: &str, fields: Value) -> Value {
    if !matches!(class, "ParamValueSetInt" | "ParamValueSetElementId") {
        return fields;
    }
    let Some(rows) = fields.get("m_paramSet").and_then(Value::as_array) else {
        return json!({"m_paramSet":null,"selected_parameter_ids":VIEW_PARAMS,
                      "status":"unread_native_parameter_set"});
    };
    let selected = rows.iter().filter(|r| r.get("m_paramId").and_then(raw_id)
        .is_some_and(|id| VIEW_PARAMS.contains(&id))).collect::<Vec<_>>();
    json!({"m_paramSet":selected,"selected_parameter_ids":VIEW_PARAMS,
           "raw_entry_count":rows.len()})
}

// No arbitrary field array can silently truncate into a plausible setting.
// Preserve the entire selected value or an explicit refusal marker.
fn cap(value: Value) -> Value {
    match serde_json::to_vec(&value) {
        Ok(bytes) if bytes.len() <= 1_048_576 => value,
        Ok(bytes) => json!({"status":"withheld_field_budget", "serialized_bytes":bytes.len()}),
        Err(_) => json!({"status":"withheld_json_serialization"}),
    }
}

fn file_digest(path: &Path) -> Result<(u64, String)> {
    let mut file = std::fs::File::open(path)?;
    let mut buf = [0u8; 64 * 1024];
    let mut size = 0u64;
    let mut hash = Sha256::new();
    loop {
        let n = file.read(&mut buf)?;
        if n == 0 { break; }
        size += n as u64;
        hash.update(&buf[..n]);
    }
    let hex: String = hash.finalize().iter().map(|b| format!("{b:02x}")).collect();
    Ok((size, hex))
}

fn main() -> Result<()> {
    let mut args = std::env::args_os().skip(1);
    let path = PathBuf::from(args.next().ok_or_else(|| anyhow::anyhow!("usage: probe_m12_view_context MODEL.rvt [OWNER_ID...]"))?);
    let (source_bytes, source_sha256) = file_digest(&path)?;
    let requested: Vec<u64> = args.map(|s| s.to_string_lossy().parse::<u64>())
        .collect::<Result<_, _>>()?;
    let ids: BTreeSet<_> = requested.iter().copied().collect();
    ensure!(!ids.contains(&0) && ids.len()==requested.len(), "requested owner ids must be positive and unique");
    let mut file = RevitFile::open_with_limits(&path, rvt::cli::open_limits(None, None, true))?;
    let release = file.basic_file_info()?.version;
    let selected_classes = if ids.is_empty() {
        RECORD_CLASSES.iter().map(|s| s.to_string()).collect()
    } else {
        BTreeSet::new()
    };
    let opts = Options {
        selected_ids: ids.clone(), selected_classes, releases: NATIVE_RELEASES,
        record_extras: true, max_graph_values: 1_000_000, ..Options::default()
    };
    println!("{}", json!({"kind":"header","schema_version":1,"source_release":release,
        "source_bytes":source_bytes,"source_sha256":source_sha256,
        "requested_ids":ids,"semantic_scope":"raw_current_owner_view_context_only",
        "effective_visibility":"not_evaluated", "native_category_membership":"not_evaluated",
        "notes":"all field values remain serialized; do not render visibility or apply filters from this census"}));
    let summary = extract_graphs(&mut file, &opts, |record| {
        let id = record.identity.element_id;
        let source = &record.source;
        if let Some(graph) = &record.graph {
            let Some(root) = graph.objects.first() else {
                println!("{}", json!({"kind":"record","id":id,"class":record.class_name,
                    "status":"refused_empty_graph","source":source}));
                return Ok(());
            };
            let mut outgoing: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
            let mut incoming: BTreeMap<usize, Vec<_>> = BTreeMap::new();
            for edge in &graph.edges {
                outgoing.entry(edge.source_object_index).or_default().push(edge.target_object_index);
                incoming.entry(edge.target_object_index).or_default().push(edge);
            }
            let mut reached = BTreeSet::new();
            let mut queue = VecDeque::from([0usize]);
            while let Some(index) = queue.pop_front() {
                if reached.insert(index) {
                    if let Some(targets) = outgoing.get(&index) {
                        queue.extend(targets.iter().copied());
                    }
                }
            }
            let mut objects = Vec::new();
            for (idx, object) in graph.objects.iter().enumerate() {
                if idx == 0 || !reached.contains(&idx) || !setting_class(&object.class_name) {
                    continue;
                }
                let incoming_edges = incoming.get(&idx);
                objects.push(json!({
                    "object_index":idx, "class":object.class_name, "class_tag":object.class_tag,
                    "token":object.token,"start":object.start,"fields_end":object.fields_end,
                    "incoming_owner_graph_edges":incoming_edges,
                    "raw_fields":cap(selected_object_fields(&object.class_name, object.fields.to_json()))
                }));
            }
            println!("{}", json!({"kind":"record","id":id,"class":root.class_name,
                "status":"complete_owner_graph","channel":record.channel,
                "source":source,"root_setting_fields":cap(projected(&root.fields.to_json())),
                "object_count":graph.objects.len(),"reachable_object_count":reached.len(),
                "setting_objects":objects}));
        } else {
            println!("{}", json!({"kind":"record","id":id,"class":record.class_name,
                "channel":record.channel,"status":record.status,"diagnostic":record.diagnostic,
                "source":source}));
        }
        Ok(())
    })?;
    ensure!(file_digest(&path)? == (source_bytes, source_sha256.clone()), "source changed during view context extraction");
    println!("{}", json!({"kind":"summary","layout_release":summary.revit_version,
        "source_stable":true, "source_sha256":source_sha256,
        "emitted_records":summary.emitted_records,"complete_graph_records":summary.complete_graph_records,
        "unsupported_graph_records":summary.unsupported_graph_records,
        "refused_graph_ids":summary.refused_graph_ids,"unread_partitions":summary.unread_partitions,
        "routed_to_unread_partitions":summary.routed_to_unread_partitions,
        "requested_ids_absent_from_index":summary.requested_ids_absent_from_index,
        "selected_ids_without_records":summary.selected_ids_without_records,
        "current_records_outside_route":summary.current_records_outside_route,
        "classes":summary.classes,"effective_visibility":"not_evaluated"}));
    Ok(())
}
