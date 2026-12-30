#!/usr/bin/env python3
"""Actual pinned public RVT default/negative-control and repeat benchmark gate.

All ordinary exports must reproduce the historical M15 four artifact hashes.
Only aggregate hashes/timings are written by the auditor; raw conversion
outputs remain local. Any rejected review invocation must leave no IFC.
Performance comparisons are sequential paired runs with reversed order on
successive repeats (avoid competing work on the test machine).
"""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import statistics
import subprocess
import time

ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
OFFICE_IDS = (1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816)
HOUSING_IDS = (1496176,1550897,1566651,1715502,1961431,1974894,1975382)
EXPECTED_MODELS = {"mechanical","plumbing","architecture","electrical","office","housing","autodesk"}

def require(cond,msg):
    if not cond: raise ValueError(msg)

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()

def manifest(path):
    data=json.loads(path.read_text())
    require(data["source_date_epoch"]==946684800 and set(data["cli_flags"])=={
        "--mode","geometry","--revit-property-sets","--diagnostics","diagnostics.json",
        "--takeoff-report","takeoff.json","--recover-quantities","--color-report","colors.json",
        "--element-provenance","--export-decisions"},"historical flags differ")
    rows=data["models"]; by={r["model"]:r for r in rows}
    require(len(rows)==len(by)==7 and set(by)==EXPECTED_MODELS,"historical model scope")
    for m,r in by.items():
        require(set(r["baseline_and_instrumented_artifact_sha256"])==set(ARTIFACTS),"historical artifact scope")
    return by

def resolve_fixtures(roots,rows):
    out={}
    for m,r in rows.items():
        pin=r["source_public_rvt"]
        # Search only supplied fixture directories, match filename and exact hash.
        paths={f.resolve() for d in roots for f in d.rglob(pin["name"]) if f.is_file()}
        good=[p for p in sorted(paths) if p.stat().st_size==pin["bytes"] and sha(p)==pin["sha256"]]
        require(bool(good),f"missing exact public fixture {m}")
        out[m]=good[0]
    return out

def clean_env(extra=None):
    # Do not allow stale research environment switches to influence controls.
    e={k:v for k,v in os.environ.items() if not k.startswith("RVT_")}
    e["SOURCE_DATE_EPOCH"]="946684800"
    e.update(extra or {})
    return e

def invoke(argv,dest,env,timeout=600):
    require(not dest.exists(),f"refusing reused output directory {dest}")
    dest.mkdir(parents=True)
    log=dest/"run.log"
    start=time.monotonic()
    with log.open("wb") as f:
        p=subprocess.Popen([str(x) for x in argv],stdout=f,stderr=subprocess.STDOUT,cwd=dest,
                           env=env,start_new_session=True)
        try:
            while True:
                pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                if pid: break
                if time.monotonic()-start>timeout:
                    os.killpg(p.pid,signal.SIGKILL)
                    pid,status,usage=os.wait4(p.pid,0)
                    p.returncode=os.waitstatus_to_exitcode(status)
                    raise TimeoutError(f"timed out: {dest.name}")
                time.sleep(.02)
            p.returncode=os.waitstatus_to_exitcode(status)
        finally:
            if p.returncode is None:
                try: os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                pid,status,usage=os.wait4(p.pid,0)
                p.returncode=os.waitstatus_to_exitcode(status)
    return {"exit_code":p.returncode,"elapsed_seconds":time.monotonic()-start,
            "cpu_seconds":usage.ru_utime+usage.ru_stime,
            "peak_rss_kib":usage.ru_maxrss}

def args_for(binary,source,recover=True,extra=()):
    cmd=[binary,source,"-o","model.ifc","--mode","geometry","--revit-property-sets",
         "--diagnostics","diagnostics.json","--takeoff-report","takeoff.json",
         "--color-report","colors.json","--element-provenance","--export-decisions"]
    if recover: cmd.append("--recover-quantities")
    cmd.extend(extra)
    return cmd

def verify_artifacts(dest,expected):
    require(set(expected)==set(ARTIFACTS),"wrong exact artifact census")
    actual={n:sha(dest/n) for n in ARTIFACTS}
    require(actual==expected,f"historical artifact mismatch in {dest.name}: "+
            ",".join(n for n in ARTIFACTS if actual[n]!=expected[n]))
    return actual

def ordinary(binary,source,row,dest,env=None):
    timing=invoke(args_for(binary,source),dest,clean_env(env))
    require(timing["exit_code"]==0,f"ordinary conversion failed: {dest.name}")
    actual=verify_artifacts(dest,row["baseline_and_instrumented_artifact_sha256"])
    d=json.loads((dest/"diagnostics.json").read_text())
    return {**timing,"artifact_sha256":actual,"artifact_bytes":{n:(dest/n).stat().st_size for n in ARTIFACTS},
            "decoded_revit_version":d["input"]["revit_version"],"exact_historical_artifacts":True}

def review_args(ids):
    return [f for i in ids for f in ("--review-faceted-id",str(i))]

