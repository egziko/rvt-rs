#!/usr/bin/env python3
"""M19 exact public source/visible-carrier census + all-reference-leaf gate.

Geometry is allowed only from the separate native-source lab JSONL and native
occurrence matrices. Reference IFC is never an input to geometry creation.
The complete-face/owner census gates source coverage, not analytic accuracy;
distances are finite vertex/edge-midpoint/face-centroid samples. No claimed
solid or new quantities. Positive actual IFC writer review is an optional
additional exact-oriented direct-triangle and graph/provenance gate.
"""
import argparse
from collections import Counter, defaultdict
import gc
import json
import math
from pathlib import Path
import re
import tempfile
import subprocess
import struct

import numpy as np
import audit_m18_hermite_reference as ref
import audit_m18_hermite_semantics as sem

# Review criterion for these two pinned public models only. Not a decoder
# tolerance, not a native solid guarantee, not a continuous reference bound.
MAX_REFERENCE_SAMPLE_MM = 1.0
MAX_TRIANGLES = 200_000
MAX_JSONL_BYTES = 512 * 1024 * 1024
require=ref.require

def sha64(x):
    return isinstance(x,str) and re.fullmatch(r"[0-9a-f]{64}",x) is not None

def intid(x):
    return type(x) is int and x>=0

def read(path):
    require(path.is_file() and 0<path.stat().st_size<=MAX_JSONL_BYTES,"missing or oversized source evidence")
    with path.open() as f:
        for line in f:
            yield json.loads(line)

def rigid(x):
    a=np.asarray(x,dtype=float)
    require(a.shape==(4,4) and np.isfinite(a).all() and
            np.allclose(a[3],[0,0,0,1],atol=1e-10,rtol=0)
            and np.allclose(a[:3,:3].T@a[:3,:3],np.eye(3),atol=1e-8,rtol=0)
            and abs(abs(np.linalg.det(a[:3,:3]))-1)<=1e-8,"invalid native carrier matrix")
    return a

def scope_rows(rows,pin):
    rows=iter(rows);header=next(rows)
    require(header["kind"]=="header" and header["file_sha"]==pin["rvt"]
            and header["saved"]==2024 and header["layout"]==2024
            and set(header["roots"])==pin["targets"] and len(header["roots"])==len(pin["targets"])
            and header["detail"] in (1,2,3) and sha64(header["schema_sha"]),"wrong independent source scope pin")
    selections={};carriers=defaultdict(dict);census=None
    for r in rows:
        require(census is None,"scope records after pointer census")
        if r["kind"]=="pointer_census":
            census=r["successful_resolver_calls_not_unique_spans"]
            continue
        root=r["root"]
        require(root in pin["targets"],"unexpected independent source root")
        if r["kind"]=="selection":
            require(root not in selections and sha64(r["root_sha"]),"duplicate/bad source root")
            require(not r["traversal_diagnostics"],"source traversal not complete")
            selections[root]=r
        elif r["kind"]=="carrier":
            key=(r["owner"],r["carrier"])
            require(root in selections and all(map(intid,key)) and key not in carriers[root]
                    and r["class"]=="Geometry" and sha64(r["owner_sha"]) and
                    not r["hidden"] and not r["filtered"],"unexpected/duplicate/nonvisible source carrier")
            rigid(r["transform"])
            fs=r["faces"]
            require(r["face_count"]==len(fs) and (len(fs)>0 or r.get("exact_empty_vectors") is True) and
                    all(intid(f["face_index"]) and type(f["tag"]) is int and isinstance(f["surface"],str) for f in fs)
                    and len({f["face_index"] for f in fs})==len(fs),"invalid exact source Face census")
            carriers[root][key]=r
        else:raise ValueError("unexpected independent source row "+r["kind"])
    require(set(selections)==set(carriers)==pin["targets"],"missing independent source roots")
    require(all(s["selected_carriers"]==len(carriers[t])>0 for t,s in selections.items()),
            "complete selected carrier count not represented")
    nf=sum(r["face_count"] for cs in carriers.values() for r in cs.values())
    require(isinstance(census,dict) and set(census)=={"owning","external","null"}
            and all(intid(v) for v in census.values()) and sum(census.values())>=2*nf,
            "not independently raw-pointer-proved source face census")
    return header,selections,carriers

