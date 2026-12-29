import tempfile,unittest
from pathlib import Path
from verify_m9_selected_svg import path_segments,section_from_triangles,distance_segment,parse_svg,clip_rectangle

FRAME={'origin':[0,0,0],'right':[1,0,0],'up':[0,1,0],'look':[0,0,-1]}
class PreviewTests(unittest.TestCase):
    def test_svg_y_inversion(self):
        self.assertEqual(path_segments('M1 2L3 -4 '),[((1.,-2.),(3.,4.))])
    def test_path_refuses_injection(self):
        for d in ('M1 2C3 4 5 6 7 8','M0 0L0 0','M0 0Linf 1'):
            self.assertRaises(AssertionError,path_segments,d)
    def test_native_triangle_cut(self):
        r=section_from_triangles([(0,0,0),(2,0,0),(2,0,2)],[(0,1,2)],1,FRAME)
        self.assertEqual(len(r),1);self.assertAlmostEqual(distance_segment((1.5,0),r[0]),0.)
        self.assertEqual(section_from_triangles([(0,0,0),(2,0,0),(2,0,2)],[(0,1,2)],3,FRAME),[])
    def test_coplanar_refused(self):
        self.assertEqual(section_from_triangles([(0,0,1),(1,0,1),(1,1,1)],[(0,1,2)],1,FRAME),[])
    def test_distance(self):
        self.assertAlmostEqual(distance_segment((1,1),((0,0),(2,0))),1.)
        self.assertAlmostEqual(distance_segment((3,0),((0,0),(2,0))),1.)
    def test_reference_clipping(self):
        self.assertEqual(clip_rectangle(((-1.,1.),(3.,1.)),(0.,2.,0.,2.)),((0.,1.),(2.,1.)))
        self.assertIsNone(clip_rectangle(((-1.,3.),(3.,3.)),(0.,2.,0.,2.)))
if __name__=='__main__':unittest.main()
