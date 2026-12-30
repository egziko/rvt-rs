//! Read-only native site-frame witness for the M17 cross-release port diagnostic.
//! Site is read via the measured active-GeoLocation native route; no fitted registration.
use anyhow::{ensure, Result};
use rvt::RevitFile;
use sha2::{Digest, Sha256};
use std::{fs::File, io::{BufReader, Read}, path::Path};
fn hash(path: &Path) -> Result<String> {
    let mut file = BufReader::new(File::open(path)?);
    let mut sha = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    loop {
        let n = file.read(&mut buf)?;
        if n == 0 { break; }
        sha.update(&buf[..n]);
    }
    Ok(sha.finalize().iter().map(|x| format!("{x:02x}")).collect())
}
fn main() -> Result<()> {
    let path = std::env::args_os().nth(1).ok_or_else(|| anyhow::anyhow!("usage: probe_m17_mep_site input.rvt"))?;
    ensure!(std::env::args_os().count() == 2, "one source RVT required");
    let path = Path::new(&path);
    let sha = hash(path)?;
    let mut rf = RevitFile::open(path)?;
    let saved = rf.basic_file_info()?.version;
    let layout = rf.layout_release()?;
    ensure!(saved == layout && (2023..=2027).contains(&saved), "unmeasured saved/layout pair");
    let site = rf.site_location();
    ensure!(rf.unread_streams().is_empty(), "unread streams in native site witness");
    ensure!(hash(path)? == sha, "source changed");
    // Geographic latitude/longitude are unnecessary for the port diagnostic.
    let frame = site.map(|site| serde_json::json!({
        "internal_origin_in_shared_feet": site.internal_origin_in_shared_feet,
        "internal_x_axis_turn_degrees": site.internal_x_axis_turn_degrees,
        "source": "RevitFile.site_location active native GeoLocation"
    }));
    println!("{}", serde_json::to_string_pretty(&serde_json::json!({
        "source_sha256":sha,"saved_release":saved,"layout_release":layout,
        "native_site_frame":frame,"read_only":true
    }))?);
    Ok(())
}
