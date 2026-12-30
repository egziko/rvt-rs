#!/usr/bin/env python3
"""Pinned M18 Hermite-only sink visual-review semantic gate.

Only local public same-save RVT/IFC pairs. This gate never exports geometry,
promotes quantities, fits a transformation, or certifies Revit shape accuracy.
Target discovery comes from the unchanged baseline's exact refusal and
same-save reference identity. All non-target IFC graphs must stay exact.
"""
import argparse
import collections
import copy
import functools
import gc
import itertools
import json
import math
import re
from pathlib import Path

import ifcopenshell

from audit_m12_faceted_lab import snapshot, sha, require, wrapped, digest
from audit_m17_mixed_semantics import visual_inventory, compare_visual

PINS = {
    "office": (
        "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906",
        "b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382",
        8,
    ),
    "housing": (
        "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c",
        "0b501ab5222724ebab7cad7b94ea132c07dc517588f946f77e51b6f43ec6a883",
        7,
    ),
}
BOX = "partition_element_record_bbox"
REFUSAL = "partial: unsupported surface HermiteSurf"
REVIEW = "research_review_native_hermite_surface"
POLICY = "M18 pinned native Hermite sanitary surface review only; not proven closed; no new quantities"
ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
REVIEW_FIELDS = frozenset((
    "BodySource", "ProfileResolved", "SavedMeshRefusal", "GeometryReviewRequired",
    "GeometryReviewPolicy", "GeometryReviewNativeSourceOwners", "GeometryReviewNativeCarrierCount",
))


def scope_from_baseline(s, reference, count):
    """Exact pinned target universe, not a list inferred from candidate output."""
    tags = {}
    r = ifcopenshell.open(str(reference))
    for guid, row in s["products"].items():
        cls, tag = row["meta"][:2]
        if cls != "IfcSanitaryTerminal":
            continue
        p = s["review"].get(guid, {})
        if wrapped(p.get("BodySource")) != BOX or wrapped(p.get("SavedMeshRefusal")) != REFUSAL:
            continue
        require(str(tag).isdigit() and int(tag)>0 and int(tag) not in tags, "invalid or ambiguous target Tag")
        e = r.by_guid(guid)
        require(e is not None and e.is_a() == cls and str(e.Tag) == str(tag),
                "missing exact same-save reference class/GUID/Tag")
        require(e.Representation is not None and not getattr(e,"IsDecomposedBy",()) and
                not getattr(e,"IsNestedBy",()), "target is not a represented reference occurrence")
        bodies = [v for v in e.Representation.Representations if v.RepresentationIdentifier=="Body"]
        require(len(bodies)==1 and len(bodies[0].Items)>0, "missing or ambiguous native reference body")
        tags[int(tag)] = guid
    require(len(tags) == count, "pinned Hermite-only target count mismatch")
    del r
    gc.collect()
    return tags


def extra_graph(model, targets):
    """Check direct product attributes omitted by the M12 oracle.

    E.g. native IfcDoor.OverallWidth, OwnerHistory, root attributes and exact
    non-Body representation metadata remain checked even on selected bodies.
    Only target Body Items/RepresentationType may change.
    """
    active = set()

    @functools.lru_cache(maxsize=None)
    def entity(i):
        require(i not in active, "cyclic forward IFC graph")
        active.add(i)
        try:
            e = model.by_id(i)
            return digest([e.is_a(), [value(v) for v in e]])
        finally:
            active.remove(i)

    def value(v):
        if isinstance(v, ifcopenshell.entity_instance):
            if not v.id():
                return ("typed", v.is_a(), value(v.wrappedValue))
            return ("entity", entity(v.id()))
        if isinstance(v, (list,tuple)):
            return [value(x) for x in v]
        return v

    roots = {}
    for e in model.by_type("IfcRoot"):
        require(e.GlobalId not in roots, "duplicate IfcRoot GUID")
        roots[e.GlobalId] = e.is_a()
    all_products = {}
    target_body_meta = {}
    for e in model.by_type("IfcProduct"):
        all_products[e.GlobalId] = digest([e.is_a(), [
            (e.attribute_name(i), value(v)) for i, v in enumerate(e)
            if e.attribute_name(i) != "Representation"]])
        if e.GlobalId not in targets:
            continue
        rep = e.Representation
        require(rep is not None and len(rep.Representations)>0, "missing target representation")
        require(sum(r.RepresentationIdentifier=="Body" for r in rep.Representations)==1,
                "ambiguous target Body")
        target_body_meta[e.GlobalId] = digest([
            rep.is_a(), rep.Name, rep.Description,
            [
                [r.is_a(), value(r.ContextOfItems), r.RepresentationIdentifier]
                if r.RepresentationIdentifier=="Body" else value(r)
                for r in rep.Representations
            ],
        ])
    # Header contents affect traceability; preserve all non-STEP-ID header values.
    header = digest([list(model.header.file_description),list(model.header.file_name),
                     list(model.header.file_schema)])
    entity.cache_clear()
    return roots, all_products, target_body_meta, header


