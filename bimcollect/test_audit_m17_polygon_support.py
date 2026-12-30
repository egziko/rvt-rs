import unittest
import numpy as np
from audit_m17_polygon_support import (
    partition_2d, compare, unique_mesh_vertex_map, assign, bad_intersection,
    interior_midpoint,
)

class PolygonTests(unittest.TestCase):
    def setUp(self):
        self.xy=np.array([[0.,0.],[2.,0.],[2.,2.],[0.,2.]])
        self.xyz=np.column_stack([self.xy,np.zeros(4)])
        self.poly=[0,1,2,3]
        self.a=[(0,1,2),(0,2,3)]
        self.b=[(0,1,3),(1,2,3)]
    def test_alternate_diagonal_exact_support(self):
        self.assertEqual(partition_2d(self.xy,self.poly,self.a)["triangles"],2)
        self.assertEqual(partition_2d(self.xy,self.poly,self.b)["interior_diagonals"],1)
        r=compare(self.xyz[self.a,:],self.xyz[self.b,:],self.xyz,[self.poly],1e-12)
        self.assertTrue(r["complete_polygon_support"])
        self.assertEqual(r["source_matched_triangles"],2)
        self.assertLessEqual(r["numerical_continuous_surface_upper_ft"],1e-12)
    def test_wrong_winding_reported_not_geometry_alias(self):
        r=partition_2d(self.xy,self.poly,[(0,2,1),(0,2,3)])
        self.assertEqual(r["triangles_opposite_polygon_winding"],1)
    def test_duplicate_triangle_refused(self):
        self.assertRaises(ValueError,partition_2d,self.xy,self.poly,[self.a[0],self.a[0]])
    def test_missing_station_refused(self):
        self.assertRaises(ValueError,partition_2d,self.xy,self.poly,[self.a[0]])
    def test_crossing_polygon_refused(self):
        self.assertRaises(ValueError,partition_2d,self.xy,[0,2,1,3],self.a)
    def test_wrong_partition_refused(self):
        self.assertRaises(ValueError,partition_2d,self.xy,self.poly,[(0,1,2),(1,2,3)])
    def test_concave_polygon_valid(self):
        p=np.array([[0.,0.],[2.,0.],[2.,2.],[1.,1.],[0.,2.]])
        r=partition_2d(p,[0,1,2,3,4],[(0,1,3),(1,2,3),(0,3,4)])
        self.assertEqual(r["triangles"],3)
        self.assertEqual(r["interior_diagonals"],2)
    def test_collinear_boundary_station_valid(self):
        p=np.array([[0.,0.],[1.,0.],[2.,0.],[2.,2.],[0.,2.]])
        r=partition_2d(p,[0,1,2,3,4],[(0,1,4),(1,2,3),(1,3,4)])
        self.assertEqual(r["triangles"],3)
    def test_shared_endpoint_overlap_refused(self):
        self.assertTrue(bad_intersection((0,0),(2,0),(0,0),(1,0)))
        self.assertFalse(bad_intersection((0,0),(2,0),(0,0),(-1,0)))
    def test_vertex_map_nonfitted_translation_negative(self):
        self.assertRaises(ValueError,unique_mesh_vertex_map,self.xyz[self.a,:]+[0,0,1],self.xyz,.1)
    def test_vertex_map_ambiguous_refused(self):
        v=self.xyz.copy();v[1]=v[0]+[1e-10,0,0]
        self.assertRaises(ValueError,unique_mesh_vertex_map,v[self.a,:],v,1e-9)
    def test_polygon_assignment_ambiguous_refused(self):
        self.assertRaises(ValueError,assign,[(0,1,2)],[[0,1,2],[0,1,2]])
    def test_approximate_planarity_bound(self):
        v=self.xyz.copy();v[3,2]=1e-6
        r=compare(v[self.a,:],v[self.b,:],v,[self.poly],1e-5)
        self.assertTrue(r["complete_polygon_support"])
        self.assertGreaterEqual(r["numerical_continuous_surface_upper_ft"],1e-6)
        self.assertFalse(r["closed_solid_certified"])
    def test_large_nonplane_refused(self):
        v=self.xyz.copy();v[3,2]=0.01
        r=compare(v[self.a,:],v[self.b,:],v,[self.poly],1e-5)
        self.assertFalse(r["complete_polygon_support"])
        self.assertIsNone(r["numerical_continuous_surface_upper_ft"])

if __name__=="__main__":unittest.main()
