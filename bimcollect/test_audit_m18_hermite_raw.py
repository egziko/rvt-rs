import unittest
import numpy as np
from audit_m18_hermite_raw import Hermite

def synthetic(f, df, mixed, orient=True, u=(0.,1.),v=(0.,1.)):
    return {"m_uParams":u,"m_vParams":v,"m_Envelope":{"m_corners":[[-.1,-.1],[1.1,1.1]]},
            "m_NodeArray":[{"m_iPoint":f(x,y),"m_iTangent":df(x,y),"m_iMixedDer":mixed(x,y)}
                           for y in v for x in u],"m_constructedOK":True,"m_orientFlag":orient,
            "m_periodic":[False,False]}

class HermiteAuditTest(unittest.TestCase):
    def test_nonuniform_tensor_cubic_point_and_normal(self):
        f=lambda u,v:[u,v,u**3*v**2+2*u*v**3]
        d=lambda u,v:[[1,0,3*u*u*v*v+2*v**3],[0,1,2*u**3*v+6*u*v*v]]
        m=lambda u,v:[0,0,6*u*u*v+6*v*v]
        for orient in (True,False):
            h=Hermite(synthetic(f,d,m,orient,u=(0.,.2,1.),v=(0.,.7,1.)))
            for u in (-.05,0,.2,.63,1,1.04):
                for v in (-.03,0,.19,.7,1,1.02):
                    p,n=h.evaluate([u,v])
                    np.testing.assert_allclose(p,f(u,v),atol=1e-12)
                    normal=np.cross(*d(u,v));normal=normal/np.linalg.norm(normal)*(1 if orient else -1)
                    np.testing.assert_allclose(n,normal,atol=1e-11)
    def test_curve_bound_includes_noniso_multicell_samples(self):
        f=lambda u,v:[u,v,u**3*v**3]
        d=lambda u,v:[[1,0,3*u*u*v**3],[0,1,3*u**3*v*v]]
        m=lambda u,v:[0,0,9*u*u*v*v]
        h=Hermite(synthetic(f,d,m,u=(0.,.1,.2,1.),v=(0.,.3,1.)))
        a=np.array([-.05,.1]);b=np.array([1.05,.93])
        sample=np.array([h.evaluate(a+(b-a)*t)[0] for t in np.linspace(0,1,1001)])
        self.assertGreaterEqual(h.path_bound(a,b)+1e-10,np.linalg.norm(np.diff(sample,axis=0),axis=1).sum())
    def test_coincident_endpoints_do_not_certify_pole(self):
        # Same endpoints and midpoint, but a nonconstant cubic.
        h=Hermite(synthetic(lambda u,v:[0,v,u*(u-.5)*(u-1)],
                lambda u,v:[[0,0,3*u*u-3*u+.5],[0,1,0]],lambda u,v:[0,0,0]))
        for x in (0,.5,1):np.testing.assert_allclose(h.evaluate([x,0])[0],[0,0,0])
        self.assertGreater(h.path_bound([0,0],[1,0]),.09)

if __name__=="__main__": unittest.main()
