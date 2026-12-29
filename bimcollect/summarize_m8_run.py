#!/usr/bin/env python3
"""Public aggregate-only M8 result files; require a complete verified run."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("verified_run",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--historical-results",type=Path,required=True)
    p.add_argument("--binary-sha256",required=True)
    p.add_argument("--m7-commit",required=True)
    args=p.parse_args()
    data=json.loads(args.verified_run.read_text())
    assert data["all_passed"] and not data["errors"] and len(data["results"]) in (24,25)
    history=args.historical_results
    old=json.loads((history/"M7-RECOVERY-RESULTS.json").read_text())
    old_holdout=json.loads((history/"M7-HOLDOUTS-RESULTS.json").read_text())
    results=data["results"]
    scopes={"core":list(old["fixtures"]),"extra_r2025":list(old["extra_r2025_stair_room_fixture_regressions"]),
            "holdouts":list(old_holdout["pairs"]),
            "legacy2019":["walls-2019-function","walls-2019-parameters"],
            "office2027_extra":["rvt-holdout-office-2027"] if "rvt-holdout-office-2027" in results else []}
    assert set(results)==set(sum(scopes.values(),[]))
    def subset(ns):
        rows={}
        for name in ns:
            row=results[name]
            assert row["historical_default_identical"] and row["new_recoveries"]==row["new_verified"]
            rows[name]={**row,"new_methods":{k:v["added"] for k,v in row["new_methods"].items()},"new_verification_by_method":row["new_methods"]}
            rows[name].pop("name");rows[name].pop("mode")
        return rows
    core=subset(scopes["core"]);extra=subset(scopes["extra_r2025"])
    holdouts={k:subset(scopes[k]) for k in ("holdouts","legacy2019","office2027_extra")}
    methods={};supp=Counter()
    for row in core.values():
        for method,tally in row["recovery_methods"].items():
            methods.setdefault(method,Counter()).update(tally)
        for r in row["supplemental_review_methods"]:
            supp[r["method"],r["status"]]+=r["count"]
    def verification(rows):
        c=Counter()
        for row in rows.values():
            for tally in row["new_verification_by_method"].values():
                c.update(tally)
        assert c["added"]==c["geometry_verified"]+c["reference_verified"]
        return dict(c)
    all_scope={"core":core,"extra_r2025":extra,**holdouts}
    all_rows={n:r for values in all_scope.values() for n,r in values.items()}
    new_scope={k:verification(v) for k,v in all_scope.items()}
    new_scope["all_pairs"]=verification(all_rows)
    counts=Counter(data["scope"]["core"]["conventional_qto_counts"])
    prior=Counter(old["conventional_qto_counts"])
    denom=counts["within_1pct"]+counts["missing_candidate"]+counts["unmatched_reference_values"]+counts["outside_1pct"]+counts["class_mismatched_reference_values"]+counts["unit_mismatch"]+counts["reference_unresolved"]+counts["unmatched_reference_unresolved"]
    previous_denom=prior["within_1pct"]+prior["missing_candidate"]+prior["unmatched_reference_values"]+prior["outside_1pct"]+prior["class_mismatched_reference_values"]+prior["unit_mismatch"]+prior["reference_unresolved"]+prior["unmatched_reference_unresolved"]
    assert denom==previous_denom==45396
    core_summary={
        "base_stable_commit":args.m7_commit,
        "new_verification_by_scope":new_scope,
        "compiler":"Rust 1.101.0 locked ci default features, Linux x86_64; IfcOpenShell 0.9.0.post1",
        "source_date_epoch":946684800,
        "tested_binary_sha256":args.binary_sha256,
        "tested_pairs":len(all_rows),
        "all_historical_default_artifact_hashes_identical":True,
        "all_previous_opt_in_artifacts_reproduced":True,
        "all_prior_recoveries_preserved":True,
        "all_non_qto_geometry_graphs_equivalent":True,
        "all_new_independently_verified":True,
        "fixtures":core,
        "new_recovery_methods":data["scope"]["core"]["new_methods"],
        "total_recovery_methods":methods,
        "documented_reference_defects":data["scope"]["core"]["documented_reference_defects"],
        "conventional_qto_counts":dict(counts),
        "core_conventional_denominator":denom,
        "core_conventional_prior_within":prior["within_1pct"],
        "core_conventional_within":counts["within_1pct"],
        "core_conventional_percent":100*counts["within_1pct"]/denom,
        "supplemental_review_methods":[{"method":m,"status":s,"count":c} for (m,s),c in sorted(supp.items())],
        "extra_r2025_stair_room_fixture_regressions":extra,
        "additional_holdout_results":"M8-HOLDOUTS-RESULTS.json",
        "scope":data["scope"],
    }
    historical_controls=json.loads((history/"M7-2019-CONTROLS.json").read_text())
    sources={**old_holdout["sources"], **{"walls-2019-"+label:{"provenance":historical_controls["provenance_readme_url"],"license":historical_controls["license"],"inputs":row["source"]} for label,row in historical_controls["fixtures"].items()}}
    if scopes["office2027_extra"]:
        sources["rvt-holdout-office-2027"]="hemanth1986/rvt-holdout-models pinned b9499a43; separate office Revit 2027 native IFC4 export, CC BY 4.0 modelling, Autodesk template families excluded; source pins in research/holdout-models.tsv and tested baseline digests recorded."
    holdout_summary={
        "scope":"Original seven holdouts, two Revit 2019 controls, and optional separate 2027 office; unchanged core denominator.",
        "sources":sources,
        "tested_binary_sha256":args.binary_sha256,
        "all_default_artifacts_identical":True,
        "all_non_qto_geometry_graphs_equivalent":True,
        "all_prior_recoveries_preserved":True,
        "all_new_independently_verified":True,
        "pairs":{n:r for vals in holdouts.values() for n,r in vals.items()},
        "new_verification":{k:new_scope[k] for k in holdouts},
        "2015_separate_tag_compatibility_audit":old_holdout["2015_separate_tag_compatibility_audit"],
    }
    args.output.mkdir(parents=True,exist_ok=True)
    for name,d in (("M8-RECOVERY-RESULTS.json",core_summary),("M8-HOLDOUTS-RESULTS.json",holdout_summary)):
        (args.output/name).write_text(json.dumps(d,indent=2)+"\n")
    print(json.dumps({"new_verification_by_scope":new_scope,"core_before":prior["within_1pct"],"core_after":counts["within_1pct"],"denominator":denom,"percent":100*counts["within_1pct"]/denom},indent=2))

if __name__=="__main__":
    main()
