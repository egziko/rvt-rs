#!/usr/bin/env python3
"""Localized worst observed showroom fixture samples on one exact native cylinder.
The reference mesh is read-only. Explanation of two extrema only, not all
sample outliers or a release acceptance rule; the strict 1mm gate fails.
"""
import argparse,json,pathlib
import numpy as np
from shapely.geometry import Polygon,Point
import audit_m19_complete_body as oracle
from audit_m19_reference_chord417 import closest_all
from audit_m20_holdout_recovery import verify_group,rows,GROUPS,local_key,need
import recover_m19_uv as uv

def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ("repo","input","reference","baseline","bvh","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
 a=p.parse_args();g="office-0";root=1832412;pin=oracle.ref.PINS["office"]
 oracle.ref.wc.setup(a.repo);oracle.ref.wc.MAX_TRIANGLES=500000;oracle.enable_bvh(a.bvh)
 need(oracle.ref.digest(a.reference)==pin["reference"] and oracle.ref.digest(a.baseline)=="2344baffc1d0df1e9f11b8466f622859176cd0db0a41eb003f2ff5393b3ddf0c","pinned reference/baseline mismatch")
 rr,raw,_=verify_group(rows(a.input/(g+".jsonl")),rows(a.input/(g+".scope2.jsonl")),g)
 mesh={(*local_key(r),r["face"]):r for r in rows(a.input/(g+".measured-mesh-local.jsonl"))}
 source=[];ranges=[];start=0
 for k,c in rr.items():
  if k[0]!=root:continue
  for fid in c["faces"]:
   row=mesh[(*local_key(c),fid)];need(row["kind"]=="source_face_mesh","incomplete source face")
   t=oracle.checked_mesh(row,c,"local_feet");source.append(t);ranges.append((start,start+len(t),c,row));start+=len(t)
 source=np.concatenate(source);m=oracle.ref.wc.ifc.open(str(a.reference));bm=oracle.ref.wc.ifc.open(str(a.baseline))
 e=next(x for x in m.by_type("IfcSanitaryTerminal") if x.Tag==str(root));b=next(x for x in bm.by_type("IfcSanitaryTerminal") if x.Tag==str(root))
 need(e.GlobalId==b.GlobalId and e.Name==b.Name=="Shower_columns_15486:SU-1:1832412","reference identity mismatch")
 parts=oracle.native_parts(m,e,oracle.ref.site_frame(m));native=[];nranges=[];start=0
 for key,(cls,t) in parts.items():native.append(t);nranges.append((start,start+len(t),key,cls));start+=len(t)
 native=np.concatenate(native)
 def max_point(tri,target):
  d=lambda pts:oracle.ref.wc.surface_distance(np.asarray(pts).reshape(-1,3),target)*304.8
  ids=np.arange(len(tri))
  while len(ids)>1:
   k=len(ids)//2;left,right=ids[:k],ids[k:];dl=d(oracle.ref.wc.m11.samples(tri[left]));dr=d(oracle.ref.wc.m11.samples(tri[right]));ids=left if dl>=dr else right
  i=int(ids[0]);ps=oracle.ref.wc.m11.samples(tri[i:i+1]);errs=np.array([d([p]) for p in ps]);j=int(np.argmax(errs))
  return i,ps[j],float(errs[j])
 out={}
 for label,A,B in [("forward",source,native),("reverse",native,source)]:
  i,pt,d=max_point(A,B);nd,j,bar,nearest=closest_all(pt,B);need(abs(nd-d)<1e-6,"independent nearest-filled-triangle mismatch")
  sr=next(x for x in ranges if x[0]<=(i if label=="forward" else j)<x[1]);nr=next(x for x in nranges if x[0]<=(j if label=="forward" else i)<x[1])
  c,row=sr[2:];need((row["owner"],row["carrier"],row["face"],row["tag"],row["class"])==(1059732,3,31,65,"CylSurf") and nr[3]=="IfcPolygonalFaceSet","different measured extremum face")
  f=raw[(*local_key(c),row["face"])];s=uv.Surface(f);sf=s.f;M=np.asarray(c["transform"]);loc=lambda p:(np.asarray(p)-M[:3,3])@M[:3,:3]
  center=uv.vec3(sf,"m_center");X=uv.vec3(sf,"m_xVec");Y=uv.vec3(sf,"m_yVec");Z=uv.vec3(sf,"m_zVec")
  need(np.max(abs(np.stack([X,Y,Z])@np.stack([X,Y,Z]).T-np.eye(3)))<1e-10,"source cylinder frame not rigid")
  def inv(a):
   p=np.asarray(a)-center;u=np.arctan2(p@Y,p@X);v=p@Z
   u=np.where(u<s.env[0,0]-1e-8,u+2*np.pi,u);u=np.where(u>s.env[1,0]+1e-8,u-2*np.pi,u)
   z=np.c_[u,v];return z,np.linalg.norm(s.eval(z)-np.asarray(a),axis=1)*304.8
  reftri=loc(B[j] if label=="forward" else A[i]);source_pt=loc(pt if label=="forward" else nearest);native_pt=loc(nearest if label=="forward" else pt)
  refuv,re=inv(reftri);p_uv,pe=inv(source_pt.reshape(1,3));q_uv,qe=inv(native_pt.reshape(1,3))
  poly,lo,sc,*_=uv.ring_polygon(f,s)
  need(max(re)<.001 and max(poly.distance(Point((t-lo)/sc)) for t in refuv)<1e-8,"native reference triangle vertices not on same exact source cylindrical face")
  need(poly.distance(Point((p_uv[0]-lo)/sc))<1e-8 and max(pe)<=uv.CHORD_FT*304.8+1e-8,"source candidate sample not near exact native cylindrical face")
  r={"measured_worst_mm":d,"same_source_cylinder_reference_corner_residual_max_mm":float(max(re)),
     "source_candidate_point_analytic_residual_mm":float(pe[0]),"max_reference_triangle_edge_mm":float(max(np.linalg.norm(reftri[i]-reftri[(i+1)%3])*304.8 for i in range(3))),
     "native_reference_coarse_point_radial_deficit_mm":float(qe[0]),"source_face_class":"CylSurf","source_face_tag":65}
  if label=="forward":
   barUV=np.linalg.solve(np.r_[refuv.T,np.ones((1,3))],np.r_[p_uv[0],1])
   need(barUV.min()>0,"forward sample absent in actual same-UV reference triangle")
   r.update({"min_same_uv_reference_triangle_barycentric":float(barUV.min()),"same_uv_chord_distance_upper_mm":float(np.linalg.norm(barUV@reftri-source_pt)*304.8)})
  else:need(poly.distance(Point((q_uv[0]-lo)/sc))<1e-8,"reverse point projection outside source trim")
  out[label]=r
 a.output.write_text(json.dumps({"scope":"one actual pinned Office shower representative; worst forward and reverse samples only","strict_1mm_gate_pass":False,"continuous_reference_bound_certified":False,"all_other_outliers_classified":False,"results":out},indent=2,allow_nan=False))
 print(json.dumps(out,indent=2))
if __name__=="__main__":main()
