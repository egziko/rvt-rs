#!/usr/bin/env python3
"""Independent reference geometry check for M7 legacy straight wall quantities.

The explicit native export quantities are checked separately by verify_takeoff.
This measures a reference wall's actual two-point Axis and its single direct
horizontal rectangular swept Body; it rejects differing axis/body lengths,
voids, tilted or nested/mapped geometry, unknown units, and curved profiles.
No candidate IFC or RVT geometry is read.
"""
import argparse
import json
import math

from quantity_oracle import DIMENSIONS, finite_number, project_units, scale
from room_prism_oracle import _horizontal_placement, _horizontal_product, _vertical


METHOD = "legacy_wall_native_closed_rectangle_plan_confirmed"


def audit_geometry(element, units):
    try:
        if not element.is_a("IfcWall") or not _horizontal_product(element) or element.HasOpenings:
            return None
        reps = element.Representation.Representations
        axis_reps = [r for r in reps if r.RepresentationIdentifier == "Axis"]
        body_reps = [r for r in reps if r.RepresentationIdentifier == "Body"]
        if len(axis_reps) != 1 or len(body_reps) != 1:
            return None
        axis, body = axis_reps[0].Items, body_reps[0].Items
        if len(axis) != 1 or len(body) != 1 or not axis[0].is_a("IfcPolyline"):
            return None
        p = [tuple(x.Coordinates) for x in axis[0].Points]
        if len(p) != 2 or any(len(c) != 2 or not all(finite_number(v) for v in c) for c in p):
            return None
        solid = body[0]
        if (not solid.is_a("IfcExtrudedAreaSolid") or not _horizontal_placement(solid.Position)
            or not _vertical(solid.ExtrudedDirection) or not finite_number(solid.Depth) or solid.Depth <= 0):
            return None
        profile = solid.SweptArea
        if not profile.is_a("IfcRectangleProfileDef") or profile.ProfileType != "AREA":
            return None
        if (not finite_number(profile.XDim) or not finite_number(profile.YDim) or
            min(profile.XDim, profile.YDim)<=0):
            return None
        factor = scale(units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if factor is None:
            return None
        length = math.dist(*p)*factor
        x,y = profile.XDim*factor, profile.YDim*factor
        if not math.isclose(length,x,rel_tol=1e-7,abs_tol=1e-7):
            return None
        height = solid.Depth*factor
        return {"Length":length,"GrossFootprintArea":x*y,
                "GrossSideArea":x*height,
                "GrossVolume":x*y*height}
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return None


def audit(reference, report):
    import ifcopenshell
    ref=ifcopenshell.open(reference)
    units=project_units(ref)
    rows=json.load(open(report,encoding="utf8")).get("recovered_quantities",[])
    rows=[r for r in rows if r.get("method")==METHOD]
    failures=[]
    worst=0.0
    for row in rows:
        try:
            e=ref.by_guid(row["ifc_global_id"])
        except RuntimeError:
            e=None
        measurements=audit_geometry(e,units) if e is not None else None
        value=measurements.get(row["field"]) if measurements is not None else None
        if value is None or not finite_number(row["value"]) or value<=0:
            failures.append({"element_id":row["element_id"],"field":row["field"],"status":"geometry_unavailable"})
            continue
        error=abs(row["value"]/value-1)
        worst=max(worst,error)
        if error>0.001:
            failures.append({"element_id":row["element_id"],"field":row["field"],"status":"geometry_mismatch","relative_error":error})
    return {"checked":len(rows),"geometry_verified":len(rows)-len(failures),"worst_relative_error":worst,"failures":failures}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference")
    p.add_argument("takeoff")
    args=p.parse_args()
    out=audit(args.reference,args.takeoff)
    print(json.dumps(out,indent=2))
    raise SystemExit(bool(out["failures"]))
