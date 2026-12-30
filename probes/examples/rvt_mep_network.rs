//! Read-only native MEP network report. No IFC conversion, geometric proximity,
//! inferred connector ordering, or quantity promotion. See bimcollect/RVT-MEP-NETWORK.md.
use anyhow::{Context, Result, bail, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs};
use rvt::research::native_parameters::{GraphEdge, ObjectGraph};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::io::{BufReader, BufWriter, Read, Write};
use std::path::Path;

type Key = (u64, u32);
const SYSTEMS: [&str; 3] = ["RbsHvacSystem", "RbsPipingSystem", "RbsElectricalSystem"];
const TYPES: [&str; 2] = ["RbsHvacSystemType", "RbsPipingSystemType"];
const CLASSES: [&str; 17] = [
    "FamilyInstance",
    "RbsDuctCurve",
    "RbsPipeCurve",
    "RbsFlexDuctCurve",
    "RbsFlexPipeCurve",
    "RbsConduitCurve",
    "CableTray",
    "Duct",
    "Pipe",
    "FlexDuct",
    "FlexPipe",
    "Conduit",
    "RbsHvacSystem",
    "RbsPipingSystem",
    "RbsElectricalSystem",
    "RbsHvacSystemType",
    "RbsPipingSystemType",
];
const MANAGERS: [&str; 3] = [
    "FamilyInstanceConnectorManager",
    "RbsCurveConnectorManager",
    "RbsSystemConnectorManager",
];
fn nonphysical_owner_class(class: &str) -> bool {
    SYSTEMS.contains(&class) || TYPES.contains(&class)
}
const MAX_RECORDS: usize = 200_000;
const MAX_PORTS: usize = 500_000;
const MAX_REFS: usize = 2_000_000;

fn id(value: Option<&Fv>, layout: u32) -> Option<i64> {
    let inner = value?.get("m_id")?;
    let (want, other) = if layout >= 2024 {
        ("m_id64", "m_id")
    } else {
        ("m_id", "m_id64")
    };
    if inner.get(other).is_some() {
        return None;
    }
    inner.get(want)?.as_i64()
}
fn root_id(value: Option<&Fv>, layout: u32) -> Option<i64> {
    let value = value?;
    if let Some(n) = value.as_i64() {
        return Some(n);
    }
    let keys = if layout >= 2024 {
        ["m_id64", "m_id"]
    } else {
        ["m_id", "m_id64"]
    };
    if value.get(keys[0]).is_some() && value.get(keys[1]).is_some() {
        return None;
    }
    if let Some(n) = value.get(keys[0]).and_then(Fv::as_i64) {
        return Some(n);
    }
    id(Some(value), layout)
}
fn index(value: Option<&Fv>) -> Option<u32> {
    value?.as_u64().and_then(|v| u32::try_from(v).ok())
}
fn positive_id(value: Option<i64>) -> Option<u64> {
    u64::try_from(value?).ok().filter(|v| *v != 0)
}
fn key_json(k: Key) -> Value {
    json!({"element_id": k.0.to_string(), "connector_index": k.1})
}
fn hash_file(path: &Path) -> Result<String> {
    let mut file = BufReader::new(std::fs::File::open(path)?);
    let mut hasher = Sha256::new();
    let mut buffer = [0u8; 64 * 1024];
    loop {
        let n = file.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        hasher.update(&buffer[..n]);
    }
    Ok(hasher
        .finalize()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect())
}

#[derive(Debug, Clone)]
struct RefObs {
    ordinal: usize,
    kind: Option<u64>,
    target_id: Option<i64>,
    target_index: Option<u32>,
}
impl RefObs {
    fn target(&self) -> Option<Key> {
        Some((positive_id(self.target_id)?, self.target_index?))
    }
    fn json(&self) -> Value {
        json!({"source_field":"Connector.m_arrRefs", "ordinal":self.ordinal,
            "native_connection_type":self.kind,"target_element_id_raw":self.target_id.map(|v|v.to_string()),
            "target_connector_index":self.target_index})
    }
}
#[derive(Debug, Clone)]
struct Calculation {
    object: usize,
    class: String,
    field_token: u64,
    field_offset: Option<u64>,
    target_system: Option<i64>,
    classification: Option<i64>,
    direction: Option<i64>,
    native_flow: Option<f64>,
}
impl Calculation {
    fn json(&self) -> Value {
        json!({"source_object_index":self.object,"source_class":self.class,
          "link_field":"m_pConnector","connector_token":self.field_token,
          "pointer_offset":self.field_offset,"native_system_id_raw":self.target_system.map(|v|v.to_string()),
          "native_system_type":self.classification,"native_calculated_direction":self.direction,
          "native_flow_raw":self.native_flow,"flow_units":"native_uninterpreted"})
    }
}
#[derive(Debug, Clone)]
struct Port {
    source: Value,
    refs: Vec<RefObs>,
    refs_read: bool,
    calc: Option<Calculation>,
    calculation_status: &'static str,
    /// Exact owner record is itself an electrical circuit, rather than a physical component.
    system_owner: bool,
}
impl Port {
    fn json(&self, key: Key) -> Value {
        json!({"endpoint":key_json(key), "source":self.source,
          "references_read":self.refs_read,"native_references":self.refs.iter().map(RefObs::json).collect::<Vec<_>>(),
          "calculation_status":self.calculation_status,"calculation":self.calc.as_ref().map(Calculation::json)})
    }
}
#[derive(Debug)]
struct Owner {
    class: String,
    source: Value,
    ports: BTreeMap<u32, Port>,
    rejected_ports: Vec<Value>,
    system: Option<Value>,
    system_type: Option<Value>,
}
#[derive(Default)]
struct Census {
    owners: BTreeMap<u64, Owner>,
    rejected_records: BTreeMap<u64, Value>,
    /// Permanent quarantine, even if later duplicate records agree.
    seen_records: BTreeSet<u64>,
    omitted_no_connectors: usize,
    records: usize,
    ports: usize,
    refs: usize,
}