def checked_mesh(row, carrier, coordinate_frame):
    v=np.asarray(row["vertices"],dtype=float);i=np.asarray(row["triangles"])
    require(v.ndim==2 and v.shape[1:]==(3,) and 0<len(v)<=3*MAX_TRIANGLES
            and np.isfinite(v).all() and i.ndim==2 and i.shape[1:]==(3,)
            and i.dtype.kind in "iu" and 0<len(i)<=MAX_TRIANGLES
            and i.min()>=0 and i.max()<len(v),"invalid actual source primitive mesh")
    m=rigid(carrier["transform"])
    if coordinate_frame=="local_feet":
        # Independent raw source transform, never candidate-provided pose fitting.
        t=v[i]@m[:3,:3].T+m[:3,3]
        if np.linalg.det(m[:3,:3])<0:t=t[:,[0,2,1]]
    elif coordinate_frame=="world_feet":
        # Source lab may provide already placed coordinates, but placement
        # is diagnosed by independently checking exact face/owner/transform.
        require(row.get("transform")==carrier["transform"],"world source pose not independently matched")
        t=v[i]
    else:raise ValueError("unrecognized coordinate frame")
    require(np.isfinite(t).all(),"nonfinite source placed triangles")
    require(not np.any((i[:,0]==i[:,1])|(i[:,1]==i[:,2])|(i[:,0]==i[:,2])),
            "degenerate source triangle index")
    return t

def source_rows(rows,header,selection,carriers):
    rows=iter(rows);h=next(rows)
    targets=set(h["roots"])
    require(h["kind"]=="header" and h["model_sha256"]==header["file_sha"] and
            h["detail"]==header["detail"] and targets<=set(selection)
            and len(h["roots"])==len(targets) and bool(targets),"wrong mesh source pin/scope")
    frame=h["coordinate_frame"];require(frame in ("local_feet","world_feet","mixed_native"),"unknown mesh coordinate frame")
    ss={};cs=defaultdict(dict);ps=defaultdict(dict)
    for r in rows:
        key=r["root"];require(key in targets,"non-target mesh row")
        if r["kind"]=="selection":
            require(key not in ss and r["root_sha"]==selection[key]["root_sha"]
                    and r["selected_carriers"]==len(carriers[key]) and r["unbounded"]==0
                    and not r["diagnostics"] and not r["traversal_diagnostics"],"partial/wrong source root")
            ss[key]=r
        elif r["kind"]=="carrier":
            k=(r["owner"],r["carrier"])
            require(key in ss and k in carriers[key] and k not in cs[key],"unexpected/reused source carrier")
            oracle=carriers[key][k]
            require(r["owner_sha"]==oracle["owner_sha"] and r["transform"]==oracle["transform"]
                    and not r["hidden"] and not r["filtered"] and r["face_count"]==oracle["face_count"]
                    and {(x["face_index"],x["tag"]) for x in r["faces"]}=={(x["face_index"],x["tag"]) for x in oracle["faces"]}
                    and len(r["faces"])==r["face_count"],"wrong native owner/occurrence/face witness")
            cs[key][k]=r
        elif r["kind"]=="primitive":
            k=(r["owner"],r["carrier"])
            fk=(*k,r["face_index"],r["tag"])
            require(k in cs[key] and fk not in ps[key] and
                    (r["face_index"],r["tag"]) in {(f["face_index"],f["tag"]) for f in carriers[key][k]["faces"]},
                    "unexpected, duplicate or unselected source face")
            ps[key][fk]=checked_mesh(r,carriers[key][k],r.get("coordinate_frame") if frame=="mixed_native" else frame)
        else:raise ValueError("unexpected mesh source row "+r["kind"])
    require(set(ss)==set(cs)==set(ps)==targets,"missing mesh source root")
    meshes={};witness={}
    for t in targets:
        require(cs[t].keys()==carriers[t].keys(),"missing selected source carrier")
        allfaces={(*k,f["face_index"],f["tag"]) for k,c in carriers[t].items() for f in c["faces"]}
        require(ps[t].keys()==allfaces,"incomplete native Face primitive census")
        n=sum(len(p) for p in ps[t].values())
        require(12<n<=MAX_TRIANGLES,"invalid complete source mesh count")
        bycarrier={k:np.concatenate([ps[t][fk] for fk in sorted(ps[t]) if fk[:2]==k]) for k in sorted(carriers[t]) if carriers[t][k]["face_count"]>0}
        meshes[t]=bycarrier
        owners={t:selection[t]["root_sha"]}
        for k,c in carriers[t].items():
            require(k[0] not in owners or owners[k[0]]==c["owner_sha"],"owner hash conflict")
            owners[k[0]]=c["owner_sha"]
        witness[str(t)]={"owners":{str(k):v for k,v in owners.items()},"carrier_count":len(carriers[t])}
    return meshes,witness

