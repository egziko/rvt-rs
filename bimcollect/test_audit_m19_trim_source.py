import unittest
import audit_m19_trim_corners as a
import audit_m19_ruled_continuation as c

def edge(i,side,faces,successor,pts):
    return {"edge":i,"side":side,"faces":faces,"next":successor,"other_in_carrier":None not in faces,
            "uv":[[float(j),0.] for j in range(len(pts))],"rust_samples":[{"point":p} for p in pts]}
def triangle(face,side):
    p=[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]
    lp=face+10
    return {"face":face,"tag":face,"class":"Plane","loops":[{"loop":lp,
      "edges":[edge(100+i,side,[10,11],100+i+1 if i<2 else lp,[p[i],p[(i+1)%3]]) for i in range(3)]}]}

class TestTrim(unittest.TestCase):
    def setUp(self):
        self.prev=a.CAP,a.REVIEW;a.CAP=1e-4;a.REVIEW=False
    def tearDown(self):a.CAP,a.REVIEW=self.prev
    def test_complete_reciprocal(self):
        counts,plan=a.carrier([triangle(10,0),triangle(11,1)],[10,11])
        self.assertEqual(counts["counts"]["fully_qualified_edges"],3)
        self.assertEqual(counts["counts"]["faces_all_boundaries_qualified"],2)
    def test_nonreciprocal(self):
        x=triangle(10,0);y=triangle(11,1)
        y["loops"][0]["edges"][0]["faces"][0]=99
        out,plan=a.carrier([x,y],[10,11])
        self.assertNotIn("faces_all_boundaries_qualified",out["counts"])
    def test_wrong_successor(self):
        x=triangle(10,0);y=triangle(11,1)
        x["loops"][0]["edges"][0]["next"]=102
        with self.assertRaises(ValueError):a.carrier([x,y],[10,11])
    def test_radius_cap_no_transitive_drift(self):
        q=[((0,),[0.,0.,0.]),((1,),[0.8e-4,0.,0.]),((2,),[1.6e-4,0.,0.])]
        with self.assertRaises(ValueError):a.medoid(q)
        a.REVIEW=True
        xyz,diameter,radius=a.medoid(q)
        self.assertEqual(xyz,q[1][1]);self.assertGreater(diameter,a.CAP);self.assertLess(radius,a.CAP)
        q[2]=((2,),[3e-4,0.,0.])
        with self.assertRaises(ValueError):a.medoid(q)
    def test_two_edge_direction_equivalent(self):
        e1=edge(1,0,[10,11],2,[[0,0,0],[0.5,1,0],[1,0,0]])
        e2=edge(2,0,[10,11],11,[[0,0,0],[0.5,-1,0],[1,0,0]])
        self.assertEqual(a.order_options({"edges":[e1,e2]}),(False,True))
    def test_topology_ambiguous_ends(self):
        e1=edge(1,0,[10,11],2,[[0,0,0],[1e-5,0,0]])
        e2=edge(2,0,[10,11],11,[[0,0,0],[1e-5,0,0]])
        with self.assertRaises(ValueError):a.order_options({"edges":[e1,e2]})
    def test_open_native_null_side(self):
        x=triangle(10,0)
        for e in x["loops"][0]["edges"]:e["faces"]=[10,None];e["other_in_carrier"]=False
        out,_=a.carrier([x],[10]);self.assertNotIn("faces_all_boundaries_qualified",out["counts"])
        a.REVIEW=True;out,_=a.carrier([x],[10])
        self.assertEqual(out["counts"]["retained_explicit_native_open_edges"],3)
        self.assertEqual(out["counts"]["faces_all_boundaries_qualified"],1)
    def test_profile_continuation(self):
        f={"m_NodeArray":[{"m_iParametr":float(i),"m_iPoint":[float(i),0.,0.],"m_iTangent":[1.,0.,0.]} for i in range(6)],
           "m_endParams":[0.,5.],"m_Periodic":False}
        p={"class":"GHermiteSpline","fields":f}
        self.assertEqual(c.profile(p,-0.1,False),[0.,0.,0.])
        self.assertAlmostEqual(c.profile(p,-0.1,True)[0],-0.1)
        self.assertAlmostEqual(c.profile(p,5.1,True)[0],5.1)
        f["m_Periodic"]=True
        with self.assertRaises(ValueError):c.profile(p,-0.1,True)

if __name__=="__main__":unittest.main()

