#!/usr/bin/env python3
"""Public aggregate only; inspect local source mesh and exact placement proof."""
import json,argparse,collections
from fractions import Fraction
import numpy as np
from recover_m19_uv import PIN,validate_raw,FT_MM,need

def exact_zero(t):
 q=[[Fraction(float(x)) for x in p] for p in t]
 a=[q[1][i]-q[0][i] for i in range(3)];b=[q[2][i]-q[0][i] for i in range(3)]
 return all(a[i]*b[j]==a[j]*b[i] for i,j in [(0,1),(0,2),(1,2)])

def audit(raw_path,mesh_path):
 raw=[json.loads(l) for l in open(raw_path) if l.strip()]
 proof=validate_raw(raw);rows=[json.loads(l) for l in open(mesh_path) if l.strip()]
 need(rows[-1]["kind"]=="summary" and rows[0]==raw[0],"mesh source scope mismatch")
 raw_faces={(r["owner"],r["carrier"],r["face"]):r for r in raw if r["kind"]=="raw_face"}
 mesh={}; counts=collections.Counter(); classes=collections.Counter(); max_sag=max_join=0.
 for r in rows:
  if r["kind"]=="source_face_refusal":raise ValueError("incomplete source-face recovery")
  if r["kind"]!="source_face_mesh":continue
  k=(r["owner"],r["carrier"],r["face"]);need(k not in mesh and k in raw_faces,"unknown/duplicate recovered face")
  v=np.array(r["vertices"],float);idx=np.array(r["triangles"])
  need(idx.dtype.kind in 'iu' and idx.ndim==2 and idx.shape[1]==3 and idx.min()>=0 and idx.max()<len(v) and np.isfinite(v).all(),"invalid mesh")
  need(np.all((idx[:,0]!=idx[:,1])&(idx[:,0]!=idx[:,2])&(idx[:,1]!=idx[:,2])),"repeated triangle index")
  tri=v[idx];mesh[k]=tri;counts["unique_source_triangles"]+=len(tri);counts["unique_source_faces"]+=1;classes[r['class']]+=1
  local_area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
  # Any exact rational zero must have zero or extremely small computed area;
  # all below threshold are reread exactly. Others remain untouched.
  low=local_area<=1e-12
  counts["source_local_area2_diagnostic_at_or_below_1e12_ft2"]+=int(low.sum())
  counts["source_local_exact_binary64_collinear_or_zero"]+=sum(exact_zero(t) for t in tri[low])
  max_sag=max(max_sag,(r.get("sampled_sag_ft") or 0)*FT_MM)
  max_join=max(max_join,(r.get("join_gap_ft") or 0)*FT_MM)
  counts["explicit_omitted_source_axis_or_exact_float_zero_triangles"]+=r.get("exact_zero_triangles_omitted",0)+r.get("pole_proof",{}).get("intrinsic_pole_zero_triangles_omitted",0)
 need(set(mesh)==set(raw_faces),"missing exact native source face")
 for c in raw:
  if c["kind"]!="carrier":continue
  tf=np.array(c["transform"]);key=(c["owner"],c["carrier"])
  for f in c["faces"]:
   p=mesh[key+(f,)];q=p@tf[:3,:3].T+tf[:3,3];counts["placed_source_triangles"]+=len(q);counts["placed_source_faces"]+=1
   norms=np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1);quant=np.rint(q*1e6)
   coll=((quant[:,0]==quant[:,1]).all(1)|(quant[:,0]==quant[:,2]).all(1)|(quant[:,1]==quant[:,2]).all(1))
   low=(norms<=1e-12)
   counts["placed_quantized_degenerate_diagnostic"]+=int((low|coll).sum());counts["placed_quantized_vertex_collision"]+=int(coll.sum())
   counts["placed_exact_binary64_collinear_or_zero_diagnostic"]+=sum(exact_zero(t) for t in q[low])
   counts["placed_float_zero_area_diagnostic"]+=int((norms==0).sum())
 return {"source_sha256":raw[0]["file_sha"],"scope":proof,"source_mesh_counts":counts,"surface_class_counts":classes,
 "maximum_finite_sample_interpolation_sag_mm":max_sag,"maximum_observed_corner_connector_path_mm":max_join,
 "source_lab_controls":rows[-1]["raw_topology_proof"],"closed_solid_certified":False,"source_to_reference_continuous_bound_certified":False,"reference_geometry_used_for_generation":False}
def main():
 p=argparse.ArgumentParser();p.add_argument("--office",nargs=2,required=True);p.add_argument("--housing",nargs=2,required=True)
 a=p.parse_args();print(json.dumps({"office":audit(*a.office),"housing":audit(*a.housing)},indent=2))
if __name__=="__main__":main()
