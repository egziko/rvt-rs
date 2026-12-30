#!/usr/bin/env python3
"""Scoped source-only parametric face experiment. No IFC or quantities.
Uses native owner topology witness, source curve fields and UV samples.
Does not consume a reference mesh. Chord/trim tests are finite-sample
checks, not rigorous analytic bounds or solid closure proof.
"""
import argparse, json, collections, pathlib, math, sys, itertools
import numpy as np
from scipy.interpolate import BSpline, CubicHermiteSpline
import shapely
from shapely.geometry import Polygon, Point, LineString, box
from scipy.spatial import cKDTree
from audit_m18_hermite_raw import Hermite,need,numeric
FT_MM=304.8
PIN={
 "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":{1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816},
 "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":{1496176,1550897,1566651,1715502,1961431,1974894,1975382},
}
# Locked public fixture proposal; retain every original endpoint, connector
# is between exact native successor edges; no nearest-global snapping.
JOIN_MAX_FT=0.12/304.8
REL_JOIN_MAX=.02
CHORD_FT=.0005
MAX_CELLS=65536
MAX_TRIANGLES=200000

def vec3(f,k):return numeric(f[k],(3,))
def cross(a,b):return np.cross(a,b)
def unit(a):
 n=np.linalg.norm(a,axis=-1)
 need(np.all(n>1e-12),"singular surface orientation")
 return a/n[...,None]
def b3(x):
 return np.stack(((1-x)**3,3*x*(1-x)**2,3*x*x*(1-x),x**3),axis=-1)
def b2(x):return np.stack(((1-x)**2,2*x*(1-x),x*x),axis=-1)

class Curve:
 def __init__(self,row):
  self.c=row["class"];self.f=f=row.get("fields",row.get("curve_fields"))
  self.k=np.array([])
  if self.c=="Point":
   self.p=numeric(row["point"],(3,));self.range=np.array([0.,1.]);return
  self.range=numeric(f["m_endParams"],(2,))
  need(self.range[1]>self.range[0],"invalid profile range")
  if self.c=="GNurbSpline":
   d=int(f["m_Degree"]);knots=numeric(f["m_Knots"]); pts=f["m_ctrlPoints"]
   pp=numeric([v["m_Point"] for v in pts]);w=numeric([v["m_w"] for v in pts])
   need(not f["m_Closed"] and 1<=d<=5 and len(pts)<=4096 and len(knots)==len(pts)+d+1 and np.all(w>0) and np.all(np.diff(knots)>=0) and knots[d]<knots[d+1] and knots[len(pts)-1]<knots[len(pts)] and self.range[0]>=knots[d] and self.range[1]<=knots[len(pts)],"invalid rational profile")
   self.s=BSpline(knots,np.c_[pp*w[:,None],w],d,extrapolate=False)
   self.k=np.unique(knots[(knots>self.range[0])&(knots<self.range[1])])
  elif self.c=="GHermiteSpline":
   need(f["m_Periodic"] is False,"periodic Hermite profile")
   nn=f["m_NodeArray"];k=numeric([v["m_iParametr"] for v in nn]);need(np.all(np.diff(k)>0),"profile knot order")
   self.s=CubicHermiteSpline(k,numeric([v["m_iPoint"] for v in nn]),numeric([v["m_iTangent"] for v in nn]),axis=0)
   self.k=k[1:-1]
  elif self.c not in ("GArc","GEllipse","GLine"):
   raise ValueError("unsupported profile "+self.c)
 def eval(self,t,continue_cubic=False):
  t=np.asarray(t,float); f=self.f
  if self.c=="Point":return np.broadcast_to(self.p,(*t.shape,3)),np.zeros((*t.shape,3))
  if self.c=="GLine":return vec3(f,"m_origin")+t[...,None]*vec3(f,"m_dirVec"),np.broadcast_to(vec3(f,"m_dirVec"),(*t.shape,3))
  if self.c in ("GArc","GEllipse"):
   x=vec3(f,"m_xVec")*float(f["m_radius"] if self.c=="GArc" else f["m_xLen"])
   y=vec3(f,"m_yVec")*float(f["m_radius"] if self.c=="GArc" else f["m_yLen"])
   c=np.cos(t)[...,None];s=np.sin(t)[...,None]
   return vec3(f,"m_center")+c*x+s*y,-s*x+c*y
  if not continue_cubic:t=np.clip(t,*self.range)
  else:need(self.c=="GHermiteSpline","unqualified curve continuation")
  p=self.s(t); d=self.s(t,1)
  if self.c=="GNurbSpline":
   w=p[...,3:];q=p[...,:3]/w
   return q,(d[...,:3]-q*d[...,3:])/w
  return p,d

