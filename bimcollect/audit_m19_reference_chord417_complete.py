#!/usr/bin/env python3
"""M19 pinned Office v7 carrier417 rational ruled chord evidence.
Checks all forward source samples exceeding 1mm on tags 12/58. Native
reference geometry is used only for validation. No output geometry.
"""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.interpolate import BSpline
from scipy.optimize import minimize_scalar
from shapely.geometry import Polygon,Point
import audit_m19_complete_body as m
r=m.ref;need=m.require;MM=304.8;ROOT=1448650

def closest_all(pt,tri):
    A=tri[:,0];B=tri[:,1];C=tri[:,2];ab=B-A;ac=C-A;d=pt-A
    dot=lambda x,y:np.einsum("ij,ij->i",x,y)
    aa=dot(ab,ab);bb=dot(ab,ac);cc=dot(ac,ac);ad=dot(ab,d);cd=dot(ac,d);den=aa*cc-bb*bb
    ok=den>1e-30;u=np.zeros(len(A));v=u.copy()
    u[ok]=(ad[ok]*cc[ok]-cd[ok]*bb[ok])/den[ok]
    v[ok]=(cd[ok]*aa[ok]-ad[ok]*bb[ok])/den[ok]
    bary=np.column_stack([1-u-v,u,v]);q=A+u[:,None]*ab+v[:,None]*ac
    cost=np.where(ok&(bary.min(axis=1)>=0),dot(q-pt,q-pt),np.inf)
    for i,j in ((0,1),(1,2),(2,0)):
        x=tri[:,i];e=tri[:,j]-x;den=dot(e,e);good=den>0;t=np.zeros(len(A))
        t[good]=dot((pt-x)[good],e[good])/den[good];t=np.clip(t,0,1)
        p=x+t[:,None]*e;err=dot(p-pt,p-pt);use=err<cost
        cost[use]=err[use];q[use]=p[use];bary[use]=0.;bary[use,i]=1-t[use];bary[use,j]=t[use]
    k=int(np.argmin(cost))
    return float(np.sqrt(cost[k])*MM),k,bary[k],q[k]

def curve(raw):
    need(raw["class"]=="GNurbSpline","not native rational profile")
    p=raw["fields"];d=p["m_Degree"];knots=np.asarray(p["m_Knots"]);ctrl=p["m_ctrlPoints"]
    W=np.array([x["m_w"] for x in ctrl]);P=np.array([x["m_Point"] for x in ctrl]);lo,hi=p["m_endParams"]
    need(not p["m_Closed"] and p["m_Rational"] and d==3 and np.all(W>0.) and len(knots)==len(W)+d+1
         and np.all(knots[1:]>=knots[:-1]) and np.isfinite(P).all() and hi>lo,"invalid native profile")
    s=BSpline(knots,np.column_stack([W[:,None]*P,W]),d,extrapolate=False)
    def ev(u):
        h=s(np.clip(lo+np.asarray(u)*(hi-lo),lo,hi))
        return h[...,0:3]/h[...,3,None]
    return ev,(knots[np.logical_and(knots>=lo,knots<=hi)]-lo)/(hi-lo)

