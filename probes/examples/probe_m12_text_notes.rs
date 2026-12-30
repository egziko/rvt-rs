//! Optional source-only TextNote reader. No IFC or plotted annotation changes.
//! Build with -p rvt-probes --example probe_m12_text_notes; take a selected
//! list of native IDs, UniqueIds and owner_view_ids from a same-file inventory.
//! Only whitelisted fields of exact current, complete TextNote graphs are emitted.
use anyhow::{Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{NATIVE_RELEASES, Options, extract_graphs};
use rvt::research::native_parameters::ObjectGraph;
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};

fn id(value: &Fv) -> Option<u64> {
    if let Some(n) = value.as_u64() {
        return (n > 0).then_some(n);
    }
    match (value.get("m_id"), value.get("m_id64")) {
        (Some(inner), None) | (None, Some(inner)) => id(inner),
        _ => None,
    }
}

fn vector(value: &Fv) -> Option<[f64; 3]> {
    let values = value.as_array()?;
    if values.len() != 3 {
        return None;
    }
    let result = [
        values[0].as_f64()?,
        values[1].as_f64()?,
        values[2].as_f64()?,
    ];
    result.iter().all(|v| v.is_finite()).then_some(result)
}

fn integer(value: &Fv) -> Option<Value> {
    if let Some(v) = value.as_u64() {
        return Some(json!(v));
    }
    value.as_i64().map(|v| json!(v))
}

fn fragments(value: &Fv) -> Option<(Vec<Value>, Option<String>)> {
    let array = value.as_array()?;
    if array.len() > 100_000 {
        return None;
    }
    let mut result = Vec::with_capacity(array.len());
    let mut plain = None;
    for source in array {
        let text = source.get("m_text")?.as_str()?;
        let length = source.get("m_nLengthInRichEditCtrl")?.as_u64()?;
        let effects = integer(source.get("m_dwEffects")?)?;
        let mask = integer(source.get("m_dwMask")?)?;
        let numbering = integer(source.get("m_paragraphNumberingStyle")?)?;
        // Preserve ordered native fragments even for formatting we do not
        // interpret. Only a measured single simple fragment is plain text;
        // never guess how richer fragments and Ctrl-lengths concatenate.
        let matches_length = u64::try_from(text.encode_utf16().count()).ok()? == length;
        if array.len() == 1
            && matches_length
            && effects.as_u64() == Some(0)
            && mask.as_u64() == Some(0)
            && numbering.as_u64() == Some(0)
        {
            plain = Some(text.to_owned());
        }
        result.push(json!({
            "m_text": text,
            "m_nLengthInRichEditCtrl": length,
            "m_dwEffects": effects,
            "m_dwMask": mask,
            "m_paragraphNumberingStyle": numbering,
            "utf16_length_matches_declared": matches_length,
        }));
    }
    Some((result, plain))
}

