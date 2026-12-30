#!/usr/bin/env python3
"""Local-only Revit 2026 earlier M12 opt-in compatibility control.

The FlowBIM public download has no redistribution license. Actual IDs,
geometry/reference and selected output artifacts remain local. Aggregate
counts/hashes only. Preserve previous ordinary and explicitly selected
pure-faceted behavior byte-for-byte; this lane is independent of M20's
selected 2024 analytic recovery.
"""
import argparse
import json
import shutil
from pathlib import Path
from audit_m20_default_controls import require,sha,invoke,args_for,review_args,clean_env,ARTIFACTS
import audit_m12_faceted_lab as old
import ifcopenshell

RVT_SHA="eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654"
REF_SHA="c9e2986c0f349b3aee0973a15d598c9fc82955e0b4d75b4e8ff99808be767342"

def export(binary,rvt,dest,extra=()):
    metrics=invoke(args_for(binary,rvt,False,extra),dest,clean_env())
    require(metrics["exit_code"]==0,"actual previous M12 CLI compatibility conversion failed")
    return {**metrics,"artifact_sha256":{n:sha(dest/n) for n in ARTIFACTS}}

def outcomes(before,after,selected,negative):
    # Identity/value exactness from the prior oracle. This check is not a new
    # reference geometry validation: the comparison to the previous actual
    # native review output is exact at the complete artifact level.
    a=old.snapshot(before);b=old.snapshot(after)
    tags=old.scope_guid(a,set(selected)|set(negative))
    changed=set()
    for i,g in tags.items():
        if b["products"][g]["repr"]!=a["products"][g]["repr"]:changed.add(i)
    require(changed==set(selected),"previous M12 exact selected outcome count drift")
    require(all(old.wrapped(b["review"][tags[t]]["BodySource"])==old.REVIEW for t in selected),
            "prior faceted review status changed")
    require(set(a["products"])==set(b["products"]),"prior product census drift")
    require(all(a["products"][g]["meta"]==b["products"][g]["meta"]
                and a["products"][g]["placement"]==b["products"][g]["placement"]
                for g in a["products"]),"prior identities/metadata/placement drift")
    require(all(a["products"][g]["repr"]==b["products"][g]["repr"]
                for g in a["products"] if g not in {tags[t] for t in selected}),"unrelated geometry drift")
    require(all(a[k]==b[k] for k in ("qs","allqs","relations","types","context")),
            "prior quantity/relationship/type/unit graph changed")
    return {"actual_recovered_review_bodies":len(changed),"actual_refused_known_bodies":len(negative),
            "products_exact":len(a["products"]),"quantity_associations_exact":len(a["qs"])}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("rvt","reference","baseline","output"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--candidate",type=Path)
    a=p.parse_args(); rvt=a.rvt.resolve();ref=a.reference.resolve()
    require(sha(rvt)==RVT_SHA and sha(ref)==REF_SHA,"FlowBIM pins mismatch")
    out=a.output;out.mkdir(parents=True,exist_ok=False)
    prior_bin=(out/"binary-baseline").resolve();prior_hash=sha(a.baseline)
    shutil.copy2(a.baseline,prior_bin)
    require(sha(prior_bin)==prior_hash and sha(a.baseline)==prior_hash,"prior binary changed while snapshotting")
    candidate_bin=None
    if a.candidate:
        candidate_bin=(out/"binary-candidate").resolve();candidate_hash=sha(a.candidate)
        shutil.copy2(a.candidate,candidate_bin)
        require(sha(candidate_bin)==candidate_hash and sha(a.candidate)==candidate_hash,"candidate binary changed while snapshotting")
    rows={}
    rows["baseline_off"]=export(prior_bin,rvt,out/"baseline-off")
    require(rows["baseline_off"]["artifact_sha256"]["model.ifc"]=="308fe572f09e1b2df3525ef3dcae99e752bb801be3bd7b03208d2a7b005e67d4","prior M12 historical ordinary IFC drift")
    selected,negative=old.discover_flowbim_targets(out/"baseline-off"/"model.ifc",ref)
    # Unknown ID must be absent in the candidate baseline product universe.
    absent=999_999_999_999
    f=ifcopenshell.open(str(out/"baseline-off"/"model.ifc"))
    require(all(str(getattr(x,"Tag",""))!=str(absent) for x in f.by_type("IfcElement")),
            "unexpected chosen absent ID")
    del f
    ids=sorted(selected|negative|{absent})
    rows["baseline_on"]=export(prior_bin,rvt,out/"baseline-on",review_args(ids))
    require(rows["baseline_on"]["artifact_sha256"]["model.ifc"]=="98b2c6dcbdb5a95becc583acb53882f0977445d30bd8c8d2c857a0ccb9ead078","prior M12 historical selected IFC drift")
    prior=outcomes(out/"baseline-off"/"model.ifc",out/"baseline-on"/"model.ifc",selected,negative)
    if a.candidate:
        rows["candidate_off"]=export(candidate_bin,rvt,out/"candidate-off")
        rows["candidate_on"]=export(candidate_bin,rvt,out/"candidate-on",review_args(ids))
        for lane in ("off","on"):
            require(rows["baseline_"+lane]["artifact_sha256"]==rows["candidate_"+lane]["artifact_sha256"],
                    "prior 2026 route not byte-exact: "+lane)
    result={"schema_version":1,"source_rvt_sha256":RVT_SHA,"same_save_reference_sha256":REF_SHA,
            "saved_release":2026,"requested_review_count":len(ids),
            "absent_requested_ids":1,"prior_outcomes":prior,
            "exact_old_vs_new_artifacts":8 if a.candidate else 0,"actual_runs":rows,
            "baseline_binary_sha256":sha(prior_bin)}
    if a.candidate:result["candidate_binary_sha256"]=sha(candidate_bin)
    (out/"results.json").write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
