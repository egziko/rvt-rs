//! M11 source-only pre-dedup opening dimension audit, using the same strict
//! current owner reader as the optional review producer. No IFC is modified.
//! Usage: probe_m11_opening_dimensions MODEL.rvt IDS.json
use anyhow::{Result, ensure};
use rvt::RevitFile;
use rvt::research::native_opening_dimension_witness;
use std::collections::BTreeSet;

fn main() -> Result<()> {
    let mut args = std::env::args_os().skip(1);
    let path = args
        .next()
        .ok_or_else(|| anyhow::anyhow!("usage: probe_m11_opening_dimensions MODEL.rvt IDS.json"))?;
    let ids_file = args
        .next()
        .ok_or_else(|| anyhow::anyhow!("missing IDS.json"))?;
    ensure!(args.next().is_none(), "unexpected argument");
    let input: Vec<u64> = serde_json::from_reader(std::fs::File::open(ids_file)?)?;
    let ids: BTreeSet<u64> = input.iter().copied().collect();
    ensure!(
        !ids.is_empty() && ids.len() == input.len() && !ids.contains(&0),
        "IDs must be nonempty, unique and positive"
    );
    let mut rf = RevitFile::open_with_limits(path, rvt::cli::open_limits(None, None, true))?;
    println!("{}", native_opening_dimension_witness::read(&mut rf, &ids)?);
    Ok(())
}