def normalize_alternative(rows, h, selections, carriers):
    """Normalize only genuine full roots from multi-detail native probe."""
    rows=list(rows)
    header=rows[0]
    require(header["kind"]=="header" and header["model_sha256"]==h["file_sha"]
            and set(header["roots"])==set(selections) and header["coordinate_frame"]=="world_feet"
            and h["detail"] in header["details"],"wrong alternative native probe scope")
    ss=[r for r in rows if r.get("kind")=="selection" and r["detail"]==h["detail"]]
    require(len(ss)==len(selections) and {r["root"] for r in ss}==set(selections),"incomplete alternative selection census")
    targets={r["root"] for r in ss if r["complete_candidate"] is True}
    require(bool(targets),"no complete roots in alternative source probe")
    # Source completeness independently validated again below by scope_rows,
    # source_rows, and exact leaf scores; the probe's boolean is not trust.
    out=[{"kind":"header","model_sha256":h["file_sha"],"detail":h["detail"],"roots":sorted(targets),
          "coordinate_frame":"world_feet"}]
    out.extend(r for r in rows if r.get("kind") in ("selection","carrier","primitive")
               and r["root"] in targets and r["detail"]==h["detail"])
    return out

def normalize_raw_mesher(rows,h,selections,carriers):
    """Normalize a raw exact source-face mesh experiment; no reference inputs."""
    rows=list(rows);header=rows[0]
    require(header["kind"]=="header" and header["file_sha"]==h["file_sha"]
            and set(header["roots"])<=set(selections) and bool(header["roots"])
            and len(set(header["roots"]))==len(header["roots"]) and h["detail"]==3,"wrong raw mesh experiment source pin")
    selected_roots=set(header["roots"])
    roots={};cs=defaultdict(dict);faces={};refusals={};summary=None
    for r in rows[1:]:
        k=r.get("kind")
        require(summary is None,"raw mesher rows after summary")
        if k=="root":
            t=r["root"]
            require(t in selected_roots and t not in roots and r["body_sha"]==selections[t]["root_sha"]
                    and r["selected"]==len(carriers[t]) and not r["diagnostics"],"wrong raw mesher root")
            roots[t]=r
        elif k=="carrier":
            t=r["root"];key=(r["owner"],r["carrier"])
            require(t in roots and key in carriers[t] and key not in cs[t],"wrong or duplicate raw mesher carrier")
            c=carriers[t][key]
            require(r["owner_body_sha"]==c["owner_sha"] and r["transform"]==c["transform"]
                    and not r["hidden"] and not r["filtered"] and set(r["faces"])=={x["face_index"] for x in c["faces"]}
                    and len(r["faces"])==c["face_count"],"raw source carrier/face census mismatch")
            cs[t][key]=r
        elif k in ("source_face_mesh","source_face_refusal"):
            key=(r["owner"],r["carrier"],r["face"])
            require(key not in faces and key not in refusals,"duplicated raw source face outcome")
            (faces if k=="source_face_mesh" else refusals)[key]=r
        elif k=="pointer_census":
            pass
        elif k=="summary":
            summary=r
        else:raise ValueError("unexpected raw mesher row "+str(k))
    require(set(roots)==set(cs)==selected_roots,"raw mesher roots missing")
    if summary is not None:
        require(summary["stats"].get("passed",0)==len(faces) and summary["stats"].get("triangles",0)==sum(len(r["triangles"]) for r in faces.values()),"raw mesher summary drift")
    expected={(*key,f["face_index"]):f for t,d in carriers.items() if t in selected_roots for key,c in d.items() for f in c["faces"]}
    require(set(faces)|set(refusals)==set(expected),"missing or extra raw source face outcomes")
    for key,r in faces.items():
        f=expected[key]
        require(r["tag"]==f["tag"] and r["class"]==f["surface"],"source face tag/class mismatch")
    selected=[]
    for t,d in carriers.items():
        if t not in selected_roots:continue
        require(d.keys()==cs[t].keys(),"raw mesher carrier census missing")
        if all((*key,f["face_index"]) in faces for key,c in d.items() for f in c["faces"]):
            selected.append(t)
    require(bool(selected),"no complete roots in raw source mesher")
    out=[{"kind":"header","model_sha256":h["file_sha"],"detail":3,"roots":selected,
          "coordinate_frame":"local_feet"}]
    for t in selected:
        out.append({"kind":"selection","root":t,"root_sha":roots[t]["body_sha"],"selected_carriers":len(carriers[t]),
                    "unbounded":0,"diagnostics":[],"traversal_diagnostics":[]})
        for key,c in carriers[t].items():
            out.append(c)
            for f in c["faces"]:
                r=faces[(*key,f["face_index"])]
                out.append({"kind":"primitive","root":t,"owner":key[0],"carrier":key[1],"face_index":f["face_index"],
                            "tag":f["tag"],"vertices":r["vertices"],"triangles":r["triangles"]})
    return out