def inspect_body(model, tags, before):
    counts = {}
    for tag, guid in tags.items():
        e = model.by_guid(guid)
        require(e.is_a()=="IfcSanitaryTerminal" and str(e.Tag)==str(tag) and
                not getattr(e,"IsDecomposedBy",()) and not getattr(e,"IsNestedBy",()),
                "target owner class, Tag, container mismatch")
        rep = e.Representation
        require(rep is not None,"missing target representation")
        bodies = [r for r in rep.Representations if r.RepresentationIdentifier=="Body"]
        require(len(bodies)==1 and len(bodies[0].Items)==1, "ambiguous target Body")
        body=bodies[0]
        item=body.Items[0]
        require(set(model.get_inverse(body))=={rep} and set(model.get_inverse(rep))=={e},
                "shared or mapped target Body")
        if before:
            require(item.is_a()=="IfcExtrudedAreaSolid" and body.RepresentationType=="SweptSolid",
                    "baseline not a direct extruded record box")
            counts[tag]=0
            continue
        require(body.RepresentationType=="Tessellation" and item.is_a()=="IfcTriangulatedFaceSet"
                and item.Closed is not True and not item.PnIndex and not item.Normals,
                "candidate not direct open triangle set")
        require(set(model.get_inverse(item))=={body},"shared or styled candidate item")
        coords, tri = item.Coordinates.CoordList, item.CoordIndex
        require(len(coords)>0 and all(len(p)==3 and all(math.isfinite(t) for t in p) for p in coords),
                "invalid or nonfinite serialized coordinates")
        require(len(tri)>12 and all(len(t)==3 and all(isinstance(i,int) and 1<=i<=len(coords)
                                                    for i in t) for t in tri),
                "invalid serialized triangles or unchanged 12-triangle box")
        counts[tag]=len(tri)
    return counts


def verify_source_labels(props, tag, expected_owner_hashes=None, expected_carrier_count=None):
    """Provenance syntax plus exact source-graph comparison when supplied.

    Owner hash syntax alone is not independent native source proof. Native
    path audit supplies a separate per-root owner witness when available.
    """
    require(wrapped(props.get("BodySource"))==REVIEW and
            wrapped(props.get("GeometryReviewRequired")) is True and
            wrapped(props.get("GeometryReviewPolicy"))==POLICY and
            wrapped(props.get("ProfileResolved")) is False,
            "missing exact review-only policy")
    require("SavedMeshRefusal" not in props, "success still has native refusal")
    carriers=wrapped(props.get("GeometryReviewNativeCarrierCount"))
    require(type(carriers) is int and carriers>=0, "invalid review carrier census")
    rows=str(wrapped(props.get("GeometryReviewNativeSourceOwners"))).split(";")
    owners={}
    for row in rows:
        require(re.fullmatch(r"[1-9][0-9]*:[0-9a-f]{64}",row) is not None,
                "invalid review owner evidence")
        ident, h=row.split(":")
        require(int(ident) not in owners,"duplicate review owner evidence")
        owners[int(ident)]=h
    require(tag in owners and len(owners)>1,"root or referenced owner evidence missing")
    require(list(owners)==sorted(owners),"nondeterministic review owner evidence ordering")
    if expected_owner_hashes is not None:
        require(owners=={int(k):v for k,v in expected_owner_hashes.items()},
                "independent native owner hash witness mismatch")
    if expected_carrier_count is not None:
        require(carriers==expected_carrier_count,"independent carrier census mismatch")
    return len(owners), carriers


def exact_controls(pins, directory):
    require(set(pins)==set(ARTIFACTS),"missing or extra artifact pin")
    out={name:sha(directory/name) for name in ARTIFACTS}
    require(out==pins,"disabled/no-hit artifact hash drift")
    return out


def default_controls(scope, source, directory, manifest):
    require(sha(source)==PINS[scope][0],"source pin mismatch")
    p=json.loads(Path(manifest).read_text())
    matches=[r for r in p["models"] if r["model"]==scope]
    require(len(matches)==1,"unknown pinned default model")
    require(matches[0]["source_public_rvt"]["sha256"]==PINS[scope][0],"default source pin mismatch")
    return exact_controls(matches[0]["baseline_and_instrumented_artifact_sha256"],directory)


def baseline_inventory(scope, source, reference, directory):
    rv,rf,n=PINS[scope]
    require(sha(source)==rv and sha(reference)==rf,"pinned source/reference mismatch")
    model=directory/"model.ifc"
    x=snapshot(model)
    tags=scope_from_baseline(x,reference,n)
    result={"scope":scope,"pinned_source_sha256":rv,"pinned_reference_sha256":rf,
            "baseline_ifc_sha256":sha(model),"products":len(x["products"]),
            "quantity_associations":len(x["qs"]),"exact_same_save_identity_targets":len(tags),
            "review_recovery_claimed":False,"native_geometry_accuracy_certified":False}
    del x
    gc.collect()
    f=ifcopenshell.open(str(model))
    result["direct_extruded_record_boxes"]=len(inspect_body(f,tags,True))
    del f
    gc.collect()
    return result


