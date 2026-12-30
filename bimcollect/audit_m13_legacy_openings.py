#!/usr/bin/env python3
"""Local-only 2020/2022 exact same-save opening-Qto audit.

The three original source/reference pairs are independently pinned. This
oracle verifies only openings, allowing unrelated independently reviewed M13
wall/room/geometry deltas in the same conversion. Never prints source IDs or
values. Native source values are independently checked before candidate rows
are examined; no dimension is substituted from IFC Overall or cut bounds.
"""
import argparse, collections, hashlib, json, math
from pathlib import Path
from audit_m11_opening_dimensions import dimension_state, positive_id, record_for, type_id
from quantity_oracle import dimensional_qtos, project_units

PINS={
 "re612":(2020,4,(856064,"81d04048a8cb4a903d33fa8cf15cafbafd84fe03b7b525004c375efbe94eb90d"),(47169,"047dee718cb28bcb7cd186d3399331045e8f0f78515021b88d79d8220d2b1aa3")),
 "house22":(2022,15,(9846784,"59216547964bf69855fb14260cd52fa41c2d0e2ffba63c96ec4ca33d2307788f"),(435863,"7d0a01d7258256977aa95726a07b48c971ff4d0fc01d2049e6e9129e5ba33be5")),
 "office22":(2022,14,(9764864,"1b421b8b717a030acb5eef600191b62d1bcbc9eae2f095c4193e2ba78f2c639e"),(343992,"3a2057868fbdc10463ce4661ed78ce03b925e6b80cc614538feba48c89f9bb64")),
}
# Exact paired artifacts under the two different canonical test invocations:
# Both use property sets. RE612 additionally uses provenance, export decisions
# and colors; Frigento uses the historical 25-pair public gate command without
# those additional options.
# Compare each final candidate to its own like-for-like M12 prior.
CONTROL_PINS={
 "re612":{
  "model.ifc":"27e450f2f23004d763392fb2b61b6eb2c114b3cf373aea9ef98f9b6caf5d2c6f",
  "takeoff.json":"cea0d63c59e3bbffa3f856ab78846f325f86699c4e353df350eb6f2094a26996",
  "diagnostics.json":"91b3ab8b00b7cedc3e333be7917d850d4a82cc988a33c9801f7a5a81643f8c05",
  "colors.json":"0c0e9c720a2b94d9965af2d89075ed290db34b39f481785dedbf5f9ad09b361f"},
 "frigento":{
  "model.ifc":"fb05aade37ff247aeb175daf383ebf45fee6643fa52de06e8613c7d54ebb20bb",
  "takeoff.json":"877dc4c2078b946b934986e85002c5b34c8f9cfe6e70324518d5132cdc556290",
  "diagnostics.json":"3d0551dd9c0ff719c3c885a6eb4aa55a4687aedfde1e7b2a5cb23b18f67d2f59"},
}
FRIGENTO_RVT=(10780672,"e5b53d3d2832f0d6f3f63d54c84d406997b60ef340e0343689e488e2419069d9")
FRIGENTO_IFC=(2244047,"f40710decb2cb893f5ffac5366863124a08eba1d6f55eab1b2e2384691624845")
FT=.3048
METHOD_D="native_legacy_opening_type_and_cut_nominal_dimension"
METHOD_A="native_2020_opening_type_and_cut_nominal_rectangle"
DIMS={"Width":-1001301,"Height":-1001300}
CLASSES={"IFCDOOR":"Qto_DoorBaseQuantities","IFCWINDOW":"Qto_WindowBaseQuantities"}
def require(p, msg):
    if not p: raise ValueError(msg)
def close(a,b,tol=1e-8):
    return type(a) in (int,float) and type(b) in (int,float) and a>0 and b>0 and math.isclose(a,b,abs_tol=tol,rel_tol=tol)
def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def load(path):return json.loads(Path(path).read_text())
def check_pin(path,expected):
    require((Path(path).stat().st_size,digest(path))==expected,"source/reference pin mismatch")
def witness(census,id,model_type,release):
    require((census.get("schema_version"),census.get("read_complete"),census.get("saved_release"),census.get("layout_release"),census.get("exact_legacy_opening_scope"))==(1,True,release,release,True),"source census release or completeness")
    instance=record_for(census,id,"FamilyInstance")
    require(instance is not None,"current occurrence raw owner absent")
    master=positive_id(instance.get("native_master_symbol_id"));drawn=positive_id(instance.get("native_drawn_symbol_id"))
    require(master and drawn and len({id,master,drawn})==3 and master==model_type,"native type/variant identity mismatch")
    m=record_for(census,master,"FamilySymbol");d=record_for(census,drawn,"FamilySymbol")
    require(m is not None and d is not None,"missing exact current symbol owner")
    family=positive_id(m.get("native_symbol_family_id"))
    require(family and family==positive_id(d.get("native_symbol_family_id")) and master==positive_id(d.get("native_symbol_master_id")),"native same-family alias identity mismatch")
    ds={}
    for field in DIMS:
        require(dimension_state(instance,field)==("absent",None),"occurrence width/height raw slot not proven absent")
        state,value=dimension_state(m,field)
        require(state=="unique_owner_family_double","master width/height not unique raw Double")
        dstate,dvalue=dimension_state(d,field)
        require(dstate=="unique_owner_family_double" and value==dvalue,"drawn symbol contradiction or absent own value")
        ds[field]=value
    return ds,master,drawn

