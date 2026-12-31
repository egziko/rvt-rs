//! Local reproduction helper: link the candidate feature-enabled library.
//! The output contains model-specific owner IDs/points; do not publish it.
use anyhow::{Result, ensure};
use rvt::{RevitFile, walker::WalkerLimits};
use rvt::research::partition_schema_mvp::{
    recover_partition_schema_mvp, cable_tray_port_ends_from_fields,
};
use serde_json::json;

fn main() -> Result<()> {
    let a: Vec<_> = std::env::args().collect();
    ensure!(a.len() == 2, "RVT");
    let mut f = RevitFile::open(&a[1])?;
    ensure!(f.basic_file_info()?.version == 2027 && f.layout_release()? == 2027, "2027 scope");
    let m = recover_partition_schema_mvp(&mut f, 2027, WalkerLimits::default())?;
    let mut trays = 0;
    let mut valid = 0;
    for e in m.products.iter().filter(|e| e.class == "CableTray") {
        trays += 1;
        let ends = cable_tray_port_ends_from_fields(&e.fields);
        valid += usize::from(ends.is_some());
        println!("{}", json!({"id": e.id, "ends": ends}));
    }
    println!("{}", json!({"summary": {"trays": trays, "valid": valid}}));
    ensure!(trays == 21 && valid == 21, "expected pinned holdout coverage");
    Ok(())
}
