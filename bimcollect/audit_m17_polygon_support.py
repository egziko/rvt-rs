#!/usr/bin/env python3
"""Source-authored triangles vs native IFC polygons: nonfitted support proof.

Native exporters may coalesce coplanar authored triangles into polygons and
retriangulate with different diagonals. This exact 2D partition check uses
reference vertex identities, not nearest-vertex-only or sampled closure.
The measured lifted-plane upper bound is numerical in 3D, not a solid proof.
"""
from collections import Counter, defaultdict
import numpy as np

def require(ok,msg):
    if not ok:raise ValueError(msg)

def orient(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def on(a,b,c):
    return orient(a,b,c)==0 and all(min(a[i],b[i])<=c[i]<=max(a[i],b[i]) for i in range(2))

def bad_intersection(a,b,c,d):
    """Only one shared endpoint may meet; overlap or crossing is refused."""
    shared={a,b}&{c,d}
    if len(shared)==2:return True
    if len(shared)==1:
        common=next(iter(shared));x=b if a==common else a;y=d if c==common else c
        return on(common,x,y) or on(common,y,x)
    ab1,ab2,cd1,cd2=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
    return ((ab1>0>ab2 or ab2>0>ab1) and (cd1>0>cd2 or cd2>0>cd1)) or (
        on(a,b,c) or on(a,b,d) or on(c,d,a) or on(c,d,b))

def interior_midpoint(poly,a,b):
    """Winding test in doubled exact coordinates, excluding boundary."""
    q=(a[0]+b[0],a[1]+b[1]);p=[(2*x,2*y) for x,y in poly]
    winding=0
    for u,v in zip(p,p[1:]+p[:1]):
        if on(u,v,q):return False
        if u[1]<=q[1]<v[1] and orient(u,v,q)>0:winding+=1
        if v[1]<=q[1]<u[1] and orient(u,v,q)<0:winding-=1
    return winding!=0

def twice_area(poly):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1]))

