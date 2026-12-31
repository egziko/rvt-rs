#!/usr/bin/env python3
"""Reproduce exact M23/M24 candidate feature CLI structure A/B, optional recovery."""
import argparse, hashlib,json,os,pathlib,resource,signal,subprocess,time
SOURCE="dbffd4f58536a3fa1617529e195a162979ed7bd6ba78ec2426195933a63c6d4f"
ARTS={"model.ifc","diagnostics.json","takeoff.json","colors.json"}
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def limits():
 resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,)*2)
 resource.setrlimit(resource.RLIMIT_FSIZE,(256*1024**2,)*2)
 resource.setrlimit(resource.RLIMIT_CPU,(120,120))
 resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('binary','source','output'):p.add_argument(k,type=pathlib.Path)
 p.add_argument("--binary-sha256",required=True)
 p.add_argument("--recover-quantities",action="store_true")
 a=p.parse_args()
 assert sha(a.source)==SOURCE and sha(a.binary)==a.binary_sha256
 a.output.mkdir(mode=0o700,exist_ok=False)
 env={k:v for k,v in os.environ.items() if not k.startswith("RVT_")};env["SOURCE_DATE_EPOCH"]="946684800"
 argv=[str(a.binary.resolve()),str(a.source.resolve()),"-o","model.ifc","--mode","geometry","--revit-property-sets","--diagnostics","diagnostics.json","--takeoff-report","takeoff.json","--color-report","colors.json","--element-provenance","--export-decisions"]
 if a.recover_quantities:argv.append("--recover-quantities")
 start=time.monotonic()
 with (a.output/"run.log").open("xb") as f,(a.output/"run.err").open("xb") as err:
  child=subprocess.Popen(argv,cwd=a.output,env=env,stdout=f,stderr=err,preexec_fn=limits,start_new_session=True)
  try:status=child.wait(timeout=150)
  except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);status=child.wait()
 report=dict(source_sha256=sha(a.source),binary_sha256=sha(a.binary),recover_quantities=a.recover_quantities,exit_code=status,wall_seconds_shared_environment_not_benchmark=time.monotonic()-start,artifacts={p.name:sha(p) for p in a.output.iterdir() if p.name in ARTS})
 (a.output/"run.json").write_text(json.dumps(report,indent=2)+"\n")
 print(json.dumps(report),flush=True)
 assert status==0 and set(report["artifacts"])==ARTS
if __name__=="__main__":main()
