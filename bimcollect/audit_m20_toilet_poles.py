#!/usr/bin/env python3
"""Measured source-only toilet near-pole trims and local grid refinements.

The four Hermite pole-like sides are not welded or asserted mathematically
constant. Their exact binary64 native cubic boundary control polygon L1
length is bounded before inserting the source v=0 knot stations between
two original native endpoints. The five chord-budget faces use only
implicated sample-failing interval refinement within the original M19
cell/triangle and sag budgets. No IFC writes or quantities.
"""
import argparse,copy,json,pathlib
from fractions import Fraction as F
import numpy as np
from scipy.spatial import cKDTree
import recover_m19_uv as uv
from audit_m20_holdout_recovery import GROUPS,rows,verify_group,need,local_key
from audit_m20_ido_adaptive import V,add,sub,scale,cross,rational_surface,refine_axes
from audit_m20_shower_chart import exact_cross,exact_uv_area
OWNER=1496082
OWNER_SHA="762297d2ba0ec18dd246e4c2b541f961fbd2e1b6c1b7cb22a807f4ce28d90a85"
POLES={378:(829,616,615),404:(913,674,673),437:(987,673,616),439:(990,615,674)}
ADAPT={331:(617,"HermiteSurf"),352:(745,"HermiteSurf"),395:(875,"RuledSurf"),405:(916,"RuledSurf"),441:(992,"RuledSurf")}

def source_side_l1(s,p,q):
 h=s.h;U=V(h.u);need(F(float(h.v[0]))==0 and p[1]==q[1]==0,"measured source near pole not v=0")
 lo,hi=sorted((F(float(p[0])),F(float(q[0]))))
 need(abs(lo-U[0])<=F("1e-12") and abs(hi-U[-1])<=F("1e-12"),"near-pole source endpoints beyond knot-side roundoff")
 cuts=sorted({lo,hi,*[x for x in U if lo<x<hi]});total=F(0)
 for a,b in zip(cuts,cuts[1:]):
  i=max(0,min(len(U)-2,sum(x<=(a+b)/2 for x in U)-1));du=U[i+1]-U[i]
  na,nb=h.nodes[i],h.nodes[i+1];p0,p1=V(na["m_iPoint"]),V(nb["m_iPoint"]);t0,t1=V(na["m_iTangent"][0]),V(nb["m_iTangent"][0])
  def at(x):
   z=(x-U[i])/du
   v=add(add(scale(p0,2*z**3-3*z**2+1),scale(t0,du*(z**3-2*z**2+z))),add(scale(p1,-2*z**3+3*z**2),scale(t1,du*(z**3-z**2))))
   d=add(add(scale(p0,F(1,1)/du*(6*z**2-6*z)),scale(t0,3*z**2-4*z+1)),add(scale(p1,F(1,1)/du*(-6*z**2+6*z)),scale(t1,3*z**2-2*z)))
   return v,d
  va,da=at(a);vb,db=at(b)
  pts=[va,add(va,scale(da,(b-a)/3)),sub(vb,scale(db,(b-a)/3)),vb]
  total+=sum(sum(abs(c) for c in sub(y,x)) for x,y in zip(pts,pts[1:]))
 return total

