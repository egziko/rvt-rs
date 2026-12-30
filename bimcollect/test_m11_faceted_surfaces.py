"""Synthetic negative/positive controls for M11 faceted-surface witness tool."""
from pathlib import Path
import io
import sys
import unittest

import numpy as np

import audit_m11_faceted_surfaces as audit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "re"))
from mesh_bodies_vs_ifc import surface_distance, volume

audit.np = np
audit.surface_distance = surface_distance
audit.volume = volume


def cube():
    return {
        "vertices": [[0,0,0], [1,0,0], [1,1,0], [0,1,0],
                     [0,0,1], [1,0,1], [1,1,1], [0,1,1]],
        "triangles": [[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],
                      [1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]],
        "world_transform": [[-1,0,0,1],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
    }


class CapturedPath:
    """Exercise exclusive text write and binary reread without touching disk."""
    name = "native-faceted-leaf-1414271.obj"

    def __init__(self):
        self.value = None

    def open(self, mode, encoding=None):
        if mode == "x":
            if self.value is not None:
                raise FileExistsError(self.name)
            owner = self

            class Capture(io.StringIO):
                def __exit__(self, exc_type, exc_value, traceback):
                    owner.value = self.getvalue()
                    return super().__exit__(exc_type, exc_value, traceback)
            return Capture()
        if mode == "rb" and self.value is not None:
            return io.BytesIO(self.value.encode("utf-8"))
        raise ValueError(mode)


class CapturedDir:
    def __init__(self):
        self.path = CapturedPath()

    def __truediv__(self, name):
        if name != self.path.name:
            raise ValueError(name)
        return self.path


class MeshReviewTests(unittest.TestCase):
    def test_closed_cube(self):
        tri = audit.arr_triangles(cube(), False)
        c = audit.census_mesh(tri)
        self.assertTrue(c["closed_edge_incidence"])
        self.assertAlmostEqual(c["volume_cuft"], 1)
        self.assertEqual(c["bad_oriented_edges"], 0)
        self.assertEqual(c["area_sqft"], 6)

    def test_mirror_keeps_orientation(self):
        raw = cube()
        a, b = audit.arr_triangles(raw, False), audit.arr_triangles(raw, True)
        self.assertTrue(audit.census_mesh(b)["closed_edge_incidence"])
        self.assertAlmostEqual(audit.score(a,b)["worst_sample_mm"], 0, places=10)

    def test_open_shell_has_no_volume(self):
        tri = audit.arr_triangles(cube(), False)[:-1]
        c = audit.census_mesh(tri)
        self.assertFalse(c["closed_edge_incidence"])
        self.assertIsNone(c["volume_cuft"])
        self.assertGreater(c["bad_oriented_edges"],0)

    def test_duplicate_face_has_no_volume(self):
        tri = audit.arr_triangles(cube(), False)
        c = audit.census_mesh(np.concatenate([tri,tri[:1]]))
        self.assertEqual(c["duplicate_facets"],1)
        self.assertIsNone(c["volume_cuft"])

    def test_degenerate_face_has_no_volume(self):
        tri = audit.arr_triangles(cube(), False)
        tri[0,1] = tri[0,0]
        c = audit.census_mesh(tri)
        self.assertEqual(c["degenerate_facets"],1)
        self.assertIsNone(c["volume_cuft"])

    def test_translation_distance(self):
        a = audit.arr_triangles(cube(),False)
        r = audit.score(a,a+np.array([0.1,0,0]))
        self.assertAlmostEqual(r["worst_sample_mm"],30.48)
        self.assertAlmostEqual(r["reference_vertices_to_candidate_mm"],30.48)

    def test_reject_out_of_range_triangle(self):
        r = cube()
        r["triangles"][0][0] = 8
        with self.assertRaisesRegex(ValueError, "invalid mesh"):
            audit.arr_triangles(r,True)

    def test_reject_fractional_indices(self):
        r = cube()
        r["triangles"][0][0] = 0.5
        with self.assertRaisesRegex(ValueError, "noninteger facet indices"):
            audit.arr_triangles(r, True)

    def test_reject_nonfinite(self):
        r = cube()
        r["vertices"][0][0] = float("inf")
        with self.assertRaisesRegex(ValueError, "invalid mesh"):
            audit.arr_triangles(r,True)

    def test_reject_non_affine(self):
        r = cube()
        r["world_transform"][3][2] = 0.1
        with self.assertRaisesRegex(ValueError, "not affine"):
            audit.arr_triangles(r,True)

    def test_reject_singular(self):
        r=cube()
        r["world_transform"][2][2]=0
        with self.assertRaisesRegex(ValueError, "singular selected transform"):
            audit.arr_triangles(r,True)

    def test_optional_obj_writes_only_raw_leaf_with_mirror_winding(self):
        raw=cube()
        # One open authored surface; CLI additionally verifies pinned exact
        # topology, source identity and reference leaf before invoking utility.
        raw["triangles"]=raw["triangles"][:1]
        d=CapturedDir()
        s={"worst_sample_mm":1e-5,
           "candidate":{"closed_edge_incidence":False,"degenerate_facets":0,"duplicate_facets":0}}
        info=audit.preview_obj(d,1414271,{"source_owner":1414247},raw,s)
        lines=d.path.value.splitlines()
        vertices=[line for line in lines if line.startswith("v ")]
        faces=[line for line in lines if line.startswith("f ")]
        self.assertEqual(len(vertices),8)
        self.assertEqual(faces,["f 1 2 3"])  # reverse source [0,2,1] when mirrored
        self.assertEqual(vertices[0],"v 1 0 0")
        self.assertEqual(info["quantity_use"],"none")
        self.assertEqual(info["geometry_use"],"non_closed_visual_review_only")
        self.assertTrue(any("not whole body or closed solid" in line for line in lines))
        self.assertTrue(any(audit.PIN_RVT in line for line in lines))
        with self.assertRaises(FileExistsError):
            audit.preview_obj(d,1414271,{"source_owner":1414247},raw,s)

    def test_preview_refuses_unverified_surface(self):
        raw=cube()
        for state in [
            {"worst_sample_mm":0.001,"candidate":{"closed_edge_incidence":False,"degenerate_facets":0,"duplicate_facets":0}},
            {"worst_sample_mm":0,"candidate":{"closed_edge_incidence":True,"degenerate_facets":0,"duplicate_facets":0}},
            {"worst_sample_mm":0,"candidate":{"closed_edge_incidence":False,"degenerate_facets":1,"duplicate_facets":0}},
            {"worst_sample_mm":0,"candidate":{"closed_edge_incidence":False,"degenerate_facets":0,"duplicate_facets":1}},
        ]:
            with self.subTest(state=state):
                with self.assertRaisesRegex(ValueError,"native leaf has not passed"):
                    audit.preview_obj(CapturedDir(),1414271,{"source_owner":1414247},raw,state)
        # No output created on invalid proof.

    def test_probe_scope_must_have_exact_two_public_roots(self):
        class Stream:
            def open(self):
                return io.StringIO('{"kind":"release","layout":2024,"saved":2024}\n'
                                   '{"kind":"selection","root":7}\n')
        with self.assertRaisesRegex(ValueError,"unexpected probe root"):
            list(audit.read_probe(Stream()))


if __name__ == "__main__":
    unittest.main()