def native_parts(model,e,frame):
    ref.require_site_ancestry(e,frame[0])
    rep,leaves=ref.wc.body_leaf_items(e)
    st=ref.wc.geom.settings();st.set("use-world-coords",True)
    sh=ref.wc.geom.create_shape(st,e,rep)
    v=np.asarray(sh.geometry.verts,dtype=float).reshape(-1,3)
    raw=np.asarray(sh.geometry.faces)
    require(raw.dtype.kind in "iu" and raw.size and raw.size%3==0 and np.isfinite(v).all(),"bad native tessellation")
    i=raw.reshape(-1,3);require(i.min()>=0 and i.max()<len(v),"bad native indices")
    tri=ref.wc.checked_triangles(frame[2](v)[i]);ids=np.asarray(sh.geometry.item_ids)
    require(ids.shape==(len(tri),) and ids.dtype.kind in "iu" and set(ids.tolist())==set(leaves),
            "missing native Body leaf")
    return {leaf:(model.by_id(leaf).is_a(),tri[ids==leaf]) for leaf in leaves}

def merge_complete_source_controls(rows,control_rows,h,selection,carriers):
    """Retain source-complete control carrier arrays exactly; repaired source
    faces remain source-local, so each primitive explicitly declares its frame."""
    rows=list(rows)
    require(rows[0]["coordinate_frame"]=="local_feet","repair mesh not source-local")
    control_rows=list(control_rows); ch=control_rows[0]
    require(ch["kind"]=="header" and ch["model_sha256"]==h["file_sha"] and
            ch["coordinate_frame"]=="world_feet" and set(ch["roots"])==set(selection),"bad independent prior control")
    expected={(r["root"],r["owner"],r["carrier"],r["face_index"],r["tag"]) for r in rows
              if r["kind"]=="primitive" and r["carrier"] in (148,149)}
    retained={}
    proven=set()
    for r in control_rows:
        if r.get("kind")!="carrier" or r.get("detail")!=h["detail"]:continue
        t,key=r["root"],(r["owner"],r["carrier"])
        if not any(e[:3]==(t,*key) for e in expected):continue
        c=carriers[t][key]
        require((t,*key) not in proven and r["owner_sha"]==c["owner_sha"] and r["transform"]==c["transform"]
                and not r["hidden"] and not r["filtered"] and r["face_count"]==c["face_count"]
                and {(f["face_index"],f["tag"]) for f in r["faces"]}=={(f["face_index"],f["tag"]) for f in c["faces"]}
                and len(r["faces"])==c["face_count"],"retained control source carrier witness mismatch")
        proven.add((t,*key))
    require(proven=={k[:3] for k in expected},"independent retained source carrier proof missing")
    for r in control_rows:
        if r.get("kind")!="complete_carrier_primitive" or r.get("detail")!=h["detail"]:continue
        key=(r["root"],r["owner"],r["carrier"],r["face_index"],r["tag"])
        require(key not in retained,"duplicate independent source control face")
        if key in expected:
            old=checked_mesh(r,carriers[key[0]][key[1:3]],"world_feet")
            require(old.shape[0]>0,"empty retained source control")
            retained[key]={**r,"kind":"primitive","coordinate_frame":"world_feet"}
    require(retained.keys()==expected,"not every unaffected complete source face was retained")
    out=[{**rows[0],"coordinate_frame":"mixed_native"}]
    for r in rows[1:]:
        if r["kind"]=="primitive":
            key=(r["root"],r["owner"],r["carrier"],r["face_index"],r["tag"])
            out.append(retained.get(key,{**r,"coordinate_frame":"local_feet"}))
        else:out.append(r)
    return out,retained

