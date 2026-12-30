#!/usr/bin/env python3
"""Conservative, read-only local decimal refinement experiment.

Only exact-position-equivalence-preserving changes within a single witnessed
face set are simulated. No IFC rewritten, no mesh repair or native fidelity
claim; per-set equality is NOT a cross-set, mapped-body or authored topology
proof.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import sys

from audit_m15_degenerate import (
    demand, inverse_gate, FACE, POINT, NUMBER, INDEX, triples, micrometers,
    witness_records,
)
from audit_m15_precision import ARTIFACTS, digest, quantize, topology

GRID = 10**12
BASE = 10**6
PRECISIONS = (9, 12)
# Exact integer research tolerance: area ratio within 1%, normal cosine
# squared >= 0.999695 (approximately one degree). No floating tolerance.
COS2_NUM, COS2_DEN = 999695, 1000000
MAX_KEYS = (
    "max_component_shift_pm", "max_displacement_squared_pm2",
    "max_old_squared_area_delta_ppm", "max_old_normal_cos2_loss_ppm",
)
KEYS = (
    "triangle_count", "position_groups", "baseline_zero",
    "baseline_repeated_position_zero", "baseline_three_position_zero",
    "source_zero_targets", "admitted_transactions", "admitted_precision_9",
    "admitted_precision_12", "admitted_refined_groups", "refined_point_rows",
    "baseline_zero_recovered", "baseline_nonzero_now_zero",
    "baseline_zero_still_zero", "targets_unrecovered",
    "faces_touched", "position_groups_split", "position_groups_merged",
    "unique_direct_owner_recovered", "owner_withheld_recovered",
    "proposal_refused_no_stable_group", "proposal_refused_conflicting_precision",
    "proposal_refused_merge", "proposal_refused_target_still_zero",
    "proposal_refused_baseline_surface", "proposal_refused_native_surface",
) + MAX_KEYS


def cross(a, b, c):
    u = tuple(b[i]-a[i] for i in range(3))
    v = tuple(c[i]-a[i] for i in range(3))
    return (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])


def norm2(a):
    return sum(x*x for x in a)


def native_cross(points, face, metric=True):
    # Use exact dyadic arithmetic on the SAME final float64 feet and metre
    # values as writer, not authored geometry. Cross numerator/denominator
    # exact; feet-zero must not be revived by the unit multiplication.
    triples = [[(v*0.3048 if metric else float(v)).as_integer_ratio()
                for v in points[i-1]] for i in face]
    den = max(d for row in triples for _,d in row)
    ints = [tuple(n*(den//d) for n,d in row) for row in triples]
    return cross(*ints), den**2


def surface_gate(candidate, cand_den, reference, ref_den):
    """1% exact area and ~1 degree exact orientation comparisons; fail zero."""
    a,b = norm2(candidate), norm2(reference)
    if not a or not b:
        return False
    dot = sum(u*v for u,v in zip(candidate,reference))
    if dot <= 0 or dot*dot*COS2_DEN < a*b*COS2_NUM:
        return False
    # Squared area ratio [0.99^2,1.01^2], accounting for cross denominators.
    c, r = a*ref_den**2, b*cand_den**2
    return r*9801 <= c*10000 <= r*10201


def scaled(point, places):
    return tuple(v*10**(12-places) for v in point)


def injective_replacement(proposal, current_inverse):
    if len(set(proposal.values())) != len(proposal):
        return False
    return all(q not in current_inverse or current_inverse[q] == g
               for g,q in proposal.items())


def partition_equal(before, after):
    # Full bijection between exact position equivalence classes, including
    # unused points. This preserves every ordered abstract edge incidence,
    # its multiplicity and directed winding by renaming vertices only.
    l2r, r2l = {}, {}
    for a,b in zip(before,after,strict=True):
        if l2r.setdefault(a,b) != b or r2l.setdefault(b,a) != a:
            return False
    return True


def experiment(points, faces, return_plan=False):
    demand(points and faces, "empty witnessed face set")
    demand(all(len(t)==3 and all(type(i) is int and 1<=i<=len(points) for i in t)
               for t in faces), "out-of-range face index")
    coarse = tuple(scaled(p,6) for p in quantize(points,6))
    stats = Counter(dict.fromkeys(KEYS,0))
    stats["triangle_count"] = len(faces)
    stats["position_groups"] = len(set(coarse))
    target = []
    base_zero = set()
    for j,t in enumerate(faces):
        g=tuple(coarse[i-1] for i in t)
        if len(set(g))<3:
            stats["baseline_repeated_position_zero"] += 1
            base_zero.add(j)
        elif not any(cross(*g)):
            stats["baseline_three_position_zero"] += 1
            base_zero.add(j)
            target.append(j)
    stats["baseline_zero"] = len(base_zero)
    stats["baseline_zero_still_zero"] = len(base_zero)
    stats["targets_unrecovered"] = len(target)
    demand(base_zero, "witness for nondegenerate set")
    if not target:
        return (stats, ()) if return_plan else stats

    # Each target position group must include every point-list member, even
    # outside the target and even unused, so never split a baseline alias.
    target_groups = {coarse[i-1] for j in target for i in faces[j]}
    stable = {p: {} for p in PRECISIONS}
    unstable = {p: set() for p in PRECISIONS}
    group_size = Counter()
    group_members=defaultdict(list)
    for i,g in enumerate(coarse):
        if g not in target_groups:
            continue
        group_size[g] += 1
        group_members[g].append(i)
        for p in PRECISIONS:
            if g in unstable[p]:
                continue
            q=scaled(quantize((points[i],),p)[0],p)
            if stable[p].setdefault(g,q) != q:
                unstable[p].add(g)
                stable[p].pop(g,None)

    # Incidence list for *every* face sharing any target position, including
    # those that use other aliases/indices from that same coarse group.
    adj=defaultdict(set)
    for j,t in enumerate(faces):
        for g in {coarse[i-1] for i in t} & target_groups:
            adj[g].add(j)

    moves={}
    reverse={g:g for g in set(coarse)}
    recovered=set()
    touched=set()
    native={}
    transactions=[]
    def src(j):
        if j not in native:
            metric,den=native_cross(points,faces[j])
            feet,_=native_cross(points,faces[j],metric=False)
            native[j]=(metric,den,any(feet))
        return native[j]

    def face_groups(j):
        return tuple(coarse[i-1] for i in faces[j])

    def mapped(j, proposal):
        return tuple(proposal.get(g,moves.get(g,g)) for g in face_groups(j))

    for j in target:
        if j in recovered:
            continue
        exact,den,feet_nonzero=src(j)
        if not feet_nonzero or not any(exact):
            stats["source_zero_targets"] += 1
            continue
        groups=sorted(set(face_groups(j)))
        accepted=False
        for p in PRECISIONS:
            options={g:stable[p][g] for g in groups
                     if g in stable[p] and stable[p][g] != moves.get(g,g)}
            # Freeze groups already refined by accepted transactions. A
            # later conflicting proposal must not undo earlier proof.
            conflicting={g for g in options if g in moves}
            if conflicting:
                stats["proposal_refused_conflicting_precision"] += 1
            options={g:q for g,q in options.items() if g not in conflicting}
            if not options:
                stats["proposal_refused_no_stable_group"] += 1
            # Smallest refinement first; deterministic lexicographic order.
            for n in range(1,len(options)+1):
                for subset in combinations(sorted(options),n):
                    proposal={g:options[g] for g in subset}
                    if not injective_replacement(proposal,reverse):
                        stats["proposal_refused_merge"] += 1
                        continue
                    if not any(cross(*mapped(j,proposal))):
                        stats["proposal_refused_target_still_zero"] += 1
                        continue
                    affected=set().union(*(adj[g] for g in subset))
                    newly=set()
                    reject=None
                    for k in sorted(affected):
                        after=cross(*mapped(k,proposal))
                        if k not in base_zero:
                            if not surface_gate(after,GRID**2,cross(*face_groups(k)),GRID**2):
                                reject="proposal_refused_baseline_surface"
                                break
                            ref,rd,foot_nonzero=src(k)
                            if not foot_nonzero or not surface_gate(after,GRID**2,ref,rd):
                                reject="proposal_refused_native_surface"
                                break
                        elif any(after) or k in recovered:
                            # Any restored original zero, including a
                            # non-target neighbor, must match source normal
                            # and area; a previously recovered face stays so.
                            ref,rd,foot_nonzero=src(k)
                            if not foot_nonzero or not surface_gate(after,GRID**2,ref,rd):
                                reject="proposal_refused_native_surface"
                                break
                            newly.add(k)
                    if reject:
                        stats[reject]+=1
                        continue
                    demand(j in newly,"accepted target not recovered")
                    for g,q in proposal.items():
                        demand(g not in moves,"attempt to revisit frozen group")
                        reverse.pop(g)
                        reverse[q]=g
                    if return_plan:
                        transactions.append({
                            "seed":j,"recovered":tuple(sorted(newly-recovered)),
                            "touched":tuple(sorted(affected)),
                            "point_rows":tuple(sorted(i for g in subset for i in group_members[g])),
                            "proposed_points":{i:proposal[g] for g in subset for i in group_members[g]},
                            "precision":p,
                        })
                    moves.update(proposal)
                    recovered.update(newly)
                    touched.update(affected)
                    stats["admitted_transactions"]+=1
                    stats[f"admitted_precision_{p}"]+=1
                    accepted=True
                    break
                if accepted:
                    break
            if accepted:
                break

    if moves:
        fine=tuple(moves.get(g,g) for g in coarse)
        demand(partition_equal(coarse,fine),"position equivalence changed")
        # For each moved position, verify that the output coordinate is not
        # farther from the exact pre-writer metric value in ANY component.
        # Nested nearest-decimal grids should satisfy this; check it explicitly.
        for point,g,q in zip(points,coarse,fine):
            if g == q:
                continue
            diff=tuple(abs(a-b) for a,b in zip(g,q))
            demand(max(diff)<=500000,"move exceeds half-micrometre grid bound")
            stats["max_component_shift_pm"]=max(stats["max_component_shift_pm"],max(diff))
            stats["max_displacement_squared_pm2"]=max(stats["max_displacement_squared_pm2"],norm2(diff))
            for v,a,b in zip(point,g,q):
                n,d=(v*0.3048).as_integer_ratio()
                demand(abs(b*d-n*GRID)<=abs(a*d-n*GRID),"native coordinate deviation increased")
        for k in touched-base_zero:
            old=cross(*face_groups(k))
            new=cross(*mapped(k,{}))
            a,b=norm2(old),norm2(new)
            dot=sum(x*y for x,y in zip(old,new))
            ppm_area=(abs(a-b)*10**6+a-1)//a
            ppm_cos=((a*b-dot*dot)*10**6+a*b-1)//(a*b)
            stats["max_old_squared_area_delta_ppm"]=max(stats["max_old_squared_area_delta_ppm"],ppm_area)
            stats["max_old_normal_cos2_loss_ppm"]=max(stats["max_old_normal_cos2_loss_ppm"],ppm_cos)
        # Independent final global edge/zero census vs gate results; no
        # reliance on the trial's affected-face list for this proof.
        flags, before=topology(coarse,faces)
        final_flags, after=topology(fine,faces)
        demand(all(before[k]==after[k] for k in before if k!="zero_faces"),
               "geometric edge incidence changed")
        exact_recovered={k for k,(a,b) in enumerate(zip(flags,final_flags)) if a and not b}
        demand(exact_recovered==recovered and not any(not a and b for a,b in zip(flags,final_flags)),
               "zero-transition accounting mismatch")
        stats["baseline_zero_recovered"]=len(recovered)
        stats["baseline_zero_still_zero"]=len(base_zero)-len(recovered)
        stats["admitted_refined_groups"]=len(moves)
        stats["refined_point_rows"]=sum(group_size[g] for g in moves)
        stats["faces_touched"]=len(touched)
        stats["targets_unrecovered"]=sum(j not in recovered for j in target)
    return (stats,tuple(transactions)) if return_plan else stats


def matched_sets_with_id(ifc,witness):
    """Match ordered sparse pre-writer records to exact STEP entities."""
    records=iter(witness_records(witness))
    pending=next(records,None)
    previous=b""
    seen=set()
    with ifc.open("rb") as f:
        for line in f:
            if line.startswith(b"#") and b"=IFCTRIANGULATEDFACESET(" in line:
                mesh=FACE.fullmatch(line)
                demand(mesh is not None,"unsupported face set encoding")
                fid,lid=int(mesh.group(1)),int(mesh.group(2))
                demand(fid not in seen,"duplicate face-set ID")
                seen.add(fid)
                coords=POINT.fullmatch(previous)
                demand(coords and int(coords.group(1))==lid and fid==lid+1,
                       "point-list identity mismatch")
                exact=triples(coords.group(2),NUMBER,micrometers)
                faces=triples(mesh.group(4),INDEX,int)
                demand(exact and faces and all(len(t)==3 and all(1<=i<=len(exact) for i in t)
                                               for t in faces),"invalid sparse-body indices")
                if pending is not None and fid==pending[0]:
                    demand(pending[:2]==(fid,lid) and pending[3]==faces,
                           "witness face sequence mismatch")
                    demand(quantize(pending[2],6)==exact,"witness coordinates mismatch")
                    yield fid,mesh.group(3),pending[2],faces
                    pending=next(records,None)
                else:
                    # An omitted suspect set could falsely dilute all
                    # recovery/refusal counts. Require complete sparse
                    # coverage, not merely agreement of supplied records.
                    demand(not any(not any(cross(*(exact[i-1] for i in t))) for t in faces),
                           "missing sparse witness for exact decimal zero")
            previous=line
    demand(seen,"no supported face sets")
    demand(pending is None,"unmatched or duplicate witness record")


def audit(baseline_dir,witness_dir):
    hashes={}
    for name in ARTIFACTS:
        hashes[name]=digest(baseline_dir/name)
        demand(hashes[name]==digest(witness_dir/name),"instrumented artifact mismatch: "+name)
    out=Counter(dict.fromkeys(KEYS,0))
    sets=points=0
    candidates={}
    ifc=witness_dir/"model.ifc"
    for ident,closure,verts,faces in matched_sets_with_id(ifc,witness_dir/"witness.log"):
        sets+=1
        points+=len(verts)
        stats=experiment(verts,faces)
        for k in MAX_KEYS:
            out[k]=max(out[k],stats[k])
        out.update({k:v for k,v in stats.items() if k not in MAX_KEYS})
        n=stats["baseline_zero_recovered"]
        if n:
            if closure==b"$":
                candidates[ident]=n
            else:
                out["owner_withheld_recovered"]+=n
    # Reuse M15's independent raw inverse / semantic direct-body gate.
    # This still cannot establish native part/material provenance.
    kept,blockers=inverse_gate(ifc,candidates,hashes["model.ifc"])
    out["unique_direct_owner_recovered"]=sum(kept.values())
    out["owner_withheld_recovered"]+=sum(candidates[k] for k in blockers)
    demand(out["unique_direct_owner_recovered"]+out["owner_withheld_recovered"]==out["baseline_zero_recovered"],
           "owner gate count mismatch")
    return {"baseline_artifacts_sha256":hashes,"matched_face_sets":sets,
            "witnessed_point_rows":points,"local_precision":dict(sorted(out.items())),
            "owner_blockers":dict(Counter(v for reasons in blockers.values() for v in reasons)),
            "scope":"sparse suspect sets only; hypothetical within-set position-partition proof, not actual IFC edit or native shape certification"}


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
        sys.exit(f"M16 local precision audit refused: {e}")
