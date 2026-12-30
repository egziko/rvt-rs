#!/usr/bin/env python3
"""M17 exact-native-edge paired tessellation boundary-chain diagnosis.

Native edge identities and paired UV arrays are gated by the raw source
pointer proof and independent source mesh audit. A 1e-6 foot quantized mesh
position graph is used *only for this diagnostic*, not to modify vertices.
Compare uniquely traced boundary chains between consecutive original source
samples, refusing any route through another saved sample or branching graph.
Point-to-polyline scores are sampled at chain vertices, not continuous
Hausdorff or analytic surface bounds. Never weld, refine or claim solid closure.
"""
import argparse
import collections
import json
import pathlib
import numpy as np
import audit_m17_wc_native_edges as base
def keys(points):
    points=base.numeric(points)
    base.need(points.ndim==2 and points.shape[1]==3 and np.abs(points).max(initial=0)<1e6,
              "diagnostic point shape/budget")
    return [tuple(int(x) for x in q) for q in np.rint(points*1e6)]
def boundary_graph(mesh):
    v,t=base.checked_mesh(mesh); k=keys(v); use=collections.Counter()
    for f in t:
        p=[k[i] for i in f]
        if len(set(p))!=3: continue
        # Ignore exact zero integer-area triangles only for the diagnostic boundary census.
        x=[p[1][i]-p[0][i] for i in range(3)]; y=[p[2][i]-p[0][i] for i in range(3)]
        if not any(x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3] for i in range(3)):continue
        for a,b in zip(p,p[1:]+p[:1]):use[tuple(sorted((a,b)))]+=1
    g=collections.defaultdict(set)
    for (a,b),n in use.items():
        if n==1:g[a].add(b);g[b].add(a)
    return g
def chain(g,a,b,blocked):
    if a==b:return None,"collapsed_source_interval"
    if a not in g or b not in g:return None,"endpoint_not_on_mesh_boundary"
    if len(g[a])!=2 or len(g[b])!=2:return None,"branching_boundary_endpoint"
    found=[]
    for n in g[a]:
        path=[a]; prev=a; cur=n; seen={a}
        while cur not in seen and cur not in blocked and len(path)<=10000:
            path.append(cur);seen.add(cur)
            if cur==b:found.append(path);break
            if len(g[cur])!=2:break
            nxt=g[cur]-{prev}
            if len(nxt)!=1:break
            prev,cur=cur,next(iter(nxt))
    return (found[0],"qualified") if len(found)==1 else (None,"nonunique_or_disconnected_boundary_chain")
def pt_polyline(p,l):
    p=np.array(p,dtype=float);l=np.array(l,dtype=float);a=l[:-1];d=l[1:]-a
    dv=(d*d).sum(axis=1)
    base.need((dv>0).all(),"zero segment in qualified boundary")
    base.need(0<len(p)<=10000 and 2<=len(l)<=10000,"boundary chain distance budget")
    worst=0.
    for block in np.array_split(p,(len(p)+63)//64):
        v=block[:,None,:]-a[None,:,:]
        t=np.clip((v*d).sum(axis=2)/dv,0,1)
        worst=max(worst,float(np.linalg.norm(v-t[:,:,None]*d,axis=2).min(axis=1).max()))
    return worst*1e-6*304.8
def audit(top,analytic,rid):
    cur=[r for r in top if r.get("root")==rid];proof=base.one((r for r in cur if r["kind"]=="analytic_topology_proof"),"source proof")
    tags={int(k):v for k,v in proof["face_tags"].items()};parts=base.source_parts(analytic,proof,tags,rid)
    pairs=base.source_edges(cur,proof,tags)
    graphs={i:boundary_graph(x[2]) for i,x in parts.items()}
    stored=collections.defaultdict(set)
    evaluated={}
    for _,a,b in pairs:
        for r in [a,b]:
            fi=r["face_index"];p=parts[fi]
            xyz=base.evaluate(p[0],p[1],base.sample_uv(r)); k=keys(xyz)
            evaluated[(fi,r["edge_index"])]=k;stored[fi].update(k)
    res=collections.Counter(); worst=0.; best=[]
    for eid,a,b in pairs:
        fa,fb=a["face_index"],b["face_index"]
        ka,kb=evaluated[(fa,eid)],evaluated[(fb,eid)]
        for j in range(len(ka)-1):
            res["source_intervals"]+=1
            if (ka[j],ka[j+1])!=(kb[j],kb[j+1]):res["quantized_side_endpoints_differ"]+=1;continue
            x,y=ka[j:j+2]
            ca,ra=chain(graphs[fa],x,y,stored[fa]-{x,y})
            cb,rb=chain(graphs[fb],x,y,stored[fb]-{x,y})
            if ca is None or cb is None:res["unqualified_interval"]+=1;res[f"unqualified:{ra}|{rb}"]+=1;continue
            res["both_unique_boundary_chains"]+=1
            if ca==cb:res["exact_same_quantized_chain"]+=1
            else:
                res["different_quantized_chain"]+=1
                if len(ca)!=len(cb):res["different_station_counts"]+=1
                dist=max(pt_polyline(ca,cb),pt_polyline(cb,ca));worst=max(worst,dist)
                best.append((dist,eid,tags[fa],tags[fb],j,len(ca),len(cb)))
    return dict(root=rid,counts=dict(res),max_sampled_chain_discrepancy_mm=worst,top_differences=sorted(best,reverse=True)[:8])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rvt",type=pathlib.Path)
    p.add_argument("native_topology",type=pathlib.Path)
    p.add_argument("analytic",type=pathlib.Path)
    args=p.parse_args()
    base.need(base.sha(args.rvt)==base.RVT_SHA,"wrong public source RVT")
    top=base.rows(args.native_topology); analytic=base.rows(args.analytic)
    # Revalidate every root, analytic owner, raw edge proof and local primitive
    # before evaluating chain diagnostics. Never infer identity by proximity.
    base.measure(top,analytic)
    result={"input_rvt_sha256":base.RVT_SHA,"native_topology_sha256":base.sha(args.native_topology),
            "analytic_sha256":base.sha(args.analytic),
            "scope":"two occurrences of one family; exact raw source-edge identities; quantized mesh boundary diagnostic only",
            "position_quantization_ft":1e-6,"ifc_or_geometry_modified":False,
            "solid_closure_certified":False,"continuous_surface_bound_certified":False,
            "occurrences":[audit(top,analytic,rid) for rid in base.ROOT_SHA]}
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
if __name__=="__main__":
    main()
