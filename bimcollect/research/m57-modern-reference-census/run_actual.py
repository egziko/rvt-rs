#!/usr/bin/env python3
"""Run exact pinned M55 with recovery off/on; aggregate hashes only."""
from pathlib import Path
import argparse, os, hashlib, subprocess, json
p=argparse.ArgumentParser()
p.add_argument("--binary",type=Path,required=True)
p.add_argument("--out",type=Path,required=True)
p.add_argument("rvt",type=Path,nargs="+")
a=p.parse_args()
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
binary=a.binary.resolve()
assert sha(binary)=="ebbcdd8b68f2e88d247514c56597c5a376d88a452da679e13da5fad474d4d1cb"
env={k:v for k,v in os.environ.items() if not k.startswith("RVT_") and k!="LD_PRELOAD"}
env["SOURCE_DATE_EPOCH"]="0"
out={}
for src in a.rvt:
    for mode in ("off","on"):
        case=src.stem+"-"+mode
        d=a.out/case
        d.mkdir(parents=True,exist_ok=False)
        args=[str(binary),str(src.resolve()),"-o","model.ifc","--mode","geometry","--diagnostics","diagnostics.json","--element-provenance","--export-decisions","--takeoff-report","takeoff.json","--color-report","color.json"]
        if mode=="on":args+=["--recover-quantities"]
        with (d/"cli.log").open("wb") as log:
            r=subprocess.run(args,cwd=d,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=120)
        if r.returncode!=0:raise RuntimeError(f"{case}: conversion failed {r.returncode}")
        out[case]={"source_sha256":sha(src),"binary_sha256":sha(binary),"artifact_sha256":{n:sha(d/n) for n in ("model.ifc","diagnostics.json","takeoff.json","color.json")}}
        print(case,"success",flush=True)
        (a.out/"hashes.json").write_text(json.dumps(out,indent=2)+"\n")
