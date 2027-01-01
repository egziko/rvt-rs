#!/usr/bin/env python3
"""Aggregate matching-class exact GUID/Tag typed occurrence Qto census.
Opening kernel checks are diagnostic only, not source-proven gross wall Qto.
"""
from collections import Counter, defaultdict
from pathlib import Path
import argparse, json, math
import ifcopenshell, ifcopenshell.geom, numpy as np
from quantity_oracle import DIMENSIONS, PROFILES, dimensional_qtos, project_units

FIELD_UNIT = {"Length":"m","Width":"m","Height":"m","GrossSideArea":"m2","NetSideArea":"m2",
              "GrossFootprintArea":"m2","GrossVolume":"m3","NetVolume":"m3",
              "Area":"m2","GrossArea":"m2","NetArea":"m2","GrossFloorArea":"m2","NetFloorArea":"m2",
              "ProjectedArea":"m2","CrossSectionArea":"m2","NetSurfaceArea":"m2",
              "GrossCrossSectionArea":"m2","OuterSurfaceArea":"m2"}
def elements(f):
    rows=[x for x in f.by_type("IfcElement") if not x.is_a("IfcOpeningElement")] + list(f.by_type("IfcSpace"))
    counts=Counter(x.GlobalId for x in rows)
    if any(n!=1 for n in counts.values()):
        raise ValueError("duplicate product identity")
    return {x.GlobalId:x for x in rows}

def good(values, units, key):
    return key in values and units[key]==FIELD_UNIT[key[1]] and values[key]>0 and math.isfinite(values[key])

def closed_volume(e, disable):
    settings=ifcopenshell.geom.settings()
    settings.set("use-world-coords",True)
    settings.set("disable-opening-subtractions",disable)
    s=ifcopenshell.geom.create_shape(settings,e)
    v=np.asarray(s.geometry.verts,dtype=float).reshape(-1,3)
    tri=np.asarray(s.geometry.faces,dtype=np.int64).reshape(-1,3)
    if not len(v) or not len(tri) or not np.all(np.isfinite(v)) or tri.min()<0 or tri.max()>=len(v):
        raise ValueError("invalid mesh")
    # Welding by exact emitted positions only, no tolerance-driven repair.
    # Repeated coincident geometric indices of split per-face normals are normalized.
    p, mapping=np.unique(v,axis=0,return_inverse=True)
    tri=mapping[tri]
    a,b,c=p[tri[:,0]],p[tri[:,1]],p[tri[:,2]]
    area=np.linalg.norm(np.cross(b-a,c-a),axis=1)
    if np.any(area<=0) or not np.all(np.isfinite(area)):
        raise ValueError("degenerate triangles")
    directed=Counter()
    for x,y,z in tri.tolist(): directed.update(((x,y),(y,z),(z,x)))
    if any(n!=1 or directed[(y,x)]!=1 for (x,y),n in directed.items()):
        raise ValueError("mesh not oppositely edge-paired")
    shifted=p-p[0]
    volume=float(np.sum(np.einsum('ij,ij->i',shifted[tri[:,0]],np.cross(shifted[tri[:,1]],shifted[tri[:,2]])))/6)
    if not math.isfinite(volume) or volume<=0:
        raise ValueError("nonpositive signed volume")
    return volume

def qto_comparison(c,r):
    cr,rr=elements(c),elements(r)
    cu,ru=project_units(c),project_units(r)
    classes=defaultdict(Counter);missing=defaultdict(Counter)
    for guid,x in cr.items():
        cls=x.is_a().upper()
        if cls not in PROFILES:continue
        row=classes[cls]
        row["candidate_occurrences"]+=1
        y=rr.get(guid)
        if y is None:
            row["reference_guid_missing"]+=1;continue
        if x.is_a()!=y.is_a():
            row["class_mismatch"]+=1;continue
        tg1,tg2=getattr(x,"Tag",None),getattr(y,"Tag",None)
        if tg1!=tg2:
            row["tag_mismatch"]+=1;continue
        row["matched_class_guid_tag"]+=1
        if not tg1:row["tag_absent_both"]+=1
        cv,ct,cb=dimensional_qtos(x,cu)
        rv,rt,rb=dimensional_qtos(y,ru)
        qs,fields=PROFILES[cls]
        for field in fields:
            key=(qs,field)
            row["expected_matched_fields"]+=1
            if key in cb or key in rb or (key in cv and ct[key]!=FIELD_UNIT[field]) or (key in rv and rt[key]!=FIELD_UNIT[field]):
                row["ambiguous_or_unsupported_fields"]+=1
                continue
            a,b=good(cv,ct,key),good(rv,rt,key)
            row["candidate_positive_fields"]+=a
            row["reference_positive_fields"]+=b
            if a and b:
                row["both_positive_fields"]+=1
                row["numeric_match_within_1pct_or_1e_minus5_SI"]+=math.isclose(cv[key],rv[key],rel_tol=.01,abs_tol=1e-5)
            elif b:
                missing[cls][field]+=1
                row["typed_reference_positive_candidate_missing"]+=1
    return {"candidate_products":len(cr),"reference_products":len(rr),
            "classes":{k:dict(v) for k,v in sorted(classes.items())},
            "missing_positive_typed_reference_fields":{k:dict(v) for k,v in sorted(missing.items())}}

