//! Independent source-only instance/symbol connector pose witness.
//! Requires the exact current-owner M14 network report, never infers connector
//! geometry by proximity or from IFC. No geometry or quantity is changed.
use anyhow::{ensure, Context, Result};
use rvt::RevitFile;
use rvt::research::{native_document::{self, Options, Record, extract_graphs}, native_index, schema_registry};
use rvt::research::graph_value::Fv;
use rvt::research::native_parameters::ObjectGraph;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{collections::{BTreeMap, BTreeSet, VecDeque}, fs::File, io::{BufReader, Read}, path::Path};
type P = [f64; 3];
type M = [[f64; 3]; 3];
const MAX_OWNERS: usize = 100_000;
fn hash(path: &Path) -> Result<String> {
    let mut input = BufReader::new(File::open(path)?);
    let mut sha = Sha256::new();
    let mut buf = [0; 65536];
    loop {
        let n = input.read(&mut buf)?;
        if n == 0 { break; }
        sha.update(&buf[..n]);
    }
    Ok(sha.finalize().iter().map(|v| format!("{v:02x}")).collect())
}
fn id(value: &Fv) -> Option<u64> {
    if let Some(x) = value.as_i64() { return u64::try_from(x).ok().filter(|x| *x > 0); }
    let fields: Vec<_> = ["m_id", "m_id64"].into_iter().filter_map(|k| value.get(k)).collect();
    match fields.as_slice() { [one] => id(one), _ => None }
}
fn triple(value: &Fv) -> Option<P> {
    let [a,b,c] = value.as_array()? else { return None; };
    let v = [a.as_f64()?,b.as_f64()?,c.as_f64()?];
    v.iter().all(|x| x.is_finite()).then_some(v)
}
fn dot(a: P,b: P) -> f64 { a.iter().zip(b).map(|(x,y)| x*y).sum() }
fn transform(value: &Fv) -> Option<(M,P)> {
    let [a,b,c] = value.get("m_3x3")?.as_array()? else {return None;};
    let m = [triple(a)?,triple(b)?,triple(c)?];
    let p = triple(value.get("m_or")?)?;
    for i in 0..3 { for j in 0..3 {
        if (dot(m[i],m[j]) - if i==j {1.} else {0.}).abs() > 1e-6 {return None;}
    }}
    let det = m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])
        -m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])
        +m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]);
    ((det.abs()-1.).abs() <= 1e-6).then_some((m,p))
}
fn reachable(g: &ObjectGraph) -> BTreeSet<usize> {
    let mut links: BTreeMap<usize,Vec<usize>> = BTreeMap::new();
    for e in &g.edges {
        if e.source_object_index < g.objects.len() && e.target_object_index < g.objects.len() {
            links.entry(e.source_object_index).or_default().push(e.target_object_index);
        }
    }
    let mut out = BTreeSet::new();
    let mut queue = VecDeque::from([0]);
    while let Some(x) = queue.pop_front() { if out.insert(x) {
        queue.extend(links.get(&x).into_iter().flatten().copied());
    }}
    out
}
#[derive(Clone)]
struct Drawn { symbol: u64, mat: M, origin: P, graph_hash: String, info_object_index: usize }
#[derive(Clone)]
struct Symbol { graph_hash: String, rows: BTreeMap<u32,(M,P)> }
fn exact_source(r: &Record, expected: &Value) -> bool {
    let s = &r.source;
    expected["element_id"] == r.identity.element_id.to_string()
        && expected["unique_id"] == r.identity.unique_id
        && expected["stored_revision"] == json!(r.identity.stored_revision)
        && expected["body_sha256"] == s.body_sha256
        && expected["source_stream"] == s.stream
        && expected["source_group"] == json!(s.group)
        && expected["group_record_offset"] == json!(s.group_record_offset)
}
fn drawn(r: &Record) -> Option<Drawn> {
    let g = r.graph.as_ref()?;
    let reached = reachable(g);
    let infos: Vec<_> = g.objects.iter().enumerate()
        .filter(|(i,o)| reached.contains(i) && o.class_name=="InstanceInfo").collect();
    let [(ii, obj)]=infos.as_slice() else {return None;};
    let symbol=id(obj.fields.get("m_symbolId")?)?;
    let (mat,origin)=transform(obj.fields.get("m_Trf")?)?;
    Some(Drawn{symbol,mat,origin,graph_hash:r.source.body_sha256.clone(),info_object_index:*ii})
}
fn symbol(r: &Record, routed: Option<u32>) -> Option<Symbol> {
    let actual=r.source.stream.strip_prefix("Partitions/")?.parse::<u32>().ok()?;
    if Some(actual)!=routed || r.class_name.as_deref()? != "FamilySymbol"
       || r.status!="complete_bounded_graph" || r.diagnostic.is_some()
       || r.source.body_sha256.len()!=64 { return None; }
    let g=r.graph.as_ref()?;
    let root=g.objects.first()?;
    if root.class_name!="FamilySymbol" || id(root.fields.get("m_id")?)?!=r.identity.element_id {
        return None;
    }
    let mut rows=BTreeMap::new();
    for cell in root.fields.get("m_arrConnectorData")?.as_array()? {
        let index=u32::try_from(cell.get("m_index")?.as_i64()?).ok()?;
        let tr=transform(cell.get("m_trf")?)?;
        if rows.insert(index,tr).is_some() {return None;}
    }
    Some(Symbol{graph_hash:r.source.body_sha256.clone(),rows})
}
fn insert_once<T>(map: &mut BTreeMap<u64,Option<T>>, key:u64, value:Option<T>) {
    if map.contains_key(&key) {map.insert(key,None);} else {map.insert(key,value);}
}
fn apply(m:M,p:P)->P {m.map(|r|dot(r,p))}
fn main()->Result<()> {
    let args:Vec<_>=std::env::args_os().skip(1).collect();
    ensure!(args.len()==2,"usage: probe_m17_mep_frames input.rvt network.json");
    let path=Path::new(&args[0]);
    let source_sha=hash(path)?;
    let network_sha=hash(Path::new(&args[1]))?;
    let report:Value=serde_json::from_reader(BufReader::new(File::open(&args[1])?))?;
    ensure!(report["source_sha256"]==source_sha && report["schema_version"]==1,"M14 source/schema mismatch");
    let mut rf=RevitFile::open(path)?;
    let release=rf.basic_file_info()?.version;
    let layout=rf.layout_release()?;
    ensure!(release==layout && (2023..=2027).contains(&release)
        && report["saved_release"]==release && report["layout_release"]==layout,"source release mismatch");
    let mut owners:BTreeMap<u64,(&Value,BTreeSet<u32>)>=BTreeMap::new();
    let mut record_count=0;
    for row in report["owners"].as_array().context("native owner list")? {
        if row["native_class"]!="FamilyInstance" {continue;}
        let source=&row["source"];
        let eid:u64=source["element_id"].as_str().context("owner id")?.parse()?;
        let mut set=BTreeSet::new();
        for p in row["ports"].as_array().context("port list")? {
            ensure!(p["endpoint"]["element_id"]==eid.to_string() && p["source"]["manager_edge"].is_object(),
                "unproven source connector owner");
            let i=u32::try_from(p["endpoint"]["connector_index"].as_u64().context("index")?)?;
            ensure!(p["source"]["m_nIndex"]==i && set.insert(i),"duplicate/unproven source index");
        }
        if !set.is_empty() {ensure!(owners.insert(eid,(source,set)).is_none(),"duplicate owner");}
    }
    ensure!(!owners.is_empty() && owners.len()<=MAX_OWNERS,"owner budget");
    let mut instances=BTreeMap::new();
    let opts=Options{selected_ids:owners.keys().copied().collect(),releases:2023..=2027,
        record_extras:true,index_records:false,..Options::default()};
    let summary=extract_graphs(&mut rf,&opts,|r|{
        let eid=r.identity.element_id;
        if let Some((src,_))=owners.get(&eid){
            record_count+=1;
            let valid=exact_source(&r,src) && r.channel==102 && r.status=="complete_bounded_graph"
                && r.diagnostic.is_none() && r.class_name.as_deref()==Some("FamilyInstance");
            insert_once(&mut instances,eid,valid.then(||drawn(&r)).flatten());
        }
        Ok(())
    })?;
    ensure!(summary.unread_partitions.is_empty() && summary.routed_to_unread_partitions.is_empty()
        && summary.current_records_outside_route==0,"instance read incomplete");
    let selected:BTreeSet<_>=instances.values().flatten().map(|x|x.symbol).collect();
    let mut symbols=BTreeMap::new();
    let registry=schema_registry::parse(&native_document::read_single(&mut rf,"Formats/Latest")?)?;
    let increments=native_index::storage_increments(
        &native_document::read_single(&mut rf,"Global/DocumentIncrementTable")?,&registry)?;
    let present=rf.stream_names().iter().filter_map(|n| n.strip_prefix("Partitions/")?.parse::<u32>().ok()).collect::<BTreeSet<_>>();
    if !selected.is_empty() {
        let opts=Options{selected_ids:selected.clone(),releases:2023..=2027,
            record_extras:true,index_records:false,..Options::default()};
        let summary=extract_graphs(&mut rf,&opts,|r|{
            let eid=r.identity.element_id;
            if selected.contains(&eid){
                let routed=native_index::route_episode(r.identity.stored_revision,&increments,&present).ok();
                insert_once(&mut symbols,eid,symbol(&r,routed));
            }
            Ok(())
        })?;
        ensure!(summary.unread_partitions.is_empty() && summary.routed_to_unread_partitions.is_empty()
            && summary.current_records_outside_route==0,"symbol read incomplete");
    }
    let mut rows=Vec::new();
    let mut withheld=BTreeMap::<&str,usize>::new();
    for (eid,(_,indices)) in &owners {
        for index in indices {
            let Some(ins)=instances.get(eid).and_then(|x|x.as_ref()) else {
                *withheld.entry("instance_graph_or_unique_drawn_transform_unproven").or_default()+=1;continue;};
            let Some(sym)=symbols.get(&ins.symbol).and_then(|x|x.as_ref()) else {
                *withheld.entry("drawn_symbol_graph_or_transform_unproven").or_default()+=1;continue;};
            let Some((sm,sp))=sym.rows.get(index) else{
                *withheld.entry("drawn_symbol_connector_index_unproven").or_default()+=1;continue;};
            let axis=apply(ins.mat,sm.map(|r|r[2]));
            let p=apply(ins.mat,*sp);
            let centre=[0,1,2].map(|i|p[i]+ins.origin[i]);
            ensure!(centre.iter().chain(axis.iter()).all(|v|v.is_finite())
                && (dot(axis,axis)-1.).abs()<=1e-6,"invalid composed pose");
            rows.push(json!({"element_id":eid.to_string(),"connector_index":index,
                "instance_body_sha256":ins.graph_hash,"instance_info_object_index":ins.info_object_index,
                "drawn_symbol_id":ins.symbol.to_string(),"symbol_body_sha256":sym.graph_hash,
                "native_centre_internal_feet":centre,"native_outward_axis":axis}));
        }
    }
    ensure!(rf.unread_streams().is_empty() && hash(path)?==source_sha && hash(Path::new(&args[1]))?==network_sha,
        "read/source integrity failure");
    println!("{}",serde_json::to_string_pretty(&json!({
        "source_sha256":source_sha,"network_sha256":network_sha,
        "saved_release":release,"layout_release":layout,"status":"source_only_coordinate_witness",
        "transform_convention":"InstanceInfo.m_Trf rows * drawn FamilySymbol.m_arrConnectorData[index].m_trf origin/Z column + instance origin",
        "selected_family_owners":owners.len(),"family_owner_records":record_count,
        "selected_drawn_symbols":selected.len(),"withheld":withheld,"rows":rows}))?);
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn row_order_and_origin() {
        let tr:Fv=serde_json::from_value(json!({"m_3x3":[[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]],"m_or":[1.,2.,3.]})).unwrap();
        let (m,p)=transform(&tr).unwrap();
        assert_eq!(apply(m,[4.,5.,6.]),[-5.,4.,6.]);
        assert_eq!(p,[1.,2.,3.]);
    }
    #[test]
    fn nonrigid_transform_refused() {
        let tr:Fv=serde_json::from_value(json!({"m_3x3":[[1.,0.,0.],[1.,1.,0.],[0.,0.,1.]],"m_or":[1.,2.,3.]})).unwrap();
        assert!(transform(&tr).is_none());
    }
    #[test]
    fn mirrored_source_is_oriented_without_welding() {
        let tr:Fv=serde_json::from_value(json!({"m_3x3":[[-1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],"m_or":[0.,0.,0.]})).unwrap();
        assert_eq!(apply(transform(&tr).unwrap().0,[1.,0.,0.]),[-1.,0.,0.]);
    }
    #[test]
    fn duplicates_quarantined() {
        let mut map=BTreeMap::new();
        for x in [1,2,3] {insert_once(&mut map,7,Some(x));}
        assert_eq!(map[&7],None);
    }
}
