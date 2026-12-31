#!/usr/bin/env python3
"""M21: exact same-save Revit 2022 opening-perimeter, missing-only IFC A/B.

Only the two independently pinned original 2022 pairs are admitted. The
optional candidate is an actual converter output; source-only mode does not
claim that a quantity has been exported. Emits aggregate counts only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import ifcopenshell

from audit_m13_legacy_openings import CLASSES, PINS, check_pin, witness, type_id, openings
from quantity_oracle import dimensional_qtos, project_units
from verify_recovery_geometry import signatures

METHOD = "native_2022_opening_closed_rectangular_cut_perimeter"
DIMENSION = "native_legacy_opening_type_and_cut_nominal_dimension"
FT = .3048


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close(a, b, tolerance=1e-8):
    return all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in (a,b)) and abs(a-b) <= tolerance


def load(p):
    return json.loads(Path(p).read_text())


def unique(rows, key):
    out = {key(row): row for row in rows}
    require(len(out) == len(rows), "Duplicate identity")
    return out


def rkey(row):
    return row["ifc_global_id"], row["qto_set"], row["field"]


def roots(model):
    return unique(model.by_type("IfcRoot"), lambda e: e.GlobalId)


def value_signature(value):
    if isinstance(value, ifcopenshell.entity_instance):
        if not value.id():
            return (value.is_a(), value_signature(value.wrappedValue))
        return (value.is_a(), tuple(value_signature(v) for v in value))
    if isinstance(value, (list, tuple)):
        return tuple(value_signature(v) for v in value)
    return value


def raw_quantity_sets(model):
    sets = {}
    for qset in model.by_type("IfcElementQuantity"):
        require(qset.GlobalId not in sets, "Duplicate quantity set GUID")
        qset_head = tuple(value_signature(qset[i]) for i in range(len(qset)-1))
        quantities = unique(qset.Quantities, lambda q: q.Name)
        sets[qset.GlobalId] = (qset_head, {name: value_signature(q) for name,q in quantities.items()})
    return sets


def qto_links(model):
    return {
        (rel.GlobalId, rel.RelatingPropertyDefinition.GlobalId,
         tuple(sorted(e.GlobalId for e in rel.RelatedObjects)))
        for rel in model.by_type("IfcRelDefinesByProperties")
        if rel.RelatingPropertyDefinition.is_a("IfcElementQuantity")
    }


def audit(case, source, reference, prior_dir, source_proof, candidate_dir=None):
    release, expected_count, source_pin, reference_pin = PINS[case]
    require(release == 2022, "Not the verified release")
    check_pin(source, source_pin)
    check_pin(reference, reference_pin)
    prior_dir = Path(prior_dir)
    proof = load(source_proof)
    census = proof["census"]
    pmodel = ifcopenshell.open(str(prior_dir/"model.ifc"))
    rmodel = ifcopenshell.open(str(reference))
    require(pmodel.schema == rmodel.schema == "IFC4", "Unexpected IFC schema")
    prior, refs = map(openings, (pmodel, rmodel))
    require(prior.keys() == refs.keys() and len(prior) == expected_count, "Exact opening cohort drift")
    old = load(prior_dir/"takeoff.json")
    old_recovered = unique(old["recovered_quantities"], rkey)
    old_elements = unique(old["elements"], lambda r: r["ifc_global_id"])
    proof_rows = unique(proof["records"], lambda r:r[0])
    require(set(proof_rows)==set(census["requested_ids"])=={int(e.Tag) for e in prior.values()}, "Native source proof scope drift")
    pu,ru=map(project_units,(pmodel,rmodel))
    expected={}
    errors=[]
    for guid,pre in prior.items():
        ref=refs[guid]
        id=int(pre.Tag)
        qto=CLASSES[pre.is_a().upper()]
        pk=(qto,"Perimeter")
        key=(guid,qto,"Perimeter")
        require(pre.Tag==ref.Tag and pre.is_a()==ref.is_a(), "Opening identity drift")
        dims,master,drawn=witness(census,id,type_id(pre),release)
        require(type_id(ref) in (master,drawn), "Reference type is not held source master/drawn")
        _, proof_drawn, rect = proof_rows[id]
        require(proof_drawn==drawn and rect is not None, "Current drawn rectangular cut absent")
        size,perimeter=rect
        require(proof["symbols"].get(str(drawn))==rect and len(size)==2
                and close(size[0],dims["Width"],1e-9) and close(size[1],dims["Height"],1e-9)
                and close(perimeter,2*sum(size),4e-9), "Source cut/nominal mismatch")
        pvalue=perimeter*FT
        pq,pqu,pbad=dimensional_qtos(pre,pu)
        rq,rqu,rbad=dimensional_qtos(ref,ru)
        require(pk not in pq and pk not in pbad and pk not in rbad and rqu.get(pk)=="m"
                and close(pvalue,rq.get(pk)), "Missing-only/ref perimeter mismatch")
        require(key not in old_recovered and "Perimeter" not in old_elements[guid]["quantities"], "Prior already holds perimeter")
        for field,n in dims.items():
            k=(qto,field)
            oldrow=old_recovered[guid,qto,field]
            require(oldrow["method"]==DIMENSION and oldrow["unit"]=="m" and close(oldrow["value"],n*FT)
                    and pqu.get(k)==rqu.get(k)=="m" and close(pq.get(k),n*FT,5.1e-7)
                    and close(rq.get(k),n*FT), "Prior standard dimension provenance mismatch")
        # On these same-save Revit 2022 pairs, Area is not the nominal
        # rectangle product: continue to refuse that unrelated quantity.
        ak=(qto,"Area")
        require(ak not in pq and ak not in pbad and ak in rq and rqu[ak]=="m2"
                and not close(rq[ak],dims["Width"]*dims["Height"]*FT**2),
                "Expected Area negative control absent")
        require("Area" in old_elements[guid]["missing_fields"], "Prior Area refusal missing")
        expected[key]=pvalue
        errors.append(abs(pvalue-rq[pk]))
    result={
        "case":case, "source_rectangles_verified":expected_count,
        "reference_perimeters_verified":expected_count, "area_refusals_preserved":expected_count,
        "max_source_reference_absolute_error_m":max(errors),
        "actual_candidate_verified":False
    }
    if candidate_dir is None:
        return result
    candidate_dir=Path(candidate_dir)
    cmodel=ifcopenshell.open(str(candidate_dir/"model.ifc"))
    require(cmodel.schema=="IFC4" and signatures(pmodel)==signatures(cmodel), "Non-Qto graph changed")
    require(roots(pmodel).keys()==roots(cmodel).keys(), "IFC root additions/removals")
    p_root,c_root=map(roots,(pmodel,cmodel))
    require(all(p_root[g].is_a()==c_root[g].is_a() for g in p_root), "Root class change")
    require(qto_links(pmodel)==qto_links(cmodel), "Qto association changed")
    psets,csets=map(raw_quantity_sets,(pmodel,cmodel))
    require(psets.keys()==csets.keys(), "Unexpected Qto set addition/removal")
    expected_sets={}
    for rel in pmodel.by_type("IfcRelDefinesByProperties"):
        if rel.RelatingPropertyDefinition.is_a("IfcElementQuantity"):
            qset=rel.RelatingPropertyDefinition
            for e in rel.RelatedObjects:
                if any((e.GlobalId,qset.Name,"Perimeter")==k for k in expected):
                    require(len(rel.RelatedObjects)==1, "Non-singleton quantity association")
                    expected_sets[qset.GlobalId]=e.GlobalId
    require(len(expected_sets)==expected_count, "Expected Qto set linkage drift")
    for guid,(oldhead,qs) in psets.items():
        newhead,after=csets[guid]
        require(oldhead==newhead and all(after.get(k)==v for k,v in qs.items()), "Prior raw quantity value/head changed")
        require(after.keys()-qs.keys()==({"Perimeter"} if guid in expected_sets else set()), "Unexpected raw quantity additions")
    post=load(candidate_dir/"takeoff.json")
    after_recovered=unique(post["recovered_quantities"],rkey)
    require(after_recovered.keys()-old_recovered.keys()==expected.keys()
            and all(after_recovered[k]==v for k,v in old_recovered.items()), "Recovery delta/provenance changed")
    after_elements=unique(post["elements"],lambda r:r["ifc_global_id"])
    require(after_elements.keys()==old_elements.keys(), "Takeoff identity drift")
    cu=project_units(cmodel)
    for guid,pre in old_elements.items():
        postrow=after_elements[guid]
        qkeys=[k for k in expected if k[0]==guid]
        if not qkeys:
            require(postrow==pre,"Unrelated takeoff element changed")
            continue
        key,=qkeys
        _,qto,field=key
        row=after_recovered[key]
        v=expected[key]
        e=cmodel.by_guid(guid)
        cq,cqu,cbad=dimensional_qtos(e,cu)
        pk=(qto,field)
        require(pk not in cbad and cqu.get(pk)=="m" and close(cq.get(pk),v,5.1e-7), "Candidate IFC perimeter mismatch")
        require(row["method"]==METHOD and row["element_id"]==pre["element_id"]
                and row["unit"]=="m" and row["ifc_class"]==pre["ifc_class"]
                and close(row["value"],v), "Candidate recovery provenance mismatch")
        actual=postrow["quantities"][field]
        require(actual["unit"]=="m" and actual["source"]=="exported_ifc_qto" and close(actual["value"],v), "Takeoff perimeter mismatch")
        after_clean=dict(postrow,quantities={k:x for k,x in postrow["quantities"].items() if k!=field})
        require(after_clean==pre, "Unrelated opening evidence changed")
    for k,v in old.items():
        if k not in {"elements","recovered_quantities"}:
            require(post[k]==v,"Unrelated takeoff report field changed")
    require(old.keys()==post.keys(),"Takeoff schema drift")
    for artifact in ["diagnostics.json","colors.json"]:
        require((prior_dir/artifact).read_bytes()==(candidate_dir/artifact).read_bytes(), "Unrelated diagnostics/colors changed")
    result.update(actual_candidate_verified=True, new_standard_qto_fields=expected_count,
                  prior_recovery_rows_preserved=len(old_recovered),
                  prior_quantity_sets_preserved=len(psets), all_non_qto_graph_exact=True,
                  diagnostics_and_colors_byte_identical=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",choices=("house22","office22"))
    p.add_argument("source")
    p.add_argument("reference")
    p.add_argument("prior_dir")
    p.add_argument("source_proof")
    p.add_argument("candidate_dir",nargs="?")
    a=p.parse_args()
    print(json.dumps(audit(a.case,a.source,a.reference,a.prior_dir,a.source_proof,a.candidate_dir),sort_keys=True))


if __name__=="__main__":
    main()