def semantic(before, after, tags, recovered, witness=None):
    a=snapshot(before); b=snapshot(after)
    target_guid={tags[t] for t in recovered}
    p, q=a["products"],b["products"]
    require(p.keys()==q.keys(),"product added/lost")
    require(all(p[g]["meta"]==q[g]["meta"] for g in p),"product metadata changed")
    require(all(p[g]["placement"]==q[g]["placement"] for g in p),"product placement changed")
    require({g for g in p if p[g]["repr"]!=q[g]["repr"]}==target_guid,
            "representations changed outside or failed to change inside selected scope")
    for key in ("qs","allqs","context","relations","types"):
        require(a[key]==b[key],key+" graph changed")
    changed_ps={k for k in a["ps"].keys()|b["ps"].keys() if a["ps"].get(k)!=b["ps"].get(k)}
    require(changed_ps=={(g,"IfcPropertySet","RvtElementRecordGeometry") for g in target_guid},
            "unexpected property set change or target review labels missing")
    owners, carriers=0,0
    for tag in recovered:
        g=tags[tag]
        x,y=a["review"][g],b["review"][g]
        require(wrapped(x.get("BodySource"))==BOX and wrapped(x.get("SavedMeshRefusal"))==REFUSAL,
                "unexpected baseline source/refusal")
        require(all(x.get(k)==y.get(k) for k in x.keys()|y.keys() if k not in REVIEW_FIELDS),
                "non-review target properties changed")
        for k in REVIEW_FIELDS-{"BodySource","ProfileResolved","SavedMeshRefusal"}:
            require(k not in x,"baseline already contains a review label")
        row=witness[str(tag)] if witness is not None else {}
        o,c=verify_source_labels(y,tag,row.get("owners"),row.get("carrier_count"))
        owners+=o;carriers+=c
    result={"products":len(p),"exact_placements":len(p),"exact_product_metadata":len(p),
            "exact_representation_outside_recovered":len(p)-len(recovered),
            "quantity_associations_exact":len(a["qs"]),
            "all_quantity_sets_exact":True,"all_relationships_types_units_context_exact":True,
            "target_scope_exact":True,"review_labels_exact":True,
            "native_owner_provenance_entries":owners,"review_carrier_count":carriers,
            "native_owner_hash_witness_checked":witness is not None}
    del a,b,p,q
    gc.collect()
    return result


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
                    row["class"]=="IFCSANITARYTERMINAL" and row["stage"]=="body_left_as_box" and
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
    require(refusals.get(REFUSAL,0)>=n,"unexpected baseline Hermite refusal count")
    refusals[REFUSAL]-=n
    if refusals[REFUSAL]==0:del refusals[REFUSAL]
    require(x==y,"diagnostic drift outside exact reconstructed review delta")
    return {"exact_diagnostic_delta_only":True,"box_bodies_before":old,
            "box_bodies_after":old-n,"selected_frame_source_entries_removed":n,
            "target_body_decisions_removed":2*n}


def refusal_diagnostics(before, after, refused, reason):
    """Fail closed: only the pre-existing selected box refusal detail changes."""
    require(refused and reason!=REFUSAL and reason,"explicit different refusal reason required")
    x=copy.deepcopy(before)
    ex=x["exported"]["saved_mesh_refusals"]
    n=len(refused)
    require(ex.get(REFUSAL,0)>=n and reason not in ex,"unexpected baseline refusal census")
    ex[REFUSAL]-=n
    if ex[REFUSAL]==0:del ex[REFUSAL]
    ex[reason]=n
    seen=set()
    for row in x["export_decisions"]["entries"]:
        t=row.get("element_id")
        if t in refused and row.get("reason")=="saved_mesh_not_used":
            require(row.get("class")=="IFCSANITARYTERMINAL" and
                    row.get("stage")=="body_left_as_box" and row.get("detail")==REFUSAL and
                    t not in seen,"unexpected selected refusal decision")
            row["detail"]=reason
            seen.add(t)
    require(seen==refused,"missing selected refusal decisions")
    require(x==after,"unrelated diagnostic changed on refusal")
    return {"only_exact_selected_refusal_diagnostic_details_changed":True}


