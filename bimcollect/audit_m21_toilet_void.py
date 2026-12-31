#!/usr/bin/env python3
"""The worst same-save toilet reverse error is a reference-kernel planar
triangle across a native void. Test actual raw STEP polygon rings and exact
RVT Plane trim separately; no corrected reference used for converter output.
A diagnostic of one localized discrepancy, never production admission.
"""
import argparse,json,pathlib
import numpy as np
import shapely
from shapely.geometry import Point,Polygon,LineString
from scipy.spatial import cKDTree
import audit_m21_reference_outliers as d
import recover_m19_uv as uv
MM=304.8
OWNER=1496082
PLANE_TAG=773
NEAR_PLANE_TAG=597

def ring_winding(point,ring):
    """Oriented ray crossing (also works for self-touching polygon rings).
    Reject boundary uncertainty separately, not a repair or polygon fill."""
    p=np.asarray(point);a=np.asarray(ring);b=np.roll(a,-1,axis=0)
    cross=(b[:,0]-a[:,0])*(p[1]-a[:,1])-(b[:,1]-a[:,1])*(p[0]-a[:,0])
    up=(a[:,1]<=p[1])&(b[:,1]>p[1])&(cross>0)
    down=(a[:,1]>p[1])&(b[:,1]<=p[1])&(cross<0)
    return int(up.sum()-down.sum())

def plane_uv(p,raw):
    s=uv.Surface(raw);d.need(s.c=="Plane","not current raw Plane")
    f=s.f;axes=np.array([f["m_xVec"],f["m_yVec"]]);d.need(np.max(np.abs(axes@axes.T-np.eye(2)))<1e-10,"nonorthonormal Plane basis")
    x=np.asarray(p,float);u=(x-np.array(f["m_origin"]))@axes.T
    return u,np.linalg.norm(s.eval(u)-x,axis=1)*MM

def native_polygon(raw):
    s=uv.Surface(raw);poly,lo,sc,*_=uv.ring_polygon(raw,s)
    return Polygon(np.array(poly.exterior.coords)*sc+lo,[np.array(x.coords)*sc+lo for x in poly.interiors])

