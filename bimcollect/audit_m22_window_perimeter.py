#!/usr/bin/env python3
"""2027 exact raw-owner rectangular window perimeter. Seven doors refused.

Source-only mode proves the exact pinned measured cohorts, final candidate
mode requires an actual same-options CLI A/B; only aggregate counts emitted.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import ifcopenshell

from audit_m13_legacy_openings import CLASSES, check_pin, openings, type_id
from audit_m11_opening_dimensions import record_for, positive_id, dimension_state
from audit_m21_opening_perimeter import require, close, load, unique, rkey, roots, raw_quantity_sets, qto_links
from quantity_oracle import dimensional_qtos, project_units
from verify_recovery_geometry import signatures

FT=.3048
METHOD="native_2027_window_closed_rectangular_cut_perimeter"
PINS={
    "house27":(12,3,(38891520,"7d1301e1a924996ad56ace01ec30246cb8e26d355a38b2f70db526a01321ccca"),
               (1083555,"63d65f7382e223a0c3f327461668a906be3b8fb772ab5e516521b479ba76f9c9")),
    "office27":(10,4,(38719488,"c1266621e6044daf1d1d6ff49b395c398287f26fca4374350db13bf74eaa3b4a"),
                (442910,"79a8128eff2915d6c72faba02a2ec43f3e8f242e7ec9cda74bf67960ae464897"))
}

def owner(census,id,model_type):
    require(census["schema_version"]==1 and census["saved_release"]==census["layout_release"]==2027
            and census["read_complete"],"Current 2027 source census incomplete")
    ins=record_for(census,id,"FamilyInstance")
    require(ins is not None,"Absent exact occurrence owner")
    m,d=positive_id(ins["native_master_symbol_id"]),positive_id(ins["native_drawn_symbol_id"])
    require(m==model_type and m and d and len({id,m,d})==3,"Master/drawn identity mismatch")
    master,drawn=record_for(census,m,"FamilySymbol"),record_for(census,d,"FamilySymbol")
    require(master is not None and drawn is not None and positive_id(master["native_symbol_family_id"])
            and master["native_symbol_family_id"]==drawn["native_symbol_family_id"]
            and drawn["native_symbol_master_id"]==m,"Current same-family alias mismatch")
    dims=[]
    for k in ("Width","Height"):
        require(dimension_state(ins,k)==("absent",None),"Occurrence dimension not proven absent")
        a,b=dimension_state(master,k),dimension_state(drawn,k)
        require(a==b and a[0]=="unique_owner_family_double","Native master/drawn nominal contradiction")
        dims.append(a[1])
    return dims,m,d

def audit(case,source,reference,prior_dir,proof_path,candidate_dir=None):
    windows,doors,rvt_pin,ifc_pin=PINS[case]
    check_pin(source,rvt_pin);check_pin(reference,ifc_pin)
    prior_dir=Path(prior_dir)
    proof=load(proof_path);census=proof["census"]
    pmodel=ifcopenshell.open(str(prior_dir/"model.ifc"))
    rmodel=ifcopenshell.open(str(reference))
    require(pmodel.schema==rmodel.schema=="IFC4","Schema mismatch")
    old,refs=map(openings,(pmodel,rmodel))
    require(old.keys()==refs.keys() and len(old)==windows+doors,"Opening identity cohort changed")
    report=load(prior_dir/"takeoff.json")
    past=unique(report["recovered_quantities"],rkey)
    elements=unique(report["elements"],lambda r:r["ifc_global_id"])
    rows=unique(proof["records"],lambda r:r[0])
    require(set(rows)==set(census["requested_ids"])=={int(e.Tag) for e in old.values()}, "Source evidence scope drift")
    pu,ru=map(project_units,(pmodel,rmodel))
    promoted={}; refused=0;errors=[]
    for g,e in old.items():
        ref=refs[g];id=int(e.Tag); qto=CLASSES[e.is_a().upper()]
        require(e.Tag==ref.Tag and e.is_a()==ref.is_a(),"Opening instance mismatch")
        dims,master,drawn=owner(census,id,type_id(e))
        require(type_id(ref) in (master,drawn),"Reference native type mismatch")
        _,dr,rect=rows[id]
        require(dr==drawn and rect is not None and proof["symbols"][str(dr)]==rect,"Current drawn cut unavailable")
        size,perimeter=rect
        key=(g,qto,"Perimeter");pk=(qto,"Perimeter")
        pq,pqu,pbad=dimensional_qtos(e,pu)
        rq,rqu,rbad=dimensional_qtos(ref,ru)
        require(key not in past and pk not in pq and pk not in pbad and pk not in rbad,"Held/ambiguous prior perimeter")
        params=unique(elements[g]["native_dimension_parameters"],lambda r:r["field"])
        require(params.keys()=={"Width","Height"},"Prior exact native parameter evidence absent")
        for f,v in zip(("Width","Height"),dims):
            p=params[f];q=(qto,f)
            require(p["identity_basis"]=="native_and_model_type_id" and p["source_element_id"]==master
                    and p["raw_value_feet"]==v and p["source_class"]=="FamilySymbol" and p["level"]=="type"
                    and pqu.get(q)==rqu.get(q)=="m" and close(pq.get(q),v*FT,5.1e-7)
                    and close(rq.get(q),v*FT),"Prior/source/reference nominal mismatch")
        if e.is_a("IfcDoor"):
            require(any(not close(a,b,1e-9) for a,b in zip(size,dims)) and pk not in rq,
                    "Measured door negative control changed")
            refused+=1; continue
        require(all(close(a,b,1e-9) for a,b in zip(size,dims)) and close(perimeter,2*sum(size),4e-9),
                "Native rectangle and nominal dimensions mismatch")
        v=perimeter*FT
        require(rqu.get(pk)=="m" and close(rq.get(pk),v),"Reference perimeter mismatch")
        ak=(qto,"Area")
        require(ak not in pq and ak not in pbad and rqu.get(ak)=="m2" and ak in rq
                and not close(rq[ak],dims[0]*dims[1]*FT**2),"Area refusal negative control absent")
        promoted[key]=v
        errors.append(abs(v-rq[pk]))
    require(len(promoted)==windows and refused==doors,"Frozen positive/negative cohort drift")
    result=dict(case=case,source_reference_rectangular_window_perimeters_verified=windows,
                source_mismatching_doors_refused=doors,window_area_refusals_preserved=windows,
                max_source_reference_absolute_error_m=max(errors),actual_candidate_verified=False)
    if candidate_dir is None: return result
    candidate_dir=Path(candidate_dir)
    cmodel=ifcopenshell.open(str(candidate_dir/"model.ifc"))
    require(cmodel.schema=="IFC4" and signatures(cmodel)==signatures(pmodel),"Non-Qto graph changed")
    p_root,c_root=map(roots,(pmodel,cmodel))
    require(p_root.keys()==c_root.keys() and all(p_root[g].is_a()==c_root[g].is_a() for g in p_root),"Root identity/class drift")
    require(qto_links(pmodel)==qto_links(cmodel),"Qto association drift")
    psets,csets=map(raw_quantity_sets,(pmodel,cmodel))
    require(psets.keys()==csets.keys(),"Qto set drift")
    expected_sets=set()
    for rel in pmodel.by_type("IfcRelDefinesByProperties"):
        qset=rel.RelatingPropertyDefinition
        if qset.is_a("IfcElementQuantity") and any((e.GlobalId,qset.Name,"Perimeter") in promoted for e in rel.RelatedObjects):
            require(len(rel.RelatedObjects)==1,"Non-singleton expected Qto")
            expected_sets.add(qset.GlobalId)
    require(len(expected_sets)==windows,"Expected Qto set linkage drift")
    for guid,(head,qs) in psets.items():
        newhead,newqs=csets[guid]
        require(head==newhead and all(newqs.get(k)==v for k,v in qs.items()),"Prior Qto changed")
        require(newqs.keys()-qs.keys()==({"Perimeter"} if guid in expected_sets else set()),"Unexpected Qto addition")
    post=load(candidate_dir/"takeoff.json")
    recovered=unique(post["recovered_quantities"],rkey)
    require(recovered.keys()-past.keys()==promoted.keys() and all(recovered[k]==v for k,v in past.items()),
            "Recovery provenance drift")
    current=unique(post["elements"],lambda r:r["ifc_global_id"])
    require(elements.keys()==current.keys(),"Takeoff identity drift")
    cu=project_units(cmodel)
    for g,pre in elements.items():
        after=current[g]
        expected=[k for k in promoted if k[0]==g]
        if not expected:
            require(after==pre,"Noncandidate takeoff drift")
            continue
        key,=expected
        _,qto,field=key
        v=promoted[key];row=recovered[key]
        require(row["element_id"]==pre["element_id"] and row["ifc_class"]=="IFCWINDOW"
                and row["method"]==METHOD and row["unit"]=="m" and close(row["value"],v),
                "Candidate source recovery provenance mismatch")
        e=cmodel.by_guid(g);q,qu,bad=dimensional_qtos(e,cu);pk=(qto,field)
        require(pk not in bad and qu.get(pk)=="m" and close(q.get(pk),v,5.1e-7),"Candidate standard Qty mismatch")
        actual=after["quantities"][field]
        require(actual["unit"]=="m" and actual["source"]=="exported_ifc_qto" and close(actual["value"],v),
                "Takeoff standard Qty mismatch")
        require(dict(after,quantities={k:x for k,x in after["quantities"].items() if k!=field})==pre,
                "Unrelated window evidence drift")
    require(report.keys()==post.keys() and all(post[k]==v for k,v in report.items()
            if k not in {"elements","recovered_quantities"}),"Unrelated report drift")
    for artifact in ("diagnostics.json","colors.json"):
        require((prior_dir/artifact).read_bytes()==(candidate_dir/artifact).read_bytes(),"Diagnostics/colors drift")
    result.update(actual_candidate_verified=True,new_standard_qto_fields=windows,
                  prior_quantity_sets_preserved=len(psets), prior_recovery_rows_preserved=len(past),
                  all_non_qto_graph_exact=True, diagnostics_and_colors_byte_identical=True)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",choices=tuple(PINS));p.add_argument("source");p.add_argument("reference")
    p.add_argument("prior_dir");p.add_argument("proof");p.add_argument("candidate_dir",nargs="?")
    a=p.parse_args();print(json.dumps(audit(a.case,a.source,a.reference,a.prior_dir,a.proof,a.candidate_dir),sort_keys=True))

if __name__=="__main__": main()
