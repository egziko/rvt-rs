import copy
from fractions import Fraction as F
import unittest
from audit_m18_hermite_pole import exact_net,pole_limit_controls,derivative_bounds,trial

def witness():
    u=[0.,1.,2.,3.];v=[0.,.5,1.]
    f={"m_uParams":u,"m_vParams":v,"m_Envelope":{"m_corners":[[0.,0.],[3.,1.01]]},
        "m_NodeArray":[{"m_iPoint":[a,0.,-a*b],"m_iTangent":[[1.,0.,-b],[0.,0.,-a]],"m_iMixedDer":[0.,0.,-1.]}
                       for b in v for a in u],
        "m_constructedOK":True,"m_orientFlag":True,"m_periodic":[False,False]}
    es=[{"uv":[[3.,0.],[0.,0.]],"other_in_carrier":True},
        {"uv":[[3.,0.],[3.,1.]],"other_in_carrier":True},
        {"uv":[[0.,1.],[1.5,1.005],[3.,1.]],"other_in_carrier":True}]
    return {"surface_fields":f,"loops":[{"edges":es}]}

class PoleAuditTest(unittest.TestCase):
    def test_exact_bilinear_cone_limit(self):
        n,u,v=exact_net(witness()["surface_fields"],0,0)
        self.assertEqual(pole_limit_controls(n,u,v),[(F(0),F(1),F(0))]*6)
        self.assertEqual(derivative_bounds(n,u,v),(F(0),F(0),F(1)))
    def test_bowed_trim_and_exact_uv_tiling(self):
        r,vertices,tri,normals=trial(witness(),[])
        self.assertTrue(r["exact_uv_polygon_area_covered"])
        self.assertTrue(r["exact_constant_boundary"])
        self.assertEqual(r["upper_trim_v_max"],1.005)
        self.assertLessEqual(r["source_face_clipped_grid_sag_exact_bound_ft"],.0005)
        self.assertGreater(r["minimum_triangle_corner_normal_dot"],0)
        self.assertEqual(r["actual_source_face_triangles"],len(tri))
    def test_mutant_pole_tangent_refused(self):
        r=witness();r["surface_fields"]["m_NodeArray"][0]["m_iTangent"][1][2]=.01
        with self.assertRaisesRegex(ValueError,"nonconstant source pole"):trial(r,[])
    def test_mutant_profile_reverses_orientation_refused(self):
        r=witness()
        for n in r["surface_fields"]["m_NodeArray"]:
            n["m_iPoint"][2]*=-1;n["m_iTangent"][0][2]*=-1;n["m_iTangent"][1][2]*=-1;n["m_iMixedDer"][2]*=-1
        with self.assertRaisesRegex(ValueError,"normal limit not positively bounded"):trial(r,[])
    def test_mutant_upper_trim_outside_envelope_refused(self):
        r=witness();r["loops"][0]["edges"][2]["uv"][1][1]=1.02
        with self.assertRaisesRegex(ValueError,"third edge not a measured monotone upper trim"):trial(r,[])
if __name__=="__main__":unittest.main()
