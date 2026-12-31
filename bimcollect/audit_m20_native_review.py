#!/usr/bin/env python3
"""Audit actual native-selected M20 IFC against an independent extraction.

The native source probe invokes the converter's selected native extraction
without the IFC writer. This auditor verifies its complete current source
root/owner/face census against a separate raw pointer/matrix witness, compares
its retained source geometry to the prior decoder arrays WITHOUT replacing
any candidate geometry, then compares every native reference leaf and the
actual serialized IFC and semantic graph. No reference fitting/copying,
closed-solid or standard quantity claim.
"""
import argparse
from collections import Counter,defaultdict
import gc
import json
import tempfile
from pathlib import Path
import numpy as np

import audit_m19_complete_body as gate
from audit_m19_complete_body import require
from audit_m18_hermite_reference import PINS, digest

REVIEW="research_review_native_hermite_surface"
POLICY="M20 selected native sanitary surface review only; not proven closed; no new quantities"
BASELINE_NO_RECOVER={
    "office":"2344baffc1d0df1e9f11b8466f622859176cd0db0a41eb003f2ff5393b3ddf0c",
    "housing":"b4444f1d5f3fd04d565a25d10daf4f8ad4dbf4c3f06a87708468df4bc350fa96",
}

def normalize_scene(rows,h,selections,carriers):
    """Use only actually emitted native source primitives; map by exact face tag.

    World positions come from the no-writer native extraction. The transform
    annotation is the independent source scope witness (not a fitted pose or
    candidate-supplied matrix). Reference placement is verified separately by
    the actual IFC leaf score. Blank/duplicate/foreign faces are refused.
    """
    rows=iter(rows)
    hdr=next(rows)
    require(hdr=={"kind":"header","algorithm":"M20-native-selected-review",
                "model_sha256":h["file_sha"],"roots":sorted(selections),
                "saved":2024,"layout":2024,"detail":3,
                "coordinate_frame":"world_feet"},"wrong native source probe header")
    out=[{"kind":"header","model_sha256":h["file_sha"],"detail":3,
          "roots":sorted(selections),"coordinate_frame":"world_feet"}]
    seen=set();footer=False
    for e in rows:
        require(not footer,"native probe data after footer")
        if e["kind"]=="footer":
            require(e=={"kind":"footer","roots":sorted(selections)},"native probe footer root mismatch")
            footer=True;continue
        require(e["kind"]=="source_element","unexpected native source record")
        root=e["root"]
        require(root in selections and root not in seen and
                e["root_sha"]==selections[root]["root_sha"],"wrong/duplicate native source root digest")
        seen.add(root)
        d=carriers[root];gm=e["meshes"]
        require(e.get("status")=="decoded_saved_graphics", "native source root is not completely decoded")
        require(not gm["diagnostics"] and gm["unbounded_faces"]==0
                and gm.get("empty_trim_faces",0)==0,"incomplete native source geometry")
        expect_owners={k[0]:r["owner_sha"] for k,r in d.items() if k[0]!=root}
        actual_owners={r["owner"]:r["sha"] for r in e["owners"]}
        require(len(actual_owners)==len(e["owners"]) and actual_owners==expect_owners,
                "native source referenced owner hash mismatch")
        require(gm.get("m20_review_sink_surface") is True and gm.get("m12_review_faceted_surface") is True
                and gm.get("m12_review_faceted_carriers",0)==len(d),
                "native review carrier count mismatch")
        out.append({"kind":"selection","root":root,"root_sha":e["root_sha"],
                    "selected_carriers":len(d),"unbounded":gm["unbounded_faces"],
                    "diagnostics":gm["diagnostics"],"traversal_diagnostics":[]})
        faces={}
        for k,c in d.items():
            out.append(c)
            for f in c["faces"]:
                fk=(*k,f["tag"])
                require(fk not in faces,"duplicate raw face tag therefore ambiguous source match")
                faces[fk]=f["face_index"]
        got=set()
        for p in gm["primitives"]:
            owner=p.get("source_owner_id")
            if owner is None:owner=root
            carrier=p["object_index"];tag=p["face_tag"];fk=(owner,carrier,tag)
            require(fk in faces and fk not in got,"native face omitted, duplicated or foreign")
            require(not p.get("hidden",False) and not p.get("filtered",False)
                    and not p.get("regions"),"unexpected native mesh split/nonvisible primitive")
            got.add(fk)
            row={"kind":"primitive","root":root,"owner":owner,"carrier":carrier,
                 "face_index":faces[fk],"tag":tag,"vertices":p["vertices"],"triangles":p["triangles"],
                 "transform":d[(owner,carrier)]["transform"]}
            # Also require exact vertex/normal cardinality and finite values.
            # Normals may be per vertex, but are not written into the IFC Body.
            normals=np.asarray(p["normals"],float)
            require(normals.shape==np.asarray(p["vertices"],float).shape and np.isfinite(normals).all(),
                    "incomplete native primitive normal census")
            gate.checked_mesh(row,d[(owner,carrier)],"world_feet")
            out.append(row)
        require(got==set(faces),"missing source primitive(s) despite complete root status")
    require(footer and seen==set(selections),"native source root extraction incomplete")
    return out

