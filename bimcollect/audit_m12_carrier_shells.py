#!/usr/bin/env python3
"""M12 diagnostic audit of unsplit exact native Geometry carrier shells.

Use only the pinned public same-save Nordic terrain pairs. No mesh, IFC, or
Qto is written. Edge-incidence and separating-plane witnesses apply to the
tessellated shells, not the continuous underlying analytic Revit solids.
"""
import argparse
import collections
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
import numpy as np
import ifcopenshell
import ifcopenshell.geom

ROOTS={1360562,1360832,1360862,1360892,1360922,1360950}
PINS={
    "concrete": ("12477111d81ffca78d87a22a64d5e1f69ff1f8d027148c749e7c2d570087ecad",
                 "efe164b29316e5b8959152bb883cfbb70555ee9a787114b4a22d7c43ea72ea63",
                 "64e529e9197108f02eee2c4bb17085b35c9e660d614b5019eaeb971653c84d33"),
    "timber": ("838118fd85da2451e47448dd4dae1b1dac9b3a74dbaedfbae4afce9ca915c57c",
               "4defb5d158fcbd6dc3098c423c153e6fc2778796bda1cf5c4fe33c86199ff39b",
               "d725c418fe1c22bd768d7c03aa2d4818b1c1609e6a2ae38342b2fecaba49f9cf"),
}
MM=304.8
WELD=1e-6
PLANE_EPS=1e-9  # roundoff tolerance, not a general merge/closure tolerance
BOX_TOL=0.02  # candidate item matching only, never a fidelity acceptance bound
STRICT=0.001*MM

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def triangles(row):
    v=np.asarray(row["vertices"])
    t=np.asarray(row["triangles"])
    require(v.dtype.kind in "iuf" and t.dtype.kind in "iu", "non-numeric or fractional indices")
    require(v.ndim==2 and v.shape[1]==3 and 0<len(v)<=1_000_000, "invalid vertex array")
    require(t.ndim==2 and t.shape[1]==3 and 0<len(t)<=1_000_000, "invalid triangle array")
    require(np.isfinite(v).all() and (0<=t).all() and (t<len(v)).all(), "invalid mesh")
    return v.astype(float)[t.astype(np.int64)]

def tri_census(t):
    # Quantized directed incidence, not a claim of geometric self-intersection-free solid.
    require(t.shape[1:]==(3,3) and 0<len(t) and np.isfinite(t).all(), "invalid triangles")
    scaled=np.rint(t/WELD)
    require(np.abs(scaled).max() <2**62, "weld overflow")
    quant=scaled.astype(np.int64)
    edges=collections.defaultdict(list)
    faces={}
    degenerate,duplicates=0,0
    for i,tr in enumerate(quant):
        a,b,c=(tuple(x) for x in tr)
        f=tuple(sorted((a,b,c)))
        if len(set(f))!=3 or np.linalg.norm(np.cross(t[i,1]-t[i,0],t[i,2]-t[i,0]))<=1e-12:
            degenerate+=1
        if f in faces:
            duplicates+=1
        # Orientation sign: parity relative to sorted facet keys, only when distinct.
        if len(set(f))==3:
            parity=1 if (a,b,c) in (f,(f[1],f[2],f[0]),(f[2],f[0],f[1])) else -1
            faces[f]=parity
        for u,v in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((u,v)))].append((i,1 if u<v else -1))
    bad=sum(len(uses)!=2 or sum(s for i,s in uses)!=0 for uses in edges.values())
    adj=[set() for _ in range(len(t))]
    for uses in edges.values():
        if len(uses)==2:
            i,j=uses[0][0],uses[1][0]
            if i!=j:
                adj[i].add(j); adj[j].add(i)
    visited=set()
    components=0
    for i in range(len(t)):
        if i in visited: continue
        components+=1; stack=[i]; visited.add(i)
        while stack:
            for j in adj[stack.pop()]:
                if j not in visited:
                    visited.add(j); stack.append(j)
    # Orientation only. Do not expose even a proxy volume as a quantity.
    v=t-t.reshape(-1,3).mean(axis=0)
    sign=float(np.einsum("ij,ij->i",v[:,0],np.cross(v[:,1],v[:,2])).sum())
    return ({"triangles":len(t), "bad_oriented_edges":bad,
             "duplicate_facets":duplicates,"degenerate_facets":degenerate,
             "connected_components":components,
             "edge_closed":bad==duplicates==degenerate==0,
             "single_connected_edge_closed":bad==duplicates==degenerate==0 and components==1,
             "signed_orientation":"positive" if sign>1e-12 else "negative" if sign< -1e-12 else "zero",
             "bbox_low":t.reshape(-1,3).min(axis=0).tolist(),
             "bbox_high":t.reshape(-1,3).max(axis=0).tolist()},faces,edges)

