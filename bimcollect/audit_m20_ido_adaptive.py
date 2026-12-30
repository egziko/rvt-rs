#!/usr/bin/env python3
"""Exact measured IDO native Hermite face holdout experiment.

No new tolerance, no new grid/triangle budget, no external geometry.
First ordered knot-preserving finite sample grid: refine only intervals
in failing triangles inside original 65,536 cell and 200,000 triangle
budget. Preserve every original trim station. On the exact measured
tiny UV facets, evaluate true bicubic positions/normal in rational
arithmetic to recover winding when the rounded position normal dot is
zero. No inferred solid, IFC changes, or quantity calculation.
"""
import argparse,collections,json,math,pathlib
from fractions import Fraction as F
import numpy as np
from scipy.spatial import cKDTree
import recover_m19_uv as uv
from audit_m20_holdout_recovery import GROUPS,rows,verify_group,need,local_key
from audit_m20_shower_chart import exact_cross,exact_uv_area
OWNERS={2575395:"966c35ed6723450649c2d9d84a6f227506d5fb722c8f17e849055ab4ef99d208",2576359:"7d0ac6df8eb82ad5e803a2ca0fdbe7beae09e01c90411f5fe291de109f582733"}
TAGS={1285:8,1286:9,1293:42,1298:57}

def V(x):return [F(float(t)) for t in x]
def add(a,b):return [x+y for x,y in zip(a,b)]
def sub(a,b):return [x-y for x,y in zip(a,b)]
def scale(a,t):return [x*t for x in a]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def bern(n,t):return [math.comb(n,i)*(1-t)**(n-i)*t**i for i in range(n+1)]
def rational_surface(s,p):
 # Each input is the exact serialized binary64 value as a rational.
 u,v=map(lambda x:F(float(x)),p);i,j=s.h.cell(p);U=V(s.h.u);W=V(s.h.v);du=U[i+1]-U[i];dv=W[j+1]-W[j]
 net=[[None]*4 for _ in range(4)]
 for a in (0,1):
  for b in (0,1):
   q=s.h.nodes[(j+b)*len(U)+i+a];pos=V(q['m_iPoint']);t=[V(x) for x in q['m_iTangent']];m=V(q['m_iMixedDer']);x,y=3*a,3*b;sx,sy=1-2*a,1-2*b
   t0=scale(t[0],F(sx)*du/3);t1=scale(t[1],F(sy)*dv/3)
   net[x][y]=pos;net[x+sx][y]=add(pos,t0);net[x][y+sy]=add(pos,t1);net[x+sx][y+sy]=add(add(add(pos,t0),t1),scale(m,F(sx*sy)*du*dv/9))
 t=(u-U[i])/du;z=(v-W[j])/dv
 def tensor(N,a,b):
  out=[F(0)]*3
  for i,x in enumerate(a):
   for j,y in enumerate(b):out=add(out,scale(N[i][j],x*y))
  return out
 p=tensor(net,bern(3,t),bern(3,z))
 a=scale(tensor([[sub(net[i+1][j],net[i][j]) for j in range(4)] for i in range(3)],bern(2,t),bern(3,z)),F(3)/du)
 b=scale(tensor([[sub(net[i][j+1],net[i][j]) for j in range(3)] for i in range(4)],bern(3,t),bern(2,z)),F(3)/dv)
 return p,scale(cross(a,b),1 if s.orientation else -1)

def refine_axes(axes,uvtri,bad):
 indices=[]
 for k,a in enumerate(axes):
  bad_cent=uvtri.mean(axis=1)[bad,k]; idx=np.clip(np.searchsorted(a,bad_cent,side='right')-1,0,len(a)-2)
  ids,c=np.unique(idx,return_counts=True);indices.append((ids,c))
 add=[[],[]];newlens=[len(a) for a in axes]
 scores=sorted([(int(n),k,int(i)) for k,(ids,c) in enumerate(indices) for i,n in zip(ids,c)],reverse=True)
 for c,k,i in scores:
  newlens[k]+=1
  if np.prod(np.array(newlens)-1)>uv.MAX_CELLS:
   newlens[k]-=1;continue
  add[k].append((axes[k][i]+axes[k][i+1])/2)
 need(any(add),"unchanged budget exhausted")
 out=[np.unique(np.r_[a,e]) for a,e in zip(axes,add)]
 need(np.prod(np.array(list(map(len,out)))-1)<=uv.MAX_CELLS,"grid cell budget")
 return out