def exact_retained(rows,controls,h,selections,carriers):
    """Prove actual native 148/149 arrays equal independent previous source.

    M19 merged old source arrays into its standalone repair preview; M20 must
    prove equality of its ACTUAL arrays, never repair the evidence by replacing
    them here. The prior source control path also checks original carrier
    matrices, owner digests and face census.
    """
    rows=list(rows)
    require(rows[0]["coordinate_frame"]=="world_feet","not native emitted world coordinates")
    # Use M19's strict prior-control ownership validation only (its merge
    # helper insists on local repair header). Ignore its merged output.
    _,retained=gate.merge_complete_source_controls(
        [{**rows[0],"coordinate_frame":"local_feet"},*rows[1:]],controls,h,selections,carriers)
    keys={(r["root"],r["owner"],r["carrier"],r["face_index"],r["tag"]):r
          for r in rows if r["kind"]=="primitive" and r["carrier"] in (148,149)}
    require(keys.keys()==retained.keys(),"exact retained source face census mismatch")
    for k,r in keys.items():
        p=retained[k]
        require(np.array_equal(np.asarray(r["vertices"],float),np.asarray(p["vertices"],float))
                and np.array_equal(np.asarray(r["triangles"]),np.asarray(p["triangles"])),
                "actual retained native source arrays differ from prior decoder")
    return retained