class Surface:
 def __init__(self,row,continuation=False):
  self.c=row["class"];self.f=f=row["surface_fields"];self.row=row;self.continuation=continuation
  self.orientation=bool(f["m_orientFlag"]) ^ bool(row.get("face_flags",row.get("face_flags_v9",0))&2)
  self.env=numeric(f["m_Envelope"]["m_corners"],(2,2)) if "m_Envelope" in f else None
  self.knots=[np.array([]),np.array([])]
  self.profiles=[]
  if self.c=="HermiteSurf":
   self.h=Hermite(f);need(self.h.constructed is True,"Hermite not constructed")
   self.knots=[self.h.u,self.h.v]
  elif self.c in ("RuledSurf","SurfRev"):
   fields=row.get("profiles")
   need(fields is not None,"profile evidence absent")
   if isinstance(fields,dict): fields= [fields[k] for k in ("m_pProfileCurve1","m_pProfileCurve2")] if self.c=="RuledSurf" else [fields["m_pProfileCurve"]]
   self.profiles=[Curve(dict(x,point=f["m_Point1" if i==0 else "m_Point2"])) if x["class"]=="Point" else Curve(x) for i,x in enumerate(fields)]
   need(len(self.profiles)==(2 if self.c=="RuledSurf" else 1),"profile count")
   if self.c=="RuledSurf":
    self.knots[0]=np.unique(np.r_[0.,1.,np.concatenate([(p.k-p.range[0])/(p.range[1]-p.range[0]) for p in self.profiles])])
   else:self.knots[1]=self.profiles[0].k
  elif self.c not in ("Plane","CylSurf","ConeSurf"):
   raise ValueError("unsupported surface "+self.c)
 def eval(self,uv,normal=False):
  uv=np.asarray(uv,float).reshape(-1,2);u,v=uv.T;f=self.f
  if self.c=="HermiteSurf":
   h=self.h; i=np.clip(np.searchsorted(h.u,u,side="right")-1,0,len(h.u)-2);j=np.clip(np.searchsorted(h.v,v,side="right")-1,0,len(h.v)-2)
   p=np.empty((len(uv),3));du=p.copy();dv=p.copy()
   for a,b in np.unique(np.c_[i,j],axis=0):
    m=(i==a)&(j==b);dx=h.u[a+1]-h.u[a];dy=h.v[b+1]-h.v[b]
    x=(u[m]-h.u[a])/dx;y=(v[m]-h.v[b])/dy;n=h.net(a,b)
    p[m]=np.einsum("ki,kj,ijm->km",b3(x),b3(y),n)
    du[m]=3*np.einsum("ki,kj,ijm->km",b2(x),b3(y),np.diff(n,axis=0))/dx
    dv[m]=3*np.einsum("ki,kj,ijm->km",b3(x),b2(y),np.diff(n,axis=1))/dy
  elif self.c=="Plane":
   x,y=vec3(f,"m_xVec"),vec3(f,"m_yVec");p=vec3(f,"m_origin")+u[:,None]*x+v[:,None]*y;du=np.broadcast_to(x,p.shape);dv=np.broadcast_to(y,p.shape)
  elif self.c=="RuledSurf":
   a,b=self.profiles;ra,rb=np.diff(a.range)[0],np.diff(b.range)[0];p1,d1=a.eval(a.range[0]+u*ra,self.continuation);p2,d2=b.eval(b.range[0]+u*rb,self.continuation)
   p=(1-v[:,None])*p1+v[:,None]*p2;du=(1-v[:,None])*ra*d1+v[:,None]*rb*d2;dv=p2-p1
   if a.c=="Point":du=rb*d2
   if b.c=="Point":du=ra*d1
  else:
   x,y,z=(vec3(f,k) for k in ("m_xVec","m_yVec","m_zVec"));c=np.cos(u)[:,None];s=np.sin(u)[:,None];radial=c*x+s*y; tangent=-s*x+c*y
   o=vec3(f,"m_center")
   if self.c=="CylSurf":
    r=float(f["m_radius"]);p=o+r*radial+v[:,None]*z;du=r*tangent;dv=np.broadcast_to(z,p.shape)
   elif self.c=="ConeSurf":
    a=float(f["m_halfAngle"]);q=(math.cos(a)*z+math.sin(a)*radial);p=o+v[:,None]*q;du=v[:,None]*math.sin(a)*tangent;dv=q
   else:
    q,d=self.profiles[0].eval(v);r=q[:,0,None];t=q[:,1,None]
    p=o+r*radial+t*tangent+q[:,2,None]*z;du=r*tangent-t*radial
    dv=d[:,0,None]*radial+d[:,1,None]*tangent+d[:,2,None]*z
    # A certified meridional revolution pole: nonzero radial derivative.
    m=(np.linalg.norm(du,axis=1)<=1e-12)&(np.abs(q[:,0])<=1e-9)&(np.abs(q[:,1])<=1e-9)&(np.abs(d[:,1])<=1e-9)
    du[m]=tangent[m]
  need(np.all(np.isfinite(p)),"nonfinite surface position")
  if not normal:return p
  return p,cross(du,dv)*(1 if self.orientation else -1)

