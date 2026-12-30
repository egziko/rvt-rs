#!/usr/bin/env python3
"""M18 pinned same-save sink oracle, independent of RVT Hermite decoder.

Native references are tessellations, and distances are finite-sample surface
comparisons, not continuous Hausdorff or analytic surface/solid certification.
No fitted registration, quantity generation or geometry edit. Source admission
must be separately witnessed by a native raw topology/face owner audit.
"""
from __future__ import annotations
import argparse
from collections import Counter, deque
import gc
import json
from pathlib import Path
import numpy as np
import audit_m17_wc_review as wc
import audit_m17_mep_inventory as inv
import audit_m12_faceted_lab as lab
import audit_m17_mixed_semantics as visual

PINS = {
    "office": {
        "rvt": "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906",
        "reference": "b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382",
        "prior": "f9fcd8e7163ab2932af06fb9aa1626550ed6a0dd49a0829fc0e92ac144e73499",
        "family": "Pesuallas", "type": "PA-2",
        "targets": {1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816}},
    "housing": {
        "rvt": "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c",
        "reference": "0b501ab5222724ebab7cad7b94ea132c07dc517588f946f77e51b6f43ec6a883",
        "prior": "886c5ba5dcf4c9c3452e5d23e1e096fbf9fe8518e0596c373f9eee8fb1f262d7",
        "family": "Allas", "type": "PA-1",
        "targets": {1496176,1550897,1566651,1715502,1961431,1974894,1975382}},
}
HERMITE = "partial: unsupported surface HermiteSurf"
REVIEW = lab.REVIEW
require = wc.require
digest = wc.digest

def field(v, name, typ, pset=inv.RECORD_SET):
    x, state = inv.field(v, pset, name, typ)
    require(state == "explicit", "missing/ambiguous field: " + name)
    return x

def scope(model, pin):
    out, types = {}, set()
    for e in model.by_type("IfcSanitaryTerminal"):
        vals = inv.props(e)
        refusal, _ = inv.field(vals, inv.RECORD_SET, "SavedMeshRefusal", str)
        if refusal != HERMITE: continue
        source = field(vals, "BodySource", str)
        profile = field(vals, "ProfileResolved", bool)
        family = field(vals, "FamilyName", str)
        name = field(vals, "TypeName", str)
        typ = field(vals, "Type Id", str, inv.OTHER_SET)
        require(source in lab.BOX and profile is False and
                family == pin["family"] and name == pin["type"] and
                typ.isascii() and typ.isdecimal() and int(typ)>0,
                "unexpected Hermite-only model-local type or actual fallback marker")
        require(str(e.Tag).isascii() and str(e.Tag).isdecimal(), "noninteger tag")
        tag = int(e.Tag)
        require(tag not in out and e.GlobalId not in out.values(), "duplicate target identity")
        obs = inv.representation_observation(e)
        require(inv.classify(source, profile, refusal, obs) == "record_box_body",
                "not an actual independent record box")
        require(not getattr(e, "IsDecomposedBy", ()) and not getattr(e, "IsNestedBy", ()),
                "selected owner is a container")
        out[tag] = e.GlobalId
        types.add(typ)
    require(out.keys() == pin["targets"] and len(types)==1,
            "pinned Hermite-only scope mismatch")
    return out, next(iter(types))

def product(model, tag, guid):
    elements = model.by_type("IfcElement")
    found = [x for x in elements if x.GlobalId == guid]
    require(len(found)==1 and found[0].is_a()=="IfcSanitaryTerminal" and
            str(found[0].Tag)==str(tag) and
            sum(str(x.Tag)==str(tag) for x in model.by_type("IfcSanitaryTerminal"))==1,
            "nonunique or mismatched class/Tag/GUID")
    return found[0]