def normals(t):
    n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]); lengths=np.linalg.norm(n,axis=1)
    return n[lengths>1e-12]/lengths[lengths>1e-12,None]

def pair_proof(a,b,fa,fb,ea,eb):
    # Sufficient certificate (not a complete collision detector): a separating
    # supporting plane for all vertices proves the triangle convex hulls have no
    # strict positive overlap along that axis, modulo tiny numerical roundoff.
    # Nonseparable concave disjoint shells remain unresolved. No Boolean union.
    va=np.unique(a.reshape(-1,3),axis=0); vb=np.unique(b.reshape(-1,3),axis=0)
    center=(va.mean(axis=0)+vb.mean(axis=0))/2
    va=va-center; vb=vb-center
    shared=set(fa)&set(fb); same=sum(fa[f]==fb[f] for f in shared)
    shared_edges=len(set(ea)&set(eb))
    if set(fa)==set(fb) or same:
        return {"status":"duplicate_or_same_winding_shared_face","shared_faces":len(shared),
                "same_winding_shared_faces":same,"shared_welded_edges":shared_edges}
    axes=np.concatenate((np.eye(3),normals(a),normals(b)))
    axes=axes[np.isfinite(axes).all(axis=1)]
    # Dedup approximate normals only for efficiency: every retained axis is
    # still tested against all (unrounded) vertices. No projection rounding.
    _,ix=np.unique(np.rint(axes*1e8),axis=0,return_index=True); axes=axes[np.sort(ix)]
    require(len(axes)<=50_000,"axis budget")
    best=-math.inf; axis=None; flipped=False
    for start in range(0,len(axes),64):
        block=axes[start:start+64]
        aa,bb=va@block.T,vb@block.T
        gap=np.maximum(bb.min(axis=0)-aa.max(axis=0),aa.min(axis=0)-bb.max(axis=0))
        j=int(np.argmax(gap))
        if gap[j]>best:
            best=float(gap[j]); axis=block[j].tolist()
            flipped=bool(aa.min(axis=0)[j]-bb.max(axis=0)[j] > bb.min(axis=0)[j]-aa.max(axis=0)[j])
    return {"status":"separated_by_support_plane" if best>PLANE_EPS else
            "contact_by_support_plane_with_roundoff" if best>=-PLANE_EPS and shared_edges else
            "unresolved", "support_gap_mm":best*MM, "axis":axis,"axis_flipped":flipped,
            "shared_faces":len(shared),"same_winding_shared_faces":same,"shared_welded_edges":shared_edges}

def pairs(meshes):
    rows=[]
    for (ka,a),(kb,b) in itertools.combinations(meshes.items(),2):
        ca,fa,ea=tri_census(a); cb,fb,eb=tri_census(b)
        q=pair_proof(a,b,fa,fb,ea,eb)
        rows.append(dict(carriers=[ka,kb],**q))
    return rows

def samples(t):
    return np.unique(np.concatenate([t.reshape(-1,3),t.mean(axis=1),
        (t[:,0]+t[:,1])/2,(t[:,1]+t[:,2])/2,(t[:,2]+t[:,0])/2]),axis=0)

def score(a,b,rich=True):
    va=np.unique(a.reshape(-1,3),axis=0); vb=np.unique(b.reshape(-1,3),axis=0)
    av=float(surface_distance(va,b))*MM
    bv=float(surface_distance(vb,a))*MM
    x,y=(float(surface_distance(samples(a),b))*MM,float(surface_distance(samples(b),a))*MM) if rich else (av,bv)
    require(np.isfinite([av,bv,x,y]).all(),"nonfinite surface scores")
    return {"candidate_vertices_to_reference_mm":av,"reference_vertices_to_candidate_mm":bv,
            "candidate_samples_to_reference_mm":x,"reference_samples_to_candidate_mm":y,
            "worst_sample_mm":max(x,y)}

