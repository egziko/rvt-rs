#!/usr/bin/env python3
"""Frozen generic M19 source meshing on 66 additional exact public fixture occurrences.

Does not admit M19 sink-specific continuation, pole, trim refinement, or
calibrated reference exceptions. Mesh phase does not read reference IFC.
Repeated local owner/carriers are counted at every exact source placement;
only local tessellation is cached. No IFC/quantity writes.
"""
from __future__ import annotations
import argparse, collections, hashlib, json, math, pathlib, sys
import numpy as np
import shapely
import recover_m19_uv as uv
import audit_m19_complete_body as oracle

GROUPS = {
 'office-0':('office','Shower_columns_15486:SU-1',{1832412,1832470,1832474,2633693,2633699,2633700,2635599,2637085,3085056,3085101}),
 'office-1':('office','Sense_Public_allas:PA-3.LE',{1832499,2633697,2772003,2794368,3015343,3081138,3110113,3112720,3120731,3121300,3121315,3121881,3121896,3123895,3123926}),
 'office-2':('office','IDO Glow washbasin 11461_11561:PA-4',{2576358,2607905,3098229,3098231,3098750,3099568,3099570,3100813,3100815,3121345,3121347,3121357,3121359,3121926,3121928,3121938,3121940,3178262,3184669}),
 'housing-3':('housing','seinäwc-istuin:WC-2',{1496170,1550892,1566646,1961429,1974892,1975380}),
 'housing-4':('housing','Suihku 1:SU-1',{1533072,1551324,1551382,1567051,1567097,1716676,1716830,1961433,1969139,1974896,1975384}),
 'housing-5':('housing','Allas LE:PA-2.LE',{1546452,1551378,1567093,1692996,1722818}),
}
BASE = {'office':'2344baffc1d0df1e9f11b8466f622859176cd0db0a41eb003f2ff5393b3ddf0c',
'housing':'b4444f1d5f3fd04d565a25d10daf4f8ad4dbf4c3f06a87708468df4bc350fa96'}
need=oracle.require

def rows(path):
 with open(path) as f:return [json.loads(x) for x in f if x.strip()]

def occurrence_key(r):
 m=np.asarray(r["transform"],float)
 need(m.shape==(4,4) and np.isfinite(m).all() and np.array_equal(m[3],[0,0,0,1]),"bad native affine transform")
 need(np.allclose(m[:3,:3]@m[:3,:3].T,np.eye(3),atol=1e-8,rtol=0),"nonorthonormal native transform")
 need(abs(abs(np.linalg.det(m[:3,:3]))-1)<1e-8,"nonrigid source pose")
 return (r["root"],r["owner"],r["carrier"],tuple(float(x).hex() for x in m.ravel()))

def local_key(r):return (r["owner"],r["carrier"])