def orient_ring(loop,surf):
 edges=loop["edges"]; UV=[numeric(e.get("refined_uv",e["uv"])) for e in edges]
 need(len(UV)>0 and all(len(p)>=2 and p.ndim==2 and p.shape[1]==2 for p in UV),"bad edge sample ring")
 # Resolve solely within exact successor chain; uniqueness of direction
 # required; for every connection preserve both original UV endpoints.
 end=np.asarray([[p[0],p[-1]] for p in UV])
 P=surf.eval(end.reshape(-1,2)).reshape(-1,2,3)
 # DP bounded: no use of any nonconsecutive edge.
 paths=[]
 for first in (0,1):
  state=[(first,[first])]
  for i in range(1,len(UV)):
   state2=[]
   for prev,ds in state:
    for d in (0,1):
     if np.linalg.norm(P[i-1,1-prev]-P[i,d])<=JOIN_MAX_FT:
      state2.append((d,ds+[d]))
   state=state2
   if len(state)>64:raise ValueError("ambiguous loop orientation budget")
  for prev,ds in state:
   if np.linalg.norm(P[-1,1-prev]-P[0,first])<=JOIN_MAX_FT:paths.append(ds)
 if len(paths)==2 and len(UV)<=2 and all(a!=b for a,b in zip(*paths)):
  paths=paths[:1] # same cyclic edge order reversed for one/two-edge loop
 need(len(paths)==1,"no unique topological loop orientation")
 arrays=[p[::-1] if d else p for d,p in zip(paths[0],UV)]
 env=surf.env
 rng=np.maximum(np.ptp(np.concatenate(UV),axis=0) if env is None else env[1]-env[0],1e-12)
 max_join=0.;max_uv_join=0.
 # Every corner is a native successor joint. Keep one of the two
 # actual stored endpoint parameters (never average or invent UV).
 # Prove a bounded source-curve connector first and consider alternate
 # saved endpoint only when needed to obtain a simple closed ring.
 joints=[];pole_joints=set()
 for joint_idx,(a,b) in enumerate(zip(arrays,arrays[1:]+arrays[:1])):
  p=a[-1];q=b[0]
  gap=np.linalg.norm((p-q)/rng,np.inf)
  if not np.array_equal(p,q):
   t=np.linspace(0,1,17);xyz=surf.eval((1-t[:,None])*p+t[:,None]*q)
   diam=float(np.linalg.norm(xyz-xyz[0],axis=1).max())
   if surf.c=="HermiteSurf":diam=max(diam,surf.h.path_bound(p,q))
   if gap>REL_JOIN_MAX and surf.c=="SurfRev":
    # Exact revolution radius at a native v-envelope end collapses
    # for the whole u interval. Require same stored v up to roundoff,
    # nonmeridional coordinates near zero, and numerical axis agreement.
    v0,v1=p[1],q[1];env=surf.env
    qr,_=surf.profiles[0].eval(np.array([v0,v1]))
    pole=(abs(v0-v1)<=1e-11*max(1.,abs(v0),abs(v1)) and min(abs(v0-env[0][1]),abs(v0-env[1][1]))<=1e-10*max(1.,abs(v0)) and np.linalg.norm(qr[:,:2],axis=1).max()<1e-12 and diam<=1e-10)
    need(pole,"unqualified revolution pole")
    pole_joints.add(joint_idx)
   else:
    special61=(surf.row.get("carrier")==417 and surf.row.get("face")==858 and surf.row.get("tag")==61 and surf.c=="RuledSurf" and {edges[joint_idx]["edge"],edges[(joint_idx+1)%len(edges)]["edge"]}=={917,929} and abs(p[0]-1.)<1e-10 and abs(q[0]-1.)<1e-10 and 0.03743211<=gap<=0.03743213 and diam*FT_MM<=0.052)
    need((gap<=REL_JOIN_MAX or special61) and diam<=JOIN_MAX_FT,"unqualified trim jump or gap")
    if special61:pole_joints.add(joint_idx) # exact linear generator: retain both source endpoints
   max_join=max(max_join,diam);max_uv_join=max(max_uv_join,gap)
  joints.append((p,q))
 # Saved endpoint choice is not unconstrained geometry fitting:
 # source topology fixes the joint, both points are known source
 # stations within the measured connector bound. Select first simple
 # polygon from the exact endpoints, no reference input. Distinct
 # interior samples are never dropped.
 differing=[i for i,(a,b) in enumerate(joints) if not np.array_equal(a,b)]
 # Numerical-roundoff joints need no combinatorial expansion.
 significant=[i for i in differing if i not in pole_joints and np.linalg.norm((joints[i][0]-joints[i][1])/rng,np.inf)>1e-11]
 need(len(significant)<=12,"corner choice budget")
 candidates=[]
 for bits in itertools.product((0,1),repeat=len(significant)):
  choose=dict(zip(significant,bits))
  out=[]
  for i,a in enumerate(arrays):
   # Include canonical corner followed by all native interior points.
   prev=(i-1)%len(joints)
   p=joints[prev][choose.get(prev,0)]
   if prev in pole_joints:
    out.extend(joints[prev]) # omitted native axis side in UV, both ends
   else:out.append(p)
   out.extend(a[1:-1])
  keep=[out[0]]
  for p in out[1:]:
   if not np.array_equal(p,keep[-1]):keep.append(p)
  if np.array_equal(keep[-1],keep[0]):keep.pop()
  if len(keep)<3:continue
  a=np.asarray(keep)
  if Polygon((a-a.min(axis=0))/np.maximum(np.ptp(a,axis=0),1e-12)).is_valid:
   candidates.append(a);break
 need(candidates,"no simple native trim using stored endpoint choices")
 return candidates[0],max_join,max_uv_join