def parse_probe(path):
    release=[]; roots=collections.defaultdict(list)
    with Path(path).open() as f:
        for line in f:
            row=json.loads(line)
            if row["kind"]=="release": release.append(row)
            else:
                require(row["root"] in ROOTS,"unexpected root")
                roots[row["root"]].append(row)
    require(len(release)==1 and release[0]["saved"]==release[0]["layout"]==2024,"unmeasured release")
    require(set(roots)==ROOTS,"missing/extra roots")
    return roots

def key(r):
    return str(r["source_owner"])+":"+str(r.get("carrier_index",r.get("object_index")))

def carrier_meshes(rows,root):
    selection=[r for r in rows if r["kind"]=="selection"]
    require(len(selection)==1,"ambiguous selection")
    s=selection[0]
    require(s["identity"]["element_id"]==root and s["status"]=="complete_bounded_graph"
            and not s["diagnostic"] and s["root_class"]=="GElement","root source identity")
    require(isinstance(s["source"]["body_sha256"],str) and len(s["source"]["body_sha256"])==64,
            "root body digest absent")
    # No broad tolerance of unknown filters/partial geometry. Report selection
    # refusal in the aggregate; do not silently drop source bodies.
    require(not s["traversal_diagnostics"] and not s["ordinary_diagnostics"]
            and not s["ordinary_unbounded"],"partial or diagnostic source geometry")
    selected=[r for r in rows if r["kind"]=="carrier"]
    require(len(selected)==s["selected"],"selected carrier count")
    by={}
    for r in selected:
        k=key(r)
        require(k not in by,"same source owner/index selected by multiple paths")
        require(r["class"]=="Geometry" and r["owner_root_class"]=="GElement"
                and r["owner_status"]=="complete_bounded_graph" and
                r["owner_identity"]["element_id"]==r["source_owner"]
                and len(r["source"]["body_sha256"])==64 and
                r["path"] and r["path"][0]==0 and not r["hidden"] and not r["filtered"],
                "invalid selected owner/path/class")
        m=np.asarray(r["world_transform"],dtype=float)
        require(r["transform_finite"] and m.shape==(4,4) and np.isfinite(m).all()
                and np.array_equal(m[3],[0,0,0,1]) and
                np.max(np.abs(m[:3,:3].T@m[:3,:3]-np.eye(3)))<=1e-8,
                "non-rigid selected transform")
        by[k]=r
    faces=collections.defaultdict(list); raw=collections.defaultdict(list)
    for r in rows:
        if r["kind"] in {"ordinary_mesh","face_source"}:
            k=key(r); require(k in by,"primitive or face pointer not selected")
            (faces if r["kind"]=="ordinary_mesh" else raw)[k].append(r)
        elif r["kind"] in {"topology","mesh"}:
            require(False,"unexpected GPolyMesh; this lane requires Geometry carriers")
    require(set(by)=={"1360349:"+str(i) for i in (11,63,70,71,72,73,77)}
            and set(faces)==set(raw)==set(by)-{"1360349:11"}
            and sum(map(len,faces.values()))==s["ordinary_primitives"]==66,
            "unmeasured source carrier/observed primitive grouping")
    result={}; witness={}; pointer_complete=True
    for k,rs in faces.items():
        tags=[r["face_tag"] for r in rs]
        require(len(set(tags))==len(tags) and all(isinstance(t,int) and t>=0 for t in tags),
                f"{k}: duplicate or unidentified decoded face")
        pr=raw[k]
        if pr:
            require(len({r["face_index"] for r in pr})==len(pr)
                    and len({r["face_start"] for r in pr})==len(pr)
                    and len({r["pointer"]["offset"] for r in pr})==len(pr)
                    and all(r["face_class"]=="Face" and r["pointer"]["pointer_token"]>0
                            for r in pr), f"{k}: duplicate/invalid raw face pointer or start")
            require([r["face_tag"] for r in pr]==tags,
                    f"{k}: complete raw-pointer/decoded face order mismatch")
            # The first research probe also works without GraphEdge metadata,
            # but its helper pointer() can fall back to a unique token. A
            # positive review gate demands exactly validated explicit edges.
            for r in pr:
                edge=r.get("edge")
                if edge is None:
                    pointer_complete=False
                    continue
                require(edge["source_object_index"]==r["carrier_index"]
                        and edge["pointer_offset"]==r["pointer"]["offset"]
                        and edge["pointer_token"]==r["pointer"]["pointer_token"]
                        and edge["target_object_index"]==r["face_index"]
                        and (r["pointer"].get("class_tag") is None
                             or edge["target_class_tag"]==r["pointer"]["class_tag"]),
                        f"{k}: explicit face edge identity mismatch")
        else:
            pointer_complete=False
        result[k]=np.concatenate([triangles(r) for r in rs])
        witness[k]={"source_owner_id":by[k]["source_owner"],"object_index":by[k]["object_index"],
                    "path":by[k]["path"],"world_transform":by[k]["world_transform"],
                    "source_sha256":by[k]["source"]["body_sha256"],"face_tags":tags,
                    "raw_face_pointer_count":len(pr) if pr else None}
    return result,witness,pointer_complete

