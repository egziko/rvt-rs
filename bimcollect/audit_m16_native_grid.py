#!/usr/bin/env python3
"""Read-only source replay and hypothetical trim-anchor-preserving cylinder repair.

Input: exact probe_m16_native_grid JSONL and actual M16S source trace. No IFC is
written, no units or native geometry/quantity result is modified. A positive
mathematical review witness is NOT a strict bit-identical normal or native
analytic-surface equality proof.
"""
from __future__ import annotations
import argparse
from collections import Counter
from fractions import Fraction
import json
import math
from pathlib import Path
import struct
import sys
from audit_m16_diagonal_flip import boundary, cross, dot, sub, vec_area
from audit_m15_degenerate import demand


def f64(s):
    demand(isinstance(s,str) and len(s)==16,"invalid binary64 witness")
    v=struct.unpack(">d",bytes.fromhex(s))[0]
    demand(math.isfinite(v),"nonfinite binary64 witness")
    return v


def values(rows):
    return tuple(tuple(f64(x) for x in p) for p in rows)


def area_nonzero(xyz,t):
    p=tuple(tuple(Fraction(v) for v in xyz[i]) for i in t)
    return any(vec_area(*p))


def angle(a,b):
    return math.atan2(math.hypot(*cross(a,b)),dot(a,b))


def exact_surface_sums(xyz,triangles):
    points=tuple(tuple(Fraction(x) for x in p) for p in xyz)
    vectors=[vec_area(*(points[i] for i in t)) for t in triangles]
    signed=sum((dot(points[a],cross(points[b],points[c])) for a,b,c in triangles),Fraction(0))
    return tuple(sum((n[k] for n in vectors),Fraction(0)) for k in range(3)),signed