def site_frame(model):
    # Native Housing contains four other IfcSite objects used as modeled
    # nested items. Select the sole IfcSite explicitly aggregated by IfcProject.
    projects=model.by_type("IfcProject")
    require(len(projects)==1, "ambiguous project")
    roots=[x for rel in projects[0].IsDecomposedBy
           for x in rel.RelatedObjects if x.is_a()=="IfcSite"]
    require(len(roots)==1 and roots[0].ObjectPlacement is not None
            and roots[0].ObjectPlacement.PlacementRelTo is None, "ambiguous root site")
    site=roots[0]
    mat=np.asarray(wc.placement.get_local_placement(site.ObjectPlacement),dtype=float)
    unit=float(wc.unit.calculate_unit_scale(model))
    r=mat[:3,:3]
    require(mat.shape==(4,4) and np.isfinite(mat).all() and np.isfinite(unit) and unit>0
            and np.allclose(r.T@r,np.eye(3),atol=1e-9,rtol=0)
            and np.linalg.det(r)>0 and np.allclose(r[2],[0,0,1],atol=1e-9,rtol=0)
            and np.allclose(r[:,2],[0,0,1],atol=1e-9,rtol=0), "invalid horizontal site transform")
    origin=mat[:3,3]*unit
    def transform(v):
        return ((v-origin)@r)/.3048
    return site.ObjectPlacement.id(), unit, transform

def require_site_ancestry(e, site_id):
    seen=set()
    p=e.ObjectPlacement
    while p is not None:
        require(p.id() not in seen and p.is_a()=="IfcLocalPlacement" and len(seen)<32,
                "invalid selected placement ancestry")
        seen.add(p.id())
        p=p.PlacementRelTo
    require(site_id in seen and len(seen)>=2,"selected occurrence not under verified site")

def product_frame(e,fr):
    site_id,unit,transform=fr
    require_site_ancestry(e,site_id)
    m=np.asarray(wc.placement.get_local_placement(e.ObjectPlacement),dtype=float)
    require(m.shape==(4,4) and np.isfinite(m).all(),"invalid product placement")
    o=transform((m[:3,3]*unit).reshape(1,3))[0]
    # Normalized site-relative product origin/axis signatures. Product frames
    # need not use equivalent local origins; mapped Body transforms may differ.
    # These are diagnostics, not a fitted alignment or a source pose oracle.
    axes=transform((m[:3,3]*unit)+.3048*m[:3,:3].T)-o
    return o,axes

def raw_reference_body_points(model,e,fr):
    # Independent used-index vertex transform, not tessellator output,
    # preserving actual mapped item and product placements.
    site_id,unit,transform=fr
    require_site_ancestry(e,site_id)
    rep,leaves=wc.body_leaf_items(e)
    root=np.asarray(wc.placement.get_local_placement(e.ObjectPlacement),dtype=float)
    points=[];seen=[]
    def walk(item,m):
        if item.is_a()=="IfcMappedItem":
            mm=m@wc.placement.get_mappeditem_transformation(item)
            for child in item.MappingSource.MappedRepresentation.Items:walk(child,mm)
        elif item.is_a() in ("IfcTriangulatedFaceSet","IfcPolygonalFaceSet"):
            require(not item.PnIndex,"reference point remapping unsupported")
            v=np.asarray(item.Coordinates.CoordList,dtype=float)
            require(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all(),
                    "invalid raw reference points")
            if item.is_a()=="IfcTriangulatedFaceSet":
                used={i for face in item.CoordIndex for i in face}
            else:
                used={i for face in item.Faces for i in face.CoordIndex}
                for face in item.Faces:
                    for hole in getattr(face,"InnerCoordIndices",[]) or ():used.update(hole)
            require(used and min(used)>0 and max(used)<=len(v),"raw reference index bounds")
            points.append(transform((v[np.array(sorted(used))-1]@m[:3,:3].T+m[:3,3])*unit))
            seen.append(item.id())
        else:raise ValueError("unsupported native reference Body leaf "+item.is_a())
    for item in rep.Items:walk(item,root)
    require(set(seen)==set(leaves),"raw reference Body leaf scope mismatch")
    return np.concatenate(points,axis=0)

