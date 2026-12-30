"""Stdlib synthetic contracts for the RVT plan CLI; no real RVT required."""
from __future__ import annotations
import argparse
import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import rvt_plans as plans


def catalog():
    view = {
        "id": 2**63+1, "kind": "plan", "class": "DBViewPlan",
        "name": "../../../unsafe/<plan>", "is_template": False, "template_id": None,
        "scale": .01, "view_range": {"bottom": 0.0, "cut_plane": 4.0},
        "plane": {"origin": [0,0,0]},
        "viewer": {
            "frame": {"origin": [0,0,0]}, "reflected": False,
            "crop": {"x_min": -30.0, "x_max": 100.0, "y_min": -25.0, "y_max": 50.0,
                     "active": {k: True for k in plans.XY}},
        },
    }
    no_crop = copy.deepcopy(view)
    no_crop.update(id=3, name="Crop off")
    no_crop["viewer"]["crop"] = None
    section = copy.deepcopy(view)
    section.update({"id": 4, "kind": "section", "class": "DBViewSection"})
    template = copy.deepcopy(view)
    template.update(id=5, is_template=True)
    return {
        "schema_version": 1, "source_release": 2026, "layout_release": 2026,
        "views": [view, no_crop, section, template],
        "sheets": [{"id": 60, "name": "Sheet", "number": "A1", "viewport_ids": [8, 9]}],
        "viewports": [
            {"id": 8, "view_id": view["id"], "sheet_id": None}, # native list alone isn't placed
            {"id": 9, "view_id": view["id"], "sheet_id": 60, "offset": [1, 2, 0], "orientation": 1},
        ],
        "plan_generated_level_ids": {str(view["id"]): 9, "3": 9, "5": 9},
        "sheet_layout": {"crop_rectangles_by_viewport": {"9": {"not_printed_viewport_extent": True}},
                         "layout_status_by_viewport": {"9": "projected_crop_not_printed_box"}},
    }


VIEW_ID = 2**63 + 1


def svg(view_id=VIEW_ID, path="M0 0L1 1 ", other=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-30 -50 130 75" '
        f'data-preview-kind="{plans.PREVIEW_KIND}" data-schema-version="1" data-model-unit="ft" '
        f'data-view-id="{view_id}" data-level-id="9" data-level-elevation-ft="0" data-cut-offset-ft="4" '
        f'data-cut-elevation-ft="4" data-crop-x-min-ft="-30" data-crop-x-max-ft="100" '
        f'data-crop-y-min-ft="-25" data-crop-y-max-ft="50" data-visibility="not_evaluated" '
        f'data-annotations="not_rendered" data-sheet-layout="not_rendered" data-drawn-elements="1" '
        f'data-drawn-segments="1" data-skipped-unsupported-elements="0" data-unread-stream-count="0">'
        f'<desc>preview</desc><g data-element-id="123" data-geometry-source="native" data-ifc-type="IFCWALL">'
        f'<path d="{path}"/></g>{other}</svg>'
    )


class MetadataTests(unittest.TestCase):
    def test_plan_rows_native_owner(self):
        rows = plans.plan_rows(catalog())
        self.assertEqual(rows[VIEW_ID]["name"], "../../../unsafe/<plan>")
        self.assertEqual(rows[VIEW_ID]["status"], "not_attempted")
        self.assertEqual(rows[VIEW_ID]["associated_level_id"], 9)
        self.assertEqual([p["viewport_id"] for p in rows[VIEW_ID]["sheet_placements"]], [9])
        self.assertEqual(rows[3]["reason"], "crop_off_or_unavailable")
        self.assertEqual(rows[4]["reason"], "not_native_floor_plan")
        self.assertEqual(rows[5]["reason"], "template_or_template_status_unknown")
        self.assertEqual([r["view_id"] for r in plans.select_rows(rows, None, True)], [3, 5, VIEW_ID])

    def test_invalid_and_duplicate_id(self):
        for token in ("0", "-1", "+3", "1.2", "abc", str(2**64), "../2"):
            with self.subTest(token=token), self.assertRaises(argparse.ArgumentTypeError):
                plans.arg_id(token)
        self.assertEqual(plans.arg_id(str(2**64-1)), 2**64-1)
        data = catalog()
        data["views"].append(data["views"][0])
        with self.assertRaisesRegex(ValueError, "duplicate view"):
            plans.plan_rows(data)
        rows = plans.plan_rows(catalog())
        for ids in ([0], [VIEW_ID, VIEW_ID]):
            with self.assertRaises(ValueError):
                plans.select_rows(rows, ids, False)

    def test_other_unsupported_metadata(self):
        for fn in (
            lambda a: a["views"][0]["viewer"].update(reflected=True),
            lambda a: a["views"][0]["viewer"]["crop"]["active"].update(x_min=False),
            lambda a: a["views"][0]["viewer"]["crop"].update(x_min=100),
            lambda a: a["plan_generated_level_ids"].clear(),
            lambda a: a["views"][0]["view_range"].update(cut_plane=None),
        ):
            data = catalog()
            fn(data)
            self.assertEqual(plans.plan_rows(data)[VIEW_ID]["status"], "unsupported")


class SvgTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/"view.svg"
        self.addCleanup(self.temp.cleanup)
        self.row = plans.plan_rows(catalog())[VIEW_ID]

    def test_exact_metadata_crop_and_counts(self):
        self.path.write_text(svg())
        result = plans.validate_svg(self.path, self.row)
        self.assertEqual(result["drawn_segments"], 1)
        self.assertEqual(result["cut_elevation_ft"], 4)
        self.assertEqual(result["visibility"], "not_evaluated")

    def test_reject_wrong_id_and_generic(self):
        for content in (svg(view_id=88), "<svg/>", svg().replace('data-level-id="9"', 'data-level-id="8"'),
                        svg().replace('data-cut-elevation-ft="4"', 'data-cut-elevation-ft="5"')):
            self.path.write_text(content)
            with self.assertRaises(ValueError):
                plans.validate_svg(self.path, self.row)

    def test_reject_outside_crop_extra_tags_or_bad_geometry(self):
        for content in (svg(path="M0 0L900 50 "), svg(path="M0 0L0 0 "),
                        svg(path="M0 0Q1 1 2 2 "), svg(other="<script/>"),
                        svg(other='<rect href="https://example.com"/>'),
                        '<!DOCTYPE svg [<!ENTITY x "bad">]>'+svg(),
                        svg().replace('data-drawn-elements="1"', 'data-drawn-elements="2"')):
            self.path.write_text(content)
            with self.assertRaises(ValueError):
                plans.validate_svg(self.path, self.row)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base/"source.rvt"
        self.source.write_bytes(b"dummy")
        self.calls = []
        self.fail = False
        self.mutate = False

    def native(self, executable, *args, **kwargs):
        self.calls.append((executable, args))
        if executable == "rvt-views":
            return subprocess.CompletedProcess([], 0, json.dumps(catalog()), "")
        self.assertEqual(executable, "rvt-sheet")
        self.assertIn("--view-id", args)
        self.assertEqual(args[args.index("--view-id")+1], VIEW_ID)
        output = args[args.index("-o")+1]
        output.write_text(svg())
        if self.mutate:
            self.source.write_bytes(b"changed")
        return subprocess.CompletedProcess([], int(self.fail), "", "native strict geometry refusal" if self.fail else "")

    def invoke(self, *args):
        output = io.StringIO()
        with patch.object(plans, "binary", side_effect=lambda a,b: a), patch.object(
            plans, "run_native", side_effect=self.native), redirect_stdout(output), redirect_stderr(io.StringIO()):
            rc = plans.main([str(self.source), *map(str,args)])
        return rc, output.getvalue()

    def test_list_only_native_catalog(self):
        rc, text = self.invoke("--list")
        self.assertEqual(rc, 0)
        self.assertEqual([x[0] for x in self.calls], ["rvt-views"])
        self.assertEqual(json.loads(text)["status_counts"], {"unsupported": 2, "not_attempted": 1})

    def test_batch_manifest_no_name_path_and_partial_rc(self):
        target = self.base/"plans"
        rc, _ = self.invoke("--all", "-o", target)
        self.assertEqual(rc, 1)
        self.assertEqual(sorted(x.name for x in target.iterdir()), ["manifest.json", f"view-{VIEW_ID}.svg"])
        result = json.loads((target/"manifest.json").read_text())
        self.assertEqual(result["status_counts"], {"unsupported": 2, "exported_preview": 1})
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.invoke("--all", "-o", target)[0], 2)
        self.assertEqual(result, json.loads((target/"manifest.json").read_text()))

    def test_selected_and_bad_ids(self):
        target = self.base/"selected"
        self.assertEqual(self.invoke("--view-id", VIEW_ID, "-o", target)[0], 0)
        self.assertEqual(self.invoke("--view-id", 999, "-o", self.base/"wrong")[0], 2)
        self.assertFalse((self.base/"wrong").exists())
        self.assertEqual(self.invoke("--view-id", 4, "-o", self.base/"section")[0], 1)
        self.assertEqual(json.loads((self.base/"section"/"manifest.json").read_text())["plans"][0]["reason"],
                         "not_native_floor_plan")

    def test_refusal_never_publishes_svg(self):
        self.fail = True
        out = self.base/"refused"
        self.assertEqual(self.invoke("--view-id", VIEW_ID, "-o", out)[0], 1)
        self.assertEqual([x.name for x in out.iterdir()], ["manifest.json"])
        row = json.loads((out/"manifest.json").read_text())["plans"][0]
        self.assertEqual(row["status"], "refused")
        self.assertEqual(row["reason"], "native strict geometry refusal")

    def test_existing_symlink_and_changed_input(self):
        out = self.base/"link"
        dest = self.base/"absent"
        out.symlink_to(dest, target_is_directory=True)
        self.assertEqual(self.invoke("--all", "-o", out)[0], 2)
        self.assertFalse(dest.exists())
        self.mutate = True
        out = self.base/"changed"
        self.assertEqual(self.invoke("--view-id", VIEW_ID, "-o", out)[0], 2)
        self.assertEqual(list(out.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
