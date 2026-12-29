import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_surface_oracle import (
    METHOD, METHODS, KEY, GEOMETRY_ONLY_EXPORTER,
    closed_triangle_surface_area, geometry_only_proxy_status,
)


class FakeReference:
    def __init__(self, klass="IfcBuildingElementProxy"):
        self.klass = klass

    def is_a(self):
        return self.klass


def model(schema="IFC2X3", exporter=GEOMETRY_ONLY_EXPORTER):
    return SimpleNamespace(
        schema=schema, header=SimpleNamespace(file_name=SimpleNamespace(originating_system=exporter))
    )


def row(**kwargs):
    return {"method":METHOD,"ifc_class":"IFCBUILDINGELEMENTPROXY","unit":"m2","value":6.,**kwargs}


def box():
    verts = (0.,0.,0., 1.,0.,0., 1.,1.,0., 0.,1.,0.,
             0.,0.,1., 1.,0.,1., 1.,1.,1., 0.,1.,1.)
    faces = (
        0,2,1, 0,3,2,    # bottom
        4,5,6, 4,6,7,    # top
        0,1,5, 0,5,4,    # front
        1,2,6, 1,6,5,    # right
        2,3,7, 2,7,6,    # back
        3,0,4, 3,4,7,    # left
    )
    return SimpleNamespace(verts=verts, faces=faces)


class ProxyGeometryOnlyTest(unittest.TestCase):
    def test_closed_box(self):
        self.assertAlmostEqual(closed_triangle_surface_area(box()),6.)

    def test_open_mesh_rejected(self):
        geom=box(); geom.faces=geom.faces[:-3]
        self.assertIsNone(closed_triangle_surface_area(geom))

    def test_wrong_winding_rejected(self):
        geom=box(); geom.faces=(geom.faces[1],geom.faces[0],*geom.faces[2:])
        self.assertIsNone(closed_triangle_surface_area(geom))

    def test_degenerate_mesh_rejected(self):
        geom=box(); geom.faces=(0,0,1,*geom.faces[3:])
        self.assertIsNone(closed_triangle_surface_area(geom))

    def test_exact_geometry_for_both_methods(self):
        for method in METHODS:
            with self.subTest(method=method), patch("proxy_surface_oracle.reference_proxy_closed_surface_area",return_value=6.):
                self.assertEqual(geometry_only_proxy_status(model(),FakeReference(),KEY,row(method=method),{},{},True),"geometry_verified")

    def test_unavailable_geometry_not_verified(self):
        with patch("proxy_surface_oracle.reference_proxy_closed_surface_area",return_value=None):
            self.assertEqual(geometry_only_proxy_status(model(),FakeReference(),KEY,row(),{},{},True),"geometry_unavailable")

    def test_wrong_geometry_not_verified(self):
        with patch("proxy_surface_oracle.reference_proxy_closed_surface_area",return_value=7.):
            self.assertEqual(geometry_only_proxy_status(model(),FakeReference(),KEY,row(),{},{},True),"geometry_mismatch")

    def test_unknown_method_class_field_units_or_source(self):
        cases=[
            (model(),FakeReference(),KEY,row(method="guess"),{},{},True),
            (model(),FakeReference("IfcWall"),KEY,row(),{},{},True),
            (model(),FakeReference(),("Qto_BuildingElementProxyQuantities","NetVolume"),row(),{},{},True),
            (model(),FakeReference(),KEY,row(unit="m3"),{},{},True),
            (model(),FakeReference(),KEY,row(ifc_class="IFCWALL"),{},{},True),
            (model(schema="IFC4"),FakeReference(),KEY,row(),{},{},True),
            (model(exporter="unknown"),FakeReference(),KEY,row(),{},{},True),
            (model(),FakeReference(),KEY,row(),{},{},False),
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assertIsNone(geometry_only_proxy_status(*args))

    def test_reference_quantity_or_unresolved_never_bypassed(self):
        for observed, unresolved in (({KEY:6.},{}),({},{KEY:"duplicate_qto_key"})):
            self.assertIsNone(geometry_only_proxy_status(model(),FakeReference(),KEY,row(),observed,unresolved,True))


if __name__ == "__main__":
    unittest.main()
