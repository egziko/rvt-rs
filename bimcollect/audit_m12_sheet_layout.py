#!/usr/bin/env python3
"""Independently verify M12 paper-foot placement against pinned #1117 API truth."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

PIN = {
    "model.rvt": "9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a",
    "api-truth.json": "5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f",
    "App.cs": "277639dbbc35fd387bbb9545c075c83cccf15fc19643f4e7b8b63bebc7cd3fcf",
}
SVG = "{http://www.w3.org/2000/svg}"
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
SEGMENT = re.compile(rf"M({NUMBER})\s+({NUMBER})L({NUMBER})\s+({NUMBER})(?:\s+|$)")
TOL = 1e-9  # paper ft


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def rotate(rotation, p):
    # Independent API enum (not native numerical transform code).
    if rotation == "None":
        return p
    if rotation == "Clockwise":
        return p[1], -p[0]
    if rotation == "Counterclockwise":
        return -p[1], p[0]
    raise ValueError(f"unsupported API rotation: {rotation}")


def path_segments(d):
    at = 0
    result = []
    while at < len(d):
        match = SEGMENT.match(d, at)
        require(match is not None, "unexpected line syntax")
        values = list(map(float, match.groups()))
        require(all(math.isfinite(v) for v in values), "non-finite segment")
        result.append(values)
        at = match.end()
    require(result, "empty line path")
    return result


def read_svg(path):
    raw = path.read_bytes()
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(), "unexpected XML declaration")
    root = ET.fromstring(raw)
    require(root.tag == SVG+"svg", "not an SVG")
    return root


def audit(fixture, output, native_plans):
    for name, pin in PIN.items():
        require(digest(fixture/name) == pin, f"wrong independent fixture: {name}")
    api = json.loads((fixture/"api-truth.json").read_text())
    manifest = json.loads((output/"manifest.json").read_text())
    truth_sheet = api["sheet"]
    require(manifest["source_sha256"] == PIN["model.rvt"], "manifest source mismatch")
    require(len(manifest["sheets"]) == 1, "expected one sheet")
    s = manifest["sheets"][0]
    require(s["sheet_id"] == truth_sheet["id"] and s["sheet_name"] == truth_sheet["name"]
            and s["sheet_number"] == truth_sheet["sheet_number"], "sheet identity mismatch")
    require(s["paper_boundary"] is None and s["printed_title_block"] is None
            and truth_sheet["title_block_none"] is True, "unknown print boundary was invented")
    by_vp = {v["viewport_id"]:v for v in s["viewports"]}
    require(len(by_vp) == len(s["viewports"]) == 14 and set(by_vp) == set(truth_sheet["api_GetAllViewports"]),
            "wrong owner-derived sheet membership")
    require(s["native_internal_viewport_ids"] == [2707], "native internal list was not preserved")
    svg_path = output / f"sheet-{truth_sheet['id']}.svg"
    require(digest(svg_path) == s["preview"]["sha256"], "sheet SVG hash mismatch")
    root = read_svg(svg_path)
    require(root.get("data-sheet-coordinate-unit") == "ft_on_sheet"
            and root.get("data-svg-y") == "negated_sheet_y"
            and root.get("data-paper-boundary") == "unknown"
            and root.get("data-annotations") == "not_rendered", "SVG uncertainty/coordinate contract mismatch")
    groups = {int(g.attrib["data-viewport-id"]):g for g in root.findall(SVG+"g")}
    require(set(groups) == set(by_vp) and len(groups) == len(root.findall(SVG+"g")), "wrong SVG viewport identities")
    counts = Counter()
    worst = 0.
    def compare(a,b,label):
        nonlocal worst
        require(len(a) == len(b), f"incorrect vector length: {label}")
        err = max(abs(x-y) for x,y in zip(a,b))
        require(err <= TOL, f"{label}: maximum paper error {err}")
        worst = max(worst,err)
        counts[label.split(":")[0]] += 1

    owners = manifest["owner_inventory"]["owner_views"]
    require(manifest["owner_inventory"]["not_view_membership_or_printed_annotation"] is True,
            "owner inventory claims visible membership")
    require(owners[str(s["sheet_id"])]["class_counts"].get("TextNote") == 8,
            "generator's eight sheet TextNotes not present in owner inventory")
    seen_owner = set()
    for owner, row in owners.items():
        for record in row["records"]:
            require(str(record["owner_view_id"]) == owner and record["id"] not in seen_owner,
                    "duplicate or mismatched owner inventory record")
            seen_owner.add(record["id"])

    for a in api["viewports"]:
        vid = a["id"]; v = by_vp[vid]; g = groups[vid]
        require(v["sheet_id"] == truth_sheet["id"] and v["view_id"] == a["view_id"]
                and v["view_name"] == a["ViewName"] and v["orientation"] == a["RotationCode"]
                and int(g.attrib["data-view-id"]) == a["view_id"], f"viewport identity mismatch: {vid}")
        compare([v["scale_reciprocal"],v["view_scale_reciprocal"]], [1/a["Scale"]]*2, f"scale:{vid}")
        require(v["native_title_metadata"]["title_visible"] is a["ViewportTitleVisible"],
                "title metadata mismatch")
        ann = v["native_annotation_crop"]
        active = a["AnnotationCropActive"] == 1
        require(ann["active"] is active, "annotation crop flag mismatch")
        if active:
            compare([ann["margins"][k.lower()] for k in ("Left","Right","Top","Bottom")],
                    [a["AnnotationCropOffsets"][k] for k in ("Left","Right","Top","Bottom")],
                    f"annotation_margins:{vid}")
            require(owners[str(a["view_id"])]["class_counts"].get("TextNote") == 1,
                    "generator's one TextNote on each annotated view not found")
        else:
            require(ann["margins"] is None, "inactive annotation crop margins asserted")
        # Solve translation independently from API paper Outline midpoint +
        # GetBoxCenter, including annotations and turned placements.
        mid = [(x+y)*0.5 for x,y in zip(a["Outline"]["Min"], a["Outline"]["Max"])]
        rx,ry = rotate(a["Rotation"],mid)
        T = (a["GetBoxCenter_xy_ft"][0]-rx, a["GetBoxCenter_xy_ft"][1]-ry)
        compare(v["offset_sheet_ft"][:2], T, f"offset:{vid}")
        rect = g.findall(f"{SVG}rect[@data-kind='projected-native-crop-not-printed-box']")
        if a["CropBoxActive"]:
            points = []
            lo,hi = a["CropBox"]["Min"],a["CropBox"]["Max"]
            for x in (lo[0],hi[0]):
                for y in (lo[1],hi[1]):
                    qx,qy = rotate(a["Rotation"],(x/a["Scale"], y/a["Scale"]))
                    points.append((T[0]+qx,T[1]+qy))
            xmin,xmax = min(x for x,y in points),max(x for x,y in points)
            ymin,ymax = min(y for x,y in points),max(y for x,y in points)
            compare(v["crop_projection"]["bounds_xyxy"], [xmin,ymin,xmax,ymax], f"crop:{vid}")
            require(v["crop_projection"]["not_printed_viewport_extent"] is True and len(rect)==1,
                    "crop was treated as printed box or not rendered")
            compare([float(rect[0].attrib[k]) for k in ("x","y","width","height")],
                    [xmin,-ymax,xmax-xmin,ymax-ymin], f"svg_crop:{vid}")
        else:
            require(v["crop_projection"] is None and not rect
                    and len(g.findall(f"{SVG}path[@data-kind='native-view-origin-marker-not-printed-box']")) == 1,
                    "uncropped viewport was given invented extent")
            counts["uncropped_origin_only"] += 1
        require(v["printed_viewport_bounds"] is None, "invented printed viewport bounds")
        placed = g.find(f"{SVG}g[@data-kind='placed-native-plan-cut']")
        if v["plan_cut_status"] != "placed_preview":
            require(placed is None, "unsupported cut has fabricated linework")
            counts["unrendered_viewports"] += 1
            continue
        require(placed is not None and a["ViewType"] == "ViewPlan", "wrong placed plan")
        source_path = native_plans / f"view-{a['view_id']}.svg"
        native = read_svg(source_path)
        require(digest(source_path) == v["plan_cut"]["sha256"], "independently rendered native plan hash mismatch")
        old = {x.attrib["data-element-id"]:x for x in native.findall(SVG+"g")}
        new = {x.attrib["data-element-id"]:x for x in placed.findall(SVG+"g")}
        require(set(old)==set(new) and len(old)==len(native.findall(SVG+"g")) and
                len(new)==len(placed.findall(SVG+"g")), "placed native element identities mismatch")
        for eid in old:
            for k in ("data-element-id","data-ifc-type","data-geometry-source","data-ifc-guid"):
                require(old[eid].get(k)==new[eid].get(k), "placed element provenance mismatch")
            before = path_segments(old[eid].find(SVG+"path").attrib["d"])
            after = path_segments(new[eid].find(SVG+"path").attrib["d"])
            require(len(before)==len(after), "placed plan count mismatch")
            for i,(line,q) in enumerate(zip(before,after)):
                expect = []
                for x,y in ((line[0],line[1]),(line[2],line[3])):
                    ux,uy=rotate(a["Rotation"],(x/a["Scale"],-y/a["Scale"]))
                    expect.extend((T[0]+ux,-T[1]-uy))
                compare(q,expect,f"placed_segment:{vid}/{eid}/{i}")
        counts["rendered_viewports"] += 1
        counts["rendered_rotated_viewports"] += a["Rotation"] != "None"
    require(counts["rendered_viewports"] == 8 and counts["rendered_rotated_viewports"] == 2
            and counts["placed_segment"] == 445 and counts["crop"]==11
            and counts["offset"]==14 and counts["annotation_margins"]==3, "unexpected acceptance totals")
    return {
        "schema_version": 1, "valid": True, "fixture": "pinned #1117 API-measured synthetic 2020",
        "sheet_id": s["sheet_id"], "owner_viewports": len(by_vp),
        "verified": dict(sorted(counts.items())), "max_paper_error_ft": worst,
        "native_owner_record_count": len(seen_owner), "sheet_TextNote_count": 8,
        "annotated_plan_TextNote_count": 3,
        "sheet_svg_sha256": digest(svg_path),
        "limitations": "API geometry/print parity not established; validates stored crop and placement, and actual native cut line transform only.",
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture",type=Path)
    p.add_argument("sheet_output",type=Path)
    p.add_argument("separate_plan_output",type=Path)
    a=p.parse_args()
    try:
        print(json.dumps(audit(a.fixture,a.sheet_output,a.separate_plan_output),indent=2,allow_nan=False))
    except (OSError,ValueError,KeyError,TypeError,ET.ParseError) as exc:
        print(f"error: {exc}",file=sys.stderr);return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
