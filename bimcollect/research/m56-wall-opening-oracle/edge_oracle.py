#!/usr/bin/env python3
"""Narrow synthetic IFC4 wall-opening oracle; not an RVT or general IFC validator."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys
import uuid

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape

from quantity_oracle import DIMENSIONS, dimensional_qtos, project_units, scale

LABEL = "M56 synthetic opening oracle"
QSET = "Qto_WallBaseQuantities"
FIELDS = {"Length": "m", "Width": "m", "Height": "m",
          "GrossFootprintArea": "m2", "GrossSideArea": "m2",
          "NetSideArea": "m2", "GrossVolume": "m3", "NetVolume": "m3"}
TAGS = ("control", "interior", "base")
ORIGINS = ((0., 0., 0.), (0., 5., 0.), (0., 10., 0.))
TOL = 1e-8
MAX_BYTES = 1 << 20


def guid(label):
    return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,
        "https://example.invalid/rvt-rs/m56/" + label).hex)


def close(a, b):
    return math.isfinite(a) and math.isclose(a, b, rel_tol=TOL, abs_tol=TOL)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def generate(variant="clean", unit="m"):
    """Author intentionally synthetic identical-prism walls. Poison both IFC and sidecar."""
    if variant not in ("clean", "poisoned") or unit not in ("m", "mm"):
        raise ValueError("unsupported generation mode")
    f = ifcopenshell.file(schema="IFC4")
    f.header.file_name.name = "m56-synthetic.ifc"
    f.header.file_name.time_stamp = "1970-01-01T00:00:00"
    f.header.file_name.author = ("Synthetic test",)
    f.header.file_name.organization = ("Synthetic test",)
    e = f.create_entity
    factor = 1000. if unit == "mm" else 1.
    point = lambda *v: e("IfcCartesianPoint", tuple(float(x)*factor for x in v))
    axis = lambda *v: e("IfcAxis2Placement3D", Location=point(*v))
    place = lambda xyz, parent=None: e("IfcLocalPlacement", PlacementRelTo=parent,
                                       RelativePlacement=axis(*xyz))
    context = e("IfcGeometricRepresentationContext", ContextIdentifier="Model",
                ContextType="Model", CoordinateSpaceDimension=3,
                Precision=1e-6*factor, WorldCoordinateSystem=axis(0,0,0))
    units = [e("IfcSIUnit", UnitType=dim[0], Name=dim[3],
               Prefix="MILLI" if unit == "mm" else None)
             for dim in DIMENSIONS.values()]
    f.create_entity("IfcProject", GlobalId=guid("project"), Name=LABEL,
                    RepresentationContexts=[context],
                    UnitsInContext=e("IfcUnitAssignment", Units=units))

    def body(length, width, height):
        profile = e("IfcRectangleProfileDef", ProfileType="AREA",
                    Position=e("IfcAxis2Placement2D", Location=point(length/2,width/2)),
                    XDim=length*factor, YDim=width*factor)
        solid = e("IfcExtrudedAreaSolid", SweptArea=profile, Position=axis(0,0,0),
                  ExtrudedDirection=e("IfcDirection", (0.,0.,1.)), Depth=height*factor)
        return e("IfcProductDefinitionShape", Representations=[
            e("IfcShapeRepresentation", ContextOfItems=context,
              RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[solid])])

    rows=[]
    for tag, xyz in zip(TAGS, ORIGINS):
        wall=e("IfcWall", GlobalId=guid(tag), Name=tag, Tag=tag,
               ObjectPlacement=place(xyz), Representation=body(5,.2,3), PredefinedType="STANDARD")
        if tag != "control":
            opening=e("IfcOpeningElement", GlobalId=guid(tag+"-cut"),
                      Name=tag+"-cut", Tag=tag+"-cut", PredefinedType="OPENING",
                      ObjectPlacement=place((2.,0.,.5 if tag=="interior" else 0.),wall.ObjectPlacement),
                      Representation=body(1,.2,2))
            e("IfcRelVoidsElement", GlobalId=guid(tag+"-void"), RelatingBuildingElement=wall,
              RelatedOpeningElement=opening)
        net_area, net_volume = (15., 3.) if tag=="control" else (13.,2.6)
        bad = tag=="base" and variant=="poisoned"
        vals={"Length":5., "Width":.2, "Height":3., "GrossFootprintArea":1.,
              "GrossSideArea":net_area if bad else 15., "NetSideArea":net_area,
              "GrossVolume":net_volume if bad else 3., "NetVolume":net_volume}
        quantities=[]
        for name, value in vals.items():
            cls, dim=next((c,d) for c,d in DIMENSIONS.items() if d[1]==FIELDS[name])
            quantities.append(e(cls, Name=name, **{dim[2]:value*factor**dim[4]}))
        group=e("IfcElementQuantity", GlobalId=guid(tag+"-qto"), Name=QSET, Quantities=quantities)
        e("IfcRelDefinesByProperties", GlobalId=guid(tag+"-qrel"),
          RelatedObjects=[wall], RelatingPropertyDefinition=group)
        rows.append({"ifc_global_id":wall.GlobalId,"ifc_global_id_source":"generated_ifc_guid",
                    "ifc_class":"IFCWALL","element_id":tag,"geometry_source":None,
                    "bounding_box_approximation":False,"review_alternatives":[],
                    "conflicting_fields":[],"missing_fields":[],"diagnostics":{},
                    "quantities":{k:{"value":v,"unit":FIELDS[k],"source":"exported_ifc_qto"} for k,v in vals.items()}})
    report={"schema_version":4,"coverage_by_class":{"IFCWALL":{"elements":3,"expected_fields":24,
            "reported_fields":24,"missing_fields":0,"missing_fields_with_review_alternative":0}},
            "elements":rows,"recovered_quantities":[],"supplemental_review_quantities":[]}
    return f, report


def vec(values, n):
    v=tuple(float(x) for x in values)
    require(len(v)==n and all(math.isfinite(x) for x in v),"nonfinite_or_dimensional_coordinate")
    return v


def matches(v, expected):
    return len(v)==len(expected) and all(close(x,y) for x,y in zip(v,expected))


def direction(entity, expected):
    return entity is None or matches(vec(entity.DirectionRatios,len(expected)),expected)


def placement(a, units, n=3):
    require(a is not None and a.is_a()==("IfcAxis2Placement3D" if n==3 else "IfcAxis2Placement2D"),
            "unsupported_placement")
    if n==3:
        require(direction(a.Axis,(0,0,1)),"nonvertical_axis")
    require(direction(a.RefDirection,(1,0,0) if n==3 else (1,0)),"rotated_frame")
    return tuple(x*units for x in vec(a.Location.Coordinates,n))


def box(product, factor, expected):
    reps=product.Representation.Representations
    require(len(reps)==1 and reps[0].RepresentationIdentifier=="Body" and
            reps[0].RepresentationType=="SweptSolid" and len(reps[0].Items)==1,
            "unsupported_body_representation")
    solid=reps[0].Items[0]
    require(solid.is_a()=="IfcExtrudedAreaSolid" and direction(solid.ExtrudedDirection,(0,0,1))
            and solid.ExtrudedDirection is not None and matches(placement(solid.Position,factor),(0,0,0)),
            "unsupported_sweep")
    p=solid.SweptArea
    require(p.is_a()=="IfcRectangleProfileDef" and p.ProfileType=="AREA","unsupported_profile")
    dims=(float(p.XDim)*factor,float(p.YDim)*factor,float(solid.Depth)*factor)
    require(matches(dims,expected),"outside_exact_synthetic_dimensions")
    require(matches(placement(p.Position,factor,2),(dims[0]/2,dims[1]/2)),"off_center_profile")
    return dims


def kernel_volume(product, gross):
    s=ifcopenshell.geom.settings()
    s.set("disable-opening-subtractions",gross)
    s.set("weld-vertices",True)
    result=ifcopenshell.geom.create_shape(s,product)
    g=result.geometry  # retain shape wrapper while reading arrays
    pts=g.verts; tris=g.faces
    require(len(tris)>0 and len(tris)%3==0 and len(pts)%3==0 and
            all(math.isfinite(v) for v in pts),"bad_kernel_mesh")
    edges=Counter(); directed=Counter()
    ymin,ymax=min(pts[1::3]),max(pts[1::3])
    require(close(ymax-ymin,.2),"kernel_thickness_disagrees")
    sides=[0.,0.]
    for i in range(0,len(tris),3):
        a,b,c=tris[i:i+3]
        require(len({a,b,c})==3 and 0<=min(a,b,c)<=max(a,b,c)<len(pts)//3,"bad_kernel_triangle")
        p,q,r=(pts[3*v:3*v+3] for v in (a,b,c))
        u,v=([q[i]-p[i] for i in range(3)],[r[i]-p[i] for i in range(3)])
        cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        area=.5*math.hypot(*cross)
        require(area>0 and math.isfinite(area),"kernel_degenerate_triangle")
        for j,y in enumerate((ymin,ymax)):
            if all(close(vertex[1],y) for vertex in (p,q,r)):
                sides[j]+=area
        for x,y in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((x,y)))]+=1
            directed[(x,y)]+=1
    require(all(n==2 and directed[(a,b)]==directed[(b,a)]==1 for (a,b),n in edges.items()),
            "kernel_mesh_not_closed_or_oriented")
    volume=ifcopenshell.util.shape.get_volume(g)
    require(math.isfinite(volume) and volume>0,"invalid_kernel_volume")
    return volume,sides


def audit_model(model):
    """Require precisely our synthetic fixture's topology, placement and dimensions.
    No use of authored quantity values to derive expected measurements."""
    require(model.schema=="IFC4","unsupported_schema")
    projects=model.by_type("IfcProject")
    require(len(projects)==1 and projects[0].Name==LABEL and projects[0].GlobalId==guid("project"),
            "not_generated_synthetic_scope")
    roots=[x.GlobalId for x in model.by_type("IfcRoot")]
    require(None not in roots and len(set(roots))==len(roots),"duplicate_or_missing_root_guid")
    units=project_units(model)
    factor=scale(units.get("LENGTHUNIT"),DIMENSIONS["IfcQuantityLength"])
    require(factor is not None and factor>0 and all(scale(units.get(d[0]),d) is not None for d in DIMENSIONS.values()),
            "unsupported_or_ambiguous_units")
    contexts=projects[0].RepresentationContexts
    require(len(contexts)==1 and contexts[0].is_a()=="IfcGeometricRepresentationContext"
            and contexts[0].CoordinateSpaceDimension==3 and
            matches(placement(contexts[0].WorldCoordinateSystem,factor),(0,0,0)),
            "unsupported_project_context")
    require(all(r.ContextOfItems==contexts[0] for r in model.by_type("IfcShapeRepresentation")),
            "unsupported_shape_context")
    require(not model.by_type("IfcRelConnectsElements") and not model.by_type("IfcRelAggregates") and
            not model.by_type("IfcRelNests") and not model.by_type("IfcRelFillsElement"),
            "joined_decomposed_or_filled_scope")
    walls=model.by_type("IfcWall")
    require(len(walls)==3 and {w.Tag for w in walls}==set(TAGS) and
            len(model.by_type("IfcElement"))==5 and len(model.by_type("IfcOpeningElement"))==2
            and len(model.by_type("IfcRelVoidsElement"))==2,"unexpected_fixture_topology")
    require(len(model.by_type("IfcRelDefinesByProperties"))==3 and
            len(model.by_type("IfcElementQuantity"))==3,
            "unexpected_quantity_relations_or_definitions")
    rows=[]; disagreements=[]
    for tag, origin in zip(TAGS,ORIGINS):
        wall=next(w for w in walls if w.Tag==tag)
        require(wall.is_a()=="IfcWall" and wall.GlobalId==guid(tag)
                and wall.PredefinedType=="STANDARD","wrong_wall_identity_or_type")
        wp=wall.ObjectPlacement
        require(wp.is_a()=="IfcLocalPlacement" and wp.PlacementRelTo is None
                and matches(placement(wp.RelativePlacement,factor),origin),"unsupported_wall_placement")
        l,w,h=box(wall,factor,(5.,.2,3.))
        gross_side=l*h; gross_vol=gross_side*w
        net_side=gross_side
        voids=wall.HasOpenings
        require(len(voids)==(0 if tag=="control" else 1),"unexpected_opening_count")
        if voids:
            rel=voids[0]; o=rel.RelatedOpeningElement
            require(rel.RelatingBuildingElement==wall and rel.GlobalId==guid(tag+"-void") and
                    o.is_a()=="IfcOpeningElement" and o.GlobalId==guid(tag+"-cut")
                    and o.Tag==tag+"-cut" and o.PredefinedType=="OPENING"
                    and len(o.VoidsElements)==1 and not o.HasFillings,"ambiguous_or_nonopening_cut")
            p=o.ObjectPlacement
            require(p.is_a()=="IfcLocalPlacement" and p.PlacementRelTo==wp
                    and matches(placement(p.RelativePlacement,factor),(2.,0.,.5 if tag=="interior" else 0.)),
                    "unsupported_opening_placement")
            ol,ow,oh=box(o,factor,(1.,.2,2.))
            require(close(ow,w),"partial_depth_cut")
            net_side-=ol*oh
        net_vol=net_side*w
        expected={"Length":l,"Width":w,"Height":h,"GrossFootprintArea":l*w,
                  "GrossSideArea":gross_side,"NetSideArea":net_side,
                  "GrossVolume":gross_vol,"NetVolume":net_vol}
        g,gs=kernel_volume(wall,True)
        n,ns=kernel_volume(wall,False)
        require(close(g,gross_vol) and close(n,net_vol),"kernel_volume_disagrees_with_analytic_geometry")
        require(all(close(x,gross_side) for x in gs) and all(close(x,net_side) for x in ns),
                "kernel_side_area_disagrees_with_analytic_geometry")
        # The shared typed-unit reader is independent of the synthetic authoring code.
        v,u,bad=dimensional_qtos(wall,units)
        keys={(QSET,k) for k in FIELDS}
        require(not bad and set(v)==keys and all(u[(QSET,k)]==FIELD_UNIT for k,FIELD_UNIT in FIELDS.items()),
                "missing_duplicate_or_wrong_dimensional_occurrence_quantity")
        # Exact synthetic per-occurrence ownership, not just value equality.
        # Reject both shared relation objects and separately reused definitions/leaves.
        rels=wall.IsDefinedBy
        require(len(rels)==1 and rels[0].is_a()=="IfcRelDefinesByProperties"
                and rels[0].GlobalId==guid(tag+"-qrel")
                and tuple(rels[0].RelatedObjects)==(wall,),"unexpected_occurrence_relation_scope")
        rel=rels[0]
        qset=rel.RelatingPropertyDefinition
        require(qset.is_a()=="IfcElementQuantity" and qset.GlobalId==guid(tag+"-qto")
                and qset.Name==QSET and len(qset.Quantities)==len(FIELDS)
                and set(model.get_inverse(qset))=={rel},"unexpected_occurrence_set_scope")
        require(all(set(model.get_inverse(q))=={qset} for q in qset.Quantities),
                "shared_occurrence_quantity_leaf")
        authored={k:v[(QSET,k)] for k in FIELDS}
        for k,a in authored.items():
            if not close(a,expected[k]):
                disagreements.append({"case":tag,"field":k,"authored_si":a,"analytic_si":expected[k],
                                     "absolute_si_error":abs(a-expected[k])})
        rows.append({"case":tag,"expected_si":expected,"authored_si":authored,
                     "kernel_gross_volume_m3":g,"kernel_net_volume_m3":n,
                     "kernel_gross_side_areas_m2":gs,"kernel_net_side_areas_m2":ns})
    return {"status":"discrepancy" if disagreements else "pass","fixture_only":True,
            "walls_checked":len(rows),"dimensioned_fields_checked":len(rows)*len(FIELDS),
            "cases":rows,"discrepancies":disagreements,"authored_values_modified":False}


def audit_path(path):
    try:
        require(Path(path).stat().st_size<=MAX_BYTES,"synthetic_byte_budget")
        before=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        result=audit_model(ifcopenshell.open(str(path)))
        require(hashlib.sha256(Path(path).read_bytes()).hexdigest()==before,"source_file_changed")
        result["input_sha256"]=before
        return result
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError,IndexError,OverflowError) as err:
        # ValueError reasons are our bounded labels; never expose external model paths.
        return {"status":"refused","fixture_only":True,"reason":str(err) if isinstance(err,ValueError) and
                str(err).replace("_","").isalnum() and len(str(err))<100 else type(err).__name__,
                "authored_values_modified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    b=sub.add_parser("generate"); b.add_argument("ifc",type=Path);b.add_argument("takeoff",type=Path)
    b.add_argument("--variant",choices=("clean","poisoned"),default="clean")
    b.add_argument("--units",choices=("m","mm"),default="m")
    a=sub.add_parser("audit");a.add_argument("ifc",type=Path)
    args=p.parse_args()
    if args.command=="generate":
        f,r=generate(args.variant,args.units);f.write(str(args.ifc));args.takeoff.write_text(json.dumps(r,indent=2)+"\n")
        return 0
    result=audit_path(args.ifc);print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
    return {"pass":0,"discrepancy":2,"refused":3}[result["status"]]


if __name__=="__main__":
    sys.exit(main())
