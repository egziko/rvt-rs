"""Pure exact witness for one native CylSurf band strip; no converter mutation.

This isolates a source-generator observation: band_mesh emits both fixed
triangles of a quadrilateral even if the lower and upper ring crossings at
one end have *identical binary64 UV parameters*. Only that literal evaluated generator
parameter identity can admit a hypothetical omission of its zero-area half.
The caller needs actual generator UV/XYZ/normal evidence and native owner,
face, material/region/run association before a change is considered. This
standalone kernel does not receive those records in normal production use.
"""
from __future__ import annotations

import math
import struct


def bits(value):
    return struct.pack(">d",float(value))


def point_key(point):
    return tuple(bits(x) for x in point)


def exact_triangle_nonzero(points):
    ratios=[[x.as_integer_ratio() for x in p] for p in points]
    d=max(den for row in ratios for _,den in row)
    a,b,c=[tuple(n*(d//den) for n,den in row) for row in ratios]
    u=[b[k]-a[k] for k in range(3)]
    v=[c[k]-a[k] for k in range(3)]
    return any((u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]))


def signed_boundary(triangles,keys):
    counts={}
    for tri in triangles:
        for a,b in zip(tri,tri[1:]+tri[:1]):
            a,b=keys[a],keys[b]
            if a==b:
                continue
            key=tuple(sorted((a,b)))
            counts[key]=counts.get(key,0)+(1 if a<b else -1)
    return {k:v for k,v in counts.items() if v}


def witness(u,lower,upper,xyz,normals,orient):
    """Return (kept ordinal, dropped ordinal) or None.

    The four vertices are band_mesh's existing layout:
    [(u0,low0),(u1,low1),(u1,high1),(u0,high0)].
    The kernel never moves, rewrites or merges their coordinates.
    A successful mathematical witness is only a local pair proof.
    """
    if (type(orient) is not bool or any(len(v)!=2 for v in (u,lower,upper))
            or len(xyz)!=4 or len(normals)!=4
            or any(len(p)!=3 for p in (*xyz,*normals))
            or any(not math.isfinite(x) for p in (u,lower,upper,*xyz,*normals) for x in p)):
        return None
    if not u[0]<u[1] or any(upper[i]<lower[i] for i in range(2)):
        return None
    widths=[upper[i]-lower[i] for i in range(2)]
    # This is the existing band_mesh both-side skip and not a new tolerance.
    if all(abs(w)<=1e-9 for w in widths):
        return None
    collapse=[bits(lower[i])==bits(upper[i]) for i in range(2)]
    if sum(collapse)!=1:
        return None
    side=0 if collapse[0] else 1
    # The other end must actually be positive width, not just a signed-zero
    # representation mismatch. Signed zero is not used as a merging rule.
    if widths[1-side]<=0:
        return None
    pair=(0,3) if side==0 else (1,2)
    uv=((u[0],lower[0]),(u[1],lower[1]),(u[1],upper[1]),(u[0],upper[0]))
    if any(point_key(values[pair[0]])!=point_key(values[pair[1]]) for values in (uv,xyz,normals)):
        return None
    old=((0,1,2),(0,2,3)) if orient else ((0,2,1),(0,3,2))
    drop=1 if side==0 else 0
    keep=1-drop
    if not all(i in old[drop] for i in pair):
        return None
    if exact_triangle_nonzero(tuple(xyz[i] for i in old[drop])):
        return None
    if not exact_triangle_nonzero(tuple(xyz[i] for i in old[keep])):
        return None
    if any(not any(x!=0 for x in n) for n in normals):
        return None
    keys=tuple((point_key(p),point_key(q),point_key(n)) for p,q,n in zip(uv,xyz,normals))
    if signed_boundary(old,keys)!=signed_boundary((old[keep],),keys):
        return None
    return keep,drop