def audit_face(probe, row, source_body):
    r=probe["replay"]
    demand(probe["surface_class"]=="CylSurf" and probe["loop_count"]==1
           and probe["region_count"]==0 and r["rectangular"] and r["exact_grid_replay"]
           and r["positions_match"] and r["normals_match"] and r["triangles_match"],
           "not an exact single-loop rectangular replay")
    demand(row["source_class"]=="CylSurf" and row["source_object"]==probe["source_object"]
           and row["face_tag"]==probe["face_tag"] and row["render_style_id"]==probe["render_style_id"],
           "native face identity mismatch")
    demand(not source_body["part_runs_present"] and row["part_run"] is None,
           "part-run scope not supported")
    xyz_bits=tuple(map(tuple,probe["vertices"]))
    norm_bits=tuple(map(tuple,probe["normals"]))
    xyz,normals=values(xyz_bits),values(norm_bits)
    triangles=tuple(map(tuple,probe["triangles"]))
    u_bits,v_bits=r["u"],r["v"]
    us,vs=tuple(map(f64,u_bits)),tuple(map(f64,v_bits))
    n,m=len(us),len(vs)
    demand(n>=3 and m>=2 and n*m==len(xyz)==len(normals)==row["vertex_count"]
           and len(triangles)==2*(n-1)*(m-1)==row["triangle_count"],
           "grid/trace cardinality mismatch")
    demand(all(len(t)==3 and len(set(t))==3 and all(type(i) is int and 0<=i<len(xyz) for i in t)
               for t in triangles),"invalid native triangle")
    demand(all(a<b for axis in (us,vs) for a,b in zip(axis,axis[1:])),"non-monotone grid")
    matched=set();world_normals={}
    winding=set()
    for q in row["suspects"]:
        k=q["primitive_triangle"]
        demand(type(k) is int and 0<=k<len(triangles) and k not in matched
               and row["triangle_start"]+k==q["triangle"],"invalid source triangle ordinal")
        ids=tuple(i-row["vertex_start"]-1 for i in q["coord_index"])
        t=triangles[k]
        demand(ids in (t,(t[0],t[2],t[1])),"intrinsic/source index order mismatch")
        winding.add(ids==t)
        demand(tuple(xyz_bits[i] for i in ids)==tuple(map(tuple,q["intrinsic"])),
               "intrinsic/source bit mismatch")
        demand(not area_nonzero(xyz,t),"source trace includes nonzero triangle in exact-zero lane")
        for i,normal in zip(ids,map(tuple,q["normals"])):
            demand(i not in world_normals or world_normals[i]==normal,"inconsistent transformed normal")
            world_normals[i]=normal
        matched.add(k)
    demand(len(winding)==1,"inconsistent source winding transform")
    exact_zero={i for i,t in enumerate(triangles) if not area_nonzero(xyz,t)}
    demand(matched==exact_zero and matched,"trace not complete for native zero faces")

    # No guessing: require one consecutive interior U-column pair. Exactly one
    # member is a pure regular sampling knot; the other a pure saved trim knot.
    origins=r["u_origins_regular_trim"]
    demand(len(origins)==n and all(len(pair)==2 and all(type(v) is bool for v in pair)
                                   for pair in origins),"invalid knot-origin witness")
    pairs=[]
    for i in range(1,n-2):
        if sorted((origins[i],origins[i+1]))!=[[False,True],[True,False]]:
            continue
        if not all(xyz_bits[j*n+i]==xyz_bits[j*n+i+1] for j in range(m)):
            continue
        regular=i if origins[i]==[True,False] else i+1
        trim=i+1 if regular==i else i
        pairs.append((i,regular,trim))
    demand(len(pairs)==1,"not one unambiguous regular/trim column pair")
    stripe,regular,trim=pairs[0]
    demand(all(p[0]!=u_bits[regular] for p in r["trim"]),"regular knot is also a trim anchor")
    remaining=us[:regular]+us[regular+1:]
    demand(max(b-a for a,b in zip(remaining,remaining[1:]))<=f64(r["angular_step"]),
           "regular-knot removal exceeds original chord step")
    remove={2*(j*(n-1)+stripe)+k for j in range(m-1) for k in (0,1)}
    demand(remove==exact_zero,"not one complete zero column")
    alias={j*n+regular:j*n+trim for j in range(m)}
    redirect=lambda t:tuple(alias.get(i,i) for i in t)
    redirected=tuple(redirect(t) for t in triangles)
    candidate=tuple(t for i,t in enumerate(redirected) if i not in remove)
    old_nonzero=tuple(t for i,t in enumerate(triangles) if i not in remove)
    demand(all(len(set(redirected[i]))<3 for i in remove),"removed strip not collapsed after alias")
    demand(all(len(set(t))==3 and area_nonzero(xyz,t) for t in candidate),"new degenerate triangle")
    demand(tuple(tuple(xyz_bits[i] for i in t) for t in old_nonzero)==
           tuple(tuple(xyz_bits[i] for i in t) for t in candidate),"surviving coordinate or winding change")
    demand(boundary(redirected)==boundary(candidate),"redirected index boundary change")
    pos=lambda ts:tuple(tuple(xyz_bits[i] for i in t) for t in ts)
    demand(boundary(pos(triangles))==boundary(pos(candidate)),"signed geometric boundary change")
    old_counts=Counter(tuple(sorted(t)) for t in pos(old_nonzero))
    new_counts=Counter(tuple(sorted(t)) for t in pos(candidate))
    demand(old_counts==new_counts,"nonzero facet multiplicity change")
    demand(exact_surface_sums(xyz,triangles)==exact_surface_sums(xyz,candidate),
           "exact oriented area/volume numerator change")
    # The original XYZ and normal arrays are retained, even unused regular rows.
    # This is a hypothetical index rewrite only; no actual IFC writer operation.
    normal_components=max(abs(normals[i][k]-normals[j][k]) for i,j in alias.items() for k in range(3))
    normal_angle=max(angle(normals[i],normals[j]) for i,j in alias.items())
    world_pairs=[(tuple(map(f64,world_normals[i])),tuple(map(f64,world_normals[j]))) for i,j in alias.items()]
    world_component=max(abs(a[k]-b[k]) for a,b in world_pairs for k in range(3))
    world_angle=max(angle(a,b) for a,b in world_pairs)
    demand(all(abs(math.hypot(*v)-1.0)<=1e-7 for v in (*normals,*(v for pair in world_pairs for v in pair))),
           "nonunit source or transformed normals")
    # Review qualification cap, not an equality or a proposed production tolerance.
    demand(max(normal_components,normal_angle,world_component,world_angle)<=1e-9,
           "normal discrepancy exceeds research review cap")
    gap=us[stripe+1]-us[stripe];radius=f64(r["radius"])
    demand(radius>0.0,"nonpositive cylinder radius")
    return {
        "source_exact_grid_replayed":True,"trace_intrinsic_faces_matched":len(matched),
        "source_vertices":len(xyz),"source_triangles":len(triangles),
        "positive_uv_gap_rad":gap,"analytic_arc_width_metres":gap*radius*0.3048,
        "analytic_strip_area_square_metres":gap*radius*(vs[-1]-vs[0])*0.3048**2,
        "regular_trim_pairs":1,"regular_knot_before_trim":regular<trim,
        "identical_xyz_column_pairs":len(alias),"bit_identical_normal_column_pairs":sum(norm_bits[i]==norm_bits[j] for i,j in alias.items()),
        "max_native_normal_component_difference":normal_components,"max_native_normal_angle_rad":normal_angle,
        "max_world_normal_component_difference":world_component,"max_world_normal_angle_rad":world_angle,
        "review_removed_zero_triangles":len(remove),"review_preserved_nonzero_coordinate_triangles":len(candidate),
        "review_nonzero_corner_aliases":sum(i in alias for t in old_nonzero for i in t),
        "review_original_vertex_normal_arrays_unchanged":True,
        "review_max_normal_difference_cap_rad_or_component":1e-9,
        "review_saved_trim_anchor_preserved":True,"review_chord_step_bound_kept":True,
        "review_exact_coordinate_winding_and_multiplicity_unchanged":True,
        "review_exact_signed_geometric_and_redirected_index_boundary_unchanged":True,
        "review_exact_oriented_area_and_tetrahedral_numerator_unchanged":True,
        "strict_bit_identical_native_parameter_and_normal_admitted":False,
        "strict_reason":"positive UV interval and differing normals; no native reference or actual output change",
    }


