#!/usr/bin/env python3
"""Measured source-only shower chart / tiny-cylinder winding experiment.

Only four exact cylinder faces and one exact sphere-revolution face on
four current source owner graphs shared by the six holdout groups' two
shower scopes are admitted. No general M19 decoder threshold change.
The exact source topology and occurrence matrices have been independently
checked by audit_m20_holdout_recovery; native reference is not read.
"""
import argparse,collections,copy,json,math,pathlib
from fractions import Fraction as F
from decimal import Decimal,localcontext
import numpy as np
from scipy.spatial import cKDTree
import recover_m19_uv as uv
from audit_m20_holdout_recovery import GROUPS,rows,verify_group,need

OWNERS={
 1059723:"cf1dc68b1e0476a651b6932265997378595c823f920eb276828011d2f0dfc73a",
 1059724:"d790be08912d21d27d2e32d392ea0d5161bbd6f2b62165fc005ba159226fad6d",
 1059726:"af67eb41f0928ab15b8feea4c4d5917fe3a6d025c639c8360c19b3d985af56ed",
 1059732:"d48eeccc2fbe37b122d77ee057faadbea34da3f1b9fc32460be1e3a65b94f6bd"}
TARGET={(1059723,3,30):(75,"CylSurf"),
 (1059724,3,9):(4,"CylSurf"),(1059724,3,10):(5,"CylSurf"),
 (1059726,3,26):(67,"CylSurf"),(1059732,3,26):(60,"SurfRev")}

def exact_cross(xyz):
 a,b,c=[[F(float(x)) for x in p] for p in xyz]
 A=[b[j]-a[j] for j in range(3)];B=[c[j]-a[j] for j in range(3)]
 return [A[1]*B[2]-A[2]*B[1],A[2]*B[0]-A[0]*B[2],A[0]*B[1]-A[1]*B[0]]
def exact_uv_area(pts):
 a,b,c=[[F(float(x)) for x in p] for p in pts]
 return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def trig(x,cos,eps):
 n=0;t=Decimal(1) if cos else x;s=t
 while abs(t)>eps:
  n+=1
  if cos:t=-t*x*x/((2*n-1)*(2*n))
  else:t=-t*x*x/((2*n)*(2*n+1))
  s+=t;need(n<500,"trig iteration budget")
 return s
def analytic_cylinder_dot(pts,precision):
 # normalized radius=1, orthonormal cylinder frame: positive physical
 # radius contributes a positive scale to this oriented determinant.
 # Evaluate true analytic triangle against radial normal at mean u.
 # Compare signs at two Decimal precisions; this is not interval proof.
 with localcontext() as ctx:
  ctx.prec=precision; eps=Decimal(10)**(-(precision-10))
  u,v=zip(*[[Decimal(float(x)) for x in p] for p in pts])
  a,b,c=[(trig(x,True,eps),trig(x,False,eps),y) for x,y in zip(u,v)]
  A=[b[j]-a[j] for j in range(3)];B=[c[j]-a[j] for j in range(3)]
  cross=[A[1]*B[2]-A[2]*B[1],A[2]*B[0]-A[0]*B[2],A[0]*B[1]-A[1]*B[0]]
  m=sum(u)/3
  return cross[0]*trig(m,True,eps)+cross[1]*trig(m,False,eps)