def review_census(c,r,report):
    if report.get("schema_version")!=4:
        raise ValueError("expected schema v4 takeoff")
    cr,rr=elements(c),elements(r)
    cu,ru=project_units(c),project_units(r)
    rows={}
    for x in report["elements"]:
        g=x["ifc_global_id"]
        if g in rows:raise ValueError("duplicate takeoff identity")
        rows[g]=x
    seen=set();counts=defaultdict(Counter);maximum={}
    def one(g,cls,field,qset,value,unit,kind):
        if (g,field) in seen:raise ValueError("duplicate review value")
        seen.add((g,field))
        if g not in cr or g not in rr or g not in rows: return
        a,b=cr[g],rr[g]
        if a.is_a().upper()!=cls or b.is_a().upper()!=cls or rows[g]["ifc_class"]!=cls or getattr(a,"Tag",None)!=getattr(b,"Tag",None):return
        if getattr(a,"Tag",None) is not None and rows[g]["element_id"]!=str(a.Tag):return
        key=(qset,field)
        av,at,ab=dimensional_qtos(a,cu);bv,bt,bb=dimensional_qtos(b,ru)
        if key in av or key in ab or key not in bv or key in bb:return
        if unit!=FIELD_UNIT.get(field) or bt[key]!=unit or value<=0 or not math.isfinite(value) or bv[key]<=0:return
        bucket=kind+":"+field
        counts[bucket]["matched_positive_reference_missing_standard_with_review"]+=1
        delta=abs(value-bv[key])
        maximum[bucket]=max(maximum.get(bucket,0.),delta)
        counts[bucket]["numeric_match_within_1pct_or_1e_minus5_SI"]+=math.isclose(value,bv[key],rel_tol=.01,abs_tol=1e-5)
        counts[bucket]["exact_numeric_match"]+=delta==0
    for g,x in rows.items():
        if x["ifc_class"]!="IFCWALL":continue
        for alt in x["review_alternatives"]:
            if alt.get("name")!="wall_location_curve_length" or alt.get("candidate_for")!="Length" or alt.get("review_required") is not True:continue
            q=alt["quantity"]
            if q.get("source")!="decoded_location_curve":continue
            one(g,"IFCWALL","Length","Qto_WallBaseQuantities",q["value"],q["unit"],"decoded_location_curve")
    names={"GrossFloorArea","NetFloorArea","GrossVolume"}
    methods={"unvoided_native_room_prism_net_volume_consensus_review","unvoided_native_room_prism_outline_area_review"}
    for x in report.get("supplemental_review_quantities",[]):
        if x["ifc_class"]!="IFCSPACE" or x["qto_set"]!="Qto_SpaceBaseQuantities" or x["field"] not in names or x["method"] not in methods:continue
        if x["ifc_global_id"] not in rows or x["element_id"]!=rows[x["ifc_global_id"]]["element_id"]:continue
        one(x["ifc_global_id"],"IFCSPACE",x["field"],x["qto_set"],x["value"],x["unit"],"source_room_prism_review")
    return {k:{**v,"maximum_absolute_si_difference":maximum[k]} for k,v in sorted(counts.items())}