def openings(model):
    rows=[e for typ in ("IfcDoor","IfcWindow") for e in model.by_type(typ)]
    result={e.GlobalId:e for e in rows}
    require(len(result)==len(rows) and len(set(e.Tag for e in rows))==len(rows),"duplicate opening GUID or Revit tag")
    return result
def check_2020_artifacts(case, prior_dir, candidate_dir):
    for artifact, pin in CONTROL_PINS[case].items():
        prior=Path(prior_dir)/artifact; candidate=Path(candidate_dir)/artifact
        require(prior.is_file() and candidate.is_file() and digest(prior)==pin,
                "canonical actual M12 2020 artifact pin mismatch")
        require(digest(candidate)==pin,"2020 candidate artifact changed")
    for directory in (prior_dir,candidate_dir):
        report=load(Path(directory)/"takeoff.json")
        require(not any(row["method"].startswith(("native_legacy_opening","native_2020_opening"))
                        for row in report.get("recovered_quantities",[])),
                "2020 unverified standard quantities leaked")
    return len(CONTROL_PINS[case])

def audit_frigento(source,reference,prior_dir,candidate_dir):
    import ifcopenshell
    check_pin(source,FRIGENTO_RVT); check_pin(reference,FRIGENTO_IFC)
    ref=ifcopenshell.open(str(reference))
    require(ref.schema=="IFC4" and len(openings(ref))==56
            and len(ref.by_type("IfcElementQuantity"))==0,
            "Frigento native no-quantity negative fixture drift")
    number=check_2020_artifacts("frigento",prior_dir,candidate_dir)
    return {"case":"frigento","native_quantity_sets":0,"native_openings":56,
            "unchanged_canonical_artifacts":number,"new_standard_qto_fields":0,
            "first_candidate_unverified_fields_not_shipped":111}