def candidate_body(model,e,frame,tag_by_guid,witness,source_groups=None):
    """Only direct/open tessellation or exact same-owner selected nested map.

    Resolve the map graph and every inverse user independently of kernel mesh.
    A map cannot hide a changed foreign element, type-owned representation,
    nonrigid transform, unsupported leaf or a Closed=True claim. Multiple
    Tessellation items are admitted only with independently matched, complete
    native carrier groups and an oriented per-leaf bijection, not merely a
    relaxed aggregate triangle count.
    """
    ref=gate.ref
    site_id,unit,frame_transform=frame
    ref.require_site_ancestry(e,site_id)
    require(e.GlobalId in tag_by_guid and e.is_a()=="IfcSanitaryTerminal"
            and not getattr(e,"IsDecomposedBy",()) and not getattr(e,"IsNestedBy",()),
            "invalid actual selected Body product")
    pd=e.Representation
    require(pd is not None and set(model.get_inverse(pd))=={e},"shared/missing selected product representation")
    bodies=[r for r in pd.Representations if r.RepresentationIdentifier=="Body"]
    require(len(bodies)==1,"ambiguous actual selected Body")
    body=bodies[0]
    require(set(model.get_inverse(body))=={pd},"shared selected outer Body")
    tag=tag_by_guid[e.GlobalId]
    owner=lambda t:{k:v for k,v in witness[str(t)]["owners"].items() if int(k)!=t}
    owner_hashes=owner(tag)
    require(owner_hashes,"missing selected native symbol owner provenance")
    visited=set()
    def selected_users(rep,active):
        rid=rep.id()
        require(rid not in active and len(active)<8,"cyclic/deep inverse representation graph")
        active=active|{rid}
        inv=set(model.get_inverse(rep))
        require(len(inv)==1,"ambiguous inverse representation owner")
        parent=next(iter(inv))
        if parent.is_a()=="IfcProductDefinitionShape":
            products=set(model.get_inverse(parent))
            require(len(products)==1,"shared mapped product definition")
            p=next(iter(products))
            require(p.is_a()=="IfcSanitaryTerminal" and p.GlobalId in tag_by_guid
                    and p.Representation==parent and rep in parent.Representations
                    and rep.RepresentationIdentifier=="Body","foreign actual mapped Body user")
            return {tag_by_guid[p.GlobalId]}
        require(parent.is_a()=="IfcRepresentationMap" and parent.MappedRepresentation==rep,
                "type or unrelated representation owns candidate map")
        users=set(model.get_inverse(parent))
        require(users and all(x.is_a()=="IfcMappedItem" and x.MappingSource==parent for x in users),
                "candidate map has foreign inverse user")
        out=set()
        for item in users:
            inverse=set(model.get_inverse(item))
            require(len(inverse)==1,"ambiguous inverse mapped item")
            outer=next(iter(inverse))
            require(outer.is_a()=="IfcShapeRepresentation" and item in outer.Items
                    and outer.RepresentationIdentifier=="Body"
                    and outer.RepresentationType=="MappedRepresentation","non-Body inverse mapped item")
            out.update(selected_users(outer,active))
        require(out and all(owner(t)==owner_hashes for t in out),
                "candidate map shared across distinct current native symbol owners")
        return out
    matrices=[]
    tris=[]
    mapped_users=set()
    root=gate.rigid(ref.wc.placement.get_local_placement(e.ObjectPlacement))
    def walk(rep,m,active):
        rid=rep.id();require(rid not in active and len(active)<8,"cyclic/deep candidate Body map")
        require(rep.is_a()=="IfcShapeRepresentation" and rep.RepresentationIdentifier=="Body"
                and rep.ContextOfItems==body.ContextOfItems and bool(rep.Items),
                "unexpected candidate Body leaf/representation context")
        active=active|{rid}
        if rep.RepresentationType=="MappedRepresentation":
            require(len(rep.Items)==1 and rep.Items[0].is_a()=="IfcMappedItem",
                    "actual mapped representation must contain exactly one mapped item")
            item=rep.Items[0]
            require(set(model.get_inverse(item))=={rep},"shared/styled candidate mapped item")
            native_map=item.MappingSource
            require(native_map.is_a()=="IfcRepresentationMap","unsupported native map source")
            inner=native_map.MappedRepresentation
            require(set(model.get_inverse(inner))=={native_map},"shared candidate inner representation")
            users=selected_users(inner,set())
            require(tag in users,"actual selected mapped occurrence missing from inverse census")
            mapped_users.update(users)
            # The IFC's declared exact transform; never fit to reference geometry.
            mm=gate.rigid(ref.wc.placement.get_mappeditem_transformation(item))
            matrices.append(mm)
            walk(inner,gate.rigid(m@mm),active)
            return
        require(rep.RepresentationType=="Tessellation","unexpected candidate leaf representation")
        if len(rep.Items)>1:
            require(source_groups is not None
                    and len(rep.Items)==len(source_groups)==witness[str(tag)]["carrier_count"]-1
                    and len(rep.Items) in (3,4),"unwitnessed native carrier partition")
        for item in rep.Items:
            require(set(model.get_inverse(item))=={rep},"shared/styled candidate Body item")
            require(item.is_a()=="IfcTriangulatedFaceSet"
                    and item.Closed is not True and not item.Normals and not item.PnIndex,
                    "not an actual open candidate triangle set")
            require(item.id() not in visited,"repeated candidate leaf")
            visited.add(item.id())
            v=np.asarray(item.Coordinates.CoordList,dtype=float);t=np.asarray(item.CoordIndex)
            require(v.ndim==2 and v.shape[1:]==(3,) and len(v)>0 and np.isfinite(v).all()
                    and t.ndim==2 and t.shape[1:]==(3,) and t.dtype.kind in "iu"
                    and len(t)>0 and t.min()>=1 and t.max()<=len(v),"bad actual serialized source triangle arrays")
            world=(v[t-1]@m[:3,:3].T+m[:3,3])*unit
            if np.linalg.det(m[:3,:3])<0:world=world[:,[0,2,1]]
            tris.append(ref.wc.checked_triangles(frame_transform(world.reshape(-1,3)).reshape(-1,3,3)))
    walk(body,root,set())
    body_again,leaves=ref.wc.body_leaf_items(e)
    require(body_again==body and set(leaves)==visited and len(tris)==len(leaves),
            "actual Body leaf scope mismatch")
    checked_partitions=[]
    if len(tris)>1:
        # Match complete physical leaves to unique independent native carrier
        # triangle sets, including orientation/placement. The reference files
        # are never used to create the partition or alter its coordinates.
        require(source_groups is not None and len(source_groups)==len(tris),
                "missing native carrier partition evidence")
        remaining=dict(source_groups)
        for tri in tris:
            matched=[]
            for carrier,source in remaining.items():
                if len(tri)!=len(source):continue
                q=ref.oriented_subset(tri,source,ref.wc.WRITER_CORNER_MM)
                if q["left_unmatched"]==q["right_unmatched"]==0:
                    matched.append((carrier,q))
            require(len(matched)==1,"unmatched or ambiguous actual native carrier leaf")
            carrier,q=matched[0];del remaining[carrier]
            checked_partitions.append({"native_owner":carrier[0],"native_carrier":carrier[1],
                                       "triangle_bijection":q})
        require(not remaining,"omitted native carrier leaf")
    result=np.concatenate(tris)
    require(len(result)>12,"only a replacement box or empty Body")
    fact={"mapped":bool(matrices),"mapping_depth":len(matrices),
          "same_native_symbol_selected_users":len(mapped_users) if matrices else 1,
          "all_mapping_transforms_rigid":True,"all_leaf_closed_flags_not_true":True,
          "serialized_triangles":len(result),"body_leaf_count":len(tris),
          "native_carrier_partitions":checked_partitions}
    return result,fact

