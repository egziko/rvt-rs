#!/usr/bin/env python3
"""List native Revit plans and extract selected, crop-bounded geometric SVGs."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

SCHEMA_VERSION = 1
PREVIEW_KIND = "native-plan-cut-geometry-preview"
SVG = "{http://www.w3.org/2000/svg}"
XY = ("x_min", "x_max", "y_min", "y_max")
MAX_ID = 2**64 - 1
LIMITATIONS = [
    "Independent horizontal geometric cut of the decoded model; not exact Revit plotted linework.",
    "Native crop, plan range, and orientation must pass rvt-sheet's existing proof gates.",
    "No view membership, filters, visibility, view phase, design options, projection above/below cut, hidden lines, annotations or title blocks.",
    "Unsupported meshes, separate void hosts, mapped bodies and other unsupported geometry may be omitted.",
    "Saved view scale is metadata; SVG width/height are presentation pixels, not printable paper scale.",
    "Sheet placements are native catalog metadata; SVGs are individual model-space plan cuts, not placed paper drawings.",
    "Current native records only; unread or unsupported records may be absent from the catalog.",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_id(value):
    return type(value) is int and 0 < value <= MAX_ID


def arg_id(value):
    if not re.fullmatch(r"[0-9]{1,20}", value):
        raise argparse.ArgumentTypeError("view ID must be a positive unsigned 64-bit decimal integer")
    value = int(value)
    if not valid_id(value):
        raise argparse.ArgumentTypeError("view ID must be in 1..18446744073709551615")
    return value


def dimension(value):
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 32768:
        raise argparse.ArgumentTypeError("dimensions must be integers in 1..32768")
    return int(value)


def finite(value):
    if type(value) not in (float, int):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def close(a, b, tol=1e-7):
    return math.isclose(a, b, rel_tol=1e-10, abs_tol=tol)


def binary(name, directory):
    if directory is not None:
        for suffix in ("", ".exe"):
            path = directory / (name + suffix)
            if path.is_file():
                return str(path.resolve())
        raise FileNotFoundError(f"{name} not found in {directory}")
    path = shutil.which(name)
    if path is None:
        raise FileNotFoundError(f"{name} not found; use --bin-dir or add to PATH")
    return str(Path(path).resolve())


def run_native(executable, *args, timeout=None):
    return subprocess.run(
        [executable, *map(str, args)], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )


def native_error(proc):
    detail = proc.stderr.strip() or proc.stdout.strip()
    return detail[-4000:] or f"native reader exited with status {proc.returncode}"


def read_catalog(executable, source, large_model, timeout):
    opts = [source, "--versioned"]
    if large_model:
        opts.append("--large-model")
    result = run_native(executable, *opts, timeout=timeout)
    require(result.returncode == 0, native_error(result))
    # Reject NaN/Infinity instead of serializing invalid JSON.
    def invalid(value):
        raise ValueError(f"invalid catalog number {value!r}")
    catalog = json.loads(result.stdout, parse_constant=invalid)
    require(isinstance(catalog, dict) and catalog.get("schema_version") == 1,
            "unsupported native view catalog schema")
    return catalog, result.stderr.strip()


def indexed(rows, label):
    require(isinstance(rows, list), f"invalid {label} list")
    result = {}
    for row in rows:
        require(isinstance(row, dict) and valid_id(row.get("id")), f"invalid {label} record ID")
        require(row["id"] not in result, f"duplicate {label} ID {row['id']}")
        result[row["id"]] = row
    return result


def is_plan(view):
    return view.get("kind") == "plan" and view.get("class") == "DBViewPlan"


def eligibility(view, level_id):
    """Conservative metadata screen; exact native renderer remains authoritative."""
    if not is_plan(view):
        return "not_native_floor_plan"
    if view.get("is_template") is not False:
        return "template_or_template_status_unknown"
    viewer = view.get("viewer")
    if not isinstance(viewer, dict) or viewer.get("reflected") is not False:
        return "orientation_reflected_or_unknown"
    crop = viewer.get("crop")
    if not isinstance(crop, dict) or not isinstance(crop.get("active"), dict):
        return "crop_off_or_unavailable"
    if any(crop["active"].get(k) is not True or not finite(crop.get(k)) for k in XY):
        return "native_xy_crop_inactive_or_invalid"
    if crop["x_min"] >= crop["x_max"] or crop["y_min"] >= crop["y_max"]:
        return "native_xy_crop_degenerate"
    if not valid_id(level_id):
        return "native_associated_level_unavailable"
    vr = view.get("view_range")
    if not isinstance(vr, dict) or not all(finite(vr.get(k)) for k in ("bottom", "cut_plane")):
        return "native_range_unavailable"
    if not isinstance(viewer.get("frame"), dict) or not isinstance(view.get("plane"), dict):
        return "native_view_frame_unavailable"
    return None


def plan_rows(catalog):
    views = indexed(catalog.get("views"), "view")
    sheets = indexed(catalog.get("sheets"), "sheet")
    viewports = indexed(catalog.get("viewports"), "viewport")
    levels = catalog.get("plan_generated_level_ids")
    require(isinstance(levels, dict), "native plan level map missing")
    layout = catalog.get("sheet_layout")
    require(isinstance(layout, dict), "native sheet layout missing")
    rectangles = layout.get("crop_rectangles_by_viewport", {})
    statuses = layout.get("layout_status_by_viewport", {})
    require(isinstance(rectangles, dict) and isinstance(statuses, dict), "invalid native sheet layout")
    placements = defaultdict(list)
    for vp in viewports.values():
        # Owner relationships, not internal native sheet lists, determine placement.
        if not valid_id(vp.get("sheet_id")) or not valid_id(vp.get("view_id")):
            continue
        sheet = sheets.get(vp["sheet_id"])
        placements[vp["view_id"]].append({
            "viewport_id": vp["id"], "sheet_id": vp["sheet_id"],
            "sheet_number": sheet.get("number") if sheet else None,
            "sheet_name": sheet.get("name") if sheet else None,
            "detail_number": vp.get("detail_number"),
            "offset_sheet_ft": vp.get("offset"),
            "scale_reciprocal": vp.get("scale"),
            "orientation": vp.get("orientation"),
            "crop_projection": rectangles.get(str(vp["id"])),
            "layout_status": statuses.get(str(vp["id"])),
        })
    result = {}
    for view_id, view in views.items():
        level_id = levels.get(str(view_id))
        if not valid_id(level_id):
            level_id = None
        viewer = view.get("viewer") or {}
        require(isinstance(viewer, dict), "invalid native viewer record")
        reason = eligibility(view, level_id)
        result[view_id] = {
            "view_id": view_id,
            "name": view.get("name"),
            "native_class": view.get("class"), "kind": view.get("kind"),
            "is_template": view.get("is_template"), "template_id": view.get("template_id"),
            "associated_level_id": level_id,
            "scale_reciprocal": view.get("scale"),
            "native_view_range_ft": view.get("view_range"),
            "native_crop_ft": viewer.get("crop"),
            "native_plane": view.get("plane"),
            "native_viewer_frame": viewer.get("frame"),
            "reflected": viewer.get("reflected"),
            "sheet_placements": sorted(placements[view_id], key=lambda p: p["viewport_id"]),
            "status": "not_attempted" if reason is None else "unsupported",
            "reason": reason,
            "svg_file": None,
            "preview": None,
        }
    return result


def select_rows(rows, selected, all_plans):
    if selected:
        require(len(selected) == len(set(selected)), "duplicate requested view ID")
        unknown = [view_id for view_id in selected if view_id not in rows]
        require(not unknown, f"view IDs absent from native catalog: {unknown}")
        return [rows[view_id] for view_id in sorted(selected)]
    # Include unsupported native plans so the listing/batch failure count is complete.
    result = [row for _, row in sorted(rows.items()) if row["kind"] == "plan"]
    if all_plans:
        require(result, "native catalog contains no plan views")
    return result


NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
SEGMENT = re.compile(rf"M({NUMBER})\s+({NUMBER})L({NUMBER})\s+({NUMBER})(?:\s+|$)")


def validate_svg(path, row):
    """Cross-check identity, cut/crop and counts; never re-infer geometry."""
    content = path.read_bytes()
    upper = content.upper()
    require(b"<!DOCTYPE" not in upper and b"<!ENTITY" not in upper,
            "unexpected XML declaration of entities")
    root = ET.fromstring(content)
    require(root.tag == SVG + "svg", "native output is not SVG")
    expected = {
        "data-preview-kind": PREVIEW_KIND, "data-schema-version": "1",
        "data-model-unit": "ft", "data-view-id": str(row["view_id"]),
        "data-level-id": str(row["associated_level_id"]),
        "data-visibility": "not_evaluated", "data-annotations": "not_rendered",
        "data-sheet-layout": "not_rendered",
    }
    require(all(root.get(k) == v for k, v in expected.items()), "SVG native-plan identity/limitations mismatch")
    crop = row["native_crop_ft"]
    actual_bounds = [float(root.attrib["data-crop-" + k.replace("_", "-") + "-ft"]) for k in XY]
    require(all(finite(x) and close(x, crop[k]) for x, k in zip(actual_bounds, XY)),
            "SVG crop differs from native catalog")
    xmin, xmax, ymin, ymax = actual_bounds
    box = [float(v) for v in root.attrib["viewBox"].split()]
    require(len(box) == 4 and all(finite(v) and close(v, b) for v, b in zip(
        box, (xmin, -ymax, xmax-xmin, ymax-ymin))), "SVG viewBox differs from native crop")
    level_z = float(root.attrib["data-level-elevation-ft"])
    cut = float(root.attrib["data-cut-elevation-ft"])
    offset = float(root.attrib["data-cut-offset-ft"])
    vr = row["native_view_range_ft"]
    require(all(map(finite, (level_z, cut, offset))) and close(level_z, vr["bottom"], 1e-5)
            and close(cut, vr["cut_plane"]) and close(offset, cut-level_z),
            "SVG cut or level differs from native plan")
    require(root.find(SVG+"desc") is not None, "SVG preview description absent")
    for elem in root.iter():
        require(elem.tag in {SVG+x for x in ("svg", "title", "desc", "rect", "g", "path")},
                "unexpected SVG element")
        require(not any("href" in k.lower() or k.lower().startswith("on")
                        or k.lower() == "style" or "url(" in v.lower()
                        for k, v in elem.attrib.items()), "unexpected external reference or active SVG attribute")
    groups = set()
    count = 0
    require(all(e.tag in {SVG+k for k in ("title", "desc", "rect", "g")} for e in root),
            "unexpected direct SVG content")
    for group in root.findall(SVG+"g"):
        element_id = group.get("data-element-id")
        require(element_id is not None and re.fullmatch(r"[0-9]{1,20}", element_id)
                and valid_id(int(element_id)) and str(int(element_id)) == element_id and element_id not in groups,
                "invalid or duplicate SVG native element ID")
        groups.add(element_id)
        require(group.get("data-ifc-type") and group.get("data-geometry-source"),
                "SVG element provenance absent")
        guid = group.get("data-ifc-guid")
        require(guid is None or re.fullmatch(r"[A-Za-z0-9_$]{22}", guid), "invalid IFC GUID")
        require(all(e.tag in {SVG+"title", SVG+"path"} for e in group), "unexpected SVG element group content")
        paths = group.findall(SVG+"path")
        require(len(paths) == 1, "expected one line path per native element")
        d = paths[0].get("d", "")
        at = 0
        while at < len(d):
            m = SEGMENT.match(d, at)
            require(m is not None, "unexpected SVG line path syntax")
            x, y, u, v = map(float, m.groups())
            require(all(map(finite, (x, y, u, v))) and math.dist((x,y), (u,v)) > 1e-9,
                    "invalid or collapsed SVG segment")
            for a, b in ((x,-y),(u,-v)):
                require(xmin-1e-7 <= a <= xmax+1e-7 and ymin-1e-7 <= b <= ymax+1e-7,
                        "SVG segment outside native crop")
            count += 1
            at = m.end()
        require(at > 0, "empty element path")
    require(groups and len(groups) == int(root.attrib["data-drawn-elements"])
            and count == int(root.attrib["data-drawn-segments"]), "SVG geometry counts differ")
    skipped = int(root.attrib["data-skipped-unsupported-elements"])
    unread = int(root.attrib["data-unread-stream-count"])
    require(skipped >= 0 and unread >= 0, "invalid SVG diagnostics")
    return {
        "kind": PREVIEW_KIND, "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content), "level_elevation_ft": level_z,
        "cut_elevation_ft": cut, "cut_offset_ft": offset,
        "drawn_elements": len(groups), "drawn_segments": count,
        "skipped_unsupported_elements": skipped, "unread_stream_count": unread,
        "visibility": "not_evaluated", "annotations": "not_rendered",
        "sheet_layout": "not_rendered",
    }


def sha_file(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def stat_key(path):
    s = path.stat()
    return s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino, s.st_dev


def render(executable, source, output_dir, row, options):
    if row["status"] != "not_attempted":
        return
    # Names are untrusted model metadata. Only the validated numeric ID is a filename.
    filename = f"view-{row['view_id']}.svg"
    target = output_dir / filename
    with tempfile.TemporaryDirectory(prefix=".plan-", dir=output_dir) as temp:
        draft = Path(temp) / filename
        args = [source, "--view-id", row["view_id"], "-o", draft,
                "--width", options.width, "--height", options.height, "--verbose"]
        if options.no_labels:
            args.append("--no-labels")
        if options.no_background:
            args.append("--no-background")
        try:
            p = run_native(executable, *args, timeout=options.timeout)
            if p.returncode != 0:
                row.update(status="refused", reason=native_error(p))
                return
            preview = validate_svg(draft, row)
            # Never overwrite even if an unexpected output appears after directory creation.
            os.link(draft, target)
            row.update(status="exported_preview", reason=None, svg_file=filename, preview=preview)
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError, subprocess.TimeoutExpired) as exc:
            row.update(status="refused", reason=str(exc))


def summary(rows):
    return dict(Counter(row["status"] for row in rows))


def write_json_exclusive(path, data):
    with tempfile.TemporaryDirectory(prefix=".manifest-", dir=path.parent) as temp:
        draft = Path(temp) / path.name
        with draft.open("x", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2, allow_nan=False)
            fp.write("\n")
        os.link(draft, path)


def execute(options):
    source = options.input.resolve(strict=True)
    require(source.is_file() and source.suffix.lower() == ".rvt", "input must be an existing .rvt project")
    exporting = bool(options.all or options.view_id)
    require(exporting == bool(options.output), "export requires --all or --view-id and --output NEW_DIR; listing needs no output")
    require(not exporting or not options.large_model,
            "--large-model only applies to native listing; rvt-sheet does not expose it")
    views_bin = binary("rvt-views", options.bin_dir)
    render_bin = binary("rvt-sheet", options.bin_dir) if exporting else None
    before = stat_key(source)
    digest = sha_file(source)
    catalog, messages = read_catalog(views_bin, source, options.large_model, options.timeout)
    rows = select_rows(plan_rows(catalog), options.view_id, options.all)
    manifest = {
        "schema_version": SCHEMA_VERSION, "source_file": source.name,
        "source_sha256": digest, "source_bytes": before[0],
        "source_release": catalog.get("source_release"), "layout_release": catalog.get("layout_release"),
        "source_units": catalog.get("source_units"), "native_catalog_diagnostics": catalog.get("diagnostics"),
        "native_catalog_messages": messages or None, "native_catalog_limitations": catalog.get("limitations"),
        "limitations": LIMITATIONS, "operation": "export" if exporting else "list",
        "plans": rows,
    }
    require(before == stat_key(source), "source changed during native catalog read")
    if not exporting:
        require(digest == sha_file(source), "source changed during catalog read")
        manifest["status_counts"] = summary(rows)
        print(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    out = options.output.absolute()
    # New, private output directory. Never accept preexisting paths or symlinks.
    out.mkdir(mode=0o700, exist_ok=False)
    published = []
    try:
        for row in rows:
            require(before == stat_key(source), "source changed during extraction")
            render(render_bin, source, out, row, options)
            if row["svg_file"]:
                published.append(out / row["svg_file"])
        require(before == stat_key(source) and digest == sha_file(source),
                "source changed during extraction; no outputs can be attributed to one saved RVT")
        manifest["status_counts"] = summary(rows)
        write_json_exclusive(out / "manifest.json", manifest)
    except BaseException:
        # Remove only files created by this invocation; unrelated paths are never touched.
        for path in published:
            path.unlink(missing_ok=True)
        raise
    print(f"wrote {out / 'manifest.json'}: {manifest['status_counts']}", file=sys.stderr)
    # Batch exposes all results including honest refusals. A CI caller can detect partial results.
    return 0 if all(r["status"] == "exported_preview" for r in rows) else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="list plans/metadata as JSON (default)")
    mode.add_argument("--all", action="store_true", help="attempt every catalogued native plan; record refusals")
    mode.add_argument("--view-id", action="append", type=arg_id,
                      help="exact native view ElementId; repeat for multiple plans")
    p.add_argument("-o", "--output", type=Path, help="new output directory (never overwrite)")
    p.add_argument("--bin-dir", type=Path, help="folder containing compiled rvt-views and rvt-sheet")
    p.add_argument("--width", type=dimension, default=1200, help="SVG display pixels")
    p.add_argument("--height", type=dimension, default=800, help="SVG display pixels")
    p.add_argument("--no-labels", action="store_true", help="exclude native element tooltip names")
    p.add_argument("--no-background", action="store_true", help="transparent SVG background")
    p.add_argument("--large-model", action="store_true", help="expand native catalog reader limits (list only)")
    p.add_argument("--timeout", type=float, default=None, help="optional timeout in seconds per native command")
    opts = p.parse_args(argv)
    if opts.timeout is not None and (not finite(opts.timeout) or opts.timeout <= 0):
        p.error("--timeout must be finite and positive")
    try:
        return execute(opts)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
