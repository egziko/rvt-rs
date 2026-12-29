"""Independent analytic reference volume for a full circular IfcSpace prism.

Revit 2024 turning-space exports use two exact IfcArcIndex semicircle
segments of one unvoided profile. The reference body, not its Qto,
type name, generated IFC or candidate dimensions, determines volume.
"""
import argparse
import json
import math

from quantity_oracle import DIMENSIONS, dimensional_qtos, finite_number, project_units, scale
from room_prism_oracle import _room_body

METHOD = "native_family_space_closed_circular_prism_mesh_volume"
GROSS_METHOD = "revit_2024_native_family_space_unvoided_circular_profile_gross_volume"
GROSS_KEY = ("Qto_SpaceBaseQuantities", "GrossVolume")


def _radius_for_two_arcs(curve):
    if (
        not curve.is_a("IfcIndexedPolyCurve")
        or curve.SelfIntersect is not False
        or not curve.Points.is_a("IfcCartesianPointList2D")
        or len(curve.Points.CoordList) != 4
        or len(curve.Segments or ()) != 2
        or not all(segment.is_a("IfcArcIndex") for segment in curve.Segments)
    ):
        return None
    points = tuple(curve.Points.CoordList)
    if not all(len(p) == 2 and all(finite_number(v) for v in p) for p in points):
        return None
    first, second = (tuple(segment.wrappedValue) for segment in curve.Segments)
    if (
        len(first) != 3 or len(second) != 3
        or first[2] != second[0] or second[2] != first[0]
        or set((*first, *second)) != {1, 2, 3, 4}
        or len(set(first)) != 3 or len(set(second)) != 3
    ):
        return None
    p0, p1, p2, p3 = (points[i - 1] for i in (*first, second[1]))
    if len({p0, p1, p2, p3}) != 4:
        return None
    u, v, w = (tuple(p[k] - p0[k] for k in range(2)) for p in (p1, p2, p3))
    cross = lambda a, b: a[0] * b[1] - a[1] * b[0]
    norm2 = lambda a: a[0] ** 2 + a[1] ** 2
    scale2 = max(norm2(u), norm2(v), norm2(w))
    determinant = 2 * cross(u, v)
    if not math.isfinite(scale2) or scale2 <= 0 or abs(determinant) <= 1e-8 * scale2:
        return None
    # Two arcs must traverse opposite sides of their shared chord; if both
    # intermediate points lie on the same side, the curve can double back.
    if cross(v, u) * cross(v, w) >= 0:
        return None
    centre = (
        (norm2(u)*v[1] - norm2(v)*u[1]) / determinant,
        (u[0]*norm2(v) - v[0]*norm2(u)) / determinant,
    )
    radius = math.hypot(*centre)
    if not finite_number(radius) or radius <= 0:
        return None
    if not all(
        math.isclose(math.hypot(p[0] - centre[0], p[1] - centre[1]), radius,
                     rel_tol=1e-8, abs_tol=1e-10)
        for p in (u, v, w)
    ):
        return None
    return radius


def reference_circular_space_prism_volume(element, units):
    """Compute true analytic circle volume in m³ or return None.

    _room_body independently confirms a unique, rigid horizontal extrusion
    (direct or one unit-scale mapped shape), positive depth and no openings.
    An actual IfcCircleProfileDef or two complementary co-circular arcs are
    accepted; arbitrary curved or faceted boundaries are not guessed.
    """
    if element.is_a() != "IfcSpace":
        return None
    try:
        factor = scale(units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        body = _room_body(element)
        if factor is None or body is None:
            return None
        profile = body.SweptArea
        if profile.ProfileType != "AREA":
            return None
        if profile.is_a() == "IfcCircleProfileDef":
            radius = profile.Radius
        elif profile.is_a() == "IfcArbitraryClosedProfileDef":
            radius = _radius_for_two_arcs(profile.OuterCurve)
        else:
            return None
        if not finite_number(radius) or radius <= 0:
            return None
        volume = math.pi * (radius * factor) ** 2 * (body.Depth * factor)
        return volume if math.isfinite(volume) and volume > 0 else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        return None


def audit(reference, report):
    import ifcopenshell
    ref = ifcopenshell.open(reference)
    units = project_units(ref)
    spaces = {e.GlobalId: e for e in ref.by_type("IfcSpace")}
    with open(report, encoding="utf-8") as stream:
        rows = json.load(stream).get("recovered_quantities", [])
    rows = [r for r in rows if r.get("method") in (METHOD, GROSS_METHOD)]
    verified = 0
    gross_verified = 0
    worst = 0.0
    gross_worst = 0.0
    failures = []
    seen = set()
    for row in rows:
        guid = row.get("ifc_global_id")
        gross = row["method"] == GROSS_METHOD
        field = "GrossVolume" if gross else "NetVolume"
        if (guid, field) in seen or row.get("field") != field or row.get("unit") != "m3":
            failures.append({"guid": guid, "field": field, "status": "invalid_candidate"})
            continue
        seen.add((guid, field))
        reference_space = spaces.get(guid)
        exact = reference_circular_space_prism_volume(reference_space, units) if reference_space else None
        candidate = row.get("value")
        if exact is None or not finite_number(candidate) or candidate <= 0:
            failures.append({"guid": guid, "field": field, "status": "geometry_unavailable"})
            continue
        residual = abs(candidate / exact - 1.0)
        # Gross must be explicitly present in the reference and agree with
        # the independently measured, unvoided circle. Missing Qto is not
        # accepted as proof of a reference-compatible GrossVolume convention.
        if gross:
            qtos, q_units, _ = dimensional_qtos(reference_space, units, reference=True)
            held = qtos.get(GROSS_KEY)
            if (q_units.get(GROSS_KEY) != "m3" or not finite_number(held)
                    or held <= 0 or abs(held / exact - 1.0) > 0.0001):
                failures.append({"guid": guid, "field": field, "status": "gross_reference_unproven"})
                continue
            gross_worst = max(gross_worst, residual)
            if residual <= 0.0001:
                gross_verified += 1
            else:
                failures.append({"guid": guid, "field": field, "status": "geometry_mismatch", "relative": residual})
            continue
        worst = max(worst, residual)
        # The candidate's closed tessellated prism has a <=0.1% deficit gate;
        # the independent reference circle is exact. Do not relax to the
        # global 1% conventional Qto tolerance on this specialized audit.
        if residual <= 0.001:
            verified += 1
        else:
            failures.append({"guid": guid, "field": field, "status": "geometry_mismatch", "relative": residual})
    return {
        "candidate_fields": len(rows),
        "geometry_verified": verified + gross_verified,
        "net_geometry_verified": verified,
        "gross_geometry_and_reference_verified": gross_verified,
        "worst_relative_error": max(worst, gross_worst),
        "worst_net_relative_error": worst,
        "worst_gross_relative_error": gross_worst,
        "verification_tolerance": 0.001,
        "gross_verification_tolerance": 0.0001,
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reference")
    parser.add_argument("takeoff_report")
    args = parser.parse_args()
    result = audit(args.reference, args.takeoff_report)
    print(json.dumps(result, indent=2))
    return bool(result["failures"])


if __name__ == "__main__":
    raise SystemExit(main())