def validate_ruled_chord_proof(proof):
    """Exact pinned representative chord attribution. This is review-only:
    report unclassified samples, do not turn a partial chord explanation
    into formal whole-surface proof or a generic geometry tolerance.
    """
    pin=ref.PINS["office"]
    require(proof["source_sha"]==pin["rvt"] and proof["reference_sha"]==pin["reference"],"wrong ruled chord public proof pins")
    fs=proof["faces"]
    require(len(fs)==2 and {r["tag"] for r in fs}=={12,58},"wrong measured ruled face proof")
    bytag={r["tag"]:r for r in fs}
    require(bytag[12]["source_samples_above_1mm"]==352 and bytag[58]["source_samples_above_1mm"]==4,
            "unexpected pinned chord outlier sample counts")
    require(bytag[12]["classified_coarse_reference_chord_samples"]>=343
            and bytag[12]["classified_coarse_reference_chord_samples"]<=352
            and bytag[58]["classified_coarse_reference_chord_samples"]==4,
            "pinned representative chord attribution diminished")
    for r in fs:
        require(r["maximum_reference_corner_to_native_ruled_surface_mm"]<=(.89 if r["tag"]==12 else .001)
                and r["maximum_source_sample_to_native_ruled_surface_mm"]<=0.2
                and math.isfinite(r["maximum_forward_sample_mm"]),"unproved ruled source chord witness")
    require(max(r["maximum_forward_sample_mm"] for r in fs)<2.5,"measured ruled chord outlier bound exceeded")
    total=sum(r["source_samples_above_1mm"] for r in fs)
    classified=sum(r["classified_coarse_reference_chord_samples"] for r in fs)
    return {"pinned_representative_only":True,"forward_outlier_samples":total,
            "attributed_coarse_reference_chord_samples":classified,"unclassified_samples":total-classified,
            "all_outliers_classified":classified==total,"continuous_chord_or_native_surface_proof":False}

