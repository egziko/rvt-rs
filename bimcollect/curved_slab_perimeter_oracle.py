"""Independent perimeter from actual IFC sweep profiles, including exact arcs.

The candidate contributes no shape, radius, arc sweep or dimension. A curved
profile's line and arc indices must form one explicit closed chain. ArcIndex's
three points determine the radius and the directed sweep through the midpoint.
For unit-defect classification only, a cut floor's identical layer outlines
may include inner loops; their sum is NOT an outer-perimeter oracle.
"""
import math
from member_section_oracle import DEFECTIVE_EXPORTER, _direction, _polygon_area
from quantity_oracle import DIMENSIONS, finite_number, scale, dimensional_qtos
from slab_perimeter_oracle import PERIMETER_KEY, _same_ring

def _arc(a, b, c):
    # Translate to first point for numerical conditioning.
    bx, by = b[0]-a[0], b[1]-a[1]
    cx, cy = c[0]-a[0], c[1]-a[1]
    det=2*(bx*cy-by*cx)
    if abs(det) <= 1e-12 * max(math.hypot(bx,by)*math.hypot(cx,cy),1e-20):
        return None
    bb, cc = bx*bx+by*by, cx*cx+cy*cy
    ox=(bb*cy-cc*by)/det
    oy=(bx*cc-cx*bb)/det
    radius=math.hypot(ox,oy)
    if not finite_number(radius) or radius<=0: return None
    ang=[math.atan2(y-oy,x-ox) for x,y in ((0,0),(bx,by),(cx,cy))]
    mid=(ang[1]-ang[0])%math.tau
    end=(ang[2]-ang[0])%math.tau
    if not 1e-10 < mid < math.tau-1e-10 or not 1e-10 < end < math.tau-1e-10 or abs(mid-end)<1e-10: return None
    sweep=end if mid<end else end-math.tau
    # Samples validate a simple ring only; analytic arc length is returned.
    n=max(3,math.ceil(abs(sweep)*64))
    samples=[a]
    for i in range(1,n):
        t=ang[0]+sweep*i/n
        samples.append((a[0]+ox+radius*math.cos(t),a[1]+oy+radius*math.sin(t)))
    samples.append(c)
    return samples,radius*abs(sweep)

def _simple(points):
    # Finite nondegenerate simple polygon after removing shared edge vertices.
    n=len(points)
    if not 3<=n<=2048 or len(set(points))!=n:return False
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on(a,b,c):return min(a[0],b[0])<=c[0]<=max(a[0],b[0]) and min(a[1],b[1])<=c[1]<=max(a[1],b[1])
    for i,a in enumerate(points):
        b=points[(i+1)%n]
        if math.dist(a,b)<=1e-10:return False
        for j in range(i+2,n):
            if i==0 and j==n-1:continue
            c,d=points[j],points[(j+1)%n]
            u,v,w,z=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
            if ((u==0 and on(a,b,c)) or (v==0 and on(a,b,d)) or (w==0 and on(c,d,a)) or (z==0 and on(c,d,b))
                or ((u>0)!=(v>0) and (w>0)!=(z>0))):return False
    x0,y0=points[0]
    area=math.fsum((a[0]-x0)*(b[1]-y0)-(a[1]-y0)*(b[0]-x0) for a,b in zip(points,points[1:]+points[:1]))/2
    return math.isfinite(area) and abs(area)>1e-12

def _curve(curve):
    if curve.is_a("IfcPolyline"):
        raw=tuple(tuple(p.Coordinates) for p in curve.Points)
        segments=None
    elif curve.is_a("IfcIndexedPolyCurve"):
        if curve.SelfIntersect is True or not curve.Points.is_a("IfcCartesianPointList2D"):return None
        raw=tuple(curve.Points.CoordList)
        segments=curve.Segments
    else:return None
    if not 3<=len(raw)<=512 or any(len(p)!=2 or not all(finite_number(v) for v in p) for p in raw):return None
    if not segments:
        if not _polygon_area(curve):return None
        return tuple(raw[:-1]),math.fsum(math.dist(a,b) for a,b in zip(raw,raw[1:])),False
    chain=[];length=0.;curved=False;first=None;last=None
    if not 1<=len(segments)<=512:return None
    for seg in segments:
        ids=tuple(seg.wrappedValue)
        if not ids or any(not isinstance(i,int) or not 1<=i<=len(raw) for i in ids):return None
        if first is None:first=ids[0]
        elif ids[0]!=last:return None
        last=ids[-1]
        pts=[raw[i-1] for i in ids]
        if seg.is_a()=="IfcLineIndex" and len(ids)>=2:
            piece,l=pts,math.fsum(math.dist(a,b) for a,b in zip(pts,pts[1:]))
        elif seg.is_a()=="IfcArcIndex" and len(ids)==3:
            row=_arc(*pts)
            if row is None:return None
            piece,l=row;curved=True
        else:return None
        if not finite_number(l) or l<=0:return None
        length+=l
        chain.extend(piece[:-1])
        if len(chain)>2048:return None
    if last!=first or not _simple(chain) or not finite_number(length):return None
    return tuple(chain),length,curved

