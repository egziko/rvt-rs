#!/usr/bin/env python3
"""M18 one-way public native reference score for independently proven pole faces.

This is deliberately NOT a reverse full-body score: a single partial source
face cannot account for other Body leaves. Source mesh is regenerated from raw
proof and explicitly placed by actual selected carrier transform (no fitting).
"""
import argparse
from pathlib import Path
import json
import gc
import numpy as np
import audit_m18_hermite_reference as a
import audit_m18_hermite_pole as pole

def run(args):
    a.wc.setup(args.repo);a.wc.MAX_TRIANGLES=50_000
    key=args.model;pin=a.PINS[key]
    a.require(a.digest(args.rvt)==pin["rvt"] and a.digest(args.reference)==pin["reference"]
              and a.digest(args.prior_baseline/"model.ifc")==pin["prior"],"public fixture pin mismatch")
    raw=[json.loads(line) for line in args.raw.open()]
    a.require(raw[0]["kind"]=="header" and raw[0]["file_sha"]==pin["rvt"]
              and set(raw[0]["roots"])==pin["targets"] and raw[-1]["kind"]=="pointer_census",
              "incomplete exact raw source proof")
    bm=a.wc.ifc.open(str(args.prior_baseline/"model.ifc"));targets,_=a.scope(bm,pin)
    del bm;gc.collect()
    model=a.wc.ifc.open(str(args.reference));fr=a.site_frame(model)
    out=[];owners=set()
    faces=[r for r in raw if r.get("kind")=="raw_face" and r.get("class")=="HermiteSurf"
           and r.get("carrier")==384 and r.get("face")==653 and r.get("tag")==14]
    a.require(len(faces)==(5 if key=="office" else 2),"pinned pole face owner scope mismatch")
    for face in faces:
        owner=face["owner"]
        a.require(owner not in owners,"duplicate source owner")
        owners.add(owner)
        occ=[r for r in raw if r.get("kind")=="carrier" and r["carrier"]==384 and r["owner"]==owner]
        a.require(occ and all(not r["filtered"] and not r["hidden"] and r["root"] in targets for r in occ),
                  "wrong selected carrier occurrences")
        proof,v,idx,normals=pole.trial(face,occ)
        a.require(v.shape==(406,3) and idx.shape==(719,3) and idx.dtype.kind in "iu"
                  and idx.min()>=0 and idx.max()<len(v) and np.isfinite(v).all(),
                  "unexpected source pole mesh")
        # One deterministic exact occurrence per source owner; no claim for
        # all placements or entire family/body, even if one owner is shared.
        r=min(occ,key=lambda x:x["root"]);tag=r["root"]
        m=np.asarray(r["transform"],dtype=float)
        a.require(m.shape==(4,4) and np.isfinite(m).all()
                  and np.allclose(m[:3,:3].T@m[:3,:3],np.eye(3),rtol=0,atol=1e-8),
                  "bad exact selected carrier transform")
        source=v[idx]@m[:3,:3].T+m[:3,3]
        if np.linalg.det(m[:3,:3])<0:source=source[:,[0,2,1]]
        e=a.product(model,tag,targets[tag]);a.require_site_ancestry(e,fr[0])
        rep,leaves=a.wc.body_leaf_items(e);st=a.wc.geom.settings();st.set("use-world-coords",True)
        shape=a.wc.geom.create_shape(st,e,rep)
        vv=np.asarray(shape.geometry.verts,dtype=float).reshape(-1,3)
        f=np.asarray(shape.geometry.faces).reshape(-1,3);ids=np.asarray(shape.geometry.item_ids)
        a.require(f.dtype.kind in "iu" and f.size and f.min()>=0 and f.max()<len(vv) and np.isfinite(vv).all(),
                  "invalid native reference mesh")
        refmesh=a.wc.checked_triangles(fr[2](vv)[f])
        a.require(ids.shape==(len(refmesh),) and ids.dtype.kind in "iu" and set(ids.tolist())==set(leaves),
                  "incomplete native reference Body leaf scope")
        main=[i for i in leaves if model.by_id(i).is_a()=="IfcTriangulatedFaceSet"]
        a.require(len(main)==1,"ambiguous native triangulated leaf")
        pts=a.wc.m11.samples(source)
        out.append({"source_face_samples":len(pts),
                    "source_to_native_reference_whole_max_sampled_mm":a.wc.surface_distance(pts,refmesh)*304.8,
                    "source_to_native_reference_main_triangulated_leaf_max_sampled_mm":
                        a.wc.surface_distance(pts,refmesh[ids==main[0]])*304.8})
    def span(field):
        x=[r[field] for r in out];return [min(x),max(x)]
    return {"scope":key,"source_rvt_sha256":pin["rvt"],"native_ref_sha256":pin["reference"],
            "exact_distinct_current_owner_face_comparisons":len(out),"one_exact_occurrence_per_owner":True,
            "total_source_face_triangles":719*len(out),
            "source_face_samples_range":span("source_face_samples"),
            "source_to_native_reference_whole_max_sampled_mm_range":span("source_to_native_reference_whole_max_sampled_mm"),
            "source_to_native_reference_main_triangulated_leaf_max_sampled_mm_range":
                span("source_to_native_reference_main_triangulated_leaf_max_sampled_mm"),
            "native_reference_to_source_full_body_score_not_meaningful":True,
            "whole_body_validated":False,"continuous_reference_error_bound_certified":False,
            "fitted_registration":False,"ifc_or_quantities_changed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent)
    p.add_argument("--model",choices=a.PINS,required=True)
    for k in ("rvt","reference","prior-baseline","raw"):
        p.add_argument("--"+k,type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(run(args),indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()

