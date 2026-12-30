#!/usr/bin/env python3
"""Measured six exact GArc->Point native ruled sides, source-only.
All other mixed-fixture refusals remain. No new tolerance, IFC or Qto."""
import argparse,copy,json,pathlib
import numpy as np
import recover_m19_uv as uv
from audit_m20_holdout_recovery import rows,verify_group,need
OWNERS={1611986:"7589f9cb9f5738b72593202abc90e8a8dc48ac1701ed3620619ac8cb1bd09c63",1661132:"f9f7719a99f591df812038b60a468e59e7e778aab8fe3e3431648982726f32d3"}
FACES={1560:587,1562:594,1566:608}
def fix(row):
 row=copy.deepcopy(row);s=uv.Surface(row)
 need(s.c=="RuledSurf" and s.profiles[0].c=="GArc" and s.profiles[1].c=="Point" and row["tag"]==FACES[row["face"]],"not measured GArc to Point ruled side")
 done=0
 for loop in row['loops']:
  UV=[np.array(e['uv']) for e in loop['edges']]
  for i,(a,b) in enumerate(zip(UV,UV[1:]+UV[:1])):
   cand=[(float(np.linalg.norm(s.eval([a[j]])[0]-s.eval([b[k]])[0])),j,k,a[j],b[k]) for j in (0,-1) for k in (0,-1)]
   d,j,k,p0,q0=min(cand,key=lambda z:z[0])
   if p0[1]==q0[1]==1. and {p0[0],q0[0]}=={0.,1.}:
    need(d==0 and np.array_equal(s.eval([p0,q0])[0],s.eval([p0,q0])[1]),"point side not physically equal")
    app=np.array([q0]);loop['edges'][i]['refined_uv']=(np.vstack([a,app]) if j==-1 else np.vstack([app[::-1],a])).tolist();done+=1
 need(done==1,"exact terminal native constant side absent")
 return uv.mesh_face(row,False)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
 g='office-1';rr,raw,_=verify_group(rows(a.input/(g+'.jsonl')),rows(a.input/(g+'.scope2.jsonl')),g)
 need({r['owner']:r['owner_body_sha'] for r in rr.values() if r['owner'] in OWNERS and r['carrier']==366}==OWNERS,"exact mixed native owner changed")
 results=[];expected={(o,366,f) for o in OWNERS for f in FACES}
 before={(r['owner'],r['carrier'],r['face']):r for r in rows(a.input/(g+'.mesh-local.jsonl'))}
 need({k for k,r in before.items() if r.get("reason")=="unqualified trim jump or gap"}==expected,"frozen point-side failure scope changed")
 for k in sorted(expected):
  m=fix(raw[k]);results.append({"tag":raw[k]["tag"],"triangles":len(m["triangles"]),"sampled_sag_mm":m["sampled_sag_ft"]*304.8})
 a.output.write_text(json.dumps({"source_only":True,"complete_source_occurrences":0,"exact_constant_side_faces":len(results),"remaining_distinct_failures":sum(r["kind"]=="source_face_refusal" for r in before.values())-len(results),
   "new_source_triangles":sum(r["triangles"] for r in results),"maximum_sampled_sag_mm":max(r["sampled_sag_mm"] for r in results),"results":results},indent=2,allow_nan=False))
if __name__=="__main__":main()
