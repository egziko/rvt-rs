#!/usr/bin/env python3
"""Bounded sequential public holdout M23 feature conversion, no research overrides."""
import argparse,hashlib,json,os,pathlib,resource,signal,subprocess,time
from verify_prefab_rcc_2027 import file_hashes
FEATURE="5ffd2176e1497ab125cb0e44edf52235ef3ca65fa1267b4dce086a2b329441d8"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def limits():
 resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,)*2)
 resource.setrlimit(resource.RLIMIT_FSIZE,(256*1024**2,)*2)
 resource.setrlimit(resource.RLIMIT_CPU,(120,120))
 resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("fixtures",type=pathlib.Path);p.add_argument("binary",type=pathlib.Path);p.add_argument("output",type=pathlib.Path);a=p.parse_args()
 if sha(a.binary)!=FEATURE:raise ValueError("wrong M23 feature digest")
 out=a.output.resolve();out.mkdir(mode=0o700,exist_ok=False)
 env={k:v for k,v in os.environ.items() if not k.startswith("RVT_")};env["SOURCE_DATE_EPOCH"]="946684800"
 runs=[]
 for name,stem in (("mep","Prefab_RCC_10storey_MEP"),("structure","Prefab_RCC_10storey")):
  source=(a.fixtures/(stem+".rvt")).resolve();pin=file_hashes(source)
  d=out/name;d.mkdir(mode=0o700)
  argv=[str(a.binary.resolve()),str(source),"-o","model.ifc","--mode","geometry","--revit-property-sets","--diagnostics","diagnostics.json","--takeoff-report","takeoff.json","--color-report","colors.json","--element-provenance","--export-decisions"]
  before=resource.getrusage(resource.RUSAGE_CHILDREN);start=time.monotonic()
  with (d/"run.log").open("xb") as f,(d/"run.err").open("xb") as err:
   child=subprocess.Popen(argv,cwd=d,env=env,stdout=f,stderr=err,preexec_fn=limits,start_new_session=True)
   try:exitcode=child.wait(timeout=150)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);exitcode=child.wait()
  after=resource.getrusage(resource.RUSAGE_CHILDREN)
  row={"scope":name,"source_sha256":pin["sha256"],"binary_sha256":FEATURE,"exit_code":exitcode,
       "wall_seconds_shared_environment_not_benchmark":time.monotonic()-start,
       "cumulative_max_rss_kib":after.ru_maxrss,
       "user_seconds":after.ru_utime-before.ru_utime,"system_seconds":after.ru_stime-before.ru_stime,
       "artifacts":{p.name:sha(p) for p in d.iterdir() if p.name in ("model.ifc","diagnostics.json","takeoff.json","colors.json")}}
  runs.append(row);print(json.dumps(row),flush=True)
 with (out/"runs.json").open("x") as f:json.dump(runs,f,indent=2);f.write("\n")
 return 0 if all(x["exit_code"]==0 and len(x["artifacts"])==4 for x in runs) else 2
if __name__=="__main__":raise SystemExit(main())
