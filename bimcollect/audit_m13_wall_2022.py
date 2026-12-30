#!/usr/bin/env python3
"""Independent native same-save 2022 wall Height gate.

Reference geometry is a set of vertical side-profile layer extrusions.
Measure Z spans in each transformed native IFC sweep, not candidate bounds,
names, volume/area division, or box shortcuts. Explicit IFC reference Qto
must be unique and dimensionally typed. Gross/net remains unapproved where
opening cuts cause contradictory layer-body semantics. No local model copies
or geometry derivatives are retained by this audit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import ifcopenshell
import numpy as np
from ifcopenshell.util.placement import get_axis2placement

from member_section_oracle import _polygon_area
from quantity_oracle import DIMENSIONS, dimensional_qtos, finite_number, project_units, scale
from room_prism_oracle import _horizontal_product, _horizontal_context
from run_m10_regression import approval_key, report_extension
from run_m13_quantity_regression import occurrence_qto_set_counts, diagnostic_delta, room_approvals
from verify_recovery_geometry import signatures
from verify_takeoff import elements

QTO = "Qto_WallBaseQuantities"
METHOD = "native_2022_closed_layered_wall_span_confirmed"
PINS = {
    "rvt-holdout-2022": (
        "59216547964bf69855fb14260cd52fa41c2d0e2ffba63c96ec4ca33d2307788f",
        "7d0a01d7258256977aa95726a07b48c971ff4d0fc01d2049e6e9129e5ba33be5",10,
    ),
    "rvt-holdout-office-2022": (
        "1b421b8b717a030acb5eef600191b62d1bcbc9eae2f095c4193e2ba78f2c639e",
        "3a2057868fbdc10463ce4661ed78ce03b925e6b80cc614538feba48c89f9bb64",9,
    ),
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def near(a,b,rel=1e-8,abs_tol=1e-8):
    return math.isclose(a,b,rel_tol=rel,abs_tol=abs_tol)


def reference_layer_spans(element, units):
    """Validate direct side-profile sweeps and independently measure all heights."""
    if not element.is_a("IfcWall") or not _horizontal_product(element):
        return None
    try:
        body = [r for r in element.Representation.Representations
                if r.RepresentationIdentifier == "Body"]
        if len(body) != 1 or len(body[0].Items) < 2 or not _horizontal_context(body[0]):
            return None
        unit = scale(units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if unit is None:
            return None
        bounds = []
        areas = []
        depths = []
        for solid in body[0].Items:
            if solid.is_a() != "IfcExtrudedAreaSolid":
                return None
            profile = solid.SweptArea
            if profile.is_a() != "IfcArbitraryClosedProfileDef" or profile.ProfileType != "AREA":
                return None
            curve = profile.OuterCurve
            if curve.is_a() != "IfcIndexedPolyCurve" or curve.Segments:
                return None
            coords = np.array(curve.Points.CoordList,dtype=float)
            if (coords.ndim != 2 or coords.shape[1] != 2 or len(coords) < 4
                    or not np.isfinite(coords).all() or not np.allclose(coords[0],coords[-1],atol=1e-8,rtol=0)):
                return None
            area = _polygon_area(curve)
            if area is None or not finite_number(area) or area <= 0:
                return None
            direction = np.asarray(solid.ExtrudedDirection.DirectionRatios,dtype=float)
            if direction.shape != (3,) or not np.isfinite(direction).all() or not np.allclose(abs(direction),[0,0,1],atol=1e-9,rtol=0):
                return None
            depth = solid.Depth
            if not finite_number(depth) or depth <= 0:
                return None
            tr = get_axis2placement(solid.Position)
            # Thickness extrusion is horizontal and the side-profile plane is
            # vertical. Full transforms (including reflected axis sign) are read.
            if tr.shape != (4,4) or not np.isfinite(tr).all() or not np.allclose(
                tr[:3,:3].T @ tr[:3,:3], np.eye(3), atol=1e-8, rtol=0
            ) or abs(tr[2,2]) > 1e-9:
                return None
            xyz1 = np.c_[coords,np.zeros(len(coords)),np.ones(len(coords))]
            xyz2 = xyz1.copy()
            xyz2[:,2] += direction[2]*depth
            heights = np.concatenate(((xyz1 @ tr.T)[:,2],(xyz2 @ tr.T)[:,2]))
            lo,hi = float(heights.min()),float(heights.max())
            if not finite_number(lo) or not finite_number(hi) or hi <= lo:
                return None
            bounds.append((lo*unit,hi*unit))
            areas.append(area*unit**2)
            depths.append(depth*unit)
        first_lo,first_hi = bounds[0]
        if not all(near(lo,first_lo) and near(hi,first_hi) for lo,hi in bounds):
            return None
        return {
            "height":first_hi-first_lo,"width":sum(depths),
            "layer_body_net_volume":sum(a*d for a,d in zip(areas,depths)),
            "largest_layer_side_area":max(areas),
            "explicit_openings":len(element.HasOpenings),
            "layers":len(depths)
        }
    except (AttributeError,TypeError,ValueError,RuntimeError):
        return None


def fixture_reference(fixture, source, prior_dir, reference):
    rvt_sha,ifc_sha,count=PINS[fixture]
    require(digest(source)==rvt_sha and digest(reference)==ifc_sha,"source/reference pin mismatch")
    b,r=(ifcopenshell.open(str(p)) for p in (Path(prior_dir)/"model.ifc",reference))
    bu,ru=map(project_units,(b,r))
    be,re=map(elements,(b,r))
    refs={}
    mismatches=[]
    for guid,wall in re.items():
        if wall.is_a() != "IfcWall":
            continue
        require(guid in be and be[guid].is_a()=="IfcWall" and be[guid].Tag==wall.Tag,
                "A matched wall lacks unique exact prior identity")
        q,qu,qbad=dimensional_qtos(wall,ru,reference=True)
        p,pu,pbad=dimensional_qtos(be[guid],bu)
        h=(QTO,"Height")
        w=(QTO,"Width")
        geo=reference_layer_spans(wall,ru)
        require(geo and h in q and h not in qbad and qu[h]=="m"
                and h not in p and h not in pbad and w in q and w in p
                and pu[w]==qu[w]=="m", "Not uniquely missing native reference Height or typed width")
        require(near(geo["height"],q[h]) and near(geo["width"],q[w])
                and near(p[w],q[w],rel=1e-5,abs_tol=5.1e-7),
                "Native layer geometry or old width disagrees with reference")
        refs[guid]=(wall.Tag,q[h],geo["height"])
        for fld,g in [("NetVolume",geo["layer_body_net_volume"]),("NetSideArea",geo["largest_layer_side_area"])]:
            key=(QTO,fld)
            require(key in q and key not in qbad,"Native held net quantity unavailable")
            mismatches.append((fld,abs(g/q[key]-1)))
        require(geo["explicit_openings"]>0 and near(q[(QTO,"GrossVolume")],q[(QTO,"NetVolume")])
                and near(q[(QTO,"GrossSideArea")],q[(QTO,"NetSideArea")]),
                "The measured gross/net refusal assumptions changed")
    require(len(refs)==count,"Reference wall cohort changed")
    stats={}
    for fld in ("NetVolume","NetSideArea"):
        errors=[v for key,v in mismatches if key==fld]
        stats[fld]={"explicit_reference_vs_layer_geometry_disagreement":sum(v>1e-4 for v in errors),
                    "worst_relative_disagreement":max(errors,default=0.0)}
    return b,r,refs,stats


def audit(fixture,source,prior_dir,reference,candidate_dir=None,extra_approved=None,allow_subset=False):
    b,r,refs,stats=fixture_reference(fixture,source,prior_dir,reference)
    result={"reference_wall_height_missing":len(refs),
            "reference_layer_geometry_height_matches":len(refs),
            "gross_net_refused_measurement":stats,
            "independent_room_seven_face_withheld_fields":4 if fixture=="rvt-holdout-2022" else 0,
            "expected_wall_approval":[{"ifc_global_id":guid,"element_id":tag,"qto_set":QTO,
                "field":"Height","method":METHOD} for guid,(tag,_,_) in sorted(refs.items())]}
    if candidate_dir is None:
        return result
    prior_dir,candidate_dir=map(Path,(prior_dir,candidate_dir))
    require(digest(prior_dir/"colors.json")==digest(candidate_dir/"colors.json"),"Changed colors")
    prior,current=(json.loads((p/"takeoff.json").read_text()) for p in (prior_dir,candidate_dir))
    expected={approval_key(row) for row in result["expected_wall_approval"]}
    if extra_approved:
        # Other independent lanes only via explicit approved list, never
        # dynamically accepted because they happened to be emitted.
        all_extra=json.loads(Path(extra_approved).read_text())
        extra={approval_key(row) for row in all_extra.get(fixture,[])}
        require(len(extra)==len(all_extra.get(fixture,[])),"Duplicate extra approval")
        allowed_sets={QTO,"Qto_DoorBaseQuantities","Qto_WindowBaseQuantities","Qto_SpaceBaseQuantities"}
        require(all(x[2] in allowed_sets and (x[2]!=QTO or x in expected) for x in extra),
                "Extra approvals cannot admit disputed wall or unrelated fields")
        room_extra={x for x in extra if x[2]=="Qto_SpaceBaseQuantities"}
        require(not room_extra or room_extra==room_approvals(prior, "house22" if fixture=="rvt-holdout-2022" else "office22"),"Extra room approved keys differ from prior exact review cohort")
        opening_extra={x for x in extra if x[2] in ("Qto_DoorBaseQuantities","Qto_WindowBaseQuantities")}
        opening_fields={}
        for x in opening_extra:
            require(x[3] in ("Height","Width") and x[4]=="native_legacy_opening_type_and_cut_nominal_dimension",
                    "Unproven extra opening method or field")
            opening_fields.setdefault((x[0],x[1],x[2]),set()).add(x[3])
        require(all(fs=={"Width","Height"} for fs in opening_fields.values()),"Incomplete approved opening pair")
        expected |= extra
    # Other lanes have separate source/reference/geometry oracles. Only
    # their exact independently prepared owner keys can change the general
    # report. Opening quantities each create one previously missing set.
    expected_opening_sets={(k[0],k[2]) for k in expected if k[2] in
        ("Qto_DoorBaseQuantities","Qto_WindowBaseQuantities")}
    require(len(expected_opening_sets) in (0,15 if fixture=="rvt-holdout-2022" else 14),"Unexpected exact approved opening set census")
    ext=report_extension(prior,current,expected,allow_subset)
    c=ifcopenshell.open(str(candidate_dir/"model.ifc"))
    require(signatures(b)==signatures(c),"Non-Qto IFC graph changed")
    be,ce=map(elements,(b,c))
    require(be.keys()==ce.keys(),"Changed identity")
    bu,cu=map(project_units,(b,c))
    old={(row["ifc_global_id"],row["qto_set"],row["field"]) for row in prior.get("recovered_quantities",[])}
    new={(row["ifc_global_id"],row["qto_set"],row["field"]):row for row in current.get("recovered_quantities",[])
          if (row["ifc_global_id"],row["qto_set"],row["field"]) not in old}
    actual=set()
    newsets=set()
    errs=[]
    for guid,element in be.items():
        require(element.is_a()==ce[guid].is_a(),"Changed class")
        p,pu,pbad=dimensional_qtos(element,bu)
        n,nu,nbad=dimensional_qtos(ce[guid],cu)
        require(p.keys()<=n.keys() and pbad==nbad,"Changed unresolved or existing Qto")
        require(all(p[key]==n[key] and pu[key]==nu[key] for key in p),"Changed existing Qto value/type")
        for key in n.keys()-p.keys():
            k=(guid,*key);actual.add(k)
            require(k in new and approval_key(new[k]) in expected,"Unexpected IFC addition")
            before_sets=occurrence_qto_set_counts(b,element)
            after_sets=occurrence_qto_set_counts(c,ce[guid])
            require(before_sets[key[0]] in (0,1) and after_sets[key[0]]==1,"Ambiguous target Qto set")
            if not before_sets[key[0]]:
                newsets.add((guid,key[0]))
            row=new[k]
            require(nu[key]==row["unit"] and near(n[key],row["value"],rel=1e-12,abs_tol=5.1e-7),"Report/writer mismatch")
            if key[0]==QTO:
                require(guid in refs and key[1]=="Height" and row["method"]==METHOD,"Unproven wall field")
                tag,explicit,geometry=refs[guid]
                require(row["element_id"]==element.Tag==ce[guid].Tag==tag,"Wall identity mismatch")
                err=max(abs(row["value"]/explicit-1),abs(row["value"]/geometry-1))
                require(err<=1e-4,"Wall Height disagrees with explicit reference or independent geometry")
                errs.append(err)
    require(actual==set(new),"Actual/new report Qto additions mismatch")
    require(newsets==expected_opening_sets or (allow_subset and newsets<=expected_opening_sets),"Only approved opening sets may be newly created")
    delta=diagnostic_delta(json.loads((prior_dir/"diagnostics.json").read_text()),
        json.loads((candidate_dir/"diagnostics.json").read_text()),len(newsets))
    result.update(approved_new_opening_sets=len(newsets),only_diagnostics_delta=delta)
    result.update(ext)
    result.update(wall_height_verified=len(errs),worst_wall_height_relative_error=max(errs,default=0.0))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture",choices=PINS)
    p.add_argument("source",type=Path)
    p.add_argument("prior",type=Path)
    p.add_argument("reference",type=Path)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--extra-approved",type=Path)
    p.add_argument("--allow-subset",action="store_true",help="Research only, not final acceptance")
    a=p.parse_args()
    print(json.dumps(audit(a.fixture,a.source,a.prior,a.reference,a.candidate,a.extra_approved,a.allow_subset),indent=2))
if __name__=="__main__":
    main()