def kernel_native_diagnostic(k,d):
    """Exact serialized-position triples have a meaningful winding comparison.

    A tolerance-nearest triangle matcher can give additional unoriented matches
    merely because a kernel has retriangulated the same small neighborhood.
    First require the actual kernel vertices to be source positions (allow only
    bounded numeric transform roundoff). Then match identical position triples
    exactly and independently classify reverse winding on those triples. Do
    not claim winding equivalence for different, retriangulated triples.
    """
    ref=gate.ref
    points={}
    dv=np.empty((len(d),3),dtype=np.int64)
    for i,t in enumerate(d):
        for j,v in enumerate(t):
            q=tuple(v)
            if q not in points:points[q]=len(points)
            dv[i,j]=points[q]
    kv=np.empty((len(k),3),dtype=np.int64)
    missing={}
    for i,t in enumerate(k):
        for j,v in enumerate(t):
            q=tuple(v)
            if q in points:kv[i,j]=points[q]
            else:
                missing.setdefault(q,[]).append((i,j))
    coords=np.array(list(points))
    vertex_distance=0.
    if missing:
        from scipy.spatial import cKDTree
        query=np.array(list(missing))
        dist,ii=cKDTree(coords).query(query,k=2)
        vertex_distance=float(dist[:,0].max()*304.8)
        require(vertex_distance<=.000001 and np.all(dist[:,1]>dist[:,0]),
                "kernel vertex not an exact or uniquely rounded serialized position")
        for v,ix in zip(missing,ii[:,0]):
            for i,j in missing[v]:kv[i,j]=ix
    def cyclic(t):
        q=tuple(map(int,t));return min(q,q[1:]+q[:1],q[2:]+q[:2])
    dc=Counter(cyclic(t) for t in dv);kc=Counter(cyclic(t) for t in kv)
    common=dc&kc;exact_oriented=sum(common.values())
    ud=dc-common;uk=kc-common
    reverse_count=0;meaningful=0;max_area=0.;max_edge=0.;max_altitude=0.
    for t,n in uk.items():
        reverse=cyclic((t[0],t[2],t[1]))
        if reverse==t:continue
        count=min(n,ud.get(reverse,0))
        if not count:continue
        p=coords[list(t)]*304.8
        area=float(np.linalg.norm(np.cross(p[1]-p[0],p[2]-p[0]))/2)
        edge=float(max(np.linalg.norm(p[1]-p[0]),np.linalg.norm(p[2]-p[0]),np.linalg.norm(p[2]-p[1])))
        altitude=2*area/max(edge,1e-30)
        reverse_count+=count
        if altitude>ref.wc.WRITER_CORNER_MM:meaningful+=count
        max_area=max(max_area,area);max_edge=max(max_edge,edge);max_altitude=max(max_altitude,altitude)
    score=ref.score(k,d)
    result={"kernel_triangles":len(k),"serialized_triangles":len(d),
        "exact_same_position_triple_oriented_matches":exact_oriented,
        "exact_same_position_triple_reversed_matches":reverse_count,
        "meaningful_exact_reversed_triples":meaningful,
        "max_exact_reversed_area_mm2":max_area,"max_exact_reversed_edge_mm":max_edge,
        "max_exact_reversed_altitude_mm":max_altitude,
        "exact_reversed_altitude_bound_mm":ref.wc.WRITER_CORNER_MM,
        "different_kernel_position_triples":len(k)-exact_oriented-reverse_count,
        "kernel_vertex_count":len(set(map(tuple,k.reshape(-1,3)))),
        "serialized_vertex_count":len(points),
        "max_kernel_to_serialized_vertex_distance_mm":vertex_distance,
        "exact_kernel_vertex_subset":not missing,"kernel_direct_sampled_surface_score":score,
        "kernel_sample_threshold_mm":.05,"no_winding_claim_for_retriangulated_triples":True}
    result["passed"]=bool(meaningful==0 and score["worst_sample_mm"]<=.05
                          and score["world_bounds_max_delta_mm"]<=ref.wc.WRITER_CORNER_MM)
    return result

