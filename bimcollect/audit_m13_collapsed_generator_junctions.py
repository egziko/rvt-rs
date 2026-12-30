#!/usr/bin/env python3
"""Source-only conformance trial for straight collapsed generator T-junctions.

No IFC writes, no Qto, no default admission. Reuse each adjacent ordinary
noncollapsed RuledSurf mesh's existing collinear vertices (not interpolation
or native edge inference). Split only a verified collapsed one-span strip's
boundary triangle and prove area/geometry and orientation preservation.
Output is aggregate-only; no root/model/source identifiers or coordinates.
"""
import argparse, collections, json
import numpy as np
from audit_m13_collapsed_profiles import strip_coverage
MM=304.8
EPS=1e-8 # ft; both collinearity and node chain continuity

def q(p):return tuple(np.rint(p*1e6).astype(np.int64))

def edges(tris):
    out=collections.defaultdict(list)
    for i,t in enumerate(tris):
        for j in range(3):
            a,b=t[j],t[(j+1)%3]
            qa,qb=q(a),q(b)
            out[tuple(sorted((qa,qb)))].append((i,j,1 if qa<qb else -1))
    return out

def topology(tris):
    edge=edges(tris)
    bad=sum(len(w)!=2 or sum(x[2] for x in w)!=0 for w in edge.values())
    facets=collections.Counter(tuple(sorted(q(p) for p in t)) for t in tris)
    area2=np.linalg.norm(np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0]),axis=1)
    return {"triangles":len(tris),"bad_edges":bad,"duplicates":sum(n-1 for n in facets.values()),"degenerates":int((area2<=1e-12).sum()),"area_sqft":float(area2.sum()/2)}

def conform(tris,collapsed,noncollapsed):
    # Require a complete oppositely oriented short-edge chain on the same
    # straight segment; no noncollinear, partial, overlapping or branching
    # chain, no movement of source geometry, no other carrier.
    es=edges(tris); lone=[w[0] for w in es.values() if len(w)==1]
    long=[(i,j) for i,j,_ in lone if collapsed[i]]
    short=[(i,j) for i,j,_ in lone if noncollapsed[i]]
    replacements={}; used=set();stats=[]
    for i,j in long:
        if i in replacements: continue # no multi-edge triangle mutation
        t=tris[i];a,b,c=t[j],t[(j+1)%3],t[(j+2)%3]
        line=b-a;d=np.dot(line,line)
        if d<=1e-16: continue
        spans=[]
        for k,l in short:
            if (k,l) in used:continue
            s,e=tris[k,l],tris[k,(l+1)%3]
            p=np.stack([s,e]);u=(p-a)@line/d
            off=np.linalg.norm(p-a-u[:,None]*line,axis=1)
            if off.max()>EPS or u.min()<-EPS or u.max()>1+EPS: continue
            # Existing neighbor winding must be opposite to the long edge.
            if u[0]<=u[1]+EPS: continue
            spans.append((float(u[1]),float(u[0]),e,s,k,l,float(off.max())))
        if len(spans)<2:continue
        spans.sort(key=lambda x:x[0])
        if abs(spans[0][0])>EPS or abs(spans[-1][1]-1)>EPS:continue
        if np.linalg.norm(spans[0][2]-a)>EPS or np.linalg.norm(spans[-1][3]-b)>EPS:continue
        if any(abs(x[1]-y[0])>EPS or np.linalg.norm(x[3]-y[2])>EPS for x,y in zip(spans,spans[1:])):continue
        # Same original endpoints; each interior vertex is an exact existing
        # neighboring vertex, so no additional sampled native geometry.
        points=[a]+[x[3] for x in spans[:-1]]+[b]
        pieces=np.array([[p,q_,c] for p,q_ in zip(points,points[1:])])
        original=np.cross(b-a,c-a)
        normals=np.cross(pieces[:,1]-pieces[:,0],pieces[:,2]-pieces[:,0])
        if (normals@original<=0.).any() or (np.linalg.norm(normals,axis=1)<=1e-12).any():continue
        orig_area=np.linalg.norm(original)/2;new_area=np.linalg.norm(normals,axis=1).sum()/2
        if abs(orig_area-new_area)>1e-11:continue
        replacements[i]=pieces
        used.update((s[4],s[5]) for s in spans)
        stats.append({"subsegments":len(spans),"max_perp_mm":max(s[6] for s in spans)*MM,
            "relative_area_error":abs(orig_area-new_area)/orig_area})
    result=np.concatenate([replacements[i] if i in replacements else t[None,:,:] for i,t in enumerate(tris)])
    return result,stats

