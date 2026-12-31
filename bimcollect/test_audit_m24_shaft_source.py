import math, unittest
from audit_m24_shaft_source import rectangle,covers

class StrictShaftSourceTests(unittest.TestCase):
    def setUp(self):
        self.b=[1.,2.,0.,3.,4.,10.]
        self.lines=[[[1.,2.,0.],[3.,2.,0.]],[[3.,2.,0.],[3.,4.,0.]],[[3.,4.,0.],[1.,4.,0.]],[[1.,4.,0.],[1.,2.,0.]]]
    def test_direction_and_order_not_identity(self):
        self.assertTrue(rectangle(self.b,self.lines))
        self.assertTrue(rectangle(self.b,list(reversed([list(reversed(x)) for x in self.lines]))))
    def test_refuse_incomplete_duplicate_or_diagonal(self):
        self.assertFalse(rectangle(self.b,self.lines[:3]))
        self.assertFalse(rectangle(self.b,self.lines[:3]+[self.lines[0]]))
        self.assertFalse(rectangle(self.b,[[[1.,2.,0.],[3.,4.,0.]]]+self.lines[1:]))
    def test_refuse_bad_plane_or_nonfinite(self):
        self.assertFalse(rectangle(self.b,[[[1.,2.,0.1],[3.,2.,0.]]]+self.lines[1:]))
        self.assertFalse(rectangle(self.b,[[[math.nan,2.,0.],[3.,2.,0.]]]+self.lines[1:]))
    def test_floor_containment_not_partial_intersection(self):
        self.assertTrue(covers(self.b,[0.,0.,1.,5.,5.,2.]))
        self.assertFalse(covers(self.b,[1.,0.,1.,5.,5.,2.]))
        self.assertFalse(covers(self.b,[0.,0.,9.,5.,5.,11.]))
        self.assertFalse(covers(self.b,[0.,0.,1.,5.,5.,1.]))
if __name__=="__main__":unittest.main()