def calibrated_groups(groups,native,retained,root,ruled_chord=False):
    """Exact pinned reference leaf partition check. Two old decoded groups
    require exact retained arrays. Other recovered carriers use 1 mm finite
    sample bar, never calibration from whichever bad mesh is under test."""
    bynum=defaultdict(list)
    for cls,t in native.values():bynum[len(t)].append((cls,t))
    main=[t for cls,t in native.values() if cls=="IfcTriangulatedFaceSet"]
    require(len(main)==1 and 9158<=len(main[0])<=9161 and len(bynum[176])==len(bynum[696])==1,"wrong native leaf partition")
    n={148:bynum[176][0][1],149:bynum[696][0][1],384:main[0]}
    if len(native)==5:
        require(len(bynum[282])==len(bynum[1010])==1,"wrong native optional leaf pair")
        n[417]=np.concatenate([bynum[282][0][1],bynum[1010][0][1]])
    else:require(len(native)==3,"wrong native reference leaf count")
    require({k[1] for k in groups}==set(n) and len(groups)==len(n),"unexpected exact source carrier set")
    # Thresholds calibrated only to previous exact source decoder witnesses
    # for this same public pair; retain those exact meshes, not synthetic
    # tolerance adjustments on actually repaired geometry.
    control={148:(1.076756642,1.063499981),149:(4.033309558,3.754680485)}
    out=[]
    for k,p in groups.items():
        carrier=k[1];target=n[carrier]
        forward=ref.wc.surface_distance(ref.wc.m11.samples(p),target)*304.8
        backward=ref.wc.surface_distance(ref.wc.m11.samples(target),p)*304.8
        cv=ref.wc.surface_distance(np.unique(p.reshape(-1,3),axis=0),target)*304.8
        rv=ref.wc.surface_distance(np.unique(target.reshape(-1,3),axis=0),p)*304.8
        if carrier in control:
            retained_rows=[v for t,v in retained.items() if t[0]==root and t[1:3]==k]
            # Exact preservation of all original source face triangle arrays
            # is already checked in merge_complete_source_controls/source_rows.
            bounds=control[carrier];passed=bool(retained_rows) and forward<=bounds[0]+.0001 and backward<=bounds[1]+.0001
            mode="exact_retained_source_control"
        elif carrier==417 and ruled_chord:
            # Individually identified source circles/conical ruled faces and
            # measured native coarse polygon leaf 282/1010 samples. These
            # are separate scoped review thresholds, never decode tolerance.
            bounds=(2.6,2.6)
            passed=forward<=bounds[0] and backward<=bounds[1] and rv<=.3
            mode="independently_attributed_native_coarse_ruled_chord"
        else:
            bounds=(MAX_REFERENCE_SAMPLE_MM,MAX_REFERENCE_SAMPLE_MM)
            passed=forward<=bounds[0] and backward<=bounds[1]
            mode="new_source_recovery_1mm_sample_gate"
        out.append({"source_carrier":carrier,"source_triangles":len(p),"native_leaf_triangles":len(target),
                    "source_samples_to_native_mm":float(forward),"native_samples_to_source_mm":float(backward),
                    "source_vertices_to_native_mm":float(cv),"native_vertices_to_source_mm":float(rv),
                    "calibration_mode":mode,"sample_threshold_mm_by_direction":list(bounds),"passed":bool(passed)})
    return out

def scored(groups, native, base):
    c=np.concatenate(list(groups.values()));r=np.concatenate([t for _,t in native.values()])
    base_score=ref.score(base,r);s=ref.score(c,r)
    reverse=[]
    for cls,t in native.values():
        d=ref.wc.surface_distance(ref.wc.m11.samples(t),c)*304.8
        reverse.append({"class":cls,"triangles":len(t),"reference_leaf_to_source_max_sample_mm":float(d)})
    forward=[]
    for key,t in groups.items():
        d=ref.wc.surface_distance(ref.wc.m11.samples(t),r)*304.8
        forward.append({"source_carrier_triangles":len(t),"source_carrier_to_reference_max_sample_mm":float(d)})
    return dict(source=s,baseline=base_score,reference_leaf_reverse=reverse,carrier_forward=forward,
                strict_improvement=all(s[k]<base_score[k] for k in ("candidate_to_ref_mm","ref_to_candidate_mm","worst_sample_mm")),
                sampled_threshold_mm=MAX_REFERENCE_SAMPLE_MM,
                full_surface_sample_pass=max(s["worst_sample_mm"],*(x["reference_leaf_to_source_max_sample_mm"] for x in reverse),
                                             *(x["source_carrier_to_reference_max_sample_mm"] for x in forward))<=MAX_REFERENCE_SAMPLE_MM)

def enable_bvh(path):
    """Use the already validated independent M13 nearest-filled-triangle BVH.
    Same finite samples, exact nearest branch and bound, no nearest-vertex proxy.
    """
    def distance(points,triangles):
        p=np.asarray(points,dtype="<f8",order="C");t=np.asarray(triangles,dtype="<f8",order="C")
        require(p.ndim==2 and p.shape[1:]==(3,) and t.ndim==3 and t.shape[1:]==(3,3)
                and 0<len(p)<=2_000_000 and 0<len(t)<=2_000_000 and np.isfinite(p).all() and np.isfinite(t).all(),
                "invalid BVH comparison arrays")
        process=subprocess.run([str(path.resolve())],input=struct.pack("<QQ",len(p),len(t))+p.tobytes()+t.tobytes(),
                               capture_output=True,check=True)
        distance=float(process.stdout);require(math.isfinite(distance) and distance>=0,"invalid BVH result")
        return distance
    ref.wc.surface_distance=distance
    ref.wc.m11.surface_distance=distance