def verify_candidate_native(a,meshes,witness,tags,metrics):
    ref=gate.ref;sem=gate.sem
    roots=set(meshes)
    require(all(metrics[t]["accepted_for_visual_review_only"] for t in roots),
            "native source mesh failed independent native leaf score")
    tagged={tags[t]:t for t in roots}
    cm=ref.wc.ifc.open(str(a.candidate/"model.ifc"));cf=ref.site_frame(cm);written=[]
    mappings=[]
    for t,groups in meshes.items():
        p=ref.product(cm,t,tags[t])
        d,fact=candidate_body(cm,p,cf,tagged,witness,groups)
        src=np.concatenate(list(groups.values()))
        correspond=ref.oriented_subset(d,src,ref.wc.WRITER_CORNER_MM)
        require(correspond["left_unmatched"]==correspond["right_unmatched"]==0,
                f"actual mapped/direct serialization differs from source at selected tag {t}")
        k,_,_=ref.mesh(cm,p,cf)
        kmap=kernel_native_diagnostic(k,d)
        written.append({"writer_oriented_bijection":correspond,
                        "kernel_direct_diagnostic":kmap,"mapped_body_witness":fact})
        mappings.append(fact)
    del cm;gc.collect()
    old_inspect=sem.inspect_body;old_review=sem.REVIEW;old_policy=sem.POLICY
    def mapped_aware_inspect(model,scope_tags,before):
        if before:return old_inspect(model,scope_tags,before)
        require(scope_tags=={t:tags[t] for t in roots},"unexpected semantic candidate Body scope")
        frame=ref.site_frame(model)
        counts={}
        for t,guid in scope_tags.items():
            _,f=candidate_body(model,ref.product(model,t,guid),frame,tagged,witness,meshes[t])
            counts[t]=f["serialized_triangles"]
        return counts
    # Reuse the fully exact graph/quantity/diagnostics/metadata gate. Only its
    # former direct/unshared reviewed Body structural inspector is refined to
    # permit this independently verified exact-source native map reuse.
    sem.REVIEW=a.review_marker;sem.POLICY=a.review_policy
    sem.inspect_body=mapped_aware_inspect
    try:
        with tempfile.TemporaryDirectory() as tmp:
            nd=Path(tmp)/"native-witness.json";nd.write_text(json.dumps(witness))
            result={"semantic_gate":sem.audit(a.model,a.rvt,a.reference,a.baseline,a.candidate,roots,nd)}
    finally:
        sem.inspect_body=old_inspect;sem.REVIEW=old_review;sem.POLICY=old_policy
    result.update(writer_gate=written,ifc_candidate_compared=True,
                  all_kernel_exact_winding_and_surface_checks_pass=all(r["kernel_direct_diagnostic"]["passed"] for r in written),
                  actual_mapped_occurrences=sum(r["mapped"] for r in mappings),
                  actual_direct_occurrences=sum(not r["mapped"] for r in mappings),
                  all_actual_map_users_same_native_symbol_selected_scope=True)
    return result

