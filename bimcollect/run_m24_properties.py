#!/usr/bin/env python3
"""Run bounded same-source M23/M24 MEP native properties A/B controls."""
import argparse,hashlib,json,os,pathlib,resource,signal,subprocess,time
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def limits():
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,)*2)
    resource.setrlimit(resource.RLIMIT_FSIZE,(256*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU,(120,120))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=pathlib.Path);p.add_argument("source",type=pathlib.Path);p.add_argument("output",type=pathlib.Path)
    p.add_argument("--properties",action=argparse.BooleanOptionalAction,default=True)
    a=p.parse_args()
    source=a.source.resolve();binary=a.binary.resolve()
    if sha(source)!="5aaa07ae145a2edb6be275b10e1512f04088e144828925b34c21902d74d0d25c":raise ValueError("wrong source")
    out=a.output.resolve();out.mkdir(mode=0o700,exist_ok=False)
    env={k:v for k,v in os.environ.items() if not k.startswith("RVT_")};env["SOURCE_DATE_EPOCH"]="946684800"
    argv=[str(binary),str(source),"-o","model.ifc","--mode","geometry"]
    if a.properties:argv.append("--revit-property-sets")
    argv.extend(["--diagnostics","diagnostics.json","--takeoff-report","takeoff.json","--color-report","colors.json","--element-provenance","--export-decisions"])
    start=time.monotonic()
    with (out/"run.log").open("xb") as log,(out/"run.err").open("xb") as err:
        child=subprocess.Popen(argv,cwd=out,env=env,stdout=log,stderr=err,preexec_fn=limits,start_new_session=True)
        try:status=child.wait(timeout=150)
        except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);status=child.wait()
    result={"source_sha256":sha(source),"binary_sha256":sha(binary),"properties_enabled":a.properties,"exit_code":status,"wall_seconds_shared_environment_not_benchmark":time.monotonic()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,"artifacts":{name:sha(out/name) for name in ["model.ifc","diagnostics.json","takeoff.json","colors.json"] if (out/name).is_file()}}
    with (out/"run.json").open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps(result),flush=True)
    return 0 if status==0 and len(result["artifacts"])==4 else 2
if __name__=="__main__":raise SystemExit(main())