def ruled(face):
    need(face["class"]=="RuledSurf" and len(face["profiles"])==2,"wrong native ruled face")
    c1,k1=curve(face["profiles"][0]);c2,k2=curve(face["profiles"][1]);env=np.array(face["surface_fields"]["m_Envelope"]["m_corners"])
    lo=np.maximum(env[0],[0.,-10.]);hi=np.minimum(env[1],[1.,10.])
    def ev(uv):
        u,v=uv
        return (1-v)*c1(u)+v*c2(u)
    # Invert by minimizing distance to line segment of the source ruling
    # at each u; v solved analytically, separate normalized knot spans.
    ks=np.unique(np.clip(np.r_[k1,k2,lo[0],hi[0]],lo[0],hi[0]))
    us=np.unique(np.concatenate([np.linspace(a,b,17) for a,b in zip(ks,ks[1:])]))
    p1,p2=c1(us),c2(us);D=p2-p1;dd=np.sum(D*D,axis=1)
    need((dd>1e-15).all(),"collapsed ruled inversion not admitted")
    def inv(p):
        dot=lambda q,w:np.sum(q*w,axis=-1)
        v=np.clip(dot(p-p1,D)/dd,lo[1],hi[1]);err=dot(p-p1-v[:,None]*D,p-p1-v[:,None]*D)
        candidates=[]
        def at(u):
            a=c1(u);b=c2(u);d=b-a;v=float(np.clip((p-a)@d/(d@d),lo[1],hi[1]))
            q=a+v*d
            return np.linalg.norm(q-p)**2,v
        # Include endpoints, all sampled local minima and native knot stations.
        indices={0,len(us)-1,int(np.argmin(err))}
        indices.update(i for i in range(1,len(us)-1) if err[i]<=err[i-1] and err[i]<=err[i+1])
        for i in indices:
            a=at(us[i]);candidates.append((a[0],np.array([us[i],a[1]])))
            if 0<i<len(us)-1:
                z=minimize_scalar(lambda u:at(u)[0],bounds=(us[i-1],us[i+1]),method="bounded",options={"xatol":1e-14})
                q,v=at(z.x);candidates.append((q,np.array([z.x,v])))
        q,uv=min(candidates,key=lambda v:v[0]);return np.sqrt(q)*MM,uv
    # Exact source loop identities kept; endpoint chaining only for numeric
    # containment evidence. Do not use this to manufacture a new body.
    need(len(face["loops"])==1,"unmeasured holes")
    segments=[np.array(e["uv"]) for e in face["loops"][0]["edges"]];trials=[]
    for reverse in (False,True):
        path=[segments[0][::-1] if reverse else segments[0]];gaps=[]
        for segment in segments[1:]:
            gap=np.linalg.norm(segment[[0,-1]]-path[-1][-1],axis=1);k=int(np.argmin(gap));gaps.append(gap[k]);path.append(segment if k==0 else segment[::-1])
        gaps.append(np.linalg.norm(path[-1][-1]-path[0][0]));trials.append((max(gaps),path))
    gap,path=min(trials,key=lambda q:q[0]);poly=Polygon(np.concatenate([p[:-1] for p in path]))
    need(gap<1e-8 and poly.is_valid and poly.area>0.,"native ruled UV loop not proved closed")
    return ev,inv,poly,gap

