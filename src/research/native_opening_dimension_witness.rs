//! Strict pre-dedup raw nominal dimension witnesses for selected family
//! openings. Current owner and type identities are distinct from IFC drawing
//! variants. M11's proof is review-only; no standardized Qto inference.
use crate::RevitFile;
use crate::research::graph_value::Fv;
use crate::research::native_document::{Options, Record, extract};
use crate::research::native_metadata::SavedMetadata;
use crate::research::native_parameters::ObjectGraph;
use anyhow::{Result, ensure};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};

const PARAMS: [(i64, &str); 2] = [(-1001301, "Width"), (-1001300, "Height")];
const SETS: [(&str, &str, &str); 4] = [
    ("m_pParamValueSetDouble", "ParamValueSetDouble", "Double"),
    ("m_pParamValueSetInt", "ParamValueSetInt", "Integer"),
    ("m_pParamValueSetAString", "ParamValueSetAString", "String"),
    (
        "m_pParamValueSetElementId",
        "ParamValueSetElementId",
        "ElementId",
    ),
];

fn identifier(value: &Fv) -> Option<i64> {
    if let Some(id) = value.as_i64() {
        return Some(id);
    }
    // Native identifiers may nest m_id/m_id64; do not choose when both occur.
    match (value.get("m_id"), value.get("m_id64")) {
        (Some(inner), None) | (None, Some(inner)) => identifier(inner),
        _ => None,
    }
}

/// A present null native pointer has no graph edge; a non-null pointer must
/// have one and only one root edge at its saved offset and matching token/tag.
/// Missing, external, wrong-class, or duplicated edges refuse the owner.
/// Shared objects are permitted only through this exact root pointer.
fn direct_target(graph: &ObjectGraph, field: &str, class: &str) -> Result<Option<usize>> {
    let root = graph
        .objects
        .first()
        .ok_or_else(|| anyhow::anyhow!("no root"))?;
    let pointer = root
        .fields
        .get(field)
        .ok_or_else(|| anyhow::anyhow!("missing pointer {field}"))?;
    let offset = usize::try_from(
        pointer["offset"]
            .as_u64()
            .ok_or_else(|| anyhow::anyhow!("missing offset {field}"))?,
    )?;
    let token = u32::try_from(
        pointer["pointer_token"]
            .as_u64()
            .ok_or_else(|| anyhow::anyhow!("missing token {field}"))?,
    )?;
    let mut matches = graph
        .edges
        .iter()
        .filter(|e| e.source_object_index == 0 && e.pointer_offset == offset);
    if token == 0 {
        ensure!(matches.next().is_none(), "null pointer has edge {field}");
        return Ok(None);
    }
    let edge = matches
        .next()
        .ok_or_else(|| anyhow::anyhow!("non-null pointer has no local edge {field}"))?;
    ensure!(matches.next().is_none(), "ambiguous pointer edges {field}");
    let tag = u16::try_from(
        pointer["class_tag"]
            .as_u64()
            .ok_or_else(|| anyhow::anyhow!("missing class tag {field}"))?,
    )?;
    let target = graph
        .objects
        .get(edge.target_object_index)
        .ok_or_else(|| anyhow::anyhow!("missing target {field}"))?;
    ensure!(
        edge.target_object_index != 0
            && edge.pointer_token == token
            && edge.target_class_tag == tag
            && target.class_tag == tag
            && target.token == token
            && target.class_name == class,
        "owner pointer token/tag/class mismatch {field}"
    );
    Ok(Some(edge.target_object_index))
}

fn owner_dimensions(graph: &ObjectGraph, metadata: &SavedMetadata, class: &str) -> Result<Value> {
    let owner_field = match class {
        "FamilyInstance" => "m_pInstParams",
        "FamilySymbol" => "m_pParams",
        _ => anyhow::bail!("not family owner"),
    };
    let owner = direct_target(graph, owner_field, "FamilyParams")?;
    // Check the four typed set owners separately. All metadata rows in these
    // classes are direct typed sets; no other owner/prefix may be substituted.
    let mut set_targets = BTreeSet::new();
    for (field, class, storage) in SETS {
        let target = direct_target(graph, field, class)?;
        let mut matching = metadata
            .parameter_sets
            .iter()
            .filter(|m| m.root_pointer_field == field);
        match target {
            None => ensure!(
                matching.next().is_none(),
                "null typed set with projected rows {field}"
            ),
            Some(index) => {
                let projected = matching
                    .next()
                    .ok_or_else(|| anyhow::anyhow!("typed set projection absent {field}"))?;
                ensure!(
                    matching.next().is_none()
                        && projected.source_object == index
                        && set_targets.insert(index),
                    "ambiguous typed set projection {field}"
                );
                let raw = graph.objects[index].fields["m_paramSet"]
                    .as_array()
                    .ok_or_else(|| anyhow::anyhow!("typed set pairs missing {field}"))?;
                ensure!(
                    raw.len() == projected.parameters.len(),
                    "typed set count mismatch {field}"
                );
                // Verify every ID and storage shape before counting even zero
                // own occurrences as proof that type inheritance is allowed.
                for (pair, p) in raw.iter().zip(&projected.parameters) {
                    ensure!(
                        identifier(&pair["m_paramId"]) == Some(p.serialized_parameter_id)
                            && p.storage_type == storage,
                        "typed set id/storage mismatch {field}"
                    );
                    if storage == "Double" {
                        ensure!(
                            pair.get("m_value") == Some(&p.raw_value),
                            "typed double value mismatch {field}"
                        );
                    }
                }
            }
        }
    }
    ensure!(
        metadata.parameter_sets.len() == set_targets.len(),
        "foreign typed set projection"
    );
    ensure!(
        owner.is_none_or(|index| !set_targets.contains(&index)),
        "aliasing typed/family owner"
    );

    let slots: Vec<_> = metadata
        .family_parameter_slots
        .iter()
        .filter(|s| Some(s.source_object) == owner)
        .collect();
    if let Some(index) = owner {
        let raw = graph.objects[index].fields["m_params"]
            .as_array()
            .ok_or_else(|| anyhow::anyhow!("family slot array missing"))?;
        ensure!(slots.len() == raw.len(), "owner family slot count mismatch");
        for (pair, slot) in raw.iter().zip(&slots) {
            ensure!(
                identifier(&pair["m_paramId"]) == Some(slot.parameter_id)
                    && pair.get("m_value") == Some(&slot.double_slot)
                    && pair["m_instance"].as_bool() == Some(slot.stored_instance_flag),
                "owner family slot id/value/flag mismatch"
            );
        }
    }
    ensure!(
        metadata
            .resolved_family_parameters
            .iter()
            .all(|p| Some(p.source_object) == owner),
        "foreign resolved family slot"
    );

    let mut result = serde_json::Map::new();
    for (id, field) in PARAMS {
        let typed: Vec<_> = metadata
            .parameter_sets
            .iter()
            .flat_map(|set| &set.parameters)
            .filter(|p| p.serialized_parameter_id == id)
            .collect();
        let raw_slots: Vec<_> = slots.iter().filter(|s| s.parameter_id == id).collect();
        let projections = metadata
            .raw_field_parameters
            .iter()
            .filter(|p| p.parameter_id == id)
            .count();
        let resolved: Vec<_> = metadata
            .resolved_family_parameters
            .iter()
            .filter(|p| p.parameter_id == id)
            .collect();
        let raw_count = typed.len() + raw_slots.len() + projections;
        let resolved_count = typed.len() + resolved.len() + projections;
        let (status, raw) = if raw_count == 0 && resolved_count == 0 {
            ("absent", None)
        } else if raw_count > 1 || resolved_count > 1 {
            ("duplicate_raw_or_resolved", None)
        } else if projections != 0 {
            // No measured native-field projection for these two IDs yet.
            ("unproven_direct_field_projection", None)
        } else if raw_count != 1 || resolved_count != 1 {
            ("unresolved_family_slot", None)
        } else if let [p] = typed.as_slice() {
            if p.storage_type == "Double" {
                ("unique_typed_double", p.raw_value.as_f64())
            } else {
                ("wrong_storage", None)
            }
        } else if let ([slot], [p]) = (raw_slots.as_slice(), resolved.as_slice()) {
            if p.storage_type != "Double" {
                ("wrong_storage", None)
            } else if !p.has_value
                || p.definition_parameter_id != id
                || p.raw_value != slot.double_slot
                || p.stored_instance_flag != slot.stored_instance_flag
            {
                ("unresolved_family_slot", None)
            } else if slot.reporting
                || p.reporting
                || (class == "FamilySymbol" && slot.stored_instance_flag)
                || (class == "FamilyInstance" && !slot.stored_instance_flag)
            {
                // A reporting or instance-default slot is not an effective
                // nominal value merely because a Double was saved.
                ("ambiguous_slot_scope", None)
            } else {
                ("unique_owner_family_double", p.raw_value.as_f64())
            }
        } else {
            ("unresolved_family_slot", None)
        };
        let raw = raw.filter(|v| v.is_finite() && *v > 0.0 && (v * 0.3048).is_finite());
        let status = if matches!(status, "unique_typed_double" | "unique_owner_family_double")
            && raw.is_none()
        {
            "invalid_dimension"
        } else {
            status
        };
        result.insert(
            field.into(),
            json!({
                "parameter_id": id,
                "typed_occurrences": typed.len(),
                "family_slot_occurrences": raw_slots.len(),
                "projected_occurrences": projections,
                "resolved_slot_occurrences": resolved.len(),
                "raw_occurrences": raw_count,
                "resolved_occurrences": resolved_count,
                "status": status,
                "raw_value_feet": raw,
            }),
        );
    }
    Ok(Value::Object(result))
}

