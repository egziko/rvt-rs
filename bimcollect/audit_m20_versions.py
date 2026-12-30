#!/usr/bin/env python3
"""Additional five pinned public 2019/2020/2022/2026/2027 default controls.
All exports run with exact fixed timestamp, no RVT research environment.
Compare source and all four artifact hashes before reporting timings.
No model bytes or output artifacts are published.
"""
import argparse,hashlib,json,os,pathlib,resource,subprocess,time
PINS={
"AA-SingleDwellingHouse-RVT-CIADD":(2026,"eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654"),
"rvt-holdout-2022":(2022,"59216547964bf69855fb14260cd52fa41c2d0e2ffba63c96ec4ca33d2307788f"),
"rvt-holdout-2027":(2027,"7d1301e1a924996ad56ace01ec30246cb8e26d355a38b2f70db526a01321ccca"),
"walls-2019-function":(2019,"5b63607016c4d8a748bbfbd0ae4d5b9a0af42419828b66d73ccd6981654bdfa5"),
"rooms-lshape-2020":(2020,"5273fe08428e3ff6836768bae71ead06679181658c4521cfed03ee2b706635fd"),
}
ARTIFACTS=("model.ifc","diagnostics.json","takeoff.json","colors.json")
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(binary,root,out):
    fs={p.stem:p for p in root.rglob("*.rvt") if p.stem in PINS}
    if set(fs)!=set(PINS):raise ValueError("missing pinned public model")
    env={k:v for k,v in os.environ.items() if not k.startswith("RVT_")}
    env["SOURCE_DATE_EPOCH"]="946684800"
    result={}
    for name,(year,expected) in PINS.items():
        f=fs[name]
        if digest(f)!=expected:raise ValueError(f"source digest mismatch {name}")
        d=out/name;d.mkdir(parents=True)
        args=["--mode","geometry","--revit-property-sets","--diagnostics",str(d/"diagnostics.json"),"--takeoff-report",str(d/"takeoff.json"),"--recover-quantities","--color-report",str(d/"colors.json"),"--element-provenance","--export-decisions"]
        t=time.perf_counter();r0=resource.getrusage(resource.RUSAGE_CHILDREN)
        with (d/"run.log").open("w") as log:subprocess.run([str(binary.resolve()),str(f),"-o",str(d/"model.ifc"),*args],stdout=log,stderr=log,env=env,check=True)
        r=resource.getrusage(resource.RUSAGE_CHILDREN)
        row={"source_sha256":expected,"release":year,"artifact_sha256":{n:digest(d/n) for n in ARTIFACTS},"wall_s":time.perf_counter()-t,
             "cpu_s":r.ru_utime+r.ru_stime-r0.ru_utime-r0.ru_stime,"binary_sha256":digest(binary)}
        actual=json.loads((d/"diagnostics.json").read_text())["input"]["revit_version"]
        if int(actual)!=year:raise ValueError(f"unexpected saved release {actual} for {name}")
        (d/"run-result.json").write_text(json.dumps(row,indent=2)+"\n")
        result[name]=row
    return result
def compare(base,candidate):
    for name in PINS:
        if base[name]["source_sha256"]!=candidate[name]["source_sha256"] or base[name]["artifact_sha256"]!=candidate[name]["artifact_sha256"]:
            raise ValueError(f"default artifact mismatch {name}")
    return {"exact_models":len(PINS),"exact_artifacts":len(PINS)*len(ARTIFACTS),"models":{n:{"base":base[n],"candidate":candidate[n]} for n in PINS},
            "timing_note":"One actual run per version; concurrent activity can distort timing. Not a speed benchmark."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--baseline",type=pathlib.Path,required=True);p.add_argument("--candidate",type=pathlib.Path,required=True);p.add_argument("--fixtures",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
    if a.output.exists():raise ValueError("new output directory required")
    print(json.dumps(compare(run(a.baseline,a.fixtures,a.output/"baseline"),run(a.candidate,a.fixtures,a.output/"candidate")),indent=2))
if __name__=="__main__":main()