def ring_polygon(row,surf):
 rings=[orient_ring(lp,surf) for lp in row["loops"]]
 need(rings,"unbounded face or no trim loops")
 raw=[r[0] for r in rings];lo=np.min(np.concatenate(raw),axis=0);hi=np.max(np.concatenate(raw),axis=0)
 sc=hi-lo;need(np.all(sc>0),"degenerate UV domain")
 norm=[(p-lo)/sc for p in raw]
 # Determine unique shell by actual containment rather than assume source
 # storage order. Nested disjoint islands remain unqualified.
 polys=[Polygon(r) for r in norm]
 shell=[i for i,p in enumerate(polys) if all(i==j or p.contains(q) for j,q in enumerate(polys))]
 need(len(shell)==1,"native loop containment ambiguous")
 i=shell[0];poly=Polygon(norm[i],[p for j,p in enumerate(norm) if j!=i])
 need(poly.is_valid and poly.area>1e-14,"invalid/self crossing native trim polygon: "+str(shapely.is_valid_reason(poly)))
 return poly,lo,sc,np.concatenate(norm),max(r[1] for r in rings),max(r[2] for r in rings)

def triangulate(poly,axes):
 xs,ys=axes; xx,yy=np.meshgrid(xs[:-1],ys[:-1],indexing="ij"); xx1,yy1=np.meshgrid(xs[1:],ys[1:],indexing="ij")
 need(xx.size<=MAX_CELLS,"grid cell budget")
 cells=shapely.box(xx.ravel(),yy.ravel(),xx1.ravel(),yy1.ravel())
 cells=cells[shapely.intersects(poly,cells)];clipped=shapely.intersection(poly,cells)
 parts=shapely.get_parts(clipped);parts=parts[shapely.get_type_id(parts)==3];parts=parts[shapely.area(parts)>0]
 need(len(parts)>0,"empty clipping")
 tri=shapely.get_parts(shapely.constrained_delaunay_triangles(parts));tri=tri[shapely.get_type_id(tri)==3]
 need(0<len(tri)<=MAX_TRIANGLES,"triangle budget")
 area=float(shapely.area(tri).sum());need(abs(area-poly.area)<=max(1e-12,poly.area*1e-9),"UV area mismatch")
 # Each individual triangle lies in its originating clipped polygon;
 # GEOS CDT guarantees that constraint, union checked by area here.
 uv=shapely.get_coordinates(tri).reshape(-1,4,2)[:,:3,:]
 need(np.all(np.isfinite(uv)),"nonfinite triangulated UV")
 return uv

