"""Independent reference-only volume of one vertical straight-ring voided room prism.

Require an actual resolved rigid placement/body; every profile ring must be
explicitly closed and simple. Inner loops must be strictly inside and pairwise
disjoint (no nesting/coincident/touching edges). No source RVT, output geometry,
quantity values or bounding-box volume contributes to the measurement.
"""
from __future__ import annotations
import argparse
import json
import math

from quantity_oracle import DIMENSIONS, finite_number, project_units, scale
from member_section_oracle import _polygon_area, _intersects
from curved_slab_perimeter_oracle import _curve
from room_prism_oracle import _room_body

METHOD = "revit_2024_native_room_shifted_planar_closed_topology_volume"
KEY = ("Qto_SpaceBaseQuantities", "NetVolume")

def edges(ring):
    return zip(ring, ring[1:] + ring[:1])

def strictly_inside(point, ring):
    # Ray crossing, with touching points expressly rejected.
    x, y = point
    inside = False
    for a, b in edges(ring):
        ax, ay = a; bx, by = b
        det = (bx-ax)*(y-ay) - (by-ay)*(x-ax)
        if abs(det) <= 1e-8*math.dist(a,b) and min(ax,bx)-1e-8 <= x <= max(ax,bx)+1e-8 and min(ay,by)-1e-8 <= y <= max(ay,by)+1e-8:
            return False
        if (ay > y) != (by > y):
            if ax+(bx-ax)*(y-ay)/(by-ay) > x:
                inside = not inside
    return inside

def subtract_holes(rings):
    if not 2 <= len(rings) <= 32:
        return None
    def area(ring):
        a,b=ring[0]
        return abs(math.fsum((p[0]-a)*(q[1]-b)-(p[1]-b)*(q[0]-a) for p,q in edges(ring)))/2
    # Refuse malformed, degenerate and self-crossing rings independently
    # from IFC parsing. Adjacent collinear edges may be forward only.
    for ring in rings:
        if not 3 <= len(ring) <= 256 or len(set(ring)) != len(ring) or any(len(p)!=2 or not all(finite_number(v) for v in p) for p in ring):
            return None
        if not finite_number(area(ring)) or area(ring) <= 1e-12:
            return None
        for i,(a,b) in enumerate(edges(ring)):
            if math.dist(a,b) <= 1e-8:
                return None
            for j,(c,d) in enumerate(edges(ring)):
                if j <= i or j == i+1 or (i==0 and j==len(ring)-1):
                    continue
                if _intersects(a,b,c,d):
                    return None
    outer,*holes=rings
    for i,hole in enumerate(holes):
        if not all(strictly_inside(p,outer) for p in hole):
            return None
        for earlier in (outer,*holes[:i]):
            if any(_intersects(a,b,c,d) for a,b in edges(earlier) for c,d in edges(hole)):
                return None
            if earlier is not outer and (strictly_inside(hole[0],earlier) or strictly_inside(earlier[0],hole)):
                return None
    total=area(outer)-math.fsum(area(h) for h in holes)
    return total if finite_number(total) and total>0 else None

def reference_voided_room_prism_volume(element,units):
    if not element.is_a("IfcSpace"):
        return None
    try:
        factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
        body=_room_body(element)
        if factor is None or body is None:
            return None
        profile=body.SweptArea
        if profile.is_a()!="IfcArbitraryProfileDefWithVoids" or profile.ProfileType!="AREA":
            return None
        rings=[]
        for curve in [profile.OuterCurve,*profile.InnerCurves]:
            decoded=_curve(curve)
            # No arc-length approximations allowed for analytic area.
            if decoded is None or decoded[2]:
                return None
            rings.append(tuple(tuple(v*factor for v in p) for p in decoded[0]))
        area=subtract_holes(rings)
        value=None if area is None else area*body.Depth*factor
        return value if finite_number(value) and value>0 else None
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):
        return None

def audit(reference, report):
    import ifcopenshell
    ref=ifcopenshell.open(reference)
    units=project_units(ref)
    rows=[r for r in json.load(open(report,encoding="utf8")).get("recovered_quantities",[]) if r.get("method")==METHOD]
    failures=[]; worst=0.
    for row in rows:
        try:
            element=ref.by_guid(row["ifc_global_id"])
        except RuntimeError:
            element=None
        value=reference_voided_room_prism_volume(element,units) if element is not None else None
        if (value is None or (row.get("qto_set"),row.get("field"))!=KEY or row.get("unit")!="m3"
            or not finite_number(row.get("value")) or row["value"]<=0):
            failures.append({"element_id":row.get("element_id"),"status":"geometry_unavailable"})
            continue
        error=abs(row["value"]/value-1)
        worst=max(worst,error)
        if error>5e-5:
            failures.append({"element_id":row.get("element_id"),"status":"geometry_mismatch","relative_error":error})
    return {"checked":len(rows),"geometry_verified":len(rows)-len(failures),"worst_relative_error":worst,"failures":failures}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference")
    p.add_argument("takeoff")
    args=p.parse_args()
    out=audit(args.reference,args.takeoff)
    print(json.dumps(out,indent=2))
    raise SystemExit(bool(out["failures"]))
