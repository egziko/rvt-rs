#!/usr/bin/env python3
"""Source-only classification of unresolved M19 generic trim jumps.
No repair or tolerance change. Distinguish physical successor gap vs
large UV jump with native small path. Hermite path bounds are numerical
Bernstein control polygon estimates, not exact interval proofs.
"""
import argparse,collections,json,pathlib
import numpy as np
import recover_m19_uv as uv
from audit_m20_holdout_recovery import GROUPS,rows,verify_group,need

def classify_face(r):
 s=uv.Surface(r);jumps=[]
 for loop in r["loops"]:
  e=loop["edges"];UV=[np.array(x["uv"],float) for x in e]
  # Independently choose nearest endpoint pairing for each native successor,
  # but do not claim globally unique orientation or use these as mesh joins.
  ends=np.array([[v[0],v[-1]] for v in UV])
  pos=s.eval(ends.reshape(-1,2)).reshape(-1,2,3)
  rng=np.maximum(np.ptp(np.concatenate(UV),axis=0) if s.env is None else s.env[1]-s.env[0],1e-12)
  for i in range(len(UV)):
   j=(i+1)%len(UV);a,b=min(((a,b) for a in (0,1) for b in (0,1)),key=lambda x:np.linalg.norm(pos[i,x[0]]-pos[j,x[1]]))
   p,q=ends[i,a],ends[j,b]
   relative=float(np.linalg.norm((p-q)/rng,np.inf));gap=float(np.linalg.norm(pos[i,a]-pos[j,b])*304.8)
   path=float(np.linalg.norm(s.eval(np.linspace(p,q,17))-s.eval(p)[0],axis=1).max()*304.8)
   bound=None
   if s.c=="HermiteSurf":bound=float(s.h.path_bound(p,q)*304.8)
   if relative<=uv.REL_JOIN_MAX and max(path,0. if bound is None else bound)<=uv.JOIN_MAX_FT*304.8:continue
   category="large_native_physical_gap_or_path"
   if s.c=="HermiteSurf" and bound is not None and bound<=0.00001 and relative>uv.REL_JOIN_MAX:category="very_short_native_Hermite_path_estimate_large_uv_jump"
   if s.c=="RuledSurf" and s.profiles[1].c=="Point" and p[1]==q[1]==1. and relative>.02:category="exact_native_point_profile_constant_side"
   if gap<=.12 and path<=.12 and relative>.02 and category=="large_native_physical_gap_or_path":category="small_sampled_physical_path_large_uv_jump_unproved"
   jumps.append((category,relative,gap,path,bound))
 need(bool(jumps),"no independently observed problematic successor gap")
 return jumps

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
 out={}
 for g in ("office-1","housing-3","housing-5"):
  _,raw,_=verify_group(rows(a.input/(g+".jsonl")),rows(a.input/(g+".scope2.jsonl")),g)
  fs=[r for r in rows(a.input/(g+".mesh-local.jsonl")) if r.get("reason")=="unqualified trim jump or gap"]
  ct=collections.Counter();facec=collections.Counter();max_gap=0.;max_path=0.;max_bound=0.;short_bound=0.
  for q in fs:
   r=raw[(q["owner"],q["carrier"],q["face"])]
   try:j=classify_face(r)
   except ValueError:ct["unproved_reason"]+=1;facec["unproved_reason"]+=1;continue
   facec.update(set(z[0] for z in j));ct.update(z[0] for z in j)
   max_gap=max(max_gap,max(z[2] for z in j));max_path=max(max_path,max(z[3] for z in j));max_bound=max(max_bound,max(z[4] or 0 for z in j))
   short_bound=max(short_bound,max((z[4] or 0 for z in j if z[0]=="very_short_native_Hermite_path_estimate_large_uv_jump"),default=0))
  out[g]={"unqualified_trim_faces":len(fs),"observed_successor_categories":dict(ct),"face_category_memberships":dict(facec),"max_observed_endpoint_gap_mm":max_gap,"max_sampled_path_mm":max_path,"maximum_numerical_Hermite_bound_mm":max_bound,"maximum_very_short_Hermite_path_estimate_mm":short_bound}
 a.output.write_text(json.dumps({"classification_only":True,"no_repairs":True,"groups":out},indent=2,allow_nan=False))
 print(json.dumps(out,indent=2))
if __name__=="__main__":main()
