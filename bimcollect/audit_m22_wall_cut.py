#!/usr/bin/env python3
"""Pinned independent Villa native opening geometry and non-target IFC graph gate.

--replay edits only the measured opening in memory, using the source witness,
never the reference dimensions. It proves possible kernel result, not actual
converter integration. Normal mode tests an actual post-patch CLI directory.
"""
import argparse, collections, functools, hashlib, json, math
from pathlib import Path
import ifcopenshell, ifcopenshell.geom, numpy as np
from ifcopenshell.util.shape import get_volume

RVT_SHA="a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078"
REF_SHA="09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5"
BASE_SHA="f8a8d522d7711c479ce5e1f7c4a09c6eaa7f110a84414b1d9157bcdbc3d1593c"
WALL_GUID="3uvJTzTy95vvWwoLbygOKL"
DOOR_GUID="3uvJTzTy95vvWwoLbygOLm"
TAG="315758"
TOL=2e-6

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def anchored(m):
    wall,door=m.by_guid(WALL_GUID),m.by_guid(DOOR_GUID)
    assert wall.is_a("IfcWall") and door.is_a("IfcDoor")
    [rel]=wall.HasOpenings
    o=rel.RelatedOpeningElement
    assert o.Tag==TAG and door.Tag==TAG
    [fill]=o.HasFillings
    assert fill.RelatedBuildingElement==door and len(door.FillsVoids)==1
    assert len([e for e in m.by_type("IfcOpeningElement") if e.Tag==TAG])==1
    return wall,door,o

def measure(s,e):
    try:
        shape=ifcopenshell.geom.create_shape(s,e)
        g=shape.geometry;faces=np.asarray(g.faces,dtype=np.int64)
        if not len(faces):return 0,None,None,None,None
        v=np.asarray(g.verts,dtype=float).reshape(-1,3)
        assert np.isfinite(v).all() and len(v)>0
        return len(faces)//3, np.stack((v.min(0),v.max(0))), np.unique(np.round(v,6),axis=0), get_volume(g), faces.copy()
    except RuntimeError:return None,None,None,None,None

def settings(disable=False):
    s=ifcopenshell.geom.settings();s.set("use-world-coords",True)
    if disable:s.set("disable-opening-subtractions",True)
    return s

def all_children(v):
    if isinstance(v,ifcopenshell.entity_instance) and v.id():
        yield v
    elif isinstance(v,(tuple,list)):
        for a in v:yield from all_children(a)

def exclusive_rep(model,o):
    """Only target's independently owned representation subtree may differ.
    Any shared child and all of its descendants remain subject to exact graph
    equality. The opening root's Representation edge alone is omitted.
    """
    rep=o.Representation;assert rep
    closure={}
    def walk(e):
        if e.id() in closure:return
        closure[e.id()]=e
        for x in e:
            for c in all_children(x):walk(c)
    walk(rep)
    shared=set()
    def mark(e):
        if e.id() in shared:return
        shared.add(e.id())
        for x in e:
            for c in all_children(x):mark(c)
    for i,e in closure.items():
        for inv in model.get_inverse(e):
            if inv.id() not in closure and not (inv==o and e==rep):
                mark(e)
    assert rep.id() not in shared
    return set(closure)-shared

def exact_other_graph(model,o):
    omit=exclusive_rep(model,o)
    active=set()
    def v(x):
        if isinstance(x,ifcopenshell.entity_instance):
            if x.id():
                assert x.id() not in omit, "unexpected outside reference to omitted representation subtree"
                return ("entity",digest(x.id()))
            return ("typed",x.is_a(),v(x.wrappedValue))
        if isinstance(x,(list,tuple)):return tuple(map(v,x))
        return x
    @functools.lru_cache(None)
    def digest(i):
        assert i not in active, "forward graph cycle"
        active.add(i)
        try:
            e=model.by_id(i)
            attrs=["TARGET_OPENING_REPRESENTATION" if e==o and e.attribute_name(j)=="Representation" else v(x)
                   for j,x in enumerate(e)]
            return hashlib.sha256(json.dumps([e.is_a(),attrs],separators=(",",":"),allow_nan=False).encode()).hexdigest()
        finally:active.remove(i)
    return collections.Counter(digest(e.id()) for e in model if e.id() not in omit),len(omit)