def wall_diagnostics(ref):
    units=project_units(ref)
    stats=Counter(); max_net_error=0.; max_cut_volume=0.
    for w in ref.by_type("IfcWall"):
        stats["wall_instances"]+=1
        if not getattr(w,"HasOpenings",None):continue
        stats["with_declared_opening_relationships"]+=1
        vals,types,bad=dimensional_qtos(w,units)
        g=("Qto_WallBaseQuantities","GrossVolume"); n=("Qto_WallBaseQuantities","NetVolume")
        gs=("Qto_WallBaseQuantities","GrossSideArea"); ns=("Qto_WallBaseQuantities","NetSideArea")
        if good(vals,types,g) and good(vals,types,n):
            stats["positive_gross_and_net_volume"]+=1
            if math.isclose(vals[g],vals[n],rel_tol=1e-8,abs_tol=1e-8):stats["authored_gross_equals_net_volume"]+=1
            elif vals[g]<vals[n]:stats["authored_gross_below_net_volume"]+=1
        if good(vals,types,gs) and good(vals,types,ns):
            stats["positive_gross_and_net_side_area"]+=1
            if math.isclose(vals[gs],vals[ns],rel_tol=1e-8,abs_tol=1e-8):stats["authored_gross_equals_net_side_area"]+=1
            elif vals[gs]<vals[ns]:stats["authored_gross_below_net_side_area"]+=1
        try:
            gross=closed_volume(w,True);net=closed_volume(w,False)
        except ValueError as err:
            stats["kernel_volume_unqualified"]+=1
            if str(err) in {"invalid mesh","degenerate triangles","mesh not oppositely edge-paired","nonpositive signed volume"}:
                stats["kernel_refused:"+str(err)]+=1
            else:stats["kernel_refused:other_value_error"]+=1
            continue
        except (RuntimeError,TypeError,IndexError):
            stats["kernel_volume_unqualified"]+=1;stats["kernel_refused:shape_or_index_error"]+=1;continue
        stats["both_kernel_closed_volumes_measured"]+=1
        if net>gross+1e-8:stats["kernel_net_exceeds_before_openings"]+=1
        if gross-net>1e-8:
            stats["kernel_subtraction_positive"]+=1
            max_cut_volume=max(max_cut_volume,gross-net)
        else:stats["kernel_subtraction_absent_or_negligible"]+=1
        if good(vals,types,n):
            delta=abs(vals[n]-net)
            max_net_error=max(max_net_error,delta)
            if math.isclose(vals[n],net,rel_tol=.01,abs_tol=1e-5):
                stats["authored_net_matches_kernel_1pct_or_1e_minus5_SI"]+=1
            else:stats["authored_net_differs_from_kernel"]+=1
        if gross-net>1e-8 and good(vals,types,g) and good(vals,types,n) and vals[g]<=vals[n]+1e-8:
            stats["review_gross_not_distinct_despite_kernel_cut"]+=1
    return {"counts":dict(stats), "max_net_volume_abs_difference_m3":max_net_error,
            "max_kernel_subtraction_volume_m3":max_cut_volume,
            "scope":"diagnostic only: IFC bodies can already be cut, joined walls lack independent unjoined gross source proof; kernel before-opening geometry is not automatically standard GrossVolume"}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--case",nargs=3,action="append",metavar=("LABEL","CANDIDATE_IFC","REFERENCE_IFC"),default=[])
    p.add_argument("--reference-only",action="append",nargs=2,metavar=("LABEL","REFERENCE_IFC"),default=[])
    p.add_argument("--report",nargs=2,action="append",metavar=("LABEL","TAKEOFF_JSON"),default=[])
    a=p.parse_args(); out={}
    if not a.case and not a.reference_only:raise ValueError("no cases")
    reports=dict(a.report)
    if len(reports)!=len(a.report):raise ValueError("duplicate report input")
    for name,c,r in a.case:
        if name in out:raise ValueError("duplicate case")
        c,r=ifcopenshell.open(c),ifcopenshell.open(r)
        out[name]={"typed_quantity_census":qto_comparison(c,r),"reference_element_quantity_sets":len(r.by_type("IfcElementQuantity")),"reference_opening_wall_diagnostics":wall_diagnostics(r)}
        if name in reports:
            out[name]["existing_review_census"]=review_census(c,r,json.loads(Path(reports.pop(name)).read_text()))
    if reports:raise ValueError("report without matching case")
    for name,r in a.reference_only:
        if name in out:raise ValueError("duplicate case")
        r=ifcopenshell.open(r)
        out[name]={"reference_only":True,"reference_element_quantity_sets":len(r.by_type("IfcElementQuantity")),"reference_opening_wall_diagnostics":wall_diagnostics(r)}
    print(json.dumps({"ifcopenshell_version":ifcopenshell.version,"cases":out},indent=2))
if __name__=="__main__":main()