/// Measured 2026 window families store instance values with a false flag in
/// the *instance's* own m_pInstParams. Their master and drawn symbol slots
/// carry true flags and a direct ParameterExpression redirect from nominal to
/// rough built-in. This is a separate exact shape, never a promotion of the
/// ordinary ambiguous-slot result. No expression is evaluated or substituted.
fn exact_variant_slot(
    graph: &ObjectGraph,
    metadata: &SavedMetadata,
    owner: usize,
    id: i64,
    flag: bool,
    expression_id: Option<i64>,
) -> Option<f64> {
    // Count raw direct typed sets and raw projections even before dedup. The
    // source graph owner itself is independently checked by owner_dimensions.
    if metadata
        .parameter_sets
        .iter()
        .flat_map(|s| &s.parameters)
        .any(|p| p.serialized_parameter_id == id)
        || metadata
            .raw_field_parameters
            .iter()
            .any(|p| p.parameter_id == id)
    {
        return None;
    }
    let mut slots = metadata
        .family_parameter_slots
        .iter()
        .filter(|p| p.source_object == owner && p.parameter_id == id);
    let s = slots.next()?;
    if slots.next().is_some() {
        return None;
    }
    let mut resolved = metadata
        .resolved_family_parameters
        .iter()
        .filter(|p| p.parameter_id == id);
    let r = resolved.next()?;
    if resolved.next().is_some()
        || r.source_object != owner
        || r.storage_type != "Double"
        || !r.has_value
        || r.definition_parameter_id != id
        || r.raw_value != s.double_slot
        || r.stored_instance_flag != flag
        || s.stored_instance_flag != flag
        || r.reporting
        || s.reporting
        || s.integer_slot.as_i64() != Some(0)
        || s.element_id_slot != -1
        || s.string_slot.as_str() != Some("")
    {
        return None;
    }
    let ptr = &s.expression_pointer;
    let token = ptr["pointer_token"].as_u64()?;
    let offset = usize::try_from(ptr["offset"].as_u64()?).ok()?;
    let mut edges = graph
        .edges
        .iter()
        .filter(|e| e.source_object_index == owner && e.pointer_offset == offset);
    match expression_id {
        None => {
            if token != 0 || ptr["class_tag"].as_u64().is_some() || edges.next().is_some() {
                return None;
            }
        }
        Some(rough) => {
            let edge = edges.next()?;
            let tag = u16::try_from(ptr["class_tag"].as_u64()?).ok()?;
            let target = graph.objects.get(edge.target_object_index)?;
            if edges.next().is_some()
                || token != u64::from(u32::MAX)
                || edge.pointer_token != u32::MAX
                || edge.target_class_tag != tag
                || target.class_tag != tag
                || target.token != u32::MAX
                || target.class_name != "ParameterExpression"
                || identifier(target.fields.get("m_paramId")?) != Some(rough)
            {
                return None;
            }
        }
    }
    let v = r.raw_value.as_f64()?;
    (v.is_finite() && v > 0.0 && (v * 0.3048).is_finite()).then_some(v)
}

fn variant_scope_values(
    graph: &ObjectGraph,
    metadata: &SavedMetadata,
    class: &str,
    dimensions: &Value,
) -> Option<[f64; 2]> {
    let (field, flag) = match class {
        "FamilyInstance" => ("m_pInstParams", false),
        "FamilySymbol" => ("m_pParams", true),
        _ => return None,
    };
    let owner = direct_target(graph, field, "FamilyParams").ok()??;
    let mut out = [0.0; 2];
    for (i, (nominal, name)) in PARAMS.into_iter().enumerate() {
        let raw = &dimensions[name];
        // The usual pre-dedup read must explicitly refuse this flag scope;
        // retain that refusal even when the additional exact witness succeeds.
        if raw["status"].as_str() != Some("ambiguous_slot_scope")
            || raw["raw_occurrences"].as_u64() != Some(1)
            || raw["resolved_occurrences"].as_u64() != Some(1)
        {
            return None;
        }
        let rough = match nominal {
            -1001301 => -1001305,
            -1001300 => -1001304,
            _ => return None,
        };
        let n = exact_variant_slot(graph, metadata, owner, nominal, flag, flag.then_some(rough))?;
        let r = exact_variant_slot(graph, metadata, owner, rough, flag, None)?;
        // Both *saved* nominal and rough values are individually read and must
        // agree. A missing nominal field is never filled from a rough field.
        if n != r {
            return None;
        }
        out[i] = n;
    }
    Some(out)
}

