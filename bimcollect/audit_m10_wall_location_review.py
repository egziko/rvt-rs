#!/usr/bin/env python3
"""M10 wall location-line review oracle; source data stays in local test workspace."""
import argparse
import collections
import hashlib
import json
import math
import pathlib
import sys

NAME = "native_2023_own_location_curve_length"
SOURCE = "current_swall_and_framed_partition_location_line_agreement"
WALLS = {"IFCWALL", "IFCWALLSTANDARDCASE"}

def close(a, b):
    return math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8)

def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()

def load(path):
    return json.loads(pathlib.Path(path).read_text())

def rows(report):
    matched = {}
    for row in report["elements"]:
        guid = row["ifc_global_id"]
        if not guid:
            raise ValueError("missing exported GUID")
        if guid in matched:
            raise ValueError("duplicate exported GUID")
        matched[guid] = row
    return matched

def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"))

def countrows(values):
    return collections.Counter(canon(v) for v in values)

def is_review(v):
    return v.get("name")==NAME

def compare_reports(old, new):
    old_rows,new_rows=rows(old),rows(new)
    assert old_rows.keys()==new_rows.keys(),"element GUID set changed"
    found=[]
    for guid, before in old_rows.items():
        after=new_rows[guid]
        for field in ("element_id","ifc_class","geometry_source","bounding_box_approximation",
                      "quantities","missing_fields","diagnostics","native_dimension_parameters"):
            assert before.get(field)==after.get(field),f"unexpected baseline field change: {field}"
        old_alts=before["review_alternatives"]
        new_alts=after["review_alternatives"]
        assert countrows(old_alts)==countrows(v for v in new_alts if not is_review(v)),"existing review alternative changed"
        assert not any(is_review(v) for v in old_alts),"baseline already has new review"
        reviews=[v for v in new_alts if is_review(v)]
        if reviews:
            assert len(reviews)==1 and after["ifc_class"] in WALLS,"unexpected review geometry/class"
            assert "Length" in after["missing_fields"] and "Length" not in after["quantities"],"review became Qto"
            assert reviews[0]["review_required"] is True and reviews[0]["candidate_for"]=="Length"
            quantity=reviews[0]["quantity"]
            assert quantity["source"]==SOURCE and quantity["unit"]=="m"
            value=quantity["value"]
            assert isinstance(value,(int,float)) and math.isfinite(value) and value>0
            found.append((guid,after["element_id"],value))
    for k in ("recovered_quantities","supplemental_review_quantities"):
        assert countrows(old.get(k,[]))==countrows(new.get(k,[])),f"{k} changed"
    assert old["coverage_by_class"].keys()==new["coverage_by_class"].keys(),"class coverage keys changed"
    for k,c in old["coverage_by_class"].items():
        for field in ("elements","expected_fields","reported_fields","missing_fields"):
            assert c[field]==new["coverage_by_class"][k][field],f"coverage changed: {k}.{field}"
    return found,old_rows,new_rows

def explicit_measure(wall, pset_name, prop_name, expected_type):
    available=[]
    for rel in wall.IsDefinedBy:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        pset=rel.RelatingPropertyDefinition
        if not pset.is_a("IfcPropertySet") or pset.Name!=pset_name:
            continue
        for p in pset.HasProperties:
            if p.Name==prop_name:
                assert p.is_a("IfcPropertySingleValue") and p.Unit is None
                assert p.NominalValue.is_a(expected_type)
                available.append(float(p.NominalValue.wrappedValue))
    assert len(available)==1,f"missing/ambiguous measured reference property: {prop_name}"
    return available[0]

def axis_length(wall):
    reps=[r for r in wall.Representation.Representations if r.RepresentationIdentifier=="Axis"]
    assert len(reps)==1 and len(reps[0].Items)==1
    c=reps[0].Items[0]
    assert c.is_a("IfcIndexedPolyCurve") and not c.Segments
    coords=c.Points.CoordList
    assert len(coords)>=2
    return sum(math.dist(a,b) for a,b in zip(coords,coords[1:]))

