#!/usr/bin/env python3
"""Bridge M24 v1 validated actual-writer MEP evidence to v2 exact outputs."""
import hashlib,json,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parent.parent
work=pathlib.Path(__file__).resolve().parent
binary=root/"m24-binaries/m24-feature-v2"
source=root/"m24-mep-corpus/pinned/Prefab_RCC_10storey_MEP.rvt"
runner=root/"m24-params/run_m24_properties.py"
baseline=root/"m24-params"
v1="599f6d2e634657267bea53e19da61239e936bb9ad5f80428feba343efaec3b12"
source_pin="5aaa07ae145a2edb6be275b10e1512f04088e144828925b34c21902d74d0d25c"
artifacts=("model.ifc","diagnostics.json","takeoff.json","colors.json")
def sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def require(cond,msg):
    if not cond: raise RuntimeError(msg)
def main():
    require(sha(source)==source_pin,"source pin mismatch")
    expected={}
    for mode in ("on","off"):
        b=baseline/f"actual-mep-{mode}"
        record=json.loads((b/"run.json").read_text())
        require(record["source_sha256"]==source_pin and record["binary_sha256"]==v1 and record["exit_code"]==0 and record["properties_enabled"]==(mode=="on"),f"invalid v1 run {mode}")
        require(set(record["artifacts"])==set(artifacts),f"bad v1 artifact set {mode}")
        expected[mode]={n:sha(b/n) for n in artifacts}
        require(expected[mode]==record["artifacts"],f"v1 artifact hash changed {mode}")
    deadline=time.monotonic()+900
    v2=None
    while time.monotonic()<deadline:
        if binary.is_file() and binary.stat().st_size>30_000_000:
            s=sha(binary)
            time.sleep(2)
            if binary.stat().st_size>30_000_000 and sha(binary)==s:
                v2=s
                break
        time.sleep(5)
    require(v2 is not None and v2!=v1,"v2 build not ready or equal to v1")
    result={"scope":"M24 pinned MEP actual writer v2 vs v1 exact artifact equivalence","source_sha256":source_pin,"v1_binary_sha256":v1,"v2_binary_sha256":v2,"source_date_epoch":946684800,"runner_sha256":sha(runner),"runs":[]}
    for mode in ("on","off"):
        out=work/f"v2-actual-{mode}"
        proc=subprocess.run([sys.executable,str(runner),str(binary),str(source),str(out),"--properties" if mode=="on" else "--no-properties"],check=False)
        require(proc.returncode==0,f"v2 control failed {mode}")
        record=json.loads((out/"run.json").read_text())
        require(record["source_sha256"]==source_pin and record["binary_sha256"]==v2 and record["exit_code"]==0 and record["properties_enabled"]==(mode=="on"),f"bad v2 run record {mode}")
        actual={n:sha(out/n) for n in artifacts}
        require(actual==record["artifacts"],f"v2 artifact changed {mode}")
        matches={n:actual[n]==expected[mode][n] for n in artifacts}
        result["runs"].append({"properties_enabled":mode=="on","exit_code":record["exit_code"],"v1_artifact_sha256":expected[mode],"v2_artifact_sha256":actual,"artifact_matches":matches,"all_exact":all(matches.values())})
        if not all(matches.values()):
            result["passed"]=False
            (work/"mismatch.json").write_text(json.dumps(result,indent=2)+"\n")
            raise RuntimeError(f"unexpected v2 artifact delta {mode}: {matches}")
    require(sha(binary)==v2 and sha(source)==source_pin,"source or binary changed during runs")
    result["exact_artifacts"]=sum(sum(r["artifact_matches"].values()) for r in result["runs"])
    result["expected_artifacts"]=8
    result["passed"]=result["exact_artifacts"]==8
    result["interpretation"]="Exact output equality transfers the v1 actual-writer MEP endpoint and metadata validation to this v2 build; no new quantity, geometry, or general production qualification."
    with (work/"M24-V2-MEP-PARITY-PUBLIC-RESULTS.json").open("x") as f: json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