def partition_2d(positions,ids,triangles):
    """Exact dyadic 2D triangulation of one simple, non-selfcrossing polygon.

    Normalizes each triangle's planar orientation for support-only proof but
    returns how many original triangle windings disagreed with the polygon.
    No holes, crossing chords, duplicate triangles or skipped boundary station.
    """
    n=len(ids)
    require(3<=n<=512 and len(set(ids))==n,"invalid polygon indices")
    require(len(triangles)==n-2,"triangle count not polygon n-2")
    ratios=[[float(x).as_integer_ratio() for x in positions[i]] for i in ids]
    den=max(d for row in ratios for _,d in row)
    pt={i:tuple(num*(den//d) for num,d in row) for i,row in zip(ids,ratios)}
    poly=[pt[i] for i in ids]
    require(len(set(poly))==n,"coincident projected polygon vertices")
    area=twice_area(poly)
    require(area!=0,"zero polygon area")
    sign=1 if area>0 else -1
    boundary=list(zip(ids,ids[1:]+ids[:1]))
    for i,(a,b) in enumerate(boundary):
        for c,d in boundary[:i]:
            require(not bad_intersection(pt[a],pt[b],pt[c],pt[d]),"nonsimple polygon boundary")
    usage=defaultdict(lambda:[0,0]);seen=set();total=0;opposite=0
    for tri0 in triangles:
        t=tuple(tri0)
        require(len(t)==3 and len(set(t))==3 and all(i in pt for i in t),"invalid polygon triangle")
        k=tuple(sorted(t));require(k not in seen,"duplicate polygon triangle");seen.add(k)
        cross=orient(*[pt[i] for i in t]);require(cross!=0,"zero projected triangle")
        if cross*sign<0: t=(t[0],t[2],t[1]);opposite+=1
        total+=abs(cross)
        for a,b in zip(t,t[1:]+t[:1]):
            k=(min(a,b),max(a,b));usage[k][0]+=1;usage[k][1]+=1 if a<b else -1
    require(total==abs(area),"exact projected triangle/polygon area mismatch")
    bmap={(min(a,b),max(a,b)):1 if a<b else -1 for a,b in boundary}
    require(all(usage.get(k)==[1,v] for k,v in bmap.items()),"missing or split polygon boundary station")
    internal=[]
    for k,(num,direction) in usage.items():
        if k in bmap:continue
        require(num==2 and direction==0,"unpaired or reversed interior diagonal")
        a,b=k
        require(interior_midpoint(poly,pt[a],pt[b]),"interior diagonal not inside polygon")
        internal.append(k)
    all_edges=list(bmap)+internal
    for i,(a,b) in enumerate(all_edges):
        for c,d in all_edges[:i]:
            require(not bad_intersection(pt[a],pt[b],pt[c],pt[d]),"crossing or overlapping triangulation edges")
    require(len(internal)==n-3,"incorrect interior diagonal count")
    return {"triangles":len(triangles),"interior_diagonals":len(internal),
            "triangles_opposite_polygon_winding":opposite}

def finite_points(a):
    a=np.asarray(a,dtype=float)
    require(a.ndim==2 and a.shape[1]==3 and 0<len(a)<=10000 and np.isfinite(a).all(),"invalid point array")
    return a

def unique_mesh_vertex_map(mesh,ref,limit):
    """Every mesh point must resolve uniquely to one exact reference vertex ID."""
    mesh=np.asarray(mesh,dtype=float);ref=finite_points(ref)
    require(mesh.ndim==3 and mesh.shape[1:]==(3,3) and np.isfinite(mesh).all(),"bad triangle array")
    u,inv=np.unique(mesh.reshape(-1,3),axis=0,return_inverse=True)
    require(len(u)==len(ref),"source/reference unique coordinate count mismatch")
    mapping=[];maximum=0.
    for p in u:
        ds=np.linalg.norm(ref-p,axis=1);hits=np.flatnonzero(ds<=limit)
        require(len(hits)==1,"no unique referenced polygon vertex within corner limit")
        mapping.append(int(hits[0]));maximum=max(maximum,float(ds[hits[0]]))
    require(len(set(mapping))==len(ref),"duplicate or omitted reference coordinate")
    mapping=np.asarray(mapping);by_ref=np.empty_like(ref);by_ref[mapping]=u
    return mapping[inv].reshape(-1,3),by_ref,maximum

def assign(triangles,polygons):
    memberships=defaultdict(set)
    for i,p in enumerate(polygons):
        for v in p:memberships[v].add(i)
    groups=[[] for _ in polygons]
    for t in triangles:
        t=tuple(map(int,t))
        owners=set.intersection(*(memberships[v] for v in t))
        require(len(owners)==1,"not a unique raw polygon triangle assignment")
        groups[next(iter(owners))].append(t)
    require(all(groups),"empty polygon support")
    return groups

def plane(coords):
    """Construct a common near-planar surrogate preserving two coordinates.

    Use maximal triangle with first point; use the dominant normal coordinate
    for projection. The discrete partition is exact on the two stored f64
    coordinates and the offset is independently measured in 3D.
    """
    p=coords[0];best=None;norm=0.
    for i in range(1,len(coords)):
        for j in range(i+1,len(coords)):
            n=np.cross(coords[i]-p,coords[j]-p);nn=np.linalg.norm(n)
            if nn>norm:best=n;norm=nn
    require(best is not None and np.isfinite(norm) and norm>0,"no polygon plane")
    drop=int(np.argmax(np.abs(best)));keep=[k for k in range(3) if k!=drop]
    lift=coords.copy()
    lift[:,drop]=p[drop]-(coords[:,keep]-p[keep])@best[keep]/best[drop]
    require(np.isfinite(lift).all(),"nonfinite surrogate")
    return keep,lift

def compare(raw,kernel,ref_vertices,polygons,tolerance_ft):
    raw=np.asarray(raw,dtype=float);kernel=np.asarray(kernel,dtype=float)
    ref=finite_points(ref_vertices)
    require(np.isfinite(tolerance_ft) and tolerance_ft>=0,"invalid corner tolerance")
    require(len(polygons) and set(v for poly in polygons for v in poly)==set(range(len(ref))),
            "reference polygon vertex inventory mismatch")
    a,apts,ac=unique_mesh_vertex_map(raw,ref,tolerance_ft)
    b,bpts,bc=unique_mesh_vertex_map(kernel,ref,tolerance_ft)
    aa,bb=assign(a,polygons),assign(b,polygons)
    failures=Counter();done=0;matched_a=matched_b=0;opposite_a=opposite_b=0;largest=0.;max_ref_plane=0.
    for ids,at,bt in zip(polygons,aa,bb):
        try:
            keep,lift=plane(ref[ids])
            t2=ref[:,keep]
            qa=partition_2d(t2,ids,at)
            qb=partition_2d(t2,ids,bt)
            ua=float(np.linalg.norm(apts[ids]-lift,axis=1).max())
            ub=float(np.linalg.norm(bpts[ids]-lift,axis=1).max())
            rp=float(np.linalg.norm(ref[ids]-lift,axis=1).max())
            require(max(rp,ua,ub)<=tolerance_ft*2+1e-12,"reference polygon plane offset above bound")
            largest=max(largest,ua+ub+1e-12);max_ref_plane=max(max_ref_plane,rp)
            done+=1;matched_a+=len(at);matched_b+=len(bt)
            opposite_a+=qa["triangles_opposite_polygon_winding"]
            opposite_b+=qb["triangles_opposite_polygon_winding"]
        except ValueError as e:
            failures[str(e)]+=1
    complete=done==len(polygons)
    return {"reference_vertices":len(ref),"reference_polygons":len(polygons),
            "polygon_size_histogram":dict(sorted(Counter(len(x) for x in polygons).items())),
            "unique_source_vertex_bijection":True,"unique_kernel_vertex_bijection":True,
            "source_corner_max_ft":ac,"kernel_corner_max_ft":bc,
            "polygons_with_exact_2d_partition_support":done,
            "source_matched_triangles":matched_a,"kernel_matched_triangles":matched_b,
            "source_total_triangles":len(raw),"kernel_total_triangles":len(kernel),
            "source_opposite_polygon_winding_triangles":opposite_a,
            "kernel_opposite_polygon_winding_triangles":opposite_b,
            "max_reference_plane_offset_ft":max_ref_plane,
            "failures":dict(failures),"complete_polygon_support":complete,
            "numerical_continuous_surface_upper_ft":largest if complete else None,
            "closed_solid_certified":False}
