"""Independent volume oracle for one closed direct IFC polygonal room body.

The Revit reference body's own planar outer and inner face loops are
integrated by signed fan tetrahedra. A directed-edge closure test refuses
non-manifold, open, or inconsistent shells; no candidate geometry or Qto
is used to determine the reference volume.
"""
import math
from collections import Counter, defaultdict

from quantity_oracle import DIMENSIONS, finite_number, scale
from room_prism_oracle import _horizontal_product, _horizontal_context


def _sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return math.fsum(x*y for x,y in zip(a,b))


def _polygon_vector(points):
    a = points[0]
    return tuple(math.fsum(v[k] for v in
        (_cross(_sub(points[i],a), _sub(points[i+1],a)) for i in range(1,len(points)-1)))
        for k in range(3))


def reference_room_polyhedron_volume(element, units):
    if not element.is_a("IfcSpace"):
        return None
    try:
        factor = scale(units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if factor is None or not _horizontal_product(element) or getattr(element, "HasOpenings", ()):
            return None
        reps = element.Representation.Representations
        bodies = [r for r in reps if r.RepresentationIdentifier == "Body"]
        if len(bodies) != 1 or len(bodies[0].Items) != 1 or not _horizontal_context(bodies[0]):
            return None
        body = bodies[0].Items[0]
        if (
            body.is_a() != "IfcPolygonalFaceSet"
            or body.Closed is not True
            or not body.Coordinates.is_a("IfcCartesianPointList3D")
            or len(body.Faces) > 10000
        ):
            return None
        raw = body.Coordinates.CoordList
        if not raw or len(raw) > 100000 or not all(
            len(p) == 3 and all(finite_number(v) for v in p) for p in raw
        ):
            return None
        points = [tuple(v*factor for v in p) for p in raw]
        origin = points[0]
        points = [_sub(p, origin) for p in points]
        mapping = tuple(body.PnIndex or range(1,len(points)+1))
        if any(not isinstance(i,int) or i <= 0 or i > len(points) for i in mapping):
            return None
        seen_edges = Counter()
        adjacency = defaultdict(set)
        signed = []
        # Coordinates are in metres. Match points at a micrometre, but use
        # original coordinates for all integrations and planarity tests.
        weld = lambda v: tuple(round(x/1e-6) for x in v)
        for face in body.Faces:
            if face.is_a() not in ("IfcIndexedPolygonalFace", "IfcIndexedPolygonalFaceWithVoids"):
                return None
            loops = [face.CoordIndex]
            if face.is_a() == "IfcIndexedPolygonalFaceWithVoids":
                loops += list(face.InnerCoordIndices)
            normal = None
            plane_point = None
            for indices in loops:
                if len(indices) < 3 or len(indices)>4096 or any(
                    not isinstance(i,int) or i <= 0 or i > len(mapping) for i in indices
                ):
                    return None
                polygon = [points[mapping[i-1]-1] for i in indices]
                keys = [weld(p) for p in polygon]
                if len(set(keys)) != len(keys):
                    return None
                vector = _polygon_vector(polygon)
                length = math.hypot(*vector)
                if not finite_number(length) or length <= 1e-12:
                    return None
                if normal is None:
                    normal = tuple(v/length for v in vector)
                    plane_point = polygon[0]
                elif _dot(normal,vector) >= -1e-10*length:
                    # The inner loop must subtract its area.
                    return None
                if any(abs(_dot(normal,_sub(p,plane_point))) > 1e-6 for p in polygon):
                    return None
                for a,b in zip(keys,keys[1:]+keys[:1]):
                    seen_edges[a,b]+=1
                    adjacency[a].add(b); adjacency[b].add(a)
                a=polygon[0]
                signed.extend(_dot(a,_cross(polygon[i],polygon[i+1]))/6
                              for i in range(1,len(polygon)-1))
        if not seen_edges or any(n!=1 or seen_edges[b,a]!=1 for (a,b),n in seen_edges.items()):
            return None
        visited=set()
        stack=[next(iter(adjacency))]
        while stack:
            p=stack.pop()
            if p not in visited:
                visited.add(p); stack.extend(adjacency[p])
        if len(visited)!=len(adjacency):
            return None
        volume=abs(math.fsum(signed))
        return volume if finite_number(volume) and volume>0 else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        return None
