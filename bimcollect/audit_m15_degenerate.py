#!/usr/bin/env python3
"""M15 exact indexed-face degeneracy audit and hypothetical cull plan.

Designed for the pinned RVT-RS one-entity-per-line IFC4 writer, not a general
STEP parser. No coordinate movement, welding, normal/style reindexing, healing,
quantity regeneration or closure claim. Source-foot witness is OPTIONAL for
audit, REQUIRED for any hypothetical candidate. This tool NEVER writes IFC.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

POINT = re.compile(rb"^#([0-9]+)=IFCCARTESIANPOINTLIST3D\(\((.*)\)\);\r?\n?$")
FACE = re.compile(rb"^#([0-9]+)=IFCTRIANGULATEDFACESET\(#([0-9]+),\$,(\.[TFU]\.|\$),\((.*)\),\$\);\r?\n?$")
NUMBER = re.compile(rb"-?[0-9]+\.[0-9]{6}")
INDEX = re.compile(rb"[1-9][0-9]*")
HEX = re.compile(rb"[0-9a-f]{16}")
ENTITY = re.compile(rb"^#([0-9]+)=([A-Z0-9_]+)\(")
TOKEN = re.compile(rb"'(?:''|[^'])*'|\"[^\"]*\"|/\*[\s\S]*?\*/|#([0-9]+)")
ALLOW_INVERSE = {b"IFCSHAPEREPRESENTATION", b"IFCSTYLEDITEM"}


def demand(ok, reason):
    if not ok:
        raise ValueError(reason)


def triples(payload, pattern, convert):
    if not payload:
        return ()
    demand(payload[:1] == b"(" and payload[-1:] == b")", "not a triple list")
    result = []
    for row in payload[1:-1].split(b"),("):
        fields = row.split(b",")
        demand(len(fields) == 3 and all(pattern.fullmatch(v) for v in fields),
               "unsupported triple encoding")
        result.append(tuple(convert(v) for v in fields))
    return tuple(result)


def micrometers(token):
    return int(token.replace(b".", b""))


def unbits(token):
    value = struct.unpack(">d", bytes.fromhex(token.decode("ascii")))[0]
    demand(math.isfinite(value), "nonfinite source vertex")
    return value


def cross_is_zero(a, b, c):
    x, y, z = (b[i] - a[i] for i in range(3))
    u, v, w = (c[i] - a[i] for i in range(3))
    return not (y*w-z*v or z*u-x*w or x*v-y*u)


def f64_exact_zero(points):
    # Float values are exact dyadic rationals. Put all 9 components on
    # their shared power-of-two denominator before the integer cross.
    ratios = [[v.as_integer_ratio() for v in p] for p in points]
    den = max(d for row in ratios for _, d in row)
    ints = [tuple(n*(den//d) for n,d in row) for row in ratios]
    return cross_is_zero(*ints)


def point_micrometers_from_feet(point):
    return tuple(micrometers(format(v*0.3048, ".6f").encode("ascii")) for v in point)


def edge_counts(points):
    """Edges of one face; ignore loops, keep multiplicity and orientation."""
    out, signed = Counter(), Counter()
    for a,b in zip(points, points[1:] + points[:1]):
        if a != b:
            edge = (a,b) if a < b else (b,a)
            out[edge] += 1
            signed[edge] += 1 if a < b else -1
    return out, signed


def add_face(face, total, signed):
    c,s = edge_counts(face)
    total.update(c)
    signed.update(s)


def bad_type(n, signed):
    if n == 1:
        return "boundary"
    if n > 2:
        return "nonmanifold"
    if n == 2 and signed:
        return "same_winding"
    return None


def no_new_bad(total, signed, delta, dsigned):
    # Compare by edge and bad TYPE; removing one bad edge may not introduce
    # a different bad edge or damage a previously good paired edge.
    for e, d in delta.items():
        n0, s0 = total[e], signed[e]
        n1, s1 = n0-d, s0-dsigned[e]
        if n1 < 0 or abs(s1) > n1:
            return False
        after = bad_type(n1,s1)
        if after is not None and after != bad_type(n0,s0):
            return False
    return True


def witness_records(path):
    """Parse exact pre-writer feet bits and ordered emitted face triples."""
    with path.open("rb") as f:
        for line in f:
            if not line.startswith(b"M15W\t"):
                continue
            parts = line.rstrip(b"\r\n").split(b"\t")
            demand(len(parts) == 5, "malformed pre-writer witness")
            _, face_id, list_id, points, faces = parts
            demand(INDEX.fullmatch(face_id) and INDEX.fullmatch(list_id),
                   "invalid witness identity")
            yield int(face_id), int(list_id), triples(points, HEX, unbits), triples(faces, INDEX, int)


def native_class(points, counts):
    if len(set(points)) < 3:
        counts["prewriter_collapsed_vertex"] += 1
        return True
    if f64_exact_zero(points):
        counts["prewriter_exact_collinear"] += 1
        return True
    converted = [tuple(v*0.3048 for v in p) for p in points]
    if f64_exact_zero(converted):
        counts["unit_conversion_created_exact_zero"] += 1
    else:
        counts["six_decimal_serialization_created_exact_zero"] += 1
    return False


def audit_set(coords, floats, faces, source=None, allow_cleanup=True):
    """Return independent exact counts and hypothetical face ordinals.

    Only one- or two-distinct-point faces qualify. Any collinear face with
    three distinct points, including a nearly collinear rounding artifact,
    is held. Its removal can silently change a split edge at a T-junction.
    """
    demand(len(coords) == len(floats) and coords, "coordinate list mismatch")
    if source is not None:
        demand(len(source) == len(coords), "witness coordinate count mismatch")
        demand(all(point_micrometers_from_feet(v) == p for v,p in zip(source,coords)),
               "pre-writer vertices do not reproduce serialized coordinates")
    count = Counter(triangles=len(faces))
    raw_total, raw_signed = Counter(), Counter()
    geo_total, geo_signed = Counter(), Counter()
    # M14 skips repeated-index faces in its raw topology. Also preserve this
    # particular measurement independently of our more inclusive edge graph.
    m14_total, m14_signed = Counter(), Counter()
    good_joint_points, good_joint_edges = set(), set()
    candidate_groups = defaultdict(list)
    for pos, face in enumerate(faces):
        demand(len(face) == 3 and all(type(i) is int and 1 <= i <= len(coords) for i in face),
               "invalid coordinate index")
        p = tuple(coords[i-1] for i in face)
        f = tuple(floats[i-1] for i in face)
        native = tuple(source[i-1] for i in face) if source is not None else None
        repeated = len(set(face)) < 3
        decimal_zero = cross_is_zero(*p)
        float_zero = cross_is_zero(*f)
        if repeated:
            count["m14_repeated_index"] += 1
        elif float_zero:
            count["m14_float_zero_distinct_index"] += 1
        if not repeated and float_zero and not decimal_zero:
            count["float_zero_but_nonzero_exact_decimal"] += 1
        if not decimal_zero:
            continue
        count["exact_decimal_zero"] += 1
        if not float_zero:
            count["exact_decimal_zero_but_float_nonzero"] += 1
        distinct = len(set(p))
        if repeated:
            count["exact_zero_repeated_index"] += 1
        elif distinct < 3:
            count["exact_zero_distinct_indices_coincident_coordinates"] += 1
        else:
            count["exact_zero_three_distinct_collinear_points"] += 1
        if source is None:
            count["held_missing_prewriter_witness"] += 1
            continue
        source_zero = native_class(native,count)
        if not source_zero:
            count["held_nonzero_prewriter"] += 1
            continue
        if distinct > 2 or len(set(native)) > 2:
            count["held_distinct_collinear_geometry"] += 1
            continue
        if not allow_cleanup:
            count["held_declared_closed_or_unsupported_closure"] += 1
            continue
        # A native coincidence must be exactly the same coincidence as
        # the serialized one; no rounding-only collapsed endpoint.
        joint = tuple(zip(p,native))
        if len(set(joint)) != distinct:
            count["held_changed_endpoint_identity"] += 1
            continue
        candidate_groups[tuple(sorted(set(joint)))].append((pos,face,p))
    if candidate_groups:
        points_needed = {s[0] for s in candidate_groups if len(s)==1}
        edges_needed = {s for s in candidate_groups if len(s)==2}
        for face in faces:
            p = tuple(coords[i-1] for i in face)
            add_face(face, raw_total, raw_signed)
            add_face(p, geo_total, geo_signed)
            if len(set(face)) == 3:
                add_face(face,m14_total,m14_signed)
            if cross_is_zero(*p):
                continue
            native = tuple(source[i-1] for i in face)
            joint = tuple(zip(p,native))
            points_hit = points_needed.intersection(joint)
            edges_hit = edges_needed.intersection(edge_counts(joint)[0])
            if (points_hit or edges_hit) and not f64_exact_zero(native):
                good_joint_points.update(points_hit)
                good_joint_edges.update(edges_hit)
    approved = []
    for support, group in candidate_groups.items():
        # Require both the exact serialized and pre-writer support to appear
        # together on a triangle nondegenerate in BOTH number systems.
        covered = support[0] in good_joint_points if len(support)==1 else support in good_joint_edges
        if not covered:
            count["held_no_surviving_support"] += len(group)
            continue
        if len(approved) + len(group) >= len(faces):
            count["held_would_empty_faceset"] += len(group)
            continue
        rd,rs,gd,gs,md,ms = (Counter() for _ in range(6))
        for _,face,p in group:
            add_face(face, rd, rs)
            add_face(p, gd, gs)
            if len(set(face)) == 3:
                add_face(face, md, ms)
        # Exact oriented geometric edge chain must be unchanged. Require
        # raw signed index incidence too. No degenerate carrier seam with
        # non-cancelling index orientation may be silently removed.
        if any(gs.values()) or any(rs.values()):
            count["held_nonzero_signed_boundary"] += len(group)
            continue
        if (not no_new_bad(raw_total,raw_signed,rd,rs)
            or not no_new_bad(geo_total,geo_signed,gd,gs)
            or not no_new_bad(m14_total,m14_signed,md,ms)):
            count["held_new_bad_edge"] += len(group)
            continue
        for total,signed,delta,dsigned in (
                (raw_total,raw_signed,rd,rs), (geo_total,geo_signed,gd,gs),
                (m14_total,m14_signed,md,ms)):
            total.subtract(delta)
            signed.subtract(dsigned)
        approved.extend(pos for pos,_,_ in group)
    count["eligible_before_inverse_gate"] += len(approved)
    return count, tuple(sorted(approved))


def inverse_gate(path, plans, expected_sha=None):
    """Refuse every non-uniform or unknown face-index consumer."""
    blockers, owners = defaultdict(set), set()
    if not plans:
        return {}, {}
    digest=hashlib.sha256()
    with path.open("rb") as f:
        for line in f:
            digest.update(line)
            entity = ENTITY.match(line)
            if not entity:
                # RVT-RS exporter uses one definition on one line. A
                # reference on an unrecognized continuation is fail-closed.
                kind = b"UNRECOGNIZED_LINE"
                own = None
            else:
                kind = entity.group(2)
                own = int(entity.group(1))
            if b"#" not in line:
                continue
            for token in TOKEN.finditer(line):
                if not token.group(1):
                    continue
                target = int(token.group(1))
                if target == own and token.start() == 0:
                    continue
                if target not in plans:
                    continue
                if kind not in ALLOW_INVERSE:
                    blockers[target].add(kind.decode("ascii"))
                elif kind == b"IFCSHAPEREPRESENTATION":
                    owners.add(target)
    demand(expected_sha is None or digest.hexdigest() == expected_sha,
           "input changed during inverse gate")
    kept = {}
    for ident, ordinals in plans.items():
        if ident not in owners:
            blockers[ident].add("NO_DIRECT_SHAPE_REPRESENTATION")
        if ident not in blockers:
            kept[ident] = ordinals
    if kept:
        # The raw gate catches unknown face-index consumers; independently
        # require exactly one direct Body owner, not an orphan/shared/mapped
        # representation or opening/cut. Never infer source part provenance.
        import ifcopenshell
        model = ifcopenshell.open(str(path))
        for ident in list(kept):
            mesh = model.by_id(ident)
            inverses = model.get_inverse(mesh)
            reps = [i for i in inverses if i.is_a("IfcShapeRepresentation")]
            styles = [i for i in inverses if i.is_a("IfcStyledItem")]
            good = (len(reps)==1 and len(styles)<=1 and len(inverses)==len(reps)+len(styles)
                    and reps[0].RepresentationIdentifier=="Body"
                    and reps[0].RepresentationType=="Tessellation"
                    and mesh in reps[0].Items)
            if good:
                parents = list(model.get_inverse(reps[0]))
                good = (len(parents)==1 and parents[0].is_a("IfcProductDefinitionShape")
                        and reps[0] in parents[0].Representations)
            if good:
                owners = list(model.get_inverse(parents[0]))
                good = (len(owners)==1 and owners[0].is_a("IfcProduct")
                        and not owners[0].is_a("IfcFeatureElement")
                        and owners[0].Representation==parents[0])
            if not good:
                blockers[ident].add("NOT_UNIQUE_DIRECT_NONFEATURE_BODY")
                del kept[ident]
        with path.open("rb") as f:
            demand(hashlib.file_digest(f,"sha256").hexdigest()==expected_sha,
                   "input changed during semantic owner gate")
    return kept, blockers


def scan_ifc(path, witness_path=None):
    witnesses = iter(witness_records(witness_path)) if witness_path else None
    totals, plans, previous = Counter(), {}, b""
    face_ids = set()
    pending = next(witnesses,None) if witnesses is not None else None
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for line in f:
            digest.update(line)
            if b"=IFCTRIANGULATEDFACESET(" not in line or not line.startswith(b"#"):
                previous = line
                continue
            mesh = FACE.fullmatch(line)
            demand(mesh, "face set outside supported no-normal/no-PnIndex writer encoding")
            fid,lid = int(mesh.group(1)),int(mesh.group(2))
            points = POINT.fullmatch(previous)
            demand(points and int(points.group(1)) == lid and fid == lid+1,
                   "face set does not follow its writer point list")
            demand(fid not in face_ids, "duplicate face-set entity ID")
            face_ids.add(fid)
            coords = triples(points.group(2), NUMBER, micrometers)
            floats = triples(points.group(2), NUMBER, float)
            faces = triples(mesh.group(4), INDEX, int)
            demand(faces, "empty faceset")
            witness = None
            if pending is not None and pending[0] == fid:
                demand(pending[:2] == (fid,lid) and pending[3] == faces,
                       "pre-writer emitted-face sequence mismatch")
                witness = pending[2]
                pending = next(witnesses,None)
                totals["witnessed_face_sets"] += 1
            stats, selected = audit_set(coords,floats,faces,witness,
                                        allow_cleanup=mesh.group(3) == b"$")
            if witnesses is not None and stats["exact_decimal_zero"]:
                demand(witness is not None, "missing pre-writer witness for exact decimal zero")
                totals["witnessed_degenerate_face_sets"] += 1
            elif witness is not None:
                raise ValueError("unexpected witness for nondegenerate set (unsupported writer grid?)")
            totals.update(stats)
            totals["face_sets"] += 1
            if stats["exact_decimal_zero"]:
                totals["face_sets_with_exact_zero"] += 1
            if selected:
                plans[fid] = selected
            previous = line
    demand(totals["face_sets"] > 0, "no supported face sets")
    if witnesses is not None:
        demand(pending is None, "unexpected extra pre-writer witness")
    source_sha = digest.hexdigest()
    kept, blockers = inverse_gate(path,plans,source_sha)
    totals["held_inverse_reference"] += sum(len(plans[k]) for k in blockers)
    totals["hypothetical_faces_after_owner_gate"] += sum(map(len,kept.values()))
    totals["hypothetical_face_sets_after_owner_gate"] = len(kept)
    blocktypes = Counter(kind for values in blockers.values() for kind in values)
    return totals, kept, blocktypes, source_sha


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ifc",type=Path)
    p.add_argument("--witness",type=Path,help="isolated pre-writer witness STDERR")
    args = p.parse_args()
    totals, plans, blockers, source_sha = scan_ifc(args.ifc,args.witness)
    report = {"status":"research_only","witnessed":args.witness is not None,
              "source_sha256":source_sha,
              "counts":dict(sorted(totals.items())),
              "inverse_blocker_meshes_by_kind":dict(sorted(blockers.items())),
              "closure_or_native_surface_accuracy_certified":False,
              "source_scope":"pre-serialization converter vertices, not native Revit surface oracle"}
    report["ifc_modified"] = False
    report["promotion_held"] = "native source part provenance and independent shape validation not established"
    print(json.dumps(report,indent=2,sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError,OSError) as exc:
        sys.exit(f"M15 audit refused: {exc}")
