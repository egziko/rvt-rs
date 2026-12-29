#!/usr/bin/env python3
"""Read-only comparison of M5 and a pinned upstream build on the same RVT/IFC pair.

Reference quantities are compared by exact IFC GlobalId/class/Qto set and typed
units; candidate-only or reference-unavailable values are never scored as hits.
Public fixture element IDs only appear in the optional local detail report.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

import ifcopenshell

# The script may be run inside a fork's bimcollect directory, or from
# an isolated upstream worktree beside m6-integration.
_here = Path(__file__).resolve().parent
if not (_here / "quantity_oracle.py").exists():
    sys.path.insert(0, str(_here.parent / "m6-integration" / "bimcollect"))
from quantity_oracle import dimensional_qtos, project_units, DIMENSIONS, scale, finite_number
from room_prism_oracle import reference_room_prism_area, _room_body
if not (_here / "room_volume_defect_oracle.py").exists():
    sys.path.insert(0, str(_here / "bimcollect"))
from room_volume_defect_oracle import is_documented_defective_room_gross_volume

WALL = "Qto_WallBaseQuantities"
MEMBER = "Qto_MemberBaseQuantities"
ROOM = "Qto_SpaceBaseQuantities"
FIELDS = {
    "IfcWall": (("Length", WALL), ("GrossFootprintArea", WALL), ("Height", WALL),
                ("GrossSideArea", WALL), ("NetSideArea", WALL), ("GrossVolume", WALL), ("NetVolume", WALL)),
    "IfcMember": (("NetSurfaceArea", MEMBER),),
    "IfcSpace": (("Height", ROOM), ("NetVolume", ROOM), ("GrossVolume", ROOM),
                 ("GrossFloorArea", ROOM), ("NetFloorArea", ROOM), ("GrossCeilingArea", ROOM)),
}

def close(a,b): return finite_number(a) and finite_number(b) and math.isclose(a,b,rel_tol=.01,abs_tol=1e-5)

def classify(cand, ref, key):
    values,units,unres = cand
    rv,ru,rr = ref
    if key in rr: return "reference_unresolved"
    if key in unres: return "candidate_unresolved"
    if key not in rv: return "extra" if key in values else "both_absent"
    if key not in values: return "missing"
    if units[key]!=ru[key]: return "unit_mismatch"
    return "hit" if close(values[key],rv[key]) else "wrong"

def unique_guid_map(m):
    emap = defaultdict(list)
    for ent in m.by_type("IfcProduct"):
        g = getattr(ent, "GlobalId", None)
        if g:
            emap[g].append(ent)
    return {k:v[0] for k,v in emap.items() if len(v) == 1}

def tag(ent):
    return getattr(ent,"Tag",None) or None

def dimension_length(w,u):
    # Only this exact instance pset and a direct IfcLengthMeasure.
    matches=[]
    for rel in getattr(w,"IsDefinedBy",()) or ():
        if not rel.is_a("IfcRelDefinesByProperties"):continue
        q=rel.RelatingPropertyDefinition
        if q.is_a("IfcPropertySet") and q.Name=="Dimensions":
            for p in q.HasProperties:
                if p.is_a("IfcPropertySingleValue") and p.Name=="Length":
                    v=p.NominalValue
                    if v is None or v.is_a() not in ("IfcLengthMeasure","IfcPositiveLengthMeasure"):continue
                    factor=scale(p.Unit or u.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
                    if factor is not None and finite_number(v.wrappedValue):
                        matches.append(v.wrappedValue*factor)
    return matches[0] if len(matches)==1 else None

def axis_length(e,units):
    try:
        shape=e.Representation
        reps=[r for r in shape.Representations if r.RepresentationIdentifier=="Axis"]
        if len(reps)!=1 or len(reps[0].Items)!=1:return None
        item=reps[0].Items[0]
        if not item.is_a("IfcPolyline"):return None
        points=[p.Coordinates for p in item.Points]
        factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
        if factor is None or len(points)<2 or len(points)>256:return None
        if any(len(p) not in (2,3) or not all(finite_number(v) for v in p) for p in points):return None
        if len({len(p) for p in points})!=1:return None
        return sum(math.dist(a,b) for a,b in zip(points,points[1:]))*factor
    except (AttributeError,TypeError,ValueError,RuntimeError):return None

def main():
    p=argparse.ArgumentParser()
    p.add_argument("m5")
    p.add_argument("upstream")
    p.add_argument("reference")
    p.add_argument("--details", type=Path)
    args=p.parse_args()
    ref=ifcopenshell.open(args.reference); m5=ifcopenshell.open(args.m5); up=ifcopenshell.open(args.upstream)
    ru,mu,uu=map(project_units,(ref,m5,up))
    mm,um=map(unique_guid_map,(m5,up))
    rows=defaultdict(list)
    matched=Counter(); room_controls=[]
    used_ref=set()
    for ent in ref.by_type("IfcProduct"):
        klass=ent.is_a()
        if klass not in FIELDS:continue
        if klass=="IfcMember" and getattr(ent,"PredefinedType",None)!="MULLION":continue
        guid=ent.GlobalId
        if guid in used_ref:raise ValueError("duplicate reference GUID")
        used_ref.add(guid)
        old,new=mm.get(guid),um.get(guid)
        if old is None or new is None or old.is_a()!=klass or new.is_a()!=klass:
            matched[klass+":identity_or_class_mismatch"]+=1
            continue
        matched[klass+":exact_guid_class"]+=1
        rb=dimensional_qtos(ent,ru,reference=True)
        ob=dimensional_qtos(old,mu); nb=dimensional_qtos(new,uu)
        defective_gross = is_documented_defective_room_gross_volume(ref,ent,(ROOM,"GrossVolume"),ru)
        for name,group in FIELDS[klass]:
            key=(group,name)
            before,after=classify(ob,rb,key),classify(nb,rb,key)
            if defective_gross and key==(ROOM,"GrossVolume"):
                before=after="reference_defective_gross_volume"
            if before=="both_absent" and after=="both_absent":continue
            values={"m5":ob[0].get(key),"upstream":nb[0].get(key),"reference":rb[0].get(key)}
            row={"guid":guid,"tag":tag(ent),"m5":before,"upstream":after,"values":values}
            if klass=="IfcWall" and name=="Length":
                row["axis"]={"reference":axis_length(ent,ru),"m5":axis_length(old,mu),"upstream":axis_length(new,uu)}
                row["upstream_native_dimensions_length"]=dimension_length(new,uu)
            rows[f"{klass}.{name}"].append(row)
        if klass=="IfcSpace":
            area=reference_room_prism_area(ent,ru)
            body=_room_body(ent)
            factor=scale(ru.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
            if area is not None and body is not None and factor is not None:
                h=body.Depth*factor; v=area*h
                room_controls.append({"guid":guid,"reference_profile_area_m2":area,"reference_extrusion_depth_m":h,
                    "reference_body_volume_m3":v,"reference_explicit_net_m3":rb[0].get((ROOM,"NetVolume")),
                    "reference_explicit_height_m":rb[0].get((ROOM,"Height")),
                    "reference_explicit_gross_m3":rb[0].get((ROOM,"GrossVolume")),
                    "m5_net_m3":ob[0].get((ROOM,"NetVolume")),"upstream_net_m3":nb[0].get((ROOM,"NetVolume")),
                    "m5_height_m":ob[0].get((ROOM,"Height")),"upstream_height_m":nb[0].get((ROOM,"Height")),
                    "m5_geometry_volume_hit":close(ob[0].get((ROOM,"NetVolume")),v),
                    "upstream_geometry_volume_hit":close(nb[0].get((ROOM,"NetVolume")),v)})
    summary={"identity":dict(matched),"fields":{}}
    for key, rs in sorted(rows.items()):
        changes=Counter(f"{r['m5']}→{r['upstream']}" for r in rs)
        d={"transitions":dict(changes),
           "existing_m5_verified_lost_or_wrong":sum(r["m5"]=="hit" and r["upstream"]!="hit" for r in rs),
           "existing_m5_value_changed":sum(r["values"]["m5"] is not None and (r["values"]["upstream"] is None or
               not math.isclose(r["values"]["m5"],r["values"]["upstream"],rel_tol=1e-8,abs_tol=1e-7)) for r in rs),
           "verified_new":changes["missing→hit"],
           "unverified_or_wrong_new":sum(r["values"]["m5"] is None and r["values"]["upstream"] is not None and r["upstream"]!="hit" for r in rs)}
        if key=="IfcWall.Length":
            def dim_hit(r):
                return close(r["upstream_native_dimensions_length"],r["values"]["reference"])
            d["upstream_wrong_qto_but_dimensions_agrees"]=sum(r["upstream"]=="wrong" and dim_hit(r) for r in rs)
            d["m5_missing_upstream_dimensions_agrees"]=sum(r["m5"]=="missing" and dim_hit(r) for r in rs)
            d["upstream_wrong_qto_but_axis_agrees"]=sum(r["upstream"]=="wrong" and close(r["values"]["upstream"],r["axis"]["reference"]) for r in rs)
        summary["fields"][key]=d
    summary["room_controls"]={
        "prism_reference_geometries":len(room_controls),
        "m5_net_body_verified":sum(r["m5_geometry_volume_hit"] for r in room_controls),
        "upstream_net_body_verified":sum(r["upstream_geometry_volume_hit"] for r in room_controls),
        "new_geometry_only_net_verified":sum(r["m5_net_m3"] is None and r["reference_explicit_net_m3"] is None and r["upstream_geometry_volume_hit"] for r in room_controls),
        "gross_1000x_actual_body_with_no_explicit_net":sum(r["reference_explicit_net_m3"] is None and close(r["reference_explicit_gross_m3"],r["reference_body_volume_m3"]*1000) for r in room_controls)}
    if args.details:args.details.write_text(json.dumps({"comparisons":rows,"room_controls":room_controls},indent=2)+"\n")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
