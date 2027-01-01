#!/usr/bin/env python3
"""Actual feature-capable ordinary CLI parity with combined normal fixture results."""
import argparse, json, pathlib
from regress import run,sha
p=argparse.ArgumentParser()
p.add_argument("binary",type=pathlib.Path);p.add_argument("normal_results",type=pathlib.Path)
p.add_argument("output",type=pathlib.Path);p.add_argument("fixtures",type=pathlib.Path,nargs="+")
a=p.parse_args()
cases=json.loads(a.normal_results.read_text())["cases"];out={}
byname={f.stem:f.resolve() for f in a.fixtures};assert len(byname)==len(a.fixtures)
selected={
"11_RoofByExtrusion":("off","on"),"rvt-holdout-office-2024":("off","on"),
"01_Walls":("on",),"12_Rooms_Door_Windows":("on",),
"ARK_NordicLCA_Housing_Terrain-Concrete_BuildingPermit":("on",),
"ARK_NordicLCA_Office_Terrain_Concrete_BuildingPermit":("on",),"VillaSavoye":("on",)}
for name,modes in selected.items():
    f=byname[name]
    for mode in modes:
        key=f"{name}-{mode}";expected=cases[key]
        assert sha(f)==expected["source_sha256"]
        result=run(a.binary.resolve(),f,a.output/key,["--recover-quantities"] if mode=="on" else [])
        assert result==expected["new_artifact_sha256"],key
        out[key]={"exact_artifacts":True,"source_sha256":sha(f),"artifact_sha256":result}
        print(key,"exact",flush=True)
summary={"feature_binary_sha256":sha(a.binary.resolve()),"normal_binary_sha256":json.loads(a.normal_results.read_text())["candidate_sha256"],
    "actual_feature_cases":len(out),"exact_artifact_hash_comparisons":4*len(out),"cases":out}
(a.output/"RESULTS.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps({k:v for k,v in summary.items() if k!="cases"}))
