#!/usr/bin/env python3
"""Independent exact IFC circular-profile witness for M8 roofing recoveries."""
import argparse
import json
import math

from quantity_oracle import DIMENSIONS, dimensional_qtos, project_units, scale

METHOD = "revit2024_native_equal_disjoint_circular_roofing_mesh_profile_area"
KEY = ("Qto_CoveringBaseQuantities", "GrossArea")


def exact_half_circle_profile(points, arcs):
    """Two complementary IFC ArcIndex semicircles prove an unvoided circle."""
    if len(points) != 4 or any(len(p) != 2 or not all(math.isfinite(x) for x in p) for p in points):
        return None
    if len(arcs) != 2 or any(len(a) != 3 for a in arcs):
        return None
    a, b = arcs
    if a[-1] != b[0] or b[-1] != a[0] or set(a + b) != {1, 2, 3, 4}:
        return None
    p, q, r = [points[i - 1] for i in a]
    s = points[b[1] - 1]
    cx, cy = [(x + y) / 2 for x, y in zip(p, r)]
    radius = math.dist(p, r) / 2
    if not math.isfinite(radius) or radius <= 0:
        return None
    centre = (cx, cy)
    if not all(math.isclose(math.dist(x, centre), radius, rel_tol=1e-8) for x in [p, q, r, s]):
        return None
    # The two arcs traverse opposite half-planes; a repeated half circle is
    # not an analytic full disk. The middle points need not be 90-degree points.
    u = (r[0] - p[0], r[1] - p[1])
    cross = lambda x: u[0] * (x[1] - p[1]) - u[1] * (x[0] - p[0])
    if cross(q) * cross(s) >= 0 or min(abs(cross(q)), abs(cross(s))) <= 1e-8 * radius**2:
        return None
    return centre, radius


def direction(entity, default):
    if entity is None:
        return default
    v = tuple(entity.DirectionRatios)
    length = math.hypot(*v)
    if len(v) != 3 or not math.isfinite(length) or length <= 0:
        return None
    return tuple(x / length for x in v)


def reference_geometry_area(entity, units):
    try:
        if (entity.is_a() != "IfcCovering" or entity.PredefinedType != "ROOFING"
                or entity.HasOpenings):
            return None
        bodies = [r for r in entity.Representation.Representations
                  if r.RepresentationIdentifier == "Body"]
        if len(bodies) != 1 or not 2 <= len(bodies[0].Items) <= 16:
            return None
        factor = scale(units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if factor is None or factor <= 0:
            return None
        profiles = []
        for item in bodies[0].Items:
            if item.is_a() != "IfcExtrudedAreaSolid" or item.SweptArea.is_a() != "IfcArbitraryClosedProfileDef":
                return None
            curve = item.SweptArea.OuterCurve
            if curve.is_a() != "IfcIndexedPolyCurve" or any(s.is_a() != "IfcArcIndex" for s in curve.Segments):
                return None
            profile = exact_half_circle_profile(curve.Points.CoordList,
                                                [tuple(s.wrappedValue) for s in curve.Segments])
            if profile is None:
                return None
            (cx, cy), radius = profile
            pos = item.Position
            axis = direction(pos.Axis, (0., 0., 1.))
            extrusion = direction(item.ExtrudedDirection, None)
            x = direction(pos.RefDirection, (1., 0., 0.))
            if axis is None or extrusion is None or x is None:
                return None
            if max(abs(axis[0]), abs(axis[1]), abs(extrusion[0]), abs(extrusion[1]), abs(x[2])) > 1e-8:
                return None
            if item.Depth <= 0 or not math.isfinite(item.Depth):
                return None
            y = (-axis[2] * x[1], axis[2] * x[0])
            loc = pos.Location.Coordinates
            if len(loc) != 3 or not all(math.isfinite(v) for v in loc):
                return None
            centre = (loc[0] + cx*x[0] + cy*y[0], loc[1] + cx*x[1] + cy*y[1])
            z = loc[2] + item.Depth * axis[2] * extrusion[2]
            span = (min(loc[2], z), max(loc[2], z))
            for pc, pr, ps in profiles:
                if not math.isclose(radius, pr, rel_tol=1e-8):
                    return None
                if not (math.dist(centre, pc) > radius + pr or ps[1] < span[0] or span[1] < ps[0]):
                    return None
            profiles.append((centre, radius, span))
        area = math.pi * (profiles[0][1] * factor)**2
        return area if math.isfinite(area) and area > 0 else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError, IndexError):
        return None


def audit(reference, report):
    import ifcopenshell
    model = ifcopenshell.open(reference)
    units = project_units(model)
    rows = [r for r in json.load(open(report, encoding="utf8")).get("recovered_quantities", [])
            if r.get("method") == METHOD]
    failures = []
    results = []
    for row in rows:
        try:
            entity = model.by_guid(row["ifc_global_id"])
            area = reference_geometry_area(entity, units)
            values, units_by_key, unresolved = dimensional_qtos(entity, units)
            qto = values.get(KEY)
            value = row["value"]
            if (row["field"] != KEY[1] or row["qto_set"] != KEY[0] or row["unit"] != "m2"
                    or row.get("ifc_class") != "IFCCOVERING" or str(entity.Tag) != str(row["element_id"])
                    or not isinstance(value, (int,float)) or not math.isfinite(value) or value <= 0
                    or area is None or qto is None or units_by_key.get(KEY) != "m2" or KEY in unresolved):
                raise ValueError("reference identity/unit/geometry unavailable")
            geom_error = abs(value/area - 1.)
            qto_error = abs(value/qto - 1.)
            if geom_error > 1e-4 or qto_error > 0.01:
                raise ValueError(f"geometry mismatch {geom_error}, explicit reference mismatch {qto_error}")
            results.append({"element_id": row["element_id"], "geometry_relative_error": geom_error,
                            "reference_relative_error": qto_error})
        except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError, KeyError) as exc:
            failures.append({"element_id": row.get("element_id"), "reason": str(exc)})
    return {"checked": len(rows), "geometry_verified": len(results), "failures": failures,
            "worst_geometry_relative_error": max((r["geometry_relative_error"] for r in results), default=0.),
            "worst_reference_relative_error": max((r["reference_relative_error"] for r in results), default=0.),
            "results": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference")
    p.add_argument("takeoff")
    args = p.parse_args()
    result = audit(args.reference, args.takeoff)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["failures"]))