def placement_bounds_diagnostic(box,ref,box_frame,ref_frame):
    b,r=box.reshape(-1,3),ref.reshape(-1,3)
    blo,bhi=b.min(axis=0),b.max(axis=0)
    rlo,rhi=r.min(axis=0),r.max(axis=0)
    bo,ba=box_frame;ro,ra=ref_frame
    return {"box_min_minus_reference_mm":((blo-rlo)*304.8).tolist(),
            "box_max_minus_reference_mm":((bhi-rhi)*304.8).tolist(),
            "box_extent_minus_reference_mm":(((bhi-blo)-(rhi-rlo))*304.8).tolist(),
            "box_center_minus_reference_mm":(((bhi+blo)-(rhi+rlo))*152.4).tolist(),
            "product_origin_delta_mm":float(np.linalg.norm(bo-ro)*304.8),
            "product_axis_vector_difference_max":float(np.linalg.norm(ba-ra,axis=1).max()),
            "source_pose_certified_by_this_comparison":False,
            "surface_discrepancy_is_shape_only":False}

def mesh(model, e, fr):
    site_id,unit,transform=fr
    require_site_ancestry(e,site_id)
    rep, leaves = wc.body_leaf_items(e)
    st = wc.geom.settings()
    st.set("use-world-coords", True)
    shape = wc.geom.create_shape(st, e, rep)
    v = np.asarray(shape.geometry.verts, dtype=float).reshape(-1,3)
    raw = np.asarray(shape.geometry.faces)
    require(raw.dtype.kind in "iu" and raw.size and raw.size%3==0 and np.isfinite(v).all(),
            "invalid kernel mesh")
    f=raw.reshape(-1,3)
    require(f.min()>=0 and f.max()<len(v), "kernel face index outside vertices")
    t=wc.checked_triangles(transform(v)[f])
    ids=np.asarray(shape.geometry.item_ids)
    require(ids.shape==(len(t),) and ids.dtype.kind in "iu" and set(ids.tolist())==set(leaves),
            "missing, ambiguous or non-Body leaf in kernel mesh")
    return t, Counter(model.by_id(i).is_a() for i in leaves), Counter(ids.tolist())

def direct_mesh(e, face, fr):
    # No mapping is admitted by candidate_marker. Resolve the product's own
    # local placement and declared units independently from IfcOpenShell mesh.
    site_id,unit,transform=fr
    require_site_ancestry(e,site_id)
    m=wc.placement.get_local_placement(e.ObjectPlacement)
    require(not face.PnIndex and not face.Normals,"unsupported remap/normals")
    v=np.asarray(face.Coordinates.CoordList,dtype=float)
    t=np.asarray(face.CoordIndex)
    require(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all()
            and t.ndim==2 and t.shape[1]==3 and t.dtype.kind in "iu"
            and len(t)>0 and t.min()>=1 and t.max()<=len(v),"bad direct mesh")
    world=(v[t-1]@m[:3,:3].T+m[:3,3])*unit
    if np.linalg.det(m[:3,:3])<0:world=world[:,[0,2,1]]
    return wc.checked_triangles(transform(world.reshape(-1,3)).reshape(-1,3,3))

