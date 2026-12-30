//! Research only. cargo run --locked --profile ci -p rvt-probes --example probe_m11_detail_alternatives -- MODEL.rvt DETAIL ID...
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::native_document::Options;
use rvt::research::native_saved_scene::extract_at_detail;
use std::collections::BTreeSet;
use std::io::{self, Write};

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    ensure!(args.len() >= 3, "usage: MODEL.rvt DETAIL ID...");
    let detail: i64 = args[1].parse().context("detail must be 1, 2 or 3")?;
    ensure!((1..=3).contains(&detail), "invalid detail");
    let ids = args[2..].iter().map(|s| s.parse::<u64>())
        .collect::<std::result::Result<BTreeSet<_>, _>>()?;
    ensure!(ids.len() == args.len() - 2 && !ids.contains(&0) && ids.len() <= 32,
            "invalid/duplicate IDs or exceeds cap of 32");
    for (k, _) in std::env::vars_os() {
        let k = k.to_string_lossy();
        ensure!(!k.starts_with("RVT_2085_") && !k.starts_with("RVT_RESEARCH_")
                && k != "RVT_AGREEING_STRIP_PLAN",
                "experimental recovery override in environment: {k}");
    }
    let mut file = RevitFile::open(&args[0])?;
    let options = Options {
        selected_ids: ids.clone(),
        max_graph_values: 8_000_000,
        max_graph_objects: 8_000_000,
        ..Options::default()
    };
    let scene = extract_at_detail(&mut file, &options, detail)?;
    let actual: BTreeSet<u64> = scene.elements.iter().map(|e|e.id).collect();
    ensure!(actual == ids && actual.len() == scene.elements.len(),
            "missing or duplicate selected current graphics owner");
    ensure!(file.unread_streams().is_empty(), "unread streams");
    ensure!(scene.units == "feet" && scene.coordinate_frame == "document Z-up"
            && scene.detail_level == detail, "frame mismatch");
    for e in &scene.elements {
        ensure!(e.id == e.identity.element_id, "root identity mismatch");
        for p in &e.meshes.primitives {
            ensure!(!p.hidden && !p.filtered, "unexpected excluded primitive");
            if let Some(id) = p.source_owner_id {
                ensure!(id == e.id || e.referenced_graph_sources.contains_key(&id),
                        "missing exact selected source owner");
            }
            ensure!(p.vertices.iter().flatten().all(|a|a.is_finite()), "nonfinite vertex");
            ensure!(p.triangles.iter().flatten().all(|&i|(i as usize)<p.vertices.len()),
                    "invalid triangle index");
        }
    }
    // Record digest, selection/refusal counters and transformed primitive meshes
    // are already serialized, no regenerated solids or unmeasured quantities.
    let lock = io::stdout().lock();
    let mut out = io::BufWriter::new(lock);
    serde_json::to_writer(&mut out, &scene)?;
    out.write_all(b"\n")?;
    out.flush()?;
    Ok(())
}
