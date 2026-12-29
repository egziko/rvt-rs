#!/usr/bin/env python3
"""Pure independent contract tests for the API audit's field conventions."""
import unittest
from audit_viewports_api import eid, finite_vector, indexed, native_catalog, project, rotate


class ViewportAuditContract(unittest.TestCase):
    def test_rotation_has_measured_sign(self):
        self.assertEqual(rotate([3, 5], 0), (3, 5))
        self.assertEqual(rotate([3, 5], 1), (5, -3))
        self.assertEqual(rotate([3, 5], 2), (-5, 3))
        with self.assertRaises(ValueError):
            rotate([3, 5], 3)

    def test_paper_offset_translation_after_turn(self):
        self.assertEqual(project([20, 30, 0], 1, [3, 5]), [25, 27])
        self.assertEqual(project([20, 30, 0], 2, [3, 5]), [15, 33])

    def test_native_ids_do_not_accept_numeric_coercion(self):
        for value in [True, 1.0, "1e7", "０", "12.0", "-5", 0, -1, 1 << 64]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    eid(value)
        self.assertEqual(eid("18446744073709551615"), (1 << 64) - 1)

    def test_duplicate_id_string_and_int_refuse(self):
        with self.assertRaises(ValueError):
            indexed([{"id":1}, {"id":"1"}])

    def test_nonfinite_and_boolean_vectors_refuse(self):
        for point in ([float("nan"),0], [False,0], [0,float("inf")], ["0",0], [0]):
            with self.subTest(point=point):
                with self.assertRaises(ValueError):
                    finite_vector(point,2)

    def test_catalog_wrapper_and_missing_arrays(self):
        c = {"views":[],"sheets":[],"viewports":[]}
        self.assertEqual(native_catalog({"catalog":c}),c)
        self.assertEqual(native_catalog(c), c)
        with self.assertRaises(ValueError):
            native_catalog({"views":[],"sheets":[]})

if __name__ == "__main__":
    unittest.main()
