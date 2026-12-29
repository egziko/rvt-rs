"""Independent reference cross-section oracle for simple faceted mullion prisms.

Axis selection uses the member's reference IFC Span property, never a
candidate section, and requires a unique prism axis consistent with that
span. The area is measured from matching cap projections, never V/L.
"""
import math
from collections import Counter
from quantity_oracle import DIMENSIONS, finite_number, scale
from member_section_oracle import _rigid_axes

def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,s): return tuple(x*s for x in a)
def dot(a,b): return math.fsum(x*y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def norm(a): return math.hypot(*a)
def unit(a):
    n=norm(a)
    if not n>0: raise ValueError("degenerate vector")
    return mul(a,1/n)

def _reference_span(element, units):
    matches=[]
    for rel in element.IsDefinedBy or ():
        if not rel.is_a('IfcRelDefinesByProperties'):continue
        pset=rel.RelatingPropertyDefinition
        if not pset.is_a('IfcPropertySet') or pset.Name!='Pset_MemberCommon':continue
        for prop in pset.HasProperties:
            if prop.Name=='Span':matches.append(prop)
    if len(matches)!=1:return None
    prop=matches[0]
    if not prop.is_a('IfcPropertySingleValue'):return None
    val=prop.NominalValue
    if val is None or val.is_a() not in ('IfcLengthMeasure','IfcPositiveLengthMeasure','IfcNonNegativeLengthMeasure'):return None
    fac=scale(prop.Unit if prop.Unit is not None else units.get('LENGTHUNIT'),DIMENSIONS['IfcQuantityLength'])
    v=val.wrappedValue
    return v*fac if fac is not None and finite_number(v) and v>0 else None

def _mapped_polygon(element):
    reps=getattr(getattr(element,'Representation',None),'Representations',()) or ()
    bodies=[r for r in reps if r.RepresentationIdentifier=='Body']
    if len(bodies)!=1 or len(bodies[0].Items)!=1:return None
    item=bodies[0].Items[0]
    if item.is_a()=='IfcMappedItem':
        target=item.MappingTarget
        source=item.MappingSource
        origin=source.MappingOrigin
        if target.is_a()!='IfcCartesianTransformationOperator3D' or target.Scale not in (None,1.0):return None
        if not _rigid_axes(target.Axis1,target.Axis2,target.Axis3):return None
        if origin.is_a()!='IfcAxis2Placement3D' or not _rigid_axes(origin.Axis,origin.RefDirection):return None
        if len(source.MappedRepresentation.Items)!=1:return None
        item=source.MappedRepresentation.Items[0]
    return item if item.is_a()=='IfcPolygonalFaceSet' and item.Closed is True and item.PnIndex is None else None

def _cap_prism_area(vertices, faces, span):
    """SI coordinates, closed strictly simple convex prismatic quadrilateral."""
    if len(vertices)!=8 or len(faces)!=6 or any(len(f)!=4 or len(set(f))!=4 for f in faces):return None
    if not all(len(v)==3 and all(finite_number(x) for x in v) for v in vertices):return None
    if set(i for f in faces for i in f)!=set(range(8)):return None
    # Translate small coordinates, use a tight numerical tolerance.
    v0=vertices[0]; v=[sub(p,v0) for p in vertices]
    eps=1e-7*max(norm(x) for x in v)+1e-9
    if any(norm(sub(a,b))<=eps for i,a in enumerate(v) for b in v[i+1:]): return None
    edges=Counter((a,b) for f in faces for a,b in zip(f,f[1:]+f[:1]))
    if len(edges)!=24 or any(n!=1 or edges[b,a]!=1 for (a,b),n in edges.items()):return None
    normals=[]; vectors=[]
    for f in faces:
        q=[v[i] for i in f]
        # Oriented polygon area vectors: triangulation fan; convex, flat.
        n1=cross(sub(q[1],q[0]),sub(q[2],q[0]))
        if norm(n1)<=eps**2:return None
        n=unit(n1)
        if any(abs(dot(sub(p,q[0]),n))>eps for p in q):return None
        if any(dot(cross(sub(b,a),sub(c,b)),n)<=eps**2 for a,b,c in zip(q,q[1:]+q[:1],q[2:]+q[:2])):return None
        n2=cross(sub(q[2],q[0]),sub(q[3],q[0]))
        normals.append(n); vectors.append(mul(add(n1,n2),.5))
    # Require convex oriented hull (outward or all inward), not just graph closure.
    senses=[]
    for f,n in zip(faces,normals):
        distances=[dot(sub(p,v[f[0]]),n) for p in v]
        if max(distances)<=eps:senses.append(1)
        elif min(distances)>=-eps:senses.append(-1)
        else:return None
    if len(set(senses))!=1:return None
    axes=[]
    for a,b in edges:
        d=unit(sub(v[b],v[a]))
        if not any(abs(dot(d,x))>=1-1e-10 for x in axes):axes.append(d)
    answers=[]
    for axis in axes:
        # The IFC Span identifies the extrusion direction without selecting
        # either the longest axis or a section matching the candidate.
        # Allow 0.1 mm absolute geometric export tolerance when relating Span
        # to faceted body extent (axes must still be uniquely identified).
        proj=[dot(p,axis) for p in v]
        if not math.isclose(max(proj)-min(proj),span,rel_tol=1e-5,abs_tol=1e-4):continue
        caps=[i for i,n in enumerate(normals) if abs(dot(n,axis))>1e-6]
        if len(caps)!=2:continue
        f,g=[faces[i] for i in caps]
        if set(f)&set(g) or set(f)|set(g)!=set(range(8)):continue
        if dot(vectors[caps[0]],axis)*dot(vectors[caps[1]],axis)>=0:continue
        p=[sub(v[i],mul(axis,proj[i])) for i in f]
        q=[sub(v[i],mul(axis,proj[i])) for i in g]
        pairs=[[j for j,x in enumerate(q) if norm(sub(p0,x))<=eps] for p0 in p]
        if any(len(j)!=1 for j in pairs) or len(set(j[0] for j in pairs))!=4:continue
        # Both end polygons must have precisely corresponding vertices.
        areas=[abs(dot(vectors[i],axis)) for i in caps]
        if min(areas)<=eps**2 or not math.isclose(*areas,rel_tol=1e-7,abs_tol=eps**2):continue
        answers.append(sum(areas)*.5)
    return answers[0] if len(answers)==1 else None

def reference_member_polygon_area(element, default_units):
    if element.is_a()!='IfcMember' or getattr(element,'PredefinedType',None)!='MULLION':return None
    try:
        factor=scale(default_units.get('LENGTHUNIT'),DIMENSIONS['IfcQuantityLength'])
        span=_reference_span(element,default_units)
        mesh=_mapped_polygon(element)
        if factor is None or span is None or mesh is None:return None
        if mesh.Coordinates.is_a()!='IfcCartesianPointList3D':return None
        if any(f.is_a()!='IfcIndexedPolygonalFace' for f in mesh.Faces):return None
        vertices=[mul(p,factor) for p in mesh.Coordinates.CoordList]
        faces=[tuple(i-1 for i in f.CoordIndex) for f in mesh.Faces]
        return _cap_prism_area(vertices,faces,span)
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):return None
