#!/usr/bin/env python3
"""Native reference diagnostic for the 66 exact public holdouts.

Source meshes generated independently; reference input is read-only.
Original M19 general review threshold 1 mm in both directions, no
coarse reference exception (unless separately independently proved;
this script does not do that), no source/quantity/IFC write.
"""
import argparse,collections,json,pathlib
import numpy as np
import audit_m19_complete_body as oracle
from audit_m20_holdout_recovery import GROUPS,BASE,rows,verify_group,need,local_key

def verify_source_mesh(rr,raw,meshes,model,roots):
 bykey={}
 for row in meshes:
  key=(*local_key(row),row["face"])
  need(key in raw and key not in bykey and row["tag"]==raw[key]["tag"] and row["class"]==raw[key]["class"],"bad source face mesh key")
  bykey[key]=row
 need(bykey.keys()==raw.keys(),"source face mesh census incomplete")
 for root in sorted(roots):
  placed=[r for k,r in rr.items() if k[0]==root]
  allkeys=[(*local_key(r),fid) for r in placed for fid in r["faces"]]
  if not all(bykey[k]["kind"]=="source_face_mesh" for k in allkeys):continue
  out=[]
  for r in placed:
   for fid in r["faces"]:out.append(oracle.checked_mesh(bykey[(*local_key(r),fid)],r,"local_feet"))
  need(bool(out),"empty source mesh")
  yield root,np.concatenate(out)

def bbox_delta(a,b):
 A=a.reshape(-1,3);B=b.reshape(-1,3)
 return float(max(np.abs(A.min(0)-B.min(0)).max(),np.abs(A.max(0)-B.max(0)).max())*304.8)

def score(a,b):
 w=oracle.ref.wc
 A=w.m11.samples(a);B=w.m11.samples(b)
 d=lambda x,y:max(w.surface_distance(x[i:i+1_000_000],y)*304.8 for i in range(0,len(x),1_000_000))
 return dict(source_to_reference_mm=d(A,b),reference_to_source_mm=d(B,a),
  source_vertex_to_reference_mm=d(np.unique(a.reshape(-1,3),axis=0),b),
  reference_vertex_to_source_mm=d(np.unique(b.reshape(-1,3),axis=0),a),
  source_samples=len(A),reference_samples=len(B),world_aabb_delta_mm=bbox_delta(a,b))

def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ("repo","fixtures","baseline","input","output","bvh"):p.add_argument("--"+k,type=pathlib.Path,required=True)
 p.add_argument("--model",choices=("office","housing"),action="append")
 p.add_argument("--ido-only",action="store_true",help="compare one representative current owner each, not all19 numeric scores")
 p.add_argument("--toilet-only",action="store_true",help="one exact native toilet occurrence; not all6 numeric scores")
 a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 oracle.ref.wc.setup(a.repo);oracle.ref.wc.MAX_TRIANGLES=500_000;oracle.enable_bvh(a.bvh)
 for model in a.model or ["office","housing"]:
  pin=oracle.ref.PINS[model]
  bp=a.baseline/model/"base"/"model.ifc";rp=a.fixtures/f"ARK_NordicLCA_{model.capitalize()}_Concrete_As-Built_Revit.ifc"
  need(oracle.ref.digest(bp)==BASE[model] and oracle.ref.digest(rp)==pin["reference"],"reference or baseline hash mismatch")
  bm=oracle.ref.wc.ifc.open(str(bp));rm=oracle.ref.wc.ifc.open(str(rp))
  bf=oracle.ref.site_frame(bm);rf=oracle.ref.site_frame(rm)
  bq={int(e.Tag):e for e in bm.by_type("IfcSanitaryTerminal") if str(e.Tag).isdigit()}
  rq={int(e.Tag):e for e in rm.by_type("IfcSanitaryTerminal") if str(e.Tag).isdigit()}
  # Strict record and reference identity for every requested holdout,
  # even when its source mesh is incomplete.
  for g,(mm,family,roots) in GROUPS.items():
   if mm!=model or (a.ido_only and g!="office-2") or (a.toilet_only and g!="housing-3"):continue
   leaf_counts=[]
   for root in roots:
    b=bq[root];ref=rq[root];need(b.GlobalId==ref.GlobalId and b.Name==ref.Name==f"{family}:{root}","baseline/reference GUID Tag/name mismatch")
    need(sum(e.GlobalId==b.GlobalId for e in bm.by_type("IfcElement"))==sum(e.GlobalId==b.GlobalId for e in rm.by_type("IfcElement"))==1,"ambiguous GUID")
    vals=oracle.ref.inv.props(b)
    need(oracle.ref.field(vals,"BodySource",str)=="partition_element_record_bbox" and oracle.ref.field(vals,"ProfileResolved",bool) is False,"not exact refusal fallback")
    ref_reason=oracle.ref.field(vals,"SavedMeshRefusal",str)
    need(ref_reason.startswith("partial:") and ref_reason not in ("partial: unsupported surface HermiteSurf","partial: unsupported faceted topology"),"not an unseen scoped refusal")
    rep,leaves=oracle.ref.wc.body_leaf_items(ref);leaf_counts.append(len(leaves))
   out={"model":model,"group":g,"family":family,"exact_baseline_reference_identity_count":len(roots),"reference_leaf_count_range":[min(leaf_counts),max(leaf_counts)],
    "geometry_changed":False,"quantities_changed":False,"continuous_reference_bound_certified":False,"reference_used_to_generate_geometry":False,"source_complete_occurrence_scores":[]}
   if g in ("office-0","housing-4") or a.ido_only or a.toilet_only:
    rr,raw,proof=verify_group(rows(a.input/(g+".jsonl")),rows(a.input/(g+".scope2.jsonl")),g)
    scored_roots={2576358,2607905} if a.ido_only else ({1496170} if a.toilet_only else roots)
    for root,t in verify_source_mesh(rr,raw,rows(a.input/(g+".measured-mesh-local.jsonl")),model,scored_roots):
     b=bq[root];ref=rq[root];nt,cls,counts=oracle.ref.mesh(rm,ref,rf);box,_,_=oracle.ref.mesh(bm,b,bf)
     need(len(box)==12,"record box is not twelve faces")
     src=score(t,nt);base=score(box,nt)
     accepted=bool(src['source_to_reference_mm']<=1. and src['reference_to_source_mm']<=1. and
        src['source_to_reference_mm']<base['source_to_reference_mm'] and src['reference_to_source_mm']<base['reference_to_source_mm'])
     out["source_complete_occurrence_scores"].append({"source_triangles":len(t),"native_reference_triangles":len(nt),
      "reference_leaf_classes":dict(cls),"native_reference_leaf_count":sum(cls.values()),
      "source":src,"baseline":base,"strict_review_1mm_gate_pass":accepted})
     print(g,root,len(t),f"{src['source_to_reference_mm']:.6f}",f"{src['reference_to_source_mm']:.6f}",accepted,flush=True)
   out["source_complete_occurrence_count"]=len(out["source_complete_occurrence_scores"]);out["strict_review_1mm_gate_pass_count"]=sum(x["strict_review_1mm_gate_pass"] for x in out["source_complete_occurrence_scores"])
   out["scored_occurrence_scope"]="one representative per two exact current owners" if a.ido_only else ("one exact native toilet occurrence; other source-complete roots not scored" if a.toilet_only else "all source-complete scoped roots")
   (a.output/(g+(".ido-representative-reference-aggregate.json" if a.ido_only else (".toilet-representative-reference-aggregate.json" if a.toilet_only else ".reference-aggregate.json")))).write_text(json.dumps(out,indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
