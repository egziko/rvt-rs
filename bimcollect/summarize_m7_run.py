#!/usr/bin/env python3
"""Public aggregate-only M7 results from the verified local runner."""
import argparse
from collections import Counter
import json
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("run",type=Path)
p.add_argument("fixture_manifest",type=Path)
p.add_argument("output",type=Path)
p.add_argument("--historical-results",type=Path,required=True)
p.add_argument("--binary-sha256",required=True)
p.add_argument("--m6-commit",required=True)
args=p.parse_args()
data=json.loads(args.run.read_text())
assert data["all_passed"] and not data["errors"] and len(data["results"])==22
manifest=json.loads(args.fixture_manifest.read_text())
assert manifest.keys()==data["results"].keys()
history=args.historical_results.resolve()
prior=json.loads((history/"M6-RECOVERY-RESULTS.json").read_text())
old_holdout=json.loads((history/"M6-HOLDOUTS-RESULTS.json").read_text())
results=data["results"]
def subset(names):
    rows={}
    for name in names:
        x=results[name]
        rows[name]={**x,"new_methods":{k:v["added"] for k,v in x["new_methods"].items()},"new_verification_by_method":x["new_methods"],"fixture_pin":manifest[name]}
        rows[name].pop("name");rows[name].pop("mode")
    return rows
core=subset(prior["fixtures"])
extra=subset(prior["extra_r2025_stair_room_fixture_regressions"])
holdout=subset(old_holdout["pairs"])
methods={}
supp=Counter()
for row in core.values():
    for method,tally in row["recovery_methods"].items():
        methods.setdefault(method,Counter()).update(tally)
    for r in row["supplemental_review_methods"]:
        supp[r["method"],r["status"]]+=r["count"]
def verification_totals(rows):
    c=Counter()
    for row in rows.values():
        for tally in row["new_verification_by_method"].values():
            c.update(tally)
    return dict(c)
core_verification=verification_totals(core)
extra_verification=verification_totals(extra)
holdout_verification=verification_totals(holdout)
all_verification=verification_totals({**core,**extra,**holdout})
assert all_verification.get("added",0) == all_verification.get("geometry_verified",0)+all_verification.get("reference_verified",0)
core_summary={
    "base_stable_commit":args.m6_commit,
    "new_verification_by_scope":{"core":core_verification,"extra_r2025":extra_verification,
                                 "holdouts":holdout_verification,"all_22":all_verification},
    "compiler":"Rust 1.101.0 locked ci default features, Linux x86_64; IfcOpenShell 0.9.0.post1",
    "source_date_epoch":946684800,
    "tested_binary_sha256":args.binary_sha256,
    "all_historical_default_artifact_hashes_identical":True,
    "all_previous_opt_in_artifacts_reproduced":True,
    "all_prior_recoveries_preserved":True,
    "all_non_qto_geometry_graphs_equivalent":True,
    "all_22_default_artifact_hashes_exact":True,
    "all_22_non_qto_graphs_and_previous_recoveries_preserved":True,
    "all_22_new_verified":True,
    "fixtures":core,
    "new_recovery_methods":data["scope"]["core"]["new_methods"],
    "total_recovery_methods":methods,
    "documented_reference_defects":data["scope"]["core"]["documented_reference_defects"],
    "conventional_qto_counts":data["scope"]["core"]["conventional_qto_counts"],
    "supplemental_review_methods":[{"method":m,"status":s,"count":c} for (m,s),c in sorted(supp.items())],
    "extra_r2025_stair_room_fixture_regressions":extra,
    "additional_holdout_results":"M7-HOLDOUTS-RESULTS.json",
    "scope":data["scope"],
}
holdout_summary={
    "scope":"Seven holdouts from M6, separately counted; 2019 extension reported separately.",
    "sources":old_holdout["sources"],
    "tested_binary_sha256":args.binary_sha256,
    "all_default_artifacts_identical":True,
    "all_non_qto_geometry_graphs_equivalent":True,
    "all_prior_recoveries_preserved":True,
    "all_new_independently_verified":True,
    "pairs":holdout,
    "new_verification":holdout_verification,
    "2015_separate_tag_compatibility_audit":old_holdout["2015_separate_tag_compatibility_audit"]
}
args.output.mkdir(parents=True,exist_ok=True)
for name,d in [("M7-RECOVERY-RESULTS.json",core_summary),("M7-HOLDOUTS-RESULTS.json",holdout_summary)]:
    (args.output/name).write_text(json.dumps(d,indent=2)+"\n")