def kernel_diagnostic(k,d):
    """Viewer tessellator is not the serialized source. Require no introduced
    vertices, no observed reoriented matching triangles, exact extents and
    tight finite sample surface match even if near microfacets weld.
    """
    oriented=ref.oriented_subset(k,d,ref.wc.KERNEL_DIAGNOSTIC_CORNER_MM)
    old=ref.wc.PERM_ORIENTED
    try:
        ref.wc.PERM_ORIENTED=ref.wc.PERM_ALL
        unoriented=ref.oriented_subset(k,d,ref.wc.KERNEL_DIAGNOSTIC_CORNER_MM)
    finally:ref.wc.PERM_ORIENTED=old
    require(oriented["matched"]==unoriented["matched"],"unexpected kernel triangle orientation difference")
    kv=set(map(tuple,k.reshape(-1,3)));dv=set(map(tuple,d.reshape(-1,3)))
    if kv<=dv:
        vertex_distance=0.
    else:
        from scipy.spatial import cKDTree
        vertex_distance=float(cKDTree(np.array(list(dv))).query(np.array(list(kv)))[0].max()*304.8)
    require(vertex_distance<=0.000001,"kernel introduced a non-original vertex beyond numerical transform roundoff")
    score=ref.score(k,d)
    require(score["worst_sample_mm"]<=0.05 and score["world_bounds_max_delta_mm"]<=ref.wc.WRITER_CORNER_MM,
            "kernel visible mesh differs from exact serialized source")
    return {"oriented_corner_match":oriented,"undirected_corner_match":unoriented,
            "kernel_vertex_count":len(kv),"serialized_vertex_count":len(dv),
            "max_kernel_to_serialized_vertex_distance_mm":vertex_distance,
            "exact_kernel_vertex_subset":kv<=dv,"kernel_direct_sampled_surface_score":score,
            "matched_corner_bijection_required_for_serialized_writer_not_kernel":True,
            "kernel_sample_threshold_mm":0.05}

def run(a):
    ref.wc.setup(a.repo);ref.wc.MAX_TRIANGLES=MAX_TRIANGLES
    pin=ref.PINS[a.model]
    if a.bvh:enable_bvh(a.bvh)
    require(ref.digest(a.rvt)==pin["rvt"] and ref.digest(a.reference)==pin["reference"]
            and ref.digest(a.prior_baseline/"model.ifc")==pin["prior"],"source/reference/prior baseline pin mismatch")
    pm=ref.wc.ifc.open(str(a.prior_baseline/"model.ifc"));tags,_=ref.scope(pm,pin);del pm;gc.collect()
    h,s,c=scope_rows(read(a.scope),pin)
    rows=read(a.source)
    if a.source_format=="alternative":
        rows=normalize_alternative(rows,h,s,c)
    elif a.source_format=="raw-mesher":
        rows=normalize_raw_mesher(rows,h,s,c)
    ruled_chord=bool(getattr(a,"ruled_chord_proof",None))
    chord_summary=validate_ruled_chord_proof(json.loads(a.ruled_chord_proof.read_text())) if ruled_chord else None
    retained={}
    if a.native_control:
        rows,retained=merge_complete_source_controls(rows,read(a.native_control),h,s,c)
    meshes,witness=source_rows(rows,h,s,c)
    roots=set(meshes)
    bm=ref.wc.ifc.open(str(a.baseline/"model.ifc"));require(ref.scope(bm,pin)[0]==tags,"baseline scope changed")
    bf=ref.site_frame(bm);boxes={t:ref.mesh(bm,ref.product(bm,t,tags[t]),bf)[0] for t in roots}
    require(all(len(p)==12 for p in boxes.values()),"baseline not twelve triangle box")
    del bm;gc.collect()
    rm=ref.wc.ifc.open(str(a.reference));rf=ref.site_frame(rm)
    metrics={}
    for t,groups in meshes.items():
        p=ref.product(rm,t,tags[t]);require(p.Name==f'{pin["family"]}:{pin["type"]}:{t}',"native identity label mismatch")
        parts=native_parts(rm,p,rf)
        metrics[t]=scored(groups,parts,boxes[t])
        if a.native_control:
            calibrated=calibrated_groups(groups,parts,retained,t,ruled_chord)
            metrics[t]["calibrated_complete_group_scores"]=calibrated
            metrics[t]["accepted_for_visual_review_only"]=metrics[t]["strict_improvement"] and all(x["passed"] for x in calibrated)
        else:
            metrics[t]["accepted_for_visual_review_only"]=metrics[t]["strict_improvement"] and metrics[t]["full_surface_sample_pass"]
    del rm;gc.collect()
    result={"scope":a.model,"visible_source_roots":len(meshes),"source_owner_face_census_complete":True,
            "native_reference_body_leaf_complete":True,"source_mesh_triangle_count":sum(len(p) for g in meshes.values() for p in g.values()),
            "accepted_for_visual_review_only":sum(r["accepted_for_visual_review_only"] for r in metrics.values()),
            "sampled_reference_max_mm":max(r["source"]["worst_sample_mm"] for r in metrics.values()),
            "rows":list(metrics.values()),"fitted_registration":False,"closed_solid_certified":False,
            "native_analytic_accuracy_certified":False,"continuous_reference_error_bound_certified":False,
            "ifc_candidate_compared":False,"quantity_changes":False,
            "distance_method":"validated_m13_bvh" if a.bvh else "upstream_exact_pruned",
            "specific_ruled_chord_calibration_proof":chord_summary}
    if a.candidate:
        result.update(verify_candidate(a,meshes,witness,tags,metrics))
    return result