def verify_one(a,root,rm):
    src,sr,ref,nr,raw=d.rep_context(a,"housing-3",root)
    x,orig=d.with_origins(ref);w,h=d.hits(x,src,a.bvh)
    i,j=int(orig[w["point"]]),int(w["triangle"]);ss=sr[d.face_at([j],sr)[0]];rr=nr[d.face_at([i],nr)[0]]
    d.need(ss[3]["class"]=="Plane" and ss[3]["tag"]==NEAR_PLANE_TAG and ss[3]["owner"]==OWNER,
           "different worst source plane")
    selected=[s for s in sr if s[3]["tag"]==PLANE_TAG and s[3]["class"]=="Plane" and s[3]["owner"]==OWNER]
    d.need(len(selected)==1 and selected[0][2]["transform"]==ss[2]["transform"],"exact source plane trim/frame mismatch")
    s=selected[0];source_raw=s[4];M=np.asarray(s[2]["transform"]);loc=lambda p:(p-M[:3,3])@M[:3,:3]
    native_poly=native_polygon(source_raw);d.need(native_poly.is_valid and len(native_poly.interiors)==3,"source plane no longer exactly 3 trim voids")
    # Independently validate actual repaired mesh for this planar source face,
    # not just reconstructed raw trim geometry.
    st=src[s[0]:s[1]];z,e=plane_uv(loc(st.reshape(-1,3)),source_raw)
    d.need(max(e)<1e-7,"source planar mesh departs from native plane")
    tsp=shapely.polygons(z.reshape(-1,3,2));tri_area=float(shapely.area(tsp).sum())
    outside=float(shapely.area(shapely.difference(tsp,native_poly)).sum())
    d.need(outside*MM**2<1e-6 and abs(tri_area-native_poly.area)*MM**2<1e-6,"source face triangles not exact native trim fill")
    v,_,used=raw[rr[2]];leaf=rm.by_id(rr[2]);d.need(leaf.is_a()=="IfcPolygonalFaceSet","unexpected raw STEP leaf")
    kd=cKDTree(v[used]);corner_residual,idx=kd.query(ref[i]);ids=used[idx]+1
    d.need(max(corner_residual)*MM<1e-5,"actual kernel triangle contains invented vertices")
    matched=[(n,f) for n,f in enumerate(leaf.Faces) if set(ids)<=set(f.CoordIndex)]
    d.need(len(matched)==1,"actual kernel triangle not uniquely attributable to STEP outer ring")
    raw_index,raw_face=matched[0];d.need(raw_face.is_a()=="IfcIndexedPolygonalFaceWithVoids","not indexed face with voids")
    ring_counts=[raw_face.CoordIndex,*raw_face.InnerCoordIndices];d.need(len(ring_counts)==2,"raw IFC ring scope changed")
    rings=[];plane_errors=[]
    for ring in ring_counts:
        q,er=plane_uv(loc(v[np.array(ring)-1]),source_raw);rings.append(q);plane_errors.extend(er)
    d.need(max(plane_errors)<1e-7,"native reference ring not exactly on source native plane")
    raw_poly=Polygon(rings[0],rings[1:]);d.need(not raw_poly.is_valid,"expected diagnosed self-touching raw ring changed")
    # Actual worst reference sample, plus every above-threshold sample whose
    # originating triangle is attributable to this same raw face outer ring.
    outer_set=set(raw_face.CoordIndex)
    classified=0;max_mm=0.;margins=[];max_tri_area=0.
    for rec in h:
        oi=int(orig[rec["point"]])
        if not rr[0]<=oi<rr[1]:continue
        resid,ix=kd.query(ref[oi])
        if max(resid)*MM>=1e-5 or not set(used[ix]+1)<=outer_set:continue
        point=x[rec["point"]];q,er=plane_uv(loc(point.reshape(1,3)),source_raw);point_uv=q[0];pt=Point(point_uv)
        if max(er)>1e-7:continue
        in_voids=[z for z in native_poly.interiors if Polygon(z).contains(pt)]
        if len(in_voids)!=1 or native_poly.distance(pt)*MM<=1.:continue
        raw_boundary_margin=min(LineString(np.vstack((r,r[0]))).distance(pt)*MM for r in rings)
        if raw_boundary_margin<=1.:continue
        if ring_winding(point_uv,rings[0])!=0 or any(ring_winding(point_uv,r)!=0 for r in rings[1:]):continue
        triu,te=plane_uv(loc(ref[oi]),source_raw);d.need(max(te)<1e-7,"raw polygon kernel triangle nonplanar")
        tri=Polygon(triu);d.need(tri.is_valid and tri.distance(pt)*MM<1e-6,"actual source-reference sample not in attributed triangle")
        area=tri.difference(native_poly).area*MM**2
        d.need(area>0.,"attributed reference kernel triangle contains no source void area")
        classified+=1;max_mm=max(max_mm,float(rec["distance"]));margins.append(raw_boundary_margin);max_tri_area=max(max_tri_area,area)
    d.need(classified>0 and abs(max_mm-w["distance"])<1e-7,"worst reference void sample not proved")
    out={"public_root":root,"strict_1mm_gate_pass":False,
         "reverse_samples":len(x),"reverse_outliers_over_1mm":len(h),"classified_reference_kernel_void_fill_outliers":classified,
         "unclassified_reverse_outliers":len(h)-classified,"max_classified_mm":max_mm,
         "source_planar_tag":PLANE_TAG,"near_separate_parallel_source_plane_tag":NEAR_PLANE_TAG,
         "current_native_source_inner_ring_count":len(native_poly.interiors),"source_plane_mesh_triangle_count":len(st),
         "source_plane_mesh_outside_trim_area_mm2":outside*MM**2,"source_plane_mesh_area_delta_mm2":abs(tri_area-native_poly.area)*MM**2,
         "actual_raw_step_outer_winding_zero_for_classified_samples":True,"actual_raw_step_all_ring_winding_zero_for_classified_samples":True,
         "actual_raw_step_polygon_is_valid":False,"raw_polygon_invalid_reason":str(shapely.is_valid_reason(raw_poly)).split("[")[0],
         "reference_outer_ring_vertex_count":len(rings[0]),"reference_inner_ring_count":len(rings)-1,
         "reference_raw_ring_plane_residual_max_mm":float(max(plane_errors)),
         "minimum_classified_raw_ring_boundary_margin_mm":float(min(margins)),
         "maximum_attributed_reference_triangle_area_outside_native_source_trim_mm2":max_tri_area,
         "continuous_geometry_bound_certified":False,"no_reference_modified":True}
    print(root,out,flush=True)
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("repo","fixtures","baseline","input","output","bvh"):p.add_argument("--"+key,type=pathlib.Path,required=True)
    p.add_argument("--root",type=int,action="append")
    a=p.parse_args();d.oracle.ref.wc.setup(a.repo);d.oracle.ref.wc.MAX_TRIANGLES=500000
    rp=a.fixtures/"ARK_NordicLCA_Housing_Concrete_As-Built_Revit.ifc"
    d.need(d.oracle.ref.digest(rp)==d.oracle.ref.PINS["housing"]["reference"],"reference pin mismatch")
    rm=d.oracle.ref.wc.ifc.open(str(rp));roots=sorted(d.GROUPS["housing-3"][2]) if a.root is None else a.root
    d.need(len(roots)==len(set(roots)) and set(roots)<=d.GROUPS["housing-3"][2],"invalid root list")
    out=[verify_one(a,r,rm) for r in roots]
    a.output.write_text(json.dumps({"strict_gate_pass_count":0,"geometry_changed":False,"pinned_reference_modified":False,
        "localized_void_fill_only":True,"unclassified_other_reverse_and_forward_samples_remain":True,
        "tested_occurrences":len(out),"results":out},indent=2,allow_nan=False))
if __name__=="__main__":main()
