#!/usr/bin/env python3
"""Native RVT sheet layout and placed plan-cut previews (not authored drawings)."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from rvt_plans import (
    SVG, SEGMENT, arg_id, binary, dimension, finite, indexed, plan_rows,
    read_catalog, render, require, sha_file, stat_key, valid_id,
)
from sheet_relationships import inspect_catalog

SCHEMA_VERSION = 1
KIND = "native-sheet-layout-preview"
PROJECTED = "projected_crop_not_printed_box"
LIMITATIONS = [
    "The SVG is an engineering layout preview in paper feet, not a plotted or printed Revit sheet.",
    "Paper boundary, title-block linework, printed annotation/text/dimension geometry, and true viewport extents are unknown.",
    "Only independently corroborated active XY crop rectangles are projected; crop-off or unresolved placements do not receive an invented box.",
    "Optional plan cuts use the existing native plan renderer; missing, unsupported, reflected, or refused views remain metadata. Model visibility, filters, phases, above/below-cut projection and exact view membership are not inferred.",
    "Native title, sheet and detail strings are stored metadata, not simulated printed labels. Native label origin/length are retained as recorded, without inferring title line geometry.",
    "Sheet annotation-crop margins are native paper-foot metadata, not annotation bounds. They are never used to expand the printed box.",
    "The SVG canvas encloses available diagnostic crops/origin markers; its bounds are presentation only, not sheet dimensions.",
    "Optional owner inventory is evidence of a saved owner_view_id relationship, not an exhaustive or visible list of annotations or rendering membership.",
    "Native catalog and owner inventories may be incomplete for unsupported or unread records.",
]
XY = ("x_min", "x_max", "y_min", "y_max")


def point(values, n):
    return isinstance(values, list) and len(values) == n and all(finite(v) for v in values)


def xml_text(value):
    # Metadata stays lossless in JSON; omit invalid XML control characters only in tooltips.
    return "".join(c for c in str(value) if c in "\t\n\r" or
                   0x20 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or
                   0x10000 <= ord(c) <= 0x10FFFF)


def fmt(value):
    require(finite(value), "non-finite paper coordinate")
    return format(float(value), ".17g")


def paper_point(x, y, offset, scale, orientation):
    """Native model-view coordinates (y up) to paper feet (y up)."""
    require(finite(x) and finite(y) and point(offset, 3) and
            finite(scale) and scale > 0 and
            type(orientation) is int and orientation in (0, 1, 2),
            "invalid native paper transform")
    x, y = ((x, y), (y, -x), (-y, x))[orientation]
    result = (offset[0] + scale*x, offset[1] + scale*y)
    require(all(map(finite, result)), "paper coordinate overflow")
    return result


def sheet_rows(catalog):
    # The independent M9 oracle rechecks owner membership, units and all measured
    # crop transforms against raw view and viewport fields. Do not compose an
    # inconsistent catalog with plausible-looking fallback boxes.
    audit = inspect_catalog(catalog)
    require(audit["valid"], "native catalog failed independent sheet relationship audit: " +
            json.dumps(audit["issues"][:8], ensure_ascii=False))
    units = catalog.get("source_units")
    require(isinstance(units, dict) and units.get("model_length") == "ft" and
            units.get("sheet_length") == "ft" and
            units.get("drawing_scale") == "reciprocal_denominator",
            "native catalog units are not the measured feet/reciprocal-scale contract")
    views = indexed(catalog["views"], "view")
    sheets = indexed(catalog["sheets"], "sheet")
    viewports = indexed(catalog["viewports"], "viewport")
    layout = catalog["sheet_layout"]
    plans = plan_rows(catalog)
    per_sheet = defaultdict(list)
    unresolved = []
    for viewport_id, vp in sorted(viewports.items()):
        sid, vid = vp.get("sheet_id"), vp.get("view_id")
        if sid is None:  # every view may carry its own internal viewport
            continue
        view = views.get(vid)
        projection = layout["crop_rectangles_by_viewport"].get(str(viewport_id))
        status = layout["layout_status_by_viewport"][str(viewport_id)]
        row = {
            "viewport_id": viewport_id, "sheet_id": sid, "view_id": vid,
            "view_name": view.get("name") if view else None,
            "view_kind": view.get("kind") if view else None,
            "native_view_class": view.get("class") if view else None,
            "view_scale_reciprocal": view.get("scale") if view else None,
            "detail_number": vp.get("detail_number"),
            "offset_sheet_ft": vp.get("offset"),
            "scale_reciprocal": vp.get("scale"), "orientation": vp.get("orientation"),
            "native_view_crop_ft": vp.get("crop"),
            "crop_projection": projection,
            "layout_status": status,
            "native_annotation_crop": layout["annotation_crop_by_view"].get(str(vid)),
            "native_title_metadata": {k: vp.get(k) for k in
                ("label_origin", "label_length", "title_visible", "extension_line", "title_family")},
            "printed_viewport_bounds": None,
            "plan_cut_status": "not_requested",
            "plan_cut_reason": None,
            "plan_cut": None,
        }
        if valid_id(sid) and sid in sheets:
            per_sheet[sid].append(row)
        else:
            unresolved.append(row)
    rows = []
    for sid, sh in sorted(sheets.items()):
        vp = per_sheet[sid]
        require(sh["viewport_ids"] == [v["viewport_id"] for v in vp],
                "owner-derived viewport list is inconsistent")
        rows.append({
            "sheet_id": sid,
            "sheet_number": sh["number"], "sheet_name": sh["name"],
            "native_sheet_metadata": {k: v for k, v in sh.items()
                                      if k not in ("id", "name", "number", "viewport_ids")},
            "native_internal_viewport_ids": layout["native_sheet_viewport_ids"][str(sid)],
            "native_owner_placed_viewport_ids": sh["viewport_ids"],
            "paper_boundary": None, "printed_title_block": None,
            "viewports": vp, "preview": None, "preview_status": "not_requested",
        })
    return rows, unresolved, plans, audit["summary"]


def json_records(fp):
    """Stream one element object at a time from the native JSON array."""
    def invalid(value):
        raise ValueError(f"invalid native inventory number {value!r}")
    decoder = json.JSONDecoder(parse_constant=invalid)
    buf = ""
    pos = 0
    eof = False

    def supply():
        nonlocal buf, pos, eof
        buf = buf[pos:]
        pos = 0
        chunk = fp.read(65536)
        buf += chunk
        eof = not chunk

    def clean():
        nonlocal pos
        while True:
            while pos < len(buf) and buf[pos].isspace():
                pos += 1
            if pos < len(buf) or eof:
                return
            supply()

    def literal(expected):
        nonlocal pos
        clean()
        require(pos < len(buf) and buf[pos] == expected,
                f"invalid native inventory: expected {expected!r}")
        pos += 1

    supply()
    literal("[")
    clean()
    if pos < len(buf) and buf[pos] != "]":
        while True:
            clean()
            # The record is an object, never a primitive split mid-number.
            require(pos < len(buf) and buf[pos] == "{", "inventory entry is not an object")
            while True:
                try:
                    row, end = decoder.raw_decode(buf, pos)
                    break
                except json.JSONDecodeError:
                    require(not eof, "truncated or invalid native inventory record")
                    # Prevent corrupt input causing unbounded row buffering.
                    require(len(buf) - pos <= 16 * 1024 * 1024, "oversized native inventory record")
                    supply()
            pos = end
            yield row
            clean()
            if pos < len(buf) and buf[pos] == "]":
                break
            literal(",")
    literal("]")
    clean()
    require(eof and pos == len(buf), "unexpected trailing native inventory content")


def owner_inventory(executable, source, selected, large_model, timeout):
    """Read saved native owner_view_id relationships, not visible membership."""
    owners = {r["sheet_id"] for r in selected}
    owners.update(v["view_id"] for r in selected for v in r["viewports"]
                  if valid_id(v["view_id"]))
    records = defaultdict(list)
    seen = set()
    args = [executable, str(source), "--all"]
    if large_model:
        args.append("--large-model")
    with tempfile.TemporaryDirectory(prefix="rvt-sheet-owner-") as tmp:
        path = Path(tmp) / "native-inventory.json"
        with path.open("xb") as output:
            result = subprocess.run(args, stdout=output, stderr=subprocess.PIPE,
                                    encoding="utf-8", errors="replace", timeout=timeout, check=False)
        require(result.returncode == 0, result.stderr[-4000:] or "native inventory failed")
        with path.open(encoding="utf-8") as fp:
            for row in json_records(fp):
                owner = row.get("owner_view_id")
                if not valid_id(owner) or owner not in owners:
                    continue
                require(valid_id(row.get("id")) and row["id"] not in seen and
                        isinstance(row.get("unique_id"), str) and
                        isinstance(row.get("class_name"), str),
                        "invalid or duplicate selected native owner record")
                seen.add(row["id"])
                # Keep native class spelling. No assertion that this is an
                # annotation, visible object, or decoded printable content.
                records[owner].append({k: row[k] for k in
                    ("id", "unique_id", "class_name", "owner_view_id")})
        # An identically numbered row elsewhere in the native inventory (even
        # one without this owner) defeats unique identity. Second streaming
        # pass avoids keeping every unrelated model ID in memory.
        hits = Counter()
        if seen:
            with path.open(encoding="utf-8") as fp:
                for row in json_records(fp):
                    element_id = row.get("id")
                    if valid_id(element_id) and element_id in seen:
                        hits[element_id] += 1
            require(set(hits) == seen and all(v == 1 for v in hits.values()),
                    "ambiguous native owner record identity")
    return {
        "source": "rvt-elements --all native owner_view_id",
        "not_view_membership_or_printed_annotation": True,
        "native_reader_messages": result.stderr.strip() or None,
        "owner_views": {
            str(owner): {
                "records": sorted(records[owner], key=lambda r: r["id"]),
                "class_counts": dict(sorted(Counter(r["class_name"]
                                                    for r in records[owner]).items())),
            }
            for owner in sorted(owners)
        },
    }


def polygon_bounds(vp):
    projection = vp["crop_projection"]
    if vp["layout_status"] != PROJECTED or projection is None:
        return None
    bounds = projection["bounds_xyxy"]
    require(point(bounds, 4) and bounds[0] < bounds[2] and bounds[1] < bounds[3],
            "invalid paper crop bounds")
    return bounds


def canvas(sheet):
    # Paper origin markers are real saved offsets, not print box centers.
    xs, ys = [], []
    for vp in sheet["viewports"]:
        bounds = polygon_bounds(vp)
        if bounds:
            xs.extend((bounds[0], bounds[2]))
            ys.extend((bounds[1], bounds[3]))
        elif point(vp["offset_sheet_ft"], 3):
            xs.append(vp["offset_sheet_ft"][0])
            ys.append(vp["offset_sheet_ft"][1])
    if not xs:
        return None
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    span = max(maxx-minx, maxy-miny, 0.05)
    pad = span*0.06
    box = [minx-pad, -(maxy+pad), maxx-minx+2*pad, maxy-miny+2*pad]
    require(point(box, 4) and box[2] > 0 and box[3] > 0,
            "invalid preview canvas")
    return box, pad


def transformed_path(d, vp):
    # Existing native plan SVG stores x, -y. Reconstruct numeric line paths
    # and only whitelisted provenance; do not transplant active SVG content.
    result = []
    n, at = 0, 0
    while at < len(d):
        m = SEGMENT.match(d, at)
        require(m is not None, "unexpected native plan segment")
        sx, sy, ex, ey = map(float, m.groups())
        a = paper_point(sx, -sy, vp["offset_sheet_ft"], vp["scale_reciprocal"], vp["orientation"])
        b = paper_point(ex, -ey, vp["offset_sheet_ft"], vp["scale_reciprocal"], vp["orientation"])
        bounds = polygon_bounds(vp)
        tol = 1e-7 * max(1, vp["scale_reciprocal"])  # existing plan clip precision in feet
        for x, y in (a, b):
            require(bounds[0]-tol <= x <= bounds[2]+tol and bounds[1]-tol <= y <= bounds[3]+tol,
                    "placed plan line is outside independently verified crop")
        require(a != b, "paper coordinates collapsed after transformation")
        result.append(f"M{fmt(a[0])} {fmt(-a[1])}L{fmt(b[0])} {fmt(-b[1])}")
        n += 1
        at = m.end()
    require(n > 0, "empty native plan line path")
    return " ".join(result), n


def svg_sheet(sheet, cache, width, height):
    result = canvas(sheet)
    if result is None:
        return None
    box, pad = result
    ET.register_namespace("", SVG[1:-1])
    create = lambda parent, tag, attrs={}: ET.SubElement(parent, SVG+tag, attrs)
    root = ET.Element(SVG+"svg", {
        "viewBox": " ".join(map(fmt, box)), "width": str(width), "height": str(height),
        "data-preview-kind": KIND, "data-schema-version": str(SCHEMA_VERSION),
        "data-sheet-id": str(sheet["sheet_id"]), "data-sheet-coordinate-unit": "ft_on_sheet",
        "data-svg-y": "negated_sheet_y", "data-paper-boundary": "unknown",
        "data-annotations": "not_rendered", "data-visibility": "not_evaluated",
    })
    create(root, "title").text = xml_text(f"Sheet layout preview: {sheet['sheet_number']} {sheet['sheet_name']}")
    create(root, "desc").text = "Diagnostic crop placement and validated plan cuts only. Unknown physical paper boundary, printed details, annotations, dimensions and title block. SVG canvas is not paper size."
    create(root, "rect", {"x": fmt(box[0]), "y": fmt(box[1]), "width": fmt(box[2]), "height": fmt(box[3]), "fill": "#ffffff"})
    # Draw crop outlines first, then actual transformed plan segments.
    drawn_segments = 0
    rendered_viewports = 0
    for vp in sheet["viewports"]:
        attrs = {"data-viewport-id": str(vp["viewport_id"]), "data-layout-status": vp["layout_status"],
                 "data-plan-cut-status": vp["plan_cut_status"]}
        if valid_id(vp["view_id"]):
            attrs["data-view-id"] = str(vp["view_id"])
        g = create(root, "g", attrs)
        create(g, "title").text = xml_text(f"Viewport {vp['viewport_id']}, view {vp['view_id']}: {vp['view_name'] or ''}; {vp['layout_status']}; {vp['plan_cut_status']}")
        bounds = polygon_bounds(vp)
        if bounds:
            x, y, X, Y = bounds
            create(g, "rect", {"data-kind": "projected-native-crop-not-printed-box",
                               "x": fmt(x), "y": fmt(-Y), "width": fmt(X-x), "height": fmt(Y-y),
                               "fill": "none", "stroke": "#598692", "stroke-width": "1",
                               "stroke-dasharray": "4 3", "vector-effect": "non-scaling-stroke"})
        elif point(vp["offset_sheet_ft"], 3):
            x, y = vp["offset_sheet_ft"][:2]
            r = pad/5
            create(g, "path", {"data-kind": "native-view-origin-marker-not-printed-box",
                               "d": f"M{fmt(x-r)} {fmt(-y)}L{fmt(x+r)} {fmt(-y)} M{fmt(x)} {fmt(-y-r)}L{fmt(x)} {fmt(-y+r)}",
                               "fill": "none", "stroke": "#b06e44", "stroke-width": "1.5",
                               "vector-effect": "non-scaling-stroke"})
        if vp["plan_cut_status"] != "placed_preview":
            continue
        row, path = cache[vp["view_id"]]
        # Rendering source passed native plan wrapper validation before caching.
        # Read its exact bytes again and verify the native proof hash.
        content = path.read_bytes()
        require(hashlib.sha256(content).hexdigest() == row["preview"]["sha256"],
                "cached plan changed")
        model = ET.fromstring(content)
        elements = create(g, "g", {"data-kind": "placed-native-plan-cut",
                                  "data-model-view-id": str(row["view_id"]),
                                  "data-visibility": "not_evaluated",
                                  "data-annotations": "not_rendered"})
        count = 0
        for element in model.findall(SVG+"g"):
            data = {k: element.attrib[k] for k in
                    ("data-element-id", "data-ifc-type", "data-geometry-source", "data-ifc-guid")
                    if k in element.attrib}
            native_group = create(elements, "g", data)
            title = element.find(SVG+"title")
            if title is not None:
                create(native_group, "title").text = xml_text(title.text or "")
            d, n = transformed_path(element.find(SVG+"path").attrib["d"], vp)
            create(native_group, "path", {"d": d, "fill": "none", "stroke": "#23333b",
                   "stroke-width": "1.2", "vector-effect": "non-scaling-stroke"})
            count += n
        require(count == row["preview"]["drawn_segments"], "placed plan segment count differs")
        drawn_segments += count
        rendered_viewports += 1
    content = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return content, {
        "kind": KIND, "units": "ft_on_sheet", "viewbox_svg_ft": box,
        "canvas_not_paper_boundary": True,
        "placed_plan_viewports": rendered_viewports, "drawn_segments": drawn_segments,
        "cropped_viewport_outlines": sum(polygon_bounds(vp) is not None for vp in sheet["viewports"]),
        "metadata_only_origin_markers": sum(polygon_bounds(vp) is None and point(vp["offset_sheet_ft"], 3)
                                          for vp in sheet["viewports"]),
        "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content),
    }


def place_plans(sheets, plans, executable, source, cache_dir, opts):
    cache = {}
    for sheet in sheets:
        for vp in sheet["viewports"]:
            if opts.no_plan_geometry:
                vp["plan_cut_status"] = "metadata_only_requested"
                continue
            if vp["layout_status"] != PROJECTED:
                vp.update(plan_cut_status="unsupported", plan_cut_reason=vp["layout_status"])
                continue
            row = plans.get(vp["view_id"])
            if row is None or row["status"] == "unsupported":
                vp.update(plan_cut_status="unsupported", plan_cut_reason=row["reason"] if row else "target_view_unread")
                continue
            if vp["view_id"] not in cache:
                render(executable, source, cache_dir, row, opts)
                cache[vp["view_id"]] = (row, cache_dir / (row["svg_file"] or "refused"))
            if row["status"] != "exported_preview":
                vp.update(plan_cut_status="refused", plan_cut_reason=row["reason"])
                continue
            vp.update(plan_cut_status="placed_preview", plan_cut_reason=None,
                      plan_cut=row["preview"])
    return cache


def execute(opts):
    source = opts.input.resolve(strict=True)
    require(source.is_file() and source.suffix.lower() == ".rvt", "input must be an existing .rvt project")
    exporting = bool(opts.all or opts.sheet_id)
    require(exporting == bool(opts.output), "export requires --all or --sheet-id and --output NEW_DIR; listing needs no output")
    require(not opts.large_model or not exporting or opts.no_plan_geometry,
            "--large-model export requires --no-plan-geometry (native renderer has no large-model flag)")
    before = stat_key(source)
    digest = sha_file(source)
    catalog, messages = read_catalog(binary("rvt-views", opts.bin_dir), source, opts.large_model, opts.timeout)
    sheets, unresolved, plans, audit = sheet_rows(catalog)
    if opts.sheet_id:
        require(len(set(opts.sheet_id)) == len(opts.sheet_id), "duplicate requested sheet ID")
        requested = set(opts.sheet_id)
        require(requested <= {r["sheet_id"] for r in sheets}, "requested sheet ID absent from native catalog")
        sheets = [r for r in sheets if r["sheet_id"] in requested]
    if opts.all:
        require(sheets, "native catalog contains no sheets")
    manifest = {
        "schema_version": SCHEMA_VERSION, "kind": KIND,
        "source_file": source.name, "source_sha256": digest, "source_bytes": before[0],
        "source_release": catalog.get("source_release"), "layout_release": catalog.get("layout_release"),
        "source_units": catalog["source_units"], "native_catalog_messages": messages or None,
        "native_catalog_diagnostics": catalog.get("diagnostics"),
        "native_catalog_limitations": catalog.get("limitations"), "independent_relationship_audit": audit,
        "operation": "export" if exporting else "list", "limitations": LIMITATIONS,
        "sheets": sheets, "unresolved_sheet_owner_viewports": unresolved,
        "owner_inventory": None,
    }
    if opts.owner_inventory:
        require(before == stat_key(source), "source changed before owner inventory")
        manifest["owner_inventory"] = owner_inventory(binary("rvt-elements", opts.bin_dir),
                                                      source, sheets, opts.large_model, opts.timeout)
    require(before == stat_key(source), "source changed during native catalog read")
    if not exporting:
        require(digest == sha_file(source), "source changed during native catalog read")
        print(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    out = opts.output.absolute()
    require(not out.exists() and not out.is_symlink(), "output directory already exists")
    with tempfile.TemporaryDirectory(prefix=".rvt-sheet-layout-", dir=out.parent) as tmp:
        tmp = Path(tmp)
        cache_dir = tmp / "plan-cache"
        cache_dir.mkdir()
        # Existing independent model-cut renderer validates exact SVGs. The
        # optional owner inventory remains entirely independent of drawn lines.
        render_bin = None if opts.no_plan_geometry else binary("rvt-sheet", opts.bin_dir)
        cache = place_plans(sheets, plans, render_bin, source, cache_dir, opts)
        files = []
        for sheet in sheets:
            require(before == stat_key(source), "source changed during extraction")
            result = svg_sheet(sheet, cache, opts.width, opts.height)
            if result is None:
                sheet["preview_status"] = "metadata_only_no_corroborated_crop_or_origin"
                continue
            content, preview = result
            name = f"sheet-{sheet['sheet_id']}.svg"
            path = tmp / name
            with path.open("xb") as f:
                f.write(content)
            files.append(path)
            sheet.update(preview_status="exported_layout_preview", preview=preview, svg_file=name)
        require(before == stat_key(source) and digest == sha_file(source),
                "source changed during extraction; no outputs can be attributed to one saved RVT")
        manifest["status_counts"] = {
            "sheet_previews": dict(Counter(s["preview_status"] for s in sheets)),
            "viewport_plan_cuts": dict(Counter(v["plan_cut_status"] for s in sheets for v in s["viewports"])),
        }
        draft = tmp / "manifest.json"
        with draft.open("x", encoding="utf-8") as fp:
            json.dump(manifest, fp, ensure_ascii=False, indent=2, allow_nan=False)
            fp.write("\n")
        files.append(draft)
        out.mkdir(mode=0o700, exist_ok=False)
        published = []
        try:
            for file in files:
                dest = out / file.name
                os.link(file, dest)
                published.append(dest)
        except BaseException:
            for dest in published:
                dest.unlink(missing_ok=True)
            raise
    print(f"wrote {out / 'manifest.json'}: {manifest['status_counts']}", file=sys.stderr)
    # An incomplete preview is still a successful layout export with honest
    # statuses. Treat any attempted native plan refusal as partial (1).
    return 1 if any(v["plan_cut_status"] == "refused" for s in sheets for v in s["viewports"]) else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="list native sheet layout JSON (default)")
    mode.add_argument("--sheet-id", action="append", type=arg_id, help="exact native sheet ID; repeat")
    mode.add_argument("--all", action="store_true", help="export all catalogued sheets")
    p.add_argument("-o", "--output", type=Path, help="new output directory")
    p.add_argument("--bin-dir", type=Path)
    p.add_argument("--width", type=dimension, default=1600)
    p.add_argument("--height", type=dimension, default=1100)
    p.add_argument("--no-plan-geometry", action="store_true", help="only metadata and diagnostic crop/origin SVG")
    p.add_argument("--owner-inventory", action="store_true", help="inventory exact native owner-view records (not visible membership)")
    p.add_argument("--no-labels", action="store_true", help="omit native element title tooltips in plan cuts")
    p.add_argument("--large-model", action="store_true", help="expand catalog and owner reader limits (metadata-only export)")
    p.add_argument("--timeout", type=float, default=None, help="per native command timeout in seconds")
    opts = p.parse_args(argv)
    opts.no_background = True
    if opts.timeout is not None and (not finite(opts.timeout) or opts.timeout <= 0):
        p.error("--timeout must be finite and positive")
    try:
        return execute(opts)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError,
            subprocess.TimeoutExpired, OverflowError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
