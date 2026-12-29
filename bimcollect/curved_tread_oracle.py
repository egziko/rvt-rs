#!/usr/bin/env python3
"""Independent analytic reference IFC geometry for a one-arc stair landing.

Unlike a tessellated area, signed chord polygon plus circular-segment
area integrates the actual indexed arc. Reference Qto agreement remains
a separate test. Uncertain/multiple/voided/tilted geometry is rejected.
"""
import argparse
import json
import math

from quantity_oracle import DIMENSIONS, finite_number, project_units, scale
from curved_slab_perimeter_oracle import _curve
from room_prism_oracle import _horizontal_placement, _horizontal_product, _vertical

FIELDS = {
    "native_curved_tread_profile_perimeter": "Perimeter",
    "native_curved_tread_depth": "Depth",
    "native_curved_tread_gross_area": "GrossArea",
    "native_curved_tread_gross_volume": "GrossVolume",
}


def _segment_area(a,b,c):
    # Circumcenter in a local frame and signed sweep through the midpoint.
    bx,by=b[0]-a[0],b[1]-a[1]
    cx,cy=c[0]-a[0],c[1]-a[1]
    denom=2*(bx*cy-by*cx)
    if abs(denom)<=1e-12*math.hypot(bx,by)*math.hypot(cx,cy):
        return None
    u,v=bx*bx+by*by,cx*cx+cy*cy
    x=(u*cy-v*by)/denom
    y=(bx*v-cx*u)/denom
    radius=math.hypot(x,y)
    if radius<=0 or not finite_number(radius):
        return None
    start,middle,end=(math.atan2(py-y,px-x) for px,py in ((0.,0.),(bx,by),(cx,cy)))
    mid=(middle-start)%math.tau
    stop=(end-start)%math.tau
    if min(mid,stop,abs(mid-stop),math.tau-mid,math.tau-stop)<1e-10:
        return None
    sweep=stop if mid<stop else stop-math.tau
    return .5*radius*radius*(sweep-math.sin(sweep))


def audit_geometry(element, units):
    try:
        if (element.is_a()!="IfcSlab" or element.PredefinedType!="LANDING"
            or not _horizontal_product(element) or element.HasOpenings):
            return None
        bodies=[r for r in element.Representation.Representations if r.RepresentationIdentifier=="Body"]
        if len(bodies)!=1 or len(bodies[0].Items)!=1:
            return None
        body=bodies[0].Items[0]
        if (not body.is_a("IfcExtrudedAreaSolid") or not _horizontal_placement(body.Position)
            or not _vertical(body.ExtrudedDirection) or not finite_number(body.Depth) or body.Depth<=0):
            return None
        profile=body.SweptArea
        if profile.is_a()!="IfcArbitraryClosedProfileDef" or profile.ProfileType!="AREA":
            return None
        curve=profile.OuterCurve
        if curve.is_a()!="IfcIndexedPolyCurve" or not curve.Segments:
            return None
        ring=_curve(curve)
        if ring is None or not ring[2]:
            return None
        coords=curve.Points.CoordList
        origin=coords[0]
        points=[(x-origin[0],y-origin[1]) for x,y in coords]
        area_terms=[]
        arcs=0
        for seg in curve.Segments:
            ids=tuple(seg.wrappedValue)
            pts=[points[i-1] for i in ids]
            def cross(a,b):
                return .5*(a[0]*b[1]-b[0]*a[1])
            if seg.is_a()=="IfcLineIndex" and len(ids)>=2:
                area_terms.extend(cross(a,b) for a,b in zip(pts,pts[1:]))
            elif seg.is_a()=="IfcArcIndex" and len(ids)==3:
                correction=_segment_area(*pts)
                if correction is None:
                    return None
                area_terms.extend((cross(pts[0],pts[-1]),correction))
                arcs+=1
            else:
                return None
        if arcs!=1:
            return None
        factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
        if factor is None:
            return None
        area=abs(math.fsum(area_terms))*factor*factor
        depth=body.Depth*factor
        perimeter=ring[1]*factor
        values={"Perimeter":perimeter,"Depth":depth,"GrossArea":area,"GrossVolume":area*depth}
        return values if all(finite_number(v) and v>0 for v in values.values()) else None
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):
        return None


def audit(reference, report):
    import ifcopenshell
    ref=ifcopenshell.open(reference)
    units=project_units(ref)
    rows=json.load(open(report,encoding="utf8")).get("recovered_quantities",[])
    rows=[r for r in rows if r.get("method") in FIELDS]
    failures=[]
    worst=0.
    for row in rows:
        try:
            element=ref.by_guid(row["ifc_global_id"])
        except RuntimeError:
            element=None
        geometry=audit_geometry(element,units) if element else None
        expected=geometry.get(row["field"]) if geometry else None
        if FIELDS[row["method"]]!=row["field"] or expected is None or not finite_number(row["value"]):
            failures.append({"element_id":row["element_id"],"field":row["field"],"status":"geometry_unavailable"})
            continue
        error=abs(row["value"]/expected-1)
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