def audit_refusal(scope, source, reference, before, after, refused, reason):
    rv,rf,n=PINS[scope]
    require(sha(source)==rv and sha(reference)==rf,"pinned source/reference mismatch")
    a,b=before/"model.ifc",after/"model.ifc"
    x,y=snapshot(a),snapshot(b)
    tags=scope_from_baseline(x,reference,n)
    refused=set(refused)
    require(refused and refused<=tags.keys(),"invalid selected refusal scope")
    chosen={tags[t] for t in refused}
    require(x["products"]==y["products"],"product, placement, or representation drift on refusal")
    for key in ("qs","allqs","context","relations","types"):
        require(x[key]==y[key],key+" graph changed on refusal")
    diff={k for k in x["ps"].keys()|y["ps"].keys() if x["ps"].get(k)!=y["ps"].get(k)}
    require(diff=={(g,"IfcPropertySet","RvtElementRecordGeometry") for g in chosen},
            "refusal changed unrelated property set")
    for g in chosen:
        p,q=x["review"][g],y["review"][g]
        require({k for k in p.keys()|q.keys() if p.get(k)!=q.get(k)}=={"SavedMeshRefusal"} and
                wrapped(p["SavedMeshRefusal"])==REFUSAL and wrapped(q["SavedMeshRefusal"])==reason and
                wrapped(p["BodySource"])==wrapped(q["BodySource"])==BOX,
                "selected owner escaped exact box refusal")
    result={"scope":scope,"reviewed_bodies":0,"refused_bodies":len(chosen),
            "target_universe":n,"products_and_representations_exact":len(x["products"]),
            "quantity_associations_exact":len(x["qs"]),"all_quantity_sets_exact":True,
            "only_selected_refusal_psets_changed":True,"pinned_source_sha256":rv,
            "pinned_reference_sha256":rf,"no_new_quantities":True,"review_only":True,
            "native_geometry_accuracy_certified":False}
    del x,y
    gc.collect()
    f=ifcopenshell.open(str(a));require(f.schema=="IFC4","baseline schema mismatch")
    va=visual_inventory(f);xa=extra_graph(f,chosen)
    inspect_body(f,tags,True)
    del f
    gc.collect()
    f=ifcopenshell.open(str(b));require(f.schema=="IFC4","candidate schema mismatch")
    vb=visual_inventory(f);xb=extra_graph(f,chosen)
    inspect_body(f,tags,True)
    del f
    gc.collect()
    require(xa==xb,"root identities, direct fields, Body context or header drift")
    result["style_material_graph_counts_exact"]=compare_visual(va,vb)
    sides={name:sha(before/name) for name in ("takeoff.json","colors.json")}
    require(all(sha(after/name)==v for name,v in sides.items()),"takeoff/colors artifact drift")
    result["byte_exact_sidecars"]=sides
    result.update(refusal_diagnostics(json.loads((before/"diagnostics.json").read_text()),
                                     json.loads((after/"diagnostics.json").read_text()),refused,reason))
    return result


def audit(scope, source, reference, before, after, recovered_count, native_witness=None):
    rv, rf, n=PINS[scope]
    require(sha(source)==rv and sha(reference)==rf,"pinned source/reference mismatch")
    a, b=before/"model.ifc",after/"model.ifc"
    require(sha(a)!=sha(b),"no actual review output change")
    x=snapshot(a)
    tags=scope_from_baseline(x,reference,n)
    del x
    gc.collect()
    # A positive recovery claim must be explicit and exact; do not infer a
    # selected subset from whichever geometries happened to change.
    recovered=set(recovered_count)
    require(recovered and recovered <= tags.keys(),"invalid explicit recovery scope")
    witness=json.loads(native_witness.read_text()) if native_witness else None
    if witness is not None:
        require(set(witness)=={str(t) for t in recovered},"native witness scope mismatch")
        require(all(set(v)=={"owners","carrier_count"} for v in witness.values()),
                "native witness schema mismatch")
    result=semantic(a,b,tags,recovered,witness)
    chosen={t:tags[t] for t in recovered}
    f=ifcopenshell.open(str(a));require(f.schema=="IFC4","baseline schema mismatch")
    va=visual_inventory(f);xa=extra_graph(f,set(chosen.values()))
    inspect_body(f,tags,True)
    del f
    gc.collect()
    f=ifcopenshell.open(str(b));require(f.schema=="IFC4","candidate schema mismatch")
    vb=visual_inventory(f);xb=extra_graph(f,set(chosen.values()))
    tri=inspect_body(f,chosen,False)
    del f
    gc.collect()
    # A new property on an existing Pset is not an IfcRoot. Any added/lost
    # root, even with identical product graphs, is rejected.
    require(xa==xb,"full root identities, direct product fields, Body context or header drift")
    result["style_material_graph_counts_exact"]=compare_visual(va,vb)
    result["full_direct_product_nonrepresentation_fields_exact"]=True
    result["root_guids_classes_and_review_body_context_exact"]=True
    sides={name:sha(before/name) for name in ("takeoff.json","colors.json")}
    require(all(sha(after/name)==v for name,v in sides.items()),"takeoff/colors artifact drift")
    result.update(positive_diagnostics(json.loads((before/"diagnostics.json").read_text()),
                                      json.loads((after/"diagnostics.json").read_text()),recovered))
    result.update(scope=scope,pinned_source_sha256=rv,pinned_reference_sha256=rf,
                  baseline_ifc_sha256=sha(a),candidate_ifc_sha256=sha(b),
                  target_universe=n,recovered_bodies=len(chosen),unchanged_targets=n-len(chosen),
                  total_candidate_serialized_triangles=sum(tri.values()),asserted_closed_body_count=0,
                  byte_exact_sidecars=sides,review_only=True,no_new_quantities=True,
                  native_geometry_accuracy_certified=False)
    return result