def mesh_selected(r):
 s=uv.Surface(r);need(s.c=="HermiteSurf" and not r.get("face_regions"),"not measured Hermite target")
 for lp in r["loops"]:
  for edge in lp["edges"]:
   xyz=s.eval(edge["uv"]);pts=[x["point"] for x in edge["rust_samples"]]
   need(all(x is not None for x in pts) and np.max(np.linalg.norm(xyz-np.asarray(pts),axis=1),initial=0)<1e-8,"native source sample mismatch")
 poly,lo,sc,saved,join_gap,uv_gap=uv.ring_polygon(r,s)
 bary=np.array([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],[.5,.25,.25],[.25,.5,.25],[.25,.25,.5]])
 def init(n):
  return [np.unique(np.r_[np.linspace(0,1,n+1),(k[(k>lo[i])&(k<lo[i]+sc[i])]-lo[i])/sc[i]]) for i,k in enumerate(s.knots)]
 start_n=128 if r["tag"] in (8,9) else 64
 axes=init(start_n);steps=[]
 for trial in range(6):
  t=uv.triangulate(poly,axes);need(cKDTree(t.reshape(-1,2)).query(saved)[0].max(initial=0)<=1e-10,"saved UV station omitted")
  real=t*sc+lo;xyz=s.eval(real.reshape(-1,2)).reshape(-1,3,3)
  q=np.einsum("bi,tij->tbj",bary,real)
  deviations=np.linalg.norm(s.eval(q.reshape(-1,2)).reshape(-1,len(bary),3)-np.einsum("bi,tij->tbj",bary,xyz),axis=2).max(axis=1)
  sag=float(deviations.max());bad=deviations>uv.CHORD_FT
  steps.append({"grid_cells":int(np.prod(np.array(list(map(len,axes)))-1)),"triangle_count":len(t),"maximum_sampled_sag_mm":sag*304.8,"failed_triangles":int(bad.sum())})
  if bad.any():
   need(r["tag"] in (8,9),"unexpected measured orientation face chord refusal")
   axes=refine_axes(axes,t,bad);continue
  _,norm=s.eval(real.mean(axis=1),True);cr=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]);lengths=np.linalg.norm(cr,axis=1)
  for i in np.flatnonzero(lengths<=1e-12):
   exact=exact_cross(xyz[i]);cr[i]=np.array([float(t) for t in exact]);lengths[i]=np.linalg.norm(cr[i])
   need(all(x==0 for x in exact) or lengths[i]>0,"nonzero exact source cross underflow")
  good=lengths>0.;need(np.any(good),"all source triangles degenerate")
  dots=np.einsum("ij,ij->i",cr,norm);z=np.flatnonzero(good&(dots==0.))
  winding=[]
  # Only source-exact rational winding proof for explicit measured tiny
  # parameter slivers; no geometric point correction or culling.
  for i in z:
   A,B,C=[rational_surface(s,p)[0] for p in real[i]]
   n0=rational_surface(s,real[i].mean(0))[1]
   cr0=cross(sub(B,A),sub(C,A));dot=sum(x*y for x,y in zip(cr0,n0));area=exact_uv_area(real[i])
   need(any(x!=0 for x in exact_cross(xyz[i])) and lengths[i]<1e-16 and 0<abs(area)<F(1,10**14),"not a measured tiny exact native UV sliver")
   need(dot!=0 and (dot>0)==((area>0)==s.orientation),"exact source bicubic winding not certified")
   dots[i]=1. if dot>0 else -1.
   winding.append({"exact_rational_uv_area":float(area),"exact_rational_source_normal_projection":float(dot),"rounded_triangle_cross_magnitude_ft2":float(lengths[i])})
  need(np.all(np.isfinite(dots)) and np.all(np.abs(dots[good])>0),"unresolved native orientation")
  xyz[dots<0]=xyz[dots<0][:,[0,2,1]]
  v,idx=np.unique(xyz[good].reshape(-1,3),axis=0,return_inverse=True)
  return {"vertices":v.tolist(),"triangles":idx.reshape(-1,3).tolist(),"sampled_sag_ft":sag,"join_gap_ft":join_gap,"exact_zero_triangles_omitted":int((~good).sum()),"measured_adaptive_grid_steps":steps,"measured_exact_rational_winding":winding}
 raise ValueError("measured adaptive grid remains outside same sampled tolerance")

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
 g='office-2';rr,raw,_=verify_group(rows(a.input/(g+'.jsonl')),rows(a.input/(g+'.scope2.jsonl')),g)
 owner={r['owner']:r['owner_body_sha'] for r in rr.values() if r['owner'] in OWNERS};need(owner==OWNERS,"measured IDO source owner hashes changed")
 before=rows(a.input/(g+'.mesh-local.jsonl'));bykey={(*local_key(r),r["face"]):r for r in before}
 need(bykey.keys()==raw.keys(),"frozen IDO source census mismatch")
 expected={(o,1089,f) for o in OWNERS for f in TAGS}
 need({k for k,r in bykey.items() if r['kind']=='source_face_refusal'}==expected,"frozen IDO refusal scope changed")
 out=[];repair={}
 for k in sorted(expected):
  r=raw[k];need(r['tag']==TAGS[k[-1]],"measured IDO face tag mismatch")
  m=mesh_selected(r);repair[k]={"kind":"source_face_mesh",**{i:r[i] for i in ("owner","carrier","face","class","tag")},**m}
  out.append({"source_face_tag":r["tag"],"triangles":len(m["triangles"]),"sampled_sag_mm":m["sampled_sag_ft"]*304.8,
    "exact_rational_winding_count":len(m["measured_exact_rational_winding"]),"grid_steps":m["measured_adaptive_grid_steps"]})
  print(k,len(m["triangles"]),m["measured_adaptive_grid_steps"][-1],len(m["measured_exact_rational_winding"]),flush=True)
 with open(a.output/(g+'.measured-mesh-local.jsonl'),'w') as f:
  for k,r in sorted(bykey.items()):f.write(json.dumps(repair.get(k,r))+"\n")
 placed=[]
 for root in GROUPS[g][2]:
  n=sum(len(repair.get((*local_key(r),f),bykey[(*local_key(r),f)])["triangles"]) for k,r in rr.items() if k[0]==root for f in r["faces"])
  placed.append(n)
 (a.output/'ido-measured-source-aggregate.json').write_text(json.dumps({"complete_source_occurrences":len(placed),"complete_local_faces":len(bykey),
    "measured_face_repairs":len(repair),"source_triangles_total_placed":sum(placed),"placed_triangle_count_range":[min(placed),max(placed)],"no_reference_geometry_input":True,"not_ifc_or_quantity_claim":True,"actual_face_outcomes":out},indent=2,allow_nan=False))
if __name__=="__main__":main()
