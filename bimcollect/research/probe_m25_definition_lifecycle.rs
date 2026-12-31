// Opt-in source-stage ledger only, not wall-clock qualification. Compile as
// an rvt-probes example against the same locked feature build as the target.
use rvt::control::{CancelToken, Stage, WalkerControl};
use rvt::ifc::{ExportOptions, ExportQualityMode, run_export_with_limits_and_control};
use rvt::research::native_document;
use rvt::{Error, RevitFile};
use std::collections::BTreeMap;

fn main() -> anyhow::Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let source = args.first().filter(|s| !s.starts_with("--"))
        .ok_or_else(|| anyhow::anyhow!("usage: probe SOURCE [--property-sets] [--set-placement] [--recovery] [--cancel] [--require-retention]"))?;
    let flag = |wanted: &str| args.iter().skip(1).any(|a| a == wanted);
    for a in args.iter().skip(1) {
        anyhow::ensure!(matches!(a.as_str(),"--property-sets"|"--set-placement"|"--recovery"|"--cancel"|"--require-retention"), "unknown flag");
    }
    let opts = ExportOptions::default().with_mode(ExportQualityMode::Geometry)
        .with_revit_property_sets(flag("--property-sets"))
        .with_revit_set_placement(flag("--set-placement"))
        .with_bimcollect_takeoff(true).with_recover_quantities(flag("--recovery"))
        .with_element_provenance(true).with_export_decisions(true)
        .with_profile_timings(true);
    let mut rf = RevitFile::open_with_limits(source, rvt::cli::open_limits(None,None,false))?;
    let token = CancelToken::new();
    let mut control = WalkerControl::new().with_cancel(token.clone());
    if flag("--cancel") {
        control = control.with_progress(move |event| {
            if event.stage == Stage::SavedGraphics { token.cancel(); }
        });
    }
    native_document::record_passes();
    let run = run_export_with_limits_and_control(&mut rf, &opts, rvt::walker::WalkerLimits::default(), &control);
    let passes = native_document::take_passes();
    let mut events = BTreeMap::<&str, u64>::new();
    let mut walks = BTreeMap::<String, (u64,u128,u64)>::new();
    for e in &passes {
        *events.entry(e.kind).or_default() += 1;
        if matches!(e.kind, "extract"|"extract_graphs"|"definitions made") {
            let key = format!("{} {}:{} {}", e.kind, e.caller.file(),e.caller.line(),e.value_source.unwrap_or("-"));
            let entry = walks.entry(key).or_default();
            entry.0+=1;entry.1+=e.micros;
            entry.2=entry.2.saturating_add(e.inflated_bytes);
        }
    }
    let retained = passes.iter().rposition(|e|e.kind=="definitions retained for property consumers");
    let dropped_after_retention = retained.is_some_and(|i| passes.iter().skip(i+1).any(|e|e.kind=="definitions dropped"));
    if flag("--require-retention") {
        anyhow::ensure!(retained.is_some() && dropped_after_retention,
            "retention did not engage or no later drop recorded; not a positive mechanism test");
    }
    if flag("--cancel") {
        anyhow::ensure!(matches!(run, Err(Error::Cancelled)), "expected actual SavedGraphics cancellation");
    } else {
        anyhow::ensure!(run.is_ok(), "export failed");
    }
    println!("{}",serde_json::json!({"events":events,"walk_micros_bytes_by_caller":walks,
        "retained":retained.is_some(),"dropped_after_retention":dropped_after_retention,
        "cancel_requested":flag("--cancel"),"status":"passed","timing_scope":"source stage ledger, not complete CLI"}));
    Ok(())
}