def refusal_step_rows(before, after):
    """Exact STEP line scan; tolerate only same-ID SavedMeshRefusal text."""
    rx=re.compile(rb"^#([0-9]+)=IFCPROPERTYSINGLEVALUE\('SavedMeshRefusal',\$,IFCTEXT\('((?:[^'\r\n]|'')*)'\),\$\);\r?\n?$")
    changed={}
    with open(before,"rb") as a, open(after,"rb") as b:
        for x,y in itertools.zip_longest(a,b):
            if x==y:
                continue
            if x is None or y is None:
                return None
            p,q=rx.fullmatch(x),rx.fullmatch(y)
            if p is None or q is None or p[1]!=q[1] or p[2]==q[2]:
                return None
            i=int(p[1])
            if i in changed:return None
            # STEP quote escapes, not a broad parser. Diagnostic refusal
            # labels in the pinned public scope are ASCII.
            try:
                changed[i]=(p[2].replace(b"''",b"'").decode("ascii"),
                            q[2].replace(b"''",b"'").decode("ascii"))
            except UnicodeDecodeError:
                return None
    return changed


def refusal_only_step_changes(before, after):
    rows=refusal_step_rows(before,after)
    return None if rows is None else len(rows)


def switch_refusal_delta(a,b,changes):
    """Reconstruct diagnostic transition from independent Pset label changes.

    changes: map native Tag -> (old refusal text, new refusal text).
    """
    x=copy.deepcopy(a)
    r=x["exported"]["saved_mesh_refusals"]
    found=set()
    for row in x["export_decisions"]["entries"]:
        t=row.get("element_id")
        if t not in changes or row.get("reason")!="saved_mesh_not_used":
            continue
        old,new=changes[t]
        require(row.get("detail")==old and row.get("stage")=="body_left_as_box" and
                t not in found,"global switch refusal source mismatch")
        row["detail"]=new
        found.add(t)
        require(r.get(old,0)>0,"old refusal absent in census")
        r[old]-=1
        if not r[old]:del r[old]
        r[new]=r.get(new,0)+1
    require(found==changes.keys(),"global switch refusal decision scope mismatch")
    require(x==b,"global switch diagnostic drift outside exact IFC refusal delta")
    return len(found)


