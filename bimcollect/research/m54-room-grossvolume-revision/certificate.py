"""Review-only proof of a narrow, complete native six-plane room prism.

The measured inputs are the current native RoomElem's own stored height and
bounded solid face/edge topology. No IFC data, Qto, mesh or AABB is consumed.
"""
import math
from collections import Counter, defaultdict

TOL = 1e-8
FT = 0.3048

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def finite(v):
    return type(v) in (float, int) and math.isfinite(v)

def d(a, b):
    return math.dist(a, b)

def vec(a, n):
    require(len(a) == n and all(finite(x) for x in a), "invalid vector")
    return tuple(a)

def dot(a, b):
    return sum(x*y for x,y in zip(a,b))

def xyz(f, uv):
    return tuple(f["origin"][i] + f["u"][i]*uv[0] + f["v"][i]*uv[1]
                 for i in range(3))

def corners(f):
    u0,v0,u1,v1 = f["uv_box"]
    return [(u0,v0),(u1,v0),(u1,v1),(u0,v1)]

def nearest(x, candidates):
    matched = [i for i,p in enumerate(candidates) if d(x,p) <= TOL]
    require(len(matched) == 1, "corner absent or ambiguous")
    return matched[0]

def cert(row):
    require(row.get("owner_count")==1 and row.get("channel")==102 and
            row.get("status")=="complete_bounded_graph" and
            row.get("class")=="RoomElem" and row.get("diagnostic") is None and
            row.get("source_graph_faces",0)>=2 and
            isinstance(row.get("guid"),str) and len(row["guid"])==22,
            "invalid current owner")
    h=row["height"]
    require(finite(h) and h>TOL, "invalid stored room height")
    require(len(row["solids"])==1, "solid ownership not unique")
    solid=row["solids"][0]
    require(solid["direct_tag"] and len(solid["faces"])==6,
            "missing exact solid header or six-face walk")
    topo=solid["topology"]
    require(topo and len(topo["faces"])==6 and len(topo["edges"])==12,
            "bounded solid topology absent")
    faces={}
    for entry in topo["faces"]:
        k,f=entry["index"],entry["face"]
        require(type(k)==int and k not in faces and f is not None and
                f["cylinder"] is False, "invalid planar face")
        origin,u,v,uv = (vec(f[key], n) for key,n in
                         (("origin",3),("u",3),("v",3),("uv_box",4)))
        require(abs(dot(u,u)-1)<=TOL and abs(dot(v,v)-1)<=TOL and
                abs(dot(u,v))<=TOL, "nonrigid face frame")
        require(uv[2]-uv[0]>TOL and uv[3]-uv[1]>TOL,
                "invalid face extent")
        faces[k]=f
    # Ensure independent bounded index decoder and raw six-face walk agree;
    # compare exact face geometry, not native identity or count alone.
    require(all(sum(w==f for w in solid["faces"])==1 for f in faces.values()),
            "raw face walk diverges from bounded topology")
    incident=defaultdict(set)
    neighbours=set()
    vertexes=[]
    edgekeys=set()
    incidence=Counter()
    max_res=0
    for e in topo["edges"]:
        a,b=e["faces"]
        require(a in faces and b in faces and a!=b, "invalid incident face pair")
        pair=frozenset((a,b)); require(pair not in neighbours, "repeated face pair")
        neighbours.add(pair)
        uv=[vec(x,2) for x in e["uv"]]
        require(len(uv)==4, "invalid paired edge endpoints")
        for f_id, i,j in ((a,0,2),(b,1,3)):
            ss=corners(faces[f_id])
            ia,ib=nearest(uv[i],ss),nearest(uv[j],ss)
            require((ia-ib)%4 in (1,3), "non-boundary or degenerate edge")
            key=frozenset((ia,ib));require(key not in incident[f_id], "repeated UV side")
            incident[f_id].add(key)
        pts=[xyz(faces[k],uv[i]) for i,k in enumerate((a,b,a,b))]
        residual=max(d(pts[0],pts[1]),d(pts[2],pts[3]))
        require(residual<=TOL and d(pts[0],pts[2])>TOL, "reciprocal endpoints disagree")
        max_res=max(max_res,residual)
        use=[]
        for p in (pts[0],pts[2]):
            matches=[i for i,x in enumerate(vertexes) if d(x,p)<=TOL]
            require(len(matches)<=1,"ambiguous source vertex")
            if matches: use.append(matches[0])
            else: use.append(len(vertexes));vertexes.append(p)
        key=frozenset(use)
        require(len(key)==2 and key not in edgekeys,"degenerate or duplicate native edge")
        edgekeys.add(key)
        incidence.update(use)
    require(len(incident)==6 and all(len(x)==4 for x in incident.values()) and
            len(vertexes)==8 and set(incidence.values())=={3}, "incomplete cuboid topology")
    # Caps must be horizontal; every side must be vertical and span both
    # cap heights. These checks prove an unvoided rectangular prism, not a
    # box substituted for the actual curved/skew/sloped/cut room.
    low,high=min(p[2] for p in vertexes),max(p[2] for p in vertexes)
    require(abs((high-low)-h)<=TOL, "height not corroborated by full prism")
    caps=[];walls=[]
    for f in faces.values():
        pts=[xyz(f,c) for c in corners(f)]
        lo,hi=min(x[2] for x in pts),max(x[2] for x in pts)
        if abs(f["u"][2])<=TOL and abs(f["v"][2])<=TOL and hi-lo<=TOL:
            require(min(abs(lo-low),abs(lo-high))<=TOL,"internal horizontal face")
            caps.append((lo,pts,f))
        else:
            require((abs(abs(f["u"][2])-1)<=TOL and abs(f["v"][2])<=TOL or
                     abs(abs(f["v"][2])-1)<=TOL and abs(f["u"][2])<=TOL) and
                    abs(lo-low)<=TOL and abs(hi-high)<=TOL,"nonfull-height vertical side")
            walls.append(f)
    require(len(caps)==2 and len(walls)==4, "both explicit caps required")
    caps.sort(key=lambda x:x[0]); require(abs(caps[0][0]-low)<=TOL and
                                         abs(caps[1][0]-high)<=TOL, "wrong cap heights")
    floor,ceil=caps
    require(len({nearest(p[:2],[q[:2] for q in ceil[1]]) for p in floor[1]})==4,
            "caps' native plan footprints differ")
    u0,v0,u1,v1=floor[2]["uv_box"]
    area=(u1-u0)*(v1-v0)
    require(finite(area) and area>0 and finite(area*h), "nonpositive native geometry")
    return {"area_m2":area*FT**2, "height_m":h*FT,
            "volume_m3":area*h*FT**3,
            "maximum_reciprocal_endpoint_error_ft":max_res,
            "reciprocal_endpoint_pairs":24}
