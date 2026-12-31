#!/usr/bin/env python3
"""Independent full-IFC graph A/B gate for M22 property-only backports.

Reject extra/changed/missing properties, ambiguous ownership and every
unrelated forward graph delta. Any added property leaf must be exclusively
owned by an existing occurrence property set that is not shared.
This is an output-semantic regression, not a native geometry certificate.
"""
from __future__ import annotations
import argparse
from collections import Counter
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import ifcopenshell

PINS = {
    "area19": ("3f6ec9f4650766b84c99c8d36db54b79d35ee3e570016a64461b2859cceff7f8", 15622144),
    "area22": ("430176be888c85e1af36e4477cde23b73dc83f70ea48315a52e3ab93083fefe6", 16330752),
    "area24": ("ff791052979d8f0acd51c35da1f9976f3357c10495b96fa322dca7555dfe5afc", 17039360),
    "beam23": ("091ba54f47a2a84b45f925715ef4f4e3f910a16345b7d370150388cdd23c5391", 6344704),
    "beam24": ("aab838f861e0473be1cbb00e3ec57a20bc53fc16e1cec4c5d049bb401fcc616e", 6602752),
}
AREA_CROSS_SAVE_IFC = ("9440a72eb2d27e3ba9edeafdcdfb71945e6baec56d5b09211bcde743de7fe0a5", 42831859)
BEAM_REASONS = {
    "open_mesh_does_not_cover_the_beam",
    "sloped_beam_with_a_curved_face_cut_at_a_slant",
    "beam_not_compared_with_its_mesh",
    "element_id_shared",
    "no_saved_graphics",
    "no_saved_mesh",
    "no_triangles",
}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def pin(path, expected):
    require((digest(path), path.stat().st_size) == expected, "input pin mismatch")

def pset_values(model, owners):
    result = {}
    for e in model.by_type("IfcRelDefinesByProperties"):
        pset = e.RelatingPropertyDefinition
        if not pset.is_a("IfcPropertySet"):
            continue
        for obj in e.RelatedObjects:
            if not owners(obj, pset):
                continue
            key = (obj.GlobalId, pset.Name)
            require(key not in result, "duplicate occurrence pset")
            props = {}
            for prop in pset.HasProperties:
                require(prop.Name not in props, "duplicate property name")
                props[prop.Name] = prop
            result[key] = (obj, pset, e, props)
    return result

def prop_value(prop):
    require(prop.is_a("IfcPropertySingleValue") and prop.NominalValue is not None
            and prop.Unit is None, "invalid property leaf")
    return (prop.NominalValue.is_a(), prop.NominalValue.wrappedValue)

def canonical_graph(model, omit):
    active = set()
    @lru_cache(None)
    def rec(eid):
        require(eid not in active, "cycle in forward graph")
        active.add(eid)
        try:
            e = model.by_id(eid)
            values = []
            for i, v in enumerate(e):
                if eid in omit and e.attribute_name(i) == "HasProperties":
                    v = tuple(p for p in v if p.id() != omit[eid])
                    require(bool(v), "would remove whole property set")
                values.append(value(v))
            return hashlib.sha256(json.dumps([e.is_a(),values],separators=(",",":"),allow_nan=False).encode()).hexdigest()
        finally:
            active.remove(eid)
    skipped=set(omit.values())
    def value(v):
        if isinstance(v, ifcopenshell.entity_instance):
            require(v.id() not in skipped,"new property referenced outside owner")
            return ("entity",rec(v.id())) if v.id() else ("typed",v.is_a(),value(v.wrappedValue))
        if isinstance(v,(list,tuple)):
            return tuple(value(x) for x in v)
        return v
    return Counter(rec(e.id()) for e in model if e.id() not in skipped)