def exact_step_refusal_observation(scope, reference, before, after, rows):
    """Prove unchanged full IFC graph by exact STEP bytes except unique refusal labels.

    The strict line scan independently proves every other STEP entity and IFC
    header byte unchanged (including all typed values and geometry graphs).
    Re-read changed properties and their inverse owners with IfcOpenShell;
    count all quantity associations and correlate full diagnostic changes.
    """
    f=ifcopenshell.open(str(before/"model.ifc"))
    require(f.schema=="IFC4","unexpected baseline IFC schema")
    roots=set()
    for x in f.by_type("IfcRoot"):
        require(x.GlobalId not in roots,"duplicate IfcRoot GUID")
        roots.add(x.GlobalId)
    products=f.by_type("IfcProduct")
    target={}
    old_labels={}
    for e in f.by_type("IfcSanitaryTerminal"):
        psets=[]
        for rel in e.IsDefinedBy:
            p=rel.RelatingPropertyDefinition
            if p.is_a("IfcPropertySet") and p.Name=="RvtElementRecordGeometry":
                psets.append(p)
        require(len(psets)<=1,"ambiguous sanitary geometry provenance")
        if not psets:continue
        p={v.Name:v.NominalValue.wrappedValue for v in psets[0].HasProperties
           if v.is_a("IfcPropertySingleValue") and v.NominalValue is not None}
        if p.get("BodySource")==BOX and p.get("SavedMeshRefusal")==REFUSAL:
            tag=str(e.Tag)
            require(tag.isdigit() and int(tag) not in target,"duplicate/invalid target Tag")
            target[int(tag)]=e.GlobalId
            old_labels[int(tag)]=REFUSAL
    require(len(target)==PINS[scope][2],"unexpected target count")
    inspect_body(f,target,True)
    transitions={}
    target_changes=0
    classes=collections.Counter()
    for i,(old,new) in rows.items():
        item=f.by_id(i)
        require(item.is_a()=="IfcPropertySingleValue" and item.Name=="SavedMeshRefusal" and
                item.NominalValue.is_a()=="IfcText" and item.NominalValue.wrappedValue==old,
                "STEP refusal literal mismatch")
        owners=list(f.get_inverse(item))
        require(len(owners)==1 and owners[0].is_a("IfcPropertySet") and
                owners[0].Name=="RvtElementRecordGeometry","ambiguous refusal Pset")
        p=owners[0]
        links=list(f.get_inverse(p))
        require(len(links)==1 and links[0].is_a("IfcRelDefinesByProperties") and
                links[0].RelatingPropertyDefinition==p and len(links[0].RelatedObjects)==1,
                "ambiguous refusal Pset association")
        obj=links[0].RelatedObjects[0]
        require(obj.is_a("IfcProduct") and str(obj.Tag).isdigit(),"refusal owner is not a tagged product")
        t=int(obj.Tag)
        require(t not in transitions,"duplicate changed refusal owner")
        transitions[t]=(old,new)
        classes[obj.is_a()]+=1
        if target.get(t)==obj.GlobalId:
            target_changes+=1
            require(old==REFUSAL,"unexpected target previous refusal")
            old_labels[t]=new
    qkeys=set()
    for rel in f.by_type("IfcRelDefinesByProperties"):
        d=rel.RelatingPropertyDefinition
        if d.is_a("IfcElementQuantity"):
            for obj in rel.RelatedObjects:
                qkeys.add((obj.GlobalId,d.is_a(),d.Name))
    for obj in f.by_type("IfcTypeObject"):
        for d in obj.HasPropertySets or ():
            if d.is_a("IfcElementQuantity"):
                qkeys.add((obj.GlobalId,d.is_a(),d.Name))
    result={"exact_target_universe":len(target),"products":len(products),
            "added_products":0,"lost_products":0,"target_representation_changes":0,
            "non_target_representation_changes":0,"non_target_representation_changes_by_class":{},
            "target_review_body_source_counts":{BOX:len(target)},
            "target_refusal_counts":dict(collections.Counter(old_labels.values())),
            "changed_placements":0,"changed_product_metadata":0,
            "quantity_associations":len(qkeys),"quantity_roots":len(f.by_type("IfcElementQuantity")),
            "added_quantity_associations":0,"removed_quantity_associations":0,
            "changed_existing_quantity_associations":0,"all_quantity_associations_exact":True,
            "all_quantity_sets_exact":True,"exact_relationships":True,"exact_type_objects":True,
            "exact_project_context_units":True,"target_pset_association_changes":target_changes,
            "non_target_pset_association_changes":len(rows)-target_changes,
            "changed_refusal_owner_classes":dict(classes),"all_four_artifacts_exact":False,
            "exact_root_identity_classes":True,"exact_direct_product_fields":True,
            "exact_target_non_body_rep_metadata":True,"exact_header":True,
            "only_saved_mesh_refusal_psets_changed":True,
            "exact_saved_mesh_refusal_only_step_line_changes":len(rows),
            "all_other_step_lines_byte_exact":True}
    groups=("IfcMaterialDefinition","IfcMaterialDefinitionRepresentation","IfcPresentationStyle",
            "IfcStyledItem","IfcIndexedColourMap","IfcIndexedTextureMap",
            "IfcPresentationLayerAssignment","IfcRelAssociatesMaterial")
    result["visual_graph_equal_by_class"]={k:True for k in groups}
    result["visual_graph_counts"]={k:len(f.by_type(k)) for k in groups}
    del f,products
    gc.collect()
    r=ifcopenshell.open(str(reference))
    for t,g in target.items():
        e=r.by_guid(g)
        require(e.is_a()=="IfcSanitaryTerminal" and str(e.Tag)==str(t) and
                e.Representation is not None and
                not getattr(e,"IsDecomposedBy",()) and not getattr(e,"IsNestedBy",()),
                "native reference identity mismatch")
        bodies=[b for b in e.Representation.Representations if b.RepresentationIdentifier=="Body"]
        require(len(bodies)==1 and len(bodies[0].Items)>0,"native reference Body mismatch")
    del r
    gc.collect()
    dx=json.loads((before/"diagnostics.json").read_text())
    dy=json.loads((after/"diagnostics.json").read_text())
    result["exact_ifc_refusal_to_diagnostic_transition_count"]=switch_refusal_delta(dx,dy,transitions)
    result["diagnostic_top_level_diff_keys"]=sorted(k for k in dx.keys()|dy.keys() if dx.get(k)!=dy.get(k))
    ex=dx["exported"];ey=dy["exported"]
    result["diagnostic_exported_diff_keys"]=sorted(k for k in ex.keys()|ey.keys() if ex.get(k)!=ey.get(k))
    for key in ("bounding_box_bodies","body_sources","saved_mesh_refusals"):
        if ex.get(key)!=ey.get(key):
            result["diagnostic_"+key+"_baseline"]=ex.get(key)
            result["diagnostic_"+key+"_switch"]=ey.get(key)
    return result