# Ten source-proved Villa overrides independently audited by the ramp lane.
FLIGHT_GUIDS=frozenset("3uvJTzTy95vvWwoLbygOO8 3uvJTzTy95vvWwoLbygOOx 3uvJTzTy95vvWwoLbygOQJ 3uvJTzTy95vvWwoLbygOQ2".split())
LANDING_GUIDS=frozenset("3uvJTzTy95vvWwoLbygOO0 3uvJTzTy95vvWwoLbygOQB 3uvJTzTy95vvWwoLbygO8R 3uvJTzTy95vvWwoLbygO7W 3uvJTzTy95vvWwoLbygO8D 3uvJTzTy95vvWwoLbygO8I".split())
RAMP_TARGETS=FLIGHT_GUIDS|LANDING_GUIDS
MIXED_TYPE_GUID="3uvJTzTy95vvWwoLbygOGp"
MIXED_REGULAR_GUID="3uvJTzTy95vvWwoLbygOIg"
EXTRA_LANDINGS=frozenset("3uvJTzTy95vvWwoLbygO8R 3uvJTzTy95vvWwoLbygO7W 3uvJTzTy95vvWwoLbygO8D 3uvJTzTy95vvWwoLbygO8I".split())
CLASS_SPECIFIC={"Pset_SlabCommon","Pset_RampFlightCommon","Pset_ReinforcementBarPitchOfSlab"}

def combined_graph(model,o):
    """Exact projection excluding only the ten independently proved class /
    predefined types, their target-exclusive type assignments and type nodes,
    and the four flights' class-specific standard psets. Do NOT ignore target
    geometry, placement, relationships, native parameter Psets, or material.
    The opening representation is excluded as in the isolated wall gate.
    """
    target_ids={model.by_guid(g).id() for g in RAMP_TARGETS}
    rep=o.Representation
    rels=[];mixed=set()
    for e in model.by_type("IfcRelDefinesByType"):
        related={p.GlobalId for p in e.RelatedObjects}
        if related and related<=RAMP_TARGETS:
            assert e.RelatingType.Tag in {"315441","315437"}, "unexpected affected type"
            if e.RelatingType.Tag=="315437":assert related==EXTRA_LANDINGS,"unexpected derived landing subgroup"
            rels.append(e)
        elif e.RelatingType.GlobalId==MIXED_TYPE_GUID:
            # Exact regular slab remains bound to the original type. Only
            # the independently confirmed four native landing members split.
            assert e.RelatingType.Tag=="315437" and related in ({MIXED_REGULAR_GUID}, set(EXTRA_LANDINGS)|{MIXED_REGULAR_GUID})
            mixed.add(e.id())
    for e in model.by_type("IfcRelDefinesByProperties"):
        related={p.GlobalId for p in e.RelatedObjects}
        ps=e.RelatingPropertyDefinition
        if related and related<=FLIGHT_GUIDS and ps.is_a("IfcPropertySet") and ps.Name in CLASS_SPECIFIC:
            rels.append(e)
    assert len(mixed)==1,"exact retained regular slab type relationship"
    seeds=[rep,*rels]
    closure={}
    def walk(e):
        if e.id() in target_ids or e.id() in closure:return
        closure[e.id()]=e
        for x in e:
            for c in all_children(x):walk(c)
    for e in seeds:walk(e)
    shared=set()
    def mark(e):
        if e.id() in target_ids or e.id() in shared:return
        shared.add(e.id())
        for x in e:
            for c in all_children(x):mark(c)
    for i,e in closure.items():
        for inv in model.get_inverse(e):
            if inv.id() not in closure and not (inv==o and e==rep):
                mark(e)
    assert not any(e.id() in shared for e in seeds), "nonexclusive expected changed relation"
    omit=set(closure)-shared
    active=set()
    def v(x):
        if isinstance(x,ifcopenshell.entity_instance):
            if x.id():
                assert x.id() not in omit,"outside reference to omitted target-exclusive subtree"
                return ("entity",digest(x.id()))
            return ("typed",x.is_a(),v(x.wrappedValue))
        if isinstance(x,(list,tuple)):return tuple(map(v,x))
        return x
    @functools.lru_cache(None)
    def digest(i):
        assert i not in active,"forward graph cycle"
        active.add(i)
        try:
            e=model.by_id(i)
            # All attributes except the exact measured class/discriminator on
            # the ten products, and the opening representation, are preserved.
            attrs=[]
            for j,x in enumerate(e):
                nm=e.attribute_name(j)
                if e==o and nm=="Representation":attrs.append("TARGET_OPENING_REPRESENTATION")
                elif i in target_ids and nm=="PredefinedType":attrs.append("NATIVE_OVERRIDE_PREDEFINED_TYPE")
                elif i in mixed and nm=="RelatedObjects":
                    attrs.append(v(tuple(p for p in x if p.GlobalId==MIXED_REGULAR_GUID)))
                else:attrs.append(v(x))
            klass="NATIVE_OVERRIDE_IFCPRODUCT" if i in target_ids else e.is_a()
            return hashlib.sha256(json.dumps([klass,attrs],separators=(",",":"),allow_nan=False).encode()).hexdigest()
        finally:active.remove(i)
    rows={e.id():digest(e.id()) for e in model if e.id() not in omit}
    roots={e.GlobalId:(e.is_a(),rows[e.id()]) for e in model.by_type("IfcRoot") if e.id() in rows}
    return collections.Counter(rows.values()),len(omit),roots,collections.Counter(e.is_a() for e in rels)