def cylinder_mesh(row):
 surf=uv.Surface(row)
 need(surf.c=="CylSurf" and not row.get("face_regions"),"wrong exact cylindrical target")
 f=surf.f;basis=np.stack([uv.vec3(f,k) for k in ("m_xVec","m_yVec","m_zVec")])
 need(float(f["m_radius"])>0 and np.max(abs(basis@basis.T-np.eye(3)))<1e-10,"cylinder source basis not rigid")
 for lp in row["loops"]:
  for edge in lp["edges"]:
   xyz=surf.eval(edge["uv"]);pts=[x["point"] for x in edge["rust_samples"]]
   need(all(x is not None for x in pts) and np.max(np.linalg.norm(xyz-np.asarray(pts),axis=1),initial=0)<1e-8,"independent native sample mismatch")
 poly,lo,sc,saved,join_gap,uv_gap=uv.ring_polygon(row,surf)
 for n in (1,2,4,8,16,32,64,128):
  axes=[np.unique(np.r_[np.linspace(0,1,n+1),(k[(k>lo[i])&(k<lo[i]+sc[i])]-lo[i])/sc[i]]) for i,k in enumerate(surf.knots)]
  t=uv.triangulate(poly,axes); need(cKDTree(t.reshape(-1,2)).query(saved)[0].max(initial=0)<=1e-10,"saved station omitted")
  real=t*sc+lo;xyz=surf.eval(real.reshape(-1,2)).reshape(-1,3,3)
  bary=np.array([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],[.5,.25,.25],[.25,.5,.25],[.25,.25,.5]])
  sag=float(np.linalg.norm(surf.eval(np.einsum("bi,tij->tbj",bary,real).reshape(-1,2)).reshape(-1,len(bary),3)-np.einsum("bi,tij->tbj",bary,xyz),axis=2).max())
  if sag>uv.CHORD_FT:continue
  _,norm=surf.eval(real.mean(axis=1),True);cr=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]);lengths=np.linalg.norm(cr,axis=1)
  for i in np.flatnonzero(lengths<=1e-12):
   exact=exact_cross(xyz[i]);cr[i]=np.array([float(x) for x in exact]);lengths[i]=np.linalg.norm(cr[i])
   need(all(x==0 for x in exact) or lengths[i]>0,"nonzero exact source cross product outside numeric range")
  good=lengths>0.;need(np.any(good),"all source triangles degenerate")
  dots=np.einsum("ij,ij->i",cr,norm);bad=np.flatnonzero(good&(dots==0.))
  need(len(bad)==1,"not measured single ambiguous cylinder triangle")
  i=bad[0];cross=exact_cross(xyz[i]);area=exact_uv_area(real[i])
  need(any(x!=0 for x in cross) and sum(F(float(q))*z for q,z in zip(norm[i],cross))==0,"not measured exact zero-normal finite facet")
  need(0<abs(area)<F(1,10**16) and 0<np.ptp(real[i],axis=0)[1]<1e-15 and np.ptp(real[i],axis=0)[0]<np.pi/2 and lengths[i]<1e-18,"not measured tiny source UV sliver")
  a=analytic_cylinder_dot(real[i],80);b=analytic_cylinder_dot(real[i],110)
  need(abs(a)>Decimal('1e-40') and abs(b)>Decimal('1e-40') and (a>0)==(b>0)==(area>0),"not independently observed native source winding")
  dots[i]=1. if bool(b>0)==bool(surf.orientation) else -1.
  need(np.all(np.isfinite(dots)) and np.all(np.abs(dots[good])>0),"remaining ambiguous native orientation")
  xyz[dots<0]=xyz[dots<0][:,[0,2,1]]
  xyz=xyz[good];vertices,idx=np.unique(xyz.reshape(-1,3),axis=0,return_inverse=True)
  return {"vertices":vertices.tolist(),"triangles":idx.reshape(-1,3).tolist(),"sampled_sag_ft":sag,"join_gap_ft":join_gap,
   "exact_zero_triangles_omitted":int((~good).sum()),"grid":n,
   "measured_cylinder_winding":{"retained_ambiguous_rounded_triangle":1,"nonzero_serialized_cross_magnitude_ft2":float(lengths[i]),
    "exact_binary64_uv_determinant":float(area),"independent_110_digit_source_normal_dot_normalized_radius":float(b),
    "exact_serialized_normal_dot_zero":True,"decimal_sign_agrees_exact_uv_at_80_and_110_digits":True}}
 raise ValueError("sampled chord tolerance not met within grid budget")

