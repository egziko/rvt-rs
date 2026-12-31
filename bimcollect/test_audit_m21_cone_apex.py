import unittest,numpy as np
import recover_m19_uv as uv
from audit_m21_cone_apex import analytic_cone_dot,recover
from audit_m20_shower_chart import exact_uv_area
def surface():
    return uv.Surface({'class':'ConeSurf','surface_fields':{'m_Envelope':{'m_corners':[[-1.,-.1],[1.,1.]]},'m_center':[0.,0.,0.],'m_halfAngle':.7,'m_xVec':[1.,0.,0.],'m_yVec':[0.,1.,0.],'m_zVec':[0.,0.,1.],'m_orientFlag':True}})
class TestConeApex(unittest.TestCase):
    def test_analytic_winding_both_signed_charts(self):
        s=surface()
        for t in (np.array([[0.,.1],[.2,.1],[0.,.2]]),np.array([[0.,-.2],[.2,-.2],[0.,-.1]])):
            a=analytic_cone_dot(s,t,80);b=analytic_cone_dot(s,t,110)
            self.assertNotEqual(a,0);self.assertNotEqual(b,0);self.assertEqual(a>0,b>0);self.assertEqual(b>0,exact_uv_area(t)>0)
    def test_exact_axis_coincident_area(self):
        s=surface();self.assertEqual(analytic_cone_dot(s,np.array([[0.,0.],[.2,0.],[0.,.1]]),80),0)
    def test_scope_mutation_refused(self):
        with self.assertRaises(ValueError):recover({'owner':0,'carrier':4770,'face':6176},{})
        with self.assertRaises(ValueError):recover({'owner':1546467,'carrier':4770,'face':6176,'tag':27,'class':'ConeSurf','loops':[]},{})
if __name__=='__main__':unittest.main()