def oriented_subset(kernel, direct, bound_mm):
    # Sparse centroid-neighborhood search makes >10k facet sinks tractable.
    # Actual oriented cyclic corner comparisons (no nearest centroid alone);
    # one-to-one augmenting paths correctly handle coincident microfacets.
    from scipy.spatial import cKDTree
    a,b=wc.checked_triangles(kernel),wc.checked_triangles(direct)
    tol=bound_mm/304.8
    require(np.isfinite(tol) and tol>=0,"invalid diagnostic tolerance")
    tree=cKDTree(b.mean(axis=1))
    neighbors=tree.query_ball_point(a.mean(axis=1),tol+1e-10,return_length=True)
    require(int(neighbors.sum())<=5_000_000,"centroid pair budget exceeded")
    edges=[]
    for row,near in zip(a,tree.query_ball_point(a.mean(axis=1),tol+1e-10)):
        if not near:edges.append([]);continue
        pts=b[near]
        errors=np.min([np.linalg.norm(pts[:,list(p),:]-row,axis=2).max(axis=1)
                       for p in wc.PERM_ORIENTED],axis=0)
        edges.append(sorted((int(i),float(err)) for i,err in zip(near,errors) if err<=tol))
    lm,rm={},{}
    for start in sorted(range(len(a)),key=lambda i:(len(edges[i]),i)):
        todo=deque([start]); seen={start}; parents={}; free=None
        while todo and free is None:
            i=todo.popleft()
            for j,err in edges[i]:
                if j in parents:continue
                parents[j]=(i,err)
                if j not in rm:free=j;break
                if rm[j] not in seen:seen.add(rm[j]);todo.append(rm[j])
        while free is not None:
            i,err=parents[free]; prev=lm.get(i);lm[i]=(free,err);rm[free]=i
            free=None if prev is None else prev[0]
    return {"kernel_triangles":len(a),"direct_triangles":len(b),"matched":len(lm),
            "left_unmatched":len(a)-len(lm),"right_unmatched":len(b)-len(rm),
            "ambiguous_left_candidates":sum(len(x)>1 for x in edges),
            "matched_corner_max_mm":max((err*304.8 for _,err in lm.values()),default=None),
            "kernel_only_diagnostic_corner_bound_mm":bound_mm}

def candidate_marker(e):
    vals=inv.props(e)
    require(field(vals, "BodySource", str)==REVIEW and
            field(vals, "GeometryReviewRequired", bool) is True and
            field(vals, "ProfileResolved", bool) is False and
            "no new quantities" in field(vals,"GeometryReviewPolicy",str),
            "not an explicit review-only surface")
    # Ensure this is direct single-owner triangles, not a shared geometry map,
    # proxy box, or inferred closed solid. Independent raw source audit remains
    # a separate gate; this check does not certify an authored primitive.
    rep, leaves=wc.body_leaf_items(e)
    require(len(leaves)==1 and len(rep.Items)==1 and rep.Items[0].id()==leaves[0] and
            rep.Items[0].is_a()=="IfcTriangulatedFaceSet" and
            rep.Items[0].Closed is not True, "expected one direct open triangle set")
    return rep, rep.Items[0]

def score(a,b):
    row=wc.visual_score(a,b)
    # Do not publish point locations or inferred area/volume quantities.
    for key in ("candidate","reference"):
        for hidden in ("low","high","area_sqft","volume_cuft"):
            row[key].pop(hidden,None)
    row.pop("area_relative_delta",None)
    return row

def assert_strict_improvement(before, after):
    for key in ("candidate_to_ref_mm", "ref_to_candidate_mm", "worst_sample_mm"):
        require(after[key]<before[key], "candidate fails strict observed bidirectional improvement: "+key)

