"""Focused M18 oracle fail-closed controls without source fixture dependency."""
import unittest
from types import SimpleNamespace
import numpy as np
import audit_m18_hermite_reference as a

class LocalPlacement:
    def __init__(self,i,parent=None):
        self.i=i; self.PlacementRelTo=parent
    def id(self):return self.i
    def is_a(self):return "IfcLocalPlacement"

class OracleTests(unittest.TestCase):
    def setUp(self):
        self.t=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
    def test_oriented_cyclic_match(self):
        r=a.oriented_subset(self.t[:,[1,2,0]],self.t,.001)
        self.assertEqual(r["matched"],1)
    def test_reversed_winding_refused(self):
        r=a.oriented_subset(self.t[:,[0,2,1]],self.t,.001)
        self.assertEqual(r["left_unmatched"],1)
    def test_duplicate_cannot_reuse_face(self):
        r=a.oriented_subset(np.repeat(self.t,2,axis=0),self.t,.001)
        self.assertEqual(r["left_unmatched"],1)
    def test_duplicate_match_needs_two_distinct_facets(self):
        r=a.oriented_subset(np.repeat(self.t,2,axis=0),np.repeat(self.t,2,axis=0),.001)
        self.assertEqual(r["matched"],2)
        self.assertEqual(r["ambiguous_left_candidates"],2)
    def test_shift_is_not_registered(self):
        r=a.oriented_subset(self.t+np.array([.1,0.,0.]),self.t,.001)
        self.assertEqual(r["left_unmatched"],1)
    def test_corner_shift_despite_centroid_identity(self):
        u=self.t.copy()
        u[0,0,0]+=.01;u[0,1,0]-=.01
        self.assertEqual(a.oriented_subset(u,self.t,.001)["left_unmatched"],1)
    def test_bad_nonfinite_array(self):
        t=self.t.copy();t[0,0,0]=float("nan")
        with self.assertRaises(ValueError):a.oriented_subset(t,self.t,.001)
    def test_one_direction_worse_is_refused(self):
        x={"candidate_to_ref_mm":5,"ref_to_candidate_mm":10,"worst_sample_mm":10}
        y={"candidate_to_ref_mm":6,"ref_to_candidate_mm":7,"worst_sample_mm":7}
        with self.assertRaises(ValueError):a.assert_strict_improvement(x,y)
    def test_same_distance_not_progress(self):
        x={"candidate_to_ref_mm":5,"ref_to_candidate_mm":10,"worst_sample_mm":10}
        with self.assertRaises(ValueError):a.assert_strict_improvement(x,x)
    def test_both_directions_improve(self):
        a.assert_strict_improvement({"candidate_to_ref_mm":5,"ref_to_candidate_mm":10,"worst_sample_mm":10},
                                    {"candidate_to_ref_mm":4,"ref_to_candidate_mm":9,"worst_sample_mm":9})
    def test_ancestry_exact(self):
        p=LocalPlacement(3,LocalPlacement(2,LocalPlacement(1)))
        a.require_site_ancestry(SimpleNamespace(ObjectPlacement=p),1)
    def test_wrong_root_ancestry(self):
        with self.assertRaises(ValueError):
            a.require_site_ancestry(SimpleNamespace(ObjectPlacement=LocalPlacement(3,LocalPlacement(2))),1)
    def test_cycle_ancestry(self):
        p=LocalPlacement(1); p.PlacementRelTo=p
        with self.assertRaises(ValueError):a.require_site_ancestry(SimpleNamespace(ObjectPlacement=p),1)
    def test_record_height_excess_not_translation(self):
        box=np.array([[0.,0.,-2.],[1.,1.,1.]])
        ref=np.array([[0.,0.,0.],[1.,1.,1.]])
        f=(np.zeros(3),np.eye(3))
        r=a.placement_bounds_diagnostic(box,ref,f,f)
        self.assertEqual(r["box_min_minus_reference_mm"][2],-609.6)
        self.assertEqual(r["box_max_minus_reference_mm"][2],0.0)
        self.assertEqual(r["box_extent_minus_reference_mm"][2],609.6)
        self.assertFalse(r["surface_discrepancy_is_shape_only"])
    def test_translation_not_extent_difference(self):
        box=np.array([[0.,0.,-2.],[1.,1.,1.]])
        ref=box+np.array([0.,0.,1.])
        f=(np.zeros(3),np.eye(3))
        r=a.placement_bounds_diagnostic(box,ref,f,f)
        self.assertEqual(r["box_extent_minus_reference_mm"][2],0.0)
        self.assertEqual(r["box_min_minus_reference_mm"][2],-304.8)
        self.assertEqual(r["box_max_minus_reference_mm"][2],-304.8)
if __name__=="__main__":unittest.main()

