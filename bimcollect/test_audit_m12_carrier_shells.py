import unittest
import numpy as np

# Place alongside audit_m12_carrier_shells.py, or rename the import to
# the chosen checked-in path. These are synthetic tessellated controls:
# no Revit/IFC file is required for unit tests.
from audit_m12_carrier_shells import tri_census,pair_proof,item_matches,triangles

def cube():
    v=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],
                [0,0,1],[1,0,1],[1,1,1],[0,1,1]],float)
    f=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],
                [0,1,5],[0,5,4],[1,2,6],[1,6,5],
                [2,3,7],[2,7,6],[3,0,4],[3,4,7]])
    return v[f]

def pair(a,b):
    _,fa,ea=tri_census(a);_,fb,eb=tri_census(b)
    return pair_proof(a,b,fa,fb,ea,eb)

class CarrierShellTests(unittest.TestCase):
    def test_closed_outward(self):
        q,_,_=tri_census(cube())
        self.assertTrue(q["single_connected_edge_closed"])
        self.assertEqual(q["signed_orientation"],"positive")

    def test_missing_face(self):
        self.assertFalse(tri_census(cube()[:-1])[0]["edge_closed"])

    def test_duplicate_facet(self):
        a=cube()
        self.assertFalse(tri_census(np.concatenate((a,a[:1])))[0]["edge_closed"])

    def test_disconnected(self):
        a=cube()
        q,_,_=tri_census(np.concatenate((a,a+2)))
        self.assertTrue(q["edge_closed"])
        self.assertFalse(q["single_connected_edge_closed"])

    def test_separated(self):
        a=cube()
        self.assertEqual(pair(a,a+[2,0,0])["status"],"separated_by_support_plane")

    def test_edge_contact(self):
        a=cube()
        q=pair(a,a+[1,1,0])
        self.assertEqual(q["status"],"contact_by_support_plane_with_roundoff")
        self.assertGreater(q["shared_welded_edges"],0)

    def test_overlap_not_disjoint(self):
        a=cube()
        self.assertEqual(pair(a,a+[.5,0,0])["status"],"unresolved")

    def test_duplicate_shell(self):
        a=cube()
        self.assertEqual(pair(a,a)["status"],"duplicate_or_same_winding_shared_face")

    def test_nested_not_disjoint(self):
        a=cube()
        self.assertEqual(pair(a,a*.25+.25)["status"],"unresolved")

    def test_exact_unique_item_correspondence(self):
        a=cube()
        self.assertEqual(item_matches({"a":a,"b":a+3},
                                     {"x":a+3,"y":a})[0],{"a":"y","b":"x"})

    def test_ambiguous_correspondence_refused(self):
        a=cube()
        self.assertIsNone(item_matches({"a":a,"b":a},{"x":a,"y":a})[0])

    def test_fractional_facet_index_refused(self):
        with self.assertRaises(ValueError):
            triangles({"vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,1.5]]})

    def test_out_of_range_facet_index_refused(self):
        with self.assertRaises(ValueError):
            triangles({"vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,3]]})

if __name__=="__main__":
    unittest.main()