def semantic(before,after,targets,changed_tags):
    a,b=lab.snapshot(before),lab.snapshot(after)
    p,q=a["products"],b["products"]
    approved_guids={targets[t] for t in changed_tags}
    require(p.keys()==q.keys(), "product identities changed")
    require(all(p[g]["meta"]==q[g]["meta"] and p[g]["placement"]==q[g]["placement"] for g in p),
            "metadata or placement changed")
    changed={g for g in p if p[g]["repr"]!=q[g]["repr"]}
    require(changed==approved_guids,"wrong actual changed representation scope")
    for field_name in ("qs","allqs","context","relations","types"):
        require(a[field_name]==b[field_name],field_name+" changed")
    ps_delta={k for k in a["ps"].keys()|b["ps"].keys() if a["ps"].get(k)!=b["ps"].get(k)}
    require(all(g in changed and cls=="IfcPropertySet" and name=="RvtElementRecordGeometry"
                for g,cls,name in ps_delta), "nonapproved property set changed")
    allowed={"BodySource","ProfileResolved","SavedMeshRefusal","GeometryReviewRequired",
             "GeometryReviewPolicy","GeometryReviewNativeSourceOwners","GeometryReviewNativeCarrierCount"}
    for g in approved_guids:
        x=a["review"][g]; y=b["review"][g]
        require(all(x.get(k)==y.get(k) for k in x.keys()|y.keys() if k not in allowed),
                "nonapproved source property changed")
    return {"products":len(p),"exact_metadata_and_placements":len(p),
            "exact_off_scope_representations":len(p)-len(changed),
            "reviewed_representations":len(changed),"quantity_associations_exact":len(a["qs"]),
            "all_quantity_roots_types_relations_units_context_exact":True,
            "nonapproved_psets_and_properties_exact":True}

