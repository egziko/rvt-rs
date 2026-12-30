#!/usr/bin/env python3
"""M13 strict 25-pair canonical public quantity gate against committed M12.

All default artifacts, and every non-target opt-in artifact, must match the
M12 hashes. The only target is the actual 2022 house in this historical suite
(2022 office and RE612 have their own pinned audits). Its canonical prior-on
artifacts must be reconstructed byte-exactly with the supplied M12 executable
even if the executable was rebuilt from the full M12 source. All additions
must be the independently attested room promotions or exact preapproved
opening/wall owner keys passed in a separate manifest, and match the typed
same-save native IFC. No report, quantity, geometry, or diagnostic drift is
permitted apart from the narrowly justified new Qto set entity count.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
import json
import math
from pathlib import Path
import subprocess
import sys

import ifcopenshell
import run_m9_regression as m9
from run_m11_opening_regression import convert
from run_m10_regression import approval_key, read_approved, report_extension
from quantity_oracle import dimensional_qtos, project_units
from verify_recovery_geometry import signatures
from verify_takeoff import elements
from audit_m13_legacy_room_quantities import check as room_check, METHOD_AREA, METHOD_VOLUME, FIELDS, APPROVED_ROOM_IDS, WITHHELD_ROOM_IDS

BASE_MANIFEST = "b9edcbc18d9546a79308e50ebb95c526947d9ca987cb609d0490de6f7ab1ff74"
HISTORIC_BINARY = "6685d4609736343d96527e5f54c8fe968c88cfa58a712c4d05eb82f16627df2f"
TARGET = "rvt-holdout-2022"


def require(value, msg):
    if not value:
        raise ValueError(msg)


def load(path):
    return json.loads(path.read_text())


def configure(root, manifest):
    require(__debug__, "Assertions required for pinned input verification")
    require(m9.digest(manifest) == BASE_MANIFEST, "M12 aggregate pin drift")
    data = load(manifest)
    require(data["candidate_binary_sha256"] == HISTORIC_BINARY and data["source_date_epoch"] == 946684800, "M12 producing binary/time pin drift")
    require(data["verified_same_save_fixture_pairs"] == len(data["fixtures"]) == 25, "M12 fixture count drift")
    require(data["candidate_off_exact_artifacts"] == 75 and data["candidate_on_exact_diagnostics"] == 25
            and data["prior_non_qto_geometry_and_dimensional_quantities_preserved"] is True, "M12 prior baseline not independently accepted")
    require(TARGET in data["fixtures"], "Missing targeted same-save reference")
    m9.BASE = root.resolve()
    m9.HISTORIC = data["fixtures"]
    for name, row in data["fixtures"].items():
        require(set(row["artifact_sha256"]) == {"off", "on"} and all(set(row["artifact_sha256"][mode]) == set(m9.FILES) for mode in ("off", "on")), "Incomplete pinned artifacts")
        m9.verify_pin(name)
    return data


def room_approvals(prior_report, room_name="house22"):
    # Previous exact room witness, checked independently before this call.
    rows = [r for r in prior_report.get("supplemental_review_quantities", []) if r["ifc_class"] == "IFCSPACE" and r["field"] in FIELDS]
    require(len(rows) == 16, "Incomplete previous room review cohort")
    require(len({approval_key(r) for r in rows}) == 16, "Duplicate room approvals")
    require({r["element_id"] for r in rows} == APPROVED_ROOM_IDS[room_name] | WITHHELD_ROOM_IDS[room_name], "Frozen source approval IDs differ")
    approved = {approval_key({**r, "method": METHOD_VOLUME if r["field"] == "GrossVolume" else METHOD_AREA}) for r in rows if r["element_id"] in APPROVED_ROOM_IDS[room_name]}
    require(len(approved) == 4 * len(APPROVED_ROOM_IDS[room_name]), "Incomplete six-face room approvals")
    return approved


def close(a,b):
    return math.isclose(a,b,rel_tol=1e-6,abs_tol=5.1e-7)


def occurrence_qto_set_counts(model, prod):
    counts = Counter()
    for rel in getattr(prod,"IsDefinedBy",()) or ():
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        definitions=rel.RelatingPropertyDefinition
        if not isinstance(definitions,(tuple,list)):
            definitions=[definitions]
        for definition in definitions:
            if definition is not None and definition.is_a("IfcElementQuantity"):
                counts[definition.Name] += 1
    return counts


def diagnostic_delta(prior, candidate, new_set_count):
    # Preserve every field except the exact internal IfcModel entity count
    # added when a previously absent occurrence Qto set is created.
    p=json.loads(json.dumps(prior))
    c=json.loads(json.dumps(candidate))
    before=p["exported"].pop("total_entities")
    after=c["exported"].pop("total_entities")
    require(type(before) is int and type(after) is int and new_set_count >= 0 and after-before==new_set_count, "Unexpected diagnostics entity-count delta")
    require(p==c,"Diagnostics changed beyond new Qto set entity count")
    return new_set_count


def audit_target(prior, candidate, reference, fixture_root, other_approvals):
    # Exact and independent room semantic + geometry + actual candidate gate.
    room = room_check("house22", fixture_root/"holdout", prior, candidate)
    require(room["actual_candidate_verified"],"Room audit not on actual candidate")
    pr, cr = (load(d/"takeoff.json") for d in (prior,candidate))
    approved=room_approvals(pr)
    require(not(approved & other_approvals),"Conflicting approval provenance")
    approved |= other_approvals
    summary=report_extension(pr,cr,approved)
    # Global prior Qto + recovery provenance + supplemental preservation.
    result=subprocess.run([sys.executable,str(Path(__file__).resolve().parent/"verify_recovery_extension.py"),
                    str(prior/"model.ifc"),str(candidate/"model.ifc"),str(prior/"takeoff.json"),str(candidate/"takeoff.json")],
                    capture_output=True,text=True,check=True)
    extension=json.loads(result.stdout)
    p,c,r=[ifcopenshell.open(str(path)) for path in (prior/"model.ifc",candidate/"model.ifc",reference)]
    require(signatures(p)==signatures(c),"Non-Qto geometry graph drift")
    pe,ce,re=[elements(model) for model in (p,c,r)]
    pu,cu,ru=[project_units(model) for model in (p,c,r)]
    keys={(row["ifc_global_id"],row["qto_set"],row["field"]):row for row in cr.get("recovered_quantities",[]) if approval_key(row) in approved}
    require(len(keys)==len(approved)==summary["added"],"Approved delta/provenance mismatch")
    new_sets=set()
    verified=Counter()
    worst=0.0
    for (guid,qset,field),row in keys.items():
        require(guid in pe and guid in ce and guid in re,"Missing actual native/reference identity")
        p_element,c_element,r_element=pe[guid],ce[guid],re[guid]
        require(p_element.is_a()==c_element.is_a()==r_element.is_a() and row["ifc_class"]==c_element.is_a().upper(),"Native/reference class mismatch")
        # Spaces have no Tag; their separately attested current owner proof
        # and exact reference GlobalId are checked by the room oracle.
        if not c_element.is_a("IfcSpace"):
            require(str(c_element.Tag)==str(r_element.Tag)==row["element_id"],"Native/reference owner Tag mismatch")
        k=(qset,field)
        old,oldunit,oldbad=dimensional_qtos(p_element,pu)
        new,newunit,newbad=dimensional_qtos(c_element,cu)
        actual,actualunit,actualbad=dimensional_qtos(r_element,ru,reference=True)
        require(k not in old and k not in oldbad and k not in newbad and k not in actualbad and k in new and k in actual,"Quantity missing/unresolved or not missing-only")
        require(row["unit"]==newunit[k]==actualunit[k] and close(row["value"],new[k]) and close(new[k],actual[k]),"Source/actual/reference value/unit mismatch")
        require(all(math.isfinite(x) and x>0 for x in [new[k],actual[k],row["value"]]),"Nonpositive/invalid quantity")
        pc=occurrence_qto_set_counts(p,p_element)
        cc=occurrence_qto_set_counts(c,c_element)
        require(pc[qset] in (0,1) and cc[qset]==1,"Missing/ambiguous target quantity set")
        if pc[qset]==0:
            new_sets.add((guid,qset))
        verified[row["method"]]+=1
        worst=max(worst,abs(new[k]-actual[k])/actual[k])
    nsets=diagnostic_delta(load(prior/"diagnostics.json"),load(candidate/"diagnostics.json"),len(new_sets))
    require(sum(verified.values()) == summary["added"] == sum(extension["added_by_method"].values()),"Actual reference count mismatch")
    return {"reference_verified":sum(verified.values()),"reference_verified_by_method":dict(verified),"worst_reference_relative_error":worst,
            "strict_report_extension":summary,"prior_recovery_extension":extension,
            "non_qto_graph_exact":True,"new_qto_sets":nsets,"only_diagnostics_delta":nsets,
            "room_oracle":room}


def convert_or_reuse(args, binary, sha, source, directory, recover):
    if not args.reuse_artifacts:
        return convert(binary,sha,source,directory,recover)
    # A reused output must have the exact producing binary stamp written by
    # convert(), all three actual artifacts, and their original hash manifest.
    stamp=directory/"binary.sha256"
    manifest=directory/"hashes.json"
    require(stamp.is_file() and stamp.read_text().strip()==sha and manifest.is_file()
            and all((directory/f).is_file() for f in m9.FILES),"Missing or wrong producing binary/artifact stamp")
    measured=m9.hashes(directory)
    require(measured==load(manifest),"Reused actual artifact hash mismatch")
    return measured


def run_one(args,name,row):
    source,reference=m9.verify_pin(name)
    expected=row["artifact_sha256"]
    result={"fixture_pin":row["fixture_pin"],"artifact_sha256":{},"strict_m13_delta":None}
    for mode in ("off","on"):
        directory=args.output_root/("candidate-"+mode)/name
        measured=convert_or_reuse(args,args.binary,args.binary_sha,source,directory,mode=="on")
        result["artifact_sha256"][mode]=measured
        if mode=="off" or name!=TARGET:
            require(measured==expected[mode],f"{name}: unapproved {mode} artifact drift")
            continue
        prior=args.output_root/"verified-m12-on"/name
        measured_prior=convert_or_reuse(args,args.baseline,args.baseline_sha,source,prior,True)
        require(measured_prior==expected["on"],"Actual canonical M12 prior-on artifact hash mismatch")
        result["strict_m13_delta"]=audit_target(prior,directory,reference,args.fixture_root,args.other_approved.get(name,set()))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture_root",type=Path)
    p.add_argument("--manifest",type=Path,default=Path(__file__).resolve().parent/"benchmark-results/M12-LEGACY-MITRE-PUBLIC-RESULTS.json")
    p.add_argument("--check-inputs",action="store_true")
    p.add_argument("--binary",type=Path)
    p.add_argument("--baseline",type=Path,help="Actual full-M12 prior executable; reconstructed target artifacts must match all pins")
    p.add_argument("--output-root",type=Path)
    p.add_argument("--approved-other",type=Path,help="Preapproved owner-qualified opening/wall keys from independent audits in M10 allowlist format: {rvt-holdout-2022: [{ifc_global_id,element_id,qto_set,field,method}]}")
    p.add_argument("--jobs",type=int,choices=(1,2),default=1)
    p.add_argument("--reuse-artifacts",action="store_true",help="Audit existing actual conversions only; require exact producing binary and hash stamps, never regenerate missing artifacts")
    args=p.parse_args()
    args.fixture_root=args.fixture_root.resolve()
    baseline=configure(args.fixture_root,args.manifest)
    if args.check_inputs:
        print(json.dumps({"verified_same_save_fixture_pairs":25,"m12_manifest_sha256":BASE_MANIFEST},sort_keys=True))
        return
    require(args.binary is not None and args.baseline is not None and args.output_root is not None,"--binary --baseline --output-root required")
    args.binary=args.binary.resolve();args.baseline=args.baseline.resolve();args.output_root=args.output_root.resolve()
    args.binary_sha=m9.digest(args.binary);args.baseline_sha=m9.digest(args.baseline)
    args.other_approved=read_approved(args.approved_other,{TARGET})
    require(all(k[2] in {"Qto_DoorBaseQuantities","Qto_WindowBaseQuantities","Qto_WallBaseQuantities"} for k in args.other_approved.get(TARGET,set())),"Unexpected other-lane approval scope")
    args.output_root.mkdir(parents=True,exist_ok=True)
    results={}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={pool.submit(run_one,args,name,row):name for name,row in baseline["fixtures"].items()}
        for f in as_completed(futures):
            name=futures[f];results[name]=f.result()
            print(f"{name}: passed",file=sys.stderr,flush=True)
    require(len(results)==25,"Incomplete canonical public suite")
    changed={name:row["strict_m13_delta"] for name,row in results.items() if row["strict_m13_delta"] is not None}
    require(set(changed)=={TARGET},"Unexpected changed target fixture")
    off_exact=sum(sum(v==baseline["fixtures"][name]["artifact_sha256"]["off"][f] for f,v in row["artifact_sha256"]["off"].items()) for name,row in results.items())
    on_exact=sum(sum(v==baseline["fixtures"][name]["artifact_sha256"]["on"][f] for f,v in row["artifact_sha256"]["on"].items()) for name,row in results.items())
    diagnostics_exact=sum(row["artifact_sha256"]["on"]["diagnostics.json"]==baseline["fixtures"][name]["artifact_sha256"]["on"]["diagnostics.json"] for name,row in results.items())
    require(off_exact==75 and on_exact in (72,73) and diagnostics_exact in (24,25),"Artifact hash coverage drift")
    summary={"m12_manifest_sha256":BASE_MANIFEST,"m12_historical_binary_sha256":HISTORIC_BINARY,"actual_prior_binary_sha256":args.baseline_sha,
             "candidate_binary_sha256":args.binary_sha,"source_date_epoch":946684800,"verified_same_save_fixture_pairs":len(results),
             "candidate_off_exact_artifacts":off_exact,"candidate_on_exact_artifacts":on_exact,"candidate_on_exact_diagnostics":diagnostics_exact,
             "prior_non_qto_geometry_and_dimensional_quantities_preserved":True,"new_standard_qto_reference_verified":changed[TARGET]["reference_verified"],
             "approved_target_deltas":changed,"other_lane_approval_manifest_sha256":m9.digest(args.approved_other) if args.approved_other else None,"fixtures":results}
    (args.output_root/"M13-QUANTITY-PUBLIC-RESULTS.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in summary.items() if k!="fixtures"},sort_keys=True))


if __name__=="__main__":
    main()