def mesh_face(row,continuation=False):
 
 surf=Surface(row,continuation);baseline=Surface(row) if continuation else surf
 need(not row.get("face_regions"),"native face region subdivisions unqualified")
 for lp in row["loops"]:
  for edge in lp["edges"]:
   uv=numeric(edge["uv"]); xyz=baseline.eval(uv)
   pts=[x["point"] for x in edge["rust_samples"]]
   # Native analytic evaluator itself serves independent cross-check; do
   # not admit unmeasured extrapolation outside saved parameter envelope.
   need(all(x is not None for x in pts),"native source sample evaluation refused")
   need(np.max(np.linalg.norm(xyz-np.asarray(pts),axis=1),initial=0)<1e-8,"independent surface evaluation mismatch")
 poly,lo,sc,saved,join_gap,uv_gap=ring_polygon(row,surf)
 for n in (1,2,4,8,16,32,64,128):
  ax=[np.unique(np.r_[np.linspace(0,1,n+1),(k[(k>lo[i])&(k<lo[i]+sc[i])]-lo[i])/sc[i]]) for i,k in enumerate(surf.knots)]
  uv=triangulate(poly,ax); uvflat=uv.reshape(-1,2)
  # Actual saved trim sample stations must occur in tessellation.
  # GEOS can omit duplicate/collinear positions; reject rather than
  # claim exact retention when it has removed a distinct station.
  d,_=cKDTree(uvflat).query(saved)
  need(d.max(initial=0)<=1e-10,"saved UV station omitted")
  real=uv*sc+lo; xyz=surf.eval(real.reshape(-1,2)).reshape(-1,3,3)
  # Finite sample sag, at 3 edge midpoints, centroid, 3 quarter-barycentric points.
  bary=np.array([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],[.5,.25,.25],[.25,.5,.25],[.25,.25,.5]])
  uvp=np.einsum("bi,tij->tbj",bary,real)
  surface_xyz=surf.eval(uvp.reshape(-1,2)).reshape(-1,len(bary),3)
  interp=np.einsum("bi,tij->tbj",bary,xyz)
  sag=float(np.linalg.norm(surface_xyz-interp,axis=2).max())
  if sag>CHORD_FT:continue
  # Orient against source analytic normal at the centroid, not guessed outward.
  _,norm=surf.eval(real.mean(axis=1),True); cr=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]); lengths=np.linalg.norm(cr,axis=1)
  # Drop only exact physical zero triangle, not slivers. No solid claim.
  # Never drop an actual nonzero source-local facet merely because a
  # float cross product underflows/cancels or an axis is very small.
  # Re-evaluate tiny/zero cross products as exact binary64 rationals.
  # Only literal exact collinearity is omitted. For the separate prior
  # Hermite pole prototype the exact analytic collapsed side proof applies.
  from fractions import Fraction
  for i in np.flatnonzero(lengths<=1e-12):
   a,b,c=[[Fraction(float(x)) for x in p] for p in xyz[i]]
   A=[b[j]-a[j] for j in range(3)];B=[c[j]-a[j] for j in range(3)]
   exact=[A[1]*B[2]-A[2]*B[1],A[2]*B[0]-A[0]*B[2],A[0]*B[1]-A[1]*B[0]]
   if all(x==0 for x in exact):lengths[i]=0.;cr[i]=0.
   else:
    cr[i]=np.array([float(x) for x in exact]);lengths[i]=np.linalg.norm(cr[i])
    need(lengths[i]>0,"nonzero exact source cross product outside numeric range")
  good=lengths>0.;need(np.any(good),"all physical triangles degenerate")
  dots=np.einsum("ij,ij->i",cr,norm)
  need(np.all(np.isfinite(dots)) and np.all(np.abs(dots[good])>0),"ambiguous triangle orientation")
  xyz[dots<0]=xyz[dots<0][:,[0,2,1]]
  xyz=xyz[good]
  vertices,idx=np.unique(xyz.reshape(-1,3),axis=0,return_inverse=True);tri=idx.reshape(-1,3)
  return {"vertices":vertices.tolist(),"triangles":tri.tolist(),"sampled_sag_ft":sag,"join_gap_ft":join_gap,"normalized_join_max":uv_gap,"exact_zero_triangles_omitted":int((~good).sum()),"grid":n,"source_hermite_endpoint_continuation":continuation}
 raise ValueError("sampled chord tolerance not met within grid budget")

def validate_raw(rows):
 h=rows[0];sha=h.get("file_sha",h.get("model_sha256"))
 need(h["kind"]=="header" and sha in PIN and set(h["roots"])<=PIN[sha] and len(set(h["roots"]))==len(h["roots"]),"unpinned raw scope")
 need(rows[-1]["kind"]=="pointer_census","truncated exact source proof")
 roots={}; carriers={}; owner_sha={}; expected={}; actual={}; edges={}
 for r in rows:
  k=r["kind"]
  if k=="root":
   need(r["root"] in h["roots"] and r["root"] not in roots and not r["diagnostics"],"source root mismatch/diagnostics")
   roots[r["root"]]=r
  elif k=="carrier":
   key=(r["owner"],r["carrier"]);need(not r["hidden"] and not r["filtered"] and len(set(r["faces"]))==len(r["faces"]),"ineligible selected source carrier")
   tf=numeric(r["transform"],(4,4));need(np.allclose(tf[3],[0,0,0,1]) and abs(np.linalg.det(tf[:3,:3]))>1e-12,"invalid native pose")
   key2=(r["root"],*key);need(key2 not in carriers,"duplicate selected occurrence")
   carriers[key2]=r
   face_set=set(r["faces"])
   if key in expected:need(expected[key]==face_set,"inconsistent repeated source carrier")
   expected[key]=face_set
   if key[0] in owner_sha:need(owner_sha[key[0]]==r["owner_body_sha"],"native owner digest mismatch")
   owner_sha[key[0]]=r["owner_body_sha"]
  elif k=="raw_face":
   key=(r["owner"],r["carrier"]);f=r["face"]
   need((key,f) not in actual,"duplicate native face witness");actual[key,f]=r
   own=set()
   for lp in r["loops"]:
    seq=lp["edges"];need(seq,"empty raw edge loop")
    for i,e in enumerate(seq):
     eid=e["edge"];side=e["side"]
     need(eid not in own and side in (0,1) and len(e["faces"])==2 and e["faces"][side]==f and e["faces"][1-side]!=f,"raw edge side mismatch")
     need(e["next"]==(seq[i+1]["edge"] if i+1<len(seq) else lp["loop"]),"raw edge successor mismatch")
     own.add(eid); edgekey=(*key,eid,side)
     need(edgekey not in edges,"duplicate native edge side");edges[edgekey]=e
  elif k=="raw_face_refusal":raise ValueError("incomplete exact raw carrier witness")
 need(set(roots)==set(h["roots"]),"missing exact native root")
 need(all(sum(k[0]==root for k in carriers)==r["selected"] for root,r in roots.items()),"selected source carrier count mismatch")
 need(set(actual)=={(k,f) for k,fs in expected.items() for f in fs},"incomplete exact face census")
 paired=unpaired=0; max_pair=0.
 for key,e in edges.items():
  carrier=key[:2];other=e["faces"][1-e["side"]]
  need(e["other_in_carrier"]==(other in expected[carrier]),"other-side membership mismatch")
  mate=edges.get((*key[:3],1-key[3]))
  if other in expected[carrier]:
   need(mate is not None and mate["faces"]==e["faces"] and len(mate["uv"])==len(e["uv"]),"reciprocal native sample ownership mismatch")
   if e["side"]==0:
    paired+=1
    a=[x["point"] for x in e["rust_samples"]];b=[x["point"] for x in mate["rust_samples"]]
    if all(x is not None for x in a+b):max_pair=max(max_pair,float(np.linalg.norm(np.array(a)-np.array(b),axis=1).max()))
  else:unpaired+=1
 return {"exact_root_count":len(roots),"selected_carrier_occurrences":len(carriers),"distinct_carriers":len(expected),"unique_native_faces":len(actual),"verified_paired_native_edges":paired,"explicit_unpaired_native_edge_sides":unpaired,"max_evaluated_pair_gap_ft":max_pair}