def near_pole_mesh(row):
 row=copy.deepcopy(row);s=uv.Surface(row);tag,eid,nid=POLES[row["face"]]
 need(row["tag"]==tag and s.c=="HermiteSurf" and len(row["loops"])==1,"wrong measured toilet pole face")
 bound=None
 done=0
 for lp in row["loops"]:
  uvlist=[np.array(e["uv"]) for e in lp["edges"]]
  for i in range(len(uvlist)):
   a,b=uvlist[i],uvlist[(i+1)%len(uvlist)]
   if (lp["edges"][i]["edge"],lp["edges"][(i+1)%len(uvlist)]["edge"])!=(eid,nid):continue
   cand=[(float(np.linalg.norm(s.eval([a[j]])[0]-s.eval([b[k]])[0])),j,k,a[j],b[k]) for j in (0,-1) for k in (0,-1)]
   d,j,k,p,q=min(cand,key=lambda x:x[0]);need(p[1]==q[1]==0 and (max(p[0],q[0])-min(p[0],q[0]))>.49,"near-pole source endpoints changed")
   bound=source_side_l1(s,p,q);need(0<bound*F("304.8")<F("0.000000000001"),"native actual near-pole curve length exceeds measured bound")
   seq=s.h.u[(s.h.u>min(p[0],q[0]))&(s.h.u<max(p[0],q[0]))]
   if p[0]>q[0]:seq=seq[::-1]
   app=np.vstack([np.c_[seq,np.zeros(len(seq))],q])
   lp["edges"][i]["refined_uv"]=(np.vstack([a,app]) if j==-1 else np.vstack([app[::-1],a])).tolist()
   done+=1
 need(done==1,"missing exact native near-pole trim chain")
 m=uv.mesh_face(row,False)
 m["near_pole_proof"]={"exact_rational_l1_curve_length_bound_mm":float(bound*F("304.8")),"preserved_nonzero_native_curve":True,"source_native_v0_knot_stations_retained":len(s.h.u),"asserted_exact_constant":False}
 return m

