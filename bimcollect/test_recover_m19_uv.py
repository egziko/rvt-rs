import unittest, numpy as np
from recover_m19_uv import Surface,Curve,mesh_face,ring_polygon,validate_raw,PIN
def e(a,b):
 return {"uv":[list(a),list(b)],"rust_samples":[{"point":[*a,0]},{"point":[*b,0]}]}
def lp(points):
 return {"edges":[e(a,b) for a,b in zip(points,points[1:]+points[:1])]}
def face(loops):
 return {"class":"Plane","surface_fields":{"m_origin":[0,0,0],"m_xVec":[1,0,0],"m_yVec":[0,1,0],"m_orientFlag":True},"face_flags":0,"face_regions":[],"loops":loops}
class MeshTests(unittest.TestCase):
 def test_plane_and_hole(self):
  r=mesh_face(face([lp([(0,0),(1,0),(1,1),(0,1)]),lp([(.2,.2),(.2,.8),(.8,.8),(.8,.2)])]))
  t=np.array(r["vertices"])[r["triangles"]]
  cr=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
  self.assertAlmostEqual(np.linalg.norm(cr,axis=1).sum()/2,.64)
  self.assertTrue((cr[:,2]>0).all())
 def test_exact_successor_microgap_keeps_corner(self):
  f=face([lp([(0,0),(1,0),(1,1),(0,1)])])
  f["loops"][0]["edges"][1]=e((1,0.00001),(1,1))
  r=mesh_face(f); self.assertTrue([1.,0.00001,0.] in r["vertices"] or [1.,0.,0.] in r["vertices"]);self.assertGreater(r["join_gap_ft"],0)
 def test_large_gap_refusal(self):
  f=face([lp([(0,0),(1,0),(1,1),(0,1)])])
  f["loops"][0]["edges"][1]=e((1,.01),(1,1))
  with self.assertRaises(ValueError):mesh_face(f)
 def test_mutated_point_refusal(self):
  f=face([lp([(0,0),(1,0),(1,1),(0,1)])])
  f["loops"][0]["edges"][1]["rust_samples"][0]["point"][2]=1
  with self.assertRaisesRegex(ValueError,"evaluation mismatch"):mesh_face(f)
 def test_self_cross_refusal(self):
  with self.assertRaisesRegex(ValueError,"simple native trim"):mesh_face(face([lp([(0,0),(1,1),(1,0),(0,1)])]))
 def test_two_edge_global_reversal(self):
  a=e((0,0),(1,0));a["uv"].insert(1,[.5,.5]);a["rust_samples"].insert(1,{"point":[.5,.5,0]})
  f=face([{"edges":[a,e((1,0),(0,0))]}]);self.assertGreater(len(mesh_face(f)["triangles"]),0)
 def test_source_topology_proof_and_mutants(self):
  sha=next(iter(PIN));root=min(PIN[sha]);f=face([lp([(0,0),(1,0),(1,1),(0,1)])]);f.update(kind="raw_face",owner=1,carrier=2,face=3)
  f["loops"][0]["loop"]=10
  for i,e0 in enumerate(f["loops"][0]["edges"]):
   e0.update(edge=i+20,side=0,faces=[3,None],other_in_carrier=False,next=i+21 if i<3 else 10)
  h={"kind":"header","file_sha":sha,"roots":[root]};r={"kind":"root","root":root,"selected":1,"diagnostics":[]}
  c={"kind":"carrier","root":root,"owner":1,"carrier":2,"faces":[3],"hidden":False,"filtered":False,"owner_body_sha":"pinned-test", "transform":np.eye(4).tolist()}
  tail={"kind":"pointer_census"}
  self.assertEqual(validate_raw([h,r,c,f,tail])["explicit_unpaired_native_edge_sides"],4)
  f["loops"][0]["edges"][0]["next"]=23
  with self.assertRaisesRegex(ValueError,"successor mismatch"):validate_raw([h,r,c,f,tail])
 def test_profile(self):
  p=Curve({"class":"GNurbSpline","fields":{"m_Degree":1,"m_Closed":False,"m_endParams":[0,1],"m_Knots":[0,0,1,1],"m_ctrlPoints":[{"m_Point":[0,0,0],"m_w":1},{"m_Point":[1,0,0],"m_w":2}]}})
  x,d=p.eval(np.array([.5]));self.assertAlmostEqual(x[0,0],2/3);self.assertAlmostEqual(d[0,0],8/9)
if __name__=="__main__":unittest.main()
