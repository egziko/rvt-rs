"""Independent physical outer perimeter for native Revit IFC slab bodies.

Revit IFC 24.0.5.432 misstores some floor perimeters as raw feet in an IFC
whose LENGTHUNIT is mm (RE-235 §5). Prove the defect per element via its
actual profile geometry and exact known conversion factor, never by field
name or a blanket exclusion of all slabs. The outer boundary quantity does
not include interior openings. This oracle rejects cut/compound/mapped
geometry unless all direct layer profiles coincide and the vertical stack
is contiguous. No IFC Qto value is used to calculate physical perimeter.
"""
import math
from member_section_oracle import DEFECTIVE_EXPORTER, _direction, _polygon_area
from quantity_oracle import DIMENSIONS, finite_number, scale, dimensional_qtos

PERIMETER_KEY = ("Qto_SlabBaseQuantities", "Perimeter")
LENGTH_KEY = ("Qto_SlabBaseQuantities", "Length")

def _point_list(curve):
    # Reuse the independent simple-ring validator, including explicit closure
    # and nonintersecting edges. Arc, void and indexed-segment profiles abstain.
    if not _polygon_area(curve):
        return None
    if curve.is_a() == "IfcPolyline":
        raw = tuple(p.Coordinates for p in curve.Points)
    elif curve.is_a() == "IfcIndexedPolyCurve":
        raw = curve.Points.CoordList
    else:
        return None
    return tuple(tuple(float(c) for c in p) for p in raw[:-1])

def _world_ring(body, factor):
    if body.is_a() != "IfcExtrudedAreaSolid" or not finite_number(body.Depth) or body.Depth <= 0:
        return None
    p = body.SweptArea
    if p.is_a() != "IfcArbitraryClosedProfileDef" or p.ProfileType != "AREA":
        return None
    points = _point_list(p.OuterCurve)
    if not points:
        return None
    pos = body.Position
    normal = _direction(pos.Axis) or (0.,0.,1.)
    x = _direction(pos.RefDirection) or (1.,0.,0.)
    extrusion = _direction(body.ExtrudedDirection)
    if (abs(normal[0])+abs(normal[1]) > 1e-8 or abs(x[2]) > 1e-8
            or extrusion is None or abs(extrusion[0])+abs(extrusion[1]) > 1e-8):
        return None
    loc = tuple(pos.Location.Coordinates)
    if len(loc) != 3 or not all(finite_number(c) for c in loc):
        return None
    y = (-normal[2]*x[1], normal[2]*x[0])
    ring = tuple(((loc[0]+x[0]*u+y[0]*v)*factor,
                  (loc[1]+x[1]*u+y[1]*v)*factor) for u,v in points)
    # Clean collinear subdivisions in the horizontal ring: layers may have
    # different tessellation of the same straight boundaries.
    clean = []
    for i,b in enumerate(ring):
        a,c = ring[i-1],ring[(i+1)%len(ring)]
        u,v = (b[0]-a[0],b[1]-a[1]),(c[0]-b[0],c[1]-b[1])
        l = math.hypot(*u)*math.hypot(*v)
        if l <= 1e-12:
            return None
        cross = u[0]*v[1]-u[1]*v[0]
        dot = u[0]*v[0]+u[1]*v[1]
        if abs(cross) <= 1e-8*l and dot > 0:
            continue
        # Permit only right-angle loops: native tessellated arcs are not
        # compared as if their chords were exact length.
        if abs(dot) > 1e-6*l:
            return None
        clean.append(b)
    if len(clean) < 4:
        return None
    perimeter = math.fsum(math.dist(a,b) for a,b in zip(clean,clean[1:]+clean[:1]))
    end = loc[2] + body.Depth * normal[2] * extrusion[2]
    return clean, perimeter, (min(loc[2],end)*factor,max(loc[2],end)*factor)

def _same_ring(a,b):
    if len(a) != len(b):
        return False
    # Layers can start at different corners or reverse winding.
    n=len(a)
    return any(all(math.dist(p,b[(start+sign*i)%n]) <= 1e-5 for i,p in enumerate(a))
               for start in range(n) for sign in (1,-1))

def reference_slab_outer_perimeter(element, default_units):
    """Physical perimeter in metres; None for a nonprismatic/uncertain body."""
    if element.is_a() != "IfcSlab":
        return None
    try:
        factor=scale(default_units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
        if factor is None or getattr(element,"HasOpenings",()):
            return None
        rep=[r for r in element.Representation.Representations if r.RepresentationIdentifier == "Body"]
        if len(rep)!=1 or not 1 <= len(rep[0].Items) <= 16:
            return None
        rows=[_world_ring(item,factor) for item in rep[0].Items]
        if any(row is None for row in rows):
            return None
        ring,perimeter,_=rows[0]
        if not all(_same_ring(ring,r) and math.isclose(perimeter,p,rel_tol=1e-7,abs_tol=1e-6) for r,p,_ in rows):
            return None
        spans=sorted(span for _,_,span in rows)
        if not all(abs(a[1]-b[0]) <= 1e-5 for a,b in zip(spans,spans[1:])):
            return None
        return perimeter if finite_number(perimeter) and perimeter > 0 else None
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):
        return None

def is_documented_defective_slab_perimeter(model, element, key, default_units):
    """Recognize a proved unit defect, not an arbitrary disagreeing value."""
    unit = default_units.get("LENGTHUNIT")
    if (key != PERIMETER_KEY or model.schema != "IFC4"
            or model.header.file_name.originating_system != DEFECTIVE_EXPORTER
            or element.is_a() != "IfcSlab"
            or element.PredefinedType not in ("FLOOR","BASESLAB","LANDING")
            or unit is None or unit.is_a() != "IfcSIUnit" or unit.Prefix != "MILLI" or unit.Name != "METRE"):
        return False
    # Require exactly one instance length quantity and an implicit mm unit or
    # explicit identical unit. No unit ambiguity/alternative unit is excluded.
    matches=[]
    for rel in element.IsDefinedBy:
        if rel.is_a() != "IfcRelDefinesByProperties":
            continue
        definitions=rel.RelatingPropertyDefinition
        if not isinstance(definitions,(list,tuple)):
            definitions=[definitions]
        for qs in definitions:
            if qs is not None and qs.is_a() == "IfcElementQuantity" and qs.Name == PERIMETER_KEY[0]:
                matches.extend(q for q in qs.Quantities if q.Name == PERIMETER_KEY[1])
    if len(matches)!=1 or matches[0].is_a()!="IfcQuantityLength" or matches[0].Unit not in (None,unit):
        return False
    raw,mapped_units,_=dimensional_qtos(element,default_units,reference=True)
    v=raw.get(key)
    if mapped_units.get(key)!="m" or not finite_number(v) or v <= 0:
        return False
    perimeter=reference_slab_outer_perimeter(element,default_units)
    # One millimetre is 0.001m; a foot is 0.3048m. With this defect the
    # physical perimeter equals the normalized quantity times 304.8.
    return perimeter is not None and math.isclose(perimeter,v*304.8,rel_tol=1e-4,abs_tol=1e-5)
