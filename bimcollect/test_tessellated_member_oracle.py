import unittest
from tessellated_member_oracle import _cap_prism_area

def box(w=1.,h=2.,length=10.):
    v=[(0.,0.,0.),(w,0.,0.),(w,h,0.),(0.,h,0.),(0.,0.,length),
       (w,0.,length),(w,h,length),(0.,h,length)]
    faces=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    return v,faces

class PolygonTests(unittest.TestCase):
    def test_box(self):
        v,f=box()
        self.assertAlmostEqual(_cap_prism_area(v,f,10.),2.)
    def test_mitred_box_selects_span(self):
        v,f=box()
        v[5]=(1.,0.,11.);v[6]=(1.,2.,11.)
        self.assertAlmostEqual(_cap_prism_area(v,f,11.),2.)
    def test_ambiguous_cube(self):
        v,f=box(1.,1.,1.)
        self.assertIsNone(_cap_prism_area(v,f,1.))
    def test_missing_span(self):
        v,f=box()
        self.assertIsNone(_cap_prism_area(v,f,9.))
    def test_open(self):
        v,f=box()
        self.assertIsNone(_cap_prism_area(v,f[:-1],10.))
    def test_wrong_winding(self):
        v,f=box()
        f[0]=tuple(reversed(f[0]))
        self.assertIsNone(_cap_prism_area(v,f,10.))
    def test_taper(self):
        v,f=box()
        v[5]=(0.8,0.,10.);v[6]=(0.8,2.,10.)
        self.assertIsNone(_cap_prism_area(v,f,10.))

if __name__=='__main__':unittest.main()
