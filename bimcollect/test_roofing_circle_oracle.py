import math
import unittest
from roofing_circle_oracle import exact_half_circle_profile


class RoofingReferenceContract(unittest.TestCase):
    points = ((-1.,0.), (0.,-1.), (1.,0.), (0.,1.))
    arcs = [(1,2,3),(3,4,1)]

    def test_two_semicircles(self):
        c,r = exact_half_circle_profile(self.points,self.arcs)
        self.assertEqual(c,(0.,0.))
        self.assertAlmostEqual(math.pi*r*r,math.pi)

    def test_reverse_winding(self):
        self.assertEqual(exact_half_circle_profile(self.points,[(3,2,1),(1,4,3)]),((0.,0.),1.))

    def test_open_or_repeated(self):
        self.assertIsNone(exact_half_circle_profile(self.points, [(1,2,3),(3,2,1)]))
        self.assertIsNone(exact_half_circle_profile(self.points, [(1,2,3),(3,4,2)]))

    def test_wrong_radius(self):
        self.assertIsNone(exact_half_circle_profile(((-1.,0.),(0.,-0.9),(1.,0.),(0.,1.)),self.arcs))

    def test_same_half_circle(self):
        self.assertIsNone(exact_half_circle_profile(((-1.,0.),(0.,-1.),(1.,0.),(0.6,-0.8)),self.arcs))

    def test_nan(self):
        self.assertIsNone(exact_half_circle_profile(((-1.,0.),(0.,float("nan")),(1.,0.),(0.,1.)),self.arcs))


if __name__ == "__main__":
    unittest.main()
