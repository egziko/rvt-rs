import unittest
from fractions import Fraction as F
from audit_m19_ruled_chord_source import circle,circle_residual,scaled_profile_discrepancy
def semicircle():
    return [[F(1),F(0),F(0),F(1)],[F(1),F(2),F(0),F(1,3)],
            [F(-1),F(2),F(0),F(1,3)],[F(-1),F(0),F(0),F(1)]]
class TestRuledSource(unittest.TestCase):
    def test_exact_rational_circle(self):
        p=semicircle();c,r2=circle(p)
        self.assertEqual(c,[0,0]);self.assertEqual(r2,1)
        self.assertEqual(circle_residual(p,c,r2),0)
    def test_circle_perturbation(self):
        p=semicircle();c,r2=circle(p);p[1][1]+=F(1,100)
        self.assertGreater(circle_residual(p,c,r2),0)
    def test_exact_homothety(self):
        p=semicircle();q=[[2*x,2*y,z+1,w] for x,y,z,w in p];c,_=circle(p)
        self.assertEqual(scaled_profile_discrepancy(p,q,c,F(2)),0)
        q[1][0]+=F(1,100)
        self.assertGreater(scaled_profile_discrepancy(p,q,c,F(2)),0)
if __name__=="__main__":unittest.main()
