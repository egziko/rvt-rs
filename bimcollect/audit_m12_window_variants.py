#!/usr/bin/env python3
"""Local-only exact held-out 2026 window variant missing-Qto audit.

Reads the pinned FlowBIM public same-file pair, actual prior and candidate IFC
+ takeoff, and a same-input strict current-owner variant census. No model,
source IDs, values, or per-element trace leave the local workspace (the source
fixture has no stated redistribution licence). Stdout is aggregate counts only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from audit_m11_opening_dimensions import dimension_state, positive_id, record_for, type_id
from quantity_oracle import dimensional_qtos, project_units
from run_m10_regression import report_extension
from verify_recovery_geometry import signatures
from verify_takeoff import elements

QTO="Qto_WindowBaseQuantities"
METHOD_D="native_2026_window_instance_drawn_nominal_dimension"
METHOD_A="native_2026_window_instance_drawn_nominal_rectangle"
FIELDS={"Width":"m","Height":"m","Area":"m2"}
RVT_SHA="eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654"
IFC_SHA="c9e2986c0f349b3aee0973a15d598c9fc82955e0b4d75b4e8ff99808be767342"


def digest(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def require(v,text):
    if not v:raise ValueError(text)


def load(p):return json.loads(Path(p).read_text())


def positive(v):return type(v) in (int,float) and math.isfinite(v) and v>0


def close(a,b,tol=1e-9):return positive(a) and positive(b) and math.isclose(a,b,rel_tol=tol,abs_tol=tol)


def exact_owner_witness(census,id,model_type):
    if (census.get("schema_version"),census.get("read_complete"),census.get("saved_release"),census.get("layout_release"),census.get("exact_2026_variant_scope"))!=(1,True,2026,2026,True):return None
    i=record_for(census,id,"FamilyInstance")
    if i is None:return None
    m=positive_id(i.get("native_master_symbol_id"));d=positive_id(i.get("native_drawn_symbol_id"))
    if not m or not d or len({id,m,d})!=3 or model_type!=m:return None
    master=record_for(census,m,"FamilySymbol");drawn=record_for(census,d,"FamilySymbol")
    if master is None or drawn is None:return None
    family=positive_id(master.get("native_symbol_family_id"))
    if not family or family!=positive_id(drawn.get("native_symbol_family_id")) or m!=positive_id(drawn.get("native_symbol_master_id")):return None
    def values(row):
        # Existing M11 strict reporter still refuses every ambiguous raw flag;
        # the separate native source witness validates exact owner, raw Double,
        # nonreporting, expression redirect and independent rough slot equality.
        if any(dimension_state(row,f)!=("ambiguous_slot_scope",None) for f in ("Width","Height")):return None
        dims=row.get("exact_2026_variant_owner_values_feet")
        if not isinstance(dims,list) or len(dims)!=2 or not all(positive(v) for v in dims):return None
        return dims
    a,b,c=map(values,(i,drawn,master))
    if a is None or b is None or c is None or a!=b or a==c:return None
    w,h=(v*0.3048 for v in a)
    return ({"Width":w,"Height":h,"Area":w*h},a,family,m)


def measure(raw,census,element,ref,ref_units):
    guid=raw["ifc_global_id"]
    require(guid==element.GlobalId==ref.GlobalId and element.is_a()==ref.is_a()=="IfcWindow" and str(element.Tag)==str(ref.Tag)==raw["element_id"],"reference identity mismatch")
    id=positive_id(raw["element_id"])
    w=exact_owner_witness(census,id,type_id(element))
    require(w is not None,"strict owner/alias witness unavailable")
    vals,feet,family,master=w
    p={}
    for a in raw.get("native_dimension_parameters",[]):
        field=a.get("field")
        require(field in ("Width","Height") and field not in p,"previous native duplicate/unrecognized dimension")
        require(a.get("identity_basis")=="native_instance_id" and a.get("source_class")=="FamilyInstance" and a.get("source_element_id")==id and a.get("level")=="instance" and a.get("parameter_id")=={"Width":-1001301,"Height":-1001300}[field],"previous own source identity drift")
        require(a.get("raw_value_feet")==feet[0 if field=="Width" else 1] and a["quantity"].get("unit")=="m" and close(a["quantity"].get("value"),vals[field],1e-12),"previous own raw/source value drift")
        p[field]=a
    require(set(p)=={"Width","Height"},"previous own pair incomplete")
    def observed(name,field,source):
        rows=[r for r in raw["review_alternatives"] if r["name"]==name]
        require(len(rows)==1 and rows[0]["candidate_for"]==field and rows[0]["review_required"] is True and rows[0]["quantity"]["unit"]=="m" and rows[0]["quantity"]["source"]==source,"prior corroborating geometry unavailable")
        return rows[0]["quantity"]["value"]
    cw=observed("cut_solid_width","Width","decoded_cut_solid_extents")
    ch=observed("cut_solid_height","Height","decoded_cut_solid_extents")
    bw=observed("instance_box_width","Width","decoded_instance_local_box")
    bh=observed("instance_box_height","Height","decoded_instance_local_box")
    sw=observed("symbol_wire_width","Width","decoded_symbol_wire")
    # Revit's native Qto is nominal; the observed sill family has exactly
    # +150 mm taller cut/instance-box extent. Never substitute it for Height.
    require(all(abs(x-vals["Width"])<=1e-6 for x in (cw,bw,sw)) and abs(ch-bh)<=1e-6 and (abs(ch-vals["Height"])<=1e-6 or abs(ch-vals["Height"]-0.15)<=1e-6),"corroborating cut/box source outside measured scope")
    q,u,bad=dimensional_qtos(ref,ref_units,reference=True)
    require(all((QTO,f) in q and (QTO,f) not in bad and u[QTO,f]==FIELDS[f] and close(vals[f],q[QTO,f]) for f in FIELDS),"native explicit IFC4X3 window Qto not independently confirmed")
    return vals,family,master,int(abs(ch-vals["Height"]-0.15)<=1e-6)


def verify_quantity_graph(prior,candidate,approved_guids):
    """Only 14 new one-owner Qto sets, 14 relationships and 42 quantities."""
    import ifcopenshell
    def fingerprint(value):
        if isinstance(value,ifcopenshell.entity_instance):
            return (value.is_a(),tuple(fingerprint(v) for v in value)) if value.id() else (value.is_a(),fingerprint(value.wrappedValue))
        if isinstance(value,(tuple,list)):return tuple(fingerprint(v) for v in value)
        return value
    def index(model):
        sets=model.by_type("IfcElementQuantity")
        rels=[r for r in model.by_type("IfcRelDefinesByProperties") if r.RelatingPropertyDefinition.is_a("IfcElementQuantity")]
        quantities=model.by_type("IfcPhysicalQuantity")
        require(Counter(q.id() for a in sets for q in a.Quantities)==Counter(q.id() for q in quantities),"orphan/shared physical quantity")
        require(Counter(r.RelatingPropertyDefinition.id() for r in rels)==Counter(a.id() for a in sets),"orphan/shared quantity set")
        si={a.GlobalId:a for a in sets};ri={r.GlobalId:r for r in rels}
        require(len(si)==len(sets) and len(ri)==len(rels),"duplicate quantity graph identity")
        return si,ri,len(quantities)
    ps,pr,pq=index(prior);cs,cr,cq=index(candidate)
    require(len(approved_guids)==14 and len(cs)-len(ps)==len(cr)-len(pr)==14 and cq-pq==42,"unexpected quantity graph count delta")
    require(ps.keys()<=cs.keys() and pr.keys()<=cr.keys(),"previous quantity graph identity lost")
    require(all(fingerprint(a)==fingerprint(cs[k]) for k,a in ps.items()) and all(fingerprint(r)==fingerprint(cr[k]) for k,r in pr.items()),"previous complete quantity graph drift")
    seen=set()
    for k in cr.keys()-pr.keys():
        rel=cr[k];q=rel.RelatingPropertyDefinition;objects=rel.RelatedObjects
        require(q.GlobalId in cs.keys()-ps.keys() and q.Name==QTO and len(objects)==1 and objects[0].is_a()=="IfcWindow" and objects[0].GlobalId in approved_guids and objects[0].GlobalId not in seen,"unexpected new quantity set owner/identity")
        require(Counter((a.Name,a.is_a()) for a in q.Quantities)==Counter({("Width","IfcQuantityLength"):1,("Height","IfcQuantityLength"):1,("Area","IfcQuantityArea"):1}),"unexpected new quantity set fields")
        seen.add(objects[0].GlobalId)
    require(seen==approved_guids,"new Qto set owner coverage changed")
    return len(cs)-len(ps)


def verify_diagnostics(prior,candidate,new_sets):
    # The pinned exporter diagnostics counts intermediate model entities, so
    # exactly one new Qto model entity per independently verified new set.
    require(new_sets==14,"unexpected measured new Qto count")
    require(type(prior["exported"]["total_entities"]) is int and type(candidate["exported"]["total_entities"]) is int and prior["exported"]["total_entities"]==1021 and candidate["exported"]["total_entities"]==1035 and candidate["exported"]["total_entities"]-prior["exported"]["total_entities"]==new_sets,"unexpected diagnostic model entity delta")
    normalized=dict(candidate,exported=dict(candidate["exported"],total_entities=prior["exported"]["total_entities"]))
    require(normalized==prior,"other diagnostic fields changed")


def audit(source,reference,prior_dir,candidate_dir,census_path):
    import ifcopenshell
    source,reference,prior_dir,candidate_dir=map(Path,(source,reference,prior_dir,candidate_dir))
    require(source.stat().st_size==66670592 and digest(source)==RVT_SHA and reference.stat().st_size==77456430 and digest(reference)==IFC_SHA,"held-out input pins mismatch")
    for extra in ("colors.json",):
        a,b=prior_dir/extra,candidate_dir/extra
        require(a.is_file()==b.is_file() and (not a.is_file() or digest(a)==digest(b)),"color evidence changed")
    prior,candidate=map(load,(prior_dir/"takeoff.json",candidate_dir/"takeoff.json")); census=load(census_path)
    b,c,r=(ifcopenshell.open(str(p)) for p in (prior_dir/"model.ifc",candidate_dir/"model.ifc",reference));require(b.schema==c.schema=="IFC4" and r.schema.startswith("IFC4X3"),"unexpected IFC schema")
    be,ce,re=map(elements,(b,c,r)); require(be.keys()==ce.keys() and be.keys()==re.keys() and len(be)==128,"held-out occurrence identity scope changed")
    bu,cu,ru=map(project_units,(b,c,r)); require(signatures(b)==signatures(c),"non-Qto IFC graph changed")
    # Determine expected openings before looking at candidate recovery rows.
    selected=[row for row in prior["elements"] if row["ifc_class"]=="IFCWINDOW" and set(row["missing_fields"])==set(FIELDS)]
    require(len(selected)==14 and sorted(positive_id(row["element_id"]) for row in selected)==census.get("requested_ids"),"held-out genuine missing identity coverage changed")
    approved=set();expected={};families=set();masters=set();sill=0
    for row in selected:
        guid=row["ifc_global_id"]
        vals,family,master,s=measure(row,census,be[guid],re[guid],ru)
        families.add(family);masters.add(master);sill+=s
        for f,v in vals.items():
            approved.add((guid,row["element_id"],QTO,f,METHOD_A if f=="Area" else METHOD_D))
            expected[guid,QTO,f]=v
    require(len(families)==3 and len(masters)==4 and sill==2 and len(expected)==42,"held-out observed family/field scope drift")
    ext=report_extension(prior,candidate,approved)
    require(ext["added"]==42,"actual candidate failed complete expected recovery")
    old_rows={(q["ifc_global_id"],q["qto_set"],q["field"]) for q in prior.get("recovered_quantities",[])}
    new_rows={(q["ifc_global_id"],q["qto_set"],q["field"]):q for q in candidate.get("recovered_quantities",[]) if (q["ifc_global_id"],q["qto_set"],q["field"]) not in old_rows}
    actual=set();residual=[]
    for guid,e in be.items():
        z=ce[guid];require(e.is_a()==z.is_a(),"candidate class drift")
        p,pu,pbad=dimensional_qtos(e,bu);q,qu,qbad=dimensional_qtos(z,cu)
        require(p.keys()<=q.keys() and pbad==qbad and all(pu[k]==qu[k] and p[k]==q[k] for k in p),"previous quantity drift")
        for key in q.keys()-p.keys():
            k=guid,*key;require(k in expected and k in new_rows and qu[key]==FIELDS[key[1]],"unapproved standard addition")
            row=new_rows[k];v=expected[k];require(close(row["value"],v) and math.isclose(q[key],v,rel_tol=1e-12,abs_tol=5.1e-7),"actual new source or STEP value mismatch")
            actual.add(k);residual.append(abs(row["value"]/v-1))
    require(actual==set(expected)==set(new_rows),"actual approved new Qto set mismatch")
    new_sets=verify_quantity_graph(b,c,{guid for guid,_,_ in expected})
    verify_diagnostics(load(prior_dir/"diagnostics.json"),load(candidate_dir/"diagnostics.json"),new_sets)
    return {"new_window_quantity_sets":new_sets,"new_quantity_relationships":new_sets,"diagnostic_model_entity_delta":new_sets,"all_other_diagnostics_preserved":True,"same_save_reference_identity_count":128,"window_families":len(families),"master_types":len(masters),"native_own_drawn_variant_matches":14,"verified_new_standard_quantities":len(actual),"nominal_height_with_measured_sill_cut_difference":sill,"prior_quantities_and_non_qto_graph_preserved":True,"all_prior_report_evidence_preserved":True,"worst_source_to_candidate_relative_error":max(residual)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","reference","prior","candidate","census"):p.add_argument(name,type=Path)
    a=p.parse_args();print(json.dumps(audit(a.source,a.reference,a.prior,a.candidate,a.census),sort_keys=True,indent=2))

if __name__=="__main__":main()
