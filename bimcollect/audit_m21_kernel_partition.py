#!/usr/bin/env python3
"""Read-only, exact public Office M20/M21 kernel winding partition reproduction.

This does not create a conversion or fix source triangles. It independently
partitions existing serialized positions/indices in memory, verifies every
source-oriented facet, and rereads the same Body product with IfcOpenShell.
Use only pinned public M20/M21 selected source review artifacts.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import numpy as np

import audit_m20_native_review as native
import audit_m19_complete_body as gate
from audit_m18_hermite_reference import PINS

TARGET = 2318627
require = gate.require

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def recreate(args):
    ref = gate.ref
    ref.wc.setup(args.repo)
    ref.wc.MAX_TRIANGLES = gate.MAX_TRIANGLES
    gate.enable_bvh(args.bvh)
    pin = PINS["office"]
    h,s,c = gate.scope_rows(gate.read(args.scope),pin)
    rows = native.normalize_scene(gate.read(args.source),h,s,c)
    native.exact_retained(rows,gate.read(args.native_control),h,s,c)
    groups,witness = gate.source_rows(rows,h,s,c)
    source = next(r for r in gate.read(args.source) if r.get("root")==TARGET)
    primitives = source["meshes"]["primitives"]

    model = ref.wc.ifc.open(str(args.candidate))
    frame = ref.site_frame(model)
    tags = {e.GlobalId:int(e.Tag) for e in model.by_type("IfcSanitaryTerminal")
            if str(e.Tag).isdigit() and int(e.Tag) in pin["targets"]}
    p = ref.product(model,TARGET,next(k for k,v in tags.items() if v==TARGET))
    direct, facts = native.candidate_body(model,p,frame,tags,witness,groups[TARGET])
    require(not facts["mapped"] and facts["body_leaf_count"]==1,
            "diagnostic input must be the actual old direct single tessellation")
    joined = np.concatenate(list(groups[TARGET].values()))
    bijection = ref.oriented_subset(direct,joined,ref.wc.WRITER_CORNER_MM)
    require(bijection["left_unmatched"]==bijection["right_unmatched"]==0,
            "actual old direct source mismatch")
    k,_,_ = ref.mesh(model,p,frame)
    baseline = native.kernel_native_diagnostic(k,direct)

    body = next(r for r in p.Representation.Representations if r.RepresentationIdentifier=="Body")
    old = body.Items[0]
    v=np.asarray(old.Coordinates.CoordList,dtype=float)
    t=np.asarray(old.CoordIndex)-1
    voffs=np.cumsum([0]+[len(q["vertices"]) for q in primitives])
    toffs=np.cumsum([0]+[len(q["triangles"]) for q in primitives])
    st=np.concatenate([np.asarray(q["triangles"])+n for q,n in zip(primitives,voffs)])
    require(np.array_equal(t,st) and len(v)==voffs[-1] and len(t)==toffs[-1],
            "actual native and serialized primitive order/index census mismatch")
    key=lambda p:(p["source_owner_id"],p["object_index"])
    carrier_groups=[list(g) for _,g in itertools.groupby(range(len(primitives)),key=lambda i:key(primitives[i]))]
    require(len(carrier_groups)==len(groups[TARGET]) and
            len({key(primitives[g[0]]) for g in carrier_groups})==len(carrier_groups),
            "ambiguous carrier grouping")
    face_groups=[[i] for i in range(len(primitives))]
    mat=ref.wc.placement.get_local_placement(p.ObjectPlacement)
    results={}

    for name,partition in (("native_carriers",carrier_groups),("native_faces",face_groups)):
        if name=="native_faces" and not args.include_faces:continue
        actual=[];items=[]
        for part in partition:
            vs=[];ts=[];offset=0
            for i in part:
                vi=v[voffs[i]:voffs[i+1]]
                ti=t[toffs[i]:toffs[i+1]]-voffs[i]
                require(ti.min()>=0 and ti.max()<len(vi),"partition index outside saved face")
                vs.extend(vi);ts.extend(ti+offset);offset+=len(vi)
            sv=np.asarray(vs);st=np.asarray(ts)
            world=(sv[st]@mat[:3,:3].T+mat[:3,3])*frame[1]
            require(np.linalg.det(mat[:3,:3])>0,"unexpected direct mirror")
            actual.append(ref.wc.checked_triangles(frame[2](world.reshape(-1,3)).reshape(-1,3,3)))
            points=model.createIfcCartesianPointList3D(sv.tolist())
            items.append(model.createIfcTriangulatedFaceSet(points,None,None,(st+1).tolist(),None))
        d=np.concatenate(actual)
        require(np.array_equal(d,direct),"partition changed serialized source triangle positions/order")
        body.Items=tuple(items)
        try:
            k,_,item_ids=ref.mesh(model,p,frame)
            require(len(item_ids)==len(items),"incomplete partition kernel item census")
            r=native.kernel_native_diagnostic(k,d)
            r["leaf_count"]=len(items)
            r["unchanged_serialized_oriented_position_triples"]=True
            results[name]=r
        finally:
            body.Items=(old,)
            for item in items:
                points=item.Coordinates
                model.remove(item)
                model.remove(points)
    return {"scope":"pinned public Nordic Office selected root","root":TARGET,
            "source_probe_sha256":digest(args.source),"old_candidate_ifc_sha256":digest(args.candidate),
            "source_triangle_bijection":bijection,"baseline":baseline,
            "partition_replays":results,"in_memory_only":True,"ifc_written":False,
            "production_claim":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    for k in ("source","scope","native-control","candidate","bvh"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--include-faces",action="store_true")
    print(json.dumps(recreate(p.parse_args()),sort_keys=True,indent=2,allow_nan=False))