/// Native perimeter is only eligible on a current drawn symbol whose own
/// exact channel-102 root edge resolves one closed four-line CurveLoop.
/// No token-only fallback, bounding rectangle, diagonal, repeated corner,
/// partial line, or arbitrary projected shape qualifies. This helper is
/// invoked only by exact 2022/2027 opt-in owner censuses, not default export.
fn cut_loop_target(g: &ObjectGraph, source: usize, p: &Fv, class: &str) -> Option<usize> {
    let offset = usize::try_from(p["offset"].as_u64()?).ok()?;
    let token = u32::try_from(p["pointer_token"].as_u64()?).ok()?;
    let tag = u16::try_from(p["class_tag"].as_u64()?).ok()?;
    if token == 0 {
        return None;
    }
    let mut matching = g.edges.iter()
        .filter(|e| e.source_object_index == source && e.pointer_offset == offset);
    let e = matching.next()?;
    if matching.next().is_some() || e.pointer_token != token || e.target_class_tag != tag {
        return None;
    }
    let obj = g.objects.get(e.target_object_index)?;
    (obj.class_name == class && obj.class_tag == tag && obj.token == token
        && e.target_object_index != source).then_some(e.target_object_index)
}
fn cut_loop_tuple<const N: usize>(v: &Fv) -> Option<[f64; N]> {
    let a = v.as_array()?;
    if a.len() != N {
        return None;
    }
    let mut out = [0.; N];
    for (i, x) in a.iter().enumerate() {
        out[i] = x.as_f64()?;
        if !out[i].is_finite() {
            return None;
        }
    }
    Some(out)
}
fn source_rectangular_cut(g: &ObjectGraph) -> Option<([f64; 2], f64)> {
    let root = g.objects.first()?;
    let [p] = root.fields.get("m_pCutLoops")?.as_array()? else { return None };
    let idx = cut_loop_target(g, 0, p, "CurveLoop")?;
    let lp = &g.objects[idx];
    if lp.fields.get("m_open")?.as_bool() != Some(false) {
        return None;
    }
    let [a, b, c, d] = lp.fields.get("m_curves")?.as_array()? else { return None };
    let mut ends = [[[0.; 3]; 2]; 4];
    let mut seen = BTreeSet::new();
    for (i, p) in [a, b, c, d].into_iter().enumerate() {
        let k = cut_loop_target(g, idx, p, "GLine")?;
        if !seen.insert(k) {
            return None;
        }
        let line = &g.objects[k];
        let origin = cut_loop_tuple::<3>(line.fields.get("m_origin")?)?;
        let dir = cut_loop_tuple::<3>(line.fields.get("m_dirVec")?)?;
        let params = cut_loop_tuple::<2>(line.fields.get("m_endParams")?)?;
        for j in 0..2 {
            for k in 0..3 {
                ends[i][j][k] = origin[k] + dir[k] * params[j];
                if !ends[i][j][k].is_finite() {
                    return None;
                }
            }
        }
    }
    rectangular_cut_ends(ends)
}
fn rectangular_cut_ends(ends: [[[f64; 3]; 2]; 4]) -> Option<([f64; 2], f64)> {
    const TOL: f64 = 1e-9;
    let near = |a: f64, b: f64| (a - b).abs() <= TOL;
    let mut lo = [f64::INFINITY; 3];
    let mut hi = [f64::NEG_INFINITY; 3];
    for (i, e) in ends.iter().enumerate() {
        for k in 0..3 {
            if !near(e[1][k], ends[(i + 1) % 4][0][k]) {
                return None;
            }
        }
        for p in e {
            for k in 0..3 {
                lo[k] = lo[k].min(p[k]);
                hi[k] = hi[k].max(p[k]);
            }
        }
    }
    let w = hi[0] - lo[0];
    let h = hi[2] - lo[2];
    if !near(lo[1], hi[1]) || w <= 2. * TOL || h <= 2. * TOL
        || !w.is_finite() || !h.is_finite()
    {
        return None;
    }
    let mut corners = BTreeSet::new();
    let mut prev = None;
    let mut perimeter = 0.;
    for e in ends {
        let mut xy = [0; 2];
        for (i, p) in e.iter().enumerate() {
            let bit = |k: usize| {
                if near(p[k], lo[k]) { Some(0) }
                else if near(p[k], hi[k]) { Some(1) }
                else { None }
            };
            xy[i] = bit(0)? + 2 * bit(2)?;
            if !near(p[1], lo[1]) {
                return None;
            }
        }
        let edge = xy[0] ^ xy[1];
        if !matches!(edge, 1 | 2) || prev == Some(edge) || !corners.insert(xy[0]) {
            return None;
        }
        prev = Some(edge);
        perimeter += (0..3).map(|k| (e[1][k] - e[0][k]).powi(2)).sum::<f64>().sqrt();
    }
    if corners.len() != 4 || !perimeter.is_finite() || (perimeter - 2. * (w + h)).abs() > 4. * TOL {
        return None;
    }
    Some(([w, h], perimeter))
}

fn census(record: &Record, variant_scope: bool, perimeter_scope: Option<&str>) -> Value {
    let id = record.identity.element_id;
    let class = record.class_name.as_deref().unwrap_or("unknown");
    let result = (|| -> Result<Value> {
        ensure!(
            record.channel == 102 && record.status == "complete_bounded_graph",
            "not complete current channel 102"
        );
        let graph = record
            .graph
            .as_ref()
            .ok_or_else(|| anyhow::anyhow!("missing graph"))?;
        let root = graph
            .objects
            .first()
            .ok_or_else(|| anyhow::anyhow!("missing graph root"))?;
        ensure!(
            root.class_name == class
                && root
                    .fields
                    .get("m_id")
                    .and_then(identifier)
                    .and_then(|n| u64::try_from(n).ok())
                    == Some(id),
            "current owner class/id mismatch"
        );
        let metadata = record
            .saved_metadata
            .as_ref()
            .ok_or_else(|| anyhow::anyhow!("missing saved metadata"))?;
        let native_type = if class == "FamilyInstance" {
            let native_type = root
                .fields
                .get("m_masterSymbolId")
                .and_then(identifier)
                .and_then(|n| u64::try_from(n).ok())
                .filter(|n| *n > 0 && *n != id)
                .ok_or_else(|| anyhow::anyhow!("missing/invalid native master symbol identity"))?;
            Some(native_type)
        } else {
            None
        };
        let drawn = if class == "FamilyInstance" {
            // Match the measured original_symbols reader: exactly one saved
            // InstanceInfo in this complete, bounded current owner graph.
            let mut infos = graph
                .objects
                .iter()
                .filter(|o| o.class_name == "InstanceInfo");
            match (infos.next(), infos.next()) {
                (Some(info), None) => info
                    .fields
                    .get("m_symbolId")
                    .and_then(identifier)
                    .and_then(|n| u64::try_from(n).ok())
                    .filter(|n| *n > 0 && *n != id),
                _ => None,
            }
        } else {
            None
        };
        let symbol_master = (class == "FamilySymbol")
            .then(|| {
                root.fields
                    .get("m_masterId")
                    .and_then(identifier)
                    .and_then(|n| u64::try_from(n).ok())
                    .filter(|n| *n > 0 && *n != id)
            })
            .flatten();
        let symbol_family = (class == "FamilySymbol")
            .then(|| {
                root.fields
                    .get("m_familyId")
                    .and_then(identifier)
                    .and_then(|n| u64::try_from(n).ok())
                    .filter(|n| *n > 0 && *n != id)
            })
            .flatten();
        let dimensions = owner_dimensions(graph, metadata, class)?;
        let values = variant_scope
            .then(|| variant_scope_values(graph, metadata, class, &dimensions))
            .flatten();
        let mut result = json!({"record_id": id, "class": class, "status": "complete_owner_census",
            "native_master_symbol_id": native_type, "native_drawn_symbol_id": drawn,
            "native_symbol_master_id": symbol_master, "native_symbol_family_id": symbol_family,
            "dimensions": dimensions});
        if variant_scope {
            result["exact_2026_variant_owner_values_feet"] = json!(values);
        }
        if let Some(field) = perimeter_scope
            && class == "FamilySymbol"
        {
            result[field] = json!(source_rectangular_cut(graph));
        }
        Ok(result)
    })();
    // Error details only describe graph shape; avoid emitting file/site data.
    result.unwrap_or_else(|error| json!({"record_id": id, "class": class, "status": "owner_census_refused", "reason": error.to_string()}))
}

