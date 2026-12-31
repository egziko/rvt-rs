import os,pathlib,unittest
import numpy as np
from shapely.geometry import Polygon
from audit_m21_reference_outliers import hits,with_origins
from audit_m21_hermite_chord import project_uv,affine_3d
from audit_m21_toilet_void import ring_winding
from audit_m19_reference_chord417 import closest_all

class ValidationTests(unittest.TestCase):
    def test_source_sample_origin_index(self):
        rng=np.random.default_rng(5);t=rng.normal(size=(8,3,3))
        pts,origin=with_origins(t)
        for p,k in zip(pts,origin):
            actual=np.r_[t[k],t[k].mean(0)[None],[(t[k,i]+t[k,(i+1)%3])/2 for i in range(3)]]
            self.assertTrue(any(np.array_equal(a,p) for a in actual))
    def test_ray_winding(self):
        p=np.array([[0.,0.],[4,0],[4,4],[0,4]])
        self.assertEqual(ring_winding([1.,1.],p),1)
        self.assertEqual(ring_winding([1.,1.],p[::-1]),-1)
        self.assertEqual(ring_winding([5.,1.],p),0)
        # Connected via retraced segment (native STEP weakly-simple trim
        # resembles this); winding inside the subtracted inner ring is zero.
        ring=np.r_[p,p[:1],[[1.,1.],[1.,3.],[3.,3.],[3.,1.],[1.,1.]],p[:1]]
        self.assertEqual(ring_winding([2.,2.],ring),0)
        self.assertEqual(ring_winding([.5,2.],ring),1)
    def test_project_uv_conservative(self):
        t=np.array([[[0.,0.],[1.,0.],[0.,1.]],[[0.,0.],[1.,0.],[0.,1.]],[[0.,0.],[1.,0.],[2.,0.]]])
        p=np.array([[.25,.25],[1.,1.],[1.,0.]])
        b,valid=project_uv(p,t)
        self.assertTrue(valid[0] and valid[1] and not valid[2])
        self.assertTrue((b[0]>=0).all() and (b[1]<0).any())
        self.assertTrue(np.allclose(b[0],[.5,.25,.25]))
    def test_affine_3d_reject_off_triangle(self):
        t=np.tile(np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]]),(4,1,1))
        p=np.array([[.25,.25,0.],[.25,.25,.01],[1.,1.,0.],[.1,.2,0.]])
        b,valid=affine_3d(p,t)
        self.assertTrue(np.array_equal(valid,[True,False,False,True]))
        self.assertTrue(np.allclose(b[0],[.5,.25,.25]))
    @unittest.skipUnless(os.environ.get("M21_NEAREST_BVH"),"set compiled diagnostic binary path")
    def test_bvh_point_nearest_cross_check(self):
        b=pathlib.Path(os.environ["M21_NEAREST_BVH"])
        rng=np.random.default_rng(100);t=rng.normal(size=(40,3,3));p=rng.normal(size=(50,3))
        w,h=hits(p,t,b,0.)
        exp=[closest_all(q,t) for q in p];expected=np.array([z[0] for z in exp])
        self.assertEqual(len(h),len(p))
        self.assertTrue(np.allclose(h["distance"],expected,atol=1e-8,rtol=0))
        self.assertAlmostEqual(w["distance"],expected.max(),places=8)
        for k,i,z in h:
            self.assertAlmostEqual(z,closest_all(p[k],t[i:i+1])[0],places=8)
    @unittest.skipUnless(os.environ.get("M21_NEAREST_BVH"),"set compiled diagnostic binary path")
    def test_bvh_refuses_bad_triangles(self):
        b=pathlib.Path(os.environ["M21_NEAREST_BVH"])
        with self.assertRaises(ValueError):hits(np.array([[0.,0.,0.]]),np.full((1,3,3),np.nan),b)

if __name__=="__main__":unittest.main()
