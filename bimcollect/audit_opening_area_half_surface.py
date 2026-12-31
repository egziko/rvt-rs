#!/usr/bin/env python3
"""Research-only IFC exported opening Area versus half-body mesh surface.

The authored 2022 and 2027 house/office models repeat some families; the
separate public Revit 2026 Villa Savoye model supplies negative controls. Equal
area is an observed reference-export convention, not an independently
established IFC standard or a generic geometry->Qto rule. This audit never
changes IFC, promotes a quantity or certifies a source body as closed.
"""
from __future__ import annotations
import argparse,hashlib,json,math
from pathlib import Path
from collections import Counter
import ifcopenshell
import ifcopenshell.geom
import numpy as np
from audit_m13_legacy_openings import PINS as PINS22,check_pin,openings
from audit_m22_window_perimeter import PINS as PINS27
from quantity_oracle import dimensional_qtos,project_units

VILLA_PIN=(7479296,"a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078")
VILLA_REF_PIN=(1796858,"09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5")
QTO={"IfcDoor":"Qto_DoorBaseQuantities","IfcWindow":"Qto_WindowBaseQuantities"}
def require(c,msg):
    if not c:raise ValueError(msg)
def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def half_surface(entity,settings):
    shape=ifcopenshell.geom.create_shape(settings,entity)
    v=np.asarray(shape.geometry.verts,dtype=np.float64).reshape(-1,3)
    t=np.asarray(shape.geometry.faces,dtype=np.int64).reshape(-1,3)
    require(len(v)>0 and len(t)>0 and np.isfinite(v).all() and t.min()>=0 and t.max()<len(v),"Unreadable or invalid kernel mesh")
    ar=np.linalg.norm(np.cross(v[t[:,1]]-v[t[:,0]],v[t[:,2]]-v[t[:,0]]),axis=1)*.5
    require(np.isfinite(ar).all() and ar.sum()>0,"Invalid geometry area")
    return float(ar.sum()*.5),len(t),int(np.count_nonzero(ar==0))

def measure(case,source,reference,candidate_dir):
    if case in PINS22:
        version,n,pin,ref_pin=PINS22[case]
        require(version==2022,"Unsupported 2022 scope")
    elif case=='villa26':
        version,n,pin,ref_pin=2026,28,VILLA_PIN,VILLA_REF_PIN
    else:
        w,d,pin,ref_pin=PINS27[case]
        version=2027;n=w+d
    check_pin(source,pin);check_pin(reference,ref_pin)
    candidate_dir=Path(candidate_dir)
    r,c=(ifcopenshell.open(str(p)) for p in (reference,candidate_dir/'model.ifc'))
    require(r.schema==c.schema=="IFC4","Unexpected schema")
    rm,cm=map(openings,(r,c));ru,cu=map(project_units,(r,c))
    require(rm.keys()==cm.keys() and len(rm)==n,"Opening cohort drift")
    takeoff=json.loads((candidate_dir/'takeoff.json').read_text())
    rows={e["ifc_global_id"]:e for e in takeoff["elements"]}
    require(len(rows)==len(takeoff["elements"]),"Duplicate takeoff identity")
    s=ifcopenshell.geom.settings()
    cases={}
    for k,qname in QTO.items():
        errs=[];types=set();bodies=Counter();half_matches=0;held=0;degen=0
        for guid,e in rm.items():
            if not e.is_a(k):continue
            post=cm[guid];row=rows[guid]
            require(post.is_a()==e.is_a()==k and post.Tag==e.Tag,"Opening identity/class drift")
            rq,rqu,rbad=dimensional_qtos(e,ru);cq,cqu,cbad=dimensional_qtos(post,cu)
            qarea=(qname,'Area')
            require(qarea not in rbad and rqu.get(qarea)=='m2' and math.isfinite(rq.get(qarea,0)) and rq.get(qarea,0)>0,"Missing reference Area")
            ref_area=rq[qarea]
            # Body-source observation in the emitted report. A true value
            # does NOT independently prove native decoded body completeness.
            body_source=row.get('geometry_source')
            bodies[str(body_source)]+=1
            require(row.get('bounding_box_approximation') is False,"Bounding-box body is not qualified for this research")
            ra,rt,rd=half_surface(e,s);ca,ct,cd=half_surface(post,s)
            degen+=rd+cd
            errs.append((abs(ra-ref_area),abs(ca-ref_area),ra/ref_area,ca/ref_area,rt,ct))
            half_matches+=int(abs(ra-ref_area)<=1e-8 and abs(ca-ref_area)<=1e-5)
            held+=int(qarea not in cq and qarea not in cbad and 'Area' in row.get('missing_fields',[]))
            relations=post.IsTypedBy
            if relations and len(relations)==1:types.add(relations[0].RelatingType.GlobalId)
        require(bool(errs),"Empty class")
        cases[k]={"occurrences":len(errs),"unique_candidate_type_guid_count":len(types),"candidate_body_source_counts":dict(sorted(bodies.items())),
                  "source_approximation_flag_false_count":len(errs),
                  "matched_both_half_surface_and_reference_count":half_matches,"missing_standard_candidate_area_count":held,
                  "ref_half_surface_to_native_qto_min_ratio":min(e[2] for e in errs),"ref_half_surface_to_native_qto_max_ratio":max(e[2] for e in errs),
                  "candidate_half_surface_to_native_qto_min_ratio":min(e[3] for e in errs),"candidate_half_surface_to_native_qto_max_ratio":max(e[3] for e in errs),
                  "max_reference_half_surface_qto_abs_error_m2":max(e[0] for e in errs),
                  "max_candidate_half_surface_qto_abs_error_m2":max(e[1] for e in errs),
                  "reference_mesh_triangles":sum(e[4] for e in errs),"candidate_mesh_triangles":sum(e[5] for e in errs),
                  "degenerate_kernel_triangles_count":degen}
    return {"schema_version":1,"case":case,"source_rvt_sha256":sha256(source),
            "reference_ifc_sha256":sha256(reference),
            "candidate_ifc_sha256":sha256(candidate_dir/'model.ifc'),
            "candidate_takeoff_sha256":sha256(candidate_dir/'takeoff.json'),
            "ifcopenshell_version":ifcopenshell.version,"classes":cases,
            "research_only":True,"quantity_promoted":False,"native_source_geometry_certified":False,
            "standard_area_semantics_certified":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case',choices=('house22','office22','house27','office27','villa26'))
    p.add_argument('source',type=Path);p.add_argument('reference',type=Path);p.add_argument('candidate_dir',type=Path)
    a=p.parse_args()
    print(json.dumps(measure(a.case,a.source,a.reference,a.candidate_dir),indent=2,sort_keys=True))
if __name__=='__main__':main()
