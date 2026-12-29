import unittest
from room_voided_prism_oracle import reference_voided_room_prism_volume, subtract_holes
from test_room_prism_oracle import model_and_room

class VoidedRoomTests(unittest.TestCase):
    def test_polygon_hole(self):
        outer=((0.,0.),(4.,0.),(4.,3.),(0.,3.))
        hole=((1.,1.),(2.,1.),(2.,2.),(1.,2.))
        self.assertAlmostEqual(subtract_holes([outer,hole]),11.)
        self.assertAlmostEqual(subtract_holes([outer[::-1],hole[::-1]]),11.)
    def test_invalid_topology(self):
        outer=((0.,0.),(4.,0.),(4.,3.),(0.,3.))
        hole=((1.,1.),(2.,1.),(2.,2.),(1.,2.))
        for holes in (
            [((0.,1.),(2.,1.),(2.,2.),(0.,2.))], # hole touches outer
            [((3.,1.),(5.,1.),(5.,2.),(3.,2.))], # partially outside
            [hole,hole], # duplicate
            [hole,((1.1,1.1),(1.2,1.1),(1.2,1.2),(1.1,1.2))], # nested
            [hole,((1.5,1.5),(3.,1.5),(3.,2.5),(1.5,2.5))], # overlapping
            [((1.,1.),(2.,2.),(1.,2.),(2.,1.))], # self crossing
        ):
            self.assertIsNone(subtract_holes([outer,*holes]))
    def test_ifc_prism(self):
        f,e,u=model_and_room(polygon=[(0,0),(2000,0),(2000,3000),(0,3000),(0,0)],hole=True)
        self.assertAlmostEqual(reference_voided_room_prism_volume(e,u),5.999999)
    def test_refuse_nonvoided_nonrigid_multiple(self):
        poly=[(0,0),(2000,0),(2000,3000),(0,3000),(0,0)]
        for kw in (
            {"hole":False}, {"hole":True,"mapped":True,"mapped_scale":2.},
            {"hole":True,"direction":(1.,0.,1.)},{"hole":True,"multiple":True},
        ):
            f,e,u=model_and_room(polygon=poly,**kw)
            self.assertIsNone(reference_voided_room_prism_volume(e,u))
    def test_bad_unit(self):
        f,e,u=model_and_room(polygon=[(0,0),(2000,0),(2000,3000),(0,3000),(0,0)],hole=True)
        self.assertIsNone(reference_voided_room_prism_volume(e,{}))

if __name__=="__main__":
    unittest.main()