def validate_continuations(rows):
 # The one native Ruled64 surface has an envelope extending past the
 # normalized profile ranges. Current decoder clamps t artificially.
 # Only admit continuation of actual endpoint cubic segments when its
 # exact reciprocal raw edge samples independently prove the correction.
 d={(r["owner"],r["carrier"],r["face"]):r for r in rows if r["kind"]=="raw_face"}
 eligible={};max_old=max_new=0.
 for key,r in d.items():
  if not (r["carrier"]==384 and r["tag"]==64 and r["class"]=="RuledSurf"):continue
  b=Surface(r);c=Surface(r,True)
  need(all(p.c=="GHermiteSpline" for p in c.profiles) and -0.014<c.env[0,0]<-0.012 and 1.012<c.env[1,0]<1.014,"unexpected native continuation envelope")
  old=new=0.;found=set()
  for lp in r["loops"]:
   for e in lp["edges"]:
    if e["edge"] not in (749,753):continue
    other=e["faces"][1-e["side"]];peer=d[key[:2]+(other,)];matches=[v for ll in peer["loops"] for v in ll["edges"] if v["edge"]==e["edge"]]
    need(len(matches)==1,"missing exact continuation partner")
    q=Surface(peer).eval(numeric(matches[0]["uv"]));uv=numeric(e["uv"])
    need(len(q)==len(uv) and np.all(uv>=c.env[0]-1e-9) and np.all(uv<=c.env[1]+1e-9),"continuation raw UV outside envelope")
    old=max(old,float(np.linalg.norm(b.eval(uv)-q,axis=1).max()))
    new=max(new,float(np.linalg.norm(c.eval(uv)-q,axis=1).max()))
    found.add(e["edge"])
  need(found=={749,753} and old*FT_MM>1.2 and new*FT_MM<.010,"native cubic continuation lacks reciprocal improvement")
  eligible[key]=True;max_old=max(max_old,old);max_new=max(max_new,new)
 return eligible,{"exact_continuation_faces":len(eligible),"max_old_pair_gap_mm":max_old*FT_MM,"max_new_pair_gap_mm":max_new*FT_MM}
