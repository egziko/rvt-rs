import unittest
import ifcopenshell
from quantity_oracle import project_units
from cut_floor_volume_oracle import reference_cut_floor_volume, reference_compound_dimensions
from test_slab_perimeter_oracle import make_model
from test_curved_slab_perimeter_oracle import inner_hole

def stacked():
    f,s,_=make_model(second={"z":200.})
    e=f.create_entity
    first,second=s.Representation.Representations[0].Items
    for body in (first,second):
        inner_hole(f,body)
    point=lambda *xyz:e("IfcCartesianPoint",xyz)
    axis=lambda:e("IfcAxis2Placement3D",Location=point(0.,0.,0.))
    s.ObjectPlacement=e("IfcLocalPlacement",RelativePlacement=axis())
    opening_body=e("IfcExtrudedAreaSolid",
        SweptArea=e("IfcArbitraryClosedProfileDef",ProfileType="AREA",OuterCurve=first.SweptArea.InnerCurves[0]),
        Position=axis(),ExtrudedDirection=e("IfcDirection",(0.,0.,1.)),Depth=400.)
    context=s.Representation.Representations[0].ContextOfItems
    rep=e("IfcShapeRepresentation",ContextOfItems=context,RepresentationIdentifier="Body",RepresentationType="SweptSolid",Items=[opening_body])
    opening=e("IfcOpeningElement",GlobalId=ifcopenshell.guid.new(),
        ObjectPlacement=e("IfcLocalPlacement",PlacementRelTo=s.ObjectPlacement,RelativePlacement=axis()),
        Representation=e("IfcProductDefinitionShape",Representations=[rep]))
    rel=e("IfcRelVoidsElement",GlobalId=ifcopenshell.guid.new(),RelatingBuildingElement=s,RelatedOpeningElement=opening)
    return f,s,first,second,opening,opening_body,rel

class CutFloorVolume(unittest.TestCase):
    def test_full_depth_layers(self):
        f,s,*_ = stacked()
        self.assertAlmostEqual(reference_cut_floor_volume(s,project_units(f)),2.3)
    def test_no_opening(self):
        f,s,*_,rel=stacked();f.remove(rel)
        self.assertIsNone(reference_cut_floor_volume(s,project_units(f)))
    def test_partial_depth(self):
        f,s,_,_,_,opening_body,_=stacked(); opening_body.Depth=200.
        self.assertIsNone(reference_cut_floor_volume(s,project_units(f)))
    def test_wrong_layers(self):
        for offset in ((0.,0.,201.),(0.,0.,100.),(1.,0.,200.)):
            f,s,_,second,*_=stacked();second.Position.Location.Coordinates=offset
            self.assertIsNone(reference_cut_floor_volume(s,project_units(f)))
    def test_mismatched_opening(self):
        f,s,_,_,opening,*_=stacked();opening.ObjectPlacement.RelativePlacement.Location.Coordinates=(1.,0.,0.)
        self.assertIsNone(reference_cut_floor_volume(s,project_units(f)))
    def test_actual_layer_geometry_and_correlated_complex_widths(self):
        f,s,bottom,top,_,opening_body,_=stacked()
        # Physically ordered stack: top 100mm, bottom 300mm, total 400mm.
        bottom.Depth=300.
        top.Depth=100.
        top.Position.Location.Coordinates=(0.,0.,300.)
        s.Representation.Representations[0].Items=[top,bottom]
        create=f.create_entity
        names=["Finish","Structure"]
        constituents=[];complexes=[]
        for body,name in zip((top,bottom),names):
            colour=create("IfcColourRgb",Red=.5,Green=.5,Blue=.5)
            shading=create("IfcSurfaceStyleShading",SurfaceColour=colour)
            style=create("IfcSurfaceStyle",Name=name,Side="BOTH",Styles=[shading])
            create("IfcStyledItem",Item=body,Styles=[style])
            material=create("IfcMaterial",Name=name)
            constituents.append(create("IfcMaterialConstituent",Name=name,Material=material))
            width=create("IfcQuantityLength",Name="Width",LengthValue=body.Depth)
            complexes.append(create("IfcPhysicalComplexQuantity",Name=name,HasQuantities=[width],Discrimination="Layer"))
        matset=create("IfcMaterialConstituentSet",MaterialConstituents=constituents)
        create("IfcRelAssociatesMaterial",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[s],RelatingMaterial=matset)
        qset=next(r.RelatingPropertyDefinition for r in s.IsDefinedBy if r.is_a("IfcRelDefinesByProperties"))
        qset.Quantities=list(qset.Quantities)+complexes
        values=reference_compound_dimensions(s,project_units(f))
        self.assertAlmostEqual(values["Width"],.4)
        self.assertAlmostEqual(values["Depth"],.3)
        self.assertAlmostEqual(values["GrossVolume"],1.725)
        self.assertAlmostEqual(values["Perimeter"],10.)
        # Width Qto alone cannot supply geometry nor select a layer.
        complexes[-1].HasQuantities[0].LengthValue=299.
        self.assertIsNone(reference_compound_dimensions(s,project_units(f)))
        complexes[-1].HasQuantities[0].LengthValue=300.
        s.Representation.Representations[0].Items=[bottom,top]
        self.assertIsNone(reference_compound_dimensions(s,project_units(f)))

    def test_nonhorizontal(self):
        f,s,*_=stacked()
        s.ObjectPlacement.RelativePlacement.Axis=f.create_entity("IfcDirection",(0.,1.,1.))
        self.assertIsNone(reference_cut_floor_volume(s,project_units(f)))

if __name__=="__main__":
    unittest.main()
