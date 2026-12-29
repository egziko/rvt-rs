import unittest
from room_polyhedron_oracle import reference_room_polyhedron_volume
from test_room_prism_oracle import model_and_room


def box(*, open_shell=False, wrong_winding=False, declared_closed=True, disconnected=False):
    f,e,u = model_and_room()
    points = [(0.,0.,0.),(1000.,0.,0.),(1000.,2000.,0.),(0.,2000.,0.),
              (0.,0.,3000.),(1000.,0.,3000.),(1000.,2000.,3000.),(0.,2000.,3000.)]
    rings = [(1,4,3,2),(5,6,7,8),(1,2,6,5),(2,3,7,6),(3,4,8,7),(4,1,5,8)]
    if wrong_winding:
        rings[1]=tuple(reversed(rings[1]))
    if open_shell:
        rings.pop()
    if disconnected:
        points += [(p[0]+5000.,p[1],p[2]) for p in points]
        rings += [tuple(i+8 for i in ring) for ring in rings]
    item = f.create_entity(
        "IfcPolygonalFaceSet", Coordinates=f.create_entity("IfcCartesianPointList3D", CoordList=points),
        Closed=declared_closed, Faces=[f.create_entity("IfcIndexedPolygonalFace",CoordIndex=ring) for ring in rings],
    )
    e.Representation.Representations[0].Items=[item]
    return f,e,u


class RoomPolyhedronOracleTest(unittest.TestCase):
    def test_closed_box(self):
        f,e,u=box()
        self.assertAlmostEqual(reference_room_polyhedron_volume(e,u),6.)

    def test_missing_face_rejected(self):
        f,e,u=box(open_shell=True)
        self.assertIsNone(reference_room_polyhedron_volume(e,u))

    def test_wrong_winding_rejected(self):
        f,e,u=box(wrong_winding=True)
        self.assertIsNone(reference_room_polyhedron_volume(e,u))

    def test_unclosed_declaration_rejected(self):
        f,e,u=box(declared_closed=False)
        self.assertIsNone(reference_room_polyhedron_volume(e,u))

    def test_disconnected_shells_rejected(self):
        f,e,u=box(disconnected=True)
        self.assertIsNone(reference_room_polyhedron_volume(e,u))

if __name__ == "__main__":
    unittest.main()
