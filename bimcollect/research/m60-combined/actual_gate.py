#!/usr/bin/env python3
import argparse,hashlib,json,pathlib,subprocess,sys
p=argparse.ArgumentParser();p.add_argument("source",type=pathlib.Path);p.add_argument("binary",type=pathlib.Path);p.add_argument("regression",type=pathlib.Path);p.add_argument("output",type=pathlib.Path);p.add_argument("roof",type=pathlib.Path);p.add_argument("office",type=pathlib.Path);a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=False)
policy=json.loads((a.source/"bimcollect/production/policy.shadow.example.json").read_text())
policy["converter_sha256"]=hashlib.sha256(a.binary.read_bytes()).hexdigest()
path=a.output/"policy.json";path.write_text(json.dumps(policy,indent=2)+"\n")
assert not policy["qualified_sources"]
out={}
for label,f in (("roof",a.roof),("slab",a.office)):
    d=a.regression/(f.stem+"-on")/"new";report=a.output/(label+".json")
    cmd=[sys.executable,str(a.source/"bimcollect/production/acceptance_gate.py"),"--policy",str(path),"--report",str(report),"--input",str(f),
      "--converter-sha256",policy["converter_sha256"],"--ifc",str(d/"model.ifc"),"--diagnostics",str(d/"diagnostics.json"),
      "--takeoff",str(d/"takeoff.json"),"--colors",str(d/"color.json")]
    r=subprocess.run(cmd,timeout=120)
    assert r.returncode==2,label
    x=json.loads(report.read_text());assert not x["admitted"] and x["status"]=="fallback"
    assert "source_not_qualified" in x["reasons"]
    assert ("suppressed_provisional_quantities_unqualified" in x["reasons"])==(label=="slab")
    assert x["audit"]["error_count"]==0,x["audit"]
    for key,name in {"ifc":"model.ifc","diagnostics":"diagnostics.json","takeoff":"takeoff.json","colors":"color.json"}.items():
        assert x["bindings"]["artifact_sha256"][key]==hashlib.sha256((d/name).read_bytes()).hexdigest()
    out[label]={"exit":r.returncode,"reasons":x["reasons"],"coverage":x["quantity_coverage"],"audit_errors":x["audit"]["error_count"],"audit_warnings":x["audit"]["warning_count"],"exact_artifact_binding":True}
(a.output/"RESULTS.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps(out,indent=2))
