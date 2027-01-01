import unittest
from fractions import Fraction as F
from math_certificate import certify

def fixture(x):return dict(m_Degree=3,m_Closed=False,m_Rational=False,m_ctrlPoints=[dict(m_Point=[v,0,0],m_w=1) for v in x],m_Knots=[0]*4+[1]*4,m_endParams=[0,1])
class MathCertificate(unittest.TestCase):
    def test_straight_exact(self):
        a=certify(fixture([0,1,2,3]),1,2)
        self.assertEqual(a['projected_area'],F(6)*F(381,1250)**2)
        self.assertLessEqual(a['net_area_lower'],a['projected_area']);self.assertGreaterEqual(a['net_area_upper'],a['projected_area'])
    def test_refuse_fold(self):
        with self.assertRaises(AssertionError):certify(fixture([0,4,-2,3]),1,2)
    def test_rational_trim_plane(self):
        for key,value in [('m_Rational',True),('m_endParams',[.1,1]),('m_ctrlPoints',[dict(m_Point=[v,v,0],m_w=1) for v in range(4)]),('m_Knots',[0]*4+[0.5,1,1,1])]:
            a=fixture([0,1,2,3]);a[key]=value
            with self.subTest(key=key),self.assertRaises(AssertionError):certify(a,1,2)
if __name__=='__main__':unittest.main()