def invalid_cases(binary,fixtures,out):
    cases=[
        ("missing-selected-office-id","office",OFFICE_IDS[:-1],False),
        ("duplicate-selected-office-id","office",OFFICE_IDS+(OFFICE_IDS[0],),False),
        ("wrong-model-selected-ids","housing",OFFICE_IDS,False),
        ("selected-with-recover-quantities","office",OFFICE_IDS,True),
        ("wrong-release-selected-ids","mechanical",OFFICE_IDS,False)]
    result=[]
    for name,m,ids,recover in cases:
        d=out/name
        metrics=invoke(args_for(binary,fixtures[m],recover,review_args(ids)),d,clean_env())
        require(metrics["exit_code"]!=0 and not (d/"model.ifc").exists(),
                f"invalid review created/accepted IFC: {name}")
        # We retain the log locally. No internal path or raw data in aggregate.
        result.append({"case":name,"model":m,"rejected_before_ifc":True,**metrics})
    return result

def performance(rows):
    paired=defaultdict(lambda:defaultdict(dict))
    for r in rows:
        if r["lane"] in ("baseline","candidate"):
            paired[r["model"]][r["repeat"]][r["lane"]]=r
    out={}
    for m,pairs in paired.items():
        complete=[p for p in pairs.values() if set(p)=={"baseline","candidate"}]
        if not complete:continue
        a=[p["baseline"]["elapsed_seconds"] for p in complete]
        b=[p["candidate"]["elapsed_seconds"] for p in complete]
        cpu=[p["candidate"]["cpu_seconds"]/max(p["baseline"]["cpu_seconds"],1e-12) for p in complete]
        ratios=[y/x for x,y in zip(a,b)]
        out[m]={"pairs":len(complete),"baseline_elapsed_median_seconds":statistics.median(a),
                "candidate_elapsed_median_seconds":statistics.median(b),
                "paired_wall_ratio_median":statistics.median(ratios),
                "paired_wall_ratio_min":min(ratios),"paired_wall_ratio_max":max(ratios),
                "paired_cpu_ratio_median":statistics.median(cpu),
                "baseline_peak_rss_max_kib":max(p["baseline"]["peak_rss_kib"] for p in complete),
                "candidate_peak_rss_max_kib":max(p["candidate"]["peak_rss_kib"] for p in complete)}
    return out

def run(a):
    rows=manifest(a.manifest);fs=resolve_fixtures(a.fixtures,rows)
    a.output.mkdir(parents=True,exist_ok=False)
    bins={k:getattr(a,k).resolve() for k in ("baseline","candidate") if getattr(a,k)}
    require(bins,"no actual binary")
    # Freeze a private binary snapshot per lane before any run so a concurrent
    # candidate rebuild cannot silently change measured code mid-suite.
    frozen={}
    for lane,binary in bins.items():
        first=sha(binary);copy=(a.output/("binary-"+lane)).resolve()
        shutil.copy2(binary,copy)
        require(sha(copy)==first and sha(binary)==first,"binary changed while snapshotting")
        frozen[lane]=copy
    bins=frozen
    selected=a.model or list(rows)
    require(len(selected)==len(set(selected)) and set(selected)<=set(rows),"invalid model subset")
    results=[]
    for repeat in range(a.repeats):
        order=tuple(bins) if repeat%2==0 else tuple(reversed(bins))
        for m in selected:
            for lane in order:
                d=a.output/f"{m}-{repeat+1}-{lane}"
                r=ordinary(bins[lane],fs[m],rows[m],d)
                results.append({"model":m,"lane":lane,"repeat":repeat+1,**r})
                print(f"{m} {repeat+1} {lane}: exact, {r['elapsed_seconds']:.3f}s",flush=True)
        # Any interrupted audit remains distinguishable from complete report.
        (a.output/"progress.json").write_text(json.dumps({"complete":False,"runs":results},indent=2)+"\n")
    negatives=invalid_cases(bins["candidate"],fs,a.output) if a.negatives else []
    report={"schema_version":1,"complete":True,"historical_manifest_sha256":sha(a.manifest),
            "source_fixture_sha256":{m:rows[m]["source_public_rvt"]["sha256"] for m in selected},
            "binary_sha256":{k:sha(v) for k,v in bins.items()},
            "models":selected,"repeats":a.repeats,"ordinary_runs":len(results),
            "exact_historical_artifacts":len(results)*4,
            "negative_controls":negatives,"performance":performance(results),"runs":results,
            "benchmark_limitations":"Measured wall/CPU/RSS, not a speed claim unless repeated paired timing is stable without competing work. No geometry change is admitted by this default-only gate."}
    (a.output/"results.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--fixtures",nargs="+",type=Path,required=True)
    p.add_argument("--baseline",type=Path)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--model",action="append",choices=sorted(EXPECTED_MODELS))
    p.add_argument("--repeats",default=1,type=int,choices=(1,2,3,4))
    p.add_argument("--negatives",action="store_true")
    a=p.parse_args(); require(not a.negatives or a.candidate,"negative controls need candidate")
    run(a)
if __name__=="__main__":main()