/// Read compact pre-dedup source evidence for unique requested current owners.
/// No IFC quantity is created by this reader.
pub fn read(rf: &mut RevitFile, ids: &BTreeSet<u64>) -> Result<Value> {
    read_inner(rf, ids, false, false, false)
}

/// Separate 2026 exact instance/drawn/master witness source pass. The old
/// source census output and its ambiguity/refusal semantics are untouched.
pub fn read_2026_window_variants(rf: &mut RevitFile, ids: &BTreeSet<u64>) -> Result<Value> {
    read_inner(rf, ids, true, false, false)
}

/// Exact 32-bit saved/layout opening scope, separately calibrated against
/// original native exports. Never widens the mixed 2024/23 or 2026 reader.
pub fn read_legacy_openings(rf: &mut RevitFile, ids: &BTreeSet<u64>) -> Result<Value> {
    read_inner(rf, ids, false, true, false)
}

/// Dedicated exact 2027 current-owner rectangular cut scope. No ordinary
/// nominal witness or other release automatically acquires perimeter proof.
pub fn read_2027_window_perimeters(rf: &mut RevitFile, ids: &BTreeSet<u64>) -> Result<Value> {
    read_inner(rf, ids, false, false, true)
}

fn read_inner(
    rf: &mut RevitFile,
    ids: &BTreeSet<u64>,
    variant_scope: bool,
    legacy_scope: bool,
    perimeter_2027_scope: bool,
) -> Result<Value> {
    ensure!(
        !ids.is_empty() && !ids.contains(&0),
        "IDs must be nonempty and positive"
    );
    let save_release = rf.basic_file_info()?.version;
    let layout_release = rf.layout_release()?;
    ensure!(
        !variant_scope || (save_release == 2026 && layout_release == 2026),
        "2026 variant scope release mismatch"
    );
    ensure!(
        !legacy_scope || (matches!(save_release, 2020 | 2022) && save_release == layout_release),
        "legacy opening scope release mismatch"
    );
    ensure!(
        !perimeter_2027_scope || (save_release == 2027 && layout_release == 2027),
        "2027 window perimeter scope release mismatch"
    );
    let perimeter_field = if perimeter_2027_scope {
        Some("exact_2027_rectangular_cut_feet")
    } else if legacy_scope && save_release == 2022 {
        Some("exact_2022_rectangular_cut_feet")
    } else {
        None
    };
    let opts = Options {
        selected_ids: ids.clone(),
        selected_classes: BTreeSet::from(["FamilySymbol".to_owned()]),
        releases: if legacy_scope { 2020..=2022 } else { 2023..=2027 },
        ..Options::default()
    };
    let mut records = BTreeMap::<u64, Value>::new();
    let mut duplicate = BTreeSet::new();
    let summary = extract(rf, &opts, |record| {
        let id = record.identity.element_id;
        if records.contains_key(&id) {
            duplicate.insert(id);
        }
        records.insert(id, census(&record, variant_scope, perimeter_field));
        Ok(())
    })?;
    for id in duplicate {
        records.insert(
            id,
            json!({"record_id": id, "status": "duplicate_current_owner"}),
        );
    }
    // Keep only explicitly requested occurrences and their own master types.
    let needed: BTreeSet<u64> = ids
        .iter()
        .copied()
        .chain(ids.iter().flat_map(|id| {
            let record = records.get(id);
            ["native_master_symbol_id", "native_drawn_symbol_id"]
                .into_iter()
                .filter_map(move |field| record?.get(field)?.as_u64())
        }))
        .collect();
    records.retain(|id, _| needed.contains(id));
    let unread = !rf.unread_streams().is_empty() || !summary.unread_partitions.is_empty();
    // A partial read cannot prove zero own observations. The independent
    // auditor refuses this flag rather than distinguishing unvisited owners.
    let mut result = json!({
        "schema_version": 1,
        "saved_release": save_release,
        "layout_release": layout_release,
        "read_complete": !unread,
        "requested_ids": ids,
        "records": records
    });
    if variant_scope {
        result["exact_2026_variant_scope"] = json!(true);
    }
    if legacy_scope {
        result["exact_legacy_opening_scope"] = json!(true);
    }
    if perimeter_2027_scope {
        result["exact_2027_window_perimeter_scope"] = json!(true);
    }
    Ok(result)
}

/// Effective nominal instance and drawn symbol must agree exactly; master's
/// instance-default dimensions must differ on at least one axis. The emitted
/// IFC type identity is the current master, not the drawn graphics alias.
pub(crate) fn corroborated_2026_window_variant(
    census: &Value,
    instance_id: u64,
    model_type_id: u64,
) -> Option<[f64; 2]> {
    if census["schema_version"].as_u64() != Some(1)
        || census["read_complete"].as_bool() != Some(true)
        || census["saved_release"].as_u64() != Some(2026)
        || census["layout_release"].as_u64() != Some(2026)
        || census["exact_2026_variant_scope"].as_bool() != Some(true)
    {
        return None;
    }
    let record = |id: u64, class: &str| -> Option<&Value> {
        let r = census.get("records")?.get(id.to_string())?;
        (id > 0
            && r["record_id"].as_u64() == Some(id)
            && r["class"].as_str() == Some(class)
            && r["status"].as_str() == Some("complete_owner_census"))
        .then_some(r)
    };
    let instance = record(instance_id, "FamilyInstance")?;
    let master_id = instance["native_master_symbol_id"].as_u64()?;
    let drawn_id = instance["native_drawn_symbol_id"].as_u64()?;
    if master_id == 0
        || drawn_id == 0
        || master_id == drawn_id
        || master_id == instance_id
        || drawn_id == instance_id
        || model_type_id != master_id
    {
        return None;
    }
    let m = record(master_id, "FamilySymbol")?;
    let d = record(drawn_id, "FamilySymbol")?;
    let family = m["native_symbol_family_id"].as_u64()?;
    if family == 0
        || d["native_symbol_family_id"].as_u64() != Some(family)
        || d["native_symbol_master_id"].as_u64() != Some(master_id)
    {
        return None;
    }
    let values = |r: &Value| -> Option<[f64; 2]> {
        let a = r["exact_2026_variant_owner_values_feet"].as_array()?;
        let [w, h] = a.as_slice() else {
            return None;
        };
        let v = [w.as_f64()?, h.as_f64()?];
        v.iter()
            .all(|x| x.is_finite() && *x > 0.0 && (x * 0.3048).is_finite())
            .then_some(v)
    };
    let (own, drawn, master) = (values(instance)?, values(d)?, values(m)?);
    if own != drawn || own == master {
        return None;
    }
    (own[0] * own[1]).is_finite().then_some(own)
}

