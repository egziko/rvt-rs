#!/usr/bin/env python3
"""M8 local reproducible fixture conversion and oracle runner, no model artifacts published."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
from collections import Counter
import shutil
import sys
import time

# Initialized from command-line paths, never a fixed scratch checkout.
BASE = SOURCE = STABLE_ORACLE = PYTHON = None
FILES = ("model.ifc", "diagnostics.json", "takeoff.json")
CORE = HOLDOUT = HISTORIC = CONTROLS = EXTRA = None
M7_BINARY_SHA256 = 'b1ab100355536c16e88a2d440f4eec87843ecc7beef13574edca9c079f67092a'


def configure(args):
    global BASE, SOURCE, STABLE_ORACLE, PYTHON, CORE, HOLDOUT, HISTORIC, CONTROLS, EXTRA
    BASE = args.fixture_root.resolve()
    SOURCE = args.repo.resolve()
    STABLE_ORACLE = args.stable_oracle.resolve()
    PYTHON = args.python.absolute() if args.python else Path(sys.executable).absolute()
    results = args.historical_results.resolve()
    CORE = json.loads((results / "M7-RECOVERY-RESULTS.json").read_text())
    HOLDOUT = json.loads((results / "M7-HOLDOUTS-RESULTS.json").read_text())
    HISTORIC = {**CORE["fixtures"], **CORE["extra_r2025_stair_room_fixture_regressions"], **HOLDOUT["pairs"]}
    CONTROLS = json.loads((results / "M7-2019-CONTROLS.json").read_text())["fixtures"]
    assert len(HISTORIC) == 22 and len(CONTROLS) == 2
    for label, row in CONTROLS.items():
        HISTORIC["walls-2019-"+label] = {
          "artifact_sha256": {"on": row["artifacts"]["final-on"], "off": row["artifacts"]["final-off"]},
          "conventional_qto_counts": dict(conventional(row["verify_takeoff"])),
          "geometry_graph_counts": row["verify_geometry"],
          "fixture_pin": {f"{ext}_{key}":value for ext, data in row["source"].items() for key,value in data.items() if key in ("sha256","bytes")},
        }
    EXTRA = {}
    if args.extra_office_2027:
        name = "rvt-holdout-office-2027"
        pins = {}
        for line in (STABLE_ORACLE.parent / "research/holdout-models.tsv").read_text().splitlines():
            if line.startswith(name + "."):
                f, _, sha, size = line.split("\t")
                ext = f.rsplit(".",1)[1]
                pins[ext+"_sha256"]=sha
                pins[ext+"_bytes"]=int(size)
        assert len(pins)==4
        EXTRA[name]={"fixture_pin":pins}
        HISTORIC.update(EXTRA)
    assert len(HISTORIC) == 24 + len(EXTRA)

def inputs(name):
    if name == "office":
        stem = BASE / "nordic/ARK_NordicLCA_Office_Concrete_As-Built"
    elif name == "housing":
        stem = BASE / "nordic/ARK_NordicLCA_Housing_Concrete_As-Built"
    elif name == "timber":
        stem = BASE / "nordic/ARK_NordicLCA_Office_Timber_As-Built"
    elif name[:3].isdigit() or (name[:2].isdigit() and name[2] == "_"):
        stem = BASE / "r2025" / name
    elif name.startswith("RE1-"):
        stem = BASE / "re1" / name
    elif name.startswith("rvt-holdout-") or name.startswith("bimspeed-"):
        stem = BASE / "holdout" / name
    elif name == "02_BIMcollab_Example_STR":
        stem = BASE / "bimcollab" / name
    elif name.startswith("walls-2019-"):
        stem = BASE / "legacy2019" / name
    elif name == "rooms-lshape-2020":
        stem = BASE / "legacy2020" / name
    else:
        raise ValueError(name)
    if name == "02_BIMcollab_Example_STR":
        stem = BASE / "bimcollab" / name
        ref = stem.with_name(stem.name + "_optimized.ifc")
    elif name in {"office", "housing", "timber"}:
        ref = stem.with_name(stem.name + "_Revit.ifc")
    else:
        ref = stem.with_suffix(".ifc")
    return stem.with_suffix(".rvt"), ref

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify_pin(name):
    rv,ifc=inputs(name)
    p=HISTORIC[name]["fixture_pin"]
    for path,ext in ((rv,"rvt"),(ifc,"ifc")):
        assert path.is_file(), f"Missing {path}"
        assert path.stat().st_size == p[ext+"_bytes"] and digest(path) == p[ext+"_sha256"], f"Input pin mismatch {path}"
    return rv,ifc

def hashes(directory):
    return {f: digest(directory/f) for f in FILES}

def run_convert(name, mode, binary):
    src, ref = verify_pin(name)
    d = BASE / mode / name
    d.mkdir(parents=True, exist_ok=True)
    key="on" if mode.endswith("-on") else "off"
    expected = HISTORIC[name].get("artifact_sha256",{}).get(key)
    if name in EXTRA and mode.startswith("candidate"):
        prior=BASE/("prior-"+key)/name
        assert (prior/"binary.sha256").read_text().strip()==M7_BINARY_SHA256
        expected=hashes(prior)
    stamp = d / "binary.sha256"
    sha = digest(binary)
    if mode.startswith("prior"):
        assert sha==M7_BINARY_SHA256,f"Unpinned M7 executable: {sha}"
    # Resume only if exact binary and all artifacts still verify against recorded digests.
    if (stamp.exists() and stamp.read_text().strip() == sha and (d / "hashes.json").exists()
        and all((d/f).is_file() for f in FILES) and hashes(d) == json.loads((d/"hashes.json").read_text())):
        measured = hashes(d)
    else:
        for f in (*FILES, "hashes.json", "binary.sha256"):
            (d/f).unlink(missing_ok=True)
        cmd = [str(binary), str(src), "-o", "model.ifc", "--mode", "geometry", "--revit-property-sets", "--diagnostics", "diagnostics.json", "--takeoff-report", "takeoff.json"]
        if mode.endswith("-on"):
            cmd.append("--recover-quantities")
        with (d / "convert.log").open("w") as log:
            subprocess.run(cmd, check=True, cwd=d, stdout=log, stderr=subprocess.STDOUT,
                           env={**os.environ,"SOURCE_DATE_EPOCH":"946684800"})
        measured = hashes(d)
        (d/"hashes.json").write_text(json.dumps(measured, indent=2)+"\n")
        stamp.write_text(sha+"\n")
    if mode != "candidate-on" and expected is not None:
        assert measured == expected, f"{name} {mode}: hash mismatch {measured} != {expected}"
    return {"name":name,"mode":mode,"artifact_sha256": measured}

def wait_audit_memory():
    # On this constrained Linux runner, defer starting another IFC audit
    # while a concurrent compiler is using the available RAM. Portable
    # fallback: non-Linux hosts need not expose /proc/meminfo.
    meminfo=Path("/proc/meminfo")
    if not meminfo.is_file():
        return
    while True:
        row=next((r for r in meminfo.read_text().splitlines() if r.startswith("MemAvailable:")),None)
        if row is None or int(row.split()[1])>=3*1024*1024:
            return
        time.sleep(5)

def run_json(script, args, out, stable=False):
    wait_audit_memory()
    tmp = out.with_suffix(".tmp")
    with tmp.open("w") as stdout, out.with_suffix(".err").open("w") as stderr:
        subprocess.run([str(PYTHON), str((STABLE_ORACLE if stable else SOURCE/"bimcollect")/script),*map(str,args)],
                       stdout=stdout,stderr=stderr,check=True)
    tmp.replace(out)
    return json.loads(out.read_text())

def conventional(audit):
    counts = Counter()
    for row in audit["authoritative_qto_vs_reference_by_class"].values():
        counts.update(row)
    return counts

def run_audit(name, mode):
    _, ref = verify_pin(name)
    on = BASE / mode / name
    off = BASE / ("prior-off" if mode=="prior-on" else "candidate-off") / name
    hist = HISTORIC[name]
    if name in EXTRA:
        prior_off=BASE/"prior-off"/name
        prior_on=BASE/"prior-on"/name
        assert all((p/"binary.sha256").read_text().strip()==M7_BINARY_SHA256 for p in (prior_off,prior_on))
        hist={"artifact_sha256":{"off":hashes(prior_off),"on":hashes(prior_on)}}
        if mode=="candidate-on":
            hist["geometry_graph_counts"]=json.loads((prior_on/"geometry.json").read_text())
            hist["conventional_qto_counts"]=dict(conventional(json.loads((prior_on/"audit.json").read_text())))
    assert hashes(off) == hist["artifact_sha256"]["off"], f"Default hash drift: {name}"
    audit = run_json("verify_takeoff.py",[off/"model.ifc",on/"model.ifc",ref,on/"takeoff.json","--allow-recovered"],on/"audit.json",mode=="prior-on")
    assert not audit["recovery_nonverified"], f"Unverified recoveries: {name} {audit['recovery_nonverified'][:15]}"
    geom = run_json("verify_recovery_geometry.py",[off/"model.ifc",on/"model.ifc"],on/"geometry.json",mode=="prior-on")
    counts = conventional(audit)
    if "geometry_graph_counts" in hist:
        assert geom == hist["geometry_graph_counts"], f"Non-Qto graph counts drift: {name}"
    if mode=="prior-on":
        assert hashes(on) == hist["artifact_sha256"]["on"], f"Baseline hash drift: {name}"
        if "conventional_qto_counts" in hist:
            assert counts==Counter(hist["conventional_qto_counts"]), f"Reference counts drift {name}: {counts} != {hist['conventional_qto_counts']}"
        return {"name":name,"mode":mode,"conventional":dict(counts),"geometry":geom,"artifact_sha256":{"off":hashes(off),"on":hashes(on)},"fixture_pin":HISTORIC[name]["fixture_pin"]}
    prior = BASE/"prior-on"/name
    assert hashes(prior) == hist["artifact_sha256"]["on"], f"Baseline hash drift: {name}"
    extension = run_json("verify_recovery_extension.py",[prior/"model.ifc",on/"model.ifc",prior/"takeoff.json",on/"takeoff.json"],on/"extension.json")
    old = Counter(hist["conventional_qto_counts"])
    for k in ("reference_values","reference_unresolved","unmatched_reference_values","unmatched_reference_unresolved","class_mismatched_reference_values"):
        assert counts[k]==old[k], f"Reference denominator/identity drift {name}: {k}: {old[k]} -> {counts[k]}"
    assert counts["within_1pct"]>=old["within_1pct"], f"Lost prior conventional matches {name}"
    for k in ("outside_1pct","unit_mismatch","class_mismatches","class_mismatched_reference_values","unmatched_reference_values","unmatched_reference_unresolved","reference_unresolved"):
        assert counts[k] <= old[k], f"New mismatch {name}: {k}: {old[k]} -> {counts[k]}"
    # Previously recovered statuses must remain unchanged, and new ones must be independently verified.
    prior_audit = json.loads((prior/"audit.json").read_text())
    new_methods = {}
    for method,tally in audit["recovery_methods"].items():
        delta=Counter(tally)
        delta.subtract(prior_audit["recovery_methods"].get(method,{}))
        assert all(v>=0 for v in delta.values()), f"Prior recovery status changed: {name}:{method}"
        if delta["added"]: new_methods[method] = +delta
    added = sum(extension["added_by_method"].values())
    verified = sum(t["reference_verified"]+t["geometry_verified"] for t in new_methods.values())
    assert added==sum(t["added"] for t in new_methods.values())==verified, f"Audit tally mismatch {name}"
    specialized={}
    for label,script,predicate in [
        ("circular_space","circular_space_oracle.py",lambda m:"circular" in m and "space" in m),
        ("proxy_surface","proxy_surface_oracle.py",lambda m:m in ("native_proxy_closed_planar_surface_with_held_volume","native_proxy_disjoint_closed_planar_surfaces_with_held_volume")),
        ("legacy_wall","legacy_wall_oracle.py",lambda m:m=="legacy_wall_native_closed_rectangle_plan_confirmed"),
        ("curved_tread","curved_tread_oracle.py",lambda m:m.startswith("native_curved_tread_")),
        ("room_voided_prism","room_voided_prism_oracle.py",lambda m:m=="revit_2024_native_room_shifted_planar_closed_topology_volume"),
        ("cut_floor_volume","cut_floor_volume_oracle.py",lambda m:m=="native_level_cut_floor_closed_saved_prism_net_volume"),
        ("roofing_circle","roofing_circle_oracle.py",lambda m:m=="revit2024_native_equal_disjoint_circular_roofing_mesh_profile_area"),
    ]:
        if not any(predicate(m) for m in new_methods):
            continue
        # A specialized oracle is an additional strict gate, not a substitute
        # for the existing conventional Qto/reference verification.
        args=[ref,on/"takeoff.json"]
        if label=="cut_floor_volume":args.append(prior/"takeoff.json")
        checked = run_json(script,args,on/f"{label}-geometry.json")
        assert not checked.get("failures"), f"Specialized verification failed: {name}:{label}"
        expected = sum(t["added"] for m,t in audit["recovery_methods"].items() if predicate(m))
        if label == "circular_space":
            net = audit["recovery_methods"].get("native_family_space_closed_circular_prism_mesh_volume",{}).get("added",0)
            gross = audit["recovery_methods"].get("revit_2024_native_family_space_unvoided_circular_profile_gross_volume",{}).get("added",0)
            assert checked["candidate_fields"] == checked["geometry_verified"] == expected == net+gross
            assert checked["net_geometry_verified"] == net
            assert checked["gross_geometry_and_reference_verified"] == gross
        elif label == "proxy_surface":
            geometry_only = sum(t.get("geometry_proxy_surface_verified",0) for m,t in audit["recovery_methods"].items() if predicate(m))
            assert checked["checked"] == checked["verified"] == expected
            assert geometry_only <= expected
            checked["geometry_only_reference_qto_absent_verified"] = geometry_only
        elif label == "cut_floor_volume":
            assert checked["checked"] == checked["geometry_verified"] == expected
            def keys(report):
                return {(r["ifc_global_id"],r["qto_set"],r["field"]):r for r in json.loads(report.read_text()).get("recovered_quantities",[])}
            before,after=keys(prior/"takeoff.json"),keys(on/"takeoff.json")
            new_rows=[r for k,r in after.items() if k not in before]
            targets={r["ifc_global_id"] for r in new_rows if predicate(r["method"])}
            expected_related=sum(r["ifc_global_id"] in targets and not predicate(r["method"]) for r in new_rows)
            assert checked["related_new_fields_checked"]==checked["related_new_fields_verified"]==expected_related
        else:
            assert checked["checked"] == checked["geometry_verified"] == expected
        specialized[label]={k:v for k,v in checked.items() if k not in ("results","failures")}
    if name in ("rvt-holdout-2027","rvt-holdout-office-2027") and any(m in new_methods for m in ("native_proxy_closed_planar_surface_with_held_volume","native_proxy_disjoint_closed_planar_surfaces_with_held_volume")):
        checked=run_json("audit_2027_proxy.py",[SOURCE/"bimcollect",prior/"model.ifc",on/"model.ifc",ref,on/"takeoff.json"],on/"strict-proxy2027-geometry.json")
        expected=sum(t["added"] for m,t in new_methods.items() if m in ("native_proxy_closed_planar_surface_with_held_volume","native_proxy_disjoint_closed_planar_surfaces_with_held_volume"))
        assert sum(checked["method_counts"].values())==expected and checked["all_proxy_identity_and_prior_volume_exact"]
        specialized["strict_proxy2027"]=checked
    return {"name":name,"mode":mode,
      "specialized_geometry":specialized,
      "artifact_sha256": {"off":hashes(off),"on":hashes(on)},
      "prior_artifact_sha256":hist["artifact_sha256"],
      "fixture_pin":HISTORIC[name]["fixture_pin"],
      "geometry_graph_counts":geom,
      "previous_recoveries_preserved":extension["prior_recoveries_preserved"],
      "new_recoveries":added,"new_verified":verified,"new_methods":new_methods,
      "recovery_methods":audit["recovery_methods"],"historical_default_identical":True,
      "conventional_qto_counts":dict(counts),"prior_conventional_qto_counts":dict(old),
      "documented_reference_defects":audit["documented_defective_reference_quantities"],
      "reference_dimensional_qto_oracle":audit["reference_dimensional_qto_oracle"],
      "conventional_qto_by_field":audit["authoritative_qto_vs_reference_by_field"],
      "supplemental_review_methods":audit["supplemental_review_methods"]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["manifest","convert","audit"])
    p.add_argument("--fixture-root", type=Path, required=True, help="root of local, pin-verified fixtures and run artifacts")
    p.add_argument("--repo", type=Path, required=True, help="candidate checkout containing bimcollect/ oracles")
    p.add_argument("--historical-results", type=Path, required=True, help="directory of M7-RECOVERY-RESULTS.json and M7-HOLDOUTS-RESULTS.json")
    p.add_argument("--stable-oracle", type=Path, required=True, help="frozen M7 bimcollect/ oracle scripts")
    p.add_argument("--python", type=Path, help="Python executable with IfcOpenShell 0.9.0.post1 (defaults to invoking Python)")
    p.add_argument("--mode",choices=["prior-on","prior-off","candidate-on","candidate-off"],default="prior-on")
    p.add_argument("--binary",type=Path)
    p.add_argument("--jobs",type=int,default=2)
    p.add_argument("--names",nargs="+")
    p.add_argument("--extra-office-2027",action="store_true",help="Run additional pin-checked 2027 office control against fresh exact M7 baseline")
    args=p.parse_args()
    configure(args)
    if args.command=="convert" and args.binary is None:
        p.error("--binary is required for convert")
    if args.command=="audit" and args.mode not in ("prior-on","candidate-on"):
        p.error("audit requires prior-on or candidate-on")
    if not 1 <= args.jobs <= 2:
        p.error("--jobs must be 1 or 2")
    priority=[n for n in ("office","housing","rooms-lshape-2020","walls-2019-function","walls-2019-parameters","rvt-holdout-2027","rvt-holdout-office-2027","timber") if n in HISTORIC]
    names=args.names or [*priority,*[n for n in HISTORIC if n not in priority]]
    if args.command=="manifest":
        for n in names:
            src,ref=inputs(n)
            verify_pin(n)
            print(n,str(src),str(ref),"pin_verified",sep="\t")
        return
    results={}
    errors={}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        tasks={pool.submit(run_convert,n,args.mode,args.binary.resolve()) if args.command=="convert" else pool.submit(run_audit,n,args.mode):n for n in names}
        for f in as_completed(tasks):
            n=tasks[f]
            try:
                row=f.result()
                results[n]=row
                print("PASS",args.command,args.mode,n,flush=True)
            except Exception as exc:
                errors[n]=str(exc)
                print("FAIL",args.command,args.mode,n,exc,flush=True)
    if args.command=="audit" and args.mode=="candidate-on":
        scope={"core":list(CORE["fixtures"]),"extra_r2025":list(CORE["extra_r2025_stair_room_fixture_regressions"]),"holdouts":list(HOLDOUT["pairs"]),"legacy2019":["walls-2019-"+k for k in CONTROLS],"office2027_extra":list(EXTRA)}
        out={"all_passed":not errors and len(results)==len(HISTORIC),"results":results,"errors":errors,"scope":{}}
        for label, ns in scope.items():
            c=Counter(); m=Counter(); d=Counter()
            for n in ns:
                if n not in results:continue
                row=results[n]
                c.update(row["conventional_qto_counts"])
                d.update(row["documented_reference_defects"])
                m.update({k:t["added"] for k,t in row["new_methods"].items()})
            out["scope"][label]={"tested_pairs":sum(n in results for n in ns),"conventional_qto_counts":dict(c),"documented_reference_defects":dict(d),"new_methods":dict(m),"added":sum(m.values())}
    else:
        out={"results":results,"errors":errors}
    report=BASE/f"{args.command}-{args.mode}.json"
    # A selected-name probe gets its own output rather than overwriting all-fixture report.
    if args.names:
        report=BASE/f"{args.command}-{args.mode}-subset.json"
    report.write_text(json.dumps(out,indent=2)+"\n")
    return bool(errors)

if __name__=="__main__":
    sys.exit(main())
