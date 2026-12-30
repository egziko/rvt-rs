#!/usr/bin/env python3
"""Compare actual Rust M19 pole mesh to independently regenerated exact-rational M18 proof.

Raw coordinates stay local. Output only counts, errors and refusals. Both pinned models required.
"""
import argparse,json,pathlib,collections,itertools
import numpy as np
from scipy.spatial import cKDTree
from audit_m18_hermite_pole import trial
from audit_m18_hermite_raw import need

PINS={"747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":(8,5),
      "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":(7,2)}

def check(reference,actual):
    xyz,tri,normals=reference
    got=np.asarray(actual["vertices"],dtype=float);gt=np.asarray(actual["triangles"]);gn=np.asarray(actual["normals"],dtype=float)
    need(got.ndim==2 and got.shape[1]==3 and gn.shape==got.shape and np.isfinite(got).all() and np.isfinite(gn).all(),"invalid output vertices/normals")
    need(gt.dtype.kind in "iu" and gt.shape==tri.shape and gt.shape==(719,3) and gt.min()>=0 and gt.max()<len(got),"invalid output triangle census")
    a=xyz[tri];b=got[gt]
    ac=a.mean(axis=1);bc=b.mean(axis=1)
    tree=cKDTree(bc)
    candidates=tree.query_ball_point(ac,1e-8)
    used=set();max_position=0.;max_normal=0.
    for i,ids in enumerate(candidates):
        matches=[]
        for j in ids:
            for order in ((0,1,2),(1,2,0),(2,0,1)):
                c=b[j,np.asarray(order)]
                d=float(np.linalg.norm(a[i]-c,axis=1).max())
                if d <=1e-8:
                    dn=float(np.linalg.norm(normals[tri[i]]-gn[gt[j,np.asarray(order)]],axis=1).max())
                    matches.append((j,d,dn))
        need(len(matches)==1,"not exactly one physically oriented source triangle")
        j,d,dn=matches[0]
        need(j not in used and dn<=1e-6,"face normal mismatch or duplicate physical triangle")
        used.add(j);max_position=max(max_position,d);max_normal=max(max_normal,dn)
    need(len(used)==len(gt),"uncovered actual source triangle")
    return dict(triangles=len(gt),max_position_mm=max_position*304.8,max_normal_delta=max_normal)

def run(path):
    rows=[json.loads(l) for l in path.open() if l.strip()]
    h=rows[0];need(h["kind"]=="header" and h["file_sha"] in PINS and rows[-1]["kind"]=="pointer_census","not complete pinned source")
    n,k=PINS[h["file_sha"]];need(len(h["roots"])==n,"incomplete exact root scope")
    raw=[r for r in rows if r.get("kind")=="raw_face" and r["class"]=="HermiteSurf" and r["carrier"]==384 and r["face"]==653 and r["tag"]==14]
    act=[r for r in rows if r.get("kind")=="m19_pole_mesh"]
    need(len(raw)==len(act)==k,"pole face census mismatch")
    amap={(r["owner"],r["carrier"],r["face"]):r for r in act};need(len(amap)==k,"duplicate pole output")
    stats=[];cover=collections.Counter()
    all_faces={(r["owner"],r["face"]):r for r in rows if r["kind"]=="raw_face"}
    paired=[];interfaces=0
    expected={715:(5,"RuledSurf",5),695:(0,"HermiteSurf",10),731:(11,"RuledSurf",6)}
    for r in raw:
        a=amap[(r["owner"],r["carrier"],r["face"])]
        occ=[x for x in rows if x["kind"]=="carrier" and x["owner"]==r["owner"] and x["carrier"]==r["carrier"]]
        need(len(occ)>0 and all(not o["hidden"] and not o["filtered"] and np.isfinite(o["transform"]).all() for o in occ),"invalid native selected pole scope")
        for o in occ:cover[o["root"]]+=1
        need({e["edge"] for e in r["loops"][0]["edges"]}==set(expected),"pole native interface census changed")
        for e in r["loops"][0]["edges"]:
            pair=e["faces"]
            need(len(pair)==2 and pair.count(r["face"])==1,"pole native side ambiguity")
            other=next(f for f in pair if f!=r["face"])
            adjacent=all_faces[(r["owner"],other)]
            tag,klass,count=expected[e["edge"]]
            need(adjacent["tag"]==tag and adjacent["class"]==klass,"unexpected pole neighbor")
            edges=[x for lp in adjacent["loops"] for x in lp["edges"] if x["edge"]==e["edge"]]
            need(len(edges)==1 and edges[0]["faces"]==pair,"nonreciprocal pole edge")
            apts=np.asarray([x["point"] for x in e["rust_samples"]],dtype=float)
            bpts=np.asarray([x["point"] for x in edges[0]["rust_samples"]],dtype=float)
            need(apts.shape==bpts.shape==(count,3) and np.isfinite(apts).all() and np.isfinite(bpts).all(),"pole shared source evaluation incomplete")
            gaps=np.linalg.norm(apts-bpts,axis=1)*304.8
            # Scope uses measured saved-station correspondence only; no shared
            # continuous-curve or watertightness assertion.
            need(gaps.max()<0.04,"pole shared station outside measured source mismatch")
            paired.extend(gaps.tolist());interfaces+=1
        proof,xyz,tri,normals=trial(r,occ)
        flags=r.get("face_flags")
        need(type(flags) is int and flags in (4,6),"missing/unmeasured native face orientation flags")
        if flags&2:
            tri=tri[:,[0,2,1]]
            normals=-normals
        stats.append(check((xyz,tri,normals),a))
    need(set(cover)==set(h["roots"]) and all(v==1 for v in cover.values()),"root coverage mismatch")
    return dict(source_sha=h["file_sha"],owner_faces=k,placed_roots=n,triangles=sum(s["triangles"] for s in stats),
        maximum_oriented_triangle_corner_difference_mm=max(s["max_position_mm"] for s in stats),
        maximum_corner_normal_difference=max(s["max_normal_delta"] for s in stats),
        adjacent_native_face_reciprocal_edges=interfaces,paired_native_edge_stations=len(paired),
        maximum_paired_source_surface_stations_difference_mm=max(paired))

def main():
    p=argparse.ArgumentParser();p.add_argument("raw",type=pathlib.Path,nargs=2);a=p.parse_args()
    out=[run(x) for x in a.raw];need({x["source_sha"] for x in out}==set(PINS),"missing pinned model")
    print(json.dumps(dict(models=out,complete_ifc_bodies_validated=False,source_face_only=True,
        exact_reference_arithmetic="independently regenerated M18 rational-domain source mesh; numeric corner comparison, not full source boundary stitching"),
        indent=2,sort_keys=True))
if __name__=="__main__":main()