/// Complete current raw nominal dimensions and the drawn symbol's
/// independently measured, ordered rectangular cut must agree. The
/// evaluated Revit exported area remains unproved and is not inferred.
pub(crate) fn corroborated_2022_opening_perimeter(
    census: &Value,
    instance_id: u64,
    model_type_id: u64,
) -> Option<f64> {
    if census["saved_release"].as_u64() != Some(2022) {
        return None;
    }
    let nominal = corroborated_legacy_opening(census, instance_id, model_type_id)?;
    corroborated_rectangular_perimeter(census, instance_id, nominal, "exact_2022_rectangular_cut_feet")
}

/// 2027's independently measured rectangular *windows* can have their
/// already-held standard Width and Height corroborated here. No release
/// widening of the 2022 nominal quantity recovery lane.
pub(crate) fn corroborated_2027_window_perimeter(
    census: &Value,
    instance_id: u64,
    model_type_id: u64,
    nominal: [f64; 2],
) -> Option<f64> {
    if census["schema_version"].as_u64() != Some(1)
        || census["read_complete"].as_bool() != Some(true)
        || census["saved_release"].as_u64() != Some(2027)
        || census["layout_release"].as_u64() != Some(2027)
        || census["exact_2027_window_perimeter_scope"].as_bool() != Some(true)
        || corroborated_type_sized_owner(census, instance_id, model_type_id)? != nominal
    {
        return None;
    }
    corroborated_rectangular_perimeter(census, instance_id, nominal, "exact_2027_rectangular_cut_feet")
}

fn corroborated_rectangular_perimeter(
    census: &Value,
    instance_id: u64,
    nominal: [f64; 2],
    field: &str,
) -> Option<f64> {
    let records = census.get("records")?;
    let drawn_id = records.get(instance_id.to_string())?["native_drawn_symbol_id"].as_u64()?;
    let exact = records.get(drawn_id.to_string())?.get(field)?;
    let [size, perimeter] = exact.as_array()?.as_slice() else { return None; };
    let [width, height] = size.as_array()?.as_slice() else { return None; };
    let size = [width.as_f64()?, height.as_f64()?];
    let perimeter = perimeter.as_f64()?;
    (size.into_iter().zip(nominal).all(|(a, b)| a.is_finite() && a > 0.0 && (a - b).abs() <= 1e-9)
        && perimeter.is_finite() && perimeter > 0.0
        && (perimeter - 2.0 * (nominal[0] + nominal[1])).abs() <= 4e-9)
        .then_some(perimeter)
}


/// Exact current 32-bit type-sized opening. The occurrence must have no own
/// nominal values, the model type must be the native master, and the distinct
/// drawing symbol must point to it as its same-family alias. Both owners have
/// exactly one resolved nonreporting FamilyParams Double per nominal field,
/// with exact agreement. No unresolved/duplicate/typed/partial/raw reporting
/// or absent drawing-symbol slot is accepted.
pub(crate) fn corroborated_legacy_opening(
    census: &Value,
    instance_id: u64,
    model_type_id: u64,
) -> Option<[f64; 2]> {
    let release = census["saved_release"].as_u64()?;
    if census["schema_version"].as_u64() != Some(1)
        || census["read_complete"].as_bool() != Some(true)
        || !matches!(release, 2020 | 2022)
        || census["layout_release"].as_u64() != Some(release)
        || census["exact_legacy_opening_scope"].as_bool() != Some(true)
    {
        return None;
    }
    corroborated_type_sized_owner(census, instance_id, model_type_id)
}

/// Shared raw current owner identity predicate. Each caller must prove its
/// own release and census mode before reaching this function.
fn corroborated_type_sized_owner(
    census: &Value,
    instance_id: u64,
    model_type_id: u64,
) -> Option<[f64; 2]> {
    let record = |id: u64, class: &str| -> Option<&Value> {
        let r = census.get("records")?.get(id.to_string())?;
        (id > 0 && r["record_id"].as_u64() == Some(id)
            && r["class"].as_str() == Some(class)
            && r["status"].as_str() == Some("complete_owner_census"))
        .then_some(r)
    };
    let instance = record(instance_id,"FamilyInstance")?;
    let master_id = instance["native_master_symbol_id"].as_u64()?;
    let drawn_id = instance["native_drawn_symbol_id"].as_u64()?;
    if master_id == 0 || drawn_id == 0 || master_id == drawn_id || master_id == instance_id
        || drawn_id == instance_id || model_type_id != master_id {
        return None;
    }
    let master = record(master_id,"FamilySymbol")?;
    let drawn = record(drawn_id,"FamilySymbol")?;
    let family = master["native_symbol_family_id"].as_u64()?;
    if family == 0 || drawn["native_symbol_family_id"].as_u64() != Some(family)
        || drawn["native_symbol_master_id"].as_u64() != Some(master_id) {
        return None;
    }
    fn dim<'a>(r: &'a Value,name: &str,id: i64) -> Option<&'a Value> {
        let d = r.get("dimensions")?.get(name)?;
        (d["parameter_id"].as_i64() == Some(id)).then_some(d)
    }
    let counts = ["typed_occurrences","family_slot_occurrences","projected_occurrences",
        "resolved_slot_occurrences","raw_occurrences","resolved_occurrences"];
    let absent = |d: &Value| {
        d["status"].as_str() == Some("absent")
            && d.get("raw_value_feet").is_some_and(Value::is_null)
            && counts.iter().all(|f| d[*f].as_u64() == Some(0))
    };
    let value = |d: &Value| -> Option<f64> {
        if d["raw_occurrences"].as_u64() != Some(1)
            || d["resolved_occurrences"].as_u64() != Some(1)
            || d["projected_occurrences"].as_u64() != Some(0) {
            return None;
        }
        let t = d["typed_occurrences"].as_u64()?;
        let s = d["family_slot_occurrences"].as_u64()?;
        let r = d["resolved_slot_occurrences"].as_u64()?;
        match d["status"].as_str()? {
            "unique_owner_family_double" if (t,s,r) == (0,1,1) => {}
            _ => return None,
        }
        let v = d["raw_value_feet"].as_f64()?;
        (v.is_finite() && v > 0.0 && (v*0.3048).is_finite()).then_some(v)
    };
    let mut size = [0.0;2];
    for (axis,(parameter,name)) in PARAMS.into_iter().enumerate() {
        if !absent(dim(instance,name,parameter)?) {
            return None;
        }
        let a = value(dim(master,name,parameter)?)?;
        let b = value(dim(drawn,name,parameter)?)?;
        if b != a {
            return None;
        }
        size[axis] = a;
    }
    (size[0]*size[1]).is_finite().then_some(size)
}

