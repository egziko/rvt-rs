import math
import unittest
import ifcopenshell
from quantity_oracle import project_units
from slab_perimeter_oracle import PERIMETER_KEY
from test_slab_perimeter_oracle import make_model
from curved_slab_perimeter_oracle import (
    reference_slab_analytic_outer_perimeter,
    reference_cut_floor_outer_perimeter,
    is_additional_floor_perimeter_unit_defect,
)

def arc_profile(f,slab,break_chain=False,collinear=False):
    body=slab.Representation.Representations[0].Items[0]
    # Half disc radius 1000mm, closed straight diameter.
    points=((0.,0.),(1000.,1000.),(2000.,0.))
    if collinear:points=((0.,0.),(1000.,0.),(2000.,0.))
    cv=f.create_entity("IfcIndexedPolyCurve",
        Points=f.create_entity("IfcCartesianPointList2D",CoordList=points),
        Segments=[f.create_entity("IfcArcIndex",(1,2,3)),
                  f.create_entity("IfcLineIndex",(2,1) if break_chain else (3,1))],
        SelfIntersect=False)
    body.SweptArea=f.create_entity("IfcArbitraryClosedProfileDef",ProfileType="AREA",OuterCurve=cv)
    return body

def inner_hole(f,body):
    outer=body.SweptArea.OuterCurve
    pts=[f.create_entity("IfcCartesianPoint",p) for p in ((500.,500.),(1000.,500.),(1000.,1000.),(500.,1000.),(500.,500.))]
    curve=f.create_entity("IfcPolyline",Points=pts)
    body.SweptArea=f.create_entity("IfcArbitraryProfileDefWithVoids",ProfileType="AREA",OuterCurve=outer,InnerCurves=[curve])

class CurvedSlabOracle(unittest.TestCase):
    def test_half_disc(self):
        f,s,q=make_model(raw=(math.pi+2)/0.3048)
        arc_profile(f,s)
        u=project_units(f)
        self.assertAlmostEqual(reference_slab_analytic_outer_perimeter(s,u),math.pi+2)
        self.assertTrue(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
        q.LengthValue=(math.pi+2)*1000
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
    def test_collinear_or_wrong_arc_chain(self):
        for flags in ({'break_chain':True},{'collinear':True}):
            f,s,_=make_model();arc_profile(f,s,**flags)
            self.assertIsNone(reference_slab_analytic_outer_perimeter(s,project_units(f)))
    def test_tilted_shape(self):
        f,s,_=make_model();body=arc_profile(f,s)
        body.ExtrudedDirection=f.create_entity("IfcDirection",(0.,1.,1.))
        self.assertIsNone(reference_slab_analytic_outer_perimeter(s,project_units(f)))
    def test_hole_total_not_outer_perimeter(self):
        f,s,q=make_model(raw=12/0.3048)
        body=s.Representation.Representations[0].Items[0]
        inner_hole(f,body)
        u=project_units(f)
        self.assertIsNone(reference_slab_analytic_outer_perimeter(s,u))
        self.assertTrue(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
        q.LengthValue=10/0.3048
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
    def test_actual_through_opening_required(self):
        f,s,q=make_model(raw=12/0.3048)
        e=f.create_entity
        body=s.Representation.Representations[0].Items[0]
        inner_hole(f,body)
        u=project_units(f)
        self.assertIsNone(reference_cut_floor_outer_perimeter(s,u))
        point=lambda *xyz:e("IfcCartesianPoint",xyz)
        axis=lambda:e("IfcAxis2Placement3D",Location=point(0.,0.,0.))
        s.ObjectPlacement=e("IfcLocalPlacement",RelativePlacement=axis())
        opening_body=e("IfcExtrudedAreaSolid",
            SweptArea=e("IfcArbitraryClosedProfileDef",ProfileType="AREA",OuterCurve=body.SweptArea.InnerCurves[0]),
            Position=axis(),ExtrudedDirection=e("IfcDirection",(0.,0.,1.)),Depth=body.Depth)
        ctx=s.Representation.Representations[0].ContextOfItems
        rep=e("IfcShapeRepresentation",ContextOfItems=ctx,RepresentationIdentifier="Body",RepresentationType="SweptSolid",Items=[opening_body])
        opening=e("IfcOpeningElement",GlobalId=ifcopenshell.guid.new(),
            ObjectPlacement=e("IfcLocalPlacement",PlacementRelTo=s.ObjectPlacement,RelativePlacement=axis()),
            Representation=e("IfcProductDefinitionShape",Representations=[rep]))
        e("IfcRelVoidsElement",GlobalId=ifcopenshell.guid.new(),RelatingBuildingElement=s,RelatedOpeningElement=opening)
        self.assertAlmostEqual(reference_cut_floor_outer_perimeter(s,u),10.)
        opening_body.Depth=body.Depth/2
        self.assertIsNone(reference_cut_floor_outer_perimeter(s,u))
        opening_body.Depth=body.Depth
        opening.ObjectPlacement.RelativePlacement.Location.Coordinates=(10.,0.,0.)
        self.assertIsNone(reference_cut_floor_outer_perimeter(s,u))

    def test_layer_hole_consensus(self):
        f,s,q=make_model(raw=12/0.3048,second={"z":200.})
        for body in s.Representation.Representations[0].Items:inner_hole(f,body)
        u=project_units(f)
        self.assertTrue(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
        second=s.Representation.Representations[0].Items[1]
        second.Position.Location.Coordinates=(1.,0.,200.)
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
    def test_disjoint_pieces(self):
        f,s,q=make_model(raw=20/0.3048,second={"x":3000.})
        u=project_units(f)
        self.assertTrue(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
        self.assertIsNone(reference_slab_analytic_outer_perimeter(s,u))
        second=s.Representation.Representations[0].Items[1]
        second.Position.Location.Coordinates=(1000.,0.,0.)
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
        second.Position.Location.Coordinates=(3000.,0.,1.)
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
    def test_header_and_roof_not_defective(self):
        f,s,_=make_model(raw=(math.pi+2)/0.3048)
        arc_profile(f,s)
        u=project_units(f)
        s.PredefinedType="ROOF"
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
        s.PredefinedType="FLOOR"
        f.header.file_name.originating_system="Other"
        self.assertFalse(is_additional_floor_perimeter_unit_defect(f,s,PERIMETER_KEY,u))
