#!/usr/bin/env python3
"""Pinned public M19 representative reference chord analysis. No geometry creation.
Only the two worst reverse reference-leaf samples of the representative v4
candidate are evaluated here. Not a whole-body chord or watertightness proof.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
import audit_m19_complete_body as m
r=m.ref
need=m.require
MM=304.8
ROOT=2318627

def closest_max(tri,source):
    dist=lambda pts:r.wc.surface_distance(np.asarray(pts).reshape(-1,3),source)*MM
    full=dist(r.wc.m11.samples(tri))
    ids=np.arange(len(tri))
    while len(ids)>1:
        k=len(ids)//2;left,right=ids[:k],ids[k:]
        dl=dist(r.wc.m11.samples(tri[left]));dr=dist(r.wc.m11.samples(tri[right]))
        ids=left if dl>=dr else right
    triangle=tri[ids[0]];ps=r.wc.m11.samples(triangle[None])
    errs=np.asarray([dist([p]) for p in ps])
    k=int(np.argmax(errs))
    need(abs(errs[k]-full)<1e-8,"worst exact sample localization")
    need(np.linalg.norm(triangle-ps[k],axis=1).min()>1e-8,"worst point is not a chord sample")
    return triangle,ps[k],float(errs[k]),[dist([p]) for p in triangle]

def native_local(raw,scope,carrier,face):
    cs=[x for x in raw if x.get("kind")=="carrier" and x["root"]==ROOT and x["carrier"]==carrier]
    need(len(cs)==1,"exact source carrier")
    c=cs[0];key=(c["owner"],c["carrier"]);s=scope[ROOT][key]
    need(s["owner_sha"]==c["owner_body_sha"] and c["transform"]==s["transform"],"exact current source owner/pose mismatch")
    rs=[x for x in raw if x.get("kind")=="raw_face" and x["owner"]==c["owner"] and x["carrier"]==carrier and x["face"]==face]
    need(len(rs)==1 and rs[0]["spans_reread"]>0,"exact source face/span absent")
    M=m.rigid(c["transform"]);return rs[0],lambda a:(a-M[:3,3])@M[:3,:3]

def ellipse_chord(tri,point,reverse,vertex_err,face,local):
    need(face["class"]=="RuledSurf" and face["tag"]==113 and len(face["loops"])==1,"wrong elliptical ruled source")
    p1,p2=[x["fields"] for x in face["profiles"]]
    need(all(x["class"]=="GEllipse" for x in face["profiles"]),"not two native ellipses")
    for k in ("m_endParams","m_xLen","m_yLen","m_xVec","m_yVec"):
        need(p1[k]==p2[k],"different ellipse profiles")
    c1=np.asarray(p1["m_center"]);c2=np.asarray(p2["m_center"]);w=c2-c1
    x=np.asarray(p1["m_xVec"]);y=np.asarray(p1["m_yVec"]);a=p1["m_xLen"];b=p1["m_yLen"]
    drange=p1["m_endParams"][1]-p1["m_endParams"][0]
    need(p1["m_endParams"][0]==0. and abs(drange-math.pi)<1e-12 and a>b>0.,"unmeasured ellipse range")
    need(abs(x@y)<1e-12 and abs(np.linalg.norm(x)-1.)<1e-12 and abs(np.linalg.norm(y)-1.)<1e-12
         and abs(w@x)<1e-12 and abs(w@y)<1e-12 and w@w>0.,"nonorthogonal ruling")
    # Prove the part of the measured trim containing this triangular UV chord.
    edges={e["edge"]:np.asarray(e["uv"]) for e in face["loops"][0]["edges"]}
    need(set(edges)=={323,361,366,362,340,341},"unexpected ruled trim topology")
    need(abs(edges[323][:,1]).max()<1e-12 and abs(edges[361][:,0]-1.).max()<1e-12 and
         abs(edges[366][:,1]+1.).max()<1e-12 and abs(edges[362][:,0]-.5).max()<1e-12 and
         edges[340][:,0].max()<.5+1e-12 and abs(edges[341][:,0]).max()<1e-12,
         "right-half native trim not witnessed")
    need(abs(edges[323][:,0].min())<1e-12 and abs(edges[323][:,0].max()-1.)<1e-12
         and abs(edges[361][:,1].min()+1.)<1e-12 and abs(edges[361][:,1].max())<1e-12
         and abs(edges[366][:,0].min()-.5)<1e-12 and abs(edges[366][:,0].max()-1.)<1e-12,"right-half native trim bounds")
    pts=local(tri);p=local(point)
    v=(pts-c1)@w/(w@w);ell=pts-c1-v[:,None]*w
    theta=np.arctan2(ell@y/b,ell@x/a)
    u=theta/drange
    uv=np.column_stack((u,v))
    need((u>=.5-1e-12).all() and (u<=1.+1e-12).all() and (v>=-1.-1e-12).all() and (v<=1e-12).all(),
         "triangle not on proved native right-half domain")
    def ev(uv):
        u,v=uv[...,0],uv[...,1];theta=u*drange
        return c1+v[...,None]*w+np.cos(theta)[...,None]*a*x+np.sin(theta)[...,None]*b*y
    residual=np.linalg.norm(ev(uv)-pts,axis=1)*MM
    need(residual.max()<1e-7 and max(vertex_err)<1e-5,"reference vertices not exact same native ruled surface")
    pairs=[(i,j) for i,j in ((0,1),(1,2),(2,0)) if np.linalg.norm((pts[i]+pts[j])/2-p)<1e-10]
    need(len(pairs)==1,"worst reverse sample not unique triangle chord midpoint")
    i,j=pairs[0];mid=(uv[i]+uv[j])/2
    chord_sag=np.linalg.norm(ev(mid)-p)*MM
    # Analytic nearest-point stationary polynomial for ellipse (orthogonal
    # straight ruling). Evaluate every real nonnegative tan(theta/2) root
    # and interval endpoints. This is numeric algebra, not interval proof.
    z=p-c1;px=z@x;py=z@y;v0=z@w/(w@w);A=b*b-a*a
    values=np.roots([b*py,2*a*px-2*A,0.,2*A+2*a*px,-b*py])
    theta=[0.,math.pi]+[2*math.atan(t.real) for t in values if abs(t.imag)<1e-10 and t.real>=0.]
    d=sorted((math.hypot(a*math.cos(q)-px,b*math.sin(q)-py)*MM,q/drange) for q in theta)
    nearest,uu=d[0]
    need(.5<uu<1. and -1.<v0<0.,"nearest analytical point outside measured trim")
    need(nearest>1. and abs(nearest-reverse)<.2,"coarse reference error not reproduced by native ellipse")
    return dict(reference_triangle_vertex_native_analytic_max_residual_mm=float(residual.max()),
        reference_triangle_vertex_source_mesh_max_distance_mm=max(vertex_err),
        reference_worst_reverse_sample_to_source_mesh_mm=reverse,
        exact_affine_uv_chord_midpoint_to_native_surface_mm=float(chord_sag),
        native_ellipse_numeric_stationary_nearest_distance_mm=float(nearest),
        source_mesh_vs_native_ellipse_sample_distance_delta_mm=float(abs(nearest-reverse)),
        nearest_analytic_point_within_proved_trim=True,coarse_reference_chord_length_mm=float(np.linalg.norm(pts[i]-pts[j])*MM),
        all_three_triangle_vertices_on_same_native_ruled_surface=True)

def raw_leaf(model,prod,fr,leaf):
    rep,leaves=r.wc.body_leaf_items(prod);root=np.asarray(r.wc.placement.get_local_placement(prod.ObjectPlacement));out=[]
    def walk(item,mx):
        if item.is_a()=="IfcMappedItem":
            mm=mx@r.wc.placement.get_mappeditem_transformation(item)
            for child in item.MappingSource.MappedRepresentation.Items:walk(child,mm)
        elif item.id()==leaf:
            need(item.is_a()=="IfcPolygonalFaceSet" and not item.PnIndex,"unsupported reference polygon leaf")
            v=np.asarray(item.Coordinates.CoordList,dtype=float)
            need(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all(),"bad native reference vertices")
            out.append((item,fr[2]((v@mx[:3,:3].T+mx[:3,3])*fr[1])))
    for item in rep.Items:walk(item,root)
    need(len(out)==1 and leaf in leaves,"native reference leaf not unique")
    return out[0]

def cylinder_chord(tri,point,reverse,face,local,item,xyz):
    need(face["class"]=="CylSurf" and face["tag"]==81,"wrong cylindrical source")
    f=face["surface_fields"];c=np.asarray(f["m_center"]);x=np.asarray(f["m_xVec"]);y=np.asarray(f["m_yVec"]);z=np.asarray(f["m_zVec"]);rad=f["m_radius"]
    env=f["m_Envelope"]["m_corners"]
    need(np.allclose(np.stack([x,y,z])@np.stack([x,y,z]).T,np.eye(3),atol=1e-10,rtol=0),"invalid cylinder basis")
    matches=[]
    for rf in item.Faces:
        ids=np.array(rf.CoordIndex)-1
        need(ids.min()>=0 and ids.max()<len(xyz),"bad raw reference face index")
        p=xyz[ids]
        if np.linalg.norm(tri[:,None]-p[None,:],axis=-1).min(axis=1).max()<1e-9:matches.append(p)
    need(len(matches)==1 and len(matches[0])==6,"unique six-corner raw reference polygon not found")
    p=local(matches[0]);d=p-c
    rho=np.hypot(d@x,d@y);u=np.arctan2(d@y,d@x);u=np.where(u<env[0][0]-1e-10,u+2*math.pi,u);v=d@z
    levels=[v.min(),v.max()]
    res=[];chords=[]
    for zz in levels:
        ids=np.flatnonzero(abs(v-zz)<1e-9)
        need(len(ids)==3,"wrong six-corner cylinder chord topology")
        ids=ids[np.argsort(u[ids])];i,j,k=ids
        res.extend(abs(rho[[i,k]]-rad)*MM)
        sag=rad*(1-math.cos((u[k]-u[i])/2))*MM
        deficit=(rad-rho[j])*MM
        midpoint=np.linalg.norm(p[j]-(p[i]+p[k])/2)*MM
        need(abs(u[j]-(u[i]+u[k])/2)<1e-9 and midpoint<1e-7 and abs(sag-deficit)<1e-7,
            "raw IFC midpoint is not true coarse analytic cylinder chord")
        chords.append((sag,deficit,midpoint))
    need(max(res)<1e-7 and abs(chords[0][0]-chords[1][0])<1e-7,"cylinder true source corners not proved")
    need(abs(reverse-chords[0][0])<.02,"cylinder chord not explanatory")
    return dict(reference_worst_reverse_sample_to_source_mesh_mm=reverse,
        native_radius_mm=rad*MM,raw_reference_polygon_vertex_count=6,
        four_corners_to_native_cylinder_max_residual_mm=max(res),
        two_raw_midpoints_match_endpoint_average_max_mm=max(x[2] for x in chords),
        native_circle_chord_sag_mm=chords[0][0],raw_reference_midpoint_radius_deficit_mm=chords[0][1],
        raw_reference_polygon_is_coarse_chord=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("repo","reference","scope","raw","source","bvh"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r.wc.setup(a.repo);r.wc.MAX_TRIANGLES=m.MAX_TRIANGLES;m.enable_bvh(a.bvh)
    pin=r.PINS["office"];need(r.digest(a.reference)==pin["reference"],"reference hash")
    h,s,c=m.scope_rows(m.read(a.scope),pin)
    raw=list(m.read(a.raw));need(raw[0]["kind"]=="header" and raw[0]["file_sha"]==pin["rvt"] and raw[-1]["kind"]=="pointer_census" and set(raw[0]["roots"])==pin["targets"],"raw public scope pin")
    rows=m.normalize_raw_mesher(m.read(a.source),h,s,c)
    meshes,_=m.source_rows(rows,h,s,c);need(set(meshes)=={ROOT},"specific complete representative source mesh required")
    source=np.concatenate(list(meshes[ROOT].values()))
    model=r.wc.ifc.open(str(a.reference));prod=[x for x in model.by_type("IfcSanitaryTerminal") if x.Tag==str(ROOT)]
    need(len(prod)==1 and prod[0].Name==f'{pin["family"]}:{pin["type"]}:{ROOT}',"exact reference product")
    fr=r.site_frame(model);parts=m.native_parts(model,prod[0],fr);out={}
    for n,mode,carrier,face in [(696,"ellipse",149,308),(176,"cylinder",148,287)]:
        leaf=[k for k,(cls,t) in parts.items() if cls=="IfcPolygonalFaceSet" and len(t)==n]
        need(len(leaf)==1,"unique measured reference leaf")
        leaf=leaf[0];tri,point,reverse,ve=closest_max(parts[leaf][1],source)
        src,loc=native_local(raw,c,carrier,face)
        out[mode]=(ellipse_chord(tri,point,reverse,ve,src,loc) if mode=="ellipse"
                   else cylinder_chord(tri,point,reverse,src,loc,*raw_leaf(model,prod[0],fr,leaf)))
    print(json.dumps(dict(scope="one pinned Office representative source v4 candidate; independent worst reverse samples on two native reference polygon leaves",
        source_hash=pin["rvt"],reference_hash=pin["reference"],witnesses=out,whole_body_certified=False,
        continuous_reference_error_bound_certified=False,quantities_changed=False),indent=2,sort_keys=True))
if __name__=="__main__":main()