def adaptive_mesh(row):
 tag,cls=ADAPT[row["face"]];s=uv.Surface(row)
 need(row["tag"]==tag and s.c==cls and not row.get("face_regions"),"wrong measured adaptive toilet face")
 for lp in row["loops"]:
  for edge in lp["edges"]:
   xyz=s.eval(edge["uv"]);pts=[x["point"] for x in edge["rust_samples"]]
   need(all(x is not None for x in pts) and np.max(np.linalg.norm(xyz-np.asarray(pts),axis=1),initial=0)<1e-8,"native source eval mismatch")
 poly,lo,sc,saved,join_gap,uv_gap=uv.ring_polygon(row,s)
 bary=np.array([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],[.5,.25,.25],[.25,.5,.25],[.25,.25,.5]])
 axes=[np.unique(np.r_[np.linspace(0,1,129),(k[(k>lo[i])&(k<lo[i]+sc[i])]-lo[i])/sc[i]]) for i,k in enumerate(s.knots)]
 steps=[]
 for trial in range(6):
  t=uv.triangulate(poly,axes);need(cKDTree(t.reshape(-1,2)).query(saved)[0].max(initial=0)<=1e-10,"saved station omitted")
  real=t*sc+lo;xyz=s.eval(real.reshape(-1,2)).reshape(-1,3,3);q=np.einsum("bi,tij->tbj",bary,real)
  d0=np.linalg.norm(s.eval(q.reshape(-1,2)).reshape(-1,len(bary),3)-np.einsum("bi,tij->tbj",bary,xyz),axis=2).max(axis=1)
  bad=d0>uv.CHORD_FT;steps.append({"grid_cells":int(np.prod([len(a)-1 for a in axes])),"triangles":len(t),"max_sampled_sag_mm":float(d0.max()*304.8),"failed_triangles":int(bad.sum())})
  if bad.any():axes=refine_axes(axes,t,bad);continue
  _,norm=s.eval(real.mean(axis=1),True);cr=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]);lengths=np.linalg.norm(cr,axis=1)
  for i in np.flatnonzero(lengths<=1e-12):
   ex=exact_cross(xyz[i]);cr[i]=np.array([float(t) for t in ex]);lengths[i]=np.linalg.norm(cr[i])
   need(all(x==0 for x in ex) or lengths[i]>0,"nonzero exact source cross product underflow")
  good=lengths>0.;need(np.any(good),"all physical triangles degenerate")
  dots=np.einsum("ij,ij->i",cr,norm);amb=np.flatnonzero(good&(dots==0.));orient=[]
  for i in amb:
   need(s.c=="HermiteSurf","non-Hermite exact analytic winding unresolved")
   a,b,c=[rational_surface(s,p)[0] for p in real[i]];n0=rational_surface(s,real[i].mean(0))[1];dot=sum(x*y for x,y in zip(cross(sub(b,a),sub(c,a)),n0));area=exact_uv_area(real[i])
   need(lengths[i]<1e-16 and 0<abs(area)<F(1,10**14) and dot!=0 and (dot>0)==((area>0)==s.orientation),"remaining exact analytic orientation unqualified")
   dots[i]=1. if dot>0 else -1.;orient.append(float(dot))
  need(np.all(np.isfinite(dots)) and np.all(np.abs(dots[good])>0),"unresolved orientation")
  xyz[dots<0]=xyz[dots<0][:,[0,2,1]]
  v,i=np.unique(xyz[good].reshape(-1,3),axis=0,return_inverse=True)
  return {"vertices":v.tolist(),"triangles":i.reshape(-1,3).tolist(),"sampled_sag_ft":float(d0.max()),"join_gap_ft":join_gap,
   "exact_zero_triangles_omitted":int((~good).sum()),"bounded_adaptive_steps":steps,"exact_rational_winding_count":len(orient)}
 raise ValueError("unchanged adaptive grid budget exhausted")

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
 g='housing-3';rr,raw,_=verify_group(rows(a.input/(g+'.jsonl')),rows(a.input/(g+'.scope2.jsonl')),g)
 need({r['owner_body_sha'] for r in rr.values() if r['owner']==OWNER and r['carrier']==19}=={OWNER_SHA},"exact toilet owner changed")
 before=rows(a.input/(g+'.mesh-local.jsonl'));bykey={(*local_key(r),r["face"]):r for r in before}
 targets={(OWNER,19,f) for f in set(POLES)|set(ADAPT)}
 need(bykey.keys()==raw.keys() and {k for k,r in bykey.items() if r['kind']=="source_face_refusal"}==targets,"exact frozen toilet failure scope changed")
 out=[];repairs={}
 for k in sorted(targets):
  r=raw[k]
  try:
   m=near_pole_mesh(r) if r['face'] in POLES else adaptive_mesh(r)
   repairs[k]={"kind":"source_face_mesh",**{i:r[i] for i in ('owner','carrier','face','class','tag')},**m}
   z={"type":"preserved_near_pole" if r['face'] in POLES else "adaptive","class":r["class"],"tag":r["tag"],"triangles":len(m["triangles"]),"max_sampled_sag_mm":m["sampled_sag_ft"]*304.8,
      "proof":m.get("near_pole_proof",m.get("bounded_adaptive_steps")),"rational_winding_count":m.get("exact_rational_winding_count",0)}
  except (ValueError,OverflowError) as e:z={"tag":r['tag'],"class":r['class'],"refused":True,"reason":str(e)}
  print(z,flush=True);out.append(z)
 m=bykey|repairs
 with open(a.output/(g+'.measured-mesh-local.jsonl'),'w') as f:
  for k,r in sorted(m.items()):f.write(json.dumps(r)+"\n")
 placed=[];complete=0;remaining=0
 for root in GROUPS[g][2]:
  rs=[m[(*local_key(r),f)] for k,r in rr.items() if k[0]==root for f in r["faces"]]
  n=sum(len(x.get("triangles",[])) for x in rs);placed.append(n)
  complete+=int(all(x["kind"]=="source_face_mesh" for x in rs));remaining+=sum(x["kind"]!="source_face_mesh" for x in rs)
 (a.output/'toilet-measured-source-aggregate.json').write_text(json.dumps({"complete_source_occurrences":complete,"complete_local_faces":len(bykey)-len(targets)+len(repairs),"measured_face_repairs":len(repairs),"remaining_local_failures":len(targets)-len(repairs),"remaining_placed_face_failures":remaining,"source_triangles_total_placed":sum(placed),"placed_triangle_count_range":[min(placed),max(placed)],"no_reference_geometry_input":True,"not_ifc_or_quantity_claim":True,"actual_face_outcomes":out},indent=2,allow_nan=False))
if __name__=="__main__":main()
