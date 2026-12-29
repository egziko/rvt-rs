import unittest
import ifcopenshell
from member_section_oracle import (
    DEFECTIVE_EXPORTER, SECTION_KEY, reference_member_profile_area,
    is_documented_defective_mullion_qto,
)

def model_and_member(x=50., y=150., *, mapped=False, mapped_scale=1., direction=(0.,0.,1.)):
    f=ifcopenshell.file(schema="IFC4")
    p=f.create_entity("IfcCartesianPoint",Coordinates=(0.,0.,0.))
    origin=f.create_entity("IfcAxis2Placement3D",Location=p)
    d=f.create_entity("IfcDirection",DirectionRatios=direction)
    profile=f.create_entity("IfcRectangleProfileDef",ProfileType="AREA",XDim=x,YDim=y)
    solid=f.create_entity("IfcExtrudedAreaSolid",SweptArea=profile,Position=origin,ExtrudedDirection=d,Depth=1000.)
    ctx=f.create_entity("IfcGeometricRepresentationContext",CoordinateSpaceDimension=3,WorldCoordinateSystem=origin)
    rep=f.create_entity("IfcShapeRepresentation",ContextOfItems=ctx,RepresentationIdentifier="Body",RepresentationType="SweptSolid",Items=[solid])
    if mapped:
        source=f.create_entity("IfcRepresentationMap",MappingOrigin=origin,MappedRepresentation=rep)
        target=f.create_entity("IfcCartesianTransformationOperator3D",LocalOrigin=p,Scale=mapped_scale)
        item=f.create_entity("IfcMappedItem",MappingSource=source,MappingTarget=target)
        rep=f.create_entity("IfcShapeRepresentation",ContextOfItems=ctx,RepresentationIdentifier="Body",RepresentationType="MappedRepresentation",Items=[item])
    shape=f.create_entity("IfcProductDefinitionShape",Representations=[rep])
    member=f.create_entity("IfcMember",GlobalId=ifcopenshell.guid.new(),PredefinedType="MULLION",Representation=shape)
    unit=f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Prefix="MILLI",Name="METRE")
    return f,member,{"LENGTHUNIT":unit}

class MemberOracleTest(unittest.TestCase):
    def test_direct_rectangle_area(self):
        f,e,u=model_and_member()
        self.assertAlmostEqual(reference_member_profile_area(e,u),.0075)
    def test_unit_mapped_rectangle(self):
        f,e,u=model_and_member(mapped=True)
        self.assertAlmostEqual(reference_member_profile_area(e,u),.0075)
    def test_non_unit_mapping_refused(self):
        f,e,u=model_and_member(mapped=True,mapped_scale=2.)
        self.assertIsNone(reference_member_profile_area(e,u))
    def test_oblique_extrusion_refused(self):
        f,e,u=model_and_member(direction=(.1,0.,1.))
        self.assertIsNone(reference_member_profile_area(e,u))
    def test_defect_scoped_by_version_type_and_key(self):
        f,e,u=model_and_member()
        f.header.file_name.originating_system=DEFECTIVE_EXPORTER
        self.assertTrue(is_documented_defective_mullion_qto(f,e,SECTION_KEY))
        self.assertFalse(is_documented_defective_mullion_qto(f,e,(SECTION_KEY[0],"NetVolume")))
        e.PredefinedType="STRINGER"
        self.assertFalse(is_documented_defective_mullion_qto(f,e,SECTION_KEY))
        e.PredefinedType="MULLION";f.header.file_name.originating_system="other"
        self.assertFalse(is_documented_defective_mullion_qto(f,e,SECTION_KEY))

if __name__=='__main__': unittest.main()
