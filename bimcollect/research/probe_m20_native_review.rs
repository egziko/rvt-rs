//! Independent no-writer invocation of the exact scoped M20 native surface
//! extraction, followed by JSONL serialization for independent source-face
//! ownership and IFC oriented-triangle auditors. Never reads reference IFC.
use anyhow::{Result,ensure,Context};
use rvt::{RevitFile,control::WalkerControl};
use rvt::research::native_saved_scene::m20_extract_selected_review;
use sha2::{Digest,Sha256};
use serde_json::json;
use std::collections::BTreeSet;
use std::io::{BufWriter,Write};

fn main()->Result<()> {
    let args:Vec<_>=std::env::args().skip(1).collect();
    ensure!(args.len()==1,"usage: PUBLIC_PINNED_M20_SOURCE.rvt");
    let bytes=std::fs::read(&args[0])?;
    let file_sha:String=Sha256::digest(&bytes).iter().map(|b|format!("{b:02x}")).collect();
    let roots:BTreeSet<u64>=match file_sha.as_str() {
        "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906"=>
            [1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816].into_iter().collect(),
        "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c"=>
            [1496176,1550897,1566651,1715502,1961431,1974894,1975382].into_iter().collect(),
        _=>anyhow::bail!("not an exact pinned public M20 visual review source"),
    };
    let mut f=RevitFile::open_bytes_with_limits(bytes,rvt::reader::OpenLimits::default())?;
    let saved=f.basic_file_info()?.version;
    let layout=f.layout_release()?;
    ensure!(saved==2024&&layout==2024,"wrong measured saved/layout release");
    let control=WalkerControl::new();
    // Exactly the same selected native extraction entry point as converter,
    // called independently without IFC writer or reference input.
    let elements=m20_extract_selected_review(&mut f,&roots,8_000_000,&control)?;
    let stdout=std::io::stdout();
    let mut out=BufWriter::new(stdout.lock());
    serde_json::to_writer(&mut out,&json!({"kind":"header","algorithm":"M20-native-selected-review",
        "model_sha256":file_sha,"roots":roots,"saved":saved,"layout":layout,
        "detail":3,"coordinate_frame":"world_feet"}))?;
    writeln!(out)?;
    let mut seen=BTreeSet::new();
    for e in elements {
        ensure!(roots.contains(&e.id)&&seen.insert(e.id)&&e.identity.element_id==e.id,
            "unexpected or duplicate extracted root {}",e.id);
        let digest=e.source.get("body_sha256").and_then(|x|x.as_str()).context("missing root digest")?;
        // Do not serialize complete source records (could contain private
        // metadata in another use); these are exact public fixtures and only
        // minimal source provenance plus native geometry is emitted.
        let refs:Vec<_>=e.referenced_graph_sources.iter().map(|(id,p)|json!({
            "owner":id,"sha":p.get("body_sha256").and_then(|v|v.as_str())})).collect();
        serde_json::to_writer(&mut out,&json!({"kind":"source_element","root":e.id,
            "root_sha":digest,"owners":refs,"status":e.status,
            "meshes":e.meshes}))?;
        writeln!(out)?;
    }
    ensure!(seen==roots,"missing selected source root");
    serde_json::to_writer(&mut out,&json!({"kind":"footer","roots":seen}))?;
    writeln!(out)?;
    out.flush()?;
    Ok(())
}
