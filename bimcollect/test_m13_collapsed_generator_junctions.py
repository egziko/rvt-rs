"""Synthetic controls for the source-only straight generator conformance audit."""
import unittest
import numpy as np
from audit_m13_collapsed_generator_junctions import conform, topology

class ConformingJunction(unittest.TestCase):
    def setUp(self):
        self.a=np.array([0.,0.,0.]); self.b=np.array([1.,0.,0.])
        self.m=np.array([.5,0.,0.]); self.c=np.array([0.,1.,0.]); self.d=np.array([0.,-1.,0.])
        self.t=np.array([[self.a,self.b,self.c],[self.m,self.a,self.d],[self.b,self.m,self.d]])
    def trial(self,t=None,cols=None,others=None):
        if t is None:t=self.t
        if cols is None:cols=[True]+[False]*(len(t)-1)
        if others is None:others=[False]+[True]*(len(t)-1)
        return conform(t,cols,others)
    def test_exact_opposed_chain(self):
        out,s=self.trial()
        self.assertEqual(len(s),1)
        self.assertEqual(s[0]["subsegments"],2)
        self.assertEqual(len(out),4)
        self.assertEqual(topology(self.t)["bad_edges"]-topology(out)["bad_edges"],3)
        self.assertAlmostEqual(topology(self.t)["area_sqft"],topology(out)["area_sqft"],places=14)
    def test_wrong_winding(self):
        t=self.t.copy();t[1:]=t[1:,::-1]
        out,s=self.trial(t);self.assertEqual(s,[]);self.assertTrue(np.array_equal(t,out))
    def test_missing_chain_piece(self):
        t=self.t[:2]
        out,s=self.trial(t);self.assertEqual(s,[]);self.assertTrue(np.array_equal(t,out))
    def test_noncollinear_chain(self):
        t=self.t.copy();t[1,0,1]=1e-4;t[2,1,1]=1e-4
        out,s=self.trial(t);self.assertEqual(s,[]);self.assertTrue(np.array_equal(t,out))
    def test_wrong_neighbor_type(self):
        out,s=self.trial(others=[False,True,False]);self.assertEqual(s,[]);self.assertTrue(np.array_equal(self.t,out))
    def test_unverified_collapsed(self):
        out,s=self.trial(cols=[False,False,False]);self.assertEqual(s,[]);self.assertTrue(np.array_equal(self.t,out))

if __name__=="__main__":unittest.main()
