import math
import unittest

import ifcopenshell
from quantity_oracle import project_units
from test_curved_slab_perimeter_oracle import arc_profile, inner_hole
from test_slab_perimeter_oracle import make_model
from curved_tread_oracle import audit_geometry


def landing(**kwargs):
    f,s,_=make_model()
    s.PredefinedType="LANDING"
    body=arc_profile(f,s,**kwargs)
    p=f.create_entity("IfcCartesianPoint",(0.,0.,0.))
    axis=f.create_entity("IfcAxis2Placement3D",Location=p)
    s.ObjectPlacement=f.create_entity("IfcLocalPlacement",RelativePlacement=axis)
    return f,s,body,project_units(f)


class CurvedTreadOracleTest(unittest.TestCase):
    def test_semicircle_exact(self):
        f,s,b,u=landing()
        result=audit_geometry(s,u)
        self.assertAlmostEqual(result["Perimeter"],math.pi+2.)
        self.assertAlmostEqual(result["GrossArea"],math.pi/2.)
        self.assertAlmostEqual(result["Depth"],b.Depth*.001)
        self.assertAlmostEqual(result["GrossVolume"],math.pi/2.*b.Depth*.001)

    def test_wrong_chain(self):
        f,s,b,u=landing(break_chain=True)
        self.assertIsNone(audit_geometry(s,u))

    def test_collinear_arc(self):
        f,s,b,u=landing(collinear=True)
        self.assertIsNone(audit_geometry(s,u))

    def test_tilted(self):
        f,s,b,u=landing()
        b.ExtrudedDirection=f.create_entity("IfcDirection",(0.,1.,1.))
        self.assertIsNone(audit_geometry(s,u))

    def test_voided(self):
        f,s,b,u=landing()
        inner_hole(f,b)
        self.assertIsNone(audit_geometry(s,u))

    def test_not_landing(self):
        f,s,b,u=landing()
        s.PredefinedType="FLOOR"
        self.assertIsNone(audit_geometry(s,u))

    def test_missing_units(self):
        f,s,b,u=landing()
        self.assertIsNone(audit_geometry(s,{}))

    def test_multiple_direct_solids(self):
        f,s,b,u=landing()
        s.Representation.Representations[0].Items=[b,b]
        self.assertIsNone(audit_geometry(s,u))


if __name__=="__main__":
    unittest.main()