def audit(baseline, candidate, kind, reference=None, expected_count=None):
    require(baseline.schema == candidate.schema == "IFC4", "unexpected schema")
    is_area=kind=="area"
    def relevant(e,p):
        return (e.is_a("IfcSpace") and p.Name=="Pset_SpaceCommon") if is_area else (e.is_a() in ("IfcBeam","IfcMember") and p.Name=="RvtElementRecordGeometry")
    name="IsExternal" if is_area else "SavedMeshRefusal"
    b,c=(pset_values(m,relevant) for m in (baseline,candidate))
    require(b.keys()==c.keys(),"occurrence property set identity drift")
    omit={};new=set();area_values={}
    for key,(obj,pset,rel,props) in c.items():
        old=b[key][3]
        require(obj.is_a()==b[key][0].is_a(),"property owner class drift")
        require(set(old)<=set(props),"missing existing property")
        extra=set(props)-set(old)
        require(extra<=({name}),"unexpected new property")
        if is_area and name in props:
            value=prop_value(props[name]);require(value[0]=="IfcBoolean","wrong IsExternal type")
            area_values[key[0]]=value[1]
        if not extra:
            continue
        prop=props[name]
        require(len(rel.RelatedObjects)==1 and {x.id() for x in candidate.get_inverse(pset)}=={rel.id()},
                "shared pset or multiple occurrence relation")
        require({x.id() for x in candidate.get_inverse(prop)}=={pset.id()},"shared leaf")
        v=prop_value(prop)
        if is_area:
            require(v==("IfcBoolean",False),"unproven additional IsExternal")
            require(obj.is_a()=="IfcSpace","wrong new owner")
        else:
            require("BodySource" in props and prop_value(props["BodySource"])[1]=="partition_beam_axis",
                    "refusal applies to non-axis body")
            require(v[0]=="IfcText" and isinstance(v[1],str) and
                    (v[1] in BEAM_REASONS or v[1].startswith(("partial:","not_a_candidate:","not_offered:"))),
                    "unknown refusal label")
        require(pset.id() not in omit,"duplicate pset omitted")
        omit[pset.id()]=prop.id()
        new.add(obj.GlobalId)
    require(len(new)==len(omit),"unexpected repeated owner")
    if expected_count is not None:
        require(len(new)==expected_count,"unexpected new count")
    require(canonical_graph(candidate,omit)==canonical_graph(baseline,{}),
            "IFC graph differs beyond expected new property leaves")
    if is_area:
        require(len(area_values)==116 and all(v is False for v in area_values.values()),"unexpected complete area/room census")
        if reference is not None:
            require(reference.schema=="IFC2X3","unexpected cross-save reference schema")
            r={e.GlobalId for e in reference.by_type("IfcSpace")
                if e.InteriorOrExteriorSpace=="INTERNAL"}
            require(len(r)==116 and set(area_values)==r,"cross-save native space identity mismatch")
    return {"kind":kind,"new_property_leaves":len(omit),"graph_exact_after_removal":True,
            "cross_save_reference_checked": reference is not None}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("case",choices=PINS)
    p.add_argument("rvt",type=Path)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--cross-save-reference",type=Path)
    p.add_argument("--expected-count",type=int)
    a=p.parse_args()
    pin(a.rvt,PINS[a.case])
    is_area=a.case.startswith("area")
    require(not is_area or a.cross_save_reference is not None,"area needs pinned cross-save reference")
    require(is_area or a.cross_save_reference is None,"beam has no source-matched property oracle")
    r=None
    if a.cross_save_reference:
        pin(a.cross_save_reference,AREA_CROSS_SAVE_IFC)
        r=ifcopenshell.open(str(a.cross_save_reference))
    require(is_area or (a.expected_count is not None and a.expected_count >= 0),"beam backport needs an explicit expected property delta")
    expected={"area19":25,"area22":25,"area24":0}.get(a.case,a.expected_count)
    result=audit(*(ifcopenshell.open(str(d/"model.ifc")) for d in (a.baseline,a.candidate)),
                 "area" if is_area else "beam",r,expected)
    for n in ("takeoff.json","colors.json"):
        require(digest(a.baseline/n)==digest(a.candidate/n),f"unrelated {n} drift")
    result.update(case=a.case,sidecars_takeoff_colors_exact=True)
    print(json.dumps(result,sort_keys=True))

if __name__ == "__main__":
    main()