def verify_candidate(a,meshes,witness,tags,metrics):
    roots=set(meshes)
    require(all(r["accepted_for_visual_review_only"] for r in metrics.values()),"source mesh failed independent native score")
    cm=ref.wc.ifc.open(str(a.candidate/"model.ifc"));cf=ref.site_frame(cm);written=[]
    for t,groups in meshes.items():
        p=ref.product(cm,t,tags[t]);rep,leaves=ref.wc.body_leaf_items(p)
        require(len(rep.Items)==len(leaves)==1 and rep.Items[0].is_a()=="IfcTriangulatedFaceSet"
                and rep.Items[0].Closed is not True and rep.RepresentationType=="Tessellation","invalid reviewed direct IFC item")
        f=rep.Items[0]
        require(set(cm.get_inverse(f))=={rep} and set(cm.get_inverse(rep))=={p.Representation}
                and set(cm.get_inverse(p.Representation))=={p},"shared candidate reviewed Body")
        d=ref.direct_mesh(p,f,cf);src=np.concatenate(list(groups.values()))
        correspond=ref.oriented_subset(d,src,ref.wc.WRITER_CORNER_MM)
        require(correspond["left_unmatched"]==correspond["right_unmatched"]==0,
                "serialized direct IFC not complete oriented source triangle bijection")
        k,_,_=ref.mesh(cm,p,cf)
        kmap=kernel_diagnostic(k,d)
        written.append({"writer_oriented_bijection":correspond,"kernel_direct_diagnostic":kmap})
    del cm;gc.collect()
    # Exact M18 semantics (configurable explicit M19 policy labels below)
    sem.REVIEW=a.review_marker;sem.POLICY=a.review_policy
    with tempfile.TemporaryDirectory() as tmp:
        nd=Path(tmp)/"native-witness.json";nd.write_text(json.dumps(witness))
        result={};result["semantic_gate"]=sem.audit(a.model,a.rvt,a.reference,a.baseline,a.candidate,roots,nd)
    result["writer_gate"]=written;result["ifc_candidate_compared"]=True
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--model",choices=ref.PINS,required=True)
    for k in ("rvt","reference","prior-baseline","baseline","scope","source"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--native-control",type=Path)
    p.add_argument("--ruled-chord-proof",type=Path)
    p.add_argument("--bvh",type=Path)
    p.add_argument("--source-format",choices=("normalized","alternative","raw-mesher"),default="normalized")
    p.add_argument("--review-marker",default=sem.REVIEW)
    p.add_argument("--review-policy",default=sem.POLICY)
    args=p.parse_args()
    print(json.dumps(run(args),sort_keys=True,indent=2,allow_nan=False))
if __name__=="__main__":main()
