#!/usr/bin/env python3
"""Strict independent comparison with the Apache-2.0 Revit 2020 viewport fixture.

Uses Revit API observations, not RVT-RS's historical JSON output. The native
catalog's `center` is the crop centre in sheet feet; it is NOT GetBoxCenter
with asymmetrical annotations. Derive the actual API box centre independently
by projecting the *API's* Outline midpoint with stored offset and rotation.

Usage: python3 bimcollect/audit_viewports_api.py FIXTURE_DIR CATALOG.json
The fixture is upstream research/1117-viewports at 1778255e, #2502.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

PINS = {
    "model.rvt": (413696, "9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a"),
    "api-truth.json": (22932, "5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f"),
}
TOL = 1e-9


def pin_fixture(folder: Path) -> dict:
    for name, (length, digest) in PINS.items():
        raw = (folder / name).read_bytes()
        if len(raw) != length or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"Fixture pin failed: {name}")
    return json.loads((folder / "api-truth.json").read_text())


def native_catalog(report: dict) -> dict:
    # Stable sidecar wrappers may put the unchanged native catalog under a
    # named object. No guesses about arbitrary deep lookups or display IDs.
    if all(isinstance(report.get(k), list) for k in ("views", "sheets", "viewports")):
        return report
    for k in ("catalog", "native_catalog"):
        if isinstance(report.get(k), dict):
            return native_catalog(report[k])
    raise ValueError("No native views/sheets/viewports catalog")


def eid(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("Invalid native element id")
    if isinstance(value, str) and (not value.isascii() or not value.isdigit()):
        raise ValueError("Invalid decimal element id")
    ident = int(value)
    if not 0 < ident < (1 << 64):
        raise ValueError("Native element id outside u64")
    return ident


def indexed(records: list[dict]) -> dict[int, dict]:
    result = {}
    for record in records:
        key = eid(record["id"])
        if key in result:
            raise ValueError(f"Duplicate native element id: {key}")
        result[key] = record
    return result


def finite_vector(values, n):
    if not isinstance(values, (tuple, list)) or len(values) != n:
        raise ValueError(f"Expected a numeric vector of length {n}")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and math.isfinite(v) for v in values):
        raise ValueError("Invalid numeric vector")
    return list(map(float, values))


def number(value):
    return finite_vector([value], 1)[0]


def near(a, b, tol=TOL):
    return len(a) == len(b) and all(abs(x-y) <= tol for x, y in zip(a, b))


def rotate(p, orientation):
    x, y = p
    if type(orientation) is not int:
        raise ValueError("Viewport rotation must be an integer code")
    if orientation == 0:
        return x, y
    if orientation == 1:  # clockwise
        return y, -x
    if orientation == 2:  # counterclockwise
        return -y, x
    raise ValueError(f"Unmeasured native rotation {orientation}")


def project(paper_offset, orientation, paper_point):
    """Project an already-scaled API Outline point in paper feet."""
    q = rotate(paper_point, orientation)
    return [paper_offset[i] + q[i] for i in (0, 1)]


def audit_catalog(report: dict, truth: dict) -> dict:
    c = native_catalog(report)
    layout = report.get("sheet_layout") or c.get("sheet_layout") or {}
    annotations = layout.get("annotation_crop_by_view", {})
    rectangles = layout.get("crop_rectangles_by_viewport", {})
    views, sheets, viewports = (indexed(c[k]) for k in ("views", "sheets", "viewports"))
    truth_sheet = truth["sheet"]
    sheet_id = eid(truth_sheet["id"])
    expected = set(map(eid, truth_sheet["api_GetAllViewports"]))
    api_rows = indexed(truth["viewports"])
    if len(expected) != 14 or set(api_rows) != expected:
        raise ValueError("Unexpected API witness set")
    failures, rows_out = [], []
    passed = Counter()
    max_error = Counter()

    def check(ok, label, field, error=None):
        if ok:
            passed[field] += 1
        else:
            failures.append({"case": label, "field": field})
        if error is not None:
            max_error[field] = max(max_error[field], error)

    def compare(actual, expected_values, label, field):
        try:
            a, b = finite_vector(actual, len(expected_values)), finite_vector(expected_values, len(expected_values))
            error = max(abs(x-y) for x, y in zip(a, b))
            check(error <= TOL, label, field, error)
        except (TypeError, ValueError):
            check(False, label, field)

    check(len(views) == 19 and len(sheets) == 1 and len(viewports) == 35,
          "catalog", "native_record_counts")
    sheet = sheets.get(sheet_id, {})
    check(sheet.get("name") == truth_sheet["name"] and sheet.get("number") == truth_sheet["sheet_number"],
          "sheet", "name_number")
    try:
        member_ids = list(map(eid, sheet["viewport_ids"]))
        placed_ids = {key for key, val in viewports.items()
                      if val.get("sheet_id") is not None and eid(val["sheet_id"]) == sheet_id}
        check(len(member_ids) == len(set(member_ids)) == 14 and set(member_ids) == expected == placed_ids,
              "sheet", "sheet_membership")
    except (ValueError, KeyError):
        check(False, "sheet", "sheet_membership")
    if layout:
        check(layout.get("native_sheet_viewport_ids", {}).get(str(sheet_id)) == [2707],
              "sheet", "raw_internal_viewport_list_preserved")
        check(set(rectangles) == {str(vid) for vid, api in api_rows.items() if api["CropBoxActive"]},
              "sheet", "only_measured_active_crop_rectangles")
        check({str(eid(api["view_id"])) for api in api_rows.values()} <= set(annotations),
              "catalog", "annotation_state_exists_for_every_measured_view")
    if layout:
        levels = report.get("plan_generated_level_ids") or c.get("plan_generated_level_ids") or {}
        try:
            placed_plan_ids = [str(eid(row["view_id"])) for row in api_rows.values() if row["ViewType"]=="ViewPlan"]
            check(len(placed_plan_ids) == 11 and len({eid(levels[key]) for key in placed_plan_ids}) == 1,
                  "catalog", "generator_same_native_level_for_11_placed_plans")
        except (ValueError, KeyError, TypeError):
            check(False, "catalog", "generator_same_native_level_for_11_placed_plans")
    outcomes = Counter()
    for vid, api in api_rows.items():
        label = api["label"]
        case = {"id": vid, "label": label}
        vp = viewports.get(vid, {})
        view = views.get(eid(api["view_id"]), {})
        try:
            check(eid(vp["sheet_id"]) == sheet_id and eid(vp["view_id"]) == eid(api["view_id"]),
                  label, "identity")
        except (ValueError, KeyError):
            check(False, label, "identity")
        check(view.get("name") == api["ViewName"], label, "view_name")
        # Revit API's ViewSection class also includes the elevation records in
        # this fixture. The native kind is not a stronger elevation claim.
        check(view.get("kind") == {"ViewPlan": "plan", "ViewSection": "section"}[api["ViewType"]],
              label, "view_kind")
        check(vp.get("orientation") == api["RotationCode"], label, "rotation")
        compare([vp.get("scale"), view.get("scale")],
                [1.0 / api["Scale"], 1.0 / api["Scale"]], label, "scale")
        check(vp.get("title_visible") is api["ViewportTitleVisible"], label, "title_visibility")
        viewer = view.get("viewer") or {}
        plane = view.get("plane") or {}
        frame = viewer.get("frame") or {}
        for key, api_key in (("origin","ViewOrigin"),("right","RightDirection"),
                            ("up","UpDirection"),("look","ViewDirection")):
            compare(plane.get(key), api[api_key], label, f"plane_{key}")
        transform = api["CropBox"]["Transform"]
        for key, api_key in (("origin","Origin"),("right","BasisX"),("up","BasisY")):
            compare(frame.get(key), transform[api_key], label, f"frame_{key}")
        compare(frame.get("look"), [-v for v in transform["BasisZ"]], label, "frame_look_reversed_api_z")
        cropped = bool(api["CropBoxActive"])
        check((viewer.get("crop") is not None) == cropped and (vp.get("crop") is not None) == cropped,
              label, "crop_active")
        if cropped:
            low, high = api["CropBox"]["Min"], api["CropBox"]["Max"]
            native = [low[0], high[0], low[1], high[1], -high[2], -low[2]]
            for crop in (viewer.get("crop"), vp.get("crop")):
                crop = crop or {}
                compare([crop.get(k) for k in ("x_min","x_max","y_min","y_max","z_min","z_max")],
                        native, label, "crop_bounds_view_frame")
                flags = crop.get("active") or {}
                check(all(flags.get(k) is True for k in ("x_min","x_max","y_min","y_max")),
                      label, "crop_xy_active")
        annotation_on = api["AnnotationCropActive"] == 1
        ann_info = annotations.get(str(eid(api["view_id"])))
        if ann_info is not None:
            check(ann_info.get("active") is annotation_on, label, "annotation_crop_active")
            ann = ann_info.get("margins")
            check((ann is not None) == annotation_on, label, "annotation_crop_margins_availability")
        else:
            ann = viewer.get("annotation_crop")
            check((ann is not None) == annotation_on, label, "annotation_crop_active")
        if annotation_on:
            margin = api["AnnotationCropOffsets"]
            compare([(ann or {}).get(k) for k in ("left","right","top","bottom")],
                    [margin[k] for k in ("Left","Right","Top","Bottom")], label, "annotation_crop_margins")
        try:
            scale = number(vp.get("scale"))
            orientation = vp.get("orientation")
            offset = finite_vector(vp.get("offset"), 3)
            paper_mid = [(lo+hi)/2 for lo,hi in zip(api["Outline"]["Min"],api["Outline"]["Max"])]
            measured_api = finite_vector(api["GetBoxCenter_xy_ft"], 2)
            position = project(offset, orientation, paper_mid)
            compare(position, measured_api, label, "api_outline_midpoint_on_sheet")
            # The independent API GetBoxOutline centre must agree with captured GetBoxCenter.
            api_box_middle = [(a+b)/2 for a,b in zip(api["GetBoxOutline"]["MinimumPoint"],api["GetBoxOutline"]["MaximumPoint"])]
            compare(api_box_middle[:2], measured_api, label, "api_box_midpoint_consistency")
            if cropped:
                model_mid = [(a+b)/2 for a,b in zip(api["CropBox"]["Min"][:2],api["CropBox"]["Max"][:2])]
                expected_crop = project(offset, orientation, [s*scale for s in model_mid])
                actual = vp.get("center")
                compare(actual, expected_crop, label, "native_crop_center")
                if layout:
                    rect = rectangles.get(str(vid), {})
                    points = [
                        project(offset, orientation, [x*scale,y*scale])
                        for x in (api["CropBox"]["Min"][0],api["CropBox"]["Max"][0])
                        for y in (api["CropBox"]["Min"][1],api["CropBox"]["Max"][1])
                    ]
                    bounds = [min(p[0] for p in points),min(p[1] for p in points),
                              max(p[0] for p in points),max(p[1] for p in points)]
                    compare(rect.get("bounds_xyxy"), bounds, label, "native_sheet_crop_rectangle")
                    compare(rect.get("center"), expected_crop, label, "native_sheet_crop_rectangle_center")
                    check(rect.get("orientation") == orientation and rect.get("units") == "ft_on_sheet"
                          and rect.get("not_printed_viewport_extent") is True,
                          label, "native_sheet_crop_rectangle_semantics")
                if actual is None:
                    outcomes["missing_when_crop_active"] += 1
                elif near(finite_vector(actual, 2), measured_api):
                    outcomes["crop_equals_api_box"] += 1
                else:
                    outcomes["crop_differs_api_box"] += 1
                    case["crop_to_api_center_delta_ft"] = [a-b for a,b in zip(actual, measured_api)]
            else:
                check(vp.get("center") is None, label, "no_inferred_uncropped_center")
                if layout:
                    check(str(vid) not in rectangles, label, "uncropped_rectangle_refused")
                outcomes["uncropped"] += 1
        except (TypeError, ValueError, KeyError):
            check(False, label, "sheet_point_projection")
        rows_out.append(case)
    check(outcomes == {"crop_equals_api_box":6, "crop_differs_api_box":5, "uncropped":3},
          "catalog", "known_crop_vs_api_extent")
    return {
        "schema":"bimcollect-rvt-viewport-api-audit/1",
        "all_passed":not failures,
        "measured_api_viewports":len(api_rows),
        "native_views":len(views),
        "native_sheets":len(sheets),
        "native_viewport_records":len(viewports),
        "check_pass_counts":dict(sorted(passed.items())),
        "maximum_abs_residual_by_field":dict(sorted(max_error.items())),
        "crop_center_outcomes":dict(sorted(outcomes.items())),
        "cases":rows_out,
        "failures":failures,
        "evidence_boundary":"API fixture is one public original synthetic Revit 2020 model; exact crop-only centre not full GetBoxCenter; API Outline is an independent witness, not native-reader field.",
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture_dir", type=Path)
    p.add_argument("catalog_json", type=Path)
    a=p.parse_args()
    try:
        result=audit_catalog(json.loads(a.catalog_json.read_text()), pin_fixture(a.fixture_dir))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result={"all_passed":False,"fatal":str(exc)}
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
