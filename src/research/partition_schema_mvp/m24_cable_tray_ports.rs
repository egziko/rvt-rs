//! Native cable-tray port placement, measured on Revit 2027.
//!
//! Only the exact current CableTray's line and its two connector positions
//! provide port coordinates. This does not interpret native connectivity,
//! affect tray body geometry, or derive any sizing or quantity.
use super::*;
use crate::graph_value::Fv;
use crate::native_parameters::{GraphObject, ObjectGraph};

const PORT_ENDS: &str = "m_native_cable_tray_port_ends";

fn fields(class: &str) -> Option<&'static [&'static str]> {
    Some(match class {
        "CableTray" => &[
            "m_id", "m_moribund", "m_eHorOffset", "m_eVertOffset",
            "m_pCurveDriver", "m_pConnectorManager", "m_flip",
            "m_pCrv", "m_origin", "m_dirVec", "m_endParams",
            "m_connPtrArray", "m_nIndex", "m_modifiers",
            "m_pConnector", "m_paramOnCurve",
        ],
        _ => &["m_id"],
    })
}

fn point(v: &Fv) -> Option<[f64; 3]> {
    let [x, y, z] = v.as_array()? else { return None };
    let p = [x.as_f64()?, y.as_f64()?, z.as_f64()?];
    p.iter().all(|v| v.is_finite()).then_some(p)
}

fn length(v: [f64; 3]) -> f64 {
    v.iter().map(|x| x * x).sum::<f64>().sqrt()
}

fn valid_ends(ends: [[f64; 3]; 2]) -> Option<[[f64; 3]; 2]> {
    if !ends.iter().flatten().all(|v| v.is_finite()) {
        return None;
    }
    let d = length(std::array::from_fn(|i| ends[1][i] - ends[0][i]));
    (d.is_finite() && d > 1e-8).then_some(ends)
}

/// Follow the exact source field's resolved edge, not a graph-wide search for
/// a conveniently shaped line or connector. Reject ambiguity.
fn target<'a>(g: &'a ObjectGraph, src: usize, p: &Fv) -> Option<(usize, &'a GraphObject)> {
    let off = usize::try_from(p.get("offset")?.as_u64()?).ok()?;
    let token = u32::try_from(p.get("pointer_token")?.as_u64()?).ok()?;
    let mut edges = g.edges.iter().filter(|e| e.source_object_index == src && e.pointer_offset == off);
    let e = edges.next()?;
    if edges.next().is_some() || e.pointer_token != token {
        return None;
    }
    let o = g.objects.get(e.target_object_index)?;
    if e.target_class_tag != o.class_tag || p.get("class_tag").and_then(Fv::as_u64)
        .is_some_and(|tag| tag != u64::from(o.class_tag)) {
        return None;
    }
    Some((e.target_object_index, o))
}

/// Returns model-foot positions in native connector index 0/1 order.
fn native_ends(g: &ObjectGraph, own: u64) -> Option<[[f64; 3]; 2]> {
    let root = g.objects.first()?;
    let f = &root.fields;
    if root.class_name != "CableTray"
        || f.pointer("/m_id/m_id/m_id64")?.as_u64()? != own
        || f.get("m_moribund")?.as_bool()?
        // Only the measured centre/middle, unflipped line convention.
        || f.get("m_eHorOffset")?.as_i64()? != 0
        || f.get("m_eVertOffset")?.as_i64()? != 0
    {
        return None;
    }
    let (di, driver) = target(g, 0, f.get("m_pCurveDriver")?)?;
    if driver.class_name != "RbsCurveDriver" || driver.fields.get("m_flip")?.as_bool()? {
        return None;
    }
    let (_, line) = target(g, di, driver.fields.get("m_pCrv")?)?;
    if line.class_name != "GLine" {
        return None;
    }
    let origin = point(line.fields.get("m_origin")?)?;
    let direction = point(line.fields.get("m_dirVec")?)?;
    if (length(direction) - 1.0).abs() > 1e-6 {
        return None;
    }
    let [a, b] = line.fields.get("m_endParams")?.as_array()? else { return None };
    let (a, b) = (a.as_f64()?, b.as_f64()?);
    if !a.is_finite() || !b.is_finite() || a >= b {
        return None;
    }
    let endpoints = valid_ends([a, b].map(|t| std::array::from_fn(|i| origin[i] + direction[i] * t)))?;

    let (mi, manager) = target(g, 0, f.get("m_pConnectorManager")?)?;
    if manager.class_name != "RbsCurveConnectorManager" {
        return None;
    }
    let [c0, c1] = manager.fields.get("m_connPtrArray")?.as_array()? else { return None };
    let mut mapped = [None; 2];
    let mut end_seen = [false; 2];
    for p in [c0, c1] {
        let (ci, conn) = target(g, mi, p)?;
        if conn.class_name != "Connector" || conn.token == 0 || conn.token == u32::MAX
            || p.get("pointer_token")?.as_u64()? != u64::from(conn.token) {
            return None;
        }
        let index = usize::try_from(conn.fields.get("m_nIndex")?.as_u64()?).ok()?;
        if index >= 2 || mapped[index].is_some() {
            return None;
        }
        let mut positions = conn.fields.get("m_modifiers")?.as_array()?.iter()
            .filter_map(|p| target(g, ci, p).map(|(_, o)| o))
            .filter(|o| o.class_name == "SegmentConnectorPosition");
        let pos = positions.next()?;
        if positions.next().is_some()
            || pos.fields.pointer("/m_pConnector/pointer_token")?.as_u64()? != u64::from(conn.token)
        {
            return None;
        }
        let end = match pos.fields.get("m_paramOnCurve")?.as_f64()? {
            0.0 => 0,
            1.0 => 1,
            _ => return None,
        };
        if end_seen[end] {
            return None;
        }
        end_seen[end] = true;
        mapped[index] = Some(endpoints[end]);
    }
    valid_ends([mapped[0]?, mapped[1]?])
}