def sphere_chart_mesh(row):
 row=copy.deepcopy(row);s=uv.Surface(row);arc=s.profiles[0];f=arc.f
 need(s.c=="SurfRev" and arc.c=="GArc" and np.array_equal(uv.vec3(f,"m_center"),[0.,0.,0.]) and
      np.array_equal(uv.vec3(f,"m_xVec"),[1.,0.,0.]) and np.array_equal(uv.vec3(f,"m_yVec"),[0.,0.,1.])
      and 0<float(f["m_radius"])<.01,"source is not measured centered native sphere arc")
 basis=np.stack([uv.vec3(s.f,k) for k in ("m_xVec","m_yVec","m_zVec")])
 need(np.array_equal(basis@basis.T,np.eye(3)),"source spherical basis not exact orthonormal axis")
 theta=-math.pi/2
 need(s.env[0,1]<theta<s.env[1,1]<=1e-7,"source does not straddle measured sphere pole")
 need(len(row["loops"])==1 and {e["edge"] for e in row["loops"][0]["edges"]}=={81,85,79},"source sphere edge set changed")
 def chart(p):
  u,v=map(float,p)
  return np.array([u-math.pi,-math.pi-v]) if v<theta else np.array([u,v])
 crossings=0;max_equiv=0;station_count=0
 for e in row["loops"][0]["edges"]:
  pts=np.asarray(e["uv"]);out=[]
  need(np.all(pts>=s.env[0]-1e-12) and np.all(pts<=s.env[1]+1e-12),"raw sphere UV outside source envelope")
  for a,b in zip(pts[:-1],pts[1:]):
   out.append(chart(a))
   for t in np.linspace(0,1,17):
    p=a+t*(b-a);q=chart(p)
    max_equiv=max(max_equiv,float(np.linalg.norm(s.eval(p)[0]-s.eval(q)[0])))
   if (a[1]-theta)*(b[1]-theta)<0:
    need(e["edge"]==79 and a[1]>theta>b[1],"unexpected spherical pole traversal")
    p=a+(theta-a[1])/(b[1]-a[1])*(b-a);p[1]=theta
    q=p+np.array([-math.pi,0.])
    need(np.linalg.norm(s.eval(p)[0]-s.eval(q)[0])<1e-12,"pole positions not equivalent")
    out.extend([p,q]);crossings+=1
  out.append(chart(pts[-1]));e["refined_uv"]=np.asarray(out).tolist();station_count+=len(pts)
 need(crossings==1 and max_equiv<1e-12,"source spherical chart equivalence not observed")
 # The original raw UVs/source evaluations remain intact; refined UVs are
 # source analytic equivalents, not fitted data or a synthetic surface.
 # Mesh the same native curved face, with both axis UV stations explicit.
 m=uv.mesh_face(row,False)
 need(m["join_gap_ft"]*304.8<2e-6,"physical chart closure exceeded measured source roundoff")
 m["measured_sphere_chart"]={"exact_source_arc_basis":True,"crossing_count":crossings,"original_edge_sample_count":station_count,
  "max_chart_evaluation_difference_mm":max_equiv*304.8,
  "chart_identity":"(u,v)->(u-pi,-pi-v) when v<-pi/2; split edge79 at exact axis; physical equal source sphere",
  "canonical_chart_uses_bounded_saved_endpoint_join":True}
 return m

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True)
 combined={}
 for g in ('office-0','housing-4'):
  rr,raw,proof=verify_group(rows(a.input/(g+'.jsonl')),rows(a.input/(g+'.scope2.jsonl')),g)
  owner={r['owner']:r['owner_body_sha'] for r in rr.values() if r['owner'] in OWNERS};need(owner==OWNERS,"wrong exact measured current shower owner hashes")
  before=rows(a.input/(g+'.mesh-local.jsonl'));bykey={(r['owner'],r['carrier'],r['face']):r for r in before}
  need(len(bykey)==len(before)==len(raw),"missing original source faces")
  need({k for k,r in bykey.items() if r['kind']=='source_face_refusal'}==set(TARGET),"wrong exact frozen failure scope")
  outcomes=[];repairs={}
  for k,r in sorted(bykey.items()):
   if k not in TARGET:continue
   tag,cls=TARGET[k]; source=raw[k];need((source['tag'],source['class'])==(tag,cls),"wrong exact measured native face signature")
   m=cylinder_mesh(source) if cls=='CylSurf' else sphere_chart_mesh(source)
   repairs[k]={"kind":"source_face_mesh",**{i:source[i] for i in ('owner','carrier','face','class','tag')},**m}
   outcomes.append({"face_class":cls,"source_triangles":len(m["triangles"]),"max_sampled_sag_mm":m["sampled_sag_ft"]*304.8,"max_source_join_mm":m["join_gap_ft"]*304.8,
    "proof":m.get("measured_cylinder_winding",m.get("measured_sphere_chart"))})
  with open(a.output/(g+'.measured-mesh-local.jsonl'),'w') as f:
   for k,r in sorted(bykey.items()):f.write(json.dumps(repairs.get(k,r))+"\n")
  root_counts=[]
  for root in GROUPS[g][2]:
   placed=sum(len(repairs.get((*k[1:3],f),bykey[(*k[1:3],f)])["triangles"]) for k,r in rr.items() if k[0]==root for f in r["faces"])
   root_counts.append(placed)
  combined[g]={"complete_local_faces":len(bykey),"distinct_measured_face_repairs":len(repairs),"complete_source_occurrences":len(root_counts),
    "placed_triangles_total":sum(root_counts),"placed_triangle_count_range":[min(root_counts),max(root_counts)],
    "new_measured_local_triangles":sum(len(r["triangles"]) for r in repairs.values()),
    "source_geometry_only":True,"no_ifc_or_quantity_changes":True,"measured_face_outcomes":outcomes}
 (a.output/'shower-measured-source-aggregate.json').write_text(json.dumps(combined,indent=2,allow_nan=False,sort_keys=True))
 print(json.dumps({g:{k:v for k,v in x.items() if k!="measured_face_outcomes"} for g,x in combined.items()},indent=2))

if __name__=="__main__":main()
