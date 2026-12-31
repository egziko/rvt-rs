#!/usr/bin/env python3
"""Pinned research aggregate, no matching by proximity, no registration fit.
Input native census is private output of probe_native.rs for exact pinned RVT.
"""
import argparse,json,hashlib,collections as C
from pathlib import Path
import numpy as np
import ifcopenshell as I
import ifcopenshell.geom
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.unit import calculate_unit_scale
from ifcopenshell.util.element import get_psets
from rvt_identity_alias import sha,derived,generated
VP="25f3f21240fbe3c4ed7b2cc90d5072fd81d0535f1bbed911ca653d7d92d88c46"
RP="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba"
CP="8e16327d6867f923f0495a654495b5d6be8aa69762d620d0d0f31a446daa208d"
def site_frame(m):
 s=m.by_type("IfcSite");assert len(s)==1
 p=get_local_placement(s[0].ObjectPlacement);r=p[:3,:3];scale=calculate_unit_scale(m)
 assert np.all(np.isfinite(p)) and np.allclose(r@r.T,np.eye(3),atol=1e-9) and abs(np.linalg.det(r)-1)<1e-9
 for c in m.by_type("IfcGeometricRepresentationContext",include_subtypes=False):
  w=ifcopenshell.util.placement.get_axis2placement(c.WorldCoordinateSystem);assert np.allclose(w,np.eye(4),atol=1e-9)
 return p,scale
def metric(vals):
 vals=[float(v) for v in vals]
 return dict(n=len(vals),within_1mm=sum(v<=.001 for v in vals),median_m=float(np.median(vals)) if vals else None,max_m=max(vals,default=None))
def main():
 p=argparse.ArgumentParser(__doc__)
 for x in ("source","vendor","candidate","native_census","alias_report","output"):p.add_argument(x,type=Path)
 a=p.parse_args()
 assert [sha(x) for x in [a.source,a.vendor,a.candidate]]==[RP,VP,CP]
 r=I.open(str(a.vendor));c=I.open(str(a.candidate))
 alias=json.loads(a.alias_report.read_text());assert alias["summary"]["source_sha256"]==RP and alias["summary"]["candidate_ifc_sha256"]==CP
 native=[json.loads(x) for x in a.native_census.read_text().splitlines()];n={x["native_default_guid"]:x for x in native if x["kind"]=="owner" and x["selected"]}
 types={x["id"]:x for x in native if x["kind"]=="owner" and not x["selected"]}
 v={x.GlobalId:x for x in r.by_type("IfcElement")};cand={x.GlobalId:x for x in c.by_type("IfcElement")}
 vp,vs=site_frame(r);cp,cs=site_frame(c);vpi=np.linalg.inv(vp)
 compare=C.Counter();data=C.defaultdict(list);pairs=C.defaultdict(list);bound=0
 for l in alias["elements"]:
  vg=l["native_default_ifc_guid"];e=v.get(vg);ce=cand.get(l["ifc_global_id"]);s=n.get(vg)
  assert e and ce and s and str(s["id"])==e.Tag==ce.Tag==str(l["element_id"])
  bound+=1;compare[e.is_a(),ce.is_a()]+=1
  if e.is_a()==ce.is_a():pairs[e.is_a()].append((vg,e,ce))
  if not e.is_a() in ("IfcPipeSegment","IfcDuctSegment"):continue
  assert s["class"]=={"IfcPipeSegment":"RbsPipeCurve","IfcDuctSegment":"RbsDuctCurve"}[e.is_a()]
  assert s["line_ends_ft"]
  xyz=np.asarray(s["line_ends_ft"])*.3048;ln=np.linalg.norm(xyz[1]-xyz[0]);q=vpi@get_local_placement(e.ObjectPlacement)
  origin=q[:3,3]*vs;axis=q[:3,0];ps=get_psets(e)["FI_Geometria"];vl=ps["Pituus"]*vs
  ends=np.stack([origin,origin+axis*vl]);err=min(np.max(np.linalg.norm(xyz-ends,axis=1)),np.max(np.linalg.norm(xyz-ends[::-1],axis=1)))
  diam=abs(s["diameter_ft"]*.3048-ps["Ulkohalkaisija"]*vs) if isinstance(s.get("diameter_ft"),(int,float)) and isinstance(ps.get("Ulkohalkaisija"),(int,float)) else None
  wh=[]
  for sk,pk in [("duct_width_ft","Leveys"),("duct_height_ft","Korkeus")]:
   if isinstance(s.get(sk),(int,float)) and isinstance(ps.get(pk),(int,float)):wh.append(abs(s[sk]*.3048-ps[pk]*vs))
  circ=abs(s["diameter_ft"]*.3048-ps["Halkaisija"]*vs) if isinstance(s.get("diameter_ft"),(int,float)) and isinstance(ps.get("Halkaisija"),(int,float)) else None
  data[e.is_a()].append(dict(length=abs(vl-ln),origin=min(np.linalg.norm(x-origin) for x in xyz),endpoint=err,diameter=diam,duct_circle=circ,rect_max=max(wh) if len(wh)==2 else None,type_match=e.Name in types.get(s["type_id"],{}).get("names",[])))
 assert bound==7211
 g=ifcopenshell.geom.settings();g.set(g.USE_WORLD_COORDS,True)
 def bounds(e,p,sc):
  shape=ifcopenshell.geom.create_shape(g,e);xyz=np.asarray(shape.geometry.verts).reshape(-1,3);xyz=(xyz-p[:3,3]*sc)@p[:3,:3]
  return np.stack([xyz.min(0),xyz.max(0)])
 samples={}
 for cls,l in sorted(pairs.items()):
  chosen=sorted(l,key=lambda t:hashlib.sha256(t[0].encode()).digest())[:8];errs=[];failed=0
  for _,x,y in chosen:
   try:errs.append(np.max(np.abs(bounds(x,vp,vs)-bounds(y,cp,cs))))
   except Exception:failed+=1
  samples[cls]={"selected":len(chosen),"shape_failures":failed,"site_local_aabb_max_axis_difference":metric(errs)}
 out={"scope":"pinned public cross-export identity and independent source line positions, no fitted alignment or production validation","hashes":{"rvt":RP,"vendor_ifc":VP,"candidate_ifc":CP},"matched_unique_source_witness_bound_products":bound,"same_ifc_class":sum(len(x) for x in pairs.values()),"class_pairs":[dict(vendor=a,candidate=b,n=k) for (a,b),k in sorted(compare.items())],"explicit_site_frames":{"vendor_rotation":vp[:3,:3].tolist(),"candidate_rotation":cp[:3,:3].tolist(),"vendor_units_m":vs,"candidate_units_m":cs},"linear_source_witness":{k:{"n":len(l),"exact_source_type_name":sum(x["type_match"] for x in l),**{m:metric([x[m] for x in l if x[m] is not None])for m in ["length","origin","endpoint","diameter","duct_circle","rect_max"]}}for k,l in data.items()},"aabb_sample_same_ifc_class_by_sha256_guid_first_8":samples,"limitations":["No typed vendor Qto or connectivity truth; FI_Geometria fields are vendor properties, not standard Qto.","No nearest matching or fitted registration; exact source-derived GUID bridge and each IFC explicit site-local transform.","No assertion of identical save or full geometric shape equality; AABB is a bounded diagnostic, not shape accuracy."]}
 a.output.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
if __name__=="__main__":main()
