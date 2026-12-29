import unittest
import ifcopenshell

from legacy_wall_oracle import audit_geometry


def wall(*, length=5000., axis_length=5000., width=200., tilted=False, bent=False,
         extra_body=False, opening=False, rectangle=True, missing_units=False):
    f=ifcopenshell.file(schema="IFC4")
    point=lambda coords: f.create_entity("IfcCartesianPoint", Coordinates=tuple(coords))
    origin=f.create_entity("IfcAxis2Placement3D",Location=point((0.,0.,0.)))
    place=f.create_entity("IfcLocalPlacement",RelativePlacement=origin)
    ctx=f.create_entity("IfcGeometricRepresentationContext",CoordinateSpaceDimension=3,WorldCoordinateSystem=origin)
    axis_pts=[point((0.,0.)),point((axis_length,0.))]
    if bent:
        axis_pts.insert(1,point((.5*axis_length,100.)))
    axis=f.create_entity("IfcPolyline",Points=axis_pts)
    axis_rep=f.create_entity("IfcShapeRepresentation",ContextOfItems=ctx,RepresentationIdentifier="Axis",RepresentationType="Curve2D",Items=[axis])
    if rectangle:
        profile=f.create_entity("IfcRectangleProfileDef",ProfileType="AREA",XDim=length,YDim=width)
    else:
        poly=f.create_entity("IfcPolyline",Points=[point((0.,0.)),point((length,0.)),point((length,width)),point((0.,0.))])
        profile=f.create_entity("IfcArbitraryClosedProfileDef",ProfileType="AREA",OuterCurve=poly)
    direction=f.create_entity("IfcDirection",DirectionRatios=(.01,0.,1.) if tilted else (0.,0.,1.))
    solid=f.create_entity("IfcExtrudedAreaSolid",SweptArea=profile,Position=origin,ExtrudedDirection=direction,Depth=3000.)
    body=f.create_entity("IfcShapeRepresentation",ContextOfItems=ctx,RepresentationIdentifier="Body",RepresentationType="SweptSolid",Items=[solid,solid] if extra_body else [solid])
    shape=f.create_entity("IfcProductDefinitionShape",Representations=[axis_rep,body])
    element=f.create_entity("IfcWall",GlobalId=ifcopenshell.guid.new(),Representation=shape,ObjectPlacement=place)
    if opening:
        void=f.create_entity("IfcOpeningElement",GlobalId=ifcopenshell.guid.new())
        f.create_entity("IfcRelVoidsElement",GlobalId=ifcopenshell.guid.new(),RelatingBuildingElement=element,RelatedOpeningElement=void)
    units={} if missing_units else {"LENGTHUNIT":f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Prefix="MILLI",Name="METRE")}
    return f,element,units


class LegacyWallOracleTest(unittest.TestCase):
    def test_direct_rectangle(self):
        f,e,u=wall()
        self.assertEqual(audit_geometry(e,u),{"Length":5.,"GrossFootprintArea":1., "GrossSideArea":15., "GrossVolume":3.})

    def test_axis_body_disagreement(self):
        f,e,u=wall(axis_length=6000.)
        self.assertIsNone(audit_geometry(e,u))

    def test_bent_axis(self):
        f,e,u=wall(bent=True)
        self.assertIsNone(audit_geometry(e,u))

    def test_tilted_extrusion(self):
        f,e,u=wall(tilted=True)
        self.assertIsNone(audit_geometry(e,u))

    def test_multiple_body_items(self):
        f,e,u=wall(extra_body=True)
        self.assertIsNone(audit_geometry(e,u))

    def test_opening_rejected(self):
        f,e,u=wall(opening=True)
        self.assertIsNone(audit_geometry(e,u))

    def test_nonrectangular_profile(self):
        f,e,u=wall(rectangle=False)
        self.assertIsNone(audit_geometry(e,u))

    def test_missing_units(self):
        f,e,u=wall(missing_units=True)
        self.assertIsNone(audit_geometry(e,u))


if __name__=="__main__":
    unittest.main()
