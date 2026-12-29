"""Exercise true floor geometry and exact exporter defect classification."""
import math
import unittest
import ifcopenshell
from quantity_oracle import project_units
from slab_perimeter_oracle import (
    PERIMETER_KEY, reference_slab_outer_perimeter,
    is_documented_defective_slab_perimeter, DEFECTIVE_EXPORTER,
)

def make_model(raw=10.0/0.3048, second=None):
    f=ifcopenshell.file(schema="IFC4")
    f.header.file_name.originating_system=DEFECTIVE_EXPORTER
    e=f.create_entity
    unit=e("IfcSIUnit",UnitType="LENGTHUNIT", Prefix="MILLI",Name="METRE")
    assign=e("IfcUnitAssignment",Units=[unit])
    project=e("IfcProject",GlobalId=ifcopenshell.guid.new(),UnitsInContext=assign)
    up=e("IfcDirection",(0.,0.,1.))
    def cp(*coords): return e("IfcCartesianPoint",coords)
    def body(z=0.,x=0.,depth=200.,coords=None,flip=False):
        if coords is None:
            coords=((0.,0.),(2000.,0.),(2000.,3000.),(0.,3000.),(0.,0.))
        if flip:
            coords=coords[::-1]
        curve=e("IfcPolyline",Points=[cp(*pt) for pt in coords])
        profile=e("IfcArbitraryClosedProfileDef",ProfileType="AREA",OuterCurve=curve)
        axis=e("IfcAxis2Placement3D",Location=cp(x,0.,z),Axis=up)
        return e("IfcExtrudedAreaSolid",SweptArea=profile,Position=axis,ExtrudedDirection=up,Depth=depth)
    first=body()
    items=[first]
    if second is not None: items.append(body(**second))
    ctx=e("IfcGeometricRepresentationContext",CoordinateSpaceDimension=3,WorldCoordinateSystem=e("IfcAxis2Placement3D",Location=cp(0.,0.,0.)))
    repr=e("IfcShapeRepresentation",ContextOfItems=ctx,RepresentationIdentifier="Body",RepresentationType="SweptSolid",Items=items)
    shape=e("IfcProductDefinitionShape",Representations=[repr])
    slab=e("IfcSlab",GlobalId=ifcopenshell.guid.new(),PredefinedType="FLOOR",Representation=shape)
    q=e("IfcQuantityLength",Name="Perimeter",LengthValue=raw)
    qset=e("IfcElementQuantity",GlobalId=ifcopenshell.guid.new(),Name=PERIMETER_KEY[0],Quantities=[q])
    e("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[slab],RelatingPropertyDefinition=qset)
    return f,slab,q

class PerimeterOracle(unittest.TestCase):
    def test_correct_geometry_defective_quantity(self):
        f,s,q=make_model()
        u=project_units(f)
        self.assertAlmostEqual(reference_slab_outer_perimeter(s,u),10.)
        self.assertTrue(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
        q.LengthValue=10000.
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
        q.LengthValue=1.
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
    def test_needs_header_subtype_and_unit(self):
        f,s,q=make_model()
        u=project_units(f)
        f.header.file_name.originating_system="Other"
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
        f.header.file_name.originating_system=DEFECTIVE_EXPORTER
        s.PredefinedType="ROOF"
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
        s.PredefinedType="FLOOR"
        q.Unit=f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Name="METRE")
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
    def test_landing_requires_exact_defect_ratio(self):
        f,s,q=make_model()
        u=project_units(f)
        s.PredefinedType="LANDING"
        self.assertTrue(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
        q.LengthValue=10000.
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,PERIMETER_KEY,u))
    def test_same_contiguous_layers(self):
        f,s,_=make_model(second={"z":200.,"flip":True})
        self.assertAlmostEqual(reference_slab_outer_perimeter(s,project_units(f)),10.)
    def test_disconnected_offset_overlapping_layers(self):
        for opts in ({"z":201.},{"z":200.,"x":100.},{"z":100.}):
            with self.subTest(opts=opts):
                f,s,_=make_model(second=opts)
                self.assertIsNone(reference_slab_outer_perimeter(s,project_units(f)))
    def test_wrong_perimeter_field(self):
        f,s,_=make_model()
        self.assertFalse(is_documented_defective_slab_perimeter(f,s,("Qto_SlabBaseQuantities","Length"),project_units(f)))

if __name__ == "__main__":
    unittest.main()
