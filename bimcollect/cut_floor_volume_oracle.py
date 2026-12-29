"""Independent reference-only stacked, straight-ring full-through-cut floor net volume.

The original M6 perimeter-defect classification is untouched: the actual
reference profile supplies an outer ring, interior rings and each actual
extrusion depth. Require contiguous same-profile layers and exactly matching
explicit through-openings, then integrate physical net area times layer depth.
No volumetric quantity values, candidate geometry, or RVT evidence are used.
"""
from __future__ import annotations
import argparse
import json
import math
from quantity_oracle import DIMENSIONS, finite_number, project_units, scale, dimensional_qtos
from curved_slab_perimeter_oracle import (_profile_measurements, _transformed_profile,
                                         reference_cut_floor_outer_perimeter, is_additional_floor_perimeter_unit_defect)
from room_voided_prism_oracle import subtract_holes
from room_prism_oracle import _horizontal_product, _horizontal_context, _horizontal_placement
METHOD = "native_level_cut_floor_closed_saved_prism_net_volume"
KEY = ("Qto_SlabBaseQuantities", "NetVolume")
RELATED_METHODS={"Width":"revit2024_compound_floor_native_total_layer_thickness",
                 "Depth":"revit2024_level_compound_floor_last_native_layer_depth",
                 "GrossVolume":"revit2024_level_compound_floor_qto_area_times_last_layer_depth",
                 "Perimeter":"native_level_sketch_inner_voids_outer_perimeter"}
FIELD_UNITS={"Width":"m","Depth":"m","GrossVolume":"m3","Perimeter":"m"}

def reference_cut_floor_volume(element,units):
    try:
        if element.is_a()!="IfcSlab" or not _horizontal_product(element):
            return None
        factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
        if factor is None or reference_cut_floor_outer_perimeter(element,units) is None:
            return None
        rows=_profile_measurements(element,units,True)
        if rows is None or len(rows)<2 or any(r[2] for r in rows):
            return None
        area=subtract_holes([r[0] for r in rows])
        if area is None:
            return None
        bodies=[r for r in element.Representation.Representations if r.RepresentationIdentifier=="Body"]
        if len(bodies)!=1 or not _horizontal_context(bodies[0]):
            return None
        spans=[]
        for item in bodies[0].Items:
            if not _horizontal_placement(item.Position):
                return None
            row=_transformed_profile(item,factor,True)
            if row is None:
                return None
            spans.append(row[1])
        # Openings must be placed rigidly in the actual slab coordinates.
        for rel in element.HasOpenings:
            opening=rel.RelatedOpeningElement
            if not _horizontal_product(opening):
                return None
            rep=[r for r in opening.Representation.Representations if r.RepresentationIdentifier=="Body"]
            if len(rep)!=1 or not _horizontal_context(rep[0]) or len(rep[0].Items)!=1:
                return None
            if not _horizontal_placement(rep[0].Items[0].Position):
                return None
        spans.sort()
        if not spans or any(abs(a[1]-b[0])>1e-5 for a,b in zip(spans,spans[1:])):
            return None
        net=area*math.fsum(b-a for a,b in spans)
        return net if finite_number(net) and net>0 else None
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError):
        return None