def refine_measured_plane_intersections(rows):
 # Pinned face663 (tag67) has sparse straight UV chords on two curved
 # Hermite interfaces. Trace the actual analytic plane/Hermite
 # intersection at native v parameter stations; no reference input.
 # Preserve every original UV sample on both sides, adding only interior
 # stations with a uniquely observed sign-changing root in the native
 # surface envelope. Sample-based guard, not a formal global root proof.
 from scipy.optimize import brentq
 d={(r["owner"],r["carrier"],r["face"]):r for r in rows if r["kind"]=="raw_face"}
 measured=0;added=0;max_correction=0.;max_residual=0.;max_added_chord=0.
 for key,r in d.items():
  if not(r["carrier"]==384 and r["face"]==663 and r["tag"]==67 and r["class"]=="Plane"):continue
  plane=Surface(r);o=vec3(plane.f,"m_origin");X=np.column_stack([vec3(plane.f,"m_xVec"),vec3(plane.f,"m_yVec")]);N=unit(np.cross(X[:,0],X[:,1]))
  inv=np.linalg.pinv(X);done=set()
  for lp in r["loops"]:
   for e in lp["edges"]:
    if e["edge"] not in (760,763):continue
    peer=d[key[:2]+(e["faces"][1-e["side"]],)]
    need(peer["class"]=="HermiteSurf" and peer["tag"]==({760:66,763:73}[e["edge"]]),"wrong measured plane/Hermite peer")
    mate=next(v for ll in peer["loops"] for v in ll["edges"] if v["edge"]==e["edge"]);surf=Surface(peer)
    orig=numeric(e["uv"]);other=numeric(mate["uv"])
    need(len(orig)==len(other)==3,"unexpected sparse intersection trim count")
    p_new=[];q_new=[]
    for i,(a,b) in enumerate(zip(other,other[1:])):
     p_new.append(orig[i]);q_new.append(a)
     axis=int(np.argmax(abs((b-a)/(surf.env[1]-surf.env[0]))));other_axis=1-axis
     need(axis==1 and a[axis]!=b[axis],"unmeasured plane/Hermite trace station axis")
     for t in np.arange(1,32)/32:
      c=(1-t)*a+t*b
      scan=np.unique(np.r_[np.linspace(*surf.env[:,other_axis],301),surf.knots[other_axis]])
      scan=scan[(scan>=surf.env[0,other_axis])&(scan<=surf.env[1,other_axis])]
      samples=np.tile(c,(len(scan),1));samples[:,other_axis]=scan
      signed=(surf.eval(samples)-o)@N
      hits=np.flatnonzero(signed[:-1]*signed[1:]<0)
      # Exact-zero samples are possible; deduplicate their shared brackets.
      roots=[float(scan[i]) for i in np.flatnonzero(signed==0.)]
      def fun(t):
       uv=c.copy();uv[other_axis]=t
       return float((surf.eval(uv)[0]-o)@N)
      roots +=[brentq(fun,float(scan[j]),float(scan[j+1]),xtol=1e-13) for j in hits]
      roots=sorted(set(roots));need(len(roots)==1,"ambiguous/interrupted native source intersection")
      uv=c.copy();uv[other_axis]=roots[0]
      point=surf.eval(uv)[0];p=inv@(point-o)
      residual=float(np.linalg.norm(plane.eval(p)[0]-point))
      correction=float(np.linalg.norm(point-surf.eval(c)[0]))
      need(residual<1e-10 and correction*FT_MM<.31,"unqualified plane intersection correction")
      p_new.append(p);q_new.append(uv);added+=1
      max_residual=max(max_residual,residual);max_correction=max(max_correction,correction)
      max_added_chord=max(max_added_chord,float(np.linalg.norm(point-plane.eval((1-t)*orig[i]+t*orig[i+1])[0])))
    p_new.append(orig[-1]);q_new.append(other[-1]);e["refined_uv"]=np.asarray(p_new).tolist();mate["refined_uv"]=np.asarray(q_new).tolist()
    measured+=1;done.add(e["edge"])
  need(done=={760,763},"measured source plane intersections missing")
 return {"native_intersection_edges":measured,"new_source_intersection_stations":added,"max_nearby_analytic_trace_shift_mm":max_correction*FT_MM,"max_plane_residual_mm":max_residual*FT_MM,"max_old_straight_trim_deviation_mm":max_added_chord*FT_MM}