def verify_group(raw, scope, group):
 model,family,ids=GROUPS[group];pin=oracle.ref.PINS[model]
 for a in (raw,scope):
  h=a[0];need(h["kind"]=="header" and h["file_sha"]==pin["rvt"] and set(h["roots"])==ids and len(h["roots"])==len(ids) and h["saved"]==h["layout"]==2024,"wrong exact source header")
  need(a[-1]["kind"]=="pointer_census","truncated raw/scope source witness")
 need(raw[0]["schema_sha"]==scope[0]["schema_sha"] and scope[0]["detail"]==3,"schema/detail mismatch")
 need(not any(r["kind"] in ("raw_face_refusal","selected_carrier_refusal") for r in raw),"refused exact raw face/selected carrier")
 ar={}; br={}
 for a,d,k in [(raw,ar,"root"),(scope,br,"selection")]:
  for r in a:
   if r["kind"]==k:
    need(r["root"] not in d,"duplicate selected root")
    d[r["root"]]=r
 need(ar.keys()==br.keys()==ids,"root set mismatch")
 rr={};ss={}
 for a,d in [(raw,rr),(scope,ss)]:
  for r in a:
   if r["kind"]=="carrier":
    k=occurrence_key(r);need(k not in d and r["hidden"] is False and r["filtered"] is False,"duplicate or nonvisible placement")
    d[k]=r
 need(rr.keys()==ss.keys(),"independent occurrence matrix census mismatch")
 frows={}
 for r in raw:
  if r["kind"]=="raw_face":
   k=(*local_key(r),r["face"]);need(k not in frows,"duplicate face")
   frows[k]=r
 for root in ar:
  a,b=ar[root],br[root];need(a["body_sha"]==b["root_sha"] and not a["diagnostics"] and not b["traversal_diagnostics"],"root hash/traversal mismatch")
  n=sum(k[0]==root for k in rr)
  need(a["selected"]==b["selected_carriers"]==n,"placed carrier count mismatch")
 for k,a in rr.items():
  b=ss[k]
  need(a["owner_body_sha"]==b["owner_sha"] and b["class"]=="Geometry","carrier identity mismatch")
  fs=b["faces"]
  need(a["faces"]==sorted(r["face_index"] for r in fs) and b["face_count"]==len(fs),"exact carrier face count mismatch")
  if not fs:
   need(b["exact_empty_vectors"] is True and b.get("empty_tag")==b.get("empty_geometry_tag")==-1,"native empty vector proof absent")
  else:need(b["exact_empty_vectors"] is False,"nonempty carrier marked empty")
  for f in fs:
   r=frows[(*local_key(a),f["face_index"])]
   need(r["class"]==f["surface"] and r["tag"]==f["tag"],"source surface/tag mismatch")
 # M19's own strict raw topology admission uses each (root, owner,carrier)
 # only once, since its original tested family never repeats a local owner.
 # Verify all distinct *local* carriers there; independent rw<->scope keys
 # above preserve every original placement and exact native matrix separately.
 local_raw=[];cache=set();local_counts=collections.Counter()
 for r in raw:
  if r["kind"]=="carrier":
   k=(r["root"],*local_key(r))
   if k not in cache:cache.add(k);local_raw.append(r);local_counts[r["root"]]+=1
  else:local_raw.append(dict(r) if r["kind"]=="root" else r)
 for r in local_raw:
  if r["kind"]=="root":r["selected"]=local_counts[r["root"]]
 uv.PIN={pin["rvt"]:ids}
 proof=uv.validate_raw(local_raw)
 # The M19 generic orient_ring function has one explicit measured tag61
 # continuation. Refuse that signature on any unseen holdout carrier:
 # no M19 fixture-specific refinements or pole helper invoked here.
 need(not any((r["carrier"]==417 and r["face"]==858 and r["tag"]==61) or (r["carrier"]==384 and r["tag"] in (14,64,67,140,146)) for r in frows.values()),"M19 measured-specific signature on holdout")
 proof.update({"all_selected_occurrence_matrices_verified":len(rr),
  "reused_local_carrier_placements":len(rr)-len(cache),
  "independent_raw_empty_occurrences":sum(not r["faces"] for r in rr.values()),
  "all_raw_pointer_witnesses_complete":True})
 return rr,frows,proof

def mesh_group(raw,scope,group,dest):
 rr,frows,proof=verify_group(raw,scope,group)
 stats=collections.Counter();failure=collections.Counter();cls=collections.defaultdict(collections.Counter);out={}
 max_sag=max_gap=0.
 with open(dest,"w") as f:
  for key,r in sorted(frows.items()):
   try:
    m=uv.mesh_face(r,False);stats["passed"]+=1;stats["triangles"]+=len(m["triangles"]);cls[r["class"]]["passed"]+=1
    max_sag=max(max_sag,m["sampled_sag_ft"]*304.8);max_gap=max(max_gap,m["join_gap_ft"]*304.8)
    out[key]=True
    z={"kind":"source_face_mesh",**{k:r[k] for k in ("owner","carrier","face","class","tag")},**m}
   except (ValueError,shapely.errors.GEOSException,KeyError,ArithmeticError) as e:
    out[key]=False;stats["refused"]+=1
    reason=str(e).split(": ")[0][:120]
    failure[reason]+=1;cls[r["class"]]["refused"]+=1
    z={"kind":"source_face_refusal",**{k:r[k] for k in ("owner","carrier","face","class","tag")},"reason":reason}
   f.write(json.dumps(z)+"\n");f.flush()
 complete=[];partial=[]
 for root in GROUPS[group][2]:
  rs=[r for k,r in rr.items() if k[0]==root]
  expected=[(*local_key(r),fid) for r in rs for fid in r["faces"]]
  need(expected,"empty whole selected source body")
  n=sum(out[k] for k in expected)
  (complete if n==len(expected) else partial).append((root,n,len(expected)))
 s={"group":group,"root_count":len(complete)+len(partial),"strict_general_source_complete_roots":len(complete),
 "unique_local_faces":len(frows),"stats":dict(stats),"refusals":dict(failure),"surface_face_outcomes":{k:dict(v) for k,v in cls.items()},
 "complete_placed_faces":sum(x[1] for x in complete+partial),"all_selected_placed_faces":sum(x[2] for x in complete+partial),
 "maximum_sampled_sag_mm":max_sag,"maximum_source_join_path_mm":max_gap,"raw_topology_proof":proof}
 return s

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);p.add_argument("--group",choices=GROUPS,action="append");a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True)
 for g in a.group or GROUPS:
  r=mesh_group(rows(a.input/(g+".jsonl")),rows(a.input/(g+".scope2.jsonl")),g,a.output/(g+".mesh-local.jsonl"))
  (a.output/(g+".mesh-aggregate.json")).write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False))
  print(json.dumps(r),flush=True)

if __name__=="__main__":main()
