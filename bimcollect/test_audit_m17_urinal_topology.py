"""Synthetic controls of M17 urinal source-only junction witness."""
import math
import unittest

import numpy as np

import audit_m17_urinal_topology as a


PLANE = {"face": 10, "surface_class": "Plane", "surface_fields": {
    "m_origin": [0, 0, 0], "m_xVec": [1, 0, 0], "m_yVec": [0, 1, 0]}}
CYL = {"face": 11, "surface_class": "CylSurf", "surface_fields": {
    "m_center": [0, 0, 0], "m_xVec": [1, 0, 0], "m_yVec": [0, 1, 0],
    "m_zVec": [0, 0, 1], "m_radius": 1}}
ANGLE = math.pi / 12
R = [math.cos(ANGLE), math.sin(ANGLE), 0]


def edge_rows():
    endpoints = [{"uv": [[1, 0], [0, 0]]}, {"uv": [[R[0], R[1]], [ANGLE, 0]]}]
    common = {"edge": 99, "adjacent_faces": [10, 11], "endpoints": endpoints, "interior": []}
    return [{**common, "face": 10, "side": 0, "surface_class": "Plane"},
            {**common, "face": 11, "side": 1, "surface_class": "CylSurf"}]


def one_tri(points, tri=(0, 1, 2)):
    return {"vertices": points, "triangles": [tri]}


class SourceJunctionTests(unittest.TestCase):
    def setUp(self):
        self.frame = a.cylinder_frame(PLANE, CYL)

    def test_raw_uv_reciprocal(self):
        e = a.raw_edge(edge_rows(), PLANE, CYL)
        self.assertTrue(e["angular"])
        self.assertLess(e["disagreement_ft"], 1e-14)

    def test_wrong_native_side(self):
        rows = edge_rows()
        rows[1]["side"] = 0
        with self.assertRaisesRegex(ValueError, "reciprocal"):
            a.raw_edge(rows, PLANE, CYL)

    def test_conflicting_sample(self):
        rows = edge_rows()
        rows[1]["endpoints"] = list(reversed(rows[1]["endpoints"]))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            a.raw_edge(rows, PLANE, CYL)

    def test_wrong_source_uv_geometry(self):
        rows = edge_rows()
        rows[0]["endpoints"][0]["uv"][0][0] = 2
        with self.assertRaisesRegex(ValueError, "sample mismatch"):
            a.raw_edge(rows, PLANE, CYL)

    def test_opposite_unique(self):
        p = one_tri([[1, 0, 0], R, [0, 0, 0]])
        c = one_tri([R, [1, 0, 0], [1, 0, 1]])
        self.assertEqual(len(a.opposite_shared(p, c)), 1)

    def test_reject_same_winding(self):
        p = one_tri([[1, 0, 0], R, [0, 0, 0]])
        c = one_tri([[1, 0, 0], R, [1, 0, 1]])
        with self.assertRaisesRegex(ValueError, "same-winding"):
            a.opposite_shared(p, c)

    def test_reject_assignment_outside_interval(self):
        e = a.raw_edge(edge_rows(), PLANE, CYL)
        self.assertIsNone(a.assignment([[1, 0, 0], [0, 1, 0]], e, self.frame))

    def test_reject_assignment_off_carrier(self):
        e = a.raw_edge(edge_rows(), PLANE, CYL)
        self.assertIsNone(a.assignment([[1, 0, 1], R], e, self.frame))

    def test_complete_coverage_gap_overlap(self):
        self.assertEqual(a.interval_error([[0.0, 0.4], [0.4, 1.0]], [0, 1]), 0)
        self.assertAlmostEqual(a.interval_error([[0, 0.3], [0.4, 1]], [0, 1]), 0.1)
        self.assertAlmostEqual(a.interval_error([[0, 0.5], [0.4, 1]], [0, 1]), 0.1)

    def test_tight_arc_bound(self):
        e = a.raw_edge(edge_rows(), PLANE, CYL)
        seg = [[1, 0, 0], R]
        t = a.assignment(seg, e, self.frame)
        self.assertIsNotNone(t)
        expected = (1 - math.cos(ANGLE / 2)) * 304.8
        measured = a.chord_bound(seg, seg, e, t, self.frame)
        self.assertGreaterEqual(measured + 1e-12, expected)
        self.assertAlmostEqual(measured, expected, places=9)

    def test_reject_endpoint_tamper(self):
        e = a.raw_edge(edge_rows(), PLANE, CYL)
        seg = [[1, 0, 0], R]
        with self.assertRaisesRegex(ValueError, "endpoint"):
            a.chord_bound(seg, [[1.01, 0, 0], R], e, [0, ANGLE], self.frame)

    def graph_fixture(self):
        k = (1, 2, 3)
        faces = {k + (10,): {"tag": 20, "surface_class": "Plane"},
                 k + (11,): {"tag": 21, "surface_class": "CylSurf"}}
        carriers = {k: {"kind": "carrier_proof", "tags": {"10": 20, "11": 21},
                        "complete_geometry_edge_list": True, "edge_classes": {"99": "CylSurf / Plane"},
                        "class_pairs": {"CylSurf / Plane": 1}, "edges": 1, "loops": 2}}
        rows = []
        for i, r in enumerate(edge_rows()):
            row = {**r, "kind": "face_edge", "root": 1, "owner": 2, "carrier": 3,
                   "tag": 20+i, "loop": 100+i, "next": 100+i}
            rows.append(row)
            rows.append({"kind": "loop", "root": 1, "owner": 2, "carrier": 3,
                         "face": row["face"], "loop": 100+i, "edges": [99]})
        return rows, carriers, faces

    def test_complete_reciprocal_raw_row_census(self):
        a.validate_carrier_rows(*self.graph_fixture())

    def test_reject_unproved_geometry_edge_list(self):
        rows, c, f = self.graph_fixture()
        c[(1,2,3)]["complete_geometry_edge_list"] = False
        with self.assertRaisesRegex(ValueError, "census"):
            a.validate_carrier_rows(rows,c,f)

    def test_reject_source_loop_successor(self):
        rows, c, f = self.graph_fixture()
        rows[0]["next"] = 999
        with self.assertRaisesRegex(ValueError, "successor"):
            a.validate_carrier_rows(rows,c,f)

    def test_reject_missing_native_edge_incidence(self):
        rows, c, f = self.graph_fixture()
        del rows[2:]
        with self.assertRaisesRegex(ValueError, "reciprocal"):
            a.validate_carrier_rows(rows,c,f)

    def test_rigid_mirrored_placement(self):
        local = {"root": 1, "owner": 2, "carrier": 3, "tag": 4,
                 "mesh": one_tri([[0, 0, 0], [1, 0, 0], [0, 1, 0]])}
        placed = {(1,2,3,4): one_tri([[2, 0, 0], [1, 0, 0], [2, 1, 0]], (0, 2, 1))}
        selected = {(1,2,3): {"world_transform": [[-1,0,0,2], [0,1,0,0],[0,0,1,0],[0,0,0,1]]}}
        self.assertEqual(a.placement([local], placed, selected)[1]["placed_triangles"], 1)
        placed[(1,2,3,4)]["triangles"] = [[0,1,2]]
        with self.assertRaisesRegex(ValueError, "sequence"):
            a.placement([local], placed, selected)


if __name__ == "__main__":
    unittest.main()