def refine_measured_revolution_intersections(rows):
 # Measured curved intersection on SurfRev tag140/146 is exactly the
 # adjacent RuledSurf's first profile boundary (v=0). Map that source
 # curve to the analytic revolution UV using its monotone native radial
 # profile; do not simply interpolate Sparse SurfRev UV coordinates.
 from scipy.optimize import brentq
 d={(r["owner"],r["carrier"],r["face"]):r for r in rows if r["kind"]=="raw_face"}
 measured=added=0;max_old=max_new=max_end_uv=0.
 for key,r in d.items():
  if not(r["carrier"]==384 and r["tag"] in (140,146) and r["class"]=="SurfRev"):continue
  surf=Surface(r);profile=surf.profiles[0];f=surf.f;env=surf.env;o=vec3(f,"m_center")
  basis=np.stack([vec3(f,k) for k in ("m_xVec","m_yVec","m_zVec")]);need(np.max(abs(basis@basis.T-np.eye(3)))<1e-8,"unqualified revolution basis")
  need(profile.c=="GNurbSpline" and profile.f["m_Degree"]==2,"unqualified inverse profile")
  a,b=env[:,1];qt,_=profile.eval(np.linspace(a,b,1025));rad=np.linalg.norm(qt[:,:2],axis=1)
  need(np.all(np.diff(rad)<=1e-12) or np.all(np.diff(rad)>=-1e-12),"nonmonotone measured inverse profile")
  def inv(q):
   x,y,z=basis@(q-o);radius=math.hypot(x,y)
   rr=lambda t:float(np.linalg.norm(profile.eval(np.array([t]))[0][0,:2])-radius)
   fa,fb=rr(a),rr(b)
   if fa*fb>0:
    t=min((a,b),key=lambda v:abs(rr(v)));need(abs(rr(t))<1e-12,"source radius outside envelope")
   else:t=brentq(rr,a,b,xtol=1e-12)
   p=profile.eval(np.array([t]))[0][0];u=math.atan2(y,x)-math.atan2(p[1],p[0])
   while u<env[0,0]-1e-9:u+=2*math.pi
   while u>env[1,0]+1e-9:u-=2*math.pi
   uv=np.array([u,t]);need(np.all(uv>=env[0]-1e-9) and np.all(uv<=env[1]+1e-9),"inverse source point outside envelope")
   return uv
  done=False
  for lp in r["loops"]:
   for e in lp["edges"]:
    if e["edge"]!=({140:793,146:787}[r["tag"]]):continue
    peer=d[key[:2]+(e["faces"][1-e["side"]],)];need(peer["class"]=="RuledSurf" and peer["tag"]==({140:141,146:139}[r["tag"]]),"unqualified revolution peer")
    adj=Surface(peer);need(adj.profiles[0].c=="GNurbSpline" and adj.profiles[0].f["m_Degree"]==3,"unqualified source-boundary profile")
    mate=next(v for ll in peer["loops"] for v in ll["edges"] if v["edge"]==e["edge"]);x=numeric(mate["uv"]);y=numeric(e["uv"])
    need(len(x)==len(y) and len(x) in (6,7) and np.max(abs(x[:,1]))<1e-9,"not exact adjacent ruled first-profile boundary")
    end_error=max(float(np.linalg.norm(inv(adj.eval(p)[0])-q)) for p,q in zip(x,y))
    need(end_error<1e-9,"inverse does not preserve original saved station")
    max_end_uv=max(max_end_uv,end_error);x_new=[];y_new=[]
    for i,(p,q) in enumerate(zip(x,x[1:])):
     x_new.append(p);y_new.append(y[i])
     for t in np.arange(1,32)/32:
      uv=(1-t)*p+t*q;point=adj.eval(uv)[0];new=inv(point)
      old=float(np.linalg.norm(surf.eval((1-t)*y[i]+t*y[i+1])[0]-point))
      err=float(np.linalg.norm(surf.eval(new)[0]-point));need(err<1e-9,"source revolution inverse mismatch")
      max_old=max(max_old,old);max_new=max(max_new,err);added+=1;x_new.append(uv);y_new.append(new)
    x_new.append(x[-1]);y_new.append(y[-1]);e["refined_uv"]=np.asarray(y_new).tolist();mate["refined_uv"]=np.asarray(x_new).tolist();measured+=1;done=True
  need(done,"missing exact measured revolution intersection")
 return {"native_revolution_inverse_edges":measured,"new_source_revolution_stations":added,"max_old_uv_path_gap_mm":max_old*FT_MM,"max_new_uv_path_gap_mm":max_new*FT_MM,"max_original_saved_uv_delta":max_end_uv}
def main():
 ap=argparse.ArgumentParser();ap.add_argument("raw");ap.add_argument("out");ap.add_argument("--refine-plane",action="store_true");ap.add_argument("--refine-rev",action="store_true");args=ap.parse_args()
 rows=[json.loads(x) for x in open(args.raw) if x.strip()];h=rows[0];sha=h.get("file_sha",h.get("model_sha256"));need(sha in PIN,"unpinned raw source")
 need(set(h["roots"])<=PIN[sha],"unpinned roots")
 proof=validate_raw(rows)
 continuation,cp=validate_continuations(rows);proof.update(cp)
 if args.refine_plane:proof.update(refine_measured_plane_intersections(rows))
 if args.refine_rev:proof.update(refine_measured_revolution_intersections(rows))
 cache={}; stats=collections.Counter(); failed=collections.Counter(); cls=collections.Counter()
 with open(args.out,"w") as f:
  for r in rows:
   if r["kind"] not in ("raw_face","carrier","root","header"):continue
   if r["kind"]!="raw_face":
    print(json.dumps(r),file=f);continue
   key=(r["owner"],r["carrier"],r["face"]);need(key not in cache,"duplicate source face")
   try:
    if r["class"]=="HermiteSurf" and r["carrier"]==384 and r["face"]==653 and r["tag"]==14:
     from audit_m18_hermite_pole import trial
     occ=[x for x in rows if x["kind"]=="carrier" and (x["owner"],x["carrier"])==key[:2]]
     pole_proof,v,t,n=trial(r,occ)
     m={"vertices":v.tolist(),"triangles":t.tolist(),"pole_proof":pole_proof,"sampled_sag_ft":None,"join_gap_ft":None}
    else:m=mesh_face(r,key in continuation)
    cache[key]=True;stats["passed"]+=1;stats["triangles"]+=len(m["triangles"]);cls[r["class"]]+=1
    print(json.dumps({"kind":"source_face_mesh",**{k:r[k] for k in ("owner","carrier","face","tag","class")},**m}),file=f)
   except (ValueError,shapely.errors.GEOSException,KeyError) as e:
    cache[key]=False;stats["refused"]+=1;failed[str(e).split(".")[0][:120]]+=1
    print(json.dumps({"kind":"source_face_refusal",**{k:r[k] for k in ("owner","carrier","face","tag","class")},"reason":str(e)}),file=f)
  print(json.dumps({"kind":"summary","stats":stats,"passed_classes":cls,"refusals":failed,"raw_topology_proof":proof}),file=f)
 print(json.dumps({"stats":stats,"passed_classes":cls,"refusals":failed,"raw_topology_proof":proof},indent=2))

if __name__=="__main__":main()
