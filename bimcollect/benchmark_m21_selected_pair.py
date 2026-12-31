#!/usr/bin/env python3
"""M20/M21 scoped selected native review paired timings, no reference input.

The direct probe includes source extraction and its JSONL output. Full CLI
includes ordinary conversion + selected native review + actual IFC writing.
Compare complete consecutive AB/BA pairs, repeat exact artifact checks
within each binary, and unchanged takeoff/color sidecars across variants.
Actual candidate geometry/IFC/semantic gates are separate required proof.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import statistics
import signal
import subprocess
import time
from benchmark_m20_review_cache import PINS, ARTIFACTS, digest, exact_source

def source_counts(p):
    roots={}
    with p.open() as f:
        for line in f:
            r=json.loads(line)
            if r["kind"]!="source_element":
                continue
            n=int(r["root"])
            if n in roots: raise ValueError("duplicate native root")
            roots[n]=sum(len(x["triangles"]) for x in r["meshes"]["primitives"])
    return roots

def execute(args,log,out,timeout=600):
    env={k:v for k,v in os.environ.items() if not k.startswith("RVT_")}
    env["SOURCE_DATE_EPOCH"]="946684800"
    start=time.monotonic_ns()
    with log.open("wb") as err,out.open("wb") as stdout:
        p=subprocess.Popen(list(map(str,args)),stdout=stdout,stderr=err,env=env,start_new_session=True)
        try:
            while True:
                pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                if pid:break
                if (time.monotonic_ns()-start)/1e9>timeout:
                    os.killpg(p.pid,signal.SIGKILL)
                    _,status,usage=os.wait4(p.pid,0)
                    p.returncode=os.waitstatus_to_exitcode(status)
                    raise TimeoutError("native review benchmark child timeout")
                time.sleep(.02)
            p.returncode=os.waitstatus_to_exitcode(status)
            if p.returncode:raise subprocess.CalledProcessError(p.returncode,args)
        finally:
            if p.returncode is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                _,status,usage=os.wait4(p.pid,0)
                p.returncode=os.waitstatus_to_exitcode(status)
    wall=(time.monotonic_ns()-start)/1e9
    return {"wall_seconds":wall,"child_cpu_seconds":usage.ru_utime+usage.ru_stime,
            "child_user_seconds":usage.ru_utime,"child_system_seconds":usage.ru_stime,
            "child_peak_rss_kib":usage.ru_maxrss}

def run(mode,binary,source,ids,target,drop):
    target.mkdir()
    if mode=="probe":
        o=target/"source.jsonl"
        timing=execute([binary,source],target/"run.log",o)
        roots=source_counts(o)
        if sorted(roots)!=sorted(ids): raise ValueError("wrong probe root set")
        val={**timing,"bytes":o.stat().st_size,"sha256":digest(o),
             "total_placed_triangles":sum(roots.values())}
        if drop:o.unlink()
        return val
    args=[binary,source,"-o",target/"model.ifc","--mode","geometry",
          "--revit-property-sets","--diagnostics",target/"diagnostics.json",
          "--takeoff-report",target/"takeoff.json","--color-report",target/"colors.json",
          "--element-provenance","--export-decisions"]
    for n in ids:args += ["--review-faceted-id",n]
    timing=execute(args,target/"run.log",target/"stdout.log")
    val={**timing,"bytes":(target/"model.ifc").stat().st_size,
         "sha256":{n:digest(target/n) for n in ARTIFACTS}}
    if drop:
        for n in ARTIFACTS:(target/n).unlink()
    return val

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old",type=Path,required=True)
    ap.add_argument("--new",type=Path,required=True)
    ap.add_argument("--fixtures",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--models",nargs="+",choices=PINS,default=list(PINS))
    ap.add_argument("--pairs",type=int,default=2)
    ap.add_argument("--mode",choices=("probe","cli"),required=True)
    ap.add_argument("--timing-label",choices=("quiet","uncontrolled"),default="uncontrolled")
    ap.add_argument("--drop-artifacts",action="store_true",
                    help="discard raw output bytes after hashing (recommended on bounded scratch)")
    a=ap.parse_args()
    if not 1<=a.pairs<=8 or len(set(a.models))!=len(a.models):ap.error("1–8 pairs, unique models")
    a.output.mkdir(parents=True,exist_ok=False)
    binaries={"m20":a.old.resolve(),"m21":a.new.resolve()}
    report={"schema_version":1,"scope":"M20/M21 exact selected native review conversion, no reference input",
            "mode":a.mode,"timing_label":a.timing_label,
            "geometry_validated_by_this_benchmark":False,
            "binary_sha256":{k:digest(v) for k,v in binaries.items()},"models":{}}
    for m in a.models:
        source,sha,ids=exact_source(a.fixtures,m)
        source=source.resolve()
        folder=a.output/m;folder.mkdir()
        pairs=[];exact={}
        for i in range(a.pairs):
            order=("m20","m21") if i%2==0 else ("m21","m20")
            pair={"pair":i+1,"order":list(order)}
            for v in order:
                val=run(a.mode,binaries[v],source,ids,folder/f"{i+1}-{v}",a.drop_artifacts)
                # each binary must stay deterministic across all repetitions
                e={k:x for k,x in val.items() if k!="wall_seconds" and not k.startswith("child_")}
                if v in exact and exact[v]!=e:raise ValueError("nondeterministic variant")
                exact[v]=e;pair[v]=val
            if a.mode=="cli":
                for n in ("takeoff.json","colors.json"):
                    if pair["m20"]["sha256"][n]!=pair["m21"]["sha256"][n]:
                        raise ValueError("review changed expected sidecar")
            pairs.append(pair)
        old=[p["m20"]["wall_seconds"] for p in pairs];new=[p["m21"]["wall_seconds"] for p in pairs]
        ocpu=[p["m20"]["child_cpu_seconds"] for p in pairs];ncpu=[p["m21"]["child_cpu_seconds"] for p in pairs]
        old_rss=[p["m20"]["child_peak_rss_kib"] for p in pairs];new_rss=[p["m21"]["child_peak_rss_kib"] for p in pairs]
        row={"source_sha256":sha,"selected_root_count":len(ids),"pairs":pairs,
             "all_repetitions_deterministic_within_variant":True,
             "m20_wall_median":statistics.median(old),"m21_wall_median":statistics.median(new),
             "m20_wall_range":[min(old),max(old)],"m21_wall_range":[min(new),max(new)],
             "median_paired_wall_reduction_percent":statistics.median([100*(1-y/x) for x,y in zip(old,new)]),
             "m20_child_cpu_seconds_median":statistics.median(ocpu),"m21_child_cpu_seconds_median":statistics.median(ncpu),
             "median_paired_cpu_reduction_percent":statistics.median([100*(1-y/x) for x,y in zip(ocpu,ncpu)]),
             "m20_peak_rss_kib_range":[min(old_rss),max(old_rss)],"m21_peak_rss_kib_range":[min(new_rss),max(new_rss)],
             "byte_reduction_percent":100*(1-exact["m21"]["bytes"]/exact["m20"]["bytes"])}
        if a.mode=="probe":
            row["placed_triangle_reduction_percent"]=100*(1-exact["m21"]["total_placed_triangles"]/exact["m20"]["total_placed_triangles"])
        else:
            row["takeoff_and_colors_byte_identical_across_variants"]=True
        report["models"][m]=row
    data=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
    (a.output/"aggregate.json").write_text(data)
    print(data)
if __name__=="__main__":main()
