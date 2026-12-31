#!/usr/bin/env python3
"""Reproduce native owner proof for the exact public RCC fixtures.

Outputs include native element IDs/raw owner diagnostics. Keep the output
directory local/private; publish only the sanitized audit aggregate.
"""
import argparse,hashlib,json,os,pathlib,resource,signal,subprocess
import ifcopenshell
from verify_prefab_rcc_2027 import file_hashes
# Previously compiled exact M20 native graph research library caller, not writer.
PROBE="42a795b2668abdd15c6606cc908cb7afab7010cb0979d2f54fb9b0ee69935141"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def limits():
 resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,)*2);resource.setrlimit(resource.RLIMIT_FSIZE,(32*1024**2,)*2)
 resource.setrlimit(resource.RLIMIT_CPU,(80,80));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("fixtures",type=pathlib.Path);p.add_argument("owner_probe",type=pathlib.Path);p.add_argument("new_private_dir",type=pathlib.Path);a=p.parse_args()
 if sha(a.owner_probe)!=PROBE:raise ValueError("probe release hash mismatch")
 a.new_private_dir.mkdir(mode=0o700,exist_ok=False)
 for scope,stem in (("mep","Prefab_RCC_10storey_MEP"),("structure","Prefab_RCC_10storey")):
  rvt=a.fixtures/(stem+".rvt");ifc=a.fixtures/(stem+".ifc")
  file_hashes(rvt);file_hashes(ifc)
  f=ifcopenshell.open(str(ifc))
  elements=[e for e in f.by_type("IfcElement") if not e.is_a("IfcOpeningElement")]
  rows={e.Tag:e.GlobalId for e in elements}
  if len(rows)!=len(elements) or not all(k and k.isdigit() and int(k)>0 for k in rows):raise ValueError("invalid source key census")
  data=a.new_private_dir/(scope+"-reference-owner-private.json")
  with data.open("x") as stream:json.dump(rows,stream)
  output=a.new_private_dir/(scope+"-native-guid-private.jsonl")
  with output.open("xb") as stream,(a.new_private_dir/(scope+"-native-guid.log")).open("xb") as err:
   child=subprocess.Popen([str(a.owner_probe.resolve()),str(rvt.resolve()),str(data.resolve())],
          stdout=stream,stderr=err,preexec_fn=limits,start_new_session=True,env={k:v for k,v in os.environ.items() if not k.startswith("RVT_")})
   try:code=child.wait(timeout=80)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);code=child.wait()
  if code!=0:raise ValueError("native owner probe failed")
  print(scope,len(rows),sha(output))
if __name__=="__main__":main()
