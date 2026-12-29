import math
import unittest
import ifcopenshell

from room_prism_oracle import reference_room_prism_area, reference_room_prism_depth, reference_room_prism_volume


def model_and_room(*, mapped=False, mapped_scale=1., direction=(0., 0., 1.), map_axis=None,
                   room_axis=None, solid_axis=None, polygon=None, hole=False, multiple=False):
    f = ifcopenshell.file(schema="IFC4")
    p = f.create_entity("IfcCartesianPoint", Coordinates=(0., 0., 0.))
    def axis3(axis=None):
        return f.create_entity(
            "IfcAxis2Placement3D", Location=p,
            Axis=f.create_entity("IfcDirection", DirectionRatios=axis) if axis else None,
        )
    origin = axis3()
    place = f.create_entity("IfcLocalPlacement", RelativePlacement=axis3(room_axis))
    d = f.create_entity("IfcDirection", DirectionRatios=direction)
    def loop(points):
        return f.create_entity("IfcPolyline", Points=[
            f.create_entity("IfcCartesianPoint", Coordinates=tuple(float(x) for x in xy))
            for xy in points
        ])
    if polygon is not None:
        outer = loop(polygon)
        if hole:
            profile = f.create_entity(
                "IfcArbitraryProfileDefWithVoids", ProfileType="AREA", OuterCurve=outer,
                InnerCurves=[loop([(1,1),(2,1),(2,2),(1,2),(1,1)])],
            )
        else:
            profile = f.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=outer)
    else:
        profile = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=2000., YDim=3500.)
    solid = f.create_entity("IfcExtrudedAreaSolid", SweptArea=profile, Position=axis3(solid_axis), ExtrudedDirection=d, Depth=1000.)
    ctx = f.create_entity("IfcGeometricRepresentationContext", CoordinateSpaceDimension=3, WorldCoordinateSystem=origin)
    rep = f.create_entity("IfcShapeRepresentation", ContextOfItems=ctx,
                          RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[solid])
    if mapped:
        source = f.create_entity("IfcRepresentationMap", MappingOrigin=origin, MappedRepresentation=rep)
        target = f.create_entity("IfcCartesianTransformationOperator3D", LocalOrigin=p,
                                 Scale=mapped_scale,
                                 Axis3=f.create_entity("IfcDirection", DirectionRatios=map_axis) if map_axis else None)
        item = f.create_entity("IfcMappedItem", MappingSource=source, MappingTarget=target)
        rep = f.create_entity("IfcShapeRepresentation", ContextOfItems=ctx,
                              RepresentationIdentifier="Body", RepresentationType="MappedRepresentation", Items=[item])
    if multiple:
        rep.Items = [solid, f.create_entity("IfcExtrudedAreaSolid", SweptArea=profile, Position=origin,
                                            ExtrudedDirection=d, Depth=1000.)]
    shape = f.create_entity("IfcProductDefinitionShape", Representations=[rep])
    room = f.create_entity("IfcSpace", GlobalId=ifcopenshell.guid.new(), Representation=shape, ObjectPlacement=place)
    unit = f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
    return f, room, {"LENGTHUNIT":unit}


class RoomPrismOracleTest(unittest.TestCase):
    def test_direct_rectangle(self):
        f,e,u = model_and_room()
        self.assertAlmostEqual(reference_room_prism_area(e,u),7.)

    def test_simple_closed_nonrectangular_plan(self):
        f,e,u = model_and_room(polygon=[(0,0),(2000,0),(2000,3000),(1000,2000),(0,3000),(0,0)])
        self.assertAlmostEqual(reference_room_prism_area(e,u),5.)

    def test_rigid_map(self):
        f,e,u = model_and_room(mapped=True,mapped_scale=1.)
        self.assertAlmostEqual(reference_room_prism_area(e,u),7.)

    def test_legacy_depth_and_volume(self):
        f,e,u = model_and_room()
        self.assertAlmostEqual(reference_room_prism_depth(e,u),1.)
        self.assertAlmostEqual(reference_room_prism_volume(e,u),7.)

    def test_legacy_depth_and_volume_for_rigid_map(self):
        f,e,u = model_and_room(mapped=True,mapped_scale=1.)
        self.assertAlmostEqual(reference_room_prism_depth(e,u),1.)
        self.assertAlmostEqual(reference_room_prism_volume(e,u),7.)

    def test_legacy_depth_and_volume_reject_incomplete_or_nonrigid(self):
        for kwargs in (
            {"mapped": True, "mapped_scale": 2.},
            {"direction": (.1,0.,1.)},
            {"multiple": True},
            {"polygon": [(0,0),(2000,0),(2000,3000),(0,3000)]},
        ):
            with self.subTest(**kwargs):
                f,e,u = model_and_room(**kwargs)
                self.assertIsNone(reference_room_prism_depth(e,u))
                self.assertIsNone(reference_room_prism_volume(e,u))

    def test_nonunit_map_rejected(self):
        f,e,u = model_and_room(mapped=True,mapped_scale=2.)
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_tilted_map_rejected(self):
        f,e,u = model_and_room(mapped=True,map_axis=(0.,1.,1.))
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_tilted_room_placement_rejected(self):
        f,e,u = model_and_room(room_axis=(1.,0.,1.))
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_tilted_solid_placement_rejected(self):
        f,e,u = model_and_room(solid_axis=(1.,0.,1.))
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_oblique_extrusion_rejected(self):
        f,e,u = model_and_room(direction=(.1,0.,1.))
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_multiple_pieces_rejected(self):
        f,e,u = model_and_room(multiple=True)
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_voided_room_rejected(self):
        f,e,u = model_and_room(polygon=[(0,0),(2000,0),(2000,3000),(0,3000),(0,0)],hole=True)
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_open_room_profile_rejected(self):
        f,e,u = model_and_room(polygon=[(0,0),(2000,0),(2000,3000),(0,3000)])
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_self_crossing_profile_rejected(self):
        f,e,u = model_and_room(polygon=[(0,0),(2000,3000),(0,3000),(2000,0),(0,0)])
        self.assertIsNone(reference_room_prism_area(e,u))

    def test_unknown_units_rejected(self):
        f,e,u = model_and_room()
        self.assertIsNone(reference_room_prism_area(e,{}))


if __name__ == "__main__":
    unittest.main()
