#!/usr/bin/env python3
"""Source-only independent plane/cylinder shared polygon edge diagnostic.

Works on actual probe_m13_collapsed_profiles local meshes and source analytic
surface fields. Identifies shared mesh boundary segments, not native graph
edge membership. For witnessed segments where both endpoints are on the two
raw analytic carriers, independently evaluates the analytic intersection at
interior angular samples. No default changes and no native-IFC claim.
"""
import argparse, collections, json, math
import numpy as np
MM=304.8

def unit(a):
    n=np.linalg.norm(a)
    if not np.isfinite(n) or n<1e-12: raise ValueError("degenerate normal")
    return a/n

def edges(m):
    v=np.asarray(m["vertices"],dtype=float)
    t=np.asarray(m["triangles"],dtype=np.int64)
    q=np.rint(v*1e7).astype(np.int64)
    out=collections.defaultdict(list)
    for tri in t:
        for i,j in zip(tri,np.roll(tri,-1)):
            k=tuple(sorted((tuple(q[i]),tuple(q[j]))))
            if k[0]!=k[1]: out[k].append((v[i],v[j]))
    return {k:w[0] for k,w in out.items() if len(w)==1}

def distance_segment(p,a,b):
    d=b-a; den=np.dot(d,d)
    if den<1e-22: raise ValueError("degenerate segment")
    return np.linalg.norm(p-(a+np.clip(np.dot(p-a,d)/den,0.,1.)*d))

def diagnostic(a,b,p,c):
    o=np.asarray(p["m_origin"]); px=np.asarray(p["m_xVec"]); py=np.asarray(p["m_yVec"])
    n=unit(np.cross(px,py))
    center=np.asarray(c["m_center"]);x=np.asarray(c["m_xVec"]);y=np.asarray(c["m_yVec"]);z=np.asarray(c["m_zVec"])
    r=float(c["m_radius"]);axes=np.stack((x,y,z))
    if not np.allclose(axes@axes.T,np.eye(3),atol=1e-8,rtol=0): return {"refusal":"nonorthogonal source cylinder basis"}
    endpoints=np.stack((a,b))
    delta=endpoints-center; local=delta@axes.T
    flat=float(np.abs((endpoints-o)@n).max())
    radial=float(np.abs(np.hypot(local[:,0],local[:,1])-r).max())
    if max(flat,radial)>2e-7:
        return {"refusal":"shared mesh endpoints not on both raw carriers","endpoint_plane_mm":flat*MM,"endpoint_cylinder_mm":radial*MM}
    theta=np.arctan2(local[:,1],local[:,0])
    dtheta=math.atan2(math.sin(theta[1]-theta[0]),math.cos(theta[1]-theta[0]))
    if abs(dtheta)<1e-9: return {"chord_to_analytic_intersection_sampled_mm":0.,"generator":True}
    nz=np.dot(n,z)
    if abs(nz)<1e-7:return {"refusal":"near-axis-parallel plane, arc not qualified"}
    worst=0.
    for t in np.linspace(0.,1.,33)[1:-1]:
        u=theta[0]+dtheta*t
        ring=center+r*(math.cos(u)*x+math.sin(u)*y)
        v=-np.dot(n,ring-o)/nz
        sample=ring+v*z
        worst=max(worst,float(distance_segment(sample,a,b)))
    return {"chord_to_analytic_intersection_sampled_mm":worst*MM,
            "endpoint_plane_mm":flat*MM,"endpoint_cylinder_mm":radial*MM,
            "angular_span_deg":abs(dtheta)*180/math.pi,"plane_axis_dot":float(nz),"generator":False}

def run(path):
    rows=[json.loads(l) for l in open(path)]
    carrier=collections.defaultdict(dict);faces={}
    for r in rows:
        if r["kind"]=="analytic_face":
            key=r["root"],r["source_owner"],r["carrier_index"],r["face_index"]
            faces[key]=r
        elif r["kind"]=="local_face":
            key=r["root"],r["source_owner"],r["carrier_index"]
            carrier[key].setdefault(r["face_index"],[]).append(r["mesh"])
    for key,parts in carrier.items():
        boundaries={}
        for fi,meshes in parts.items():
            if len(meshes)!=1: continue
            f=faces[key+(fi,)]
            if f["surface_class"] not in ("Plane","CylSurf"):continue
            for e,points in edges(meshes[0]).items():
                boundaries.setdefault(e,[]).append((f,points))
        hits=collections.defaultdict(list)
        for e,linked in boundaries.items():
            if len(linked)!=2: continue
            (f1,_),(f2,_)=linked
            if {f1["surface_class"],f2["surface_class"]}!={"Plane","CylSurf"}:continue
            (p,_),(c,ab)=linked if f1["surface_class"]=="Plane" else linked[::-1]
            result=diagnostic(*ab,p["surface_fields"],c["surface_fields"])
            hits[(p["face_tag"],c["face_tag"])].append(result)
        for (p,c),vals in hits.items():
            valid=[v for v in vals if "refusal" not in v]
            worst=max(valid,key=lambda x:x["chord_to_analytic_intersection_sampled_mm"],default=None)
            print(json.dumps({"root":key[0],"source_owner":key[1],"carrier_index":key[2],"plane_tag":p,"cylinder_tag":c,
                "coincident_mesh_boundary_segments":len(vals),"witnessed_analytic_intersection_segments":len(valid),
                "refusals":dict(collections.Counter(v["refusal"] for v in vals if "refusal" in v)),"worst":worst}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("probe");run(p.parse_args().probe)
