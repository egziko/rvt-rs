#!/usr/bin/env python3
"""Independent worst-vertex witness for two measured coarse IFC native faces.

Reference triangles are not used to construct the candidate. Verify that
the three vertices of each nearest coarse native reference triangle invert
onto the independently decoded source RuledSurf, and the worst candidate
vertex corresponds to an interior UV point of that same triangle. Report
actual sampled analytic-to-coarse-chord difference; not a continuous bound.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.optimize import minimize_scalar
import audit_m19_complete_body as oracle
from recover_m19_uv import Surface

MM=304.8
def need(ok,why):
    if not ok:raise ValueError(why)
def nearest(points,tri):
    a,b,c=tri[:,0],tri[:,1],tri[:,2];e=b-a;f=c-a
    dot=lambda a,b:np.sum(a*b,axis=-1)
    ee,ef,ff=dot(e,e),dot(e,f),dot(f,f);den=ee*ff-ef*ef
    worst=None
    for lo in range(0,len(points),48):
        p=points[lo:lo+48];q=p[:,None,:]-a
        qe,qf=dot(q,e),dot(q,f)
        u=np.divide(qe*ff-qf*ef,den,out=np.zeros_like(qe),where=den>1e-30)
        v=np.divide(qf*ee-qe*ef,den,out=np.zeros_like(qe),where=den>1e-30)
        proj=a+u[...,None]*e+v[...,None]*f
        ds=np.linalg.norm(proj-p[:,None,:],axis=-1)
        ds[(u<0)|(v<0)|(u+v>1)|(den<=1e-30)]=np.inf
        for x,y in ((a,b),(b,c),(c,a)):
            g=y-x;qq=p[:,None,:]-x;gg=dot(g,g)
            t=np.clip(np.divide(dot(qq,g),gg,out=np.zeros_like(ds),where=gg>0),0,1)
            xy=x+t[...,None]*g
            ds=np.minimum(ds,np.linalg.norm(xy-p[:,None,:],axis=-1))
        near=ds.min(axis=1);i=int(near.argmax());j=int(ds[i].argmin())
        if worst is None or near[i]>worst[0]:worst=float(near[i]),lo+i,j
    return worst
def inverse(s,q,z0,z1):
    v=(q[2]-z0)/(z1-z0)
    U=np.linspace(0,1,257)
    dist=np.linalg.norm(s.eval(np.column_stack([U,np.full(len(U),v)]))-q,axis=1)
    best=None
    for ii in np.flatnonzero((dist<=np.r_[np.inf,dist[:-1]])&(dist<=np.r_[dist[1:],np.inf])):
        lo,hi=U[max(0,ii-1)],U[min(len(U)-1,ii+1)]
        sol=minimize_scalar(lambda u:np.sum((s.eval([[u,v]])[0]-q)**2),
            method="bounded",bounds=(lo,hi),options={"xatol":1e-14})
        if best is None or sol.fun<best[0]:best=(sol.fun,np.array([sol.x,v]))
    need(best is not None and np.isfinite(best[0]),"source inverse unsuccessful")
    return float(np.sqrt(best[0])*MM),best[1]
def score(f,mesh,tri,labels):
    s=Surface(f);vs=np.asarray(mesh["vertices"],float)
    need(vs.ndim==2 and vs.shape[1]==3 and len(vs)>0 and np.isfinite(vs).all(),"invalid source mesh vertices")
    need(mesh["tag"]==f["tag"] and mesh["face"]==f["face"] and mesh["owner"]==f["owner"] and mesh["carrier"]==417,"source face identity mismatch")
    d,i,j=nearest(vs,tri);q=vs[i];target=tri[j]
    # Independently verify the source's two profiles are individually in
    # parallel horizontal planes. Then v is exactly determined by z.
    z0,z1=s.eval([[0,0],[0,1]])[:,2]
    for prof,z in zip(f["profiles"],(z0,z1)):
        need(prof["class"]=="GNurbSpline" and all(abs(cp["m_Point"][2]-z)<1e-10 for cp in prof["fields"]["m_ctrlPoints"]), "not a measured parallel-profile ruled face")
    need(abs(z1-z0)>1e-5,"degenerate ruled interpolation")
    qi,uvq=inverse(s,q,z0,z1)
    inv=[inverse(s,p,z0,z1) for p in target]
    vt=np.array([x[1] for x in inv]);vertex_error=max(x[0] for x in inv)
    uvw=np.linalg.solve(np.r_[vt.T,np.ones((1,3))],np.r_[uvq,1])
    need(qi<1e-4 and vertex_error<1e-4 and uvw.min()>-1e-5,"not an exact native coarse triangle covering source point")
    chord=uvw@target
    # Sample exact native UV triangle's barycentric midpoints and centroid.
    bary=np.array([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],[.25,.25,.5],[.25,.5,.25],[.5,.25,.25]])
    sag=float(np.linalg.norm(s.eval(bary@vt)-bary@target,axis=1).max()*MM)
    return {"worst_source_vertex_to_native_mm":d*MM,
            "native_triangle_leaf_size":int(labels[j]),
            "max_native_triangle_vertex_source_inverse_mm":vertex_error,"candidate_source_inverse_mm":qi,
            "min_candidate_uv_barycentric":float(uvw.min()),
            "candidate_same_uv_coarse_chord_deviation_mm":float(np.linalg.norm(chord-q)*MM),
            "seven_native_uv_barycentric_sag_sample_max_mm":sag}
def run(model,repo,raw_path,mesh_path,ifc_path,baseline_path):
    oracle.ref.wc.setup(repo);oracle.ref.wc.MAX_TRIANGLES=oracle.MAX_TRIANGLES
    pin=oracle.ref.PINS[model]
    need(oracle.ref.digest(ifc_path)==pin["reference"] and oracle.ref.digest(baseline_path)==pin["prior"],"native and prior baseline pin mismatch")
    raw=[json.loads(l) for l in Path(raw_path).read_text().splitlines()]
    meshes=[json.loads(l) for l in Path(mesh_path).read_text().splitlines()]
    need(raw[0]["file_sha"]==meshes[0]["file_sha"]==pin["rvt"],"source pin mismatch")
    bm=oracle.ref.wc.ifc.open(str(baseline_path));tags,_=oracle.ref.scope(bm,pin);del bm
    rm=oracle.ref.wc.ifc.open(str(ifc_path));rf=oracle.ref.site_frame(rm)
    selected={}
    for r in raw:
        if r["kind"]=="carrier" and r["carrier"]==417:
            own=r["owner"]
            if own not in selected or r["root"]<selected[own]["root"]:selected[own]=r
    out={}
    for owner,c in selected.items():
        root=c["root"];p=oracle.ref.product(rm,root,tags[root]);parts=oracle.native_parts(rm,p,rf)
        tr=oracle.rigid(c["transform"]);tri=[];labels=[]
        for _,(_,t) in parts.items():
            if len(t) in (282,1010):tri.append((t-tr[:3,3])@tr[:3,:3]);labels.extend([len(t)]*len(t))
        need(sorted(len(t) for t in tri)==[282,1010],"native exact leaf census mismatch")
        tri=np.concatenate(tri);labels=np.asarray(labels)
        for tag in (12,58):
            fs=[r for r in raw if r["kind"]=="raw_face" and r["owner"]==owner and r["carrier"]==417 and r["tag"]==tag]
            ms=[r for r in meshes if r["kind"]=="source_face_mesh" and r["owner"]==owner and r["carrier"]==417 and r["tag"]==tag]
            need(len(fs)==len(ms)==1,"missing or duplicate exact face")
            out.setdefault(tag,[]).append(score(fs[0],ms[0],tri,labels))
    agg={}
    for tag,rows in out.items():
        agg[tag]={"owner_count":len(rows),"native_triangle_leaf_sizes":sorted({r["native_triangle_leaf_size"] for r in rows})}
        for k in rows[0]:
            if k.startswith("native_triangle_leaf_size"):continue
            agg[tag][k+"_range"]=[min(r[k] for r in rows),max(r[k] for r in rows)]
    return {"model":model,"source_sha":pin["rvt"],"reference_sha":pin["reference"],
            "source_owner_count":len(selected),"worst_vertex_witnesses":agg,
            "candidate_created_from_ifc_reference":False,"continuous_bound_certified":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",choices=["office","housing"],required=True)
    for k in ("repo","raw","mesh","reference","prior"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(json.dumps(run(a.model,a.repo,a.raw,a.mesh,a.reference,a.prior),indent=2))
if __name__=="__main__":main()

