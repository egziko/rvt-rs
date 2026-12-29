"""Synthetic controls for the independent stable sheet-layout validator."""
from copy import deepcopy
import unittest

from sheet_relationships import inspect_catalog


def fixture(orientation=0):
    crop = {"x_min": 1., "x_max": 5., "y_min": -3., "y_max": 1.,
            "z_min": -2., "z_max": 2.,
            "active": {"x_min": True, "x_max": True, "y_min": True,
                       "y_max": True, "z_min": False, "z_max": False}}
    centers = [[3.5, 3.5], [1.5, 2.5], [2.5, 5.5]]
    bounds = [[2.5, 2.5, 4.5, 4.5], [0.5, 1.5, 2.5, 3.5], [1.5, 4.5, 3.5, 6.5]]
    vp = {"id": 7, "sheet_id": 2, "view_id": 3, "orientation": orientation,
          "offset": [2., 4., 0.], "scale": 0.5, "crop": deepcopy(crop),
          "center": centers[orientation]}
    return {
        "schema_version": 1,
        "views": [{"id": 2, "kind": "sheet"}, {"id": 3, "kind": "plan", "viewer": {"crop": crop}}],
        "sheets": [{"id": 2, "viewport_ids": [7]}], "viewports": [vp],
        "sheet_layout": {
            "placed_membership_source": "Viewport.m_ownerDBViewId",
            "native_sheet_viewport_ids": {"2": [99]},
            "annotation_crop_by_view": {"3": {"active": True, "margins": {"left": 0.25, "right": 0.04, "top": 0.04, "bottom": 0.04}}},
            "crop_rectangles_by_viewport": {"7": {
                "center": centers[orientation], "bounds_xyxy": bounds[orientation],
                "orientation": orientation, "units": "ft_on_sheet",
                "method": "native_offset_plus_rotated_reciprocal_scale_xy_crop",
                "not_printed_viewport_extent": True,
            }},
            "layout_status_by_viewport": {"7": "projected_crop_not_printed_box"},
        },
    }


def withhold(data, reason):
    data["viewports"][0]["center"] = None
    data["sheet_layout"]["crop_rectangles_by_viewport"] = {}
    data["sheet_layout"]["layout_status_by_viewport"]["7"] = reason


class SheetLayoutTests(unittest.TestCase):
    def test_all_measured_rotations(self):
        for orientation in (0, 1, 2):
            result = inspect_catalog(fixture(orientation))
            self.assertTrue(result["valid"])
            self.assertEqual(result["summary"]["owner_linked_viewports"], 1)
            self.assertEqual(result["sheets"][0]["raw_internal_ids_without_decoded_record"], [99])

    def test_old_internal_list_is_not_placement(self):
        data = fixture()
        data["sheets"][0]["viewport_ids"] = [99]
        self.assertFalse(inspect_catalog(data)["valid"])

    def test_dangling_target(self):
        data = fixture()
        data["viewports"][0]["view_id"] = 900
        withhold(data, "target_view_not_resolved")
        self.assertTrue(inspect_catalog(data)["valid"])

    def test_crop_off_and_partial_xy(self):
        data = fixture()
        data["viewports"][0]["crop"] = None
        withhold(data, "missing_or_inactive_crop")
        self.assertTrue(inspect_catalog(data)["valid"])
        data = fixture()
        for crop in (data["viewports"][0]["crop"], data["views"][1]["viewer"]["crop"]):
            crop["active"]["x_min"] = False
        withhold(data, "inactive_or_unknown_xy_crop")
        self.assertTrue(inspect_catalog(data)["valid"])
        data["viewports"][0]["center"] = [2., 4.]
        self.assertFalse(inspect_catalog(data)["valid"])

    def test_unknown_orientation_and_invalid_transform(self):
        data = fixture()
        data["viewports"][0]["orientation"] = 3
        withhold(data, "unsupported_orientation")
        self.assertTrue(inspect_catalog(data)["valid"])
        data = fixture()
        data["viewports"][0]["scale"] = 0.
        withhold(data, "invalid_transform")
        self.assertTrue(inspect_catalog(data)["valid"])

    def test_wrong_crop_and_printed_claim(self):
        data = fixture()
        data["sheet_layout"]["crop_rectangles_by_viewport"]["7"]["not_printed_viewport_extent"] = False
        self.assertFalse(inspect_catalog(data)["valid"])
        data = fixture()
        data["sheet_layout"]["crop_rectangles_by_viewport"]["7"]["bounds_xyxy"][0] += 1.
        self.assertFalse(inspect_catalog(data)["valid"])

    def test_annotation_invalid(self):
        data = fixture()
        data["sheet_layout"]["annotation_crop_by_view"]["3"]["active"] = False
        self.assertFalse(inspect_catalog(data)["valid"])

    def test_duplicate_ids_refused(self):
        data = fixture()
        data["viewports"].append(deepcopy(data["viewports"][0]))
        with self.assertRaises(ValueError):
            inspect_catalog(data)

    def test_legacy_refused(self):
        data = fixture()
        del data["schema_version"]
        with self.assertRaises(ValueError):
            inspect_catalog(data)


if __name__ == "__main__":
    unittest.main()
