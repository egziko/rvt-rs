//! Read-only exact saved/layout 2020 or 2022 master + drawn nominal source evidence.
//! No IFC, no quantity mutation. Inputs: RVT and JSON array of unique IDs.
use anyhow::{Result, ensure};
use rvt::RevitFile;
use rvt::research::native_opening_dimension_witness;
use std::collections::BTreeSet;
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    ensure!(
        args.len() == 2,
        "usage: probe_m13_legacy_opening_dimensions MODEL.rvt IDS.json"
    );
    let requested: Vec<u64> = serde_json::from_reader(std::fs::File::open(&args[1])?)?;
    let ids = requested.iter().copied().collect::<BTreeSet<_>>();
    ensure!(
        !ids.is_empty() && ids.len() == requested.len() && !ids.contains(&0),
        "unique positive IDs required"
    );
    let mut rf = RevitFile::open_with_limits(&args[0], rvt::cli::open_limits(None, None, true))?;
    println!(
        "{}",
        native_opening_dimension_witness::read_legacy_openings(&mut rf, &ids)?
    );
    Ok(())
}
