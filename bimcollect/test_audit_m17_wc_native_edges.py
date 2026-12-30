import unittest
import audit_m17_wc_native_edges as mod
import numpy as np
class Tests(unittest.TestCase):
 def test_plane(self):
  f={"m_origin":[2,3,4],"m_xVec":[1,0,0],"m_yVec":[0,1,0]}
  np.testing.assert_array_equal(mod.evaluate("Plane",f,[[1,2],[3,4]]),[[3,5,4],[5,7,4]])
 def test_cylinder(self):
  f={"m_center":[0,0,1],"m_xVec":[1,0,0],"m_yVec":[0,1,0],"m_zVec":[0,0,1],"m_radius":2}
  np.testing.assert_allclose(mod.evaluate("CylSurf",f,[[0,4],[np.pi/2,0]]),[[2,0,5],[0,2,1]],atol=1e-15)
 def test_bad_surface(self):
  with self.assertRaises(ValueError):mod.evaluate("Other",{"m_xVec":[1,0,0],"m_yVec":[0,1,0]},[[0,0]])
 def test_nearest_observation(self):
  np.testing.assert_allclose(mod.nearest(np.array([[0,0,0],[1,1,1]]),np.array([[0,0,0],[0,1,1]])),[0,1])
 def test_quantized_single_triangle_not_closed(self):
  d=mod.position_edge_census([{"vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,2]]}])
  self.assertEqual(d["bad_oriented_edges"],3);self.assertFalse(d["solid_closure_certified"])
 def test_indices(self):
  with self.assertRaises(ValueError): mod.checked_mesh({"vertices":[[0,0,0]],"triangles":[[0,1,2]]})
 def test_raw_edges(self):
  row={"kind":"face_edge_source","carrier":9,"face_index":1,"face_tag":11,"side":0,
   "adjacent_faces":[1,2],"loop_open":False,"loop_index":20,"edge_index":30,"next_index":20,
   "endpoints":[{"uv":[[0,0],[0,0]]},{"uv":[[1,1],[1,1]]}],"interior":[]}
  other={**row,"face_index":2,"face_tag":12,"side":1,"loop_index":21,"next_index":21}
  loops=[dict(kind="loop_source",face_index=1,face_tag=11,loop_index=20,edges=[30]),
         dict(kind="loop_source",face_index=2,face_tag=12,loop_index=21,edges=[30])]
  proof=dict(carrier=9,edges=1,reciprocal_two_face_edges=1,native_boundary_edges=0,external_carrier_edges=0,mismatched_edges=0,loops=2)
  self.assertEqual(len(mod.source_edges([row,other,*loops],proof,{1:11,2:12})),1)
  with self.assertRaises(ValueError): mod.source_edges([row,{**other,"endpoints":[]},*loops],proof,{1:11,2:12})
  with self.assertRaises(ValueError):mod.source_edges([row,{**other,"next_index":99},*loops],proof,{1:11,2:12})
  np.testing.assert_array_equal(mod.sample_uv(row),[[0,0],[1,1]])
if __name__=='__main__': unittest.main()