def _clean_straight_ring(ring):
    # Different layer outlines can split the same straight edge. Remove only
    # forward collinear subdivisions, never an actual corner or curved arc.
    clean=[]
    for i,b in enumerate(ring):
        a,c=ring[i-1],ring[(i+1)%len(ring)]
        u=(b[0]-a[0],b[1]-a[1]);v=(c[0]-b[0],c[1]-b[1])
        scale=math.hypot(*u)*math.hypot(*v)
        if scale<=0:return None
        if abs(u[0]*v[1]-u[1]*v[0])<=1e-8*scale and u[0]*v[0]+u[1]*v[1]>0:continue
        clean.append(b)
    return tuple(clean) if len(clean)>=3 else None

def _transformed_profile(body,factor,allow_holes):
    if not body.is_a("IfcExtrudedAreaSolid") or not finite_number(body.Depth) or body.Depth<=0:return None
    p=body.SweptArea
    if p.ProfileType!="AREA":return None
    if p.is_a()=="IfcArbitraryClosedProfileDef":loops=[p.OuterCurve]
    elif allow_holes and p.is_a()=="IfcArbitraryProfileDefWithVoids":loops=[p.OuterCurve,*p.InnerCurves]
    else:return None
    pos=body.Position
    n=_direction(pos.Axis) or (0.,0.,1.)
    x=_direction(pos.RefDirection) or (1.,0.,0.)
    direction=_direction(body.ExtrudedDirection)
    if abs(n[0])+abs(n[1])+abs(x[2])>1e-8 or direction is None or abs(direction[0])+abs(direction[1])>1e-8:return None
    loc=tuple(pos.Location.Coordinates)
    if len(loc)!=3 or not all(finite_number(v) for v in loc):return None
    y=(-n[2]*x[1],n[2]*x[0])
    rows=[]
    for loop in loops:
        row=_curve(loop)
        if row is None:return None
        points,length,curved=row
        ring=tuple(((loc[0]+x[0]*u+y[0]*v)*factor,(loc[1]+x[1]*u+y[1]*v)*factor) for u,v in points)
        if not curved:
            ring=_clean_straight_ring(ring)
            if ring is None:return None
        rows.append((ring,length*factor,curved))
    end=loc[2]+body.Depth*n[2]*direction[2]
    return rows,(min(loc[2],end)*factor,max(loc[2],end)*factor)

def _same_profile(first, loops):
    def same(a,b):
        return a[2]==b[2] and math.isclose(a[1],b[1],rel_tol=1e-7,abs_tol=1e-6) and _same_ring(a[0],b[0])
    if len(loops)!=len(first) or not same(loops[0],first[0]):return False
    remaining=list(loops[1:])
    for prior in first[1:]:
        matches=[i for i,row in enumerate(remaining) if same(row,prior)]
        if len(matches)!=1:return False
        remaining.pop(matches[0])
    return True

def _disjoint_stack_total(element,units):
    # Some floors export disjoint pieces, with identical repeated material
    # layers for each piece. Sum each complete stack's loops exactly once.
    # Bounding boxes are used ONLY to prove separate pieces do not overlap.
    # Their actual lengths come from the native reference profiles.
    factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
    if factor is None:return None
    try:
        rep=[r for r in element.Representation.Representations if r.RepresentationIdentifier=="Body"]
        if len(rep)!=1 or not 2<=len(rep[0].Items)<=32:return None
        groups=[]
        for item in rep[0].Items:
            row=_transformed_profile(item,factor,True)
            if row is None:return None
            loops,span=row
            matching=[g for g in groups if _same_profile(g[0],loops)]
            if len(matching)>1:return None
            if matching:matching[0][1].append(span)
            else:groups.append((loops,[span]))
        if not 2<=len(groups)<=8:return None
        ranges=[];spans0=None
        for loops,spans in groups:
            spans.sort()
            if not spans or any(abs(a[1]-b[0])>1e-5 for a,b in zip(spans,spans[1:])):return None
            if spans0 is None:spans0=spans
            elif len(spans)!=len(spans0) or any(math.dist(a,b)>1e-5 for a,b in zip(spans,spans0)):return None
            ring=loops[0][0]
            bounds=tuple((min(p[i] for p in ring),max(p[i] for p in ring)) for i in (0,1))
            if any(not any(a[1]<b[0]-1e-5 or b[1]<a[0]-1e-5 for a,b in zip(held,bounds)) for held in ranges):
                return None
            ranges.append(bounds)
        return math.fsum(row[1] for loops,_ in groups for row in loops)
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):return None

