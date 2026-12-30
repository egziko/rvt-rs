#!/usr/bin/env python3
"""Independent pre-candidate approval assembly from exact pinned 2022 pairs.

No candidate artifact is accepted as an input. Wall heights require native
reference direct sweep proof; room fields require the previous review proof
and exact native reference room prisms; openings require independently
captured current raw owner/type/variant census, existing safe cut and overall
dimensions, and exact unique native reference Qto. Area remains refused.
Outputs only public pinned fixture IDs, field and method keys.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import ifcopenshell
from audit_m13_wall_2022 import fixture_reference,QTO as WALL_QTO,METHOD as WALL_METHOD
from audit_m13_legacy_room_quantities import check as room_check
from run_m13_quantity_regression import room_approvals
from audit_m13_legacy_openings import PINS as OPEN_PINS, check_pin, openings,witness,positive_id,type_id,close,DIMS,CLASSES,METHOD_D,FT,require
from quantity_oracle import dimensional_qtos,project_units

KEYS=("ifc_global_id","element_id","qto_set","field","method")

def opening_approvals(case,source,reference,prior,census_path):
    release,n,rvt_pin,ifc_pin=OPEN_PINS[case]
    require(release==2022,"wrong opening scope")
    check_pin(source,rvt_pin);check_pin(reference,ifc_pin)
    census=json.loads(Path(census_path).read_text())
    pre=json.loads((prior/"takeoff.json").read_text())
    b,r=map(lambda p:ifcopenshell.open(str(p)),(prior/"model.ifc",reference))
    B,R=map(openings,(b,r))
    rows={x["ifc_global_id"]:x for x in pre["elements"] if x["ifc_class"] in CLASSES}
    require(B.keys()==R.keys()==rows.keys() and len(B)==n,"Native opening identity coverage drift")
    require(sorted(positive_id(x["element_id"]) for x in rows.values())==census.get("requested_ids"),"Raw source selection drift")
    bu,ru=map(project_units,(b,r))
    approvals=[]
    for guid,e in B.items():
        old,ref=rows[guid],R[guid]
        id=positive_id(old["element_id"]);qto=CLASSES[old["ifc_class"]]
        require(str(id)==e.Tag==ref.Tag and e.is_a()==ref.is_a(),"Opening reference occurrence identity drift")
        feet,master,drawn=witness(census,id,type_id(e),release)
        require(type_id(ref) in (master,drawn),"Native reference master/drawn type drift")
        ds={k:v*FT for k,v in feet.items()}
        params={p["field"]:p for p in old.get("native_dimension_parameters",[])}
        require(len(params)==len(old["native_dimension_parameters"])==2 and set(params)==set(DIMS),"Prior raw dimensions incomplete")
        for f,p in params.items():
            require(p["identity_basis"]=="native_and_model_type_id" and p["source_class"]=="FamilySymbol" and p["source_element_id"]==master and p["level"]=="type" and p["parameter_id"]==DIMS[f] and p["raw_value_feet"]==feet[f] and p["quantity"]["unit"]=="m" and close(p["quantity"]["value"],ds[f],1e-12),"Prior raw type provenance drift")
            for name,source_name in (("opening_profile_","decoded_cut_loop"),("ifc_overall_","exported_ifc_overall_dimensions")):
                matches=[a for a in old["review_alternatives"] if a["name"]==name+f.lower()]
                require(len(matches)==1 and matches[0]["candidate_for"]==f and matches[0]["review_required"] and matches[0]["quantity"]["source"]==source_name and matches[0]["quantity"]["unit"]=="m" and close(matches[0]["quantity"]["value"],ds[f]),"Prior cut or overall disagreement")
        oldq,oldu,oldbad=dimensional_qtos(e,bu)
        refq,refu,refbad=dimensional_qtos(ref,ru,reference=True)
        require({"Width","Height","Area"}<=set(old["missing_fields"]) and all((qto,f) not in oldq and (qto,f) not in oldbad for f in ("Width","Height","Area")),"Opening quantity not genuinely missing")
        for f in DIMS:
            require((qto,f) not in refbad and close(refq.get((qto,f)),ds[f]) and refu[(qto,f)]=="m","Native reference Qto mismatch")
            approvals.append(dict(zip(KEYS,(guid,str(id),qto,f,METHOD_D))))
        require((qto,"Area") not in refbad and refu.get((qto,"Area"))=="m2" and not close(refq.get((qto,"Area")),ds["Width"]*ds["Height"]),"2022 Area negative control no longer differs")
    return approvals

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixtures",type=Path)
    p.add_argument("prior_root",type=Path)
    p.add_argument("opening_census_root",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--canonical-other",type=Path)
    a=p.parse_args(); allok={}
    for case,fixture in (("house22","rvt-holdout-2022"),("office22","rvt-holdout-office-2022")):
        src=a.fixtures/(fixture+".rvt");ref=a.fixtures/(fixture+".ifc");prior=a.prior_root/case
        _,_,wall,_=fixture_reference(fixture,src,prior,ref)
        wall_keys=[dict(zip(KEYS,(guid,tag,WALL_QTO,"Height",WALL_METHOD))) for guid,(tag,_,_) in wall.items()]
        old=json.loads((prior/"takeoff.json").read_text())
        room_check(case,a.fixtures,prior)
        room_keys=[dict(zip(KEYS,row)) for row in room_approvals(old)]
        openings_keys=opening_approvals(case,src,ref,prior,a.opening_census_root/(case+"-census.json"))
        keys=sorted(wall_keys+room_keys+openings_keys,key=lambda row:tuple(row[k] for k in KEYS))
        require(len({tuple(row[k] for k in KEYS) for row in keys})==len(keys),"Duplicate lane approvals")
        allok[fixture]=keys
        if case=="house22" and a.canonical_other:
            a.canonical_other.write_text(json.dumps({fixture:sorted(wall_keys+openings_keys,key=lambda row:tuple(row[k] for k in KEYS))},indent=2)+"\n")
    a.output.write_text(json.dumps(allok,indent=2)+"\n")
    print(json.dumps({k:len(v) for k,v in allok.items()}))
if __name__=="__main__":
    main()