def audit(probe_path,witness_log):
    release=None;probes={}
    for line in probe_path.read_text().splitlines():
        d=json.loads(line)
        if d["kind"]=="release":
            demand(release is None and d["saved"]==d["layout"],"saved/layout mismatch")
            release=d;continue
        demand(d["kind"]=="face","unknown probe record")
        k=d["source_owner_id"],d["face_object"]
        demand(k not in probes,"duplicate probe face")
        probes[k]=d
    demand(release and probes,"missing source probe")
    found={}
    with witness_log.open() as stream:
        for line in stream:
            if not line.startswith("M16S\t"):continue
            body=json.loads(line[5:])
            for row in body["rows"]:
                k=(row["source_owner_id"] if row["source_owner_id"] is not None else body["element_id"],row["face_object"])
                if k not in probes:continue
                demand(k not in found,"ambiguous source owner/face occurrence")
                found[k]=audit_face(probes[k],row,body)
    demand(found.keys()==probes.keys(),"missing actual source trace face")
    results=list(found.values())
    return {"mode":"source-only exact mathematical review; no IFC mutation","saved_release":release["saved"],
            "face_records":results,"face_count":len(results),"source_triangles":sum(x["source_triangles"] for x in results),
            "trace_matched_zero_faces":sum(x["trace_intrinsic_faces_matched"] for x in results),
            "review_removed_zero_triangles":sum(x["review_removed_zero_triangles"] for x in results),
            "review_preserved_nonzero_coordinate_triangles":sum(x["review_preserved_nonzero_coordinate_triangles"] for x in results),
            "strict_admitted_faces":sum(x["strict_bit_identical_native_parameter_and_normal_admitted"] for x in results),
            "ifc_modified":False,"native_geometry_accuracy_certified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("probe_jsonl",type=Path)
    p.add_argument("witness_log",type=Path)
    args=p.parse_args()
    try:print(json.dumps(audit(args.probe_jsonl,args.witness_log),indent=2,sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError) as exc:sys.exit(f"M16 source-grid audit refused: {exc}")


if __name__=="__main__":main()