fn reachable(graph: &ObjectGraph, start: usize) -> BTreeSet<usize> {
    let mut edges: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
    for e in &graph.edges {
        if e.source_object_index < graph.objects.len()
            && e.target_object_index < graph.objects.len()
        {
            edges
                .entry(e.source_object_index)
                .or_default()
                .push(e.target_object_index);
        }
    }
    let mut out = BTreeSet::new();
    let mut queue = VecDeque::from([start]);
    while let Some(x) = queue.pop_front() {
        if out.insert(x) {
            if let Some(next) = edges.get(&x) {
                queue.extend(next.iter().copied());
            }
        }
    }
    out
}
/// Index the exact local evidence once per record. Do not repeatedly scan
/// every graph edge and calculation for each connector on a dense owner.
struct LocalWitnesses<'a> {
    manager_edges: BTreeMap<usize, Vec<&'a GraphEdge>>,
    token_counts: BTreeMap<u32, usize>,
    calculation_indices: BTreeMap<u32, Vec<usize>>,
}
fn local_witnesses<'a>(graph: &'a ObjectGraph, reached: &BTreeSet<usize>) -> LocalWitnesses<'a> {
    let mut w = LocalWitnesses {
        manager_edges: BTreeMap::new(),
        token_counts: BTreeMap::new(),
        calculation_indices: BTreeMap::new(),
    };
    for edge in &graph.edges {
        if reached.contains(&edge.source_object_index)
            && graph
                .objects
                .get(edge.source_object_index)
                .is_some_and(|o| MANAGERS.contains(&o.class_name.as_str()))
            && graph
                .objects
                .get(edge.target_object_index)
                .is_some_and(|o| {
                    o.class_name == "Connector"
                        && o.class_tag == edge.target_class_tag
                        && o.token == edge.pointer_token
                })
        {
            w.manager_edges
                .entry(edge.target_object_index)
                .or_default()
                .push(edge);
        }
    }
    for (i, o) in graph.objects.iter().enumerate() {
        *w.token_counts.entry(o.token).or_default() += 1;
        if reached.contains(&i)
            && (o.class_name.starts_with("MEPFamilyConnectorCalculation")
                || o.class_name == "SegmentConnectorCalculation")
        {
            if let Some(token) = o
                .fields
                .get("m_pConnector")
                .and_then(|f| f.get("pointer_token"))
                .and_then(Fv::as_u64)
                .and_then(|v| u32::try_from(v).ok())
            {
                w.calculation_indices.entry(token).or_default().push(i);
            }
        }
    }
    w
}
fn refs_of(fields: &Fv, layout: u32) -> (bool, Vec<RefObs>) {
    let Some(refs) = fields.get("m_arrRefs").and_then(Fv::as_array) else {
        return (false, Vec::new());
    };
    (
        true,
        refs.iter()
            .enumerate()
            .map(|(ordinal, r)| RefObs {
                ordinal,
                kind: r.get("m_connType").and_then(Fv::as_u64),
                target_id: id(r.get("m_id"), layout),
                target_index: index(r.get("m_nIndex")),
            })
            .collect(),
    )
}
fn calculations(
    graph: &ObjectGraph,
    w: &LocalWitnesses<'_>,
    layout: u32,
    port: usize,
) -> (Option<Calculation>, &'static str) {
    let token = graph.objects[port].token;
    // A named external back-reference must identify exactly this object in
    // the same bounded graph; no guessed offset or position fallback.
    if token == 0 || token == u32::MAX || w.token_counts.get(&token) != Some(&1) {
        return (None, "connector_token_not_unique");
    }
    let rows = w
        .calculation_indices
        .get(&token)
        .map(Vec::as_slice)
        .unwrap_or(&[]);
    let [object] = rows else {
        return (
            None,
            if rows.is_empty() {
                "no_exact_calculation"
            } else {
                "duplicate_calculation_refs"
            },
        );
    };
    let row = &graph.objects[*object];
    let field = row.fields.get("m_pConnector").expect("filtered pointer");
    let calc = Calculation {
        object: *object,
        class: row.class_name.clone(),
        field_token: u64::from(token),
        field_offset: field.get("offset").and_then(Fv::as_u64),
        target_system: id(row.fields.get("m_idSystem"), layout),
        classification: row.fields.get("m_eSystemType").and_then(Fv::as_i64),
        direction: row.fields.get("m_eDirection").and_then(Fv::as_i64),
        native_flow: row
            .fields
            .get("m_dFlow")
            .and_then(Fv::as_f64)
            .filter(|f| f.is_finite()),
    };
    (Some(calc), "exact_unique_connector_token")
}
fn record_source(record: &Record, routed: Option<u32>, actual: Option<u32>) -> Value {
    json!({"channel":record.channel,"source_class":record.class_name,
      "unique_id":record.identity.unique_id,"element_id":record.identity.element_id.to_string(),
      "stored_revision":record.identity.stored_revision,"creation_episode":record.identity.creation_episode,"indexed_routed_partition":routed,"actual_source_partition":actual,
      "source_stream":record.source.stream,"source_group":record.source.group,"group_record_offset":record.source.group_record_offset,
      "body_sha256":record.source.body_sha256,"body_bytes":record.source.body_bytes,
      "native_record_status":record.status})
}
fn admit_record(
    census: &mut Census,
    record: Record,
    layout: u32,
    routed: Option<u32>,
) -> Result<()> {
    census.records += 1;
    ensure!(
        census.records <= MAX_RECORDS,
        "selected record limit exceeded; no complete network claimed"
    );
    let owner_id = record.identity.element_id;
    let actual = record
        .source
        .stream
        .strip_prefix("Partitions/")
        .and_then(|s| s.parse::<u32>().ok());
    let src = record_source(&record, routed, actual);
    if !census.seen_records.insert(owner_id) {
        if let Some(prior) = census.owners.remove(&owner_id) {
            census.rejected_records.insert(owner_id,json!({"reason":"duplicate_current_owner","first_source":prior.source,"other_source":src}));
        } else {
            census.rejected_records.insert(
                owner_id,
                json!({"reason":"duplicate_current_owner","other_source":src}),
            );
        }
        return Ok(());
    }
    if routed.is_none() || actual != routed {
        census.rejected_records.insert(
            owner_id,
            json!({"reason":"owner_outside_exact_indexed_route","source":src}),
        );
        return Ok(());
    }
    let (Some(class), Some(graph)) = (record.class_name.as_deref(), record.graph.as_ref()) else {
        census.rejected_records.insert(
            owner_id,
            json!({"reason":"missing_complete_graph","source":src,"diagnostic":record.diagnostic}),
        );
        return Ok(());
    };
    if owner_id == 0
        || record.channel != 102
        || record.status != "complete_bounded_graph"
        || record.diagnostic.is_some()
        || !CLASSES.contains(&class)
        || graph
            .objects
            .first()
            .is_none_or(|root| root.class_name != class)
        || record.source.body_sha256.len() != 64
        || record.identity.unique_id.is_empty()
    {
        census.rejected_records.insert(
            owner_id,
            json!({"reason":"inexact_owner_record","source":src}),
        );
        return Ok(());
    }
    let root = &graph.objects[0];
    // Full current-record decoder checks owner root identity; check the exact
    // saved ElementId again instead of trusting a nested object's ID.
    if positive_id(root_id(root.fields.get("m_id"), layout)) != Some(owner_id) {
        census.rejected_records.insert(
            owner_id,
            json!({"reason":"owner_id_disagrees","source":src}),
        );
        return Ok(());
    }
    let reached = reachable(graph, 0);
    let witnesses = local_witnesses(graph, &reached);
    let system_owner = nonphysical_owner_class(class);
    let system=SYSTEMS.contains(&class).then(||json!({
        "name_native":root.fields.get(if class=="RbsElectricalSystem"{"m_number"}else{"m_strName"}).and_then(Fv::as_str),
        "native_type_element_id_raw":id(root.fields.get("m_typeId"),layout).map(|v|v.to_string()),
        "native_system_type":root.fields.get("m_systemType").and_then(Fv::as_i64)}));
    let system_type = TYPES.contains(&class).then(|| {
        let names = graph
            .objects
            .iter()
            .enumerate()
            .filter(|(i, o)| reached.contains(i) && o.class_name == "SymbolInfo")
            .filter_map(|(_, o)| o.fields.get("m_name").and_then(Fv::as_str))
            .collect::<Vec<_>>();
        json!({"native_name":if names.len()==1{names.first().copied()}else{None},
         "native_basic_system_type":root.fields.get("m_basicSystemType").and_then(Fv::as_i64),
         "name_observations":names.len()})
    });
    let mut ports = BTreeMap::new();
    let mut rejected = Vec::new();
    let mut duplicate = BTreeSet::new();
    for (i, o) in graph
        .objects
        .iter()
        .enumerate()
        .filter(|(_, o)| o.class_name == "Connector")
    {
        census.ports += 1;
        ensure!(
            census.ports <= MAX_PORTS,
            "native connector budget exceeded"
        );
        let ix = index(o.fields.get("m_nIndex"));
        let (read, refs) = refs_of(&o.fields, layout);
        census.refs += refs.len();
        ensure!(census.refs <= MAX_REFS, "native reference budget exceeded");
        let exact = witnesses
            .manager_edges
            .get(&i)
            .and_then(|rows| match rows.as_slice() {
                [edge] => Some(*edge),
                _ => None,
            });
        let evidence = json!({"object_index":i,"object_token":o.token,"object_start":o.start,"object_fields_end":o.fields_end,
            "manager_edge":exact.map(|e|json!({"source_object_index":e.source_object_index,"source_class":graph.objects[e.source_object_index].class_name,
                "pointer_offset":e.pointer_offset,"pointer_token":e.pointer_token,"target_class_tag":e.target_class_tag})),
            "m_nIndex":ix,"native_mode":o.fields.get("m_mode").and_then(Fv::as_i64)});
        let Some(ix) = ix.filter(|_| exact.is_some() && reached.contains(&i)) else {
            rejected.push(json!({"reason":"unproven_connector_owner_or_index","source":evidence,"raw_reference_count":refs.len()}));
            continue;
        };
        if duplicate.contains(&ix) || ports.contains_key(&ix) {
            duplicate.insert(ix);
            ports.remove(&ix);
            rejected.push(json!({"reason":"duplicate_connector_index","source":evidence}));
            continue;
        }
        let (calc, calculation_status) = calculations(graph, &witnesses, layout, i);
        ports.insert(
            ix,
            Port {
                source: evidence,
                refs,
                refs_read: read,
                calc,
                calculation_status,
                system_owner,
            },
        );
    }
    if ports.is_empty()
        && rejected.is_empty()
        && system.is_none()
        && system_type.is_none()
        && class == "FamilyInstance"
    {
        census.omitted_no_connectors += 1;
        return Ok(());
    }
    census.owners.insert(
        owner_id,
        Owner {
            class: class.to_owned(),
            source: src,
            ports,
            rejected_ports: rejected,
            system,
            system_type,
        },
    );
    Ok(())
}

