#!/usr/bin/env python3
"""Read-only decimal precision sensitivity of *witnessed suspect* RVT-RS face sets.

No IFC is rewritten. Complement audit_m15_degenerate.py for complete sparse
witness coverage. Finer quantization is a simulation, not a writer patch;
mapping identity, topology and native Revit fidelity are not certified.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
from audit_m15_degenerate import (
    FACE, POINT, NUMBER, INDEX, triples, micrometers, witness_records,
    cross_is_zero, demand, bad_type,
)

PRECISIONS = (6, 9, 12)
ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
COUNT_KEYS = (
    "zero_faces", "collapsed_edge_occurrences", "boundary_edges",
    "nonmanifold_edges", "same_winding_edges", "unique_position_edges",
    "unique_positions", "baseline_position_groups_split",
    "fine_position_groups_merging_baseline_positions", "added_position_groups",
    "baseline_zero_recovered", "baseline_zero_still_zero", "baseline_nonzero_now_zero",
)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def quantize(points, places):
    # Same binary64 ft→m multiplication as the pinned writer, then decimal
    # round-to-nearest-even formatting. Integer grid exact after formatting.
    return tuple(tuple(int(format(v * 0.3048, f".{places}f").replace(".", ""))
                       for v in p) for p in points)


def topology(coords, faces):
    edges, signed = defaultdict(int), defaultdict(int)
    collapsed = 0
    zero_flags = []
    for i,j,k in faces:
        a,b,c = coords[i-1], coords[j-1], coords[k-1]
        zero_flags.append(cross_is_zero(a,b,c))
        for u,v in ((a,b), (b,c), (c,a)):
            if u == v:
                collapsed += 1
                continue
            key = (u,v) if u < v else (v,u)
            edges[key] += 1
            signed[key] += 1 if u < v else -1
    counts = Counter(bad_type(n, signed[edge]) for edge,n in edges.items())
    return zero_flags, dict(
        zero_faces=sum(zero_flags), collapsed_edge_occurrences=collapsed,
        boundary_edges=counts["boundary"], nonmanifold_edges=counts["nonmanifold"],
        same_winding_edges=counts["same_winding"], unique_position_edges=len(edges),
    )


def sensitivity(points, faces):
    demand(points and faces, "empty witnessed face set")
    demand(all(len(t)==3 and all(type(i) is int and 1<=i<=len(points) for i in t)
               for t in faces), "out-of-range triangle index")
    grids = {p:quantize(points,p) for p in PRECISIONS}
    baseline = grids[6]
    rows = {}
    baseline_flags, baseline_counts = topology(baseline,faces)
    demand(any(baseline_flags), "witness for nondegenerate set")
    for p, grid in grids.items():
        flags, counts = (baseline_flags,baseline_counts) if p==6 else topology(grid,faces)
        refinements, coarse_by_fine = defaultdict(set), defaultdict(set)
        for coarse,fine in zip(baseline,grid):
            refinements[coarse].add(fine)
            coarse_by_fine[fine].add(coarse)
        counts = dict(counts)
        counts.update(
            unique_positions=len(coarse_by_fine),
            baseline_position_groups_split=sum(len(s)>1 for s in refinements.values()),
            fine_position_groups_merging_baseline_positions=sum(len(s)>1 for s in coarse_by_fine.values()),
            added_position_groups=sum(len(s)-1 for s in refinements.values()),
            baseline_zero_recovered=sum(a and not b for a,b in zip(baseline_flags,flags)),
            baseline_zero_still_zero=sum(a and b for a,b in zip(baseline_flags,flags)),
            baseline_nonzero_now_zero=sum(not a and b for a,b in zip(baseline_flags,flags)),
        )
        rows[str(p)] = counts
    return rows


def matched_sets(ifc,witness):
    records = iter(witness_records(witness))
    pending = next(records,None)
    last = b""
    seen = set()
    with ifc.open("rb") as f:
        for line in f:
            if pending is None:
                return
            if line.startswith(b"#") and b"=IFCTRIANGULATEDFACESET(" in line:
                mesh = FACE.fullmatch(line)
                demand(mesh is not None, "unsupported face set encoding")
                fid,lid = int(mesh.group(1)),int(mesh.group(2))
                if fid==pending[0]:
                    demand(fid not in seen, "duplicate matching face-set ID")
                    seen.add(fid)
                    coords = POINT.fullmatch(last)
                    demand(coords and int(coords.group(1))==lid and fid==lid+1,
                           "point-list identity mismatch")
                    exact = triples(coords.group(2),NUMBER,micrometers)
                    faces = triples(mesh.group(4),INDEX,int)
                    demand(pending[:2]==(fid,lid) and pending[3]==faces,
                           "witness face sequence mismatch")
                    demand(quantize(pending[2],6)==exact, "witness coordinates mismatch")
                    yield pending[2],faces
                    pending=next(records,None)
            last=line
    demand(pending is None, "unmatched or duplicate witness record")


def audit(baseline_dir,witness_dir):
    hashes={}
    for name in ARTIFACTS:
        hashes[name]=digest(baseline_dir/name)
        demand(hashes[name]==digest(witness_dir/name), "instrumented artifact mismatch: "+name)
    out = {str(p):Counter(dict.fromkeys(COUNT_KEYS,0)) for p in PRECISIONS}
    face_sets=triangles=vertices=0
    for points, faces in matched_sets(witness_dir/"model.ifc",witness_dir/"witness.log"):
        face_sets+=1
        triangles+=len(faces)
        vertices+=len(points)
        for p,counts in sensitivity(points,faces).items():
            out[p].update(counts)
    return dict(
        baseline_artifacts_sha256=hashes, matched_face_sets=face_sets,
        witnessed_triangles=triangles, witnessed_point_rows=vertices,
        by_decimal_metres={p:dict(sorted(c.items())) for p,c in out.items()},
    )


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dir",type=Path)
    p.add_argument("witness_dir",type=Path)
    args=p.parse_args()
    print(json.dumps(audit(args.baseline_dir,args.witness_dir),indent=2,sort_keys=True))


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError) as e:
        sys.exit(f"M15 precision audit refused: {e}")
