#!/usr/bin/env python3
"""Independent A/B gate for both M22 property-only backports in one binary.

Verify all preexisting IFC forward graph values, every recovery sidecar, and
the exact diagnostics change allowed by the two property additions. The
reference is a cross-save IFC2X3 identity/IsExternal witness, not a same-save
truth oracle. Beam annotation reports the old comparison refusal, not physical
accuracy; the original upstream count is compared separately, not forced.
"""
from __future__ import annotations
import argparse, copy, json
from collections import Counter
from pathlib import Path
import ifcopenshell
from audit_m22_property_recovery import (
    AREA_CROSS_SAVE_IFC, BEAM_REASONS, PINS, canonical_graph, digest, pin,
    prop_value, pset_values, require,
)

EXPECTED_AREAS={"area19":25,"area22":25,"area24":0,"beam23":0,"beam24":0}

def combined_graph(b,c,expected_area,reference=None):
    require(b.schema==c.schema=="IFC4","unexpected schema")
    def area(o,p):
        return o.is_a("IfcSpace") and p.Name=="Pset_SpaceCommon"
    def beam(o,p):
        return o.is_a() in ("IfcBeam","IfcMember") and p.Name=="RvtElementRecordGeometry"
    omit={}; area_rows={}; beam_new=Counter(); decisions=Counter()
    actual_area=0; prior_area=0; beam_axis_count=0
    for kind,relevant,name in (("area",area,"IsExternal"),("beam",beam,"SavedMeshRefusal")):
        br,cr=(pset_values(m,relevant) for m in (b,c))
        require(br.keys()==cr.keys(),"occurrence pset identity drift: "+kind)
        for key,(obj,pset,rel,props) in cr.items():
            old_obj,old_pset,old_rel,old=br[key]
            require(obj.is_a()==old_obj.is_a(),"property owner class drift")
            require(set(old)<=set(props),"existing property missing")
            extra=set(props)-set(old)
            require(extra<={name},"unexpected new property")
            if kind=="area" and name in props:
                val=prop_value(props[name])
                require(val[0]=="IfcBoolean","non Boolean IsExternal")
                area_rows[key[0]]=val[1]
                prior_area+=name in old
            if kind=="beam" and "BodySource" in props:
                beam_axis_count+=prop_value(props["BodySource"])[1]=="partition_beam_axis"
            if not extra: continue
            require(pset.id() not in omit,"ambiguous pset omitted")
            prop=props[name]
            require(len(rel.RelatedObjects)==1 and {x.id() for x in c.get_inverse(pset)}=={rel.id()},
                    "unproven property-set ownership")
            require({x.id() for x in c.get_inverse(prop)}=={pset.id()},"shared new property")
            val=prop_value(prop)
            if kind=="area":
                require(val==("IfcBoolean",False),"unsupported newly external area")
                actual_area+=1
            else:
                require("BodySource" in props and prop_value(props["BodySource"])==("IfcText","partition_beam_axis"),
                        "refusal on non-axis body")
                require(val[0]=="IfcText" and isinstance(val[1],str) and
                        (val[1] in BEAM_REASONS or val[1].startswith(("partial:","not_a_candidate:","not_offered:"))),
                        "unknown beam refusal")
                beam_new[val[1]]+=1
                require(obj.Tag is not None and str(obj.Tag).isdigit(),"no numeric beam owner tag")
                decisions[(int(obj.Tag),obj.is_a().upper(),val[1])]+=1
            omit[pset.id()]=prop.id()
    require(actual_area==expected_area,"unexpected added area count")
    require(canonical_graph(c,omit)==canonical_graph(b,{}),"IFC graph delta beyond approved new leaves")
    if reference is not None:
        require(reference.schema=="IFC2X3","cross-save reference not IFC2X3")
        native={e.GlobalId for e in reference.by_type("IfcSpace") if e.InteriorOrExteriorSpace=="INTERNAL"}
        require(len(native)==116 and set(area_rows)==native and all(v is False for v in area_rows.values()),
                "wrong complete cross-save area/room census")
        require(prior_area==116-expected_area,"unexpected baseline area census")
    return {"added_area_isexternal":actual_area,"full_internal_reference_census":reference is not None,
            "new_beam_refusal_reasons":dict(sorted(beam_new.items())),
            "new_beam_refusals":sum(beam_new.values()),"candidate_axis_beams_or_framing_members":beam_axis_count,
            "full_forward_graph_exact":True,"prior_area_isexternal":prior_area}, decisions

