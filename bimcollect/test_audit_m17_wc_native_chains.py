import unittest
import audit_m17_wc_native_chains as a
class Tests(unittest.TestCase):
 def test_chain_unique(self):
  g={0:{1,3},1:{0,2},2:{1,3},3:{0,2}}
  self.assertEqual(a.chain(g,0,2,{3}),([0,1,2],"qualified"))
  self.assertIsNone(a.chain(g,0,2,set())[0])
  self.assertIsNone(a.chain(g,0,0,set())[0])
 def test_chain_branch_refuse(self):
  g={0:{1,2,3},1:{0,2},2:{0,1},3:{0}}
  self.assertIsNone(a.chain(g,0,2,set())[0])
 def test_boundary_graph(self):
  mesh={"vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,2],[0,0,1]]}
  g=a.boundary_graph(mesh)
  self.assertEqual(len(g),3);self.assertTrue(all(len(ns)==2 for ns in g.values()))
 def test_point_to_chain(self):
  self.assertAlmostEqual(a.pt_polyline([(1,1,0)],[(0,0,0),(2,0,0)]),0.0003048,places=12)
 def test_keys(self):
  self.assertEqual(a.keys([[1,0,0],[1.00000001,0,0]]),[(1000000,0,0),(1000000,0,0)])
  with self.assertRaises(ValueError):a.keys([[float("inf"),0,0]])
if __name__=="__main__":unittest.main()
