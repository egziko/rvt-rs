"""Synthetic exact generator UV collapse controls (no real converter change)."""
import unittest
import math
from research.m16_cylinder_band_exact import witness


def quad(lower,upper):
    u=(0.0,1.0)
    uv=((u[0],lower[0]),(u[1],lower[1]),(u[1],upper[1]),(u[0],upper[0]))
    xyz=tuple((a,b,0.0) for a,b in uv)
    normals=((0.0,0.0,1.0),)*4
    return u,lower,upper,xyz,normals


class CylinderBandExact(unittest.TestCase):
    def test_exact_left_half_omission_both_windings(self):
        args=quad((0.0,0.0),(0.0,1.0))
        self.assertEqual(witness(*args,True),(0,1))
        self.assertEqual(witness(*args,False),(0,1))

    def test_exact_right_half_omission_both_windings(self):
        args=quad((0.0,0.0),(1.0,0.0))
        self.assertEqual(witness(*args,True),(1,0))
        self.assertEqual(witness(*args,False),(1,0))

    def test_cylinder_evaluation_with_varying_normals(self):
        u=(0.125,0.250)
        lower,upper=(0.0,0.0),(0.0,1.0)
        uv=((u[0],lower[0]),(u[1],lower[1]),(u[1],upper[1]),(u[0],upper[0]))
        xyz=tuple((math.cos(a),math.sin(a),b) for a,b in uv)
        normals=tuple((math.cos(a),math.sin(a),0.0) for a,b in uv)
        self.assertEqual(witness(u,lower,upper,xyz,normals,True),(0,1))

    def test_nearby_uv_not_equal_even_if_same_xyz(self):
        args=list(quad((0.0,0.0),(1e-15,1.0)))
        xyz=list(args[3]);xyz[3]=xyz[0];args[3]=tuple(xyz)
        self.assertIsNone(witness(*args,True))

    def test_normal_conflict(self):
        args=list(quad((0.0,0.0),(0.0,1.0)))
        normals=list(args[4]);normals[3]=(0.0,1.0,0.0);args[4]=tuple(normals)
        self.assertIsNone(witness(*args,True))

    def test_transformed_position_conflict(self):
        args=list(quad((0.0,0.0),(0.0,1.0)))
        xyz=list(args[3]);xyz[3]=(0.0,0.0,1e-20);args[3]=tuple(xyz)
        self.assertIsNone(witness(*args,True))

    def test_survivor_zero_refused(self):
        args=list(quad((0.0,0.0),(0.0,1.0)))
        xyz=list(args[3]);xyz[2]=(2.0,0.0,0.0);args[3]=tuple(xyz)
        self.assertIsNone(witness(*args,True))

    def test_both_side_existing_skip(self):
        self.assertIsNone(witness(*quad((0.0,0.0),(0.0,1e-10)),True))

    def test_no_exact_parameter_collapse(self):
        self.assertIsNone(witness(*quad((0.0,0.0),(1.0,1.0)),True))

    def test_inverted_strip(self):
        self.assertIsNone(witness(*quad((0.0,2.0),(0.0,1.0)),True))

    def test_signed_zero_not_bijective_parameter_identity(self):
        self.assertIsNone(witness(*quad((-0.0,0.0),(0.0,1.0)),True))


if __name__=="__main__":
    unittest.main()