pub fn cable_tray_port_ends_from_fields(fields: &[(String, InstanceField)]) -> Option<[[f64; 3]; 2]> {
    let mut found = fields.iter().filter(|(name, _)| name == PORT_ENDS);
    let (_, InstanceField::Vector(ends)) = found.next()? else { return None };
    if found.next().is_some() {
        return None;
    }
    let [a, b] = ends.as_slice() else { return None };
    let read = |v: &InstanceField| {
        let InstanceField::Vector(p) = v else { return None };
        let [x, y, z] = p.as_slice() else { return None };
        let n = |v: &InstanceField| match v {
            InstanceField::Float { value, size: 8 } => Some(*value),
            _ => None,
        };
        Some([n(x)?, n(y)?, n(z)?])
    };
    valid_ends([read(a)?, read(b)?])
}

pub(super) fn attach_cable_tray_port_ends(rf: &mut RevitFile, revit_version: u32, products: &mut [DecodedElement]) {
    if revit_version != 2027 {
        return;
    }
    let selected: BTreeSet<u64> = products.iter()
        .filter(|e| e.class == "CableTray")
        .filter_map(|e| e.id.map(u64::from)).collect();
    if selected.is_empty() || rf.basic_file_info().ok().map(|i| i.version) != Some(2027)
        || rf.layout_release().ok() != Some(2027)
    {
        return;
    }
    let options = crate::native_document::Options {
        selected_ids: selected.clone(),
        channels: BTreeSet::from([102]),
        releases: 2027..=2027,
        graph_fields: Some(fields),
        ..Default::default()
    };
    let mut owners: BTreeMap<u64, Option<[[f64; 3]; 2]>> = BTreeMap::new();
    let read = crate::native_document::extract_graphs(rf, &options, |r| {
        let id = r.identity.element_id;
        if !selected.contains(&id) {
            return Ok(());
        }
        let ends = if r.channel == 102 && r.status == "complete_bounded_graph"
            && r.class_name.as_deref() == Some("CableTray") {
            r.graph.as_ref().filter(|g| g.consumed_bytes == r.source.body_bytes)
                .and_then(|g| native_ends(g, id))
        } else { None };
        // Even two otherwise identical current owner records are ambiguous.
        match owners.entry(id) {
            std::collections::btree_map::Entry::Vacant(e) => { e.insert(ends); }
            std::collections::btree_map::Entry::Occupied(mut e) => { e.insert(None); }
        }
        Ok(())
    });
    let Ok(summary) = read else { return };
    if !summary.unread_partitions.is_empty() || !summary.routed_to_unread_partitions.is_empty()
        || summary.current_records_outside_route != 0 {
        return;
    }
    for e in products.iter_mut().filter(|e| e.class == "CableTray") {
        let Some(Some(ends)) = e.id.and_then(|id| owners.get(&u64::from(id))) else { continue };
        if e.fields.iter().any(|(name, _)| name == PORT_ENDS) {
            continue;
        }
        e.fields.push((PORT_ENDS.into(), InstanceField::Vector(ends.iter().map(|p|
            InstanceField::Vector(p.iter().map(|&value| InstanceField::Float { value, size: 8 }).collect())
        ).collect())));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{Value, json};

    fn fixture() -> Value {
        let p = |tag, offset, token| json!({"class_tag":tag,"offset":offset,"pointer_token":token});
        let o = |tag, class, token, fields| json!({"class_tag":tag,"class_name":class,
            "token":token,"start":0,"fields_end":0,"fields":fields});
        let edge = |src, off, token, dst, tag| json!({"source_object_index":src,
            "pointer_offset":off,"pointer_token":token,"target_object_index":dst,"target_class_tag":tag});
        json!({
          "consumed_bytes":500,
          "objects":[
            o(1,"CableTray",0,json!({"m_id":{"m_id":{"m_id64":42}},"m_moribund":false,
                "m_eHorOffset":0,"m_eVertOffset":0,"m_pCurveDriver":p(2,10,10),
                "m_pConnectorManager":p(4,11,11)})),
            o(2,"RbsCurveDriver",10,json!({"m_flip":false,"m_pCrv":p(3,20,12)})),
            o(3,"GLine",12,json!({"m_origin":[1.0,2.0,3.0],"m_dirVec":[0.0,0.0,1.0],"m_endParams":[0.0,4.0]})),
            o(4,"RbsCurveConnectorManager",11,json!({"m_connPtrArray":[p(5,30,13),p(5,31,14)]})),
            o(5,"Connector",13,json!({"m_nIndex":0,"m_modifiers":[p(6,40,15)]})),
            o(5,"Connector",14,json!({"m_nIndex":1,"m_modifiers":[p(6,50,16)]})),
            o(6,"SegmentConnectorPosition",15,json!({"m_pConnector":{"pointer_token":13},"m_paramOnCurve":0.0})),
            o(6,"SegmentConnectorPosition",16,json!({"m_pConnector":{"pointer_token":14},"m_paramOnCurve":1.0}))
          ],
          "edges":[edge(0,10,10,1,2),edge(0,11,11,3,4),edge(1,20,12,2,3),
            edge(3,30,13,4,5),edge(3,31,14,5,5),edge(4,40,15,6,6),edge(5,50,16,7,6)]
        })
    }
    fn read(v: Value) -> Option<[[f64;3];2]> {
        native_ends(&serde_json::from_value(v).unwrap(), 42)
    }
    #[test]
    fn tray_ports_native_index_order_and_reversed_indices() {
        let mut v = fixture();
        let ends = [[1.0,2.0,3.0],[1.0,2.0,7.0]];
        assert_eq!(read(v.clone()), Some(ends));
        v["objects"][4]["fields"]["m_nIndex"] = json!(1);
        v["objects"][5]["fields"]["m_nIndex"] = json!(0);
        assert_eq!(read(v), Some([ends[1], ends[0]]));
    }
    #[test]
    fn tray_ports_refuse_unowned_and_ambiguous_graph() {
        let mut v = fixture();
        v["objects"][0]["fields"]["m_id"]["m_id"]["m_id64"] = json!(43);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][0]["class_name"] = json!("Conduit");
        assert!(read(v).is_none());
        let mut v = fixture();
        let e = v["edges"][0].clone();
        v["edges"].as_array_mut().unwrap().push(e);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["edges"][2]["target_object_index"] = json!(3);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["edges"][2]["pointer_token"] = json!(999);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][6]["fields"]["m_pConnector"]["pointer_token"] = json!(14);
        assert!(read(v).is_none());
    }
    #[test]
    fn tray_ports_refuse_unmeasured_shape_conventions() {
        let mut v = fixture();
        v["objects"][0]["fields"]["m_moribund"] = json!(true);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][0]["fields"]["m_eVertOffset"] = json!(1);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][1]["fields"]["m_flip"] = json!(true);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][2]["class_name"] = json!("GArc");
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][2]["fields"]["m_endParams"] = json!([0.0,0.0]);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][2]["fields"]["m_dirVec"] = json!([0.0,0.0,2.0]);
        assert!(read(v).is_none());
    }
    #[test]
    fn tray_ports_refuse_duplicate_and_nonend_connector_positions() {
        let mut v = fixture();
        v["objects"][5]["fields"]["m_nIndex"] = json!(0);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][7]["fields"]["m_paramOnCurve"] = json!(0.0);
        assert!(read(v).is_none());
        let mut v = fixture();
        v["objects"][7]["fields"]["m_paramOnCurve"] = json!(0.5);
        assert!(read(v).is_none());
        let mut v = fixture();
        let p = v["objects"][3]["fields"]["m_connPtrArray"][0].clone();
        v["objects"][3]["fields"]["m_connPtrArray"].as_array_mut().unwrap().push(p);
        assert!(read(v).is_none());
    }
    #[test]
    fn tray_ports_field_handoff_fails_closed() {
        let p = |a: [f64;3]| InstanceField::Vector(a.map(|value| InstanceField::Float {value,size:8}).to_vec());
        let field = |ends| (PORT_ENDS.into(), InstanceField::Vector(ends));
        let a = p([1.,2.,3.]); let b = p([1.,2.,7.]);
        let f = field(vec![a.clone(), b]);
        assert_eq!(cable_tray_port_ends_from_fields(&[f.clone()]), Some([[1.,2.,3.],[1.,2.,7.]]));
        assert!(cable_tray_port_ends_from_fields(&[f.clone(), f]).is_none());
        assert!(cable_tray_port_ends_from_fields(&[field(vec![a.clone(), a.clone()])]).is_none());
        assert!(cable_tray_port_ends_from_fields(&[field(vec![a,p([f64::NAN,2.,7.])])]).is_none());
    }
}