def ifc_product(model,root,ref=False):
    matches=[e for e in model.by_type("IfcElement") if e.Tag==str(root)]
    require(len(matches)==1 and matches[0].is_a("IfcWasteTerminal"),"IFC Tag/class ambiguous")
    e=matches[0]; require(e.Representation and not getattr(e,"IsDecomposedBy",()) and
                          not getattr(e,"IsNestedBy",()),"represented product ambiguous")
    require(len([r for r in e.Representation.Representations if r.RepresentationIdentifier=="Body"])==1,
            "missing/duplicate Body")
    settings=ifcopenshell.geom.settings();settings.set("use-world-coords",True)
    sh=ifcopenshell.geom.create_shape(settings,e)
    require(not lost_items(settings,e,sh.geometry.item_ids),"IFC lost body items")
    v=np.asarray(sh.geometry.verts,dtype=float).reshape(-1,3)
    f=np.asarray(sh.geometry.faces,dtype=np.int64).reshape(-1,3)
    require(len(v) and len(f) and np.isfinite(v).all() and (0<=f).all() and (f<len(v)).all(),"bad IFC mesh")
    t=site_frame(model)(v)[f]
    ids=np.asarray(sh.geometry.item_ids,dtype=np.int64)
    require(len(ids)==len(t),"IFC item ID cardinality")
    parts={str(i):t[ids==i] for i in np.unique(ids)}
    if ref:
        require(len(parts)==7 and all(model.by_id(int(i)).is_a("IfcPolygonalFaceSet")
                and model.by_id(int(i)).Closed is True for i in parts),
                "reference expected seven explicit Closed IfcPolygonalFaceSet")
    return e.GlobalId,t,parts

def bounds(t):
    v=t.reshape(-1,3)
    return np.stack((v.min(axis=0),v.max(axis=0)))

def item_matches(a,b):
    # Contract: a unique one-to-one correspondence by tight world bounds,
    # not matching each carrier to nearest arbitrary geometry. If ambiguous,
    # report no correspondence. Scores afterward quantify remaining error.
    candidates={k:[i for i,x in b.items() if np.max(np.abs(bounds(t)-bounds(x)))<=BOX_TOL]
                for k,t in a.items()}
    if len(a)!=len(b) or any(not v for v in candidates.values()):
        return None,candidates
    keys=list(a); possible=[]
    # 7! cap is tiny. Stop after two candidate assignments.
    require(len(keys)<=8,"association budget")
    for assignment in itertools.product(*(candidates[k] for k in keys)):
        if len(set(assignment))==len(keys):
            possible.append(dict(zip(keys,assignment)))
            if len(possible)>1:break
    return possible[0] if len(possible)==1 else None,candidates

