#!/usr/bin/env python3
"""M23 actual source/IFC/kernel/semantic A/B gate, no vendor quantity promotion.
Requires independently generated native GUID alias report for the candidate.
Run with PYTHONPATH=m22-base/bimcollect. No output is a production claim.
"""
import argparse,json,collections,copy
from pathlib import Path
import numpy as np
import audit_m19_complete_body as gate
from audit_m19_complete_body import require
from audit_m20_native_review import kernel_native_diagnostic
from audit_m12_faceted_lab import snapshot,wrapped,sha
import audit_m18_hermite_semantics as sem
from audit_m17_mixed_semantics import visual_inventory,compare_visual
SOURCE="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba"
BOX="partition_element_record_bbox"
REFUSAL="partial: triangulated area mismatch: #.#################### vs #.####################"
REVIEW="research_review_native_valve_annular_surface"
POLICY="M23 selected native HVAC valve surface review only; not proven closed; no new quantities"
def port_only_nested(e,require_two=False):
    # MEP products legitimately nest geometry-free distribution ports. They
    # are not nested geometry or an assembled Body. Refuse every other child.
    require(not getattr(e,"IsDecomposedBy",()),"assembled product geometry")
    rels=list(getattr(e,"IsNestedBy",()) or ())
    if not rels and not require_two:return True
    require(len(rels)==1 and rels[0].is_a()=="IfcRelNests" and rels[0].RelatingObject==e,"unexpected nested ownership")
    children=tuple(rels[0].RelatedObjects)
    require(len(children)==2 and len(set(children))==2 and all(c.is_a()=="IfcDistributionPort" and c.Representation is None and not c.IsNestedBy and not c.IsDecomposedBy for c in children),"nested child is not one of exact two geometry-free ports")
    return True