/// Only the measured mixed 2024-save/2023-layout alias case: both saved
/// master and drawing-symbol owner's native built-in dimensions agree
/// exactly, and the instance holds zero own observations of each. Returned
/// values remain nominal review evidence, not measured Overall or IFC Qto.
pub(crate) fn corroborated_alias_dimensions(
    census: &Value,
    instance_id: u64,
    model_type_id: u64,
) -> Option<[f64; 2]> {
    if census["schema_version"].as_u64() != Some(1)
        || census["read_complete"].as_bool() != Some(true)
        || census["saved_release"].as_u64() != Some(2024)
        || census["layout_release"].as_u64() != Some(2023)
    {
        return None;
    }
    let record = |id: u64, class: &str| -> Option<&Value> {
        let r = census.get("records")?.get(id.to_string())?;
        (id > 0
            && r["record_id"].as_u64() == Some(id)
            && r["class"].as_str() == Some(class)
            && r["status"].as_str() == Some("complete_owner_census"))
        .then_some(r)
    };
    let instance = record(instance_id, "FamilyInstance")?;
    let master_id = instance["native_master_symbol_id"].as_u64()?;
    let drawn_id = instance["native_drawn_symbol_id"].as_u64()?;
    if master_id == 0
        || drawn_id == 0
        || master_id == drawn_id
        || master_id == instance_id
        || drawn_id == instance_id
        || model_type_id != drawn_id
    {
        return None;
    }
    let master = record(master_id, "FamilySymbol")?;
    let drawn = record(drawn_id, "FamilySymbol")?;
    let family = master["native_symbol_family_id"].as_u64()?;
    if family == 0
        || drawn["native_symbol_family_id"].as_u64() != Some(family)
        || drawn["native_symbol_master_id"].as_u64() != Some(master_id)
    {
        return None;
    }
    fn field<'a>(r: &'a Value, name: &str, parameter: i64) -> Option<&'a Value> {
        let d = r.get("dimensions")?.get(name)?;
        (d["parameter_id"].as_i64() == Some(parameter)).then_some(d)
    }
    let count_fields = [
        "typed_occurrences",
        "family_slot_occurrences",
        "projected_occurrences",
        "resolved_slot_occurrences",
        "raw_occurrences",
        "resolved_occurrences",
    ];
    let absent = |d: &Value| -> bool {
        d["status"].as_str() == Some("absent")
            && d.get("raw_value_feet").is_some_and(Value::is_null)
            && count_fields.iter().all(|f| d[*f].as_u64() == Some(0))
    };
    let value = |d: &Value| -> Option<f64> {
        if d["raw_occurrences"].as_u64() != Some(1)
            || d["resolved_occurrences"].as_u64() != Some(1)
            || d["projected_occurrences"].as_u64() != Some(0)
        {
            return None;
        }
        let t = d["typed_occurrences"].as_u64()?;
        let s = d["family_slot_occurrences"].as_u64()?;
        let r = d["resolved_slot_occurrences"].as_u64()?;
        match d["status"].as_str()? {
            "unique_typed_double" if (t, s, r) == (1, 0, 0) => {}
            "unique_owner_family_double" if (t, s, r) == (0, 1, 1) => {}
            _ => return None,
        }
        let v = d["raw_value_feet"].as_f64()?;
        (v.is_finite() && v > 0.0 && (v * 0.3048).is_finite()).then_some(v)
    };
    let mut dimensions = [0.0; 2];
    for (i, (parameter, name)) in PARAMS.into_iter().enumerate() {
        if !absent(field(instance, name, parameter)?) {
            return None;
        }
        let a = value(field(master, name, parameter)?)?;
        let b = value(field(drawn, name, parameter)?)?;
        // This exact agreement is the measured scope. A size variant with a
        // different nominal value remains outside the automatic review.
        if a != b {
            return None;
        }
        dimensions[i] = a;
    }
    let area = dimensions[0] * dimensions[1];
    (area.is_finite() && area > 0.0).then_some(dimensions)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::research::native_metadata::project;

    #[test]
    fn exact_2026_window_variant_identity_and_effective_values() {
        let c = json!({"schema_version":1,"read_complete":true,"saved_release":2026,"layout_release":2026,"exact_2026_variant_scope":true,"records":{
          "1":{"record_id":1,"class":"FamilyInstance","status":"complete_owner_census","native_master_symbol_id":2,"native_drawn_symbol_id":3,"exact_2026_variant_owner_values_feet":[4.0,5.0]},
          "2":{"record_id":2,"class":"FamilySymbol","status":"complete_owner_census","native_symbol_family_id":9,"exact_2026_variant_owner_values_feet":[6.0,5.0]},
          "3":{"record_id":3,"class":"FamilySymbol","status":"complete_owner_census","native_symbol_family_id":9,"native_symbol_master_id":2,"exact_2026_variant_owner_values_feet":[4.0,5.0]}}});
        assert_eq!(corroborated_2026_window_variant(&c, 1, 2), Some([4.0, 5.0]));
        assert!(corroborated_2026_window_variant(&c, 1, 3).is_none());
        for (record, field, value) in [
            ("1", "status", json!("partial")),
            ("1", "native_drawn_symbol_id", json!(2)),
            ("3", "native_symbol_master_id", json!(4)),
            ("3", "native_symbol_family_id", json!(10)),
            (
                "3",
                "exact_2026_variant_owner_values_feet",
                json!([4.0, 4.9]),
            ),
            (
                "2",
                "exact_2026_variant_owner_values_feet",
                json!([4.0, 5.0]),
            ),
            ("1", "exact_2026_variant_owner_values_feet", Value::Null),
        ] {
            let mut bad = c.clone();
            bad["records"][record][field] = value;
            assert!(corroborated_2026_window_variant(&bad, 1, 2).is_none());
        }
        for (field, value) in [
            ("layout_release", json!(2025)),
            ("read_complete", json!(false)),
            ("exact_2026_variant_scope", json!(false)),
        ] {
            let mut bad = c.clone();
            bad[field] = value;
            assert!(corroborated_2026_window_variant(&bad, 1, 2).is_none());
        }
    }

    #[test]
    fn exact_legacy_opening_owner_alias_contract() {
        let absent = |parameter| json!({"parameter_id":parameter,"status":"absent","typed_occurrences":0,
            "family_slot_occurrences":0,"projected_occurrences":0,"resolved_slot_occurrences":0,
            "raw_occurrences":0,"resolved_occurrences":0,"raw_value_feet":null});
        let measured = |parameter, value| json!({"parameter_id":parameter,"status":"unique_owner_family_double",
            "typed_occurrences":0,"family_slot_occurrences":1,"projected_occurrences":0,
            "resolved_slot_occurrences":1,"raw_occurrences":1,"resolved_occurrences":1,"raw_value_feet":value});
        let c = json!({"schema_version":1,"read_complete":true,"saved_release":2020,
            "layout_release":2020,"exact_legacy_opening_scope":true,"records":{
            "1":{"record_id":1,"class":"FamilyInstance","status":"complete_owner_census",
                "native_master_symbol_id":2,"native_drawn_symbol_id":3,"dimensions":{
                    "Width":absent(-1001301),"Height":absent(-1001300)}},
            "2":{"record_id":2,"class":"FamilySymbol","status":"complete_owner_census",
                "native_symbol_family_id":9,"dimensions":{
                    "Width":measured(-1001301,4.0),"Height":measured(-1001300,5.0)}},
            "3":{"record_id":3,"class":"FamilySymbol","status":"complete_owner_census",
                "native_symbol_family_id":9,"native_symbol_master_id":2,"dimensions":{
                    "Width":measured(-1001301,4.0),"Height":measured(-1001300,5.0)}}}});
        assert_eq!(corroborated_legacy_opening(&c,1,2),Some([4.0,5.0]));
        assert!(corroborated_legacy_opening(&c,1,3).is_none());
        let mut house = c.clone();
        house["saved_release"] = json!(2022);
        house["layout_release"] = json!(2022);
        assert_eq!(corroborated_legacy_opening(&house,1,2),Some([4.0,5.0]));
        assert!(corroborated_2022_opening_perimeter(&house, 1, 2).is_none());
        let mut rect = house.clone();
        rect["records"]["3"]["exact_2022_rectangular_cut_feet"] = json!([[4.0, 5.0], 18.0]);
        assert_eq!(corroborated_2022_opening_perimeter(&rect, 1, 2), Some(18.0));
        assert!(corroborated_2022_opening_perimeter(&rect, 1, 3).is_none());
        for invalid in [json!([[4.0, 5.1],18.2]),json!([[4.0,5.0],17.9]),Value::Null] {
            let mut bad=rect.clone();bad["records"]["3"]["exact_2022_rectangular_cut_feet"]=invalid;
            assert!(corroborated_2022_opening_perimeter(&bad,1,2).is_none());
        }
        let mut old_release=rect.clone();old_release["saved_release"]=json!(2020);old_release["layout_release"]=json!(2020);
        assert!(corroborated_2022_opening_perimeter(&old_release,1,2).is_none());
        let mut incomplete=rect.clone();incomplete["read_complete"]=json!(false);
        assert!(corroborated_2022_opening_perimeter(&incomplete,1,2).is_none());
        let mut window = rect.clone();
        window["saved_release"] = json!(2027); window["layout_release"] = json!(2027);
        window["exact_legacy_opening_scope"] = json!(false);
        window["exact_2027_window_perimeter_scope"] = json!(true);
        window["records"]["3"]["exact_2027_rectangular_cut_feet"] = json!([[4.0,5.0],18.0]);
        assert_eq!(corroborated_2027_window_perimeter(&window,1,2,[4.,5.]),Some(18.));
        assert!(corroborated_2027_window_perimeter(&window,1,2,[4.,5.1]).is_none());
        assert!(corroborated_legacy_opening(&window,1,2).is_none());
        assert!(corroborated_2022_opening_perimeter(&window,1,2).is_none());
        let mut invalid=window.clone();
        invalid["exact_2027_window_perimeter_scope"]=json!(false);
        assert!(corroborated_2027_window_perimeter(&invalid,1,2,[4.,5.]).is_none());
        let mut invalid_cut=window.clone();
        invalid_cut["records"]["3"]["exact_2027_rectangular_cut_feet"]=json!([[4.,5.1],18.2]);
        assert!(corroborated_2027_window_perimeter(&invalid_cut,1,2,[4.,5.]).is_none());
        assert!(corroborated_2027_window_perimeter(&rect,1,2,[4.,5.]).is_none());
        let mut unsupported = house.clone();
        unsupported["saved_release"] = json!(2023);
        unsupported["layout_release"] = json!(2023);
        assert!(corroborated_legacy_opening(&unsupported,1,2).is_none());
        for (field, value) in [("layout_release",json!(2022)),("read_complete",json!(false)),
            ("exact_legacy_opening_scope",json!(false))] {
            let mut bad=c.clone();bad[field]=value;
            assert!(corroborated_legacy_opening(&bad,1,2).is_none());
        }
        for (owner,field,value) in [("1","native_drawn_symbol_id",json!(2)),
            ("3","native_symbol_master_id",json!(4)),("3","native_symbol_family_id",json!(10)),
            ("3","status",json!("duplicate_current_owner"))] {
            let mut bad=c.clone();bad["records"][owner][field]=value;
            assert!(corroborated_legacy_opening(&bad,1,2).is_none());
        }
        for (owner,axis,value) in [
            ("1","Width",measured(-1001301,4.0)),
            ("3","Width",absent(-1001301)),
            ("3","Height",measured(-1001300,5.01)),
            ("2","Width",json!({"parameter_id":-1001301,"status":"duplicate_raw_or_resolved",
                "typed_occurrences":0,"family_slot_occurrences":2,"projected_occurrences":0,
                "resolved_slot_occurrences":2,"raw_occurrences":2,"resolved_occurrences":2,
                "raw_value_feet":null}))] {
            let mut bad=c.clone();bad["records"][owner]["dimensions"][axis]=value;
            assert!(corroborated_legacy_opening(&bad,1,2).is_none());
        }
    }

    // These are synthetic object graph contracts, not asserted RVT layouts.
    fn pointer(token: u32, class: Option<u16>, offset: usize) -> Value {
        json!({"pointer_token": token, "class_tag": class, "offset": offset})
    }
    fn graph(typed: Value, family: Value) -> ObjectGraph {
        let mut fields = serde_json::Map::new();
        fields.insert("m_id".into(), json!(1));
        fields.insert("m_masterSymbolId".into(), json!(2));
        let mut objects = Vec::new();
        let mut edges = Vec::new();
        for (i, (field, class, _)) in SETS.into_iter().enumerate() {
            let offset = i * 10;
            if i == 0 {
                fields.insert(field.into(), pointer(10, Some(11), offset));
                objects.push(json!({"class_tag":11,"class_name":class,"token":10,"start":100,"fields_end":200,
                    "fields":{"m_paramSet":typed}}));
                edges.push(
                    json!({"source_object_index":0,"pointer_offset":offset,"pointer_token":10,
                    "target_object_index":1,"target_class_tag":11}),
                );
            } else {
                fields.insert(field.into(), pointer(0, None, offset));
            }
        }
        if family.is_null() {
            fields.insert("m_pInstParams".into(), pointer(0, None, 40));
        } else {
            fields.insert("m_pInstParams".into(), pointer(12, Some(13), 40));
            objects.push(json!({"class_tag":13,"class_name":"FamilyParams","token":12,"start":200,"fields_end":300,
                "fields":{"m_params":family}}));
            edges.push(
                json!({"source_object_index":0,"pointer_offset":40,"pointer_token":12,
                "target_object_index":2,"target_class_tag":13}),
            );
        }
        objects.insert(
            0,
            json!({"class_tag":9,"class_name":"FamilyInstance","token":0,"start":0,"fields_end":100,
            "fields":fields}),
        );
        serde_json::from_value(json!({"consumed_bytes":300,"objects":objects,"edges":edges}))
            .unwrap()
    }
    fn width(value: f64) -> Value {
        json!({"m_paramId":-1001301,"m_value":value})
    }
    fn slot() -> Value {
        json!({"m_paramId":-1001301,"m_instance":true,"m_reporting":false,"m_value":3.0,"m_int":0,
            "m_str":"","m_elemId":-1,"m_oExpression":pointer(0,None,220)})
    }
    fn report(g: &ObjectGraph) -> Value {
        owner_dimensions(g, &project(g).unwrap(), "FamilyInstance").unwrap()
    }
    #[test]
    fn unique_typed_double_and_true_absence() {
        let g = graph(json!([width(3.0)]), Value::Null);
        let got = report(&g);
        assert_eq!(got["Width"]["status"], "unique_typed_double");
        assert_eq!(got["Width"]["raw_value_feet"], 3.0);
        assert_eq!(got["Height"]["status"], "absent");
    }
    #[test]
    fn duplicate_identical_or_conflicting_refuse() {
        for second in [3.0, 4.0] {
            let g = graph(json!([width(3.0), width(second)]), Value::Null);
            assert_eq!(report(&g)["Width"]["status"], "duplicate_raw_or_resolved");
        }
    }
    #[test]
    fn unresolved_own_slot_prevents_absence_and_inheritance() {
        let g = graph(json!([]), json!([slot()]));
        let got = report(&g);
        assert_eq!(got["Width"]["status"], "unresolved_family_slot");
        assert_eq!(got["Width"]["raw_occurrences"], 1);
    }
    #[test]
    fn resolved_projection_does_not_count_as_second_raw_observation() {
        let g = graph(json!([width(3.0)]), json!([slot()]));
        assert_eq!(report(&g)["Width"]["status"], "duplicate_raw_or_resolved");
    }
    #[test]
    fn duplicate_owner_edges_refused_even_if_metadata_first_edge_selected() {
        let mut g = graph(json!([width(3.0)]), Value::Null);
        g.edges.push(g.edges[0].clone());
        assert!(owner_dimensions(&g, &project(&g).unwrap(), "FamilyInstance").is_err());
    }
    #[test]
    fn zero_or_negative_value_not_valid_length() {
        for n in [0.0, -1.0] {
            let g = graph(json!([width(n)]), Value::Null);
            assert_eq!(report(&g)["Width"]["status"], "invalid_dimension");
        }
    }
    #[test]
    fn incorrect_target_token_refused() {
        let mut g = graph(json!([width(3.0)]), Value::Null);
        g.objects[1].token = 9;
        assert!(owner_dimensions(&g, &project(&g).unwrap(), "FamilyInstance").is_err());
    }
    #[test]
    fn missing_edge_refused() {
        let mut g = graph(json!([width(3.0)]), Value::Null);
        g.edges.clear();
        assert!(direct_target(&g, SETS[0].0, SETS[0].1).is_err());
    }

    fn dim_state(id: i64, value: Option<f64>) -> Value {
        let n = usize::from(value.is_some());
        json!({"parameter_id": id, "status": if n == 1 {"unique_typed_double"} else {"absent"},
            "raw_value_feet": value, "typed_occurrences":n, "family_slot_occurrences":0,
            "projected_occurrences":0,"resolved_slot_occurrences":0,
            "raw_occurrences":n,"resolved_occurrences":n})
    }
    fn alias_census() -> Value {
        let absent = json!({"Width":dim_state(-1001301,None),"Height":dim_state(-1001300,None)});
        let dims =
            json!({"Width":dim_state(-1001301,Some(3.0)),"Height":dim_state(-1001300,Some(7.0))});
        json!({"schema_version":1,"saved_release":2024,"layout_release":2023,"read_complete":true,
        "records":{
          "1":{"record_id":1,"class":"FamilyInstance","status":"complete_owner_census","native_master_symbol_id":2,
              "native_drawn_symbol_id":3,"dimensions":absent},
          "2":{"record_id":2,"class":"FamilySymbol","status":"complete_owner_census","native_symbol_family_id":9,
              "dimensions":dims},
          "3":{"record_id":3,"class":"FamilySymbol","status":"complete_owner_census","native_symbol_master_id":2,
              "native_symbol_family_id":9,"dimensions":dims}
        }})
    }
    #[test]
    fn mixed_release_master_and_drawn_exact_agreement() {
        let c = alias_census();
        assert_eq!(corroborated_alias_dimensions(&c, 1, 3), Some([3., 7.]));
    }
    #[test]
    fn variant_size_disagreement_refused_even_for_valid_source() {
        let mut c = alias_census();
        c["records"]["3"]["dimensions"]["Width"]["raw_value_feet"] = json!(3.00000001);
        assert_eq!(corroborated_alias_dimensions(&c, 1, 3), None);
    }
    #[test]
    fn alias_requires_drawn_model_type_backref_and_family() {
        let c = alias_census();
        assert_eq!(corroborated_alias_dimensions(&c, 1, 4), None);
        let mut d = c.clone();
        d["records"]["3"]["native_symbol_master_id"] = json!(4);
        assert_eq!(corroborated_alias_dimensions(&d, 1, 3), None);
        let mut d = c;
        d["records"]["3"]["native_symbol_family_id"] = json!(10);
        assert_eq!(corroborated_alias_dimensions(&d, 1, 3), None);
    }
    #[test]
    fn alias_requires_zero_own_observation_for_both_dimensions() {
        for key in ["Width", "Height"] {
            let mut c = alias_census();
            c["records"]["1"]["dimensions"][key]["family_slot_occurrences"] = json!(1);
            c["records"]["1"]["dimensions"][key]["raw_occurrences"] = json!(1);
            assert_eq!(corroborated_alias_dimensions(&c, 1, 3), None);
        }
    }
    #[test]
    fn alias_requires_complete_read_and_exact_mixed_release() {
        let c = alias_census();
        for (key, value) in [
            ("read_complete", json!(false)),
            ("saved_release", json!(2023)),
            ("layout_release", json!(2024)),
        ] {
            let mut d = c.clone();
            d[key] = value;
            assert_eq!(corroborated_alias_dimensions(&d, 1, 3), None);
        }
    }
    #[test]
    fn invalid_source_or_duplicate_refused() {
        let mut c = alias_census();
        c["records"]["2"]["dimensions"]["Width"]["raw_occurrences"] = json!(2);
        assert_eq!(corroborated_alias_dimensions(&c, 1, 3), None);
        let mut c = alias_census();
        c["records"]["3"]["dimensions"]["Height"]["raw_value_feet"] = json!(0.0);
        assert_eq!(corroborated_alias_dimensions(&c, 1, 3), None);
    }
}


