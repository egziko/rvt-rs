import unittest
from fractions import Fraction as F
from types import SimpleNamespace
import numpy as np
from audit_m20_holdout_recovery import GROUPS,occurrence_key
from audit_m20_shower_chart import exact_uv_area,analytic_cylinder_dot,exact_cross
from audit_m20_ido_adaptive import refine_axes
from audit_m20_toilet_poles import source_side_l1

class HoldoutChecks(unittest.TestCase):
 def test_exact_scope(self):
  ids=[(m,i) for m,_,rs in GROUPS.values() for i in rs]
  self.assertEqual(len(ids),66);self.assertEqual(len(set(ids)),66)
 def test_repeated_instance_not_duplicate(self):
  a={"root":1,"owner":2,"carrier":3,"transform":np.eye(4).tolist()}
  b={**a,"transform":np.eye(4).tolist()};b["transform"][0][3]=1
  self.assertNotEqual(occurrence_key(a),occurrence_key(b))
  self.assertEqual(occurrence_key(a),occurrence_key(a))
 def test_nonrigid_pose_refusal(self):
  a={"root":1,"owner":2,"carrier":3,"transform":np.eye(4).tolist()};a["transform"][0][0]=2
  with self.assertRaises(ValueError):occurrence_key(a)
 def test_exact_nonzero_roundoff_triangle(self):
  t=[[0.,0.,0.],[1.,0.,0.],[0.,2**-50,0.]]
  self.assertEqual(exact_cross(t),[0,0,F(1,2**50)])
 def test_cylinder_analytic_winding(self):
  q=np.array([[0.,0.],[.4,-1e-17],[0.,-1e-17]])
  self.assertLess(exact_uv_area(q),0)
  self.assertLess(analytic_cylinder_dot(q,80),0)
  self.assertLess(analytic_cylinder_dot(q,110),0)
  self.assertGreater(analytic_cylinder_dot(q[::-1],110),0)
 def test_refine_only_implicated_axis_intervals(self):
  axes=[np.array([0.,.5,1.]),np.array([0.,.5,1.])];tri=np.array([[[0.,0.],[.25,0.],[0.,.25]],[[.5,.5],[1.,.5],[.5,1.]]])
  out=refine_axes(axes,tri,np.array([True,False]))
  for a in out: np.testing.assert_array_equal(a,[0.,.25,.5,1.])
 def test_exact_rational_near_pole_nonzero_path(self):
  # Source side is tiny, not constant: control polygon bound equals line length.
  h=SimpleNamespace(u=[0.,1.],v=[0.,1.],nodes=[{"m_iPoint":[0,0,0],"m_iTangent":[[2**-50,0,0],[0,0,0]]},{"m_iPoint":[2**-50,0,0],"m_iTangent":[[2**-50,0,0],[0,0,0]]}])
  q=source_side_l1(SimpleNamespace(h=h),np.array([0.,0.]),np.array([1.,0.]))
  self.assertEqual(q,F(1,2**50))
 def test_near_pole_reject_wrong_endpoint(self):
  h=SimpleNamespace(u=[0.,1.],v=[0.,1.],nodes=[])
  with self.assertRaises(ValueError):source_side_l1(SimpleNamespace(h=h),np.array([.1,0]),np.array([1.,0.]))

if __name__=="__main__":unittest.main()