def reference_compound_dimensions(element,units):
    """Physical full-stack width plus unique final layer depth and volume.

    Independent body measures, not Qto values or presumed layer thickness.
    Actual IFC surface style must uniquely name each material constituent and
    its explicit complex layer Width must corroborate the extrusion depth.
    Last body item must be the unique thickest bottom layer, all other layers
    contiguous above; this narrow rule refuses ambiguous ordering.
    """
    try:
        if reference_cut_floor_volume(element,units) is None:return None
        factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
        rows=_profile_measurements(element,units,True)
        area=subtract_holes([r[0] for r in rows])
        rep=next(r for r in element.Representation.Representations if r.RepresentationIdentifier=="Body")
        if len(rep.Items)<2:return None
        names=[]; spans=[]; depths=[]
        for body in rep.Items:
            styled=body.StyledByItem
            if len(styled)!=1 or len(styled[0].Styles)!=1:return None
            style=styled[0].Styles[0]
            if style.is_a()!="IfcSurfaceStyle" or not style.Name:return None
            names.append(style.Name)
            span=_transformed_profile(body,factor,True)[1]
            spans.append(span);depths.append(span[1]-span[0])
        if len(set(names))!=len(names):return None
        associations=[r.RelatingMaterial for r in element.HasAssociations if r.is_a("IfcRelAssociatesMaterial")]
        if len(associations)!=1 or associations[0].is_a()!="IfcMaterialConstituentSet":return None
        materials=[c.Name for c in associations[0].MaterialConstituents]
        if len(materials)!=len(names) or set(materials)!=set(names):return None
        layer_widths={}
        sets=[]
        for rel in element.IsDefinedBy:
            if not rel.is_a("IfcRelDefinesByProperties"):continue
            ps=rel.RelatingPropertyDefinition
            if ps.is_a()=="IfcElementQuantity" and ps.Name==KEY[0]:sets.append(ps)
        if len(sets)!=1:return None
        for q in sets[0].Quantities:
            if q.is_a()!="IfcPhysicalComplexQuantity":continue
            if q.Discrimination!="Layer" or not q.Name or q.Name in layer_widths or len(q.HasQuantities)!=1:return None
            w=q.HasQuantities[0]
            if w.is_a()!="IfcQuantityLength" or w.Name!="Width":return None
            unit_factor=scale(w.Unit or units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
            if unit_factor is None or not finite_number(w.LengthValue) or w.LengthValue<=0:return None
            layer_widths[q.Name]=w.LengthValue*unit_factor
        if set(layer_widths)!=set(names) or any(not math.isclose(layer_widths[n],d,rel_tol=1e-6,abs_tol=1e-7) for n,d in zip(names,depths)):return None
        # The source semantic last-layer measure must be unambiguous by
        # physical geometry: source order from top to bottom, unique maximum.
        if any(abs(a[0]-b[1])>1e-5 for a,b in zip(spans,spans[1:])) or any(depths[-1]<=d+1e-6 for d in depths[:-1]):return None
        return {"Width":math.fsum(depths),"Depth":depths[-1],"GrossVolume":area*depths[-1],"Perimeter":rows[0][1]}
    except (AttributeError,TypeError,ValueError,OverflowError,RuntimeError,StopIteration):
        return None

def row_key(row):
    return row["ifc_global_id"],row["qto_set"],row["field"]

def audit(reference,report,prior_report=None):
    import ifcopenshell
    ref=ifcopenshell.open(reference)
    units=project_units(ref)
    prior=set() if prior_report is None else {row_key(r) for r in json.load(open(prior_report,encoding="utf8")).get("recovered_quantities",[])}
    allrows=[r for r in json.load(open(report,encoding="utf8")).get("recovered_quantities",[]) if row_key(r) not in prior]
    rows=[r for r in allrows if r.get("method")==METHOD]
    failures=[]; worst=0.; related_seen=0; related_verified=0; related_worst=0.; perimeter_defects=0
    for row in rows:
        try:e=ref.by_guid(row["ifc_global_id"])
        except RuntimeError:e=None
        value=reference_cut_floor_volume(e,units) if e is not None else None
        if (value is None or (row.get("qto_set"),row.get("field"))!=KEY or row.get("unit")!="m3"
            or not finite_number(row.get("value")) or row["value"]<=0):
            failures.append({"element_id":row.get("element_id"),"status":"geometry_unavailable"})
            continue
        error=abs(row["value"]/value-1);worst=max(error,worst)
        if error>1e-4:
            failures.append({"element_id":row.get("element_id"),"status":"geometry_mismatch","relative_error":error})
        related=[r for r in allrows if r["ifc_global_id"]==row["ifc_global_id"] and r is not row]
        if not related:continue
        dims=reference_compound_dimensions(e,units)
        refq,refunit,unresolved=dimensional_qtos(e,units,reference=True)
        for other in related:
            related_seen+=1
            field=other.get("field"); key=(other.get("qto_set"),field)
            measurement=dims.get(field) if dims else None
            # Perimeter does not require structural last-layer semantics.
            if field=="Perimeter":measurement=reference_cut_floor_outer_perimeter(e,units)
            if (field not in RELATED_METHODS or other.get("method")!=RELATED_METHODS[field] or key[0]!=KEY[0]
                or other.get("unit")!=FIELD_UNITS[field] or measurement is None or not finite_number(other.get("value")) or other["value"]<=0):
                failures.append({"element_id":row.get("element_id"),"field":field,"status":"related_geometry_unavailable"});continue
            rel=abs(other["value"]/measurement-1);related_worst=max(rel,related_worst)
            if rel>1e-4:
                failures.append({"element_id":row.get("element_id"),"field":field,"status":"related_geometry_mismatch","relative_error":rel});continue
            if field=="Perimeter" and is_additional_floor_perimeter_unit_defect(ref,e,key,units):
                perimeter_defects+=1
            elif key in unresolved or key not in refq or refunit.get(key)!=FIELD_UNITS[field] or not math.isclose(other["value"],refq[key],rel_tol=.01,abs_tol=1e-5):
                failures.append({"element_id":row.get("element_id"),"field":field,"status":"related_reference_unavailable_or_mismatch"});continue
            related_verified+=1
    net_failures=sum("field" not in f for f in failures)
    return {"checked":len(rows),"geometry_verified":len(rows)-net_failures,"worst_relative_error":worst,
            "related_new_fields_checked":related_seen,"related_new_fields_verified":related_verified,
            "related_worst_relative_error":related_worst,"related_documented_perimeter_unit_defects":perimeter_defects,
            "failures":failures}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference");p.add_argument("takeoff");p.add_argument("prior",nargs="?")
    args=p.parse_args();out=audit(args.reference,args.takeoff,args.prior)
    print(json.dumps(out,indent=2));raise SystemExit(bool(out["failures"]))