def run(a):
    ref=gate.ref
    pin=PINS[a.model]
    ref.wc.setup(a.repo);ref.wc.MAX_TRIANGLES=gate.MAX_TRIANGLES
    if a.bvh:gate.enable_bvh(a.bvh)
    require(digest(a.rvt)==pin["rvt"] and digest(a.reference)==pin["reference"]
            and digest(a.prior_baseline/"model.ifc")==pin["prior"]
            and digest(a.baseline/"model.ifc")==BASELINE_NO_RECOVER[a.model],
            "wrong pinned public source/reference/prior/no-recover baseline")
    prior=ref.wc.ifc.open(str(a.prior_baseline/"model.ifc"));tags,_=ref.scope(prior,pin)
    del prior;gc.collect()
    h,s,c=gate.scope_rows(gate.read(a.scope),pin)
    rows=normalize_scene(gate.read(a.source),h,s,c)
    retained=exact_retained(rows,gate.read(a.native_control),h,s,c)
    meshes,witness=gate.source_rows(rows,h,s,c)
    require(set(meshes)==pin["targets"],"missing full native selected mesh scope")
    chord=gate.validate_ruled_chord_proof(json.loads(a.ruled_chord_proof.read_text()))
    b=ref.wc.ifc.open(str(a.baseline/"model.ifc"));require(ref.scope(b,pin)[0]==tags,"baseline target drift")
    frame=ref.site_frame(b)
    boxes={t:ref.mesh(b,ref.product(b,t,tags[t]),frame)[0] for t in meshes}
    require(all(len(v)==12 for v in boxes.values()),"not original twelve triangle record boxes")
    del b;gc.collect()
    reference=ref.wc.ifc.open(str(a.reference));rf=ref.site_frame(reference)
    metrics={}
    for root,groups in meshes.items():
        p=ref.product(reference,root,tags[root])
        require(p.Name==f'{pin["family"]}:{pin["type"]}:{root}',"reference root identity mismatch")
        leaves=gate.native_parts(reference,p,rf)
        result=gate.scored(groups,leaves,boxes[root])
        result["calibrated_complete_group_scores"]=gate.calibrated_groups(
            groups,leaves,retained,root,ruled_chord=True)
        result["accepted_for_visual_review_only"]=result["strict_improvement"] and all(
            x["passed"] for x in result["calibrated_complete_group_scores"])
        metrics[root]=result
    del reference;gc.collect()
    report={"scope":a.model,"source_owner_face_census_complete":True,
        "native_probe_output_sha256":digest(a.source),"independent_scope_witness_sha256":digest(a.scope),
        "prior_native_control_witness_sha256":digest(a.native_control),
        "native_probe_binary_sha256":digest(a.probe_binary) if a.probe_binary else None,
        "candidate_cli_binary_sha256":digest(a.candidate_binary) if a.candidate_binary else None,
        "native_reference_body_leaf_complete":True,"visible_source_roots":len(meshes),
        "exact_retained_source_faces":len(retained),
        "source_mesh_triangle_count":sum(len(p) for g in meshes.values() for p in g.values()),
        "accepted_for_visual_review_only":sum(r["accepted_for_visual_review_only"] for r in metrics.values()),
        "sampled_reference_max_mm":max(r["source"]["worst_sample_mm"] for r in metrics.values()),
        "specific_ruled_chord_calibration_proof":chord,"rows":list(metrics.values()),
        "fitted_registration":False,"closed_solid_certified":False,"native_analytic_accuracy_certified":False,
        "continuous_reference_error_bound_certified":False,"quantity_changes":False,
        "distance_method":"validated_m13_bvh" if a.bvh else "upstream_exact_pruned",
        "ifc_candidate_compared":False}
    # Record source-only audit even if native IFC fails later; never use this
    # source-only report as a success artifact.
    if a.source_report:a.source_report.write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n")
    require(report["accepted_for_visual_review_only"]==len(meshes),"native source review criterion failed; source report retained locally")
    if a.candidate:
        report.update(verify_candidate_native(a,meshes,witness,tags,metrics))
        require(report["semantic_gate"]["total_candidate_serialized_triangles"]==report["source_mesh_triangle_count"],
                "actual serialized source triangle count mismatch")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--model",choices=PINS,required=True)
    for k in ("rvt","reference","prior-baseline","baseline","scope","source","native-control","ruled-chord-proof"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--candidate-binary",type=Path)
    p.add_argument("--probe-binary",type=Path)
    p.add_argument("--source-report",type=Path)
    p.add_argument("--bvh",type=Path)
    p.add_argument("--review-marker",default=REVIEW)
    p.add_argument("--review-policy",default=POLICY)
    result=run(p.parse_args())
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
    require(not result["ifc_candidate_compared"] or result["all_kernel_exact_winding_and_surface_checks_pass"],
            "actual kernel exact winding or surface check failed")
if __name__=="__main__":main()
