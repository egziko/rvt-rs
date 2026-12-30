#!/usr/bin/env python3
"""Audit-only source provenance gate on M16 local precision transactions.

No raw candidate points, ordinals, model IDs or IFC edits are emitted.
M16S ranges cover only suspect primitives; absence of exact neighbor bits
is a fail-closed provenance result, not inference of missing source geometry.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

import audit_m16_native_source as trace
from audit_m15_degenerate import demand, inverse_gate
from audit_m16_local_precision import (
    ARTIFACTS,digest,matched_sets_with_id,experiment,quantize,cross,
)

COUNT_KEYS=(
    "candidate_sets","candidate_transactions","geometric_recovered_faces",
    "unique_direct_recovered_faces","exact_body_trace_recovered_faces",
    "geometry_plane_seed_recovered_faces","constant_normals_seed_recovered_faces",
    "same_primitive_recovered_faces","explicit_material_run_recovered_faces",
    "all_touched_intrinsic_bits_recovered_faces","strict_source_gate_recovered_faces",
    "touched_face_occurrences","touched_face_occurrences_with_intrinsic_bits",
)

def transaction_proof(body, faces, plan):
    """Report strict evidence for all touched triangles and moved raw rows."""
    covering=[r for r in body["rows"]
              if r["triangle_start"]<=plan["seed"]<r["triangle_start"]+r["triangle_count"]]
    demand(len(covering)==1,"source seed missing or ambiguous")
    row=covering[0]
    triangles=range(row["triangle_start"],row["triangle_start"]+row["triangle_count"])
    vertices=range(row["vertex_start"],row["vertex_start"]+row["vertex_count"])
    same=(all(k in triangles and all(i-1 in vertices for i in faces[k])
              for k in plan["touched"]) and all(i in vertices for i in plan["point_rows"]))
    suspects={s["triangle"]:s for s in row["suspects"]}
    plane=(row["object_class"]=="Geometry" and row["source_class"]=="Plane"
           and row["source_object"] is not None and row["face_object"] is not None)
    normal=row["constant_world_normals"] is True
    material=(body["part_runs_present"] is True and row["material_id"] is not None
              and row["part_run"] is not None
              and row["part_run"].get("material_index") is not None)
    intrinsic=sum(k in suspects and suspects[k]["intrinsic"] is not None
                  and suspects[k]["normals"] is not None for k in plan["touched"])
    full_intrinsic=intrinsic==len(plan["touched"])
    # Necessary, not sufficient: actual cross-set seam, native plane,
    # repeated-map and IFC interpretation gates still not established.
    strict=(same and plane and normal and material and full_intrinsic
            and body["split_regions"] is False)
    return dict(same_primitive=same,plane=plane,normal=normal,
                material=material,intrinsic=intrinsic,full_intrinsic=full_intrinsic,
                strict=strict)

def audit(baseline_dir,witness_dir):
    hashes={name:digest(baseline_dir/name) for name in ARTIFACTS}
    demand(all(digest(witness_dir/name)==sha for name,sha in hashes.items()),
           "instrumented artifact mismatch")
    ifc=witness_dir/"model.ifc";log=witness_dir/"witness.log"
    totals=Counter(dict.fromkeys(COUNT_KEYS,0))
    by_class=Counter();refused=Counter();candidates={}
    for ident,closure,points,faces in matched_sets_with_id(ifc,log):
        stats,plans=experiment(points,faces,return_plan=True)
        if not plans:
            continue
        demand(sum(len(p["recovered"]) for p in plans)==stats["baseline_zero_recovered"],
               "transaction recovery accounting mismatch")
        # Reproduce the source auditor's complete emitted mesh and exact
        # suspect-ledger hash; never match by ordinal/length alone.
        h=hashlib.sha256();count=0
        grid=quantize(points,6)
        for j,face in enumerate(faces):
            if not any(cross(*(grid[i-1] for i in face))):
                trace.update_suspect(h,j,face,[points[i-1] for i in face])
                count+=1
        expect={"mesh_sha256":trace.mesh_sha(points,faces),
                "vertex_count":len(points),"triangle_count":len(faces),
                "zero_count":count,"zero_sha256":h.hexdigest()}
        candidates[ident]=(closure,faces,plans,stats,expect)
        totals["candidate_sets"]+=1
        totals["candidate_transactions"]+=len(plans)
        totals["geometric_recovered_faces"]+=stats["baseline_zero_recovered"]
    if not candidates:
        return {"artifact_sha256":hashes,"counts":dict(totals),
                "by_ifc_class":{},"refused_recovered_faces_by_reason":{},
                "ifc_modified":False}
    kept,_=inverse_gate(ifc,{i:s["baseline_zero_recovered"]
                             for i,(c,_,_,s,_) in candidates.items() if c==b"$"},
                        hashes["model.ifc"])
    emitters,_,failed=trace.writer_links(log)
    links={}
    with ifc.open("rb") as f:
        for line in f:
            rep=trace.BODY.fullmatch(line)
            if rep:
                rid,fid=map(int,rep.groups())
                if fid in candidates and rid in emitters:
                    demand(fid not in links,"duplicate actual emitter")
                    links[fid]=emitters[rid]
    owners=[owner for owner,_ in links.values()]
    demand(len(owners)==len(set(owners)),"ambiguous candidate owner")
    bodies=defaultdict(list)
    with log.open("rb") as f:
        for line in f:
            if line.startswith(b"M16S\t"):
                b=json.loads(line.split(b"\t",1)[1])
                if b["entity_index"] in owners:
                    bodies[b["entity_index"]].append(b)
    for fid,(closure,faces,plans,stats,expect) in candidates.items():
        owner,role=links.get(fid,(None,None))
        unique=(fid in kept and role=="direct")
        if unique:
            totals["unique_direct_recovered_faces"]+=stats["baseline_zero_recovered"]
        body=None
        if owner not in failed and len(bodies[owner])==1:
            b=bodies[owner][0]
            if all(b.get(k)==expect[k] for k in ("mesh_sha256","triangle_count","vertex_count")):
                trace.audit_body(b,expect)
                body=b
        for plan in plans:
            n=len(plan["recovered"])
            totals["touched_face_occurrences"]+=len(plan["touched"])
            if not unique:
                refused["not_unique_direct"]+=n
            if body is None:
                refused["missing_exact_source_body"]+=n
                continue
            totals["exact_body_trace_recovered_faces"]+=n
            by_class[body["ifc_type"]]+=n
            proof=transaction_proof(body,faces,plan)
            for prop,key in (
                ("plane","geometry_plane_seed_recovered_faces"),
                ("normal","constant_normals_seed_recovered_faces"),
                ("same_primitive","same_primitive_recovered_faces"),
                ("material","explicit_material_run_recovered_faces"),
                ("full_intrinsic","all_touched_intrinsic_bits_recovered_faces"),
            ):
                if proof[prop]:
                    totals[key]+=n
                else:
                    refused["missing_"+prop]+=n
            totals["touched_face_occurrences_with_intrinsic_bits"]+=proof["intrinsic"]
            if proof["strict"] and unique:
                totals["strict_source_gate_recovered_faces"]+=n
            if body["split_regions"]:
                refused["split_regions"]+=n
    return {"artifact_sha256":hashes,"counts":dict(sorted(totals.items())),
            "by_ifc_class":dict(sorted(by_class.items())),
            "refused_recovered_faces_by_reason":dict(sorted(refused.items())),
            "ifc_modified":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dir",type=Path);p.add_argument("witness_dir",type=Path)
    args=p.parse_args()
    print(json.dumps(audit(args.baseline_dir,args.witness_dir),indent=2,sort_keys=True))

if __name__=="__main__":
    try: main()
    except (ValueError,OSError) as e: sys.exit(f"M16 source provenance audit refused: {e}")