def combined_difference(base,bo,candidate,co):
    before,after=combined_graph(base,bo),combined_graph(candidate,co)
    if before[0]!=after[0]:
        removed=before[0]-after[0];added=after[0]-before[0]
        diff={g:[before[2].get(g),after[2].get(g)] for g in before[2].keys()|after[2].keys()
              if (before[2].get(g) or [None,None])[1]!=(after[2].get(g) or [None,None])[1]}
        print(json.dumps({"unexpected_removed_fingerprints":sum(removed.values()),
            "unexpected_added_fingerprints":sum(added.values()),"unexpected_root_diff":diff},indent=2))
        raise AssertionError("combined non-target graph differs")
    return {"non_target_and_normalized_ramp_graph_fingerprints_exact":sum(before[0].values()),
        "exclusive_target_subtrees_before":before[1],"exclusive_target_subtrees_after":after[1],
        "expected_type_and_standard_pset_relations_omitted_before":dict(before[3]),
        "expected_type_and_standard_pset_relations_omitted_after":dict(after[3]),
        "independent_ramp_class_type_and_standard_pset_audit_required":True}

def sidecar_combined(prior,candidate):
    a,b=(json.loads((d/"takeoff.json").read_text()) for d in (prior,candidate))
    def rows(x):
        items=x["elements"];out={r["ifc_global_id"]:r for r in items if r["ifc_global_id"] not in RAMP_TARGETS}
        assert len(out)==sum(r["ifc_global_id"] not in RAMP_TARGETS for r in items)
        return out
    assert rows(a)==rows(b),"non-target takeoff rows changed"
    for name in ("recovered_quantities","supplemental_review_quantities"):
        assert a.get(name,[])==b.get(name,[]),"recovery rows changed"
    wall=rows(b)[WALL_GUID]
    assert set(wall["quantities"])=={"Length","Width","NetVolume"}
    assert set(wall["missing_fields"])=={"Height","GrossSideArea","NetSideArea","GrossVolume","GrossFootprintArea"}
    wall_fields={k:v["value"] for k,v in wall["quantities"].items()}
    a,b=(json.loads((d/"colors.json").read_text()) for d in (prior,candidate))
    assert a["native_materials"]==b["native_materials"] and a["model_materials"]==b["model_materials"],"material tables changed"
    # Color report entity_index is the internal model vector index, not IFC
    # GlobalId; the four removed class-specific standard property entities
    # shift eight later entries by exactly -4. Preserve all observable
    # instance identity and material evidence and bind this precise index
    # ledger, rather than dropping entity_index globally.
    expected={"3uvJTzTy95vvWwoLbygO5A":1270,"3uvJTzTy95vvWwoLbygO2m":1262,
        "3uvJTzTy95vvWwoLbygO2o":1258,"3uvJTzTy95vvWwoLbygO2k":1266,
        "3uvJTzTy95vvWwoLbygO5D":1254,"3uvJTzTy95vvWwoLbygO58":1274,
        "3uvJTzTy95vvWwoLbygO56":1278,"3uvJTzTy95vvWwoLbygO2r":1250}
    old,new=rows(a),rows(b)
    assert old.keys()==new.keys()
    moved=set()
    for g in old:
        x,y=old[g],new[g]
        if x==y:continue
        assert g in expected and x["entity_index"]==expected[g] and y["entity_index"]==expected[g]-4
        assert {k:v for k,v in x.items() if k!="entity_index"}=={k:v for k,v in y.items() if k!="entity_index"}
        moved.add(g)
    assert moved==set(expected),"unexpected color index ledger"
    from verify_colors import validate_report,compare_elements
    for report,path in ((a,prior),(b,candidate)):
        _,_,elements,_=validate_report(report)
        counts=compare_elements(elements,ifcopenshell.open(str(path/"model.ifc")),strict=True)
        assert len(elements)==271 and counts["same_guid_class_and_tag"]==271
    return {"non_target_takeoff_rows_exact":True,"recovered_and_supplemental_rows_exact":True,
        "target_wall_qto_prior_fields_exact":wall_fields,
        "target_wall_unqualified_fields_withheld":sorted(wall["missing_fields"]),
        "non_target_color_content_exact":True,"color_internal_index_shift_count":len(moved),
        "color_internal_index_shift":-4,"color_guid_class_tag_census_each":271,
        "color_native_and_model_materials_exact":True,"combined_diagnostics_require_separate_classification_audit":True}


