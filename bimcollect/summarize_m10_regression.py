#!/usr/bin/env python3
"""Construct a public-only M10 aggregate from complete actual final CLI gates."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path

from run_m10_regression import M9_SHA, M9_REPORT_SHA, require, m9, verify_stamped_artifacts

BASELINE_COMMIT = "62584722a49ff4c3e6bdd806b227aced90f509e6"

def complete(path):
    d=json.loads(path.read_text())
    require(d["all_25_passed"] and d["all_selected_passed"] and
            len(d["results"])==25 and not d["errors"] and not d["missing_approved"],
            f"Incomplete final gate: {path.name}")
    return d

def summarize(args):
    root=args.fixture_root
    hist=args.historical_results
    m9pin=hist/"M9-VIEW-RESULTS.json"
    require(m9.digest(m9pin)==M9_REPORT_SHA,"M9 aggregate pin mismatch")
    m9data=json.loads(m9pin.read_text())
    require(m9data["quantity_candidate_binary_sha256"]==M9_SHA,"Wrong M9 binary")
    baseline=m9data["quantity_artifacts"]
    off=complete(root/"m10-convert-candidate-off.json")["results"]
    on=complete(root/"m10-convert-candidate-on.json")["results"]
    prior=complete(root/"m10-audit-prior-on.json")["results"]
    audited=complete(root/"m10-audit-candidate-on.json")["results"]
    require(off.keys()==on.keys()==prior.keys()==audited.keys()==baseline.keys(),"Fixture mismatch")
    candidate_sha=m9.digest(args.candidate_binary)
    require(candidate_sha==args.expected_candidate_sha256,"Candidate binary pin mismatch")
    approved=json.loads(args.approved.read_text())
    require(approved.keys()<=baseline.keys(), "Unknown approved fixture")
    rows={}
    exact_off=exact_on=0
    verified=added=preserved=0
    for name, historical in baseline.items():
        expected=historical["artifact_sha256"]
        default=off[name]["artifact_sha256"]
        opted=on[name]["artifact_sha256"]
        checked=audited[name]
        require(default==expected["off"]==prior[name]["artifact_sha256"]["off"],
                f"{name}: default bytes drift")
        require(prior[name]["artifact_sha256"]["on"]==expected["on"],
                f"{name}: prior opt-in bytes drift")
        require(opted["diagnostics.json"]==expected["on"]["diagnostics.json"],
                f"{name}: diagnostics drift")
        require(checked["artifact_sha256"]=={"off":default,"on":opted},
                f"{name}: audited artifact mismatch")
        require(checked["fixture_pin"]==historical["fixture_pin"]==prior[name]["fixture_pin"],
                f"{name}: fixture pin mismatch")
        verify_stamped_artifacts(root/"prior-on"/name,expected["on"],M9_SHA)
        for mode, expected_bytes in (("candidate-off",default),("candidate-on",opted)):
            verify_stamped_artifacts(root/mode/name,expected_bytes,candidate_sha)
        changed=sum(opted[f]!=expected["on"][f] for f in m9.FILES)
        exact_off+=3
        exact_on+=3-changed
        extension=checked["strict_report_extension"]
        approved_count=len(approved.get(name,[]))
        require(checked["new_recoveries"]==checked["new_verified"]==
                extension["added"]==approved_count and not extension["missing_approved"],
                f"{name}: approved verification count mismatch")
        require(checked["previous_recoveries_preserved"]==extension["old_recovery_rows_preserved"],
                f"{name}: prior recovery preservation count mismatch")
        require(checked["historical_default_identical"],f"{name}: default audit failed")
        added+=checked["new_recoveries"]
        verified+=checked["new_verified"]
        preserved+=checked["previous_recoveries_preserved"]
        rows[name]={k:checked[k] for k in ("fixture_pin","artifact_sha256","prior_artifact_sha256",
                    "geometry_graph_counts","specialized_geometry","new_methods","new_recoveries",
                    "new_verified","recovery_methods","previous_recoveries_preserved",
                    "strict_report_extension","conventional_qto_counts","prior_conventional_qto_counts",
                    "documented_reference_defects","reference_dimensional_qto_oracle",
                    "conventional_qto_by_field","supplemental_review_methods")}
    require(verified==added==sum(len(v) for v in approved.values()),"Approved aggregate count mismatch")
    core=json.loads((hist/"M8-RECOVERY-RESULTS.json").read_text())
    holdouts=json.loads((hist/"M8-HOLDOUTS-RESULTS.json").read_text())
    scopes={
        "core":list(core["fixtures"]),
        "extra_r2025":list(core["extra_r2025_stair_room_fixture_regressions"]),
        "legacy2019":[k for k in holdouts["pairs"] if k.startswith("walls-2019-")],
        "office2027_extra":["rvt-holdout-office-2027"],
        "holdouts":[k for k in holdouts["pairs"] if not k.startswith("walls-2019-") and k!="rvt-holdout-office-2027"],
        "all_pairs":list(rows),
    }
    group={}
    for scope,names in scopes.items():
        before,after,methods,defects=Counter(),Counter(),Counter(),Counter()
        for n in names:
            row=rows[n]
            before.update(row["prior_conventional_qto_counts"])
            after.update(row["conventional_qto_counts"])
            defects.update(row["documented_reference_defects"])
            methods.update({k:v["added"] for k,v in row["new_methods"].items()})
        group[scope]={"tested_pairs":len(names),"prior_conventional_qto_counts":dict(before),
                      "conventional_qto_counts":dict(after),"new_methods":dict(methods),
                      "newly_verified":sum(methods.values()),"documented_reference_defects":dict(defects)}
    return {
        "baseline_commit":BASELINE_COMMIT,
        "canonical_m9_binary_sha256":M9_SHA,
        "m9_result_aggregate_sha256":M9_REPORT_SHA,
        "candidate_binary_sha256":candidate_sha,
        "approval_manifest_sha256":m9.digest(args.approved),
        "compiler":"Rust 1.101.0 locked ci default features, Linux x86_64; IfcOpenShell 0.9.0.post1",
        "source_date_epoch":946684800,
        "tested_pairs":len(rows),
        "prior_on_audit_method":"canonical M9 actual prior-on conversion; actual candidate-off equivalent canonical M9 default bytes; independent same-save reference and non-Qto audit",
        "prior_off_baseline_rerun":False,
        "prior_audit_candidate_off_binary_sha256":sorted({r["candidate_off_executable_sha256"] for r in prior.values()}),
        "prior_on_actual_artifact_hashes_exact":75,
        "candidate_off_actual_artifact_hashes_exact":exact_off,
        "candidate_on_actual_artifact_hashes_exact":exact_on,
        "candidate_on_diagnostics_exact":25,
        "all_historical_defaults_identical":True,
        "all_prior_qto_recovery_review_evidence_preserved":True,
        "all_non_qto_geometry_graphs_equivalent":True,
        "new_recoveries":added,
        "new_independently_verified":verified,
        "prior_recovery_rows_preserved":preserved,
        "scope":group,
        "fixtures":rows,
    }

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture-root",type=Path,required=True)
    p.add_argument("--historical-results",type=Path,required=True)
    p.add_argument("--candidate-binary",type=Path,required=True)
    p.add_argument("--expected-candidate-sha256",required=True)
    p.add_argument("--approved",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    result=summarize(args)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:result[k] for k in ("candidate_binary_sha256","tested_pairs","candidate_off_actual_artifact_hashes_exact","candidate_on_actual_artifact_hashes_exact","new_recoveries","new_independently_verified","prior_recovery_rows_preserved","scope")},indent=2))
if __name__=="__main__":
    main()