def port_aware_body_leaves(e):
    port_only_nested(e)
    reps=[r for r in (e.Representation.Representations if e.Representation else ()) if r.RepresentationIdentifier=="Body"]
    require(len(reps)==1,"exact one Body required")
    leaves=[]
    def walk(item,chain):
        require(item.id() not in chain and len(chain)<8,"cyclic/deep Body map")
        if item.is_a("IfcMappedItem"):
            for inner in item.MappingSource.MappedRepresentation.Items:walk(inner,(*chain,item.id()))
        else:leaves.append(item.id())
    for i in reps[0].Items:walk(i,())
    require(leaves and len(set(leaves))==len(leaves),"ambiguous/repeated Body leaf")
    return reps[0],leaves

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
    require(e.GlobalId in tag_by_guid and e.is_a()=="IfcValve"
            and port_only_nested(e,True),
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
            require(p.is_a()=="IfcValve" and p.GlobalId in tag_by_guid and port_only_nested(p,True)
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
                    and len(rep.Items)==8,"unwitnessed native carrier partition")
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

def positive_diagnostics(before, after, recovered):
    """Independently reconstruct permitted exact diagnostic delta.

    Derive prior target selected-frame provenance from each baseline decision,
    never by dropping all keys that differ. All other fields remain in the
    full JSON equality test. Non-target removal, count drift, arbitrary source
    offset, changed ordering, new reasons or partial refusals all fail.
    """
    x=copy.deepcopy(before)
    y=after
    n=len(recovered)
    require(n>0,"positive diagnostic gate needs actual recovery")
    d=x["export_decisions"]
    names={"body_is_record_box":BOX,"saved_mesh_not_used":REFUSAL}
    found={}
    retained=[]
    for row in d["entries"]:
        rid, reason=row.get("element_id"),row.get("reason")
        if rid in recovered and reason in names:
            require(set(row)=={"stage","reason","element_id","class","stream","offset","detail"} and
                    row["class"]=="IFCVALVE" and row["stage"]=="body_left_as_box" and
                    row["detail"]==names[reason] and str(row["stream"]).startswith("Partitions/") and
                    type(row["offset"]) is int and row["offset"]>=0 and
                    (rid,reason) not in found, "unexpected or duplicate target decision")
            found[rid,reason]=(row["stream"],row["offset"])
        else:
            retained.append(row)
    require(set(found)=={(t,r) for t in recovered for r in names},"missing exact target decisions")
    for tag in recovered:
        require(found[tag,"body_is_record_box"]==found[tag,"saved_mesh_not_used"],
                "target decision provenance conflict")
    d["entries"]=retained
    for reason in names:
        s=d["reasons"][reason]
        require(s.get("stage")=="body_left_as_box" and s["total"]==s["recorded"] and
                s["dropped"]==0 and s["total"]>=n,"unexpected decision summary")
        s["total"]-=n;s["recorded"]-=n
        if s["total"]==0:
            del d["reasons"][reason]
    p=x["decoded"]["element_provenance"]
    for tag in recovered:
        row=p["elements"][str(tag)]
        stream,offset=found[tag,"body_is_record_box"]
        expected=[{"reader":"selected_frame","rule":"selected","copies":1,"stream":stream,"offset":offset}]
        require(row.get("value_sources")==expected,"unexpected target selected-frame provenance")
        del row["value_sources"]
    s=p["value_source_counts"]["selected_frame"]
    require(s["elements"]>=n and s["differ_from_frame"]==0,"unexpected baseline selected-frame count")
    s["elements"]-=n
    if s["elements"]==0:
        del p["value_source_counts"]["selected_frame"]
    e=x["exported"]
    old=e["bounding_box_bodies"]
    require(old>=n and e["body_sources"].get(BOX,0)>=n and REVIEW not in e["body_sources"],
            "unexpected baseline box census")
    e["bounding_box_bodies"]-=n
    e["body_sources"][BOX]-=n
    if e["body_sources"][BOX]==0:del e["body_sources"][BOX]
    e["body_sources"][REVIEW]=n
    refusals=e["saved_mesh_refusals"]
    require(refusals.get(REFUSAL,0)>=n,"unexpected baseline annular refusal count")
    refusals[REFUSAL]-=n
    if refusals[REFUSAL]==0:del refusals[REFUSAL]
    require(x==y,"diagnostic drift outside exact reconstructed review delta")
    return {"exact_diagnostic_delta_only":True,"box_bodies_before":old,
            "box_bodies_after":old-n,"selected_frame_source_entries_removed":n,
            "target_body_decisions_removed":2*n}


def by_guid(m,g):
    e=m.by_guid(g)
    require(e is not None and e.is_a()=="IfcValve","owner alias class mismatch")
    return e

def main():
    p=argparse.ArgumentParser()
    for k in ("repo","rvt","pins","ordinary","source","alias","baseline","candidate","reference","output"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--bvh",type=Path)
    a=p.parse_args();ref=gate.ref
    ref.wc.setup(a.repo);ref.wc.MAX_TRIANGLES=gate.MAX_TRIANGLES
    ref.wc.body_leaf_items=port_aware_body_leaves
    if a.bvh:gate.enable_bvh(a.bvh)
    require(sha(a.rvt)==SOURCE and sha(a.reference)=="25f3f21240fbe3c4ed7b2cc90d5072fd81d0535f1bbed911ca653d7d92d88c46","wrong official pinned source/reference")
    pins=json.loads(a.pins.read_text())
    require(pins["source_sha256"]==SOURCE,"wrong pins")
    roots={r["root_public_native_id"]:r for r in pins["roots"] if r["qualified_source_review_candidate"]}
    require(len(roots)==71,"wrong exact cohort")
    ordinary={r["root"]:r for r in gate.read(a.ordinary) if r.get("kind")=="ordinary"}
    require(set(ordinary)==set(roots),"ordinary source scope mismatch")
    src=list(gate.read(a.source));require(src[0]=={"kind":"header","source_sha":SOURCE,"roots":sorted(roots),"coordinates":"world_feet"} and src[-1]=={"kind":"footer","roots":sorted(roots)},"source header/footer mismatch")
    owners={};groups={};witness={}
    for r in src[1:-1]:
        t=r["root"];require(r["kind"]=="source_element" and t in roots and t not in groups and r["root_sha"]==roots[t]["root_graph_body_sha256"],"unexpected native source root")
        gm=r["meshes"];owner=ordinary[t]["owner"];o=r["owners"]
        require(set(o)=={str(owner)} and owner==roots[t]["target"]["native_owner_id"] and o[str(owner)]["body_sha256"]==roots[t]["target"]["native_owner_body_sha256"],"native owner provenance missing")
        require(not gm["diagnostics"] and gm["unbounded_faces"]==0 and gm["empty_trim_faces"]==0 and gm.get("m23_review_valve_surface") is True and gm["m12_review_faceted_carriers"]==9 and len(gm["primitives"])==42,"native source completeness differs")
        changed=[tuple(x) for x in r["primitive_sha256"] if x[0]!=93]
        prior=[tuple(x) for x in ordinary[t]["primitive_sha256"]]
        require(changed==prior and len(prior)==36,"retained primitive arrays changed")
        buckets=collections.defaultdict(list);seen=set()
        for q in gm["primitives"]:
            c=q["object_index"];tag=q["face_tag"]
            require((c,tag) not in seen and q["source_owner_id"]==owner and not q.get("regions") and not q.get("hidden") and not q.get("filtered"),"source primitive scope differs")
            seen.add((c,tag));v=np.asarray(q["vertices"],float);i=np.asarray(q["triangles"])
            require(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all() and i.ndim==2 and i.shape[1]==3 and i.min()>=0 and i.max()<len(v),"source array invalid")
            buckets[(owner,c)].append(ref.wc.checked_triangles(v[i]))
        groups[t]={c:np.concatenate(v) for c,v in buckets.items()}
        require({c for _,c in buckets}==set(range(89,97)) and len(groups[t][owner,93])==384,"native carrier completeness differs")
        owners[t]=owner;witness[str(t)]={"owners":{str(t):r["root_sha"],str(owner):o[str(owner)]["body_sha256"]},"carrier_count":9}
    require(set(groups)==set(roots) and sum(len(a) for g in groups.values() for a in g.values())==106124,"missing source roots or exact source triangle census")
    alias=json.loads(a.alias.read_text());require(alias["summary"]["source_sha256"]==SOURCE and alias["summary"]["candidate_ifc_sha256"]==sha(a.candidate/"model.ifc") and alias["summary"]["colors_sha256"]==sha(a.candidate/"colors.json"),"identity alias not bound to actual candidate bytes");rows=[r for r in alias["elements"] if r["element_id"] in roots]
    require(len(rows)==71 and len({r["element_id"] for r in rows})==71 and all(r["candidate_identity_proof"]=="verified_document_seeded_writer_fallback" and r["ifc_class"]=="IfcValve" for r in rows),"independent native identity alias incomplete")
    tags={r["element_id"]:r["ifc_global_id"] for r in rows};vendor={r["element_id"]:r["preferred_source_alias"] for r in rows}
    require(len(set(tags.values()))==len(set(vendor.values()))==71,"nonunique identity alias")
    # A/B exact metadata, placement, quantity, relationships, visual/material, and non-target body.
    x=snapshot(a.baseline/"model.ifc");y=snapshot(a.candidate/"model.ifc");target=set(tags.values())
    require(x["products"].keys()==y["products"].keys(),"product added/lost")
    require(all(x["products"][g][k]==y["products"][g][k] for g in x["products"] for k in ("meta","placement")),"metadata/placement drift")
    require({g for g in x["products"] if x["products"][g]["repr"]!=y["products"][g]["repr"]}==target,"body changes outside exact scope")
    for k in ("qs","allqs","context","relations","types"):require(x[k]==y[k],k+" drift")
    require({k for k in x["ps"].keys()|y["ps"].keys() if x["ps"].get(k)!=y["ps"].get(k)}=={(g,"IfcPropertySet","RvtElementRecordGeometry") for g in target},"property drift")
    sem.REVIEW=REVIEW;sem.POLICY=POLICY
    for t,g in tags.items():
        b,c=x["review"][g],y["review"][g]
        require(wrapped(b.get("BodySource"))==BOX and wrapped(b.get("SavedMeshRefusal"))==REFUSAL,"not original record-box refusal")
        require(all(b.get(k)==c.get(k) for k in b.keys()|c.keys() if k not in sem.REVIEW_FIELDS),"non-review pset drift")
        sem.verify_source_labels(c,t,witness[str(t)]["owners"],9)
    base=ref.wc.ifc.open(str(a.baseline/"model.ifc"));cand=ref.wc.ifc.open(str(a.candidate/"model.ifc"));vendorifc=ref.wc.ifc.open(str(a.reference))
    require(sem.extra_graph(base,target)==sem.extra_graph(cand,target),"extra semantic graph drift")
    visual=compare_visual(visual_inventory(base),visual_inventory(cand))
    bf,cf,vf=map(ref.site_frame,(base,cand,vendorifc));guidmap={g:t for t,g in tags.items()};audit=[]
    for t,g in tags.items():
        old=by_guid(base,g);e=by_guid(cand,g);port_only_nested(old,True);port_only_nested(e,True)
        old_mesh=ref.mesh(base,old,bf)[0];require(len(old_mesh)==12,"original box not twelve triangles")
        d,fact=candidate_body(cand,e,cf,guidmap,witness,groups[t])
        s=np.concatenate(list(groups[t].values()));bijection=ref.oriented_subset(d,s,ref.wc.WRITER_CORNER_MM)
        require(bijection["left_unmatched"]==bijection["right_unmatched"]==0,"source/actual IFC oriented mismatch")
        k=ref.mesh(cand,e,cf)[0];kernel=kernel_native_diagnostic(k,d)
        require(kernel["passed"],"actual kernel surface/winding gate failed")
        # Vendor exporter is only an independent geometry diagnostic, not evidence of identical save/quantity.
        row={"root":t,"body":fact,"source_ifc_bijection":bijection,"kernel":kernel}
        try:
            ve=by_guid(vendorifc,vendor[t]);vr=ref.mesh(vendorifc,ve,vf)[0]
            row.update(vendor_diagnostic_status="computed",vendor_source_diagnostic=ref.score(s,vr),vendor_box_diagnostic=ref.score(old_mesh,vr))
        except Exception as err:
            row.update(vendor_diagnostic_status="unavailable",vendor_error_class=type(err).__name__)
        audit.append(row)
    sidecars={name:sha(a.baseline/name) for name in ("takeoff.json","colors.json")}
    require(all(sha(a.candidate/name)==h for name,h in sidecars.items()),"takeoff/colors artifact drift")
    diagnostic=positive_diagnostics(json.loads((a.baseline/"diagnostics.json").read_text()),json.loads((a.candidate/"diagnostics.json").read_text()),set(roots))
    result={"diagnostic_gate":diagnostic,"byte_exact_sidecars":sidecars,"source_sha256":SOURCE,"ifc_baseline_sha256":sha(a.baseline/"model.ifc"),"ifc_candidate_sha256":sha(a.candidate/"model.ifc"),"vendor_sha256":sha(a.reference),"exact_selected_roots":len(audit),"source_and_serialized_triangles":106124,"geometry_review_only":True,"all_source_ifc_bijections":True,"all_kernel_checks_pass":True,"semantic_graph_unchanged_except_review":True,"visual_material_graph":visual,"quantity_changes":False,"closed_solid_certified":False,"vendor_same_save_certified":False,"rows":audit}
    with a.output.open("x") as f:json.dump(result,f,allow_nan=False,indent=2)
if __name__=="__main__":main()