def audit(case,source,reference,prior_dir,candidate_dir,census_path):
    import ifcopenshell
    release,n,rvt_pin,ifc_pin=PINS[case]
    check_pin(source,rvt_pin);check_pin(reference,ifc_pin)
    prior_dir,candidate_dir=map(Path,(prior_dir,candidate_dir));census=load(census_path)
    b,c,r=[ifcopenshell.open(str(p)) for p in (prior_dir/"model.ifc",candidate_dir/"model.ifc",reference)]
    require(b.schema==c.schema==r.schema=="IFC4","unexpected IFC schema")
    B,C,R=map(openings,(b,c,r));require(B.keys()==C.keys()==R.keys() and len(B)==n,"opening identity coverage drift")
    bp,cp=map(load,(prior_dir/"takeoff.json",candidate_dir/"takeoff.json"))
    rows={x["ifc_global_id"]:x for x in bp["elements"] if x["ifc_class"] in CLASSES}
    after={x["ifc_global_id"]:x for x in cp["elements"] if x["ifc_class"] in CLASSES}
    require(rows.keys()==after.keys()==B.keys(),"takeoff opening coverage drift")
    require(sorted(positive_id(x["element_id"]) for x in rows.values())==census.get("requested_ids"),"source census selection drift")
    units=[project_units(f) for f in (b,c,r)]
    required_old={"Width","Height","Area"}
    expected={}
    mismatching_area=0
    for guid,e in B.items():
        old=rows[guid];new=after[guid];candidate=C[guid];ref=R[guid]
        id=positive_id(old["element_id"]);qto=CLASSES[old["ifc_class"]]
        require(str(id)==e.Tag==candidate.Tag==ref.Tag and e.is_a()==candidate.is_a()==ref.is_a() and type_id(e)==type_id(candidate),"opening occurrence/type identity drift")
        feet,master,drawn=witness(census,id,type_id(e),release)
        require(type_id(ref) in (master,drawn),"native reference type is not this exact master/drawn symbol")
        ds={k:v*FT for k,v in feet.items()};ds["Area"]=ds["Width"]*ds["Height"]
        params={p["field"]:p for p in old.get("native_dimension_parameters",[])}
        require(len(params)==len(old["native_dimension_parameters"])==2 and set(params)==set(DIMS),"prior raw dimension coverage drift")
        for field,p in params.items():
            require(p["identity_basis"]=="native_and_model_type_id" and p["source_class"]=="FamilySymbol" and p["source_element_id"]==master and p["level"]=="type" and p["parameter_id"]==DIMS[field] and p["raw_value_feet"]==feet[field] and p["quantity"]["unit"]=="m" and close(p["quantity"]["value"],ds[field],1e-12),"prior native raw provenance/value drift")
            for name,source_name in (("opening_profile_","decoded_cut_loop"),("ifc_overall_","exported_ifc_overall_dimensions")):
                matches=[a for a in old["review_alternatives"] if a["name"]==name+field.lower()]
                require(len(matches)==1 and matches[0]["candidate_for"]==field and matches[0]["review_required"] and matches[0]["quantity"]["source"]==source_name and matches[0]["quantity"]["unit"]=="m" and close(matches[0]["quantity"]["value"],ds[field]),"prior cut or overall disagreement")
        oldq,oldu,oldbad=dimensional_qtos(e,units[0]);newq,newu,newbad=dimensional_qtos(candidate,units[1]);refq,refu,refbad=dimensional_qtos(ref,units[2])
        require(required_old<=set(old["missing_fields"]) and all((qto,f) not in oldq and (qto,f) not in oldbad for f in required_old),"not genuinely missing standard Qto")
        # RE612 remains an important same-save 2020 positive source witness,
        # but production promotion is withheld because the additional public
        # Frigento 2020 native export lacks all quantity sets.
        native_verified_fields=required_old if release==2020 else set(DIMS)
        fields=set() if release==2020 else set(DIMS)
        require(all(close(refq.get((qto,f)),ds[f]) and refu[(qto,f)]==("m2" if f=="Area" else "m") for f in native_verified_fields),"native reference standard Qto mismatch")
        require((qto,"Area") in refq and (qto,"Area") not in refbad and refu[(qto,"Area")]=="m2","native reference Area unavailable")
        if release==2022:
            require(not close(refq[(qto,"Area")],ds["Area"]),"2022 Area negative control no longer differs")
            mismatching_area+=1
        for f in fields:
            key=(qto,f);unit="m2" if f=="Area" else "m";method=METHOD_A if f=="Area" else METHOD_D
            require(close(newq.get(key),ds[f]) and newu[key]==unit and close(new["quantities"][f]["value"],ds[f]) and new["quantities"][f]["unit"]==unit,"candidate opening value or units mismatch")
            expected[guid,qto,f]=(id,ds[f],unit,method)
        require(newq.keys()==oldq.keys()|{(qto,f) for f in fields} and all(oldq[k]==newq[k] and oldu[k]==newu[k] for k in oldq) and oldbad==newbad,"unexpected or changed opening Qto")
        require(new["quantities"].keys()==old["quantities"].keys()|fields and new["missing_fields"]==[f for f in old["missing_fields"] if f not in fields],"opening missing/quantity accounting drift")
        require(new["review_alternatives"]==[a for a in old["review_alternatives"] if a["candidate_for"] not in fields],"unrelated opening evidence drift")
    priorrows={(x["ifc_global_id"],x["qto_set"],x["field"]):x for x in bp.get("recovered_quantities",[]) if x["ifc_global_id"] in B}
    newrows={(x["ifc_global_id"],x["qto_set"],x["field"]):x for x in cp.get("recovered_quantities",[]) if x["ifc_global_id"] in B}
    require(newrows.keys()-priorrows.keys()==expected.keys() and all(newrows[k]==v for k,v in priorrows.items()),"candidate opening recovery provenance drift")
    for k,(id,v,u,m) in expected.items():
        row=newrows[k]
        require(positive_id(row["element_id"])==id and close(row["value"],v) and row["unit"]==u and row["method"]==m,"candidate recovery method/value identity mismatch")
    result={"case":case,"opening_count":n,"new_standard_qto_fields":len(expected),
            "new_opening_sets":n if release==2022 else 0,
            "2020_research_only_verified_fields":3*n if release==2020 else 0,
            "2022_native_area_refused":mismatching_area}
    if release==2020:
        result["unchanged_canonical_artifacts"]=check_2020_artifacts("re612",prior_dir,candidate_dir)
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("case",choices=tuple(PINS)+("frigento",));p.add_argument("source");p.add_argument("reference");p.add_argument("prior_dir");p.add_argument("candidate_dir");p.add_argument("census",nargs="?")
    a=p.parse_args()
    if a.case=="frigento":
        result=audit_frigento(a.source,a.reference,a.prior_dir,a.candidate_dir)
    else:
        require(a.census is not None,"raw source census required")
        result=audit(a.case,a.source,a.reference,a.prior_dir,a.candidate_dir,a.census)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
