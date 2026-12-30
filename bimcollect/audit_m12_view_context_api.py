#!/usr/bin/env python3
"""Independent #1117 Revit API check of raw context identity and measured flags.

No override, hidden-element, detail or filter semantics are inferred from the
fixture. The source generator did not capture those API values.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import math
from pathlib import Path

from rvt_view_context import (scan_census, owner_record_valid, optional_id, strict_json,
                              require, VIEWER_CLASSES)

PIN_RVT = "9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a"
PIN_TRUTH = "5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def audit(fixture, census):
    rvt, truth_file = fixture / "model.rvt", fixture / "api-truth.json"
    require(digest(rvt) == PIN_RVT and digest(truth_file) == PIN_TRUTH,
            "independent #1117 API fixture pins disagree")
    truth = strict_json(truth_file.read_bytes())
    views = truth["viewports"]
    ids = {r["view_id"] for r in views}
    require(len(views) == 14 and len(ids) == 14, "independent API view population changed")
    source = {"source_sha256": PIN_RVT, "source_bytes": rvt.stat().st_size,
              "source_release": 2020, "layout_release": 2020}
    records, _, summary = scan_census(census, ids, source)
    rows = []
    positive = negative = bit0_disagreements = 0
    for q in views:
        vid = q["view_id"]
        r = records.get(vid)
        expected = {"ViewPlan": "DBViewPlan", "ViewSection": "DBViewSection"}[q["ViewType"]]
        require(r is not None and owner_record_valid(r, expected), f"API view {vid}: missing exact native owner")
        f = r["root_setting_fields"]
        require(f.get("m_viewName") == q["ViewName"] and
                math.isclose(f.get("m_scale"), 1/q["Scale"], rel_tol=1e-10, abs_tol=1e-10),
                f"API view {vid}: native name/scale disagrees")
        viewer_id = optional_id(f.get("m_viewerId"))
        v = records.get(viewer_id)
        require(v is not None and owner_record_valid(v) and v["class"] in VIEWER_CLASSES,
                f"API view {vid}: named native Viewer record unavailable")
        fields = v["root_setting_fields"]
        flags = fields.get("m_viewerFlags")
        require(type(flags) is int and flags in (5,7) and bool(flags & 2) is q["CropBoxActive"],
                f"API view {vid}: measured 2020 crop-active mask2 disagrees")
        active = fields.get("m_boundedSpace",{}).get("m_boundActive")
        require(isinstance(active,list) and len(active)==3 and all(isinstance(axis,list) and len(axis)==2 and all(type(b) is bool for b in axis) for axis in active) and all(b is q["CropBoxActive"] for axis in active[:2] for b in axis),
                f"API view {vid}: native XY active bounds disagree")
        positive += int(q["CropBoxActive"] is True)
        negative += int(q["CropBoxActive"] is False)
        bit0_disagreements += int(bool(flags & 1) is not q["CropBoxActive"])
        require(q["CropBoxVisible"] is True, "fixture unexpectedly contains a crop visibility negative")

        annotation = fields.get("m_bAnnotationCropActive")
        require(type(annotation) is bool and annotation == bool(q["AnnotationCropActive"]),
                f"API view {vid}: native annotation crop flag disagrees")
        rows.append({"view_id": vid, "viewer_id": viewer_id, "name_class_scale_match": True,
                     "native_crop_active_mask2_matches_api": True, "native_xy_bounds_activity_matches_api":True, "raw_viewer_flags": flags,
                     "native_annotation_crop_active_matches_api": True})
    require((positive, negative, bit0_disagreements) == (11,3,3), "measured positive/negative crop-active cohort changed")
    return {"fixture_rvt_sha256": PIN_RVT, "api_truth_sha256": PIN_TRUTH,
            "paired_views": len(rows), "raw_view_name_class_scale_match": len(rows),
            "named_viewer_crop_active_mask2_match": len(rows), "native_xy_bounds_activity_match": len(rows), "crop_active_positive": positive,
            "crop_active_negative": negative, "mask1_crop_activity_disagreements": bit0_disagreements,
            "crop_box_visible_negative_control": "none; cannot infer mask1 visibility",
            "annotation_crop_active_match": len(rows),
            "override_filter_detail_membership_api_oracle": "unavailable",
            "rows": rows, "native_census_complete_graph_records": summary["complete_graph_records"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture_dir", type=Path)
    p.add_argument("census", type=Path)
    args = p.parse_args()
    try:
        print(json.dumps(audit(args.fixture_dir, args.census), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f"audit refused: {exc}\n")
if __name__ == "__main__":
    main()
