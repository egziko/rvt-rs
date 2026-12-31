use rvt::control::{CancelToken, Stage, WalkerControl};
use rvt::ifc::{ExportOptions, ExportQualityMode, ExportRun, run_export_with_limits_and_control};
use rvt::research::native_document::{self, PassEntry};
use rvt::{Error, RevitFile};
use std::collections::BTreeMap;

fn run(file: &mut RevitFile, options: &ExportOptions, cancel: bool) -> (rvt::Result<ExportRun>,Vec<PassEntry>) {
    let token=CancelToken::new();
    let mut ctrl=WalkerControl::new().with_cancel(token.clone());
    if cancel { ctrl=ctrl.with_progress(move |event| if event.stage==Stage::SavedGraphics {token.cancel()}); }
    native_document::record_passes();
    let result=run_export_with_limits_and_control(file,options,rvt::walker::WalkerLimits::default(),&ctrl);
    (result,native_document::take_passes())
}
fn inspect(events: &[PassEntry]) -> serde_json::Value {
    let mut counts=BTreeMap::<&str,u64>::new();
    for e in events { *counts.entry(e.kind).or_default() +=1; }
    let idx=events.iter().rposition(|e|e.kind=="definitions retained for property consumers");
    let retained=idx.is_some();
    let dropped=idx.is_some_and(|i|events.iter().skip(i+1).any(|e|e.kind=="definitions dropped"));
    let definition_events=events.iter().filter(|e|e.kind.starts_with("definitions")).map(|e|e.kind).collect::<Vec<_>>();
    serde_json::json!({"counts":counts,"retained":retained,"dropped":dropped,"definition_events":definition_events})
}
fn main()->anyhow::Result<()> {
    let a:Vec<String>=std::env::args().collect();
    anyhow::ensure!(a.len()==2,"source required");
    let opts=ExportOptions::default().with_mode(ExportQualityMode::Geometry)
        .with_revit_property_sets(true).with_revit_set_placement(true)
        .with_bimcollect_takeoff(true).with_recover_quantities(false)
        .with_element_provenance(true).with_export_decisions(true);
    let open=||RevitFile::open_with_limits(&a[1],rvt::cli::open_limits(None,None,false));
    let mut file=open()?;
    let (cancel,e0)=run(&mut file,&opts,true);
    anyhow::ensure!(matches!(cancel,Err(Error::Cancelled)),"cancel not observed");
    let (after,e1)=run(&mut file,&opts,false);
    let after=after?;
    let (second,e2)=run(&mut file,&opts,false);
    let second=second?;
    let mut fresh=open()?;
    let (gold,e3)=run(&mut fresh,&opts,false);
    let gold=gold?;
    let same=|a:&ExportRun,b:&ExportRun|->anyhow::Result<serde_json::Value> {
        Ok(serde_json::json!({
            "model":serde_json::to_vec(&a.model)?==serde_json::to_vec(&b.model)?,
            "diagnostics":serde_json::to_vec(&a.diagnostics)?==serde_json::to_vec(&b.diagnostics)?,
            "takeoff":serde_json::to_vec(&a.takeoff_report)?==serde_json::to_vec(&b.takeoff_report)?,
        }))
    };
    let after_eq=same(&after,&gold)?;
    let second_eq=same(&second,&gold)?;
    let all_passed=[&e0,&e1,&e2,&e3].iter().all(|es|inspect(es)["retained"]==true&&inspect(es)["dropped"]==true)&&after_eq.as_object().unwrap().values().all(|v|v==true)&&second_eq.as_object().unwrap().values().all(|v|v==true);
    println!("{}",serde_json::json!({"cancel_result":inspect(&e0),"after_cancel":inspect(&e1),"after_success":inspect(&e2),"fresh":inspect(&e3),"after_cancel_vs_fresh":after_eq,"after_success_vs_fresh":second_eq,"all_passed":all_passed}));
    Ok(())
}