def run(a):
    r.wc.setup(a.repo);r.wc.MAX_TRIANGLES=m.MAX_TRIANGLES;m.enable_bvh(a.bvh)
    pin=r.PINS["office"];need(r.digest(a.reference)==pin["reference"],"reference hash mismatch")
    h,s,c=m.scope_rows(m.read(a.scope),pin)
    rows=list(m.read(a.source));raw=list(m.read(a.raw))
    need(rows[0]["model_sha256"]==raw[0]["file_sha"]==pin["rvt"] and raw[-1]["kind"]=="pointer_census" and set(raw[0]["roots"])==pin["targets"],"public scope mismatch")
    rm=r.wc.ifc.open(str(a.reference));ps=[x for x in rm.by_type("IfcSanitaryTerminal") if x.Tag==str(ROOT)]
    need(len(ps)==1 and ps[0].Name==f'{pin["family"]}:{pin["type"]}:{ROOT}',"reference product mismatch")
    parts=m.native_parts(rm,ps[0],r.site_frame(rm));rt=np.concatenate([ts for _,ts in parts.values()])
    out=[]
    for tag in (12,58):
        count=282 if tag==12 else 1010
        leaves=[t for cls,t in parts.values() if cls=="IfcPolygonalFaceSet" and len(t)==count]
        need(len(leaves)==1,"corresponding native polygonal leaf unique")
        corresponding=leaves[0]
        p=[q for q in rows if q.get("kind")=="primitive" and q["root"]==ROOT and q["carrier"]==417 and q["tag"]==tag]
        need(len(p)==1,"source primitive scope");p=p[0];key=(p["owner"],p["carrier"]);sc=c[ROOT][key]
        ct=m.checked_mesh(p,sc,p.get("coordinate_frame",rows[0]["coordinate_frame"]))
        refs=[q for q in raw if q.get("kind")=="carrier" and q["root"]==ROOT and (q["owner"],q["carrier"])==key]
        need(len(refs)==1 and refs[0]["owner_body_sha"]==sc["owner_sha"] and refs[0]["transform"]==sc["transform"],"raw owner/current pose mismatch")
        f=[q for q in raw if q.get("kind")=="raw_face" and (q["owner"],q["carrier"],q["face"])==(*key,p["face_index"])]
        need(len(f)==1 and f[0]["tag"]==tag and f[0]["spans_reread"]>0,"raw ruled face scope")
        ev,inv,poly,gap=ruled(f[0]);M=m.rigid(sc["transform"]);local=lambda q:(q-M[:3,3])@M[:3,:3]
        samples=r.wc.m11.samples(ct);results=[closest_all(pt,rt) for pt in samples]
        observed=max(row[0] for row in results)
        exact=r.wc.surface_distance(samples,rt)*MM
        need(abs(exact-observed)<1e-7,"vectorized nearest differs from independent BVH")
        cases=[(pt,*v) for pt,v in zip(samples,results) if v[0]>1.]
        max_corner=0.;max_p=0.;max_uv=0.;max_area=0.;max_sag_delta=0.;max_nearest_delta=0.;passed=0;tri_cache={};chords=[];max_same_leaf_extra=0.;uv_chord_bounds=[];uv_inside_count=0;max_uv_triangle_distance=0.
        for pt,d,k,bs,Q in cases:
            # Global nearest may be an adjacent leaf. Use the independently
            # matched same-face leaf as a conservative upper distance witness.
            same,k,bs,Q=closest_all(pt,corresponding)
            need(same>=d-1e-7,"global nearest exceeds subset nearest")
            max_same_leaf_extra=max(max_same_leaf_extra,same-d)
            if k not in tri_cache:
                vertices=[inv(q) for q in local(corresponding[k])]
                uv=np.array([q[1] for q in vertices]);res=max(q[0] for q in vertices)
                outside=max(poly.distance(Point(q)) for q in uv)
                area=Polygon(uv).difference(poly).area if Polygon(uv).is_valid else np.inf
                tri_cache[k]=(uv,res,outside,area)
            uv,res,outside,area=tri_cache[k]
            p_err,p_uv=inv(local(pt));q_err,q_uv=inv(local(Q))
            uv_affine=bs@uv;sag=np.linalg.norm(ev(uv_affine)-local(Q))*MM
            max_corner=max(max_corner,res);max_p=max(max_p,p_err);max_uv=max(max_uv,outside,poly.distance(Point(uv_affine)),poly.distance(Point(p_uv)),poly.distance(Point(q_uv)))
            max_area=max(max_area,area);max_sag_delta=max(max_sag_delta,abs(sag-d));max_nearest_delta=max(max_nearest_delta,abs(q_err-d))
            # A same-face source UV chord is a conservative upper witness, even
            # when the globally nearest facet is from an adjacent leaf or the
            # nearest analytic point has a tangential parameter displacement.
            # Numeric checks establish all raw facet corners on the same source
            # face, actual affine UV triangle and samples in its saved trim.
            uvtri=Polygon(uv)
            uv_dist=uvtri.distance(Point(p_uv));max_uv_triangle_distance=max(max_uv_triangle_distance,uv_dist)
            if uv_dist<=1e-7:
                w=np.linalg.lstsq(np.column_stack([uv[1]-uv[0],uv[2]-uv[0]]),p_uv-uv[0],rcond=None)[0]
                bary=np.array([1-w.sum(),w[0],w[1]])
                if bary.min()>=-1e-6:
                    chord_direction= np.clip(bary,0.,1.);chord_direction/=chord_direction.sum()
                    upper=float(np.linalg.norm(pt-chord_direction@corresponding[k])*MM)
                    need(d<=upper+1e-7,"same-face affine chord not an upper distance witness")
                    uv_chord_bounds.append(upper);uv_inside_count+=1
            if res<=.05 and p_err<=.15 and outside<=1e-7 and area<=1e-8 and poly.distance(Point(uv_affine))<=1e-7 and poly.distance(Point(p_uv))<=1e-7 and poly.distance(Point(q_uv))<=1e-7 and q_err>=.85 and sag>=.85:
                passed+=1
            chords.append(sag)
        out.append(dict(tag=tag,source_face_triangles=len(ct),source_samples=len(samples),source_samples_above_1mm=len(cases),
            classified_coarse_reference_chord_samples=passed,nearest_reference_triangles=len(tri_cache),maximum_forward_sample_mm=observed,
            maximum_reference_corner_to_native_ruled_surface_mm=float(max_corner),maximum_source_sample_to_native_ruled_surface_mm=float(max_p),
            maximum_native_trim_parameter_domain_distance=float(max_uv),maximum_affine_triangle_outside_uv_area=float(max_area),
            maximum_affine_chord_sag_vs_forward_distance_delta_mm=float(max_sag_delta),maximum_nearest_analytic_vs_forward_distance_delta_mm=float(max_nearest_delta),
            maximum_affine_chord_sag_mm=max(chords),maximum_saved_uv_loop_join_gap=float(gap),
            maximum_corresponding_leaf_upper_distance_over_global_mm=float(max_same_leaf_extra),
            source_sample_inside_nearest_same_face_uv_triangle=uv_inside_count,maximum_same_face_uv_triangle_distance=float(max_uv_triangle_distance),
            maximum_direct_affine_uv_chord_distance_upper_mm=max(uv_chord_bounds,default=0.)))
    print(json.dumps(dict(source_sha=pin["rvt"],reference_sha=pin["reference"],source_face_sample_only=True,whole_body_certified=False,
        continuous_reference_error_bound_certified=False,faces=out),indent=2,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("repo","reference","scope","source","raw","bvh"):p.add_argument("--"+k,type=Path,required=True)
    run(p.parse_args())

