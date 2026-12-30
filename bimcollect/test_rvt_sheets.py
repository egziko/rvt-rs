"""Synthetic contracts and independently derived native paper transforms."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import rvt_sheets as sheets
from test_sheet_relationships import fixture, withhold


def model(orientation=0):
    data = fixture(orientation)
    data.update(source_release=2020, layout_release=2020,
                source_units={"model_length": "ft", "sheet_length": "ft",
                              "drawing_scale": "reciprocal_denominator"},
                plan_generated_level_ids={"3": 11})
    data["sheets"][0].update(name="Sheet & <title>", number="../2", approved_by="native QA")
    data["views"][1].update(name="<script>plan</script>", **{"class":"DBViewPlan"},
                            is_template=False, plane={"origin": [0,0,0]},
                            view_range={"bottom":0,"cut_plane":4}, scale=0.5)
    data["views"][1]["viewer"].update(reflected=False, frame={"origin":[0,0,0]})
    data["viewports"][0].update(detail_number="D2", label_origin=[1,2,0],
                                label_length=2, title_visible=True,
                                extension_line=False, title_family=23)
    return data


def native_svg(path="M1 3L5 -1"):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="1 -1 4 4" '
        'data-preview-kind="native-plan-cut-geometry-preview" data-schema-version="1" data-model-unit="ft" '
        'data-view-id="3" data-level-id="11" data-level-elevation-ft="0" '
        'data-cut-offset-ft="4" data-cut-elevation-ft="4" data-crop-x-min-ft="1" '
        'data-crop-x-max-ft="5" data-crop-y-min-ft="-3" data-crop-y-max-ft="1" '
        'data-visibility="not_evaluated" data-annotations="not_rendered" data-sheet-layout="not_rendered" '
        'data-drawn-elements="1" data-drawn-segments="1" data-skipped-unsupported-elements="0" data-unread-stream-count="0">'
        '<desc>cut</desc><g data-element-id="18446744073709551615" data-ifc-type="IFCWALL" '
        'data-geometry-source="native"><title>safe &lt;script&gt;</title>'
        f'<path d="{path}"/></g></svg>'
    )


class MetadataTests(unittest.TestCase):
    def test_owner_title_annotation_exact_not_printed(self):
        data = model()
        rows, unresolved, plans, audit = sheets.sheet_rows(data)
        row = rows[0]
        self.assertEqual(row["native_owner_placed_viewport_ids"], [7])
        self.assertEqual(row["native_internal_viewport_ids"], [99])
        self.assertEqual(row["native_sheet_metadata"]["approved_by"], "native QA")
        self.assertIsNone(row["paper_boundary"])
        self.assertIsNone(row["printed_title_block"])
        vp = row["viewports"][0]
        self.assertEqual(vp["native_title_metadata"]["label_origin"], [1,2,0])
        self.assertEqual(vp["native_title_metadata"]["label_length"], 2)
        self.assertEqual(vp["native_title_metadata"]["title_family"], 23)
        self.assertIsNone(vp["printed_viewport_bounds"])
        self.assertEqual(vp["native_annotation_crop"]["margins"]["left"], .25)
        self.assertEqual(audit["owner_linked_viewports"], 1)
        self.assertEqual(unresolved, [])
        self.assertEqual(plans[3]["status"], "not_attempted")

    def test_reject_bad_native_crop_or_owners_or_units(self):
        for mutate in (
            lambda a: a["sheets"][0].update(viewport_ids=[99]),
            lambda a: a["sheet_layout"]["crop_rectangles_by_viewport"]["7"].update(bounds_xyxy=[0,0,1,1]),
            lambda a: a["source_units"].update(model_length="m"),
            lambda a: a["viewports"].append(deepcopy(a["viewports"][0])),
        ):
            data = model()
            mutate(data)
            with self.assertRaises(ValueError):
                sheets.sheet_rows(data)

    def test_uncropped_origin_marker_no_invented_box(self):
        data = model()
        data["viewports"][0]["crop"] = None
        data["views"][1]["viewer"]["crop"] = None
        withhold(data, "missing_or_inactive_crop")
        row = sheets.sheet_rows(data)[0][0]
        xml, info = sheets.svg_sheet(row, {}, 100,100)
        root = ET.fromstring(xml)
        self.assertEqual(info["cropped_viewport_outlines"], 0)
        self.assertEqual(info["metadata_only_origin_markers"], 1)
        self.assertEqual(root.get("data-paper-boundary"), "unknown")
        markers = root.findall(f".//{sheets.SVG}path")
        self.assertEqual(markers[0].get("data-kind"), "native-view-origin-marker-not-printed-box")
        self.assertIsNone(row["viewports"][0]["printed_viewport_bounds"])
        row["viewports"][0]["offset_sheet_ft"] = None
        self.assertIsNone(sheets.svg_sheet(row, {}, 100,100))

    def test_native_rotation_paper_independent_corners(self):
        # Offset 2,4; scale .5; native endpoints (1,-3),(5,1) -> paper coordinates.
        expected = [
            ((2.5,2.5),(4.5,4.5),"M2.5 -2.5L4.5 -4.5"),
            ((0.5,3.5),(2.5,1.5),"M0.5 -3.5L2.5 -1.5"),
            ((3.5,4.5),(1.5,6.5),"M3.5 -4.5L1.5 -6.5"),
        ]
        for orientation, (a,b,d) in enumerate(expected):
            vp = sheets.sheet_rows(model(orientation))[0][0]["viewports"][0]
            self.assertEqual(sheets.paper_point(1,-3,[2.,4.,0.],.5,orientation),a)
            self.assertEqual(sheets.paper_point(5,1,[2.,4.,0.],.5,orientation),b)
            self.assertEqual(sheets.transformed_path("M1 3L5 -1", vp),(d,1))
            with self.assertRaises(ValueError):
                sheets.transformed_path("M0 0L10 0", vp)
            with self.assertRaises(ValueError):
                sheets.transformed_path("M1 3L5 -1<script/>", vp)
        with self.assertRaises(ValueError):
            sheets.paper_point(1,2,[0,0,0],0.5,3)


class InventoryTests(unittest.TestCase):
    def test_record_stream_boundaries(self):
        rows = [{"id":1, "text":"é"*80000}, {"id":2}]
        self.assertEqual(list(sheets.json_records(io.StringIO(json.dumps(rows)))), rows)
        self.assertEqual(list(sheets.json_records(io.StringIO(" [ ] \n"))), [])
        for invalid in ['[{"id":2}', '[{"id":2},]', '[{"id":NaN}]', '[3]', '[]x']:
            with self.assertRaises(ValueError):
                list(sheets.json_records(io.StringIO(invalid)))

    def test_owner_inventory_exact_join_and_duplicate_refusal(self):
        data = sheets.sheet_rows(model())[0]
        records = [
            {"id": 17,"unique_id":"note", "class_name":"TextElem","owner_view_id":3},
            {"id": 18,"unique_id":"dimension","class_name":"Dimension","owner_view_id":2},
            {"id": 19,"unique_id":"other","class_name":"Dimension","owner_view_id":29},
        ]
        def fake_run(args, stdout, **kwargs):
            stdout.write(json.dumps(records).encode())
            return subprocess.CompletedProcess(args,0,stderr="partial read warning")
        with patch.object(sheets.subprocess,"run",side_effect=fake_run):
            result = sheets.owner_inventory("fake-elements",Path("a.rvt"),data,False,None)
            self.assertTrue(result["not_view_membership_or_printed_annotation"])
            self.assertEqual(result["owner_views"]["3"]["records"], [records[0]])
            self.assertEqual(result["owner_views"]["2"]["class_counts"], {"Dimension":1})
            self.assertEqual(result["native_reader_messages"], "partial read warning")
            records[2]["id"] = 17  # conflicting identity outside selected views
            with self.assertRaisesRegex(ValueError,"ambiguous"):
                sheets.owner_inventory("fake-elements",Path("a.rvt"),data,False,None)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/"input.rvt"
        self.source.write_bytes(b"test")

    def invoke(self, *args, data=None, fake_svg=None, mutate=False):
        data = model(1) if data is None else data
        def native(executable, source, *opts, **kwargs):
            if executable == "rvt-views":
                return subprocess.CompletedProcess([],0,stdout=json.dumps(data),stderr="")
            self.assertIn("--view-id",opts)
            draft = Path(opts[opts.index("-o")+1])
            draft.write_text(native_svg() if fake_svg is None else fake_svg)
            if mutate:
                self.source.write_bytes(b"changed")
            return subprocess.CompletedProcess([],0,stdout="",stderr="")
        with patch.object(sheets,"binary",side_effect=lambda name, _:name), patch("rvt_plans.run_native",side_effect=native):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as output:
                code = sheets.main([str(self.source),*map(str,args)])
        return code, output.getvalue()

    def test_actual_composition_safe_metadata_and_identity(self):
        out = self.root/"out"
        code,_ = self.invoke("--sheet-id",2,"-o",out)
        self.assertEqual(code,0)
        self.assertEqual({p.name for p in out.iterdir()},{"sheet-2.svg","manifest.json"})
        manifest = json.loads((out/"manifest.json").read_text())
        sheet = manifest["sheets"][0]
        self.assertEqual(sheet["preview"]["placed_plan_viewports"],1)
        self.assertEqual(sheet["preview"]["drawn_segments"],1)
        content = (out/"sheet-2.svg").read_bytes()
        self.assertEqual(hashlib.sha256(content).hexdigest(),sheet["preview"]["sha256"])
        root = ET.fromstring(content)
        self.assertFalse(root.findall(f".//{sheets.SVG}script"))
        elements = root.findall(f".//{sheets.SVG}g[@data-element-id]")
        self.assertEqual(elements[0].get("data-element-id"),str(2**64-1))
        self.assertEqual(elements[0].find(sheets.SVG+"path").get("d"),"M0.5 -3.5L2.5 -1.5")
        self.assertEqual(root.get("data-svg-y"),"negated_sheet_y")
        self.assertEqual(root.get("data-sheet-coordinate-unit"),"ft_on_sheet")

    def test_listing_and_no_overwrite(self):
        code,text = self.invoke("--list")
        self.assertEqual(code,0)
        self.assertEqual(json.loads(text)["sheets"][0]["preview_status"],"not_requested")
        out=self.root/"out";out.mkdir()
        (out/"existing").write_text("original")
        self.assertEqual(self.invoke("--all","-o",out)[0],2)
        self.assertEqual((out/"existing").read_text(),"original")
        self.assertEqual(self.invoke("--sheet-id",999,"-o",self.root/"absent")[0],2)
        self.assertEqual(self.invoke("--sheet-id",2,"--sheet-id",2,"-o",self.root/"duplicate")[0],2)

    def test_refused_native_output_never_rendered(self):
        out=self.root/"refused"
        code,_=self.invoke("--all","-o",out,fake_svg=native_svg().replace("<desc>","<script/><desc>"))
        self.assertEqual(code,1)
        row=json.loads((out/"manifest.json").read_text())["sheets"][0]
        self.assertEqual(row["viewports"][0]["plan_cut_status"],"refused")
        self.assertEqual(row["preview"]["placed_plan_viewports"],0)
        self.assertFalse(ET.parse(out/"sheet-2.svg").findall(f".//{sheets.SVG}g[@data-element-id]"))

    def test_changed_input_no_output(self):
        out=self.root/"changed"
        code,_=self.invoke("--all","-o",out,mutate=True)
        self.assertEqual(code,2)
        self.assertFalse(out.exists())

    def test_metadata_only(self):
        out=self.root/"layout-only"
        code,_=self.invoke("--all","--no-plan-geometry","-o",out)
        self.assertEqual(code,0)
        row=json.loads((out/"manifest.json").read_text())["sheets"][0]
        self.assertEqual(row["preview"]["cropped_viewport_outlines"],1)
        self.assertEqual(row["viewports"][0]["plan_cut_status"],"metadata_only_requested")


if __name__ == "__main__":
    unittest.main()
