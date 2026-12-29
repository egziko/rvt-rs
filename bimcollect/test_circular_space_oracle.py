import math
import unittest

from circular_space_oracle import reference_circular_space_prism_volume
from test_room_prism_oracle import model_and_room


def with_arcs(*, points=None, arcs=None, **kwargs):
    f, e, units = model_and_room(**kwargs)
    item = e.Representation.Representations[0].Items[0]
    if item.is_a("IfcMappedItem"):
        item = item.MappingSource.MappedRepresentation.Items[0]
    points = points or [(750.,0.),(0.,750.),(-750.,0.),(0.,-750.)]
    arcs = arcs or [(1,2,3),(3,4,1)]
    curve = f.create_entity(
        "IfcIndexedPolyCurve",
        Points=f.create_entity("IfcCartesianPointList2D", CoordList=points),
        Segments=[f.create_entity("IfcArcIndex", arc) for arc in arcs],
        SelfIntersect=False,
    )
    item.SweptArea = f.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=curve)
    return f, e, units


class CircularSpaceOracleTest(unittest.TestCase):
    def test_two_complementary_arcs(self):
        f,e,u = with_arcs()
        self.assertAlmostEqual(reference_circular_space_prism_volume(e,u), math.pi*.75**2)

    def test_unit_rigid_mapping(self):
        f,e,u = with_arcs(mapped=True)
        self.assertAlmostEqual(reference_circular_space_prism_volume(e,u), math.pi*.75**2)

    def test_nonunit_mapping_refused(self):
        f,e,u = with_arcs(mapped=True, mapped_scale=2.)
        self.assertIsNone(reference_circular_space_prism_volume(e,u))

    def test_different_arc_radius_refused(self):
        f,e,u = with_arcs(points=[(750.,0.),(0.,750.),(-750.,0.),(0.,-700.)])
        self.assertIsNone(reference_circular_space_prism_volume(e,u))

    def test_double_back_refused(self):
        f,e,u = with_arcs(points=[(750.,0.),(0.,750.),(-750.,0.),(-450.,600.)])
        self.assertIsNone(reference_circular_space_prism_volume(e,u))

    def test_open_curve_refused(self):
        f,e,u = with_arcs(arcs=[(1,2,3),(3,4,2)])
        self.assertIsNone(reference_circular_space_prism_volume(e,u))

    def test_direct_circle(self):
        f,e,u = model_and_room()
        item = e.Representation.Representations[0].Items[0]
        item.SweptArea = f.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=750.)
        self.assertAlmostEqual(reference_circular_space_prism_volume(e,u), math.pi*.75**2)

if __name__ == "__main__":
    unittest.main()