fn physical_refs(
    ports: &BTreeMap<Key, &Port>,
) -> (Vec<Value>, Vec<Value>, Vec<Value>, Vec<Vec<String>>) {
    let mut observed: BTreeMap<(Key, Key), Vec<usize>> = BTreeMap::new();
    let mut unresolved = Vec::new();
    for (&from, p) in ports {
        if p.system_owner {
            continue;
        }
        if !p.refs_read {
            unresolved
                .push(json!({"from":key_json(from),"reason":"connector_reference_array_unread"}));
        }
        for r in &p.refs {
            if r.kind != Some(1) {
                continue;
            }
            let Some(to) = r.target() else {
                unresolved.push(json!({"from":key_json(from),"reason":"invalid_native_reference_target","native_reference":r.json()}));
                continue;
            };
            if from.0 == to.0 {
                unresolved.push(json!({"from":key_json(from),"reason":"self_owner_reference","native_reference":r.json()}));
                continue;
            }
            if !ports.get(&to).is_some_and(|p| !p.system_owner) {
                unresolved.push(json!({"from":key_json(from),"target":key_json(to),"reason":"target_connector_not_exactly_resolved","native_reference":r.json()}));
                continue;
            }
            observed.entry((from, to)).or_default().push(r.ordinal);
        }
    }
    let pairs: BTreeSet<_> = observed
        .keys()
        .map(|&(a, b)| if a < b { (a, b) } else { (b, a) })
        .collect();
    let (mut reciprocal, mut one_sided) = (Vec::new(), Vec::new());
    let mut adjacent: BTreeMap<u64, BTreeSet<u64>> = BTreeMap::new();
    for (a, b) in pairs {
        let ab = observed.get(&(a, b)).map(Vec::as_slice).unwrap_or(&[]);
        let ba = observed.get(&(b, a)).map(Vec::as_slice).unwrap_or(&[]);
        let v = json!({"endpoints":[key_json(a),key_json(b)],"native_connection_type":1,
          "a_to_b_reference_ordinals":ab,"b_to_a_reference_ordinals":ba});
        if ab.len() == 1 && ba.len() == 1 {
            reciprocal.push(v);
            adjacent.entry(a.0).or_default().insert(b.0);
            adjacent.entry(b.0).or_default().insert(a.0);
        } else if ab.len() > 1 || ba.len() > 1 {
            unresolved.push(json!({"reason":"duplicate_native_reference","observations":v}));
        } else {
            one_sided.push(v);
        }
    }
    // This is a projection to element adjacency, not proof of internal fluid
    // continuity across different connectors of a single piece of equipment.
    let mut seen = BTreeSet::new();
    let mut components = Vec::new();
    for &start in adjacent.keys() {
        if seen.contains(&start) {
            continue;
        }
        let mut component = BTreeSet::new();
        let mut q = VecDeque::from([start]);
        while let Some(n) = q.pop_front() {
            if seen.insert(n) {
                component.insert(n);
                if let Some(near) = adjacent.get(&n) {
                    q.extend(near.iter().copied());
                }
            }
        }
        components.push(component.into_iter().map(|id| id.to_string()).collect());
    }
    (reciprocal, one_sided, unresolved, components)
}
fn memberships(
    census: &Census,
    ports: &BTreeMap<Key, &Port>,
) -> (Vec<Value>, Vec<Value>, Vec<Value>) {
    let mut exact = Vec::new();
    let mut unresolved = Vec::new();
    let mut circuits = Vec::new();
    for (&key, p) in ports {
        if p.system_owner {
            if census
                .owners
                .get(&key.0)
                .is_some_and(|o| o.class == "RbsElectricalSystem")
            {
                for r in &p.refs {
                    // Preserve only native circuit-to-element observations;
                    // do not interpret the circuit connector as a physical join.
                    let target = positive_id(r.target_id);
                    let target_owner = target.and_then(|id| census.owners.get(&id));
                    let target_exact = r
                        .target()
                        .is_some_and(|t| ports.get(&t).is_some_and(|port| !port.system_owner));
                    circuits.push(json!({"system_connector":key_json(key),"native_reference":r.json(),
                        "target_owner_exact":target_owner.is_some_and(|o|!SYSTEMS.contains(&o.class.as_str())&&!TYPES.contains(&o.class.as_str())),
                        "target_connector_exact":target_exact,"membership_semantics":"raw_circuit_reference_observation"}));
                }
            }
            continue;
        }
        let native_type4: Vec<_> = p
            .refs
            .iter()
            .filter(|r| {
                r.kind == Some(4)
                    && !positive_id(r.target_id).is_some_and(|id| is_circuit_owner(census, id))
            })
            .collect();
        let target = p
            .calc
            .as_ref()
            .and_then(|c| positive_id(c.target_system))
            .filter(|&id| !is_circuit_owner(census, id));
        if target.is_none() && native_type4.is_empty() {
            continue;
        }
        let evidence = json!({"endpoint":key_json(key),"native_system_id":target.map(|v|v.to_string()),
          "calculation":p.calc.as_ref().map(Calculation::json),
          "type4_reference_observations":native_type4.iter().map(|r|r.json()).collect::<Vec<_>>()});
        if !p.refs_read || p.refs.iter().any(|r| r.kind.is_none()) {
            unresolved.push(
                json!({"reason":"connector_reference_array_incomplete","observation":evidence}),
            );
            continue;
        }
        let Some(system) = target else {
            unresolved
                .push(json!({"reason":"no_unique_calculation_system_id","observation":evidence}));
            continue;
        };
        // A calculation's m_idSystem is an exact stored reference (RE-538).
        // Requiring an actual current HVAC/piping system record prevents a
        // historical or dangling id from turning into a system assignment.
        if !census.owners.get(&system).is_some_and(|o| {
            matches!(o.class.as_str(), "RbsHvacSystem" | "RbsPipingSystem") && o.system.is_some()
        }) {
            unresolved.push(
                json!({"reason":"target_flow_system_not_exactly_resolved","observation":evidence}),
            );
            continue;
        }
        let actual_class = &census.owners[&system].class;
        let calc_class = p
            .calc
            .as_ref()
            .map(|c| c.class.as_str())
            .unwrap_or_default();
        if (calc_class.ends_with("Hvac") && actual_class != "RbsHvacSystem")
            || (calc_class.ends_with("Piping") && actual_class != "RbsPipingSystem")
        {
            unresolved.push(
                json!({"reason":"calculation_domain_disagrees_with_system","observation":evidence}),
            );
            continue;
        }
        if native_type4
            .iter()
            .any(|r| positive_id(r.target_id) != Some(system))
        {
            unresolved
                .push(json!({"reason":"type4_system_reference_disagrees","observation":evidence}));
            continue;
        }
        exact.push(evidence);
    }
    (exact, unresolved, circuits)
}
fn is_circuit_owner(census: &Census, id: u64) -> bool {
    census
        .owners
        .get(&id)
        .is_some_and(|o| o.class == "RbsElectricalSystem" && o.system.is_some())
}
/// Circuit membership is not a physical join. Require a unique circuit's
/// type-1 or type-4 outgoing serialized reference and a unique reciprocal
/// member's type-4 serialized reference to that exact circuit connector.
fn circuit_memberships(census: &Census, ports: &BTreeMap<Key, &Port>) -> (Vec<Value>, Vec<Value>) {
    let mut outgoing: BTreeMap<(Key, Key), Vec<&RefObs>> = BTreeMap::new();
    let mut incoming: BTreeMap<(Key, Key), Vec<&RefObs>> = BTreeMap::new();
    let mut unresolved = Vec::new();
    for (&key, p) in ports {
        if is_circuit_owner(census, key.0) {
            for r in &p.refs {
                if !matches!(r.kind, Some(1 | 4)) {
                    continue;
                }
                let Some(to) = r
                    .target()
                    .filter(|t| t.0 != key.0 && ports.get(t).is_some_and(|p| !p.system_owner))
                else {
                    unresolved.push(json!({"reason":"circuit_member_connector_not_exactly_resolved","system_connector":key_json(key),"native_reference":r.json()}));
                    continue;
                };
                outgoing.entry((key, to)).or_default().push(r);
            }
        } else if !p.system_owner {
            for r in &p.refs {
                if r.kind != Some(4)
                    || !positive_id(r.target_id).is_some_and(|id| is_circuit_owner(census, id))
                {
                    continue;
                }
                let Some(system) = r
                    .target()
                    .filter(|s| s.0 != key.0 && ports.get(s).is_some_and(|p| p.system_owner))
                else {
                    unresolved.push(json!({"reason":"circuit_connector_not_exactly_resolved","member_connector":key_json(key),"native_reference":r.json()}));
                    continue;
                };
                incoming.entry((system, key)).or_default().push(r);
            }
        }
    }
    let pairs = outgoing
        .keys()
        .chain(incoming.keys())
        .copied()
        .collect::<BTreeSet<_>>();
    let mut exact = Vec::new();
    for (sys, member) in pairs {
        let a = outgoing
            .get(&(sys, member))
            .map(Vec::as_slice)
            .unwrap_or(&[]);
        let b = incoming
            .get(&(sys, member))
            .map(Vec::as_slice)
            .unwrap_or(&[]);
        let read = ports[&sys].refs_read
            && ports[&member].refs_read
            && ports[&sys].refs.iter().all(|r| r.kind.is_some())
            && ports[&member].refs.iter().all(|r| r.kind.is_some());
        if let ([r], [back]) = (a, b)
            && read
        {
            exact.push(json!({"system_connector":key_json(sys),"member_connector":key_json(member),"system_native_reference":r.json(),"member_native_reference":back.json(),"membership_semantics":"exact_reciprocal_native_circuit_membership_not_physical_join"}));
        } else {
            unresolved.push(json!({"reason":"unproven_or_duplicate_reciprocal_circuit_reference","system_connector":key_json(sys),"member_connector":key_json(member),"system_native_references":a.iter().map(|r|r.json()).collect::<Vec<_>>(),"member_native_references":b.iter().map(|r|r.json()).collect::<Vec<_>>() }));
        }
    }
    (exact, unresolved)
}
fn run(path: &Path, out: &Path) -> Result<()> {
    ensure!(
        path.extension()
            .is_some_and(|s| s.to_string_lossy().eq_ignore_ascii_case("rvt")),
        "expected an RVT document"
    );
    ensure!(!out.exists(), "output must be a new JSON file");
    ensure!(
        out.extension()
            .is_some_and(|s| s.to_string_lossy().eq_ignore_ascii_case("json")),
        "output must be a .json file"
    );
    let sha = hash_file(path)?;
    let mut rf = RevitFile::open(path)?;
    let release = rf.basic_file_info()?.version;
    let layout = rf.layout_release()?;
    ensure!(
        release == layout && (2023..=2027).contains(&release),
        "only matching saved/layout releases 2023–2027 are enabled for this report"
    );
    use rvt::research::{native_document, native_index, schema_registry};
    let registry =
        schema_registry::parse(&native_document::read_single(&mut rf, "Formats/Latest")?)?;
    let increments = native_index::storage_increments(
        &native_document::read_single(&mut rf, "Global/DocumentIncrementTable")?,
        &registry,
    )?;
    let present = rf
        .stream_names()
        .iter()
        .filter_map(|n| n.strip_prefix("Partitions/")?.parse::<u32>().ok())
        .collect::<BTreeSet<_>>();
    let mut census = Census::default();
    let options = Options {
        selected_classes: CLASSES.map(String::from).into(),
        releases: 2023..=2027,
        record_extras: true,
        index_records: false,
        ..Options::default()
    };
    let summary = extract_graphs(&mut rf, &options, |record| {
        let routed =
            native_index::route_episode(record.identity.stored_revision, &increments, &present)
                .ok();
        admit_record(&mut census, record, layout, routed)
    })?;
    // Validate the input did not change while the native record reader ran.
    ensure!(
        hash_file(path)? == sha,
        "RVT changed during report extraction"
    );
    let ports: BTreeMap<Key, &Port> = census
        .owners
        .iter()
        .flat_map(|(&id, o)| o.ports.iter().map(move |(&ix, p)| ((id, ix), p)))
        .collect();
    let (reciprocal, one_sided, unresolved, components) = physical_refs(&ports);
    let (membership, unresolved_membership, circuits) = memberships(&census, &ports);
    let (circuit_membership, unresolved_circuit) = circuit_memberships(&census, &ports);
    let rows:Vec<Value>=census.owners.iter().map(|(&id,o)|json!({"source":o.source,"native_class":o.class,
          "ports":o.ports.iter().map(|(&ix,p)|p.json((id,ix))).collect::<Vec<_>>(),
          "rejected_connectors":o.rejected_ports,"native_system":o.system,"native_system_type":o.system_type})).collect();
    let rejected_ports: usize = census.owners.values().map(|o| o.rejected_ports.len()).sum();
    let unread_refs = ports.values().filter(|p| !p.refs_read).count();
    let malformed_refs = ports
        .values()
        .flat_map(|p| &p.refs)
        .filter(|r| r.kind.is_none() || (r.kind == Some(1) && r.target().is_none()))
        .count();
    let coverage = summary.unread_partitions.is_empty()
        && summary.routed_to_unread_partitions.is_empty()
        && summary.current_records_outside_route == 0
        && summary.unsupported_graph_records == 0
        && census.rejected_records.is_empty()
        && rejected_ports == 0
        && unread_refs == 0
        && malformed_refs == 0
        && summary.selected_ids_without_records.is_empty()
        && summary.requested_ids_absent_from_index.is_empty()
        && rf.unread_streams().is_empty();
    let report = json!({"schema_version":1,"source_sha256":sha,"saved_release":release,"layout_release":layout,
      "semantics":{"source_only":true,"geometry_proximity_used":false,"connector_indices":"native Connector.m_nIndex only",
        "certified_connections":"two unique reciprocal serialized Connector.m_arrRefs type-1 observations within exact current owners",
        "one_sided_connections":"not certified; exact reference and target but missing reciprocal witness",
        "flow_memberships":"unique local calculation token names exact current HVAC/piping system; contradictory type-4 references withheld",
        "electrical_circuit_references":"raw native observations; exact circuit membership requires reciprocal circuit type1/4 and member type4 source refs",
        "electrical_circuit_memberships":"not a physical join; no inferred circuit routing",
        "network_complete_claim":false,"component_projection":"element adjacency only; not internal fluid continuity",
        "units":"raw connector calculation values; no engineering evaluation or standard IFC quantities"},
      "coverage":{"selected_classes":CLASSES,"native_classes":summary.classes,"complete_selected_read":coverage,
        "emitted_records":summary.emitted_records,"complete_graph_records":summary.complete_graph_records,
        "unsupported_graph_records":summary.unsupported_graph_records,"current_records_outside_route":summary.current_records_outside_route,
        "unread_partitions":summary.unread_partitions,"routed_to_unread_partitions":summary.routed_to_unread_partitions.iter().map(u64::to_string).collect::<Vec<_>>(),
        "unread_stream_count":rf.unread_streams().len(),"complete_family_instances_without_connectors_omitted":census.omitted_no_connectors,
        "rejected_records":census.rejected_records.len(),"rejected_connectors":rejected_ports,"unread_reference_arrays":unread_refs,"malformed_reference_observations":malformed_refs},
      "counts":{"accepted_owner_records":census.owners.len(),"connectors":ports.len(),"serialized_reference_observations":census.refs,
        "reciprocal_connections":reciprocal.len(),"one_sided_connections":one_sided.len(),"unresolved_connection_observations":unresolved.len(),
        "exact_flow_memberships":membership.len(),"unresolved_memberships":unresolved_membership.len(),"electrical_circuit_reference_observations":circuits.len(),"exact_circuit_memberships":circuit_membership.len(),"unresolved_circuit_membership_observations":unresolved_circuit.len(),
        "element_adjacency_components":components.len(),"native_system_records":census.owners.values().filter(|o|o.system.is_some()).count()},
      "owners":rows,"rejected_records":census.rejected_records.values().collect::<Vec<_>>(),"reciprocal_connections":reciprocal,
      "one_sided_connections":one_sided,"unresolved_connection_observations":unresolved,
      "exact_flow_memberships":membership,"unresolved_membership_observations":unresolved_membership,
      "electrical_circuit_reference_observations":circuits,"exact_circuit_memberships":circuit_membership,"unresolved_circuit_membership_observations":unresolved_circuit,"element_adjacency_components":components});
    let file = std::fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(out)
        .context("create new JSON report")?;
    let mut writer = BufWriter::new(file);
    serde_json::to_writer_pretty(&mut writer, &report)?;
    writer.write_all(b"\n")?;
    writer.flush()?;
    println!("{}", report["counts"]);
    Ok(())
}
/// Compare all serialized type-1 rows against an independent existing native
/// connector-pair reader (not the generated IFC, nor a model supplied by Revit).
fn crosscheck(path: &Path, report_path: &Path) -> Result<()> {
    let report: Value = serde_json::from_reader(BufReader::new(std::fs::File::open(report_path)?))?;
    let sha = hash_file(path)?;
    ensure!(
        report["source_sha256"] == sha,
        "report source digest mismatch"
    );
    let mut rf = RevitFile::open(path)?;
    let physical_classes: Vec<_> = CLASSES
        .iter()
        .filter(|c| !SYSTEMS.contains(c) && !TYPES.contains(c))
        .map(|s| s.to_string())
        .collect();
    let opts = Options {
        selected_classes: physical_classes.into_iter().collect(),
        graph_classes: Some(BTreeSet::new()),
        releases: 2023..=2027,
        index_records: false,
        ..Options::default()
    };
    let mut ids = BTreeSet::new();
    let mut family_ids = BTreeSet::new();
    let mut segment_ids = BTreeSet::new();
    extract_graphs(&mut rf, &opts, |record| {
        ids.insert(record.identity.element_id);
        if record.class_name.as_deref() == Some("FamilyInstance") {
            family_ids.insert(record.identity.element_id);
        } else {
            segment_ids.insert(record.identity.element_id);
        }
        Ok(())
    })?;
    let raw = rvt::research::native_connectors::family_instance_joins(&mut rf, &ids)?;
    let source: BTreeSet<(Key, Key)> = raw
        .into_iter()
        .map(|r| ((r.element, r.index), (r.other, r.other_index)))
        .collect();
    let parse_key = |v: &Value| -> Option<Key> {
        Some((
            v["element_id"].as_str()?.parse().ok()?,
            u32::try_from(v["connector_index"].as_u64()?).ok()?,
        ))
    };
    let mut observations = BTreeSet::new();
    for owner in report["owners"].as_array().context("owners")? {
        if owner["native_class"]
            .as_str()
            .is_some_and(|c| SYSTEMS.contains(&c) || TYPES.contains(&c))
        {
            continue;
        }
        for p in owner["ports"].as_array().context("ports")? {
            let from = parse_key(&p["endpoint"]).context("invalid source port")?;
            for r in p["native_references"].as_array().context("refs")? {
                if r["native_connection_type"].as_u64() != Some(1) {
                    continue;
                }
                let (Some(target), Some(ix)) = (
                    r["target_element_id_raw"]
                        .as_str()
                        .and_then(|s| s.parse::<u64>().ok())
                        .filter(|v| *v > 0),
                    r["target_connector_index"]
                        .as_u64()
                        .and_then(|n| u32::try_from(n).ok()),
                ) else {
                    continue;
                };
                observations.insert((from, (target, ix)));
            }
        }
    }
    ensure!(
        observations.is_subset(&source),
        "report invented or changed a native connector reference"
    );
    for pair in report["reciprocal_connections"]
        .as_array()
        .context("reciprocal connections")?
    {
        let a = parse_key(&pair["endpoints"][0]).context("invalid endpoint a")?;
        let b = parse_key(&pair["endpoints"][1]).context("invalid endpoint b")?;
        ensure!(
            source.contains(&(a, b)) && source.contains(&(b, a)),
            "certified pair not reciprocal in independent native reader"
        );
    }
    // The pre-existing native system reader uses independently resolved
    // current family types and calculation records, not report-side rows.
    let typed = rvt::research::native_instance_types::instance_types(&mut rf, &family_ids)?;
    let instances = typed
        .into_iter()
        .map(|(id, t)| (id, t.type_id))
        .collect::<BTreeMap<_, _>>();
    let control = rvt::research::native_connectors::connector_ports(
        &mut rf,
        &instances,
        &BTreeSet::new(),
        &segment_ids,
    )?;
    let mut membership_verified = 0usize;
    let mut membership_outside_control = 0usize;
    for m in report["exact_flow_memberships"]
        .as_array()
        .context("flow memberships")?
    {
        let key = parse_key(&m["endpoint"]).context("invalid membership endpoint")?;
        let system = m["native_system_id"]
            .as_str()
            .context("missing native system id")?
            .parse::<u64>()?;
        if !instances.contains_key(&key.0) && !segment_ids.contains(&key.0) {
            membership_outside_control += 1;
            continue;
        }
        ensure!(
            control
                .systems
                .get(&system)
                .is_some_and(|s| s.ports.contains(&key)),
            "report membership differs from independent native system reader"
        );
        membership_verified += 1;
    }
    let mut verified_circuits = 0usize;
    for m in report["exact_circuit_memberships"]
        .as_array()
        .context("circuit memberships")?
    {
        let sys = parse_key(&m["system_connector"]).context("invalid circuit endpoint")?;
        let member =
            parse_key(&m["member_connector"]).context("invalid circuit member endpoint")?;
        ensure!(
            control
                .systems
                .get(&sys.0)
                .is_some_and(|s| s.members.contains(&member.0)),
            "exact circuit member element differs from independent native system reader"
        );
        verified_circuits += 1;
    }
    ensure!(
        hash_file(path)? == sha,
        "source changed during independent read"
    );
    println!(
        "{}",
        json!({"independent_native_type1_directed_refs":source.len(),"reported_native_type1_directed_refs":observations.len(),
      "independent_only_refs_withheld_or_unread":source.difference(&observations).count(),"all_reported_source_refs_verified":true,
      "all_reciprocal_connections_verified":true,"independent_native_system_records":control.systems.len(),"verified_flow_memberships":membership_verified,"flow_memberships_outside_independent_typed_owner_scope":membership_outside_control,"verified_circuit_member_element_observations":verified_circuits})
    );
    Ok(())
}
fn test_ref(target_id: i64, target_index: u32, kind: u64, ordinal: usize) -> RefObs {
    RefObs {
        ordinal,
        kind: Some(kind),
        target_id: Some(target_id),
        target_index: Some(target_index),
    }
}
fn test_port(refs: Vec<RefObs>, system_owner: bool) -> Port {
    Port {
        source: json!({}),
        refs,
        refs_read: true,
        calc: None,
        calculation_status: "no_exact_calculation",
        system_owner,
    }
}
fn self_test() -> Result<()> {
    ensure!(
        nonphysical_owner_class("RbsHvacSystemType")
            && nonphysical_owner_class("RbsPipingSystemType")
            && nonphysical_owner_class("RbsElectricalSystem")
            && !nonphysical_owner_class("FamilyInstance"),
        "system/type records cannot be physical endpoints"
    );
    let a = test_port(
        vec![
            test_ref(2, 3, 1, 0),
            test_ref(3, 1, 1, 1),
            test_ref(99, 0, 1, 2),
            test_ref(1, 0, 1, 3),
            test_ref(4, 0, 4, 4),
        ],
        false,
    );
    let b = test_port(vec![test_ref(1, 0, 1, 0)], false);
    let c = test_port(Vec::new(), false);
    let sys = test_port(vec![test_ref(1, 0, 1, 0)], true);
    let ports = BTreeMap::from([((1, 0), &a), ((2, 3), &b), ((3, 1), &c), ((4, 0), &sys)]);
    let (r, s, u, components) = physical_refs(&ports);
    ensure!(
        r.len() == 1
            && s.len() == 1
            && u.len() == 2
            && components == vec![vec!["1".to_string(), "2".to_string()]],
        "reciprocal/one-sided/dangling/self/type4 synthetic control failed"
    );
    let bad = test_port(vec![test_ref(1, 0, 1, 0), test_ref(1, 0, 1, 1)], false);
    let ports = BTreeMap::from([((1, 0), &a), ((2, 3), &bad)]);
    let (r, _, u, _) = physical_refs(&ports);
    ensure!(
        r.is_empty()
            && u.iter()
                .any(|x| x["reason"] == "duplicate_native_reference"),
        "duplicate control failed"
    );
    let n = Fv::from_value(&json!({"m_id":{"m_id64":17}}));
    let both = Fv::from_value(&json!({"m_id":{"m_id64":17,"m_id":17}}));
    let negative = Fv::from_value(&json!({"m_id":{"m_id64":-1}}));
    ensure!(
        id(Some(&n), 2025) == Some(17)
            && id(Some(&n), 2023).is_none()
            && id(Some(&both), 2025).is_none()
            && positive_id(id(Some(&negative), 2025)).is_none(),
        "strict native ID shape control failed"
    );
    let mut census = Census::default();
    census.owners.insert(
        10,
        Owner {
            class: "RbsElectricalSystem".into(),
            source: json!({}),
            ports: BTreeMap::new(),
            rejected_ports: vec![],
            system: Some(json!({})),
            system_type: None,
        },
    );
    census.owners.insert(
        20,
        Owner {
            class: "FamilyInstance".into(),
            source: json!({}),
            ports: BTreeMap::new(),
            rejected_ports: vec![],
            system: None,
            system_type: None,
        },
    );
    let circuit = test_port(vec![test_ref(20, 3, 1, 0)], true);
    let member = test_port(vec![test_ref(10, 2, 4, 0)], false);
    let pair = BTreeMap::from([((10, 2), &circuit), ((20, 3), &member)]);
    let (exact, missing) = circuit_memberships(&census, &pair);
    ensure!(
        exact.len() == 1 && missing.is_empty() && physical_refs(&pair).0.is_empty(),
        "reciprocal circuit membership must not be physical join"
    );
    let bad = test_port(vec![test_ref(10, 2, 4, 0), test_ref(10, 2, 4, 1)], false);
    let pair = BTreeMap::from([((10, 2), &circuit), ((20, 3), &bad)]);
    let (exact, missing) = circuit_memberships(&census, &pair);
    ensure!(
        exact.is_empty() && missing.len() == 1,
        "ambiguous circuit reference must be withheld"
    );
    let missing_return = test_port(vec![], false);
    let pair = BTreeMap::from([((10, 2), &circuit), ((20, 3), &missing_return)]);
    ensure!(
        circuit_memberships(&census, &pair).0.is_empty(),
        "one-sided circuit membership must be withheld"
    );
    println!(
        "MEP report synthetic controls passed (reciprocal, one-sided, dangling, self, nonphysical refs, duplicate, exact ID representation, reciprocal/duplicate/missing-return circuit membership)"
    );
    Ok(())
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    match args.as_slice() {
        [flag] if flag == "--self-test" => self_test(),
        [input, flag, output] if flag == "-o" || flag == "--output" => {
            run(Path::new(input), Path::new(output))
        }
        [flag, input, report] if flag == "--crosscheck" => {
            crosscheck(Path::new(input), Path::new(report))
        }
        _ => bail!(
            "usage: rvt_mep_network MODEL.rvt --output NEW.json | --crosscheck MODEL.rvt REPORT.json | --self-test"
        ),
    }
}