def _profile_measurements(element,units,allow_holes):
    if element.is_a()!="IfcSlab":return None
    factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
    if factor is None or (not allow_holes and getattr(element,"HasOpenings",())):return None
    try:
        rep=[r for r in element.Representation.Representations if r.RepresentationIdentifier=="Body"]
        if len(rep)!=1 or not 1<=len(rep[0].Items)<=16:return None
        rows=[_transformed_profile(p,factor,allow_holes) for p in rep[0].Items]
        if any(r is None for r in rows):return None
        first=rows[0][0]
        if any(not _same_profile(first,loops) for loops,_ in rows[1:]):return None
        spans=sorted(span for _,span in rows)
        if any(abs(a[1]-b[0])>1e-5 for a,b in zip(spans,spans[1:])):return None
        return first
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):return None

def reference_slab_analytic_outer_perimeter(element,units):
    rows=_profile_measurements(element,units,False)
    if rows is None or len(rows)!=1:return None
    return rows[0][1]

def reference_cut_floor_outer_perimeter(element,units):
    # Require the same outer and interior loops across contiguous layers,
    # and a one-to-one through-depth opening representation for each hole.
    rows=_profile_measurements(element,units,True)
    if rows is None or len(rows)<2 or len(rows)!=len(element.HasOpenings)+1:return None
    factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
    try:
        rep=[r for r in element.Representation.Representations if r.RepresentationIdentifier=="Body"][0]
        spans=[_transformed_profile(b,factor,True)[1] for b in rep.Items]
        bottom=min(a for a,_ in spans);top=max(b for _,b in spans)
        remaining=list(rows[1:])
        for rel in element.HasOpenings:
            opening=rel.RelatedOpeningElement
            place=opening.ObjectPlacement
            if not place.is_a("IfcLocalPlacement") or place.PlacementRelTo!=element.ObjectPlacement:return None
            axis=place.RelativePlacement
            if not axis.is_a("IfcAxis2Placement3D"):return None
            n=_direction(axis.Axis) or (0.,0.,1.); x=_direction(axis.RefDirection) or (1.,0.,0.)
            loc=tuple(axis.Location.Coordinates)
            if len(loc)!=3 or not all(finite_number(v) for v in loc) or abs(n[0])+abs(n[1])+abs(x[2])>1e-8:return None
            y=(-n[2]*x[1],n[2]*x[0])
            bodies=[r for r in opening.Representation.Representations if r.RepresentationIdentifier=="Body"]
            if len(bodies)!=1 or len(bodies[0].Items)!=1:return None
            got=_transformed_profile(bodies[0].Items[0],factor,False)
            if got is None or len(got[0])!=1:return None
            hole,span=got[0][0],got[1]
            zspan=sorted((loc[2]*factor+n[2]*span[0],loc[2]*factor+n[2]*span[1]))
            if zspan[0]>bottom+1e-5 or zspan[1]<top-1e-5:return None
            ring=tuple((loc[0]*factor+x[0]*u+y[0]*v,loc[1]*factor+x[1]*u+y[1]*v) for u,v in hole[0])
            matches=[i for i,row in enumerate(remaining) if _same_ring(row[0],ring) and math.isclose(row[1],hole[1],rel_tol=1e-7,abs_tol=1e-6)]
            if len(matches)!=1:return None
            remaining.pop(matches[0])
        return rows[0][1] if not remaining else None
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):return None

def is_additional_floor_perimeter_unit_defect(model,element,key,units):
    """Prove a raw-foot reference value only; its total may include hole loops."""
    unit=units.get("LENGTHUNIT")
    if (key!=PERIMETER_KEY or model.schema!="IFC4" or model.header.file_name.originating_system!=DEFECTIVE_EXPORTER
        or element.is_a()!="IfcSlab" or element.PredefinedType not in ("FLOOR","BASESLAB","LANDING")
        or unit is None or unit.is_a()!="IfcSIUnit" or unit.Prefix!="MILLI" or unit.Name!="METRE"):return False
    matches=[]
    for rel in element.IsDefinedBy:
        if rel.is_a()!="IfcRelDefinesByProperties":continue
        defs=rel.RelatingPropertyDefinition
        if not isinstance(defs,(list,tuple)):defs=[defs]
        for q in defs:
            if q is not None and q.is_a()=="IfcElementQuantity" and q.Name==key[0]:
                matches.extend(v for v in q.Quantities if v.Name==key[1])
    if len(matches)!=1 or matches[0].is_a()!="IfcQuantityLength" or matches[0].Unit not in (None,unit):return False
    raw,mapped,_=dimensional_qtos(element,units,reference=True)
    v=raw.get(key)
    if mapped.get(key)!="m" or not finite_number(v) or v<=0:return False
    rows=_profile_measurements(element,units,True)
    physical_total=math.fsum(row[1] for row in rows) if rows is not None else _disjoint_stack_total(element,units)
    return physical_total is not None and math.isclose(physical_total,v*304.8,rel_tol=1e-4,abs_tol=1e-5)
