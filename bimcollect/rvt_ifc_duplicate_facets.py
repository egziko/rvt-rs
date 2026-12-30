#!/usr/bin/env python3
"""Read-only audit of duplicate serialized IFC triangles and local edge topology.

No IFC is edited, no quantity is recomputed, no new native geometry is inferred.
Exact equality means equality of the parsed finite binary64 coordinate triples.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from fractions import Fraction

from rvt_ifc_quality import body_source

EDGE_KEYS = ("boundary", "nonmanifold", "winding_failure")


def orientation(face):
    """Parity relative to sorted distinct vertex ids; cyclic winding invariant."""
    return sum(face[i] > face[j] for i in range(3) for j in range(i+1, 3)) % 2


def exact_cross_nonzero(points):
    exact = [[Fraction(x) for x in p] for p in points]
    u = [exact[1][k]-exact[0][k] for k in range(3)]
    v = [exact[2][k]-exact[0][k] for k in range(3)]
    return any((u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]))


def area_category(points):
    """Classify finite cross products; exact binary-rational check only for zeros."""
    a, b, c = points
    u = [b[k]-a[k] for k in range(3)]
    v = [c[k]-a[k] for k in range(3)]
    cross = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]
    if not all(math.isfinite(x) for x in cross):
        return "nonfinite"
    if any(cross):
        return "nonzero"
    # A rounded binary cross product of zero can be due to cancellation.
    # Distinguish that explicitly. This is not exact STEP decimal arithmetic.
    return "cross_roundoff_zero" if exact_cross_nonzero(points) else "zero"


def edge_findings(faces):
    """Only oriented edge incidence; neither a manifold nor solid-volume proof."""
    counts, directed = Counter(), Counter()
    for a,b,c in faces:
        for u,v in ((a,b),(b,c),(c,a)):
            key=(min(u,v),max(u,v))
            counts[key] += 1
            directed[key] += 1 if u<v else -1
    return {
        "boundary": {edge for edge, n in counts.items() if n == 1},
        "nonmanifold": {edge for edge, n in counts.items() if n > 2},
        "winding_failure": {edge for edge, n in counts.items() if n == 2 and directed[edge] != 0},
    }


def all_numeric(points):
    return all(len(p)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in p)
               for p in points)


def mesh_audit(coords, indices, pni=None, face_colors=None, blockers=()):
    """Per-set aggregate; candidate culling is hypothetical and only index-identical.

    Coordinate aliases are tracked without welding. Degenerate faces and malformed
    face/attribute records prohibit the hypothetical cull for that entire set.
    face_colors is a per-triangle tuple of actual RGB+opacity signatures, None for
    absence, or unknown (blocker) if the inverse map cannot be fully resolved.
    """
    out = Counter(face_sets=1, triangles=len(indices))
    if not coords or not all_numeric(coords):
        out["invalid_coordinate_list"] += 1
        return out
    if pni is not None and (not pni or any(type(v) is not int or not 1<=v<=len(coords) for v in pni)):
        out["invalid_point_indirection"] += 1
        return out
    block = set(blockers)
    if pni is not None:
        block.add("point_indirection")
    if face_colors is not None:
        if len(face_colors) != len(indices):
            block.add("invalid_color_map")
            face_colors = None
        else:
            block.add("indexed_color_map")
    pos_ids, alias = {}, []
    for p in coords:
        p = tuple(p)
        alias.append(pos_ids.setdefault(p,len(pos_ids)+1))
    out["coordinate_alias_records"] = len(coords)-len(pos_ids)
    indexed, positioned = {}, {}
    groups = defaultdict(list)
    all_index,all_position=Counter(),Counter()
    n = len(pni) if pni is not None else len(coords)
    for i,f in enumerate(indices):
        if len(f)!=3 or any(type(v) is not int or not 1<=v<=n for v in f):
            out["invalid_face"] += 1
            continue
        ii = tuple(pni[v-1] for v in f) if pni is not None else tuple(f)
        pp = tuple(alias[v-1] for v in ii)
        all_index[tuple(sorted(ii))] += 1
        all_position[tuple(sorted(pp))] += 1
        if len(set(ii))!=3:
            out["repeated_index_faces"] += 1
            continue
        if len(set(pp))!=3:
            out["repeated_position_distinct_index_faces"] += 1
            continue
        area = area_category([coords[v-1] for v in ii])
        out["area_"+area] += 1
        if area!="nonzero":
            continue
        indexed[i], positioned[i] = ii, pp
        groups[tuple(sorted(pp))].append(i)
    out["all_valid_index_duplicate_face_occurrences"] = sum(v-1 for v in all_index.values())
    out["all_valid_position_duplicate_face_occurrences"] = sum(v-1 for v in all_position.values())
    if len(indexed)!=len(indices):
        block.add("non_surface_or_invalid_faces")

    tentative = set()
    for members in groups.values():
        if len(members)<2:
            continue
        out["nonzero_cross_duplicate_position_groups"] += 1
        out["duplicate_position_face_occurrences"] += len(members)-1
        index_groups = defaultdict(list)
        for i in members:
            index_groups[tuple(sorted(indexed[i]))].append(i)
        out["duplicate_index_face_occurrences"] += sum(len(v)-1 for v in index_groups.values())
        if len(index_groups)>1:
            out["duplicate_position_groups_with_distinct_indices"] += 1
            out["additional_duplicate_faces_visible_only_by_position"] += len(index_groups)-1
        signs = {orientation(positioned[i]) for i in members}
        if len(signs)==2:
            out["mixed_reverse_winding_position_groups"] += 1
        else:
            out["same_winding_position_groups"] += 1
        conflict = (face_colors is not None and len({face_colors[i] for i in members})>1)
        if conflict:
            out["face_color_conflict_position_groups"] += 1
        if len(index_groups)!=1 or len(signs)!=1:
            continue
        if not exact_cross_nonzero([coords[v-1] for v in indexed[members[0]]]):
            out["rounded_nonzero_but_exact_zero_candidate_groups"] += 1
            continue
        out["same_winding_exact_index_candidate_groups"] += 1
        out["same_winding_exact_index_candidate_faces"] += len(members)-1
        if conflict or block:
            continue
        tentative.update(members[1:])  # retain first, only hypothetical
    if block:
        for reason in sorted(block):
            out["candidate_block_"+reason] += 1
    if out["nonzero_cross_duplicate_position_groups"]:
        out["sets_with_duplicate_positions"] += 1
    if out["same_winding_exact_index_candidate_groups"]:
        out["sets_with_same_winding_exact_index_candidates"] += 1

    # For a tentative cull, validate every participating face by exact binary
    # rational arithmetic. A nonzero rounded cross product alone does not
    # rule out exact binary collinearity elsewhere in the candidate shell.
    if tentative and any(not exact_cross_nonzero([coords[v-1] for v in face])
                         for face in indexed.values()):
        out["candidate_block_other_rounded_nonzero_exact_zero_face"] += 1
        tentative.clear()

    # Incidence over audited nonzero triangles before and after. Exact position
    # identity is diagnostic only. No vertices are moved, even hypothetically.
    # A new edge problem of any individual category blocks the entire set cull,
    # even if total number of problems improves.
    admitted = bool(tentative)
    for prefix, faces in (("index",indexed),("position",positioned)):
        before = edge_findings(faces.values())
        for key in EDGE_KEYS:
            out[prefix+"_before_"+key] = len(before[key])
        if tentative:
            after = edge_findings(face for i,face in faces.items() if i not in tentative)
            for key in EDGE_KEYS:
                new = after[key]-before[key]
                if new:
                    admitted = False
                out[prefix+"_tentative_new_"+key] = len(new)
                out[prefix+"_tentative_after_"+key] = len(after[key])
    if tentative:
        out["same_winding_exact_index_faces_hypothetical_tested"] = len(tentative)
        if admitted:
            out["same_winding_exact_index_faces_passing_local_edge_gate"] = len(tentative)
            out["sets_passing_local_edge_gate"] += 1
        else:
            out["sets_refused_new_edge_defect"] += 1
    return out


def attribute_evidence(model, mesh, nfaces):
    block = set()
    colors = None
    # Normals/point indirection can encode seams. Always refuse a cull when
    # these exist, even if all duplicate faces appear geometrically redundant.
    if getattr(mesh, "Normals", None) is not None:
        block.add("normals")
    maps = []
    for ref in model.get_inverse(mesh):
        if ref.is_a("IfcIndexedColourMap"):
            maps.append(ref)
        elif ref.is_a("IfcIndexedTextureMap"):
            block.add("indexed_texture_map")
        elif not (ref.is_a("IfcRepresentation") or ref.is_a("IfcStyledItem")):
            block.add("unhandled_mesh_inverse")
    if maps:
        block.add("indexed_color_map")
        if len(maps)!=1:
            block.add("multiple_indexed_color_maps")
        else:
            cmap=maps[0]
            colorlist=getattr(getattr(cmap,"Colours",None),"ColourList",None)
            opacity=getattr(cmap,"Opacity",None)
            lookup=getattr(cmap,"ColourIndex",None)
            if (colorlist and all(all_numeric([p]) and all(0<=x<=1 for x in p) for p in colorlist)
                    and (opacity is None or type(opacity) in (int,float) and math.isfinite(opacity) and 0<=opacity<=1)
                    and lookup is not None and len(lookup)==nfaces
                    and all(type(v) is int and 1<=v<=len(colorlist) for v in lookup)):
                colors = [(*colorlist[v-1],opacity) for v in lookup]
            else:
                block.add("invalid_color_map")
    return colors,block


def body_meshes(rep, active=None):
    """Traverse direct Body items and mapped representations, not arbitrary CSG."""
    active = set() if active is None else active
    if rep is None or rep.id() in active:
        return
    active.add(rep.id())
    try:
        for item in rep.Items or ():
            if item.is_a("IfcTriangulatedFaceSet"):
                yield item.id()
            elif item.is_a("IfcMappedItem"):
                target = getattr(getattr(item,"MappingSource",None),"MappedRepresentation",None)
                yield from body_meshes(target,active)
    finally:
        active.remove(rep.id())


def owner_labels(model):
    owners = defaultdict(set)
    labels = {}
    for product in model.by_type("IfcProduct"):
        reps=getattr(getattr(product,"Representation",None),"Representations",()) or ()
        for rep in reps:
            if getattr(rep,"RepresentationIdentifier",None)!="Body":
                continue
            for mesh_id in body_meshes(rep):
                owners[mesh_id].add(product.id())
                if product.id() not in labels:
                    labels[product.id()]=(product.is_a(),body_source(product) or "unknown",
                                          product.is_a("IfcDistributionElement"))
    return owners,labels


def audit(path,max_triangles):
    import ifcopenshell
    model=ifcopenshell.open(str(path))
    owners,labels=owner_labels(model)
    total=Counter()
    by_owner_class,by_source,by_mep=defaultdict(Counter),defaultdict(Counter),defaultdict(Counter)
    budget=max_triangles
    try:
        meshes=model.by_type("IfcTriangulatedFaceSet")
    except RuntimeError:
        meshes=[]
    for mesh in meshes:
        tris=mesh.CoordIndex or ()
        total["face_sets_observed"] += 1
        if len(tris)>budget:
            total["face_sets_skipped_budget"] += 1
            total["triangles_skipped_budget"] += len(tris)
            continue
        budget-=len(tris)
        colors,block=attribute_evidence(model,mesh,len(tris))
        count_declared = ("closed" if mesh.Closed is True else "open" if mesh.Closed is False
                          else "unspecified")
        owner=owners.get(mesh.id(),set())
        if mesh.Closed is True:
            block.add("declared_closed")
        if len(owner)>1:
            block.add("multiple_body_owners")
        elif not owner:
            block.add("no_unique_body_owner")
        counts=mesh_audit(getattr(mesh.Coordinates,"CoordList",()),tris,
                          getattr(mesh,"PnIndex",None),colors,block)
        counts["declared_"+count_declared+"_sets"] += 1
        if mesh.Closed is True and any(counts["index_before_"+key] for key in EDGE_KEYS):
            counts["declared_closed_sets_with_index_edge_defects"] += 1
        if len(owner)==1:
            klass,src,mep=labels[next(iter(owner))]
            group="MEP" if mep else "non_MEP"
        elif owner:
            klass=src="multiple_product_owners"
            group="multiple_product_owners"
        else:
            klass=src="no_direct_or_mapped_body_owner"
            group=klass
        by_owner_class[klass].update(counts)
        by_source[src].update(counts)
        by_mep[group].update(counts)
        total.update(counts)
    # "Passing" is explicitly an eligibility diagnostic; no mutation generated.
    return {"audit_schema_version":1,"ifc_schema":model.schema,"mode":"read_only",
            "totals":dict(total),
            "by_unique_body_owner_class":{k:dict(v) for k,v in by_owner_class.items()},
            "by_unique_body_owner_source":{k:dict(v) for k,v in by_source.items()},
            "by_mep_owner":{k:dict(v) for k,v in by_mep.items()},
            "limitations":[
                "Each IfcTriangulatedFaceSet counted once, no comparisons between sets.",
                "Exact equality of parsed binary64 triple coordinates, not original STEP decimal or RVT identity.",
                "Area category uses binary cross products; exact rational fallback checks binary-zero cancellation and every participating triangle of a tentative set; not a tolerance.",
                "Topology only over whole nonzero finite cross-product triangles. All non-surface faces separately counted.",
                "Candidate culling is hypothetical and blocked by declared closure, absent/multiple body owners, attributes, malformed faces, distinct position aliases within a duplicate group, opposite winding, or any newly bad edge category.",
                "No IFC change, no closure/surface/volume/quantity or native geometry fidelity claim.",
                "Owner attribution only direct Body or mapped Body representations. Multiple owners counted once and separately.",
            ]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ifc",type=Path)
    p.add_argument("--max-triangles",type=int,default=5_000_000)
    a=p.parse_args()
    if a.max_triangles<0:
        p.error("max-triangles must be nonnegative")
    try:
        report=audit(a.ifc,a.max_triangles)
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError,OverflowError,ImportError,RecursionError):
        print(json.dumps({"audit_schema_version":1,"mode":"read_only","status":"input_error"}))
        return 1
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
