#!/usr/bin/env python3
"""M19 carrier417 worst reverse native chord samples; no geometry promotion."""
import argparse,json
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon,Point
import audit_m19_complete_body as m
from audit_m19_reference_chord417 import ruled,MM,ROOT
from audit_m19_reference_chord import closest_max
r=m.ref;need=m.require
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("repo","reference","scope","source","raw","bvh"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r.wc.setup(a.repo);r.wc.MAX_TRIANGLES=m.MAX_TRIANGLES;m.enable_bvh(a.bvh)
    pin=r.PINS["office"];need(r.digest(a.reference)==pin["reference"],"reference hash")
    h,s,c=m.scope_rows(m.read(a.scope),pin);rows=list(m.read(a.source));raw=list(m.read(a.raw))
    need(rows[0]["model_sha256"]==raw[0]["file_sha"]==pin["rvt"] and raw[-1]["kind"]=="pointer_census" and set(raw[0]["roots"])==pin["targets"],"public source scope")
    rm=r.wc.ifc.open(str(a.reference));ps=[x for x in rm.by_type("IfcSanitaryTerminal") if x.Tag==str(ROOT)]
    need(len(ps)==1 and ps[0].Name==f'{pin["family"]}:{pin["type"]}:{ROOT}',"exact reference product")
    parts=m.native_parts(rm,ps[0],r.site_frame(rm));prims={}
    for p in rows:
        if p.get("kind")=="primitive" and p["root"]==ROOT:
            key=(p["owner"],p["carrier"],p["face_index"],p["tag"])
            need(key not in prims,"duplicate native source face")
            prims[key]=m.checked_mesh(p,c[ROOT][key[:2]],p.get("coordinate_frame",rows[0]["coordinate_frame"]))
    expected={(*key,f["face_index"],f["tag"]) for key,q in c[ROOT].items() for f in q["faces"]}
    need(set(prims)==expected,"incomplete source primitive census")
    source=np.concatenate(list(prims.values()));dist=lambda pts,ts:r.wc.surface_distance(np.asarray(pts).reshape(-1,3),ts)*MM
    out=[]
    for n,tag in ((282,12),(1010,59)):
        leaves=[k for k,(cls,t) in parts.items() if cls=="IfcPolygonalFaceSet" and len(t)==n]
        need(len(leaves)==1,"measured native polygon leaf scope")
        tri=parts[leaves[0]][1];T,P,reverse,ve=closest_max(tri,source)
        near=sorted((dist([P],t),key) for key,t in prims.items());key=near[0][1]
        need(key[1]==417 and key[-1]==tag and abs(near[0][0]-reverse)<1e-7,"worst reverse native source face scope")
        sc=c[ROOT][key[:2]]
        old=[q for q in raw if q.get("kind")=="carrier" and q["root"]==ROOT and (q["owner"],q["carrier"])==key[:2]]
        need(len(old)==1 and old[0]["owner_body_sha"]==sc["owner_sha"] and old[0]["transform"]==sc["transform"],"raw carrier proof")
        f=[x for x in raw if x.get("kind")=="raw_face" and (x["owner"],x["carrier"],x["face"])==key[:3]]
        need(len(f)==1 and f[0]["tag"]==tag and f[0]["spans_reread"]>0,"raw source face proof")
        M=m.rigid(sc["transform"]);loc=lambda q:(q-M[:3,3])@M[:3,:3]
        ev,inv,poly,gap=ruled(f[0]);vertices=[inv(q) for q in loc(T)]
        uv=np.array([q[1] for q in vertices]);res=max(q[0] for q in vertices)
        native,puv=inv(loc(P))
        pairs=[(i,j) for i,j in [(0,1),(1,2),(2,0)] if np.linalg.norm((T[i]+T[j])/2-P)<1e-10]
        need(len(pairs)==1,"worst reverse sample not unique edge midpoint")
        i,j=pairs[0];uv_mid=(uv[i]+uv[j])/2
        sag=np.linalg.norm(ev(uv_mid)-loc(P))*MM
        outside=max(poly.distance(Point(q)) for q in [*uv,puv,uv_mid]);area=Polygon(uv).difference(poly).area
        need(res<1e-5 and outside<1e-7 and area<1e-8 and abs(native-reverse)<.2 and abs(sag-reverse)<.2,"unexplained worst reverse coarse chord")
        out.append(dict(reference_leaf_triangle_count=n,native_ruled_face_tag=tag,
            all_reference_leaf_vertices_to_full_source_max_mm=dist(np.unique(tri.reshape(-1,3),axis=0),source),
            worst_reference_leaf_reverse_sample_mm=reverse,all_three_reference_triangle_vertices_native_inverse_max_mm=float(res),
            worst_reference_chord_point_nearest_native_analytic_mm=float(native),affine_uv_midpoint_native_chord_sag_mm=float(sag),
            maximum_trim_uv_domain_distance=float(outside),triangle_uv_outside_area=float(area),worst_sample_is_edge_midpoint=True))
    print(json.dumps(dict(source_sha=pin["rvt"],reference_sha=pin["reference"],worst_reverse_samples_only=True,whole_body_certified=False,
        continuous_reference_error_bound_certified=False,leaves=out),indent=2,sort_keys=True))
if __name__=="__main__":main()

