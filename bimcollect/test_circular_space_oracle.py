import json
import math
from pathlib import Path
import tempfile
import unittest
import ifcopenshell

from circular_space_oracle import GROSS_METHOD, METHOD, audit, reference_circular_space_prism_volume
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

    def test_gross_oracle_requires_explicit_reference_and_independent_geometry(self):
        def check(held):
            f, e, u = with_arcs(mapped=True)
            volume_unit = f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE")
            f.create_entity(
                "IfcProject", GlobalId=ifcopenshell.guid.new(),
                UnitsInContext=f.create_entity("IfcUnitAssignment", Units=[u["LENGTHUNIT"], volume_unit]),
            )
            exact = math.pi * .75**2
            if held is not None:
                quantity = f.create_entity("IfcQuantityVolume", Name="GrossVolume", VolumeValue=held)
                qset = f.create_entity(
                    "IfcElementQuantity", GlobalId=ifcopenshell.guid.new(),
                    Name="Qto_SpaceBaseQuantities", Quantities=[quantity],
                )
                f.create_entity(
                    "IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                    RelatedObjects=[e], RelatingPropertyDefinition=qset,
                )
            rows = [
                {"ifc_global_id": e.GlobalId, "method": METHOD, "field": "NetVolume",
                 "unit": "m3", "value": exact * .9998},
                {"ifc_global_id": e.GlobalId, "method": GROSS_METHOD, "field": "GrossVolume",
                 "unit": "m3", "value": exact},
            ]
            with tempfile.TemporaryDirectory() as tmp:
                ref = Path(tmp) / "ref.ifc"
                report = Path(tmp) / "report.json"
                f.write(str(ref))
                report.write_text(json.dumps({"recovered_quantities": rows}))
                return audit(str(ref), str(report))
        result = check(math.pi * .75**2)
        self.assertEqual(result["geometry_verified"], 2)
        self.assertEqual(result["gross_geometry_and_reference_verified"], 1)
        self.assertFalse(result["failures"])
        for held in (None, 5.):
            result = check(held)
            self.assertEqual(result["net_geometry_verified"], 1)
            self.assertEqual(result["gross_geometry_and_reference_verified"], 0)
            self.assertEqual(result["failures"][0]["status"], "gross_reference_unproven")

    def test_direct_circle(self):
        f,e,u = model_and_room()
        item = e.Representation.Representations[0].Items[0]
        item.SweptArea = f.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=750.)
        self.assertAlmostEqual(reference_circular_space_prism_volume(e,u), math.pi*.75**2)

if __name__ == "__main__":
    unittest.main()