def audit_upstream_switch(scope, source, reference, before, after):
    """Observe the actual unmodified global Hermite switch, never admit it.

    No tolerance or necessary failure claim: exact all-file hash parity is
    tested first. Otherwise census all changed products, typed quantity
    associations and material/property/relationship graphs; identify whether
    effects escaped exact target universe. No candidate review markers or
    supplied geometry are used to select the target universe.
    """
    rv,rf,n=PINS[scope]
    require(sha(source)==rv and sha(reference)==rf,"pinned source/reference mismatch")
    a,b=before/"model.ifc",after/"model.ifc"
    pins={name:sha(before/name) for name in ARTIFACTS}
    new={name:sha(after/name) for name in ARTIFACTS}
    result={"scope":scope,"pinned_source_sha256":rv,"pinned_reference_sha256":rf,
            "baseline_artifact_sha256":pins,"upstream_switch_artifact_sha256":new,
            "byte_identical_artifacts":sum(pins[k]==new[k] for k in ARTIFACTS),
            "upstream_global_switch_not_admitted":True,
            "native_geometry_accuracy_certified":False,"quantity_promotion_authorized":False}
    rows=refusal_step_rows(a,b)
    if rows:
        result.update(exact_step_refusal_observation(scope,reference,before,after,rows))
        return result
    x=snapshot(a)
    tags=scope_from_baseline(x,reference,n)
    chosen=set(tags.values())
    result["exact_target_universe"]=len(chosen)
    if pins==new:
        result.update(products=len(x["products"]),quantity_associations=len(x["qs"]),
                      target_representation_changes=0,non_target_representation_changes=0,
                      all_quantity_associations_exact=True,all_quantity_sets_exact=True,
                      all_four_artifacts_exact=True)
        return result
    y=snapshot(b)
    p,q=x["products"],y["products"]
    common=p.keys()&q.keys()
    repr_changes={g for g in common if p[g]["repr"]!=q[g]["repr"]}
    props={k for k in x["ps"].keys()|y["ps"].keys() if x["ps"].get(k)!=y["ps"].get(k)}
    changed_q={k for k in x["qs"].keys()&y["qs"].keys() if x["qs"][k]!=y["qs"][k]}
    qadd=y["qs"].keys()-x["qs"].keys()
    qdrop=x["qs"].keys()-y["qs"].keys()
    classes=collections.Counter(p[g]["meta"][0] for g in repr_changes-chosen)
    refusal_changes={}
    exact_refusal_psets=True
    for g,cls,name in props:
        if cls!="IfcPropertySet" or name!="RvtElementRecordGeometry" or g not in common:
            exact_refusal_psets=False
            break
        v,w=x["review"].get(g,{}),y["review"].get(g,{})
        if {k for k in v.keys()|w.keys() if v.get(k)!=w.get(k)}!={"SavedMeshRefusal"}:
            exact_refusal_psets=False
            break
        tag=p[g]["meta"][1]
        if not str(tag).isdigit() or int(tag) in refusal_changes:
            exact_refusal_psets=False
            break
        old,newref=wrapped(v.get("SavedMeshRefusal")),wrapped(w.get("SavedMeshRefusal"))
        if not isinstance(old,str) or not isinstance(newref,str):
            exact_refusal_psets=False
            break
        refusal_changes[int(tag)]=(old,newref)
    step_refusal_changes=refusal_only_step_changes(a,b)
    target_sources=collections.Counter(str(wrapped(y["review"].get(g,{}).get("BodySource"))) for g in chosen)
    target_refusals=collections.Counter(str(wrapped(y["review"].get(g,{}).get("SavedMeshRefusal"))) for g in chosen)
    result.update(products=len(p),added_products=len(q.keys()-p.keys()),lost_products=len(p.keys()-q.keys()),
                  target_representation_changes=len(repr_changes&chosen),
                  non_target_representation_changes=len(repr_changes-chosen),
                  non_target_representation_changes_by_class=dict(classes),
                  target_review_body_source_counts=dict(target_sources),
                  target_refusal_counts=dict(target_refusals),
                  changed_placements=sum(p[g]["placement"]!=q[g]["placement"] for g in common),
                  changed_product_metadata=sum(p[g]["meta"]!=q[g]["meta"] for g in common),
                  quantity_associations=len(x["qs"]),
                  added_quantity_associations=len(qadd),removed_quantity_associations=len(qdrop),
                  changed_existing_quantity_associations=len(changed_q),
                  all_quantity_associations_exact=x["qs"]==y["qs"],
                  all_quantity_sets_exact=x["allqs"]==y["allqs"],
                  exact_relationships=x["relations"]==y["relations"],
                  exact_type_objects=x["types"]==y["types"],
                  exact_project_context_units=x["context"]==y["context"],
                  target_pset_association_changes=sum(k[0] in chosen for k in props),
                  non_target_pset_association_changes=sum(k[0] not in chosen for k in props),
                  all_four_artifacts_exact=False,
                  only_saved_mesh_refusal_psets_changed=exact_refusal_psets,
                  exact_saved_mesh_refusal_only_step_line_changes=step_refusal_changes)
    del x,y,p,q
    gc.collect()
    f=ifcopenshell.open(str(a));va=visual_inventory(f);xa=extra_graph(f,chosen)
    del f
    gc.collect()
    f=ifcopenshell.open(str(b));vb=visual_inventory(f);xb=extra_graph(f,chosen)
    del f
    gc.collect()
    result["exact_root_identity_classes"]=xa[0]==xb[0]
    result["exact_direct_product_fields"]=xa[1]==xb[1]
    result["exact_target_non_body_rep_metadata"]=xa[2]==xb[2]
    result["exact_header"]=xa[3]==xb[3]
    result["visual_graph_equal_by_class"]={k:va[k]==vb[k] for k in va}
    dx=json.loads((before/"diagnostics.json").read_text())
    dy=json.loads((after/"diagnostics.json").read_text())
    if exact_refusal_psets and step_refusal_changes==len(refusal_changes):
        result["exact_ifc_refusal_to_diagnostic_transition_count"]=switch_refusal_delta(dx,dy,refusal_changes)
    result["diagnostic_top_level_diff_keys"]=sorted(k for k in dx.keys()|dy.keys() if dx.get(k)!=dy.get(k))
    ex=dx["exported"];ey=dy["exported"]
    result["diagnostic_exported_diff_keys"]=sorted(k for k in ex.keys()|ey.keys() if ex.get(k)!=ey.get(k))
    for key in ("bounding_box_bodies","body_sources","saved_mesh_refusals"):
        if ex.get(key)!=ey.get(key):
            result["diagnostic_"+key+"_baseline"]=ex.get(key)
            result["diagnostic_"+key+"_switch"]=ey.get(key)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scope",choices=PINS)
    p.add_argument("source",type=Path)
    p.add_argument("baseline_dir",type=Path)
    p.add_argument("--reference",type=Path)
    p.add_argument("--candidate-dir",type=Path)
    p.add_argument("--recovered-id",type=int,action="append",default=[])
    p.add_argument("--all-targets",action="store_true")
    p.add_argument("--native-witness",type=Path)
    p.add_argument("--expect-refused-reason",help="explicit fail-closed diagnostic detail instead of a positive recovery")
    p.add_argument("--default-manifest",type=Path)
    p.add_argument("--inventory",action="store_true",help="inventory exact pinned baseline target universe; no recovery claim")
    p.add_argument("--upstream-switch",action="store_true",help="diagnostic-only global switch observation, not review admission")
    p.add_argument("--identical-control",type=Path,action="append",default=[])
    a=p.parse_args()
    require(sha(a.source)==PINS[a.scope][0],"source pin mismatch")
    if a.default_manifest:
        r=default_controls(a.scope,a.source,a.baseline_dir,a.default_manifest)
    elif a.inventory:
        require(a.reference is not None,"native reference is required")
        r=baseline_inventory(a.scope,a.source,a.reference,a.baseline_dir)
    elif a.upstream_switch:
        require(a.reference is not None and a.candidate_dir is not None,"reference and switch output required")
        r=audit_upstream_switch(a.scope,a.source,a.reference,a.baseline_dir,a.candidate_dir)
    elif a.candidate_dir:
        require(a.reference is not None,"native reference is required")
        require(sha(a.reference)==PINS[a.scope][1],"reference pin mismatch")
        recovered=a.recovered_id
        if a.all_targets:
            require(not recovered,"choose exact IDs or all pinned targets, not both")
            recovered=list(scope_from_baseline(snapshot(a.baseline_dir/"model.ifc"),
                                               a.reference,PINS[a.scope][2]))
        require(len(set(recovered))==len(recovered),"duplicate requested recovered IDs")
        if a.expect_refused_reason:
            require(a.native_witness is None,"no recovery witness for refused geometry")
            r=audit_refusal(a.scope,a.source,a.reference,a.baseline_dir,a.candidate_dir,
                            recovered,a.expect_refused_reason)
        else:
            r=audit(a.scope,a.source,a.reference,a.baseline_dir,a.candidate_dir,recovered,a.native_witness)
    else:
        require(a.identical_control,"select an audit or exact control")
        r={name:sha(a.baseline_dir/name) for name in ARTIFACTS}
    if a.identical_control:
        pins={name:sha(a.baseline_dir/name) for name in ARTIFACTS}
        for control in a.identical_control:exact_controls(pins,control)
        r={"audit":r,"identical_control_runs":len(a.identical_control),
           "identical_control_artifacts":len(a.identical_control)*len(ARTIFACTS)}
    print(json.dumps(r,indent=2,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()
