#!/usr/bin/env python3
"""Pinned public source-only urinal carrier and actual native plane/cylinder junction audit.

The Rust probe independently validates raw pointer field spans, reciprocal
edge/face/loop membership, and current owner body digests. This audit joins
that exact native identity to measured (not welded) local polygon edges,
source curve intervals and placed primitive coordinates. No IFC edits,
inferred solids, or standard quantities. No native reference export exists.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

import numpy as np

EPS = 1e-8  # feet, numerical source-to-mesh witness only, not decoder tolerance
PARAM_EPS = 1e-8
MM_PER_FOOT = 304.8
PIN = "5b2331579140cc621d23b5642d24b2b7bbb6727e26610156962909d725e44e6a"
ROOTS = (419137, 543319, 593903)
URINALS = (543319, 593903)
MAX_ROWS = 10_000
MAX_BYTES = 100 * 1024 * 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def finite_array(value, shape=None):
    a = np.asarray(value, dtype=float)
    require(np.isfinite(a).all() and (shape is None or a.shape == shape), "invalid source coordinates/shape")
    return a


def unique_rows(rows, key):
    result = {}
    for r in rows:
        k = key(r)
        require(k not in result, f"duplicate row {k}")
        result[k] = r
    return result


def key3(row):
    return row["root"], row["owner"], row["carrier"]


def key4(row):
    return key3(row) + (row["face"],)


def face_point(face, uv):
    p = face["surface_fields"]
    u, v = finite_array(uv, (2,))
    x, y = finite_array(p["m_xVec"], (3,)), finite_array(p["m_yVec"], (3,))
    if face["surface_class"] == "Plane":
        return finite_array(p["m_origin"], (3,)) + u * x + v * y
    require(face["surface_class"] == "CylSurf", "unsupported analytic carrier")
    r = float(p["m_radius"])
    require(math.isfinite(r) and r > EPS, "invalid cylinder radius")
    return finite_array(p["m_center"], (3,)) + r * (math.cos(u) * x + math.sin(u) * y) + v * finite_array(p["m_zVec"], (3,))


def mesh_arrays(mesh):
    v = finite_array(mesh["vertices"])
    t = np.asarray(mesh["triangles"])
    require(v.ndim == 2 and v.shape[1] == 3 and 0 < len(v) <= 10_000, "vertex shape/budget")
    require(t.ndim == 2 and t.shape[1] == 3 and np.issubdtype(t.dtype, np.integer) and 0 < len(t) <= 10_000,
            "triangle shape/type/budget")
    require(t.min() >= 0 and t.max() < len(v), "triangle index range")
    return v, t


def boundary(mesh):
    """Exact position identity within one face; no tolerance bin or coordinate motion."""
    v, t = mesh_arrays(mesh)
    all_edges = defaultdict(list)
    for tri in t:
        for i, j in zip(tri, [tri[1], tri[2], tri[0]]):
            a, b = tuple(v[i]), tuple(v[j])
            require(a != b, "zero-length face edge")
            all_edges[tuple(sorted((a, b)))].append((a, b))
    require(all(len(x) <= 2 and (len(x) == 1 or x[0] == x[1][::-1]) for x in all_edges.values()),
            "duplicate/misoriented face mesh edge")
    return np.asarray([x[0] for x in all_edges.values() if len(x) == 1], float).reshape(-1, 2, 3)


def opposite_shared(plane, cylinder):
    """A unique reciprocal numerical match; rejects competing or same-winding matches."""
    a, b = boundary(plane), boundary(cylinder)
    require(len(a) * len(b) <= 1_000_000, "boundary comparison budget")
    pairs, used = [], set()
    for seg in a:
        d = np.linalg.norm(b - seg[::-1], axis=2).max(axis=1)
        direct = np.linalg.norm(b - seg, axis=2).max(axis=1)
        require(not np.any(direct <= EPS), "same-winding shared segment")
        hits = np.flatnonzero(d <= EPS)
        require(len(hits) <= 1, "ambiguous shared segment")
        if len(hits):
            j = int(hits[0])
            require(j not in used, "competing shared segment")
            used.add(j)
            pairs.append((seg, b[j][::-1]))
    return pairs


def cylinder_frame(plane, cylinder):
    p, c = plane["surface_fields"], cylinder["surface_fields"]
    origin = finite_array(p["m_origin"], (3,))
    n = np.cross(finite_array(p["m_xVec"], (3,)), finite_array(p["m_yVec"], (3,)))
    require(np.linalg.norm(n) > EPS, "invalid plane normal")
    n /= np.linalg.norm(n)
    center = finite_array(c["m_center"], (3,))
    axes = finite_array([c["m_xVec"], c["m_yVec"], c["m_zVec"]], (3, 3))
    require(np.allclose(axes @ axes.T, np.eye(3), atol=1e-10, rtol=0), "nonorthonormal cylinder axes")
    radius = float(c["m_radius"])
    require(math.isfinite(radius) and radius > EPS, "invalid radius")
    return origin, n, center, axes, radius


def raw_edge(row_pair, plane, cylinder):
    p, c = sorted(row_pair, key=lambda r: r["surface_class"], reverse=True)
    require(p["surface_class"] == "Plane" and c["surface_class"] == "CylSurf", "wrong analytic pair")
    require(p["edge"] == c["edge"] and p["adjacent_faces"] == c["adjacent_faces"] and
            p["side"] in (0, 1) and c["side"] == 1 - p["side"] and
            p["adjacent_faces"][p["side"]] == p["face"] and c["adjacent_faces"][c["side"]] == c["face"] and
            p["face"] == plane["face"] and c["face"] == cylinder["face"], "not exact reciprocal native edge")
    require(p["endpoints"] == c["endpoints"] and p["interior"] == c["interior"] and len(p["endpoints"]) == 2,
            "conflicting native edge sample record")
    ss = [c["endpoints"][0], *c["interior"], c["endpoints"][1]]
    require(2 <= len(ss) <= 4098, "sample count/budget")
    uv = finite_array([s["uv"][c["side"]] for s in ss], (len(ss), 2))
    ca = finite_array([face_point(cylinder, s["uv"][c["side"]]) for s in ss], (len(ss), 3))
    pa = finite_array([face_point(plane, s["uv"][p["side"]]) for s in ss], (len(ss), 3))
    disagreement = float(np.linalg.norm(ca - pa, axis=1).max())
    require(disagreement <= EPS, "two-sided native sample mismatch")
    angular = float(np.ptp(uv[:, 0])) > PARAM_EPS
    param = uv[:, 0] if angular else uv[:, 1]
    require(np.all(np.diff(param) > 0) or np.all(np.diff(param) < 0), "nonmonotonic source edge interval")
    require(not angular or float(np.ptp(param)) < 2 * math.pi - PARAM_EPS, "periodic edge interval ambiguous")
    return {"id": c["edge"], "uv": uv, "param": param, "angular": angular, "disagreement_ft": disagreement,
            "samples": len(ss)}


def assignment(seg, native_edge, frame):
    o, n, C, axes, radius = frame
    a = finite_array(seg, (2, 3))
    delta = (a - C) @ axes.T
    x, y, z = delta.T
    if np.max(np.abs(np.hypot(x, y) - radius)) > EPS or np.max(np.abs((a - o) @ n)) > EPS:
        return None
    uv = native_edge["uv"]
    theta = np.arctan2(y, x)
    mid = float(uv[0, 0] + uv[-1, 0]) / 2
    u = theta + np.round((mid - theta) / (2 * math.pi)) * 2 * math.pi
    if native_edge["angular"]:
        tt = u
    else:
        if np.max(np.abs(u - uv[0, 0])) > PARAM_EPS:
            return None
        tt = z
    p = native_edge["param"]
    if float(tt.min()) < float(p.min()) - PARAM_EPS or float(tt.max()) > float(p.max()) + PARAM_EPS:
        return None
    if abs(float(tt[1] - tt[0])) <= PARAM_EPS:
        return None
    return tt


def interval_error(intervals, param):
    """Maximum endpoint/gap/overlap mismatch of complete source interval partition."""
    require(intervals, "missing native edge coverage")
    seq = sorted((min(x), max(x)) for x in intervals)
    return float(max(abs(seq[0][0] - min(param)), abs(seq[-1][1] - max(param)),
                     max((abs(a[1] - b[0]) for a, b in zip(seq, seq[1:])), default=0.0)))


def chord_bound(seg, mate, native_edge, param, frame):
    """Analytic affine circular arc upper bound with numeric endpoint slack.

    For a non-axis-parallel plane the cylinder intersection is P+A cos(u)+B sin(u).
    The unit circular arc's max distance to the chord for span <= pi is
    1-cos(span/2); the operator norm of [A B] bounds its affine image. Add
    actual endpoint deviation from the analytic curve on both faces. This
    numerical geometric bound is not machine-directed rounding or native IFC
    body fidelity.
    """
    o, n, C, axes, r = frame
    seg, mate = finite_array(seg, (2, 3)), finite_array(mate, (2, 3))
    X, Y, Z = axes
    if not native_edge["angular"]:
        u = float(native_edge["uv"][0, 0])
        endpoints = np.array([C + r * (math.cos(u) * X + math.sin(u) * Y) + v * Z for v in param])
        require(np.max(np.abs((endpoints - o) @ n)) <= EPS, "generator not on plane")
        sag = 0.0
    else:
        nz = float(n @ Z)
        require(abs(nz) > 1e-8, "axis-parallel plane with angular edge")
        a = r * (X - (float(n @ X) / nz) * Z)
        b = r * (Y - (float(n @ Y) / nz) * Z)
        center = C - (float(n @ (C - o)) / nz) * Z
        du = abs(float(param[1] - param[0]))
        require(du <= math.pi, "angular chord span exceeds pi")
        endpoints = np.array([center + a * math.cos(u) + b * math.sin(u) for u in param])
        opnorm = float(np.linalg.norm(np.column_stack((a, b)), ord=2))
        sag = opnorm * 2 * math.sin(du / 4) ** 2
    slack = max(float(np.linalg.norm(seg - endpoints, axis=1).max()),
                float(np.linalg.norm(mate - endpoints, axis=1).max()))
    require(slack <= EPS, "chord endpoint not on analytic intersection")
    return (sag * (1.0 + 1e-12) + slack) * MM_PER_FOOT


def paired_junctions(rows, faces, local):
    edges = defaultdict(list)
    for row in rows:
        if row["kind"] == "face_edge":
            edges[key3(row) + (row["edge"],)].append(row)
    grouped = defaultdict(list)
    for k, rs in edges.items():
        require(len(rs) == 2, "not exactly two reciprocal source edge incidences")
        if {r["surface_class"] for r in rs} == {"Plane", "CylSurf"}:
            p = next(r for r in rs if r["surface_class"] == "Plane")
            c = next(r for r in rs if r["surface_class"] == "CylSurf")
            grouped[k[:3] + (p["face"], c["face"])].append(rs)
    result = defaultdict(Counter)
    for k, rows_per_edge in grouped.items():
        root = k[0]
        pf, cf = k[:3] + (k[3],), k[:3] + (k[4],)
        frame = cylinder_frame(faces[pf], faces[cf])
        proofs = [raw_edge(rs, faces[pf], faces[cf]) for rs in rows_per_edge]
        require(len({x["id"] for x in proofs}) == len(proofs), "duplicate native edge")
        require(len(local[pf]) == 1 and len(local[cf]) == 1, "ambiguous source face tessellation parts")
        pairs = opposite_shared(local[pf][0]["mesh"], local[cf][0]["mesh"])
        intervals = defaultdict(list)
        for seg, mate in pairs:
            hits = [(edge, t) for edge in proofs if (t := assignment(seg, edge, frame)) is not None]
            require(len(hits) == 1, "missing or ambiguous saved edge interval")
            edge, t = hits[0]
            # A separate assignment must agree on the mate; no stronger coordinate welding.
            t2 = assignment(mate, edge, frame)
            require(t2 is not None and np.max(np.abs(t - t2)) <= PARAM_EPS, "mate parameter mismatch")
            intervals[edge["id"]].append(t)
            st = result[root]
            st["matched_opposite_segments"] += 1
            st["max_numeric_analytic_chord_bound_mm"] = max(st["max_numeric_analytic_chord_bound_mm"],
                                                         chord_bound(seg, mate, edge, t, frame))
        for edge in proofs:
            err = interval_error(intervals[edge["id"]], edge["param"])
            require(err <= PARAM_EPS, "native edge interval has missing/overlapping mesh support")
            st = result[root]
            st["complete_native_plane_cylinder_edges"] += 1
            st["raw_native_edge_samples"] += edge["samples"]
            st["max_native_two_side_sample_gap_mm"] = max(st["max_native_two_side_sample_gap_mm"],
                                                          edge["disagreement_ft"] * MM_PER_FOOT)
            st["max_coverage_param_residual"] = max(st["max_coverage_param_residual"], err)
    return result


def placement(local_rows, placed, selections):
    result = defaultdict(Counter)
    used = set()
    for r in local_rows:
        k = key3(r) + (r["tag"],)
        require(k not in used, "duplicate local face/tag/part")
        used.add(k)
        p = placed[k]
        M = finite_array(selections[key3(r)]["world_transform"], (4, 4))
        A = M[:3, :3]
        require(np.allclose(A.T @ A, np.eye(3), atol=1e-10, rtol=0) and np.array_equal(M[3], [0, 0, 0, 1]),
                "not rigid affine source placement")
        v, t = mesh_arrays(r["mesh"])
        pv, pt = mesh_arrays(p)
        t_expected = t if np.linalg.det(A) > 0 else t[:, [0, 2, 1]]
        require(np.array_equal(t_expected, pt) and v.shape == pv.shape, "placed triangle sequence mismatch")
        residual = float(np.linalg.norm(v @ A.T + M[:3, 3] - pv, axis=1).max())
        require(residual <= EPS, "placed coordinate mismatch")
        st = result[k[0]]
        st["placed_face_parts"] += 1
        st["placed_triangles"] += len(t)
        st["max_rigid_placement_residual_mm"] = max(st["max_rigid_placement_residual_mm"], residual * MM_PER_FOOT)
    require(used == set(placed), "placed source primitives unaccounted")
    return result


def validate_carrier_rows(rows, carriers, faces):
    """Independent census of the raw-probe reciprocal loop/edge claims."""
    loops = unique_rows([r for r in rows if r["kind"] == "loop"],
                        lambda r: key4(r) + (r["loop"],))
    all_edges = defaultdict(list)
    all_face_edges = unique_rows([r for r in rows if r["kind"] == "face_edge"],
                                lambda r: key4(r) + (r["edge"],))
    used = set()
    for k, r in loops.items():
        seq = r["edges"]
        require(seq and len(seq) == len(set(seq)), "invalid native loop sequence")
        for i, edge in enumerate(seq):
            ek = k[:4] + (edge,)
            require(ek not in used and ek in all_face_edges, "missing/duplicate source edge in loop")
            used.add(ek)
            er = all_face_edges[ek]
            require(er["loop"] == k[4] and er["next"] == (seq[i+1] if i+1 < len(seq) else k[4]),
                    "source loop successor mismatch")
            require(er["tag"] == faces[k[:4]]["tag"] and er["surface_class"] == faces[k[:4]]["surface_class"],
                    "native edge face metadata mismatch")
            all_edges[key3(er) + (edge,)].append(er)
    require(used == set(all_face_edges), "unaccounted native edge incidence")
    edge_classes = defaultdict(dict)
    for k, rs in all_edges.items():
        require(len(rs) == 2, "native edge not two-face reciprocal")
        a, b = rs
        require(a["face"] != b["face"] and a["side"] in (0,1) and a["side"] == 1-b["side"] and
                a["adjacent_faces"] == b["adjacent_faces"] and
                a["adjacent_faces"][a["side"]] == a["face"] and
                b["adjacent_faces"][b["side"]] == b["face"], "invalid reciprocal native edge")
        require(a["endpoints"] == b["endpoints"] and a["interior"] == b["interior"], "native edge sample mismatch")
        edge_classes[key3(a)][str(a["edge"])] = " / ".join(sorted((a["surface_class"], b["surface_class"])))
    for k, r in carriers.items():
        contained_faces = {str(fk[3]): f["tag"] for fk,f in faces.items() if fk[:3] == k}
        if r["kind"] == "empty_carrier_proof":
            require(not contained_faces and not edge_classes[k], "empty carrier has graph faces/edges")
        else:
            require(r.get("complete_geometry_edge_list") is True and contained_faces == r["tags"] and
                    r["edge_classes"] == edge_classes[k] and r["class_pairs"] == dict(Counter(edge_classes[k].values())) and
                    r["edges"] == len(edge_classes[k]) and
                    r["loops"] == sum(1 for lk in loops if lk[:3] == k), "native carrier census mismatch")


def pinned_baseline(path):
    """Check exact known public export marker and direct fallback representation.

    The source-only witness is not a comparison with a trusted native IFC.
    """
    expected = "c04015106fea368a2f434d4ee6c7b6af0f16dd4183e182dd369af3e2586eaeac"
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    require(digest == expected, "not pinned M17 Autodesk baseline")
    import ifcopenshell
    model = ifcopenshell.open(str(path))
    projects = model.by_type("IfcProject")
    require(len(projects) == 1 and projects[0].UnitsInContext is not None, "missing project units")
    length_units = [u for u in projects[0].UnitsInContext.Units if getattr(u,"UnitType",None) == "LENGTHUNIT"]
    require(len(length_units) == 1 and length_units[0].is_a("IfcSIUnit") and
            length_units[0].Name == "METRE" and length_units[0].Prefix is None,
            "expected exact project SI metre length units")
    rows = {}
    for root in ROOTS:
        hit = [e for e in model.by_type("IfcElement") if e.Tag == str(root)]
        require(len(hit) == 1, "missing or ambiguous emitted element tag")
        e = hit[0]
        pset = [rel.RelatingPropertyDefinition for rel in e.IsDefinedBy
                if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.is_a("IfcPropertySet")
                and rel.RelatingPropertyDefinition.Name == "RvtElementRecordGeometry"]
        require(len(pset) == 1, "missing or duplicate direct record geometry properties")
        props = {p.Name: p.NominalValue.wrappedValue for p in pset[0].HasProperties
                 if p.is_a("IfcPropertySingleValue") and p.NominalValue is not None}
        rr = [s for s in e.Representation.Representations if s.RepresentationIdentifier == "Body"]
        require(len(rr) == 1 and len(rr[0].Items) == 1, "ambiguous emitted Body")
        item = rr[0].Items[0]
        result = {"ifc_class": e.is_a(), "body_source": props.get("BodySource"),
                  "representation_type": rr[0].RepresentationType, "body_item": item.is_a()}
        if root in URINALS:
            require(e.is_a("IfcFlowTerminal") and props.get("BodySource") == "partition_element_record_bbox" and
                    props.get("SavedMeshRefusal") == "collapsed ruled profile outside the measured duct fittings" and
                    rr[0].RepresentationType == "SweptSolid" and item.is_a("IfcExtrudedAreaSolid") and
                    item.SweptArea.is_a("IfcRectangleProfileDef"), "expected actual urinal box fallback absent")
            result["refusal"] = props["SavedMeshRefusal"]
            result["rectangle_profile_and_depth"] = [item.SweptArea.XDim,item.SweptArea.YDim,item.Depth]
        else:
            require(e.is_a("IfcDuctFitting") and props.get("BodySource") == "saved_graphics_mesh" and
                    not props.get("SavedMeshRefusal"), "expected admitted duct fitting control absent")
        rows[str(root)] = result
    return {"ifc_sha256": digest, "length_unit": "m", "elements": rows, "reference_geometry_accuracy_certified": False}


def read_rows(path):
    require(path.stat().st_size <= MAX_BYTES, "probe file budget")
    rows = []
    with path.open() as inp:
        for line in inp:
            require(len(rows) < MAX_ROWS, "probe row budget")
            rows.append(json.loads(line))
    return rows


def audit(rows):
    source = [r for r in rows if r["kind"] == "source"]
    require(len(source) == 1 and source[0]["source_sha256"] == PIN and
            source[0]["bytes"] == 30797824 and source[0]["saved"] == source[0]["layout"] == 2023,
            "unpinned native source")
    roots = unique_rows([r for r in rows if r["kind"] == "root"], lambda r: r["root"])
    require(set(roots) == set(ROOTS), "wrong source root set")
    sel = unique_rows([r for r in rows if r["kind"] == "selection"], key3)
    carriers = unique_rows([r for r in rows if r["kind"] in ("carrier_proof", "empty_carrier_proof")], key3)
    require(set(sel) == set(carriers) and not any(r["kind"] == "carrier_refusal" for r in rows),
            "incomplete selected carrier proof")
    require(all(not s["hidden"] and not s["filtered"] and s["class"] == "Geometry" for s in sel.values()),
            "unqualified selected geometry occurrence")
    for k, s in sel.items():
        require(s["owner_sha256"] == carriers[k]["owner_sha256"], "source owner digest mismatch")
    faces = unique_rows([r for r in rows if r["kind"] == "face"], key4)
    local = defaultdict(list)
    for r in rows:
        if r["kind"] == "local_face":
            local[key4(r)].append(r)
    require(set(local) == set(faces) and all(len(x) == 1 and x[0]["part"] == 0 for x in local.values()),
            "incomplete source local face coverage")
    for k, f in faces.items():
        require(f["refusal"] is None and f["parts"] == 1 and f["triangles"] == len(local[k][0]["mesh"]["triangles"]),
                "local face refusal or triangle census mismatch")
    validate_carrier_rows(rows, carriers, faces)
    placed = unique_rows([r for r in rows if r["kind"] == "placed_primitive"], lambda r: key3(r) + (r["tag"],))
    placement_metrics = placement([r for r in rows if r["kind"] == "local_face"], placed, sel)
    junction_metrics = paired_junctions(rows, faces, local)
    by_root = {}
    for root, rr in sorted(roots.items()):
        require(not rr["diagnostics"] and not rr["decoded_diagnostics"] and rr["unbounded_faces"] == 0 and rr["collapsed_profile"],
                "unexpected root decode")
        metrics = Counter()
        pair_counts = Counter()
        for k, c in carriers.items():
            if k[0] != root:
                continue
            if c["kind"] == "empty_carrier_proof":
                require({f["field"] for f in c["fields"]} == {"m_pFaces", "m_pEdges", "m_sharedSurfInfo"} and
                        all(f["raw_count"] == 0 and f["span"][1] - f["span"][0] == 4 for f in c["fields"]),
                        "unproven empty carrier")
                metrics["exact_empty_carriers"] += 1
            else:
                require(c["native_graph_reciprocal_closed"] and c["reciprocal_edges"] == c["edges"] and
                        c["native_boundary_edges"] == c["external_carrier_edges"] == c["mismatched_edges"] == 0,
                        "nonreciprocal native carrier")
                require(c["refused_face_meshes"] == 0 and c["local_parts"] == c["faces"], "carrier face decode refusal")
                metrics["nonempty_native_carriers"] += 1
                for k2 in ("faces", "loops", "reciprocal_edges", "local_triangles"):
                    metrics[k2] += c[k2]
                pair_counts.update(c["class_pairs"])
        require(metrics["nonempty_native_carriers"] + metrics["exact_empty_carriers"] == rr["selected_carriers"] and
                metrics["faces"] == rr["decoded_primitives"] == placement_metrics[root]["placed_face_parts"] and
                metrics["local_triangles"] == rr["decoded_triangles"] == placement_metrics[root]["placed_triangles"],
                "root placement/mesh census mismatch")
        require(junction_metrics[root]["complete_native_plane_cylinder_edges"] == pair_counts["CylSurf / Plane"],
                "incomplete native plane/cylinder junction coverage")
        by_root[str(root)] = {**metrics, **placement_metrics[root], **junction_metrics[root], "native_edge_class_pairs": dict(pair_counts),
                              "reference_geometry_accuracy_certified": False, "solid_or_qto_certified": False}
    return {"source": source[0], "roots": by_root, "source_only": True,
            "geometry_modified": False, "default_decoder_changed": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("probe", type=Path)
    p.add_argument("--baseline", type=Path, help="optional pinned actual generated IFC, not native reference")
    args = p.parse_args()
    report = audit(read_rows(args.probe))
    if args.baseline is not None:
        report["generated_baseline"] = pinned_baseline(args.baseline)
    report["probe_sha256"] = hashlib.sha256(args.probe.read_bytes()).hexdigest()
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
