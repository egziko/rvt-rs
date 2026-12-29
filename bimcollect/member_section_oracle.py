"""Independent area oracle for actual Revit IFC member extrusion profiles.

The Revit 24.0.5.432 IFC exporter in the NordicLCA office/housing reference
pairs is known to supply a total-side-area-like value, not the true section
area, for IfcMember.MULLION Qto_MemberBaseQuantities.CrossSectionArea
(RE-235 §5). The oracle reads body geometry instead; it never substitutes
a Qto value or a ratio of volume and length.
"""
import math
from quantity_oracle import DIMENSIONS, finite_number, scale

DEFECTIVE_EXPORTER = "Autodesk Revit 24.0.5.432 (ENU) - IFC 24.0.5.432"
SECTION_KEY = ("Qto_MemberBaseQuantities", "CrossSectionArea")


def is_documented_defective_mullion_qto(model, element, key):
    """Exclude only the specifically measured exporter version and subtype."""
    return (
        key == SECTION_KEY
        and model.schema == "IFC4"
        and getattr(model.header.file_name, "originating_system", "") == DEFECTIVE_EXPORTER
        and element.is_a() == "IfcMember"
        and getattr(element, "PredefinedType", None) == "MULLION"
    )


def _direction(value):
    if value is None:
        return None
    ratios = getattr(value, "DirectionRatios", ()) or ()
    if len(ratios) != 3 or not all(finite_number(c) for c in ratios):
        raise ValueError("invalid direction")
    norm = math.hypot(*ratios)
    if norm <= 0:
        raise ValueError("zero direction")
    return tuple(c / norm for c in ratios)


def _rigid_axes(*axes):
    present = [axis for axis in (_direction(a) for a in axes) if axis is not None]
    return all(
        abs(math.fsum(x*y for x,y in zip(a,b))) <= 1e-8
        for i,a in enumerate(present) for b in present[i+1:]
    )


def _mapped_single_solid(element):
    representations = getattr(getattr(element, "Representation", None), "Representations", ()) or ()
    bodies = [rep for rep in representations if rep.RepresentationIdentifier == "Body"]
    if len(bodies) != 1 or len(bodies[0].Items) != 1:
        return None
    item = bodies[0].Items[0]
    if item.is_a() == "IfcMappedItem":
        target = item.MappingTarget
        source = item.MappingSource
        origin = source.MappingOrigin
        # Rigid transforms preserve area; specifically exclude non-uniform
        # operators and any scale other than IFC's unit scale (default 1).
        if target.is_a() != "IfcCartesianTransformationOperator3D" or target.Scale not in (None, 1.0):
            return None
        if not _rigid_axes(target.Axis1, target.Axis2, target.Axis3):
            return None
        if origin.is_a() != "IfcAxis2Placement3D" or not _rigid_axes(origin.Axis, origin.RefDirection):
            return None
        items = source.MappedRepresentation.Items
        if len(items) != 1:
            return None
        item = items[0]
    if item.is_a() != "IfcExtrudedAreaSolid":
        return None
    if not finite_number(item.Depth) or item.Depth <= 0:
        return None
    d = _direction(item.ExtrudedDirection)
    # The swept area is a perpendicular section only when the extrusion
    # follows the profile-plane normal. Slanted extrusions are not scored.
    if d is None or abs(d[0]) > 1e-8 or abs(d[1]) > 1e-8:
        return None
    return item


def _orient(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def _inside_segment(a,b,p):
    return (min(a[0],b[0]) <= p[0] <= max(a[0],b[0])
        and min(a[1],b[1]) <= p[1] <= max(a[1],b[1]))


def _intersects(a,b,c,d):
    ab_c, ab_d, cd_a, cd_b = _orient(a,b,c), _orient(a,b,d), _orient(c,d,a), _orient(c,d,b)
    if ab_c == 0 and _inside_segment(a,b,c): return True
    if ab_d == 0 and _inside_segment(a,b,d): return True
    if cd_a == 0 and _inside_segment(c,d,a): return True
    if cd_b == 0 and _inside_segment(c,d,b): return True
    return (ab_c > 0) != (ab_d > 0) and (cd_a > 0) != (cd_b > 0)


def _polygon_area(curve):
    if curve.is_a() == "IfcPolyline":
        raw = tuple(p.Coordinates for p in curve.Points)
    elif curve.is_a() == "IfcIndexedPolyCurve" and not curve.Segments and curve.SelfIntersect is not True:
        if curve.Points.is_a() != "IfcCartesianPointList2D":
            return None
        raw = curve.Points.CoordList
    else:
        return None
    # Explicit closure, bounded size, finite planar coordinates, simple ring.
    if not 4 <= len(raw) <= 256 or any(len(p)!=2 or not all(finite_number(v) for v in p) for p in raw):
        return None
    points = tuple(tuple(p) for p in raw)
    if points[0] != points[-1]:
        return None
    points = points[:-1]
    if len(set(points)) != len(points):
        return None
    n = len(points)
    edges = list(zip(points, points[1:] + points[:1]))
    for i,(a,b) in enumerate(edges):
        for j,(c,d) in enumerate(edges[i+1:], i+1):
            if j == i+1 or (i==0 and j==n-1):
                continue
            if _intersects(a,b,c,d):
                return None
    x0,y0=points[0]
    return abs(math.fsum((a[0]-x0)*(b[1]-y0)-(b[0]-x0)*(a[1]-y0) for a,b in edges))*0.5


def reference_member_profile_area(element, default_units):
    """Actual perpendicular profile area in m², or None if unsupported.

    One Body item, either direct or singly mapped with a rigid unit-scale
    3D transformation. No tessellation, booleans, multiple pieces, holes,
    arcs, slanted extrusions or ambiguous units counted as verified.
    """
    if element.is_a() != "IfcMember":
        return None
    try:
        factor = scale(default_units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if factor is None:
            return None
        body = _mapped_single_solid(element)
        if body is None:
            return None
        profile=body.SweptArea
        if profile.ProfileType != "AREA":
            return None
        if profile.is_a() == "IfcArbitraryClosedProfileDef":
            area = _polygon_area(profile.OuterCurve)
        elif profile.is_a() == "IfcRectangleProfileDef" and all(finite_number(v) and v>0 for v in (profile.XDim,profile.YDim)):
            area = profile.XDim*profile.YDim
        elif profile.is_a() == "IfcCircleProfileDef" and finite_number(profile.Radius) and profile.Radius>0:
            area = math.pi*profile.Radius**2
        else:
            return None
        if area is None:
            return None
        si=area*factor**2
        return si if math.isfinite(si) and si>0 else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        return None