def run(a):
    wc.setup(a.repo)
    wc.MAX_TRIANGLES=50_000
    pin=PINS[a.model]
    require(digest(a.rvt)==pin["rvt"] and digest(a.reference)==pin["reference"], "source/reference pin mismatch")
    base=a.baseline/"model.ifc"
    prior=(a.prior_baseline or a.baseline)/"model.ifc"
    require(digest(prior)==pin["prior"],"exact prior M15-M17 baseline required for scope discovery")
    p=wc.ifc.open(str(prior)); targets,type_id=scope(p,pin); del p; gc.collect()
    changed=set(a.recovered_tag)
    require(len(changed)==len(a.recovered_tag) and changed<=targets.keys(), "invalid candidate scope")
    require(bool(a.candidate)==bool(changed),"candidate requires explicit exact recovered Tag subset")
    models=[("baseline",base),("reference",a.reference)]
    if a.candidate: models.append(("candidate",a.candidate/"model.ifc"))
    rows={t:{"tag":t,"guid":g} for t,g in sorted(targets.items())}
    frames, meshes, direct, vis, poses, ref_raw_points = {}, {}, {}, {}, {}, {}
    for name,path in models:
        model=wc.ifc.open(str(path)); fr=site_frame(model)
        # Keep all normalization provenance local or summarize, not raw origins.
        frames[name]={"length_unit_scale_to_metre":fr[1],
                      "explicit_project_aggregated_horizontal_site":True,"registration_fitted":False}
        if name=="baseline":
            actual,typ=scope(model,pin)
            require(actual==targets and typ==type_id,"A/B baseline not same exact scope")
        if name in ("baseline","candidate") and a.candidate:
            vis[name]=visual.visual_inventory(model)
        for tag,guid in targets.items():
            e=product(model,tag,guid)
            poses[name,tag]=product_frame(e,fr)
            if name=="reference":
                require(e.Name==f'{pin["family"]}:{pin["type"]}:{tag}',
                        "pinned native reference occurrence label mismatch")
                ref_raw_points[tag]=raw_reference_body_points(model,e,fr)
            if name=="candidate" and tag in changed:
                rep,face=candidate_marker(e)
                require(set(model.get_inverse(face))=={rep}
                        and set(model.get_inverse(rep))=={e.Representation}
                        and set(model.get_inverse(e.Representation))=={e},
                        "candidate geometry not private to selected owner")
                direct[tag]=direct_mesh(e,face,fr)
            t,classes,counts=mesh(model,e,fr)
            meshes[name,tag]=t
            rows[tag][name+"_body_leaf_classes"]=dict(classes)
            rows[tag][name+"_body_triangle_census"]=sorted(counts.values())
            if name=="baseline":
                require(len(t)==12 and classes=={"IfcExtrudedAreaSolid":1},
                        "pinned fallback is not 12-triangle rectangle solid")
        del model;gc.collect()
    for tag,row in rows.items():
        r=meshes["reference",tag]; b=meshes["baseline",tag]
        row["baseline"]=score(b,r)
        row["placement_and_bounds_diagnostic"]=placement_bounds_diagnostic(b,ref_raw_points[tag],poses["baseline",tag],poses["reference",tag])
        row["placement_and_bounds_diagnostic"]["reference_bounds_from_raw_used_vertices"]=True
        row["reference_position_topology"]=wc.exact_position_topology(r)
        if a.candidate:
            c=meshes["candidate",tag]
            if tag in changed:
                d=direct[tag]
                row["direct_serialized_ifc_score"]=score(d,r)
                row["kernel_score"]=score(c,r)
                assert_strict_improvement(row["baseline"],row["direct_source_serialized_score"])
                assert_strict_improvement(row["baseline"],row["kernel_score"])
                # Oriented direct mesh subset gate for tessellator only. The
                # native raw-source correspondence is independent of this.
                kmap=oriented_subset(c,d,wc.KERNEL_DIAGNOSTIC_CORNER_MM)
                require(kmap["left_unmatched"]==0,"unmatched/reoriented kernel triangles")
                row["kernel_direct_oriented_subset"]=kmap
                row["kernel_vs_direct_sampled_mm"]=score(c,d)["worst_sample_mm"]
                row["direct_position_topology"]=wc.exact_position_topology(d)
            else:
                require(np.array_equal(b,c),"unselected target meshing changed")
                row["negative_target_mesh_exact"]=True
    result={"scope":a.model,"matched_exact_public_occurrences":len(rows),"model_local_type_groups":1,
            "pinned_rvt_sha256":pin["rvt"],"pinned_reference_sha256":pin["reference"],
            "pinned_scope_baseline_sha256":pin["prior"],"actual_baseline_sha256":digest(base),
            "frames":frames,"candidate_compared":bool(a.candidate),
            "candidate_recovered_tags":sorted(changed),
            "baseline_max_sample_mm":max(row["baseline"]["worst_sample_mm"] for row in rows.values()),
            "rows":list(rows.values()),"fitted_registration":False,
            "native_surface_source_admission_certified_by_this_audit":False,
            "continuous_whole_surface_bound_certified":False,"closed_solid_certified":False,
            "quantities_generated":False}
    if a.candidate:
        candidate=a.candidate/"model.ifc"
        result["actual_candidate_sha256"]=digest(candidate)
        result["semantic_gate"]=semantic(base,candidate,targets,changed)
        result["visual_graph_counts"]=visual.compare_visual(vis["baseline"],vis["candidate"])
        for name in ("takeoff.json","colors.json"):
            require(digest(a.baseline/name)==digest(a.candidate/name),"sidecar changed: "+name)
        result["takeoff_and_color_sidecars_byte_identical"]=True
        result["max_recovered_kernel_sample_mm"]=max(rows[t]["kernel_score"]["worst_sample_mm"] for t in changed)
        result["max_recovered_direct_sample_mm"]=max(rows[t]["direct_source_serialized_score"]["worst_sample_mm"] for t in changed)
        result["max_same_recovered_baseline_sample_mm"]=max(rows[t]["baseline"]["worst_sample_mm"] for t in changed)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent)
    p.add_argument("--model",choices=PINS,required=True)
    for k in ("rvt","reference","baseline"): p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--prior-baseline",type=Path)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--recovered-tag",type=int,action="append",default=[])
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.output: require(not a.output.exists(),"refusing output overwrite")
    data=json.dumps(run(a),sort_keys=True,indent=2,allow_nan=False)+"\n"
    if a.output:
        with a.output.open("x") as f:f.write(data)
    else:print(data,end="")
if __name__=="__main__": main()