def run(path):
    rows=[json.loads(l) for l in open(path)]
    roots=collections.defaultdict(list)
    for r in rows:
        if "root" in r:roots[r["root"]].append(r)
    stats=[];before=[];after=[];whole_before=[];whole_after=[];refused=0
    for rs in roots.values():
        carriers=collections.defaultdict(list);face_kind={};verified={}
        placed={}
        for r in rs:
            if r["kind"]=="carrier":placed.setdefault((r["source_owner"],r["object_index"]),[]).append(r)
            elif r["kind"]=="analytic_face":face_kind[(r["source_owner"],r["carrier_index"],r["face_tag"])]=r["surface_class"]
            elif r["kind"]=="ordinary_mesh":carriers[(r["source_owner"],r["carrier_index"])].append(r)
            elif r["kind"]=="collapsed_profile":verified[(r["source_owner"],r["carrier_index"],r["face_tag"])]=r["report"]
        all_original=[];all_repaired=[]
        for k,parts in carriers.items():
            cs=placed.get(k,[])
            eligible=len(cs)==1 and cs[0]["owner_status"]=="complete_bounded_graph" and not cs[0]["hidden"] and not cs[0]["filtered"]
            matrix=np.asarray(cs[0]["world_transform"]) if eligible else None
            eligible=eligible and np.allclose(matrix[:3,:3].T@matrix[:3,:3],np.eye(3),atol=1e-9,rtol=0)
            tri=[];collapsed=[];noncollapsed=[]
            for p in parts:
                fk=k+(p["face_tag"],)
                vs=np.asarray(p["vertices"],dtype=float);ts=np.asarray(p["triangles"],dtype=int)
                data=vs[ts]
                report=verified.get(fk)
                qualified=eligible and report is not None and strip_coverage(report,p,matrix)["verified"]
                # A reported collapsed face which failed validation may not be
                # relabelled an ordinary noncollapsed neighbor.
                other=eligible and fk not in verified and face_kind.get(fk)=="RuledSurf"
                tri.extend(data);collapsed.extend([qualified]*len(data));noncollapsed.extend([other]*len(data))
            tri=np.asarray(tri)
            repaired,changes=conform(tri,collapsed,noncollapsed) if eligible else (tri,[])
            all_original.extend(tri);all_repaired.extend(repaired)
            if changes:
                orig,new=topology(tri),topology(repaired)
                if new["bad_edges"]>=orig["bad_edges"] or new["duplicates"]>orig["duplicates"] or new["degenerates"]>orig["degenerates"]:
                    refused+=1;all_repaired[-len(repaired):]=list(tri);continue
                before.append(orig);after.append(new);stats.extend(changes)
        whole_before.append(topology(np.asarray(all_original)));whole_after.append(topology(np.asarray(all_repaired)))
    summed=lambda rr,k:sum(r[k] for r in rr)
    print(json.dumps({"roots":len(roots),"changed_carriers":len(before),"refused_carriers":refused,
      "conformed_generator_edges":len(stats),"subsegments_per_edge_histogram":dict(collections.Counter(s["subsegments"] for s in stats)),
      "max_collinearity_error_mm":max((s["max_perp_mm"] for s in stats),default=None),
      "max_split_relative_area_error":max((s["relative_area_error"] for s in stats),default=None),
      "changed_carrier_bad_edges_before":summed(before,"bad_edges"),"changed_carrier_bad_edges_after":summed(after,"bad_edges"),
      "changed_carrier_triangles_before":summed(before,"triangles"),"changed_carrier_triangles_after":summed(after,"triangles"),
      "complete_body_bad_edges_before":summed(whole_before,"bad_edges"),"complete_body_bad_edges_after":summed(whole_after,"bad_edges"),
      "complete_body_duplicates_before":summed(whole_before,"duplicates"),"complete_body_duplicates_after":summed(whole_after,"duplicates"),
      "complete_body_degenerates_before":summed(whole_before,"degenerates"),"complete_body_degenerates_after":summed(whole_after,"degenerates"),
      "complete_body_closed_after":sum(r["bad_edges"]==r["duplicates"]==r["degenerates"]==0 for r in whole_after)}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("probe");run(p.parse_args().probe)
