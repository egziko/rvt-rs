#!/usr/bin/env python3
"""Independent audit of a versioned native view/sheet JSON report.

Reconstruct placed membership from viewport owners, then independently check
the measured rotation, offset and reciprocal-scale crop projection. The raw
sheet record's internal viewport list is not evidence of printed membership.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import sys
from pathlib import Path

MAX_ID = 2**64 - 1
XY = ("x_min", "x_max", "y_min", "y_max")


def _id(value):
    return type(value) is int and 0 < value <= MAX_ID


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _index(catalog, key):
    rows = catalog.get(key)
    if not isinstance(rows, list):
        raise ValueError(f"catalog.{key} must be an array")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not _id(row.get("id")):
            raise ValueError(f"catalog.{key} has a record without a positive u64 id")
        if row["id"] in result:
            raise ValueError(f"duplicate {key} id {row['id']}")
        result[row["id"]] = row
    return result


def _vector(value, length):
    return isinstance(value, list) and len(value) == length and all(_number(v) for v in value)


def _near_vector(a, b):
    return _vector(a, len(b)) and all(math.isclose(x, y, rel_tol=1e-12, abs_tol=1e-9) for x, y in zip(a, b))


def _active_rect(crop):
    if not isinstance(crop, dict):
        return "missing_or_inactive_crop", None
    active = crop.get("active")
    if not isinstance(active, dict) or any(active.get(k) is not True for k in XY):
        return "inactive_or_unknown_xy_crop", None
    if not all(_number(crop.get(k)) for k in XY):
        return "invalid_xy_crop", None
    left, right, bottom, top = (crop[k] for k in XY)
    if not (left < right and bottom < top):
        return "invalid_xy_crop", None
    return "ok", (left, right, bottom, top)


def _project(viewport, views, sheets):
    """Independent transform of four actual native crop corners."""
    owner, target = viewport.get("sheet_id"), viewport.get("view_id")
    if owner is None:
        return "internal_or_unplaced", None
    if not _id(owner) or owner not in sheets or views.get(owner, {}).get("kind") != "sheet":
        return "owner_sheet_not_resolved", None
    if not _id(target) or target not in views:
        return "target_view_not_resolved", None
    view = views[target]
    if view.get("kind") not in ("plan", "section") or view.get("is_template") is True:
        return "unsupported_target_view_kind_or_template", None
    crop = viewport.get("crop")
    if crop is None:
        return "missing_or_inactive_crop", None
    viewer = view.get("viewer")
    if not isinstance(viewer, dict) or viewer.get("crop") != crop:
        return "view_viewport_crop_not_corroborated", None
    status, rect = _active_rect(crop)
    if rect is None:
        return status, None
    orientation = viewport.get("orientation")
    if orientation is None:
        return "missing_orientation", None
    if type(orientation) is not int or orientation not in (0, 1, 2):
        return "unsupported_orientation", None
    offset, scale = viewport.get("offset"), viewport.get("scale")
    if not _vector(offset, 3) or not _number(scale) or scale <= 0:
        return "invalid_transform", None
    left, right, bottom, top = rect
    # Rotated point coordinates are evaluated before multiplication by the
    # reciprocal scale, an independent expression of the same native rule.
    def transform(x, y):
        x, y = ((x, y), (y, -x), (-y, x))[orientation]
        return [offset[0] + scale * x, offset[1] + scale * y]
    points = [transform(x, y) for x in (left, right) for y in (bottom, top)]
    center = transform((left + right) / 2, (bottom + top) / 2)
    if not all(_number(v) for p in points + [center] for v in p):
        return "invalid_transform", None
    bounds = [min(p[0] for p in points), min(p[1] for p in points),
              max(p[0] for p in points), max(p[1] for p in points)]
    if not (bounds[0] < bounds[2] and bounds[1] < bounds[3]):
        return "degenerate_projection", None
    return "projected_crop_not_printed_box", (center, bounds)


def inspect_catalog(catalog):
    """Audit stable schema-v1; raw legacy data is intentionally not accepted."""
    if not isinstance(catalog, dict) or type(catalog.get("schema_version")) is not int or catalog["schema_version"] != 1:
        raise ValueError("expected a native schema-v1 view catalog report")
    views = _index(catalog, "views")
    sheets = _index(catalog, "sheets")
    viewports = _index(catalog, "viewports")
    layout = catalog.get("sheet_layout")
    if not isinstance(layout, dict):
        raise ValueError("schema-v1 report is missing sheet_layout")
    maps = {}
    for key in ("native_sheet_viewport_ids", "annotation_crop_by_view",
                "crop_rectangles_by_viewport", "layout_status_by_viewport"):
        if not isinstance(layout.get(key), dict):
            raise ValueError(f"sheet_layout.{key} must be an object")
        maps[key] = layout[key]

    issues = []
    raw = maps["native_sheet_viewport_ids"]
    annotation = maps["annotation_crop_by_view"]
    projections = maps["crop_rectangles_by_viewport"]
    statuses = maps["layout_status_by_viewport"]
    owners = defaultdict(list)
    for vid, viewport in sorted(viewports.items()):
        owner = viewport.get("sheet_id")
        if _id(owner) and owner in sheets:
            owners[owner].append(vid)
    if layout.get("placed_membership_source") != "Viewport.m_ownerDBViewId":
        issues.append({"code": "wrong_placed_membership_source"})
    if set(raw) != {str(sid) for sid in sheets}:
        issues.append({"code": "raw_native_sheet_keys_disagree"})
    if set(statuses) != {str(vid) for vid in viewports}:
        issues.append({"code": "layout_status_keys_disagree"})
    sheet_rows = []
    for sid, sheet in sorted(sheets.items()):
        expected = owners[sid]
        if sheet.get("viewport_ids") != expected:
            issues.append({"code": "placed_membership_disagrees", "sheet_id": sid})
        raw_ids = raw.get(str(sid))
        if not isinstance(raw_ids, list) or any(not _id(v) for v in raw_ids):
            issues.append({"code": "raw_native_sheet_ids_invalid", "sheet_id": sid})
            raw_ids = []
        sheet_rows.append({
            "sheet_id": sid,
            "owner_derived_viewport_ids": expected,
            "raw_native_viewport_ids": raw_ids,
            "raw_internal_ids_without_decoded_record": [v for v in raw_ids if v not in viewports],
        })

    expected_projections = set()
    rows = []
    counts = Counter()
    for vid, viewport in sorted(viewports.items()):
        key = str(vid)
        status, result = _project(viewport, views, sheets)
        counts[status] += 1
        if statuses.get(key) != status:
            issues.append({"code": "layout_status_disagrees", "viewport_id": vid,
                           "expected": status, "observed": statuses.get(key)})
        reported = projections.get(key)
        if result is None:
            if viewport.get("center") is not None or key in projections:
                issues.append({"code": "unsupported_projection_emitted", "viewport_id": vid})
        else:
            center, bounds = result
            expected_projections.add(key)
            if (not isinstance(reported, dict)
                or not _near_vector(reported.get("center"), center)
                or not _near_vector(reported.get("bounds_xyxy"), bounds)
                or not _near_vector(viewport.get("center"), center)
                or reported.get("orientation") != viewport.get("orientation")
                or reported.get("units") != "ft_on_sheet"
                or reported.get("not_printed_viewport_extent") is not True
                or reported.get("method") != "native_offset_plus_rotated_reciprocal_scale_xy_crop"):
                issues.append({"code": "crop_projection_disagrees", "viewport_id": vid})
        rows.append({"viewport_id": vid, "owner_sheet_id": viewport.get("sheet_id"),
                     "target_view_id": viewport.get("view_id"), "layout_status": status})
    if set(projections) != expected_projections:
        issues.append({"code": "crop_projection_keys_disagree"})

    expected_annotation = {str(i) for i, view in views.items() if isinstance(view.get("viewer"), dict)}
    if set(annotation) != expected_annotation:
        issues.append({"code": "annotation_state_keys_disagree"})
    annotation_active = 0
    annotation_margins = 0
    for key, state in annotation.items():
        if not isinstance(state, dict) or (state.get("active") is not None and type(state.get("active")) is not bool):
            issues.append({"code": "annotation_state_invalid", "view_id": key})
            continue
        active, margins = state.get("active"), state.get("margins")
        annotation_active += active is True
        annotation_margins += margins is not None
        if margins is not None and (
            active is not True or not isinstance(margins, dict)
            or any(not _number(margins.get(k)) or margins[k] < 0 for k in ("left", "right", "top", "bottom"))
        ):
            issues.append({"code": "annotation_margins_invalid", "view_id": key})
    return {
        "schema_version": 1,
        "audit": "independent_native_sheet_owner_and_xy_crop_projection",
        "valid": not issues,
        "summary": {
            "views": len(views), "sheets": len(sheets), "viewports": len(viewports),
            "owner_linked_viewports": sum(map(len, owners.values())),
            "sheets_with_owner_linked_viewports": sum(bool(ids) for ids in owners.values()),
            "layout_status": dict(sorted(counts.items())),
            "annotation_crop_active": annotation_active,
            "annotation_crop_margins_available": annotation_margins,
            "issues": len(issues),
        },
        "issues": issues,
        "sheets": sheet_rows,
        "viewports": rows,
        "limitation": "No printed viewport extent, annotation geometry or actual view element visibility is inferred.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="schema-v1 native view catalog JSON")
    args = parser.parse_args()
    try:
        with args.catalog.open(encoding="utf-8") as file:
            report = inspect_catalog(json.load(file))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, OverflowError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0 if report["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
