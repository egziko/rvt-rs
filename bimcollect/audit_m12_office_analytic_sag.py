#!/usr/bin/env python3
"""Office WC analytic cylinder discrepancy witness, local research only."""
import collections,json,sys,pathlib,hashlib
import numpy as np
import ifcopenshell,ifcopenshell.geom
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent));sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools/re"))
import audit_m11_faceted_surfaces as old
from ifc_common import site_frame,lost_items
from mesh_bodies_vs_ifc import surface_distance,volume
old.np=np;old.ifcopenshell=ifcopenshell;old.site_frame=site_frame;old.lost_items=lost_items;old.surface_distance=surface_distance;old.volume=volume
MM=304.8
def require(x,m):
    if not x:raise ValueError(m)
def cyl_coords(points,c):
    d=points-np.asarray(c["center"]);x=d@np.asarray(c["x_vec"]);y=d@np.asarray(c["y_vec"]);v=d@np.asarray(c["z_vec"])
    u=np.arctan2(y,x);middle=np.mean(c["u_range"]);u += np.rint((middle-u)/(2*np.pi))*2*np.pi
    return u,v,np.hypot(x,y)
def inside_cyl(points,c,eps=3e-6):
    u,v,r=cyl_coords(points,c)
    return ((abs(r-c["radius"])<=eps).all() and
            (u>=c["u_range"][0]-eps).all() and (u<=c["u_range"][1]+eps).all() and
            (v>=c["v_range"][0]-eps).all() and (v<=c["v_range"][1]+eps).all())
def source_parts(rows,root):
    out={}
    for x in rows:
        if x.get("root")!=root or x["kind"]!="local_face":continue
        mesh=x["mesh"];tag=x["face_tag"]
        require(tag not in out,"unexpected split face")
        carrier=[a for a in rows if a.get("root")==root and a["kind"]=="carrier" and a["source_owner"]==x["source_owner"] and a["object_index"]==x["carrier_index"]]
        require(len(carrier)==1,"ambiguous carrier transform")
        tf=np.asarray(carrier[0]["world_transform"],dtype=float)
        require(np.allclose(tf[:3,:3].T@tf[:3,:3],np.eye(3),atol=1e-12,rtol=0),"nonrigid placement")
        local=old.arr_triangles(mesh,False)
        rebuilt=old.arr_triangles(dict(mesh,world_transform=tf),True)
        prod=[a for a in rows if a.get("root")==root and a["kind"]=="ordinary_mesh" and a["face_tag"]==tag]
        require(len(prod)==1,"ambiguous ordinary source")
        actual=old.arr_triangles(prod[0],False)
        require(len(local)==len(actual) and np.allclose(rebuilt,actual,atol=1e-12,rtol=0),"local/native placement mismatch")
        out[tag]=(local,mesh,tf)
    return out
def degenerate(tri):
    q=np.rint(tri*1e6).astype(np.int64)
    dups=(q[:,0]==q[:,1]).all(axis=1)|(q[:,0]==q[:,2]).all(axis=1)|(q[:,1]==q[:,2]).all(axis=1)
    d=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
    mask=dups|(d<=1e-12)
    lengths=np.linalg.norm(tri-np.roll(tri,1,axis=1),axis=2)
    return {"rounded_or_area_degenerate":int(mask.sum()),"exact_zero_area":int((d==0).sum()),
      "tiny_positive_area":int(((d>0)&(d<=1e-12)).sum()),
      "flagged_max_shortest_edge_mm":float(lengths[mask].min(axis=1).max(initial=0)*MM),
      "flagged_max_longest_edge_mm":float(lengths[mask].max(axis=1).max(initial=0)*MM),
      "flagged_triangle_area_mm2":float(d[mask].sum()/2*MM*MM)}
def main():
    rows=list(map(json.loads,open(sys.argv[1])));file=pathlib.Path(sys.argv[2])
    require(old.sha(file)==old.PIN_REF,"reference pin")
    model=ifcopenshell.open(str(file))
    for root in old.WITNESSES:
        _,items=old.mesh_from_ifc(model,root,parts=True)
        ref=items[old.REFERENCE_ITEMS[root][1]]
        parts=source_parts(rows,root)
        # All ordinary source faces share one carrier and rigid transform.
        matrix=next(iter(parts.values()))[2]
        require(all(np.array_equal(tf,matrix) for _,_,tf in parts.values()),"mixed transform")
        rr=(ref-matrix[:3,3])@matrix[:3,:3]
        candidates=collections.defaultdict(list);unknown=[]
        for i,tri in enumerate(rr):
            matches=[]
            for tag,(ours,mesh,_) in parts.items():
                c=mesh.get("analytic_surface")
                if c is not None:
                    if inside_cyl(tri,c):matches.append(tag)
                else:
                    n=np.asarray(mesh["normal"])
                    plane=ours[0,0]
                    if abs((tri-plane)@n).max()<=3e-6 and surface_distance(tri,ours)<1e-5:matches.append(tag)
            if len(matches)==1:candidates[matches[0]].append(i)
            else:unknown.append((i,matches))
        print(json.dumps({"root":root,"reference_triangle_count":len(rr),
           "unique_face_match":sum(map(len,candidates.values())),"unmatched_or_ambiguous":unknown},sort_keys=True),flush=True)
        for tag,(ours,mesh,_) in parts.items():
            r=rr[candidates[tag]];c=mesh.get("analytic_surface")
            row={"root":root,"tag":tag,"class":"CylSurf" if c else "Plane",
              "source_triangles":len(ours),"reference_triangles_unique":len(r),
              "source_degeneracy_local":degenerate(ours),
              "source_degeneracy_world":degenerate(old.arr_triangles(dict(mesh,world_transform=matrix),True))}
            if c and len(r):
                u,v,rad=cyl_coords(r.reshape(-1,3),c)
                spans=np.diff(np.stack((u.reshape(-1,3).min(axis=1),u.reshape(-1,3).max(axis=1)),axis=1),axis=1).ravel()
                radius=c["radius"]
                sag=radius*(1-np.cos(spans/2))
                points=old.samples(r)
                ru,rv,rs=cyl_coords(points,c)
                ou,ov,os=cyl_coords(old.samples(ours),c)
                row.update(radius_ft=radius,reference_vertex_radial_max_mm=float(abs(rad-radius).max()*MM),
                    reference_chord_span_max_deg=float(np.degrees(spans.max())),
                    reference_chord_sag_bound_max_mm=float(sag.max()*MM),
                    reference_chord_samples_radial_max_mm=float(abs(rs-radius).max()*MM),
                    candidate_surface_chord_samples_radial_max_mm=float(abs(os-radius).max()*MM),
                    ref_samples_to_candidate_mm=surface_distance(points,ours)*MM,
                    ref_vertices_to_candidate_mm=surface_distance(r.reshape(-1,3),ours)*MM,
                    candidate_samples_to_ref_mm=surface_distance(old.samples(ours),r)*MM,
                    reference_sample_uv_in_bounds=bool((ru>=c["u_range"][0]-1e-5).all() and (ru<=c["u_range"][1]+1e-5).all()
                      and (rv>=c["v_range"][0]-1e-5).all() and (rv<=c["v_range"][1]+1e-5).all()))
            print(json.dumps(row,sort_keys=True),flush=True)
if __name__=="__main__":main()