def replay(m):
    # Independently measured current native cut (from 315758 owned 315767)
    # and record box, in model feet. The exact native trim width 9.4816ft,
    # height 10.1706ft and offset .645459ft are not computed from reference.
    _,_,o=anchored(m)
    [r]=o.Representation.Representations; [solid]=r.Items
    assert solid.is_a("IfcExtrudedAreaSolid")
    p=solid.SweptArea;assert p.is_a("IfcRectangleProfileDef")
    assert len(m.get_inverse(solid))==1 and len(m.get_inverse(p))==1
    p.XDim=round(9.48162729658791*0.3048,6)
    solid.Depth=round(10.170603674540686*0.3048,6)
    pt=m.create_entity("IfcCartesianPoint",(0.,0.,round(0.6454591626707753*0.3048,6)))
    solid.Position=m.create_entity("IfcAxis2Placement3D",pt,None,None)

def audit(base,candidate,reference,combined=False):
    bw,bd,bo=anchored(base);cw,cd,co=anchored(candidate);rw,rd,ro=anchored(reference)
    assert co.GlobalId==bo.GlobalId
    if combined:
        graph=combined_difference(base,bo,candidate,co)
    else:
        before,after=exact_other_graph(base,bo),exact_other_graph(candidate,co)
        assert before[0]==after[0], "non-target IFC graph differs"
        graph={"non_target_graph_fingerprints_exact":sum(before[0].values()),
            "exclusive_target_representation_entities_before":before[1],"exclusive_target_representation_entities_after":after[1]}
    s,t=settings(),settings(True)
    cm,rm,bm=measure(s,cw),measure(s,rw),measure(s,bw)
    cg,rg,bg=measure(t,cw),measure(t,rw),measure(t,bw)
    cop,rop=measure(t,co),measure(t,ro)
    assert bm[0]==0 and cm[0]>0 and rm[0]>0
    for a,b in ((cg[1],rg[1]),(cg[1],bg[1]),(cm[1],rm[1]),(cop[1],rop[1])):
        assert np.max(np.abs(a-b))<=TOL
    assert abs(cm[3]-rm[3]) <= 1e-6 and cm[3]>0
    # Unrelated wall geometry exactly preserved after subtraction.
    walls_c={e.GlobalId:e for e in candidate.by_type("IfcWall")}
    walls_b={e.GlobalId:e for e in base.by_type("IfcWall")}
    assert set(walls_c)==set(walls_b) and len(walls_c)==40
    unchanged=0
    for g in walls_b.keys()-{WALL_GUID}:
        a,b=measure(s,walls_b[g]),measure(s,walls_c[g])
        assert a[0]==b[0]
        if a[0]:
            assert np.array_equal(a[1],b[1]) and np.array_equal(a[2],b[2]) and np.array_equal(a[4],b[4])
        unchanged+=1
    return {"source_native_rectangle_m":[2.89,3.1],"source_native_base_m":0.15,
        "wall_triangles_before":bm[0],"wall_triangles_after":cm[0],"wall_triangles_reference":rm[0],
        "gross_wall_bounds_max_delta_m":float(np.max(np.abs(cg[1]-rg[1]))),
        "native_reference_net_wall_volume_m3":rm[3],"candidate_net_wall_volume_m3":cm[3],
        "opening_bounds_max_delta_m":float(np.max(np.abs(cop[1]-rop[1]))),
        "net_wall_bounds_max_delta_m":float(np.max(np.abs(cm[1]-rm[1]))),
        "net_wall_vertex_sets_equal_rounded_1um":bool(np.array_equal(cm[2],rm[2])),
        "other_walls_same_mesh":unchanged,**graph}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("prior",type=Path);p.add_argument("reference",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--candidate",type=Path,help="Actual final converter output directory")
    p.add_argument("--replay",action="store_true",help="Source-backed in-memory replay only")
    p.add_argument("--combined",action="store_true",help="Integrated M22: scope precisely the independently proved ten ramp/landing class/type deltas")
    p.add_argument("--binary",type=Path,help="Hash actual candidate converter")
    p.add_argument("--source-witness",type=Path,help="Bind independent current native cut proof")
    a=p.parse_args();assert a.replay != bool(a.candidate)
    assert sha(a.source)==RVT_SHA and sha(a.reference)==REF_SHA and sha(a.prior/"model.ifc")==BASE_SHA
    base=ifcopenshell.open(str(a.prior/"model.ifc"))
    ref=ifcopenshell.open(str(a.reference))
    candidate=ifcopenshell.open(str((a.candidate or a.prior)/"model.ifc"))
    if a.replay:replay(candidate)
    r=audit(base,candidate,ref,a.combined)
    r.update({"schema_version":1,"actual_candidate_export_verified":not a.replay,
              "in_memory_replay_only":a.replay,"source_sha256":RVT_SHA,"reference_sha256":REF_SHA,"prior_sha256":BASE_SHA})
    if a.candidate:
        r["candidate_sha256"]=sha(a.candidate/"model.ifc")
        r["unchanged_sidecars"]={n:sha(a.prior/n)==sha(a.candidate/n) for n in ("diagnostics.json","takeoff.json","colors.json")}
        if a.combined:r.update(sidecar_combined(a.prior,a.candidate))
        else:assert all(r["unchanged_sidecars"].values())
    if a.binary:r["candidate_binary_sha256"]=sha(a.binary)
    if a.source_witness:
        w=json.loads(a.source_witness.read_text())
        assert w["source_sha256"]==RVT_SHA and w["saved_release"]==2026 and w["exact_current_owner_records"]==3
        assert w["exact_instance_info_pointer"] and w["exact_master_drawn_family_link"] and w["source_closed_rectangle"]
        assert w["source_curves"]==4 and w["source_transform_rigid_identity"]
        assert abs(w["source_cut_width_m"]-2.89)<1e-12 and abs(w["source_cut_height_m"]-3.1)<1e-12 and abs(w["source_cut_base_m"]-.15)<1e-12
        r["independent_source_witness_sha256"]=sha(a.source_witness)
    a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
    print(json.dumps(r,indent=2))
if __name__=="__main__": main()