def diag_expected(b,c,report,decisions):
    expected=copy.deepcopy(b)
    count=report["added_area_isexternal"]
    new_reasons=Counter(report["new_beam_refusal_reasons"])
    expected["decoded"]["parameter_value_count"]+=count
    # RvtElementRecordGeometry is not Pset_*; beam reason leaves do not
    # change the standardized Pset value count. Verify exact other keys.
    exp_saved=Counter(expected["exported"]["saved_mesh_refusals"])
    exp_saved.update(new_reasons)
    expected["exported"]["saved_mesh_refusals"]=dict(exp_saved)
    n=sum(new_reasons.values())
    old_dec=expected.pop("export_decisions"); new_dec=c["export_decisions"]
    e_new=Counter(json.dumps(x,sort_keys=True,separators=(",",":")) for x in new_dec["entries"])
    e_old=Counter(json.dumps(x,sort_keys=True,separators=(",",":")) for x in old_dec["entries"])
    require(not (e_old-e_new),"existing export decision entry changed or dropped")
    new_entries=e_new-e_old
    got=Counter()
    for line,num in new_entries.items():
        x=json.loads(line)
        require(x.get("stage")=="body_left_as_box" and x.get("reason")=="saved_mesh_not_used",
                "unexpected new decision stage/reason")
        got[(x.get("element_id"),x.get("class"),x.get("detail"))]+=num
    require(got==decisions,"IFC beam property vs diagnostics decision owner disagreement")
    exp_dec=copy.deepcopy(old_dec)
    exp_dec.pop("entries")
    final_dec=copy.deepcopy(new_dec);final_dec.pop("entries")
    if n:
        r=exp_dec["reasons"].setdefault("saved_mesh_not_used",{"stage":"body_left_as_box","total":0,"recorded":0,"dropped":0})
        require(r["dropped"]==0 and r["recorded"]+n<=exp_dec["cap_per_reason"],
                "beam diagnostics capped: cannot establish exact census")
        r["total"]+=n;r["recorded"]+=n
    require(exp_dec==final_dec,"export decision aggregate drift")
    stripped=copy.deepcopy(c);stripped.pop("export_decisions")
    require(expected==stripped,"diagnostics drift beyond exact property count and refusal entries")
    return True

def main():
    p=argparse.ArgumentParser()
    p.add_argument("case",choices=PINS)
    p.add_argument("rvt",type=Path)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--cross-save-reference",type=Path)
    a=p.parse_args();pin(a.rvt,PINS[a.case])
    area=a.case.startswith("area")
    require(area==(a.cross_save_reference is not None),"exact reference only on area cases")
    ref=None
    if area:pin(a.cross_save_reference,AREA_CROSS_SAVE_IFC);ref=ifcopenshell.open(str(a.cross_save_reference))
    b,c=(ifcopenshell.open(str(p/"model.ifc")) for p in (a.baseline,a.candidate))
    report,decisions=combined_graph(b,c,EXPECTED_AREAS[a.case],ref)
    for n in ("takeoff.json","colors.json"):
        require(digest(a.baseline/n)==digest(a.candidate/n),"unrelated sidecar drift: "+n)
    report["takeoff_and_colors_byte_exact"]=True
    d0,d1=(json.loads((p/"diagnostics.json").read_text()) for p in (a.baseline,a.candidate))
    report["diagnostics_exact_approved_delta"]=diag_expected(d0,d1,report,decisions)
    report["case"]=a.case
    report["input_sha256"]=PINS[a.case][0]
    report["artifact_sha256"]={n:{"baseline":digest(a.baseline/n),"candidate":digest(a.candidate/n)} for n in ("model.ifc","diagnostics.json","takeoff.json","colors.json")}
    if not area:
        report["upstream_open_mesh_refusal_expected"]=14
        report["upstream_open_mesh_count_matches"]=report["new_beam_refusal_reasons"].get("open_mesh_does_not_cover_the_beam",0)==14
    print(json.dumps(report,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
