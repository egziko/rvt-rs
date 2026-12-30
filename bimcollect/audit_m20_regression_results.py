#!/usr/bin/env python3
"""Verify actual generated M20 control artifacts and aggregate counts only."""
import argparse,json
from collections import Counter
from pathlib import Path
from audit_m20_default_controls import (require,sha,ARTIFACTS,EXPECTED_MODELS,
    manifest,verify_artifacts,performance)

def checked_default(path,pins,expected_sha=None,all_seven=False,require_negatives=False):
    x=json.loads((path/"results.json").read_text())
    require(x.get("complete") is True and x["historical_manifest_sha256"]==pins[0],"incomplete or wrong historical manifest")
    if all_seven:require(set(x["models"])==EXPECTED_MODELS,"not all seven pinned controls")
    require(set(x["models"])==set(x["source_fixture_sha256"]),"wrong model pin scope")
    for m in x["models"]:
        require(x["source_fixture_sha256"][m]==pins[1][m]["source_public_rvt"]["sha256"],"source pin mismatch")
    for lane,h in x["binary_sha256"].items():
        require(sha(path/("binary-"+lane))==h,"binary snapshot changed")
    if expected_sha:require(x["binary_sha256"].get("candidate")==expected_sha,"candidate SHA mismatch")
    counts=Counter((r["model"],r["repeat"],r["lane"]) for r in x["runs"])
    require(set(counts.values())=={1} and set(counts)=={
        (m,i,k) for m in x["models"] for i in range(1,x["repeats"]+1) for k in x["binary_sha256"]},
        "missing duplicate or unexpected ordinary runs")
    for r in x["runs"]:
        m=r["model"];d=path/f"{m}-{r['repeat']}-{r['lane']}"
        require(r["exit_code"]==0 and r["exact_historical_artifacts"] is True
                and r["artifact_sha256"]==verify_artifacts(d,pins[1][m]["baseline_and_instrumented_artifact_sha256"]),
                "actual control artifact mismatch")
    n=x["negative_controls"]
    if require_negatives:
        require({r["case"] for r in n}=={
            "missing-selected-office-id","duplicate-selected-office-id","wrong-model-selected-ids",
            "selected-with-recover-quantities","wrong-release-selected-ids"} and len(n)==5,
            "missing exact negative test scope")
    for y in n:
        require(y["exit_code"]!=0 and y["rejected_before_ifc"] is True
                and not (path/y["case"]/"model.ifc").exists(),"actual invalid request created IFC")
    require(x["ordinary_runs"]==len(counts) and x["exact_historical_artifacts"]==4*len(counts),
            "aggregate ordinary run count mismatch")
    x["performance"]=performance(x["runs"])
    return x

def checked_flowbim(path,expected_sha):
    x=json.loads((path/"results.json").read_text())
    require(x["candidate_binary_sha256"]==expected_sha
            and sha(path/"binary-candidate")==expected_sha
            and sha(path/"binary-baseline")==x["baseline_binary_sha256"],"wrong actual compatibility binary")
    require(x["source_rvt_sha256"]=="eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654"
            and x["same_save_reference_sha256"]=="c9e2986c0f349b3aee0973a15d598c9fc82955e0b4d75b4e8ff99808be767342",
            "wrong 2026 public source/reference pin")
    require(x["requested_review_count"]==13 and x["absent_requested_ids"]==1 and
            x["prior_outcomes"]=={"actual_recovered_review_bodies":11,"actual_refused_known_bodies":1,
                                  "products_exact":180,"quantity_associations_exact":108},"prior 2026 exact scope drift")
    require(set(x["actual_runs"])=={"baseline_off","baseline_on","candidate_off","candidate_on"},"incomplete old-review matrix")
    for lane in ("off","on"):
        a=x["actual_runs"]["baseline_"+lane];b=x["actual_runs"]["candidate_"+lane]
        require(a["exit_code"]==b["exit_code"]==0
                and a["artifact_sha256"]==b["artifact_sha256"],"old/new compatibility hashes changed")
        for k,r in (("baseline",a),("candidate",b)):
            require(verify_artifacts(path/f"{k}-{lane}",r["artifact_sha256"])==r["artifact_sha256"],
                    "compatibility artifacts changed")
    require(x["exact_old_vs_new_artifacts"]==8,"actual 2026 A/B artifact count")
    return x

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--candidate-binary",type=Path,required=True)
    p.add_argument("--default",type=Path,required=True)
    p.add_argument("--flowbim",type=Path,required=True)
    p.add_argument("--paired",type=Path)
    a=p.parse_args()
    expected=sha(a.candidate_binary);pins=(sha(a.manifest),manifest(a.manifest))
    x=checked_default(a.default,pins,expected,True,True)
    f=checked_flowbim(a.flowbim,expected)
    out={"schema_version":1,"candidate_binary_sha256":expected,
         "actual_ordinary_models":len(x["models"]),"actual_ordinary_historical_artifacts":x["exact_historical_artifacts"],
         "actual_invalid_invocations_refused_before_ifc":len(x["negative_controls"]),
         "prior_2026_existing_review_compatibility_artifacts_exact":8,
         "prior_2026_existing_review_bodies_preserved":11,"default_matrix":x,"prior_2026_compatibility":f}
    if a.paired:out["paired_default_performance"]=checked_default(a.paired,pins,expected)
    print(json.dumps(out,indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