#[cfg(test)]
mod m21_perimeter_tests {
    use super::*;

    #[test]
    fn m21_rectangle_requires_four_ordered_distinct_axis_aligned_raw_edges() {
        let ring = [[0.,0.,0.],[4.,0.,0.],[4.,0.,5.],[0.,0.,5.]];
        let edges = |r: [[f64;3];4]| std::array::from_fn(|i| [r[i],r[(i+1)%4]]);
        let e = edges(ring);
        assert_eq!(rectangular_cut_ends(e), Some(([4.,5.],18.)));
        let mut off_axis = ring;
        off_axis[2][0] -= 0.01;
        assert!(rectangular_cut_ends(edges(off_axis)).is_none());
        let mut non_planar = ring;
        non_planar[2][1] = 0.01;
        assert!(rectangular_cut_ends(edges(non_planar)).is_none());
        let mut repeated = ring;
        repeated[2] = repeated[0];
        assert!(rectangular_cut_ends(edges(repeated)).is_none());
        let mut bow = ring;
        bow.swap(1,2);
        assert!(rectangular_cut_ends(edges(bow)).is_none());
        let mut disconnected = e;
        disconnected[0][1][0] -= 0.01;
        assert!(rectangular_cut_ends(disconnected).is_none());
        let mut nan = e;
        nan[1][0][0] = f64::NAN;
        assert!(rectangular_cut_ends(nan).is_none());
    }
}