def audit(a):
    global site_frame,lost_items,surface_distance
    sys.path.insert(0,str(Path(a.repo)/"tools/re"))
    from ifc_common import site_frame,lost_items
    from mesh_bodies_vs_ifc import surface_distance
    rvt,refpin,basepin=PINS[a.kind]
    require(sha(a.rvt)==rvt and sha(a.reference)==refpin,"public source/reference pin mismatch")
    require(sha(a.baseline)==basepin,"M11 known baseline pin mismatch")
    base,ref=ifcopenshell.open(str(a.baseline)),ifcopenshell.open(str(a.reference))
    roots=parse_probe(a.probe); results=[]
    for root,rows in sorted(roots.items()):
        try:
            candidate,witness,pointers=carrier_meshes(rows,root)
            g,bt,_=ifc_product(base,root)
            gr,rt,reference=ifc_product(ref,root,True)
            require(g==gr,"baseline/reference GUID mismatch")
            cc={k:tri_census(t)[0] for k,t in candidate.items()}
            rc={k:tri_census(t)[0] for k,t in reference.items()}
            cpair=pairs(candidate); rpair=pairs(reference)
            # Do not split carrier73 from geometric connectedness: the strict
            # native Face->Loop->Edge source adjacency probe refused. Compare
            # each singly connected carrier to its unambiguous exact-reference
            # item, and the *whole* disconnected carrier to the two remaining
            # reference items jointly. This is a surface diagnostic only.
            require(set(candidate)=={"1360349:"+str(i) for i in (63,70,71,72,73,77)},
                    "unmeasured nonempty carrier set")
            disconnected="1360349:73"
            require(cc[disconnected]["connected_components"]==2,"unmeasured disconnected carrier")
            options={k:[i for i,x in reference.items()
                        if np.max(np.abs(bounds(t)-bounds(x)))<=BOX_TOL]
                     for k,t in candidate.items() if k!=disconnected}
            require(all(len(v)==1 for v in options.values()),"ambiguous single carrier reference item")
            mapping={k:v[0] for k,v in options.items()}
            require(len(set(mapping.values()))==5,"ambiguous single-carrier reference bijection")
            rest=sorted(set(reference)-set(mapping.values()))
            require(len(rest)==2,"unmeasured disconnected reference pair")
            combined_reference=np.concatenate([reference[i] for i in rest])
            require(np.max(np.abs(bounds(candidate[disconnected])-bounds(combined_reference)))<=BOX_TOL,
                    "disconnected aggregate reference world-bounds mismatch")
            per_item={k:{"reference_items":[i],**score(candidate[k],reference[i])}
                      for k,i in mapping.items()}
            per_item[disconnected]={"reference_items":rest,"unsplit_native_carrier":True,
                                    **score(candidate[disconnected],combined_reference)}
            alltri=np.concatenate(list(candidate.values()))
            whole=score(alltri,rt); old=score(bt,rt)
            closed=all(v["edge_closed"] and v["signed_orientation"]=="positive" for v in cc.values())
            refclosed=all(v["single_connected_edge_closed"] and v["signed_orientation"]=="positive"
                          for v in rc.values())
            results.append({"root":root,"guid":g,"source_carriers":witness,
                            "all_nonempty_source_face_edges_present":pointers,
                            "selected_carrier_without_emitted_face_rows":"1360349:11",
                            "explicit_empty_semantics_proven":False,
                            "native_component_adjacency_proven":False,
                            "candidate_shells":cc,"reference_shells":rc,
                            "candidate_pair_proofs":cpair,"reference_pair_proofs":rpair,
                            "candidate_combined":tri_census(alltri)[0],
                            "reference_combined":tri_census(rt)[0],
                            "single_carrier_reference_item_match":mapping,
                            "unsplit_disconnected_reference_items":rest,
                            "per_carrier_surface":per_item,"full_candidate_surface":whole,
                            "baseline_surface":old,"all_nonempty_carriers_edge_closed":closed,
                            "all_reference_items_connected_closed":refclosed,
                            "visual_preview_admission":False,
                            "strict_single_pair_geometry_test_passes":False,
                            "production_admission":False})
        except (ValueError, RuntimeError, KeyError) as e:
            results.append({"root":root,"refusal":str(e),"production_admission":False})
    return {"source_kind":a.kind,"rvt_sha256":rvt,"reference_sha256":refpin,
            "baseline_sha256":basepin,"probe_sha256":sha(a.probe),
            "review_only":True,"strict_sampler_bound_mm":STRICT,"results":results,
            "independent_source_family_holdout_proven":False,"production_admission":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind",choices=tuple(PINS),required=True)
    for n in ("repo","rvt","reference","baseline","probe","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    result=audit(a)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps({"roots":len(result["results"]),
                      "strict_geometry_tests":sum(x.get("strict_single_pair_geometry_test_passes",False) for x in result["results"]),
                      "complete_individual_shells":sum(x.get("all_candidate_carriers_closed",False) for x in result["results"]),
                      "refused_roots":sum("refusal" in x for x in result["results"]),
                      "production_admission":False},sort_keys=True))