// The native rich-text stream belongs to this exact root, not a nearby
// object or another note. Preserve its original bytes in hex, never execute
// RTF or infer glyph layout. Modern native TextNotes can omit plain fragments.
fn rtf(graph: &ObjectGraph) -> Option<Value> {
    let root = graph.objects.first()?;
    let pointer = root.fields.get("m_oSavedRtfData")?;
    let offset = usize::try_from(pointer.get("offset")?.as_u64()?).ok()?;
    let token = u32::try_from(pointer.get("pointer_token")?.as_u64()?).ok()?;
    if token == 0 {
        return None;
    }
    let tag = u16::try_from(pointer.get("class_tag")?.as_u64()?).ok()?;
    let mut edges = graph
        .edges
        .iter()
        .filter(|edge| edge.source_object_index == 0 && edge.pointer_offset == offset);
    let edge = edges.next()?;
    if edges.next().is_some()
        || edge.pointer_token != token
        || edge.target_class_tag != tag
        || edge.target_object_index == 0
    {
        return None;
    }
    let target = graph.objects.get(edge.target_object_index)?;
    if target.class_name != "RtfData" || target.class_tag != tag || target.token != token {
        return None;
    }
    let raw = target.fields.get("m_arrRtfStream")?.as_array()?;
    if raw.len() > 1_048_576 {
        return None;
    }
    let bytes: Vec<u8> = raw
        .iter()
        .map(|v| u8::try_from(v.as_u64()?).ok())
        .collect::<Option<_>>()?;
    if !bytes.starts_with(b"{\\rtf") {
        return None;
    }
    let hex = bytes.iter().map(|b| format!("{b:02x}")).collect::<String>();
    Some(
        json!({"source_field":"TextNote.m_oSavedRtfData -> RtfData.m_arrRtfStream",
        "pointer_offset":offset,"pointer_token":token,"target_class_tag":tag,
        "target_object_index":edge.target_object_index,"byte_count":bytes.len(),"hex":hex}),
    )
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    ensure!(
        args.len() == 2 || (args.len() == 3 && args[2] == "--large-model"),
        "usage: probe_m12_text_notes MODEL.rvt REQUESTS.json [--large-model]"
    );
    let requested: Vec<Value> = serde_json::from_reader(std::fs::File::open(&args[1])?)?;
    ensure!(
        !requested.is_empty() && requested.len() <= 100_000,
        "selected TextNote request count invalid"
    );
    let mut targets = BTreeMap::<u64, (u64, String)>::new();
    for row in requested {
        let element = row["id"]
            .as_u64()
            .filter(|n| *n != 0)
            .ok_or_else(|| anyhow::anyhow!("invalid requested TextNote ID"))?;
        let owner = row["owner_view_id"]
            .as_u64()
            .filter(|n| *n != 0)
            .ok_or_else(|| anyhow::anyhow!("invalid requested owner view"))?;
        let unique = row["unique_id"]
            .as_str()
            .filter(|s| !s.is_empty())
            .ok_or_else(|| anyhow::anyhow!("missing requested UniqueId"))?;
        ensure!(
            element != owner
                && targets
                    .insert(element, (owner, unique.to_owned()))
                    .is_none(),
            "duplicate or ambiguous TextNote request"
        );
    }
    let mut rf =
        RevitFile::open_with_limits(&args[0], rvt::cli::open_limits(None, None, args.len() == 3))?;
    let options = Options {
        selected_ids: targets.keys().copied().collect::<BTreeSet<_>>(),
        channels: BTreeSet::from([102]),
        releases: NATIVE_RELEASES,
        record_extras: true,
        ..Options::default()
    };
    let saved = rf.basic_file_info()?.version;
    let layout = rf.layout_release()?;
    let mut by_id = BTreeMap::<u64, Value>::new();
    let summary = extract_graphs(&mut rf, &options, |record| {
        let eid = record.identity.element_id;
        let Some((owner, unique)) = targets.get(&eid) else {
            anyhow::bail!("unexpected unselected native record");
        };
        ensure!(
            !by_id.contains_key(&eid),
            "duplicate current selected record"
        );
        // No unvalidated graph content escapes, even as a refusal diagnostic.
        let values = if record.channel != 102
            || record.class_name.as_deref() != Some("TextNote")
            || record.status != "complete_bounded_graph"
            || &record.identity.unique_id != unique
        {
            None
        } else {
            record.graph.as_ref().and_then(|g| {
                let root = g.objects.first()?;
                if root.class_name != "TextNote"
                    || root.fields.get("m_id").and_then(id) != Some(eid)
                    || root.fields.get("m_ownerDBViewId").and_then(id) != Some(*owner)
                    || record.source.body_sha256.len() != 64
                {
                    return None;
                }
                let fragments = root.fields.get("m_arrTextFragments").and_then(fragments);
                let native_rtf = rtf(g);
                let has_fragments = fragments.as_ref().is_some_and(|(items, _)| !items.is_empty());
                if !has_fragments && native_rtf.is_none() {
                    return None;
                }
                let (items, plain) = match fragments {
                    Some((items, plain)) => (Some(items), plain),
                    None => (None, None),
                };
                Some(json!({
                    "id": eid, "owner_view_id": owner, "unique_id": unique,
                    "status": if has_fragments { "observed_native_fragments" } else { "observed_native_rtf" },
                    "source": {"channel": record.channel, "class": "TextNote", "status": record.status,
                        "body_sha256": record.source.body_sha256,
                        "stream": record.source.stream, "group_record_offset": record.source.group_record_offset},
                    "native_fragment_field": "TextNote.m_arrTextFragments",
                    "native_fragments": items, "single_simple_fragment_text": plain,
                    "native_rtf": native_rtf,
                    "native_origin_as_stored": root.fields.get("m_orig").and_then(vector),
                    "native_base_vector_as_stored": root.fields.get("m_baseVec").and_then(vector),
                    "native_up_vector_as_stored": root.fields.get("m_upVec").and_then(vector),
                    "native_attribute_id": root.fields.get("m_attrId").and_then(id),
                    "not_rendered_printed_annotation": true,
                }))
            })
        };
        by_id.insert(
            eid,
            values.unwrap_or_else(|| {
                json!({
                    "id": eid, "owner_view_id": owner, "unique_id": unique,
                    "status": "refused_unproven_textnote_graph_or_identity",
                })
            }),
        );
        Ok(())
    })?;
    // Requested but not decoded is explicit. No arbitrary source strings or
    // graph output are logged for unrelated, ambiguous, unsupported records.
    let rows: Vec<_> = targets
        .iter()
        .map(|(eid, (owner, unique))| {
            by_id.remove(eid).unwrap_or_else(|| {
                json!({
                    "id": eid, "owner_view_id": owner, "unique_id": unique,
                    "status": "refused_current_record_not_emitted",
                })
            })
        })
        .collect();
    println!(
        "{}",
        json!({
            "schema_version": 1, "source_release": saved, "layout_release": layout,
            "requested": targets.len(), "native_reader_diagnostics": {
                "selected_records_emitted": summary.emitted_records,
                "complete_graph_records": summary.complete_graph_records,
                "unread_partitions": summary.unread_partitions,
                "routed_to_unread_partitions": summary.routed_to_unread_partitions,
                "selected_ids_without_records": summary.selected_ids_without_records,
            },
            "rows": rows,
        })
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use rvt::research::graph_value::NameTable;

    fn value(raw: Value) -> Fv {
        Fv::from_json(&raw, &mut NameTable::default())
    }

    fn text(s: &str, n: u64, mask: u64) -> Value {
        json!({"m_text": s, "m_nLengthInRichEditCtrl": n, "m_dwEffects": 0,
               "m_dwMask": mask, "m_paragraphNumberingStyle": 0})
    }
    #[test]
    fn exact_simple_utf16() {
        let raw = value(json!([text("🌱", 2, 0)]));
        let (items, plain) = fragments(&raw).unwrap();
        assert_eq!(plain.as_deref(), Some("🌱"));
        assert_eq!(items[0]["utf16_length_matches_declared"], true);
    }
    #[test]
    fn conservative_rich() {
        for raw in [
            json!([text("abc", 3, 1)]),
            json!([text("甲", 2, 0)]),
            json!([text("a", 1, 0), text("b", 1, 0)]),
        ] {
            let (items, plain) = fragments(&value(raw)).unwrap();
            assert!(!items.is_empty());
            assert!(plain.is_none());
        }
        assert!(fragments(&value(json!([{"m_text":"no metadata"}]))).is_none());
    }
    #[test]
    fn exact_ids_no_aliases() {
        assert_eq!(
            id(&value(json!({"m_id":{"m_id64":9223372036854775810_u64}}))),
            Some(9223372036854775810_u64)
        );
        assert_eq!(id(&value(json!({"m_id":42,"m_id64":42}))), None);
        assert_eq!(id(&value(json!(-1))), None);
    }
    fn graph() -> ObjectGraph {
        serde_json::from_value(json!({
            "consumed_bytes": 300,
            "objects": [
                {"class_tag": 10, "class_name": "TextNote", "token": 1,
                 "start": 0, "fields_end": 120, "fields": {
                    "m_oSavedRtfData": {"offset":99,"pointer_token":4294967295_u32,"class_tag":20}}},
                {"class_tag":20,"class_name":"RtfData","token":4294967295_u32,
                 "start":121,"fields_end":300,"fields":{
                    "m_arrRtfStream":[123,92,114,116,102,49,125,0]}}
            ],
            "edges":[{"source_object_index":0,"pointer_offset":99,
                      "pointer_token":4294967295_u32,"target_object_index":1,"target_class_tag":20}]
        })).unwrap()
    }

    #[test]
    fn exact_rtf_source_only() {
        let payload = rtf(&graph()).unwrap();
        assert_eq!(payload["hex"], "7b5c727466317d00");
        assert_eq!(payload["byte_count"], 8);
    }

    #[test]
    fn rtf_wrong_or_ambiguous_pointer_refused() {
        let mut g = graph();
        g.edges[0].source_object_index = 1;
        assert!(rtf(&g).is_none());
        let mut g = graph();
        g.edges[0].pointer_token = 44;
        assert!(rtf(&g).is_none());
        let mut g = graph();
        g.edges.push(g.edges[0].clone());
        assert!(rtf(&g).is_none());
        let mut g = graph();
        g.objects[1].class_name = "Other".to_owned();
        assert!(rtf(&g).is_none());
        let mut g = graph();
        g.objects[1].fields = value(json!({"m_arrRtfStream":[123,92,114,116,102,300]}));
        assert!(rtf(&g).is_none());
    }
}
