import unittest
from fractions import Fraction as F
from audit_m19_revolution_trim import (radial_derivative_controls,radius_domain_proof,
   radius_limit_polynomial,prove_nonpositive,sphere_bound)

def h(points,weights=None):
    weights=weights or [1]*len(points)
    return [[F(x)*F(w) for x in p]+[F(w)] for p,w in zip(points,weights)]
class TestRevTrim(unittest.TestCase):
    def test_monotone_radius(self):
        self.assertLess(max(radial_derivative_controls(h([[1,0,-1],[F(1,2),0,-1],[F(1,10),0,0]]))),0)
    def test_nonmonotone_rejected(self):
        self.assertGreater(max(radial_derivative_controls(h([[1,0,-1],[2,0,-1],[F(1,10),0,0]]))),0)
    def test_radial_domain(self):
        p=h([[1,0,-1],[F(1,2),0,0],[0,0,0]])
        q=h([[F(1,2),0,-1],[F(1,2),0,0]])
        self.assertGreater(radius_domain_proof(p,q),0)
        q=h([[F(3,2),0,-1],[F(3,2),0,0]])
        with self.assertRaisesRegex(ValueError,"radius is not bounded"):radius_domain_proof(p,q)
    def test_bernstein_subdivision(self):
        self.assertTrue(prove_nonpositive([F(-1),F(1,4),F(-1)])[0])
        self.assertFalse(prove_nonpositive([F(1),F(2)])[0])
    def test_implicit_residual_detects_off_surface(self):
        # Near-exact binary64 rational circle arc, branch above equator.
        w=F.from_float(.9**.5)
        p=h([[F(3,5),0,F(-1,5)],[F(1,3),0,0],[0,0,0]],[1,w,1])
        self.assertLess(float(sphere_bound(p,p)),1e-12)
        q=[v.copy() for v in p];q[0][2]+=F(1,100)*q[0][3]
        self.assertGreater(float(sphere_bound(p,q)),1e-4)
if __name__=="__main__":unittest.main()
