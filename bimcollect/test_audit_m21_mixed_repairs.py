import copy, math, unittest
from fractions import Fraction as F
import numpy as np
import recover_m19_uv as uv
from audit_m21_mixed_repairs import exact_hermite_path, ring_data, supplemental_loop, periodic_face, chain_paths

def hermite(scale=1):
    U=[0.,.5,1.];W=[0.,1.]
    nodes=[{'m_iPoint':[x*scale,y*scale,0.], 'm_iTangent':[[scale,0.,0.],[0.,scale,0.]],'m_iMixedDer':[0.,0.,0.]} for y in W for x in U]
    return {'class':'HermiteSurf','surface_fields':{'m_Envelope':{'m_corners':[[0.,0.],[1.,1.]]},'m_uParams':U,'m_vParams':W,'m_NodeArray':nodes,'m_periodic':[False,False],'m_constructedOK':True,'m_orientFlag':True}}

def plane():
    return {'class':'Plane','surface_fields':{'m_Envelope':{'m_corners':[[0.,0.],[4.,4.]]},'m_origin':[0.,0.,0.],'m_xVec':[1.,0.,0.],'m_yVec':[0.,1.,0.],'m_orientFlag':True}}

def loop(points):
    return {'edges':[{'edge':i,'uv':[list(a),list(b)]} for i,(a,b) in enumerate(zip(points,points[1:]+points[:1]))]}

class TestM21MixedRepairs(unittest.TestCase):
    def test_exact_rational_line_bound_including_native_knot(self):
        s=uv.Surface(hermite());length,pts=exact_hermite_path(s,[0.,0.],[1.,1.])
        self.assertEqual(length,F(2))
        np.testing.assert_array_equal(pts,[[0.,0.],[.5,.5],[1.,1.]])
    def test_exact_rational_reverse_and_zero(self):
        s=uv.Surface(hermite());a=[.75,.5];b=[.25,.25]
        length,pts=exact_hermite_path(s,a,b);self.assertEqual(length,F(3,4));np.testing.assert_array_equal(pts[0],a);np.testing.assert_array_equal(pts[-1],b)
        self.assertEqual(exact_hermite_path(s,a,a)[0],0)
    def test_disjoint_same_orientation(self):
        r=plane();r['loops']=[loop([(0.,0.),(1.,0.),(1.,1.),(0.,1.)]),loop([(2.,0.),(3.,0.),(3.,1.),(2.,1.)])]
        self.assertEqual(len(ring_data(r,uv.Surface(r),'disjoint')),2)
    def test_disjoint_rejects_opposite_orientation(self):
        r=plane();r['loops']=[loop([(0.,0.),(1.,0.),(1.,1.),(0.,1.)]),loop([(2.,0.),(2.,1.),(3.,1.),(3.,0.)])]
        with self.assertRaises(ValueError):ring_data(r,uv.Surface(r),'disjoint')
    def test_disjoint_rejects_intersection(self):
        r=plane();r['loops']=[loop([(0.,0.),(1.,0.),(1.,1.),(0.,1.)]),loop([(.5,.5),(2.,.5),(2.,2.),(.5,2.)])]
        with self.assertRaises(ValueError):ring_data(r,uv.Surface(r),'disjoint')
    def test_no_physical_gap_broadening(self):
        r=plane();lp=loop([(0.,0.),(1.,0.),(1.,1.),(0.,1.)]);lp['edges'][0]['uv'][-1][0]-=.001
        with self.assertRaises(ValueError):chain_paths(lp,uv.Surface(r))
    def test_narrow_cylinder_preserves_both_uv_endpoints(self):
        r={'class':'CylSurf','surface_fields':{'m_Envelope':{'m_corners':[[0.,-4e-6],[1.,4e-6]]},'m_radius':.001,'m_center':[0.,0.,0.],'m_xVec':[1.,0.,0.],'m_yVec':[0.,1.,0.],'m_zVec':[0.,0.,1.],'m_orientFlag':True}}
        p=[0.,4e-6];q=[0.,-4e-6];z=[1.,0.]
        lp={'edges':[{'edge':0,'uv':[z,p]},{'edge':1,'uv':[z,q]}]}
        # At this small radius the wrong endpoint may also be within the
        # allowed physical join tolerance; fail closed unless unique chain.
        r['surface_fields']['m_radius']=.1
        ring,_,_,proof=supplemental_loop(lp,uv.Surface(r),'cyl')
        self.assertTrue(any(np.array_equal(x,p) for x in ring));self.assertTrue(any(np.array_equal(x,q) for x in ring));self.assertLess(proof[0]['bound_mm'],.12)
        r['surface_fields']['m_Envelope']['m_corners'][1][1]=.1
        with self.assertRaises(ValueError):supplemental_loop(lp,uv.Surface(r),'cyl')
    def test_periodic_reject_unscoped_face_and_node_count(self):
        with self.assertRaises(ValueError):periodic_face({'owner':99,'carrier':4807,'face':9337,'tag':0,'class':'HermiteSurf'}, {})
        r=hermite();r.update(owner=1546467,carrier=4807,face=9337,tag=0)
        with self.assertRaises(ValueError):periodic_face(r,{})
if __name__=='__main__':unittest.main()
