#!/usr/bin/env python3
"""Read-only exact planar diagonal-flip witness for three-position STEP slivers.

Two triangles can be re-triangulated without moving any vertex if the quadrilateral
is exactly coplanar and convex. This census is deliberately stricter than general
mesh optimization: it requires the same exact support and oriented outer boundary
in pre-writer feet, metric binary64, and six-decimal integer coordinates. It does
not know native face identity, material/normal runs, or mapped ownership, and
therefore never emits a modified mesh or authorizes a converter change.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from audit_m15_degenerate import demand
from audit_m15_precision import ARTIFACTS, digest, matched_sets, quantize


COUNT_KEYS = (
    "witnessed_face_sets", "witnessed_triangles", "serialized_zero_faces",
    "coincident_or_repeated_zero_faces", "three_position_collinear_zero_faces",
    "candidate_edge_attempts", "no_exact_index_neighbor", "ambiguous_index_neighbor",
    "same_index_winding", "not_four_distinct_indices", "second_face_zero",
    "source_feet_not_exact_planar_strict_convex",
    "source_metres_not_exact_planar_strict_convex",
    "serialized_not_exact_planar_weak_convex", "serialized_alternative_zero",
    "exact_boundary_or_area_mismatch", "candidate_pairs_before_alias_gate",
    "old_index_edge_not_pair", "old_position_edge_not_pair",
    "new_index_edge_already_present", "new_position_edge_already_present",
    "old_index_or_position_facet_duplicate", "new_index_or_position_facet_already_present",
    "preliminary_planar_pair_witnesses", "collinear_faces_with_preliminary_witness",
    "faces_admitted_for_edit",
)


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def vec_area(p,q,r):
    """Twice oriented area vector, no float operations on integer grid."""
    return cross(sub(q,p), sub(r,p))


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def integer_dyadic(points):
    """Exact common power-of-two denominator for finitely many binary64s."""
    ratios = [[v.as_integer_ratio() for v in p] for p in points]
    denominator = max(d for p in ratios for _,d in p)
    return tuple(tuple(n*(denominator//d) for n,d in p) for p in ratios)


def geometry_proof(quad, strict):
    """Ordered quad as (a,b,c,d): old (a,b,c),(b,a,d); new (b,c,d),(c,a,d)."""
    a,b,c,d = quad
    if len(set(quad)) != 4:
        return "not_planar_convex"
    old = vec_area(a,b,c), vec_area(b,a,d)
    new = vec_area(b,c,d), vec_area(c,a,d)
    normal = next((n for n in old if any(n)), None)
    if normal is None or (strict and not all(map(any,old))):
        return "not_planar_convex"
    if any(dot(normal,sub(p,a if any(old[0]) else b)) for p in quad):
        return "not_planar_convex"
    ring = (b,c,a,d)
    turns = [dot(normal,vec_area(ring[i],ring[(i+1)%4],ring[(i+2)%4])) for i in range(4)]
    if any(t <= 0 if strict else t < 0 for t in turns):
        return "not_planar_convex"
    if any(dot(normal,n) < 0 for n in old):
        return "not_planar_convex"
    if not all(any(n) and dot(normal,n)>0 for n in new):
        return "alternative_zero"
    if add(*old) != add(*new):
        return "area_mismatch"
    return None


def directed_edges(face):
    return zip(face, face[1:] + face[:1])


def edge_key(a,b):
    return tuple(sorted((a,b)))


def face_key(face):
    return tuple(sorted(face))


def boundary(faces):
    """Signed exact index/position boundary, excluding collapsed loop edges."""
    out=Counter()
    for face in faces:
        for a,b in directed_edges(face):
            if a!=b:
                out[edge_key(a,b)] += 1 if a<b else -1
    return {edge:n for edge,n in out.items() if n}


def third(face,a,b):
    for i in range(3):
        if face[i]==a and face[(i+1)%3]==b:
            return face[(i+2)%3]
    return None


def positions(face,grid):
    return tuple(grid[i-1] for i in face)


def investigate_set(points, faces, proposal_sink=None):
    """One sparse witness: strict candidates are individual geometric pair proposals only."""
    demand(points and faces,"empty witness")
    demand(all(len(t)==3 and all(type(i) is int and 1<=i<=len(points) for i in t) for t in faces),
           "invalid triangle index")
    c=Counter(dict.fromkeys(COUNT_KEYS,0))
    c.update(witnessed_face_sets=1,witnessed_triangles=len(faces))
    grid=quantize(points,6)
    target=[]
    for i,t in enumerate(faces):
        p=positions(t,grid)
        if any(vec_area(*p)):
            continue
        c["serialized_zero_faces"]+=1
        if len(set(t))<3 or len(set(p))<3:
            c["coincident_or_repeated_zero_faces"]+=1
            continue
        c["three_position_collinear_zero_faces"]+=1
        target.append(i)
    if not target:
        return c

    tracked_edges={edge_key(a,b) for i in target for a,b in directed_edges(faces[i])}
    # Store at most the first three uses; >=3 is rejected, not traversed.
    uses=defaultdict(list)
    for i,t in enumerate(faces):
        for a,b in directed_edges(t):
            k=edge_key(a,b)
            if k in tracked_edges and len(uses[k])<3:
                uses[k].append(i)

    candidates=[]
    for i in target:
        for a,b in directed_edges(faces[i]):
            c["candidate_edge_attempts"]+=1
            k=edge_key(a,b)
            owners=uses[k]
            if len(owners)<2:
                c["no_exact_index_neighbor"]+=1; continue
            if len(owners)!=2 or owners[0]==owners[1] or i not in owners:
                c["ambiguous_index_neighbor"]+=1;continue
            j=owners[0] if owners[1]==i else owners[1]
            v=third(faces[i],a,b)
            w=third(faces[j],b,a)
            if w is None:
                c["same_index_winding"]+=1;continue
            quad=(a,b,v,w)
            if len(set(quad))!=4:
                c["not_four_distinct_indices"]+=1;continue
            if not any(vec_area(*positions(faces[j],grid))):
                c["second_face_zero"]+=1;continue
            old=(faces[i],faces[j]); new=((b,v,w),(v,a,w))
            source=positions(quad,points)
            feet=integer_dyadic(source)
            metre=integer_dyadic(tuple(tuple(x*0.3048 for x in p) for p in source))
            serial=positions(quad,grid)
            if geometry_proof(feet,True):
                c["source_feet_not_exact_planar_strict_convex"]+=1;continue
            if geometry_proof(metre,True):
                c["source_metres_not_exact_planar_strict_convex"]+=1;continue
            why=geometry_proof(serial,False)
            if why:
                key={"not_planar_convex":"serialized_not_exact_planar_weak_convex",
                     "alternative_zero":"serialized_alternative_zero",
                     "area_mismatch":"exact_boundary_or_area_mismatch"}[why]
                c[key]+=1;continue
            if boundary(old)!=boundary(new) or boundary(tuple(positions(t,grid) for t in old))!=boundary(tuple(positions(t,grid) for t in new)):
                c["exact_boundary_or_area_mismatch"]+=1;continue
            candidates.append((i,j,k,edge_key(v,w),old,new))
    c["candidate_pairs_before_alias_gate"]=len(candidates)
    if not candidates:
        return c

    # Whole serialized-set check, not just selected two facets. A seam can have
    # position-equal edges or facets under entirely different authored indices.
    ikeys={edge for _,_,oldedge,newedge,_,_ in candidates for edge in (oldedge,newedge)}
    pkeys={edge_key(*positions(edge,grid)) for edge in ikeys}
    fkeys={face_key(face) for *_,old,new in candidates for face in (*old,*new)}
    gkeys={face_key(positions(face,grid)) for face in fkeys}
    icount,pcount,fcount,gcount=Counter(),Counter(),Counter(),Counter()
    for t in faces:
        k=face_key(t); g=positions(t,grid); j=face_key(g)
        if k in fkeys:fcount[k]+=1
        if j in gkeys:gcount[j]+=1
        for a,b in directed_edges(t):
            k=edge_key(a,b)
            if k in ikeys:icount[k]+=1
        for a,b in directed_edges(g):
            k=edge_key(a,b)
            if k in pkeys:pcount[k]+=1
    covered=set()
    for i,j,oe,ne,old,new in candidates:
        if icount[oe]!=2:
            c["old_index_edge_not_pair"]+=1;continue
        if pcount[edge_key(*positions(oe,grid))]!=2:
            c["old_position_edge_not_pair"]+=1;continue
        if icount[ne]:
            c["new_index_edge_already_present"]+=1;continue
        if pcount[edge_key(*positions(ne,grid))]:
            c["new_position_edge_already_present"]+=1;continue
        if any(fcount[face_key(t)]!=1 or gcount[face_key(positions(t,grid))]!=1 for t in old):
            c["old_index_or_position_facet_duplicate"]+=1;continue
        if any(fcount[face_key(t)] or gcount[face_key(positions(t,grid))] for t in new):
            c["new_index_or_position_facet_already_present"]+=1;continue
        c["preliminary_planar_pair_witnesses"]+=1
        if proposal_sink is not None:
            proposal_sink.append((i,j,oe,ne,old,new))
        covered.add(i)
    c["collinear_faces_with_preliminary_witness"]=len(covered)
    # Native Surface/normal/part/owner provenance and combined interacting edits
    # remain unverified. A mathematical pair witness NEVER authorizes an edit.
    return c


def audit(baseline_dir,witness_dir):
    hashes={n:digest(baseline_dir/n) for n in ARTIFACTS}
    demand(all(h==digest(witness_dir/n) for n,h in hashes.items()),"artifact mismatch")
    out=Counter(dict.fromkeys(COUNT_KEYS,0))
    for points,faces in matched_sets(witness_dir/"model.ifc",witness_dir/"witness.log"):
        out.update(investigate_set(points,faces))
    return {"scope":"M15 sparse witnessed sets; exact mathematical pair proposals only",
            "all_four_artifact_hashes":hashes, "counts":dict(sorted(out.items())),
            "native_face_normals_material_owner_certified":False,"ifc_modified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dir",type=Path)
    p.add_argument("witness_dir",type=Path)
    args=p.parse_args()
    try:
        print(json.dumps(audit(args.baseline_dir,args.witness_dir),indent=2,sort_keys=True))
    except (OSError,ValueError) as exc:
        sys.exit(f"M16 diagonal audit refused: {exc}")


if __name__=="__main__":
    main()
