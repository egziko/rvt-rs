#!/usr/bin/env python3
"""M12 missing-only legacy quantity gate against the exact M11 25-pair pins.

All default conversions and non-target opt-in artifacts must be byte exact.
Only eight predeclared missing standard Qto (two 2019 walls in each control)
may change the opt-in IFC/takeoff; an exact actual M11 baseline reconstruction
plus independent same-save native IFC quantity and geometric cap/solid proof
are required. No geometry changes or unrelated review rows admitted.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import sys

import run_m9_regression as m9
from run_m11_opening_regression import convert
from audit_m12_legacy_mitre import APPROVED, audit

BASE_MANIFEST = "1023e130f4b2b72b104ee2a19c5e756e8e602d81563b70e648f9cc8ce73eb31f"
BASE_BINARY = "bd28687ae18ef82851bde8904703ef1f7de9da02f7f2252b712a39534a51fecb"


def require(value, message):
    if not value:
        raise ValueError(message)


def configure(fixture_root, manifest):
    require(__debug__, "Assertions required for fixture pins")
    require(m9.digest(manifest)==BASE_MANIFEST,"M11 public aggregate hash drift")
    d=json.loads(manifest.read_text())
    require(d["candidate_binary_sha256"]==BASE_BINARY and d["source_date_epoch"]==946684800,"M11 producing binary/time drift")
    require(d["verified_same_save_fixture_pairs"]==len(d["fixtures"])==25 and d["all_prior_standard_quantities_and_geometry_exact"] and d["candidate_on_exact_artifacts"]==d["candidate_off_exact_artifacts"]==75,"M11 baseline is not exact")
    require(set(APPROVED)<=d["fixtures"].keys(),"Missing designated controls")
    m9.BASE=fixture_root.resolve(); m9.HISTORIC=d["fixtures"]
    for name,row in d["fixtures"].items():
        require(set(row["artifact_sha256"])=={"off","on"},f"{name}: pin mode drift")
        for mode in ("off","on"):
            require(set(row["artifact_sha256"][mode])==set(m9.FILES),f"{name}: incomplete prior artifact pin")
        m9.verify_pin(name)
    return d


def run_one(args,name,row):
    source,ref=m9.verify_pin(name)
    expected=row["artifact_sha256"]
    result={"fixture_pin":row["fixture_pin"],"artifact_sha256":{},"strict_m12_delta":None}
    for mode in ("off","on"):
        directory=args.output_root/("candidate-"+mode)/name
        measured=convert(args.binary,args.binary_sha,source,directory,mode=="on")
        result["artifact_sha256"][mode]=measured
        if mode=="off" or name not in APPROVED:
            require(measured==expected[mode],f"{name}: unapproved {mode} artifact drift")
            continue
        require(measured["diagnostics.json"]==expected["on"]["diagnostics.json"],f"{name}: opt-in diagnostics drift")
        prior=args.output_root/"verified-m11-on"/name
        measured_prior=convert(args.baseline,args.baseline_sha,source,prior,True)
        require(measured_prior==expected["on"],f"{name}: actual prior artifact hash mismatch")
        result["strict_m12_delta"]=audit(name,prior,directory,ref)
        require(result["strict_m12_delta"]["added"]==result["strict_m12_delta"]["reference_verified"]==4,f"{name}: incomplete actual approved additions")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture_root",type=Path)
    p.add_argument("--manifest",type=Path,default=Path(__file__).resolve().parent/"benchmark-results/M11-OPENING-PUBLIC-RESULTS.json")
    p.add_argument("--check-inputs",action="store_true")
    p.add_argument("--binary",type=Path)
    p.add_argument("--baseline",type=Path)
    p.add_argument("--output-root",type=Path)
    p.add_argument("--jobs",type=int,choices=(1,2),default=1)
    args=p.parse_args()
    d=configure(args.fixture_root,args.manifest)
    if args.check_inputs:
        print(json.dumps({"verified_same_save_fixture_pairs":25,"m11_manifest_sha256":BASE_MANIFEST},sort_keys=True))
        return
    require(args.binary is not None and args.baseline is not None and args.output_root is not None,"--binary --baseline --output-root required")
    args.binary=args.binary.resolve(); args.baseline=args.baseline.resolve(); args.output_root=args.output_root.resolve()
    args.binary_sha=m9.digest(args.binary); args.baseline_sha=m9.digest(args.baseline)
    require(args.baseline_sha==BASE_BINARY,"unverified M11 baseline executable")
    args.output_root.mkdir(parents=True,exist_ok=True)
    results={}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={pool.submit(run_one,args,name,row):name for name,row in d["fixtures"].items()}
        for f in as_completed(futures):
            name=futures[f];results[name]=f.result()
            print(f"{name}: passed",file=sys.stderr,flush=True)
    require(len(results)==25,"incomplete public regression")
    changed={name:row["strict_m12_delta"] for name,row in results.items() if row["strict_m12_delta"]}
    off_exact=sum(sum(v==d["fixtures"][name]["artifact_sha256"]["off"][f] for f,v in row["artifact_sha256"]["off"].items()) for name,row in results.items())
    on_exact=sum(sum(v==d["fixtures"][name]["artifact_sha256"]["on"][f] for f,v in row["artifact_sha256"]["on"].items()) for name,row in results.items())
    require(set(changed)==set(APPROVED) and off_exact==75 and on_exact==71,"artifact count/scope mismatch")
    require(sum(a["reference_verified"] for a in changed.values())==8,"exact eight approved additions missing")
    summary={"m11_manifest_sha256":BASE_MANIFEST,"m11_binary_sha256":BASE_BINARY,"candidate_binary_sha256":args.binary_sha,"source_date_epoch":946684800,"verified_same_save_fixture_pairs":len(results),"candidate_off_exact_artifacts":off_exact,"candidate_on_exact_artifacts":on_exact,"candidate_on_exact_diagnostics":25,"prior_non_qto_geometry_and_dimensional_quantities_preserved":True,"new_standard_qto_reference_verified":8,"approved_2019_mitre_deltas":changed,"fixtures":results}
    (args.output_root/"M12-LEGACY-MITRE-PUBLIC-RESULTS.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in summary.items() if k!="fixtures"},sort_keys=True))

if __name__=="__main__":
    main()
