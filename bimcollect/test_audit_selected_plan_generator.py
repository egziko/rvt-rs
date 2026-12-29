import unittest
from audit_selected_plan_generator import matches_wall, segment_points


class GeneratorGeometryAuditTest(unittest.TestCase):
    def test_exact_horizontal_body(self):
        wall=((0.,0.),(40.,0.),12.)
        points=[(0,-1/3),(40,-1/3),(40,1/3),(0,1/3)]
        result=matches_wall(points,wall,2/3)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result["cross_section_width_ft"],2/3)
        self.assertIsNone(matches_wall([(x,y+1) for x,y in points],wall,2/3))
        self.assertIsNone(matches_wall([(x*.5,y) for x,y in points],wall,2/3))

    def test_native_perpendicular_and_trim(self):
        wall=((0.,0.),(0.,24.),12.)
        points=[(-1/3,.2),(1/3,.2),(1/3,24.2),(-1/3,24.2)]
        self.assertIsNotNone(matches_wall(points,wall,2/3))
        self.assertIsNone(matches_wall([(x*2,y) for x,y in points],wall,2/3))

    def test_svg_model_y_and_absolute_lines(self):
        self.assertEqual(segment_points("M1.0 -2.0L3.0 -4.0 "), ([[1.,2.],[3.,4.]],1))
        for d in ["M0 0L0 0", "M0 0Q1 1 2 2", "M0 0Lnan 1", "M0 0L1 2 Z"]:
            with self.subTest(d=d), self.assertRaises(ValueError):
                segment_points(d)