def audit_reference(path,found,old_rows,pset,prop):
    import ifcopenshell
    import ifcopenshell.util.unit
    model=ifcopenshell.open(path)
    assert model.schema=="IFC4" and model.header.file_name.originating_system.startswith("23.")
    assert ifcopenshell.util.unit.calculate_unit_scale(model)==1.0
    walls=model.by_type("IfcWall")
    refs={w.GlobalId:w for w in walls}
    assert len(refs)==len(walls) and len({w.Tag for w in walls})==len(walls)
    assert len(model.by_type("IfcElementQuantity"))==0, "this witness is not the expected no-Qto reference"
    assert len(found)>0, "candidate produced no native location evidence"
    raw_axis_matches=0; raw_axis_different=0; axis_residual=[]
    review_axis_matches=0; review_axis_different=0; max_review_raw_error=0.
    held_foot_axis_count=0; held_foot_axis_matches=0
    net_area_matches=0; net_volume_matches=0
    for w in walls:
        raw=explicit_measure(w,pset,prop,"IfcLengthMeasure")
        axis=axis_length(w); axis_residual.append(abs(raw-axis))
        if close(raw,axis): raw_axis_matches+=1
        else: raw_axis_different+=1
        row=old_rows.get(w.GlobalId)
        if row is None or row["element_id"]!=str(w.Tag) or row["ifc_class"] not in WALLS:
            continue
        q={k:v["value"] for k,v in row["quantities"].items()}
        if "NetSideArea" in q and close(q["NetSideArea"],explicit_measure(w,pset,"Área","IfcAreaMeasure")): net_area_matches+=1
        if "NetVolume" in q and close(q["NetVolume"],explicit_measure(w,pset,"Volume","IfcVolumeMeasure")): net_volume_matches+=1
        if q.get("GrossFootprintArea",0)>0 and q.get("Width",0)>0:
            held_foot_axis_count+=1
            if close(q["GrossFootprintArea"]/q["Width"],axis):
                held_foot_axis_matches+=1
    for guid,tag,value in found:
        w=refs.get(guid)
        assert w is not None and str(w.Tag)==tag,"reference identity mismatch"
        raw=explicit_measure(w,pset,prop,"IfcLengthMeasure")
        axis=axis_length(w)
        max_review_raw_error=max(max_review_raw_error,abs(value-raw))
        assert close(value,raw),"native review differs from same-save Revit parameter"
        if close(value,axis): review_axis_matches+=1
        else: review_axis_different+=1
    return {"reference_walls":len(walls),"reference_qto_count":0,
            "reference_location_vs_axis_agree":raw_axis_matches,
            "reference_location_vs_axis_different":raw_axis_different,
            "max_location_axis_difference_m":max(axis_residual,default=0),
            "new_reviews_vs_reference_location_agree":len(found),
            "max_review_location_error_m":max_review_raw_error,
            "new_reviews_vs_reference_axis_agree":review_axis_matches,
            "new_reviews_vs_reference_axis_different":review_axis_different,
            "held_footprint_over_width_axis_count":held_foot_axis_count,
            "held_footprint_over_width_axis_match":held_foot_axis_matches,
            "baseline_net_side_area_same_save_pset_match":net_area_matches,
            "baseline_net_volume_same_save_pset_match":net_volume_matches}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",required=True,help="baseline M9 opt-in takeoff JSON")
    p.add_argument("--candidate",required=True,help="candidate opt-in takeoff JSON")
    p.add_argument("--baseline-ifc")
    p.add_argument("--candidate-ifc")
    p.add_argument("--reference-ifc")
    p.add_argument("--reference-sha256")
    p.add_argument("--location-pset",default="Dimensões")
    p.add_argument("--location-property",default="Comprimento")
    args=p.parse_args()
    old,new=load(args.baseline),load(args.candidate)
    found,old_rows,_=compare_reports(old,new)
    result={"new_review_count":len(found),"preserved_existing_quantities_and_review":True}
    if args.baseline_ifc or args.candidate_ifc:
        if not (args.baseline_ifc and args.candidate_ifc): p.error("pass both candidate and baseline IFC")
        result["ifc_bytes_equal"]=digest(args.baseline_ifc)==digest(args.candidate_ifc)
        assert result["ifc_bytes_equal"],"IFC bytes changed"
    if args.reference_ifc:
        if args.reference_sha256:
            assert digest(args.reference_ifc)==args.reference_sha256,"reference hash mismatch"
        result.update(audit_reference(args.reference_ifc,found,old_rows,args.location_pset,args.location_property))
        result["qto_accuracy_claim"]=False # reference deliberately contains no quantities
    else:
        result["reference_accuracy_measured"]=False
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__=="__main__":
    main()
