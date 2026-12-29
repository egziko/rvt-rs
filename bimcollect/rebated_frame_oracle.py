#!/usr/bin/env python3
"""Independent reference-IFC geometry oracle for recovered rebated frames.

Usage: python bimcollect/rebated_frame_oracle.py reference.ifc takeoff.json

The candidate supplies only element identities and recovered values, never a
geometry-selection axis, target area or target dimensions. The reference
IfcDoor's own OverallWidth/OverallHeight select a whole vertical frame
component, and the reference geometry's end-cap/flange topology establishes
the smaller insertion face. The reference Qto is checked separately.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import ifcopenshell.util.unit
import numpy as np

METHOD = "native_rebated_frame_insertion_face_and_flange"
TOL = 0.0002  # 0.2 mm, measured geometry agreement
PLANE = 0.000001
WELD = 0.0000003


def near(a, b, tol=TOL):
    return bool(np.all(np.abs(np.asarray(a) - np.asarray(b)) <= tol))


def components(vertices, triangles):
    """Use welded connectivity, not assumptions about IFC representation."""
    if len(vertices) > 20000 or len(triangles) > 40000:
        return []
    if not np.all(np.isfinite(vertices)):
        return []
    _, index, inverse = np.unique(
        np.round(vertices / WELD), axis=0, return_index=True, return_inverse=True
    )
    parent = list(range(len(index)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    welded = inverse[triangles]
    for a, b, c in welded:
        ra = root(a)
        parent[root(b)] = ra
        parent[root(c)] = ra
    groups = defaultdict(list)
    for triangle in welded:
        groups[root(triangle[0])].append(triangle)
    return [(vertices[index], np.asarray(value)) for value in groups.values()]


def planar_face(vertices, triangles, y):
    # Select reference triangles parallel to the local XZ plane.
    triangles = triangles[np.all(np.abs(vertices[triangles, 1] - y) <= PLANE, axis=1)]
    projection = vertices[triangles][:, :, [0, 2]]
    if not len(projection):
        return None
    a, b = projection[:, 1] - projection[:, 0], projection[:, 2] - projection[:, 0]
    signed = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    valid = np.abs(signed) > 1e-10
    projection, signed = projection[valid], signed[valid]
    if not len(projection) or not np.all(np.sign(signed) == np.sign(signed[0])):
        return None
    lo, hi = projection.min((0, 1)), projection.max((0, 1))
    points = projection.reshape(-1, 2)
    corners = [lo, [lo[0], hi[1]], [hi[0], lo[1]], hi]
    if not all(np.any(np.max(np.abs(points - p), axis=1) <= TOL) for p in corners):
        return None
    interior = np.unique(np.round(points, 6), axis=0)
    interior = interior[
        np.all(np.abs(interior - lo) > TOL, axis=1)
        & np.all(np.abs(interior - hi) > TOL, axis=1)
    ]
    return lo, hi, abs(signed.sum()) / 2, np.sign(signed[0]), interior, projection


def body_insertion_face(vertices, triangles, overall):
    proposals = []
    for verts, tris in components(vertices, triangles):
        points = verts[tris.ravel()]
        low, high = points.min(0), points.max(0)
        dims = high - low
        if not near(dims[[0, 2]], overall) or dims[1] < TOL:
            continue
        a, b = planar_face(verts, tris, low[1]), planar_face(verts, tris, high[1])
        if not a or not b:
            continue
        if a[0][0] < b[0][0]:
            a, b = b, a
        sl, sh, sa, ss, si, _ = a
        ll, lh, la, ls, li, _ = b
        if ss == ls:
            continue
        gap = sl[0] - ll[0]
        if gap <= TOL or not near([lh[0] - sh[0], lh[1] - sh[1], ll[1] - sl[1]], [gap, gap, 0]):
            continue
        if len(si) < 4 or len(si) != len(li):
            continue
        if not all(np.any(np.max(np.abs(li - p), axis=1) <= TOL) for p in si):
            continue
        width, height = sh - sl
        large = lh - ll
        band = np.prod(large) - width * height
        if band <= 0 or not near(la - sa, band, max(1e-6, band * 0.001)):
            continue
        # An independent intermediate face must be the actual U-shaped band.
        levels = np.unique(np.round(points[:, 1], 6))
        if len(levels) > 256:
            continue
        strips = []
        for level in levels:
            if level <= low[1] + TOL or level >= high[1] - TOL:
                continue
            face = planar_face(verts, tris, level)
            if not face:
                continue
            flo, fhi, fa, fs, _, projection = face
            if fs != ss or not near(flo, ll) or not near(fhi, lh):
                continue
            if not near(fa, band, max(1e-6, band * .001)):
                continue
            if not all(
                np.all(t[:, 0] <= sl[0] + TOL)
                or np.all(t[:, 0] >= sh[0] - TOL)
                or np.all(t[:, 1] >= sh[1] - TOL)
                for t in projection
            ):
                continue
            strips.append(level)
        if len(strips) == 1:
            proposals.append({"Width": float(width), "Height": float(height), "Area": float(width * height)})
    return proposals[0] if len(proposals) == 1 else None


def audit(reference_path, report_path):
    with open(report_path, encoding="utf-8") as fp:
        report = json.load(fp)
    groups = defaultdict(list)
    for row in report.get("recovered_quantities", []):
        if row.get("method") == METHOD:
            groups[row["element_id"]].append(row)
    if not groups:
        return {"doors": 0, "geometry_verified": 0, "qto_verified": 0, "failures": []}
    reference = ifcopenshell.open(reference_path)
    scale = ifcopenshell.util.unit.calculate_unit_scale(reference)
    owners = defaultdict(list)
    for door in reference.by_type("IfcDoor"):
        owners[door.Tag].append(door)
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, False)
    counts = Counter()
    failures = []
    units = {"Width": "m", "Height": "m", "Area": "m2"}
    for tag, rows in groups.items():
        counts["doors"] += 1
        if len(rows) != 3 or {r["field"] for r in rows} != set(units):
            failures.append([tag, "ambiguous report rows"])
            continue
        candidates = {r["field"]: r["value"] for r in rows}
        if any(r.get("unit") != units[r["field"]] or r["value"] <= 0 or not math.isfinite(r["value"]) for r in rows):
            failures.append([tag, "invalid candidate values"])
            continue
        if len(owners[tag]) != 1:
            failures.append([tag, "reference element absent or nonunique"])
            continue
        door = owners[tag][0]
        if not door.OverallWidth or not door.OverallHeight:
            failures.append([tag, "reference overall dimension unavailable"])
            continue
        try:
            shape = ifcopenshell.geom.create_shape(settings, door)
            vertices = np.asarray(shape.geometry.verts).reshape(-1, 3)
            triangles = np.asarray(shape.geometry.faces).reshape(-1, 3)
            proof = body_insertion_face(vertices, triangles, [door.OverallWidth * scale, door.OverallHeight * scale])
        except Exception as exc:
            failures.append([tag, f"reference geometry unavailable: {type(exc).__name__}"])
            continue
        if not proof:
            failures.append([tag, "reference insertion face not proven"])
            continue
        if all(near(candidates[k], proof[k], max(5e-6, abs(proof[k]) * .01)) for k in units):
            counts["geometry_verified"] += 1
        else:
            failures.append([tag, "candidate contradicts independent geometry", candidates, proof])
        qto = ifcopenshell.util.element.get_psets(door, qtos_only=True).get("Qto_DoorBaseQuantities", {})
        if all(k in qto for k in units):
            qto_si = {k: qto[k] * scale if k != "Area" else qto[k] for k in units}
            # Area units can differ from length units (e.g., mm and m²).
            area_scale=ifcopenshell.util.unit.calculate_unit_scale(reference, "AREAUNIT")
            qto_si["Area"] *= area_scale
            if all(near(candidates[k], qto_si[k], max(5e-6, abs(qto_si[k]) * .01)) for k in units):
                counts["qto_verified"] += 1
            else:
                failures.append([tag, "reference Qto mismatch", candidates, qto_si])
        else:
            failures.append([tag, "reference Qto absent"])
    return {"doors": counts["doors"], "geometry_verified": counts["geometry_verified"], "qto_verified": counts["qto_verified"], "failures": failures}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("reference")
    p.add_argument("report")
    args = p.parse_args()
    result = audit(args.reference, args.report)
    print(json.dumps(result, indent=2))
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
