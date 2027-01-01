#!/usr/bin/env python3
"""Read an RVT with the native rvt-rs CLIs and write a loss-labelled XLSX workbook."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import xlsxwriter

# Excel retains only 15 significant decimal digits. IDs (including negative
# parameter/category IDs) are text, so larger 64-bit Revit IDs are exact.
MAX_ROWS = 1_048_576
MAX_TEXT = 16_000  # UTF-16-safe worst case, also leaves headroom for Excel.
SCHEMA_VERSION = 1

# From src/research/partition_element_records.rs BUILTIN_CATEGORY_NAMES.
# These are English labels, not the native model UI language. Unknown IDs
# remain unlabelled; never infer category by the decoded class.
CATEGORY_NAMES = {
    -2000011: "Walls", -2000014: "Windows", -2000023: "Doors",
    -2000032: "Floors", -2000035: "Roofs", -2000038: "Ceilings",
    -2000045: "Lines: <Sketch>", -2000051: "Lines", -2000080: "Furniture",
    -2000100: "Columns", -2000120: "Stairs", -2000123: "Stairs: Supports",
    -2000126: "Railings", -2000151: "Generic Models", -2000170: "Curtain Panels",
    -2000171: "Curtain Wall Mullions", -2000181: "Walls: Wall Sweeps",
    -2000182: "Walls: Reveals", -2000267: "Assemblies",
    -2000919: "Stairs: Runs", -2000920: "Stairs: Landings",
    -2000996: "Shaft Openings", -2000997: "Walls: Rectangular Straight Wall Opening",
    -2001000: "Casework", -2001040: "Electrical Equipment",
    -2001060: "Electrical Fixtures", -2001100: "Furniture Systems",
    -2001120: "Lighting Fixtures", -2001140: "Mechanical Equipment",
    -2001160: "Plumbing Fixtures", -2001079: "Toposolid", -2001180: "Parking",
    -2001260: "Site", -2001263: "Site: Pads", -2001300: "Structural Foundations",
    -2001320: "Structural Framing", -2001327: "Structural Beam Systems",
    -2001330: "Structural Columns", -2001336: "Structural Trusses",
    -2001350: "Specialty Equipment", -2001354: "Structural Stiffeners",
    -2001360: "Planting", -2001370: "Entourage", -2001392: "Floors: Slab Edges",
    -2003400: "Mass", -2003600: "Spaces", -2008000: "Ducts",
    -2008010: "Duct Fittings", -2008013: "Air Terminals", -2008020: "Flex Ducts",
    -2008044: "Pipes", -2008049: "Pipe Fittings", -2008055: "Pipe Accessories",
    -2008087: "Lighting Devices", -2008099: "Sprinklers", -2008122: "Pipe Insulations",
    -2008123: "Duct Insulations", -2008126: "Cable Tray Fittings",
    -2008128: "Conduit Fittings", -2008130: "Cable Trays", -2008234: "Plumbing Equipment",
    -2008132: "Conduits", -2009000: "Structural Rebar", -2009030: "Structural Connections",
}

# Actual profile names in src/ifc/bimcollect_takeoff.rs; not constructed from
# arbitrary class names. These names describe IFC sets, not Revit captions.
QTO_SETS = {
    "IFCWALL": "Qto_WallBaseQuantities",
    "IFCWALLSTANDARDCASE": "Qto_WallBaseQuantities",
    "IFCDOOR": "Qto_DoorBaseQuantities", "IFCWINDOW": "Qto_WindowBaseQuantities",
    "IFCSLAB": "Qto_SlabBaseQuantities", "IFCROOF": "Qto_RoofBaseQuantities",
    "IFCCOLUMN": "Qto_ColumnBaseQuantities", "IFCBEAM": "Qto_BeamBaseQuantities",
    "IFCMEMBER": "Qto_MemberBaseQuantities", "IFCCOVERING": "Qto_CoveringBaseQuantities",
    "IFCSPACE": "Qto_SpaceBaseQuantities", "IFCSTAIRFLIGHT": "Qto_StairFlightBaseQuantities",
    "IFCRAMPFLIGHT": "Qto_RampFlightBaseQuantities", "IFCRAILING": "Qto_RailingBaseQuantities",
    "IFCCURTAINWALL": "Qto_CurtainWallQuantities", "IFCPLATE": "Qto_PlateBaseQuantities",
    "IFCPIPESEGMENT": "Qto_PipeSegmentBaseQuantities", "IFCDUCTSEGMENT": "Qto_DuctSegmentBaseQuantities",
    "IFCBUILDINGELEMENTPROXY": "Qto_BuildingElementProxyQuantities",
}


def id_text(value):
    return None if value is None else str(value)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class JsonStream:
    """Incremental reader of the CLI's top-level arrays and report objects.

    No full-file json.load() for large element/quantity arrays. Each decoded
    record must fit in memory (the native CLI itself may use more memory).
    """
    def __init__(self, fp, chunk_size=65536):
        self.fp = fp
        self.chunk_size = chunk_size
        self.buf = ""
        self.pos = 0
        self.eof = False
        self.decoder = json.JSONDecoder()

    def fill(self):
        if self.eof:
            return False
        self.buf = self.buf[self.pos:]
        self.pos = 0
        chunk = self.fp.read(self.chunk_size)
        self.buf += chunk
        self.eof = not chunk
        return bool(chunk)

    def peek(self):
        while True:
            while self.pos < len(self.buf) and self.buf[self.pos] in " \r\n\t":
                self.pos += 1
            if self.pos < len(self.buf):
                return self.buf[self.pos]
            if not self.fill():
                return ""

    def expect(self, char):
        if self.peek() != char:
            raise ValueError(f"expected JSON token {char!r}")
        self.pos += 1

    def value(self):
        if self.peek() == "":
            raise ValueError("unexpected JSON end of file")
        while True:
            try:
                value, end = self.decoder.raw_decode(self.buf, self.pos)
                # A scalar can end mid-number at a buffer boundary, or just
                # before its exponent. Re-read until a JSON delimiter is seen.
                if end < len(self.buf) and self.buf[end] in ",:]} \r\n\t":
                    self.pos = end
                    return value
                if self.eof:
                    if end != len(self.buf):
                        raise ValueError("invalid trailing characters in JSON value")
                    self.pos = end
                    return value
            except json.JSONDecodeError:
                if self.eof:
                    raise
            self.fill()

    def array(self):
        self.expect("[")
        if self.peek() == "]":
            self.expect("]")
            return
        while True:
            yield self.value()
            if self.peek() == "]":
                self.expect("]")
                return
            self.expect(",")

    def report(self, array_keys):
        """Yield (key, value) items; designated arrays yield one row at a time."""
        self.expect("{")
        seen = set()
        if self.peek() == "}":
            self.expect("}")
            return
        while True:
            key = self.value()
            if not isinstance(key, str) or key in seen:
                raise ValueError("invalid or duplicate report key")
            seen.add(key)
            self.expect(":")
            if key in array_keys:
                for row in self.array():
                    yield key, row
            else:
                yield key, self.value()
            if self.peek() == "}":
                self.expect("}")
                return
            self.expect(",")

    def finish(self):
        if self.peek():
            raise ValueError("trailing data after JSON document")


def array_rows(path):
    with path.open(encoding="utf-8") as fp:
        reader = JsonStream(fp)
        yield from reader.array()
        reader.finish()


def report_rows(path, array_keys):
    with path.open(encoding="utf-8") as fp:
        reader = JsonStream(fp)
        yield from reader.report(array_keys)
        reader.finish()


class Table:
    def __init__(self, owner, name, columns):
        self.owner = owner
        self.name = name
        self.columns = columns
        self.sheet = None
        self.part = 0
        self.row = 0
        self.total = 0
        self.new_part()

    def new_part(self):
        self.finish()
        self.part += 1
        name = self.name if self.part == 1 else f"{self.name}_{self.part}"
        self.sheet = self.owner.wb.add_worksheet(name)
        self.sheet.freeze_panes(1, 0)
        for i, col in enumerate(self.columns):
            self.sheet.write_string(0, i, col, self.owner.header_format)
            width = min(46, max(16, len(col) + 2))
            if col in {"value", "raw_value", "name", "description", "detail", "text"}:
                width = 40
            self.sheet.set_column(i, i, width)
        self.row = 1

    def append(self, values):
        values = list(values)
        if len(values) != len(self.columns):
            raise ValueError(f"wrong column count in {self.name}: {len(values)}")
        if self.row >= self.owner.max_rows:
            self.new_part()
        for col, value in enumerate(values):
            self.owner.write_cell(self, self.row, col, value)
        self.row += 1
        self.total += 1

    def finish(self):
        if self.sheet is not None:
            self.sheet.autofilter(0, 0, self.row - 1, len(self.columns) - 1)


class Workbook:
    def __init__(self, path, tmpdir, max_rows=MAX_ROWS):
        if not 2 <= max_rows <= MAX_ROWS:
            raise ValueError("invalid worksheet row limit")
        self.max_rows = max_rows
        self.wb = xlsxwriter.Workbook(path, {
            "constant_memory": True, "tmpdir": str(tmpdir),
            "strings_to_formulas": False, "strings_to_urls": False,
            "strings_to_numbers": False,
        })
        self.wb.use_zip64()
        self.header_format = self.wb.add_format({
            "bold": True, "bg_color": "#164D62", "font_color": "#FFFFFF",
            "text_wrap": True, "valign": "vcenter",
        })
        self.tables = {}

    def table(self, name, columns):
        if name not in self.tables:
            self.tables[name] = Table(self, name, columns)
        elif self.tables[name].columns != columns:
            raise ValueError(f"conflicting columns for {name}")
        return self.tables[name]

    def write_cell(self, table, row, col, value):
        # None = blank, zero / False remain present. Explicit strings are
        # never interpreted as formulas, links or numbers by XlsxWriter.
        if value is None:
            return
        if isinstance(value, bool):
            result = table.sheet.write_boolean(row, col, value)
        elif isinstance(value, int) and abs(value) <= 999_999_999_999_999:
            result = table.sheet.write_number(row, col, value)
        elif isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("non-finite numeric cell")
            result = table.sheet.write_number(row, col, value)
        else:
            if isinstance(value, (dict, list)):
                value = json_text(value)
            else:
                value = str(value)
            if len(value) > MAX_TEXT:
                # Preserve long data without silent truncation. Excel cells
                # reference the complete text split in an additional sheet.
                overflow = self.table("Long text", [
                    "sheet", "excel_row", "column", "part", "text",
                ])
                origin = table.sheet.name
                column = table.columns[col]
                for i, offset in enumerate(range(0, len(value), MAX_TEXT), 1):
                    overflow.append([origin, row + 1, column, i, value[offset:offset+MAX_TEXT]])
                value = f"[Full text in Long text: {origin}, row {row+1}, {column}]"
            result = table.sheet.write_string(row, col, value)
        if result != 0:
            raise ValueError(f"Excel write failed in {table.name}, row {row+1}: {result}")

    def close(self):
        for table in self.tables.values():
            table.finish()
        self.wb.close()


def field_values(row, field, kind, key="value"):
    return [f.get(key) for f in row["fields"]
            if f.get("name") == field and f.get("kind") == kind and f.get(key) is not None]


def one(values):
    return values[0] if values and all(v == values[0] for v in values) else None


def compact(row, observation):
    typed = row.get("typed") or {}
    # These projections are existing native decoder fields, not guessed
    # family/category names or bounding-box-derived parameter values.
    category_id = one(field_values(row, "m_builtinCategory", "integer"))
    explicit_type_ids = field_values(row, "m_type_id", "element_id", "id")
    type_id = one(explicit_type_ids)
    if not explicit_type_ids:
        type_id = one([typed[k] for k in ("type_id", "symbol_id", "level_type_id")
                       if typed.get(k) is not None])
    explicit_level_ids = field_values(row, "m_levelId", "element_id", "id")
    level_id = one(explicit_level_ids)
    if not explicit_level_ids:
        level_id = one([typed[k] for k in ("level_id", "base_level_id") if typed.get(k) is not None])
    type_id = type_id if isinstance(type_id, int) and type_id > 0 else None
    level_id = level_id if isinstance(level_id, int) and level_id > 0 else None
    material_names = list(dict.fromkeys(field_values(row, "m_type_material", "string")))
    return {
        "observation": observation,
        "class_name": row["class_name"],
        "category_id": id_text(category_id),
        "category": CATEGORY_NAMES.get(category_id),
        "family_name": one(field_values(row, "m_family_name", "string")),
        "type_name": one(field_values(row, "m_type_name", "string")),
        "type_id": id_text(type_id),
        "decoded_level_id": id_text(level_id),
        "decoded_level_source": one(field_values(row, "m_levelBindSource", "string"))
            or ("decoded_m_levelId" if explicit_level_ids and level_id is not None else None),
        "decoded_level_parameter": one(field_values(row, "m_level_parameter", "string")),
        "decoded_name": typed.get("name"),
        "materials": material_names,
        "parameter_count": len(row["parameters"]),
        "confidence": row["provenance"].get("confidence"),
    }


DECODED_COLS = [
    "observation", "element_id", "decoded_class", "builtin_category_id", "category_en",
    "family_name", "type_name", "type_id", "decoded_level_id", "decoded_level_source", "decoded_level_parameter", "decoded_name",
    "known_material_names", "parameter_count", "confidence", "source_stream",
    "source_offset", "decoder", "missing_required_fields", "warnings", "typed_projection",
]
PARAM_COLS = [
    "observation", "decoded_element_id", "parameter_id", "name", "kind",
    "storage_type", "scope", "source_element_id", "source_class", "ownership_check",
    "raw_value", "spec_type_id", "group_type_id", "si_value", "si_unit",
    "target_name", "target_family", "value_status",
]
MEASURE_COLS = [
    "observation", "decoded_element_id", "parameter_id", "name", "scope",
    "source_element_id", "raw_value", "si_value", "si_unit", "spec_type_id",
    "ownership_check",
]
ELEMENT_COLS = [
    "element_id", "unique_id", "native_class", "saved_level_id", "saved_level_name",
    "owner_view_id", "family_id", "owner_id", "created_phase_id",
    "demolished_phase_id", "design_option_id", "decoded_match_status",
    "observation", "decoded_class", "builtin_category_id", "category_en",
    "family_name", "type_name", "type_id", "decoded_level_id", "decoded_level_source", "decoded_level_parameter", "decoded_name",
    "known_material_names", "parameter_count", "confidence",
]


def decoded_rows(wb, db, path):
    decoded = wb.table("Decoded observations", DECODED_COLS)
    params = wb.table("Parameters", PARAM_COLS)
    measures = wb.table("Saved measurements", MEASURE_COLS)
    materials = wb.table("Material observations", [
        "observation", "decoded_element_id", "name", "source", "color_raw",
        "transparency_raw", "shininess_raw", "appearance_asset_id",
        "physical_asset_id", "thermal_asset_id",
    ])
    db.execute("CREATE TABLE decoded (id TEXT PRIMARY KEY, n INTEGER NOT NULL, meta TEXT NOT NULL)")
    db.execute("CREATE TABLE native (id TEXT PRIMARY KEY, n INTEGER NOT NULL)")
    for i, row in enumerate(array_rows(path), 1):
        element_id = id_text(row["id"])
        meta = compact(row, i)
        if element_id is not None:
            db.execute(
                "INSERT INTO decoded VALUES (?, 1, ?) ON CONFLICT(id) DO UPDATE SET n=n+1",
                (element_id, json_text(meta)),
            )
        typed = row.get("typed") or {}
        prov = row["provenance"]
        decoded.append([
            i, element_id, meta["class_name"], meta["category_id"], meta["category"],
            meta["family_name"], meta["type_name"], meta["type_id"],
            meta["decoded_level_id"], meta["decoded_level_source"], meta["decoded_level_parameter"],
            meta["decoded_name"], meta["materials"] or None,
            meta["parameter_count"], meta["confidence"], prov.get("source_stream"),
            prov.get("source_offset"), prov.get("decoder"),
            prov.get("missing_required_fields"), prov.get("warnings"), typed or None,
        ])
        for name in meta["materials"]:
            materials.append([i, element_id, name, "decoded_type_material_name"] + [None]*6)
        if row["class_name"] == "Material" and typed:
            materials.append([
                i, element_id, typed.get("name"), "typed_material_record",
                typed.get("color"), typed.get("transparency"), typed.get("shininess"),
                id_text(typed.get("appearance_asset_id")), id_text(typed.get("physical_asset_id")),
                id_text(typed.get("thermal_asset_id")),
            ])
        for p in row["parameters"]:
            source = id_text(p.get("source_element_id"))
            scope = p.get("level") if p.get("parameter_id") is not None else "unbound_carrier"
            if scope == "instance":
                ownership = "matches" if source is not None and source == element_id else "unresolved_or_mismatch"
            elif scope == "type":
                ownership = ("matches_decoded_type" if source is not None and source == meta["type_id"]
                             else "native_reader_type_scope_not_independently_matched")
            else:
                ownership = "unbound_or_unknown"
            raw = p.get("value")
            if p.get("storage_type") == "ElementId":
                raw = id_text(raw)
            value_status = "saved" if raw is not None else "unavailable"
            params.append([
                i, element_id, id_text(p.get("parameter_id")), p.get("name"), p.get("kind"),
                p.get("storage_type"), scope, source, p.get("source_class"), ownership,
                raw, p.get("spec_type_id"), p.get("group_type_id"),
                p.get("si_value"), p.get("si_unit"), p.get("target_name"),
                p.get("target_family"), value_status,
            ])
            if p.get("si_value") is not None and p.get("si_unit") is not None:
                measures.append([
                    i, element_id, id_text(p.get("parameter_id")), p.get("name"), scope,
                    source, raw, p["si_value"], p["si_unit"], p.get("spec_type_id"), ownership,
                ])
    db.commit()


def unique_meta(db, element_id):
    if element_id is None:
        return None, "not_decoded"
    rec = db.execute("SELECT n, meta FROM decoded WHERE id=?", (element_id,)).fetchone()
    if rec is None:
        return None, "not_decoded"
    if rec[0] != 1:
        return None, "ambiguous_decoded_observations"
    return json.loads(rec[1]), "one_decoded_observation"


def saved_rows(wb, db, path):
    native = wb.table("Elements", ELEMENT_COLS)
    statuses = Counter()
    # Guard both identity axes. Native saved IDs are expected to be unique,
    # but if corrupt/duplicate, preserve rows and withhold the merge.
    for saved in array_rows(path):
        eid = id_text(saved["id"])
        db.execute("INSERT INTO native VALUES (?,1) ON CONFLICT(id) DO UPDATE SET n=n+1", (eid,))
    db.commit()
    for saved in array_rows(path):
        eid = id_text(saved["id"])
        n = db.execute("SELECT n FROM native WHERE id=?", (eid,)).fetchone()[0]
        meta, status = unique_meta(db, eid) if n == 1 else (None, "ambiguous_native_id")
        statuses[status] += 1
        meta = meta or {}
        level_id = id_text(saved.get("level_id"))
        level_meta, _ = unique_meta(db, level_id)
        level_count = db.execute("SELECT n FROM native WHERE id=?", (level_id,)).fetchone()
        level_name = (level_meta.get("decoded_name") if level_meta
                      and level_count == (1,) and level_meta.get("class_name") == "Level" else None)
        native.append([
            eid, saved["unique_id"], saved["class_name"], level_id, level_name,
            id_text(saved.get("owner_view_id")), id_text(saved.get("family_id")),
            id_text(saved.get("owner_id")), id_text(saved.get("created_phase_id")),
            id_text(saved.get("demolished_phase_id")), id_text(saved.get("design_option_id")),
            status, meta.get("observation"), meta.get("class_name"),
            meta.get("category_id"), meta.get("category"), meta.get("family_name"),
            meta.get("type_name"), meta.get("type_id"), meta.get("decoded_level_id"),
            meta.get("decoded_level_source"), meta.get("decoded_level_parameter"), meta.get("decoded_name"), meta.get("materials") or None,
            meta.get("parameter_count"), meta.get("confidence"),
        ])
    unlinked = wb.table("Unlinked decoded IDs", ["element_id", "decoded_observation_count", "status"])
    for eid, count in db.execute(
        "SELECT decoded.id, decoded.n FROM decoded LEFT JOIN native ON native.id=decoded.id "
        "WHERE native.id IS NULL OR native.n != 1 OR decoded.n != 1 ORDER BY decoded.id"
    ):
        unlinked.append([eid, count, "no_unique_native_and_decoded_id_join"])
    return statuses


def view_rows(wb, path, summary):
    views = wb.table("Views", [
        "view_id", "class", "kind", "name", "description", "scale_reciprocal",
        "template_id", "is_template", "sheet_number",
    ])
    schedules = wb.table("Authored schedule catalog", [
        "schedule_view_id", "name", "description", "template_id", "is_template", "contents_status",
    ])
    sheets = wb.table("Sheets", ["sheet_id", "number", "name", "date", "issue_date", "parameters_raw"])
    viewports = wb.table("Viewports", [
        "viewport_id", "sheet_id", "view_id", "detail_number", "scale_reciprocal",
        "orientation", "offset_sheet_ft", "crop_center_sheet_ft",
    ])
    version = None
    for key, row in report_rows(path, {"views", "sheets", "viewports"}):
        if key == "schema_version":
            version = row
            if version != 1:
                raise ValueError(f"unsupported view catalog schema {version!r}")
        elif key == "views":
            views.append([
                id_text(row["id"]), row["class"], row["kind"], row["name"],
                row.get("description"), row.get("scale"), id_text(row.get("template_id")),
                row.get("is_template"), row.get("sheet_number"),
            ])
            if row["kind"] == "schedule":
                schedules.append([
                    id_text(row["id"]), row["name"], row.get("description"),
                    id_text(row.get("template_id")), row.get("is_template"),
                    "catalog_only; authored columns, filters and rows unavailable",
                ])
        elif key == "sheets":
            sheets.append([
                id_text(row["id"]), row["number"], row["name"], row.get("date"),
                row.get("issue_date"), row.get("parameters"),
            ])
        elif key == "viewports":
            viewports.append([
                id_text(row["id"]), id_text(row.get("sheet_id")), id_text(row.get("view_id")),
                id_text(row.get("detail_number")), row.get("scale"), row.get("orientation"),
                row.get("offset"), row.get("center"),
            ])
        elif key in {"source_release", "layout_release", "source_units", "diagnostics", "limitations"}:
            summary.append([f"view_catalog.{key}", row])
    if version != 1:
        raise ValueError("missing view catalog schema_version")


def takeoff_rows(wb, path, summary):
    qto = wb.table("IFC quantities", [
        "element_id", "ifc_global_id", "ifc_class", "qto_set", "quantity_name",
        "value", "unit", "source", "status", "geometry_source", "bbox_approximation",
    ])
    review = wb.table("Quantity review only", [
        "element_id", "ifc_global_id", "ifc_class", "qto_set", "candidate_for",
        "method", "value", "unit", "source", "review_required", "conflicting",
    ])
    evidence = wb.table("Quantity recovery evidence", [
        "element_id", "ifc_global_id", "ifc_class", "qto_set", "field", "value",
        "unit", "method", "status",
    ])
    diagnostics = wb.table("Quantity diagnostics", [
        "element_id", "ifc_global_id", "ifc_class", "name", "value", "unit", "source",
    ])
    version = None
    for key, item in report_rows(path, {"elements", "recovered_quantities", "supplemental_review_quantities"}):
        if key == "schema_version":
            version = item
            if type(version) is not int or version not in (3, 4):
                raise ValueError(f"unsupported takeoff report schema {version!r}; expected 3 or 4")
        elif key == "elements":
            ident = [id_text(item.get("element_id")), item.get("ifc_global_id"), item["ifc_class"]]
            qto_set = QTO_SETS.get(item["ifc_class"])
            if qto_set is None:
                raise ValueError(f"unknown takeoff profile {item['ifc_class']!r}")
            for field, quantity in item["quantities"].items():
                qto.append(ident + [qto_set, field, quantity["value"], quantity["unit"],
                                   quantity["source"], "exported", item.get("geometry_source"),
                                   item.get("bounding_box_approximation")])
            for field in item["missing_fields"]:
                qto.append(ident + [qto_set, field, None, None, None, "missing",
                                   item.get("geometry_source"), item.get("bounding_box_approximation")])
            for candidate in item["review_alternatives"]:
                quantity = candidate["quantity"]
                review.append(ident + [qto_set, candidate["candidate_for"], candidate["name"],
                                      quantity["value"], quantity["unit"], quantity["source"],
                                      True, candidate["candidate_for"] in item.get("conflicting_fields", [])])
            for field, quantity in item.get("diagnostics", {}).items():
                diagnostics.append(ident + [field, quantity["value"], quantity["unit"], quantity["source"]])
        elif key in {"recovered_quantities", "supplemental_review_quantities"}:
            status = ("exported_recovery_provenance_not_additional_value" if key == "recovered_quantities"
                      else "supplemental_review_only_not_ifc_qto")
            evidence.append([
                id_text(item["element_id"]), item["ifc_global_id"], item["ifc_class"],
                item["qto_set"], item["field"], item["value"], item["unit"], item["method"], status,
            ])
        elif key in {"basis", "quantity_source", "coverage_by_class", "native_dimension_parameter_read"}:
            summary.append([f"takeoff.{key}", item])
    if type(version) is not int or version not in (3, 4):
        raise ValueError("missing or unsupported takeoff schema_version")



# The upstream generated schedules are useful but distinct from authored
# Revit schedule views. Read their RFC 4180 CSV contract without guessing
# types for descriptive text or converting IDs to Excel numbers.
GENERATED_SCHEDULE_COLUMNS = {
    "elements": [
        "revit_element_id", "ifc_type", "predefined_type", "name", "level",
        "level_elevation_m", "material", "x_m", "y_m", "z_m",
        "rotation_deg", "width_m", "depth_m", "height_m", "host_revit_element_id",
        "body_source", "profile_resolved",
    ],
    "rooms": [
        "revit_element_id", "number", "name", "level", "level_elevation_m",
        "area_m2", "body_source", "space_kind",
    ],
}


def generated_schedule_rows(wb, path, kind):
    columns = GENERATED_SCHEDULE_COLUMNS[kind]
    name = "Generated element schedule" if kind == "elements" else "Generated room schedule"
    table = wb.table(name, columns)
    with path.open(encoding="utf-8-sig", newline="") as fp:
        reader = csv.reader(fp, strict=True)
        if next(reader, None) != columns:
            raise ValueError(f"unexpected generated {kind} schedule CSV columns")
        for row in reader:
            if len(row) != len(columns):
                raise ValueError(f"wrong generated {kind} schedule CSV column count")
            converted = []
            for header, value in zip(columns, row):
                if not value:
                    value = None
                elif header.endswith(("_m", "_m2", "_deg")):
                    value = float(value)
                elif header == "profile_resolved":
                    if value not in ("true", "false"):
                        raise ValueError("unexpected generated schedule profile flag")
                    value = value == "true"
                converted.append(value)
            table.append(converted)
    return table.total


def binary(name, directory):
    if directory:
        for suffix in ("", ".exe"):
            path = directory / (name + suffix)
            if path.is_file():
                return str(path.resolve())
        raise FileNotFoundError(f"{name} not found in {directory}")
    path = shutil.which(name)
    if path is None:
        raise FileNotFoundError(f"{name} not found on PATH; use --bin-dir")
    return path


def run_native(name, args, work, binaries, log, summary, extension="json"):
    executable = binary(name, binaries)
    stdout_path = work / f"{name}-{len(list(work.glob(name + '-*.' + extension)))}.{extension}"
    # Log files are local to a private temporary directory; all native warnings
    # are surfaced in the workbook, instead of silently claiming completeness.
    stderr_path = stdout_path.with_suffix(".stderr")
    with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
        proc = subprocess.run([executable, *map(str, args)], stdout=out, stderr=err, check=False)
    diagnostic_count = 0
    with stderr_path.open(encoding="utf-8", errors="replace") as fp:
        for line in fp:
            if line.strip():
                log.append([name, line.rstrip("\r\n")])
                diagnostic_count += 1
    summary.append([f"{stdout_path.stem}.exit_status", proc.returncode])
    summary.append([f"{stdout_path.stem}.diagnostic_lines", diagnostic_count])
    if proc.returncode:
        with stderr_path.open("rb") as fp:
            fp.seek(max(0, stderr_path.stat().st_size - 2000))
            detail = fp.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{name} failed (exit {proc.returncode}); {detail}")
    return stdout_path


def build(args):
    source = args.input.resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != ".rvt":
        raise ValueError("input must be a .rvt project file")
    output = args.output or args.input.with_suffix(".xlsx")
    output = output.absolute()
    if output.suffix.lower() != ".xlsx":
        raise ValueError("output must end in .xlsx")
    if os.path.lexists(output):
        raise FileExistsError(f"refusing to overwrite existing output: {output}")
    if args.phase and not (args.takeoff or args.recover_quantities or args.generated_schedules):
        raise ValueError("--phase requires optional takeoff or generated schedules")
    stat_before = source.stat()
    with tempfile.TemporaryDirectory(prefix=".rvt-excel-", dir=output.parent) as tmp:
        work = Path(tmp)
        target = work / "workbook.xlsx"
        wb = Workbook(target, work)
        db = sqlite3.connect(work / "identity.sqlite")
        try:
            summary = wb.table("Read me", ["item", "detail"])
            log = wb.table("Reader messages", ["reader", "detail"])
            for key, value in [
                ("workbook_schema_version", SCHEMA_VERSION),
                ("source_file", source.name),
                ("method", "native RVT CLI read; no Revit application required"),
                ("missing", "Blank means unavailable or not applicable; never an inferred zero."),
                ("coverage", "Native saved-element list may be partial; inspect reader messages. Decoded parameters cover only production-decoded elements, not every saved element."),
                ("scope", "Parameters retain native reader instance/type scope and source-element identity; unbound value carriers are not attached to an assumed host."),
                ("units", "Raw measurements are in Revit internal units. SI values/units only when provided by the native decoder (m, m2, m3, rad). No unit guessing."),
                ("category", "English lookup from native built-in category ID; unknown categories are blank."),
                ("materials", "Material names/records only where decoded; not a layer-by-layer takeoff or material quantity report."),
                ("schedule", "Authored schedule catalog is view metadata; actual authored table rows, filters, fields and grouping are not extracted."),
                ("generated_schedules", "Optional standalone schedules from rvt-schedule: exporter-selected elements/rooms, material/level names and measured dimensions where available; not native Revit-authored rows. CSV dimensions are rounded to 4 decimals. They retain upstream CSV text neutralisation."),
                ("precision", "IDs are text to preserve 64-bit values. Numeric measurement cells are ordinary Excel numbers (15 significant digits). Long text is split losslessly into Long text."),
                ("join", "Elements joins only unique native and decoded IDs. All decoded observations, including duplicates and unkeyed records, remain visible."),
                ("ifc_quantities", "Opt-in only; exported Qto, missing fields, recovery provenance and review-only evidence remain separate. Never sum review alternatives."),
                ("phase", args.phase or "native inventory all phases; optional IFC takeoff and generated schedules use exporter default phase"),
            ]:
                summary.append([key, value])
            limits = ["--large-model"] if args.large_model else []
            decoded = run_native("rvt-elements", [source, *limits], work, args.bin_dir, log, summary)
            saved = run_native("rvt-elements", [source, "--all", *limits], work, args.bin_dir, log, summary)
            decoded_rows(wb, db, decoded)
            statuses = saved_rows(wb, db, saved)
            summary.append(["identity_join_counts", dict(statuses)])
            if not args.skip_views:
                catalog = run_native("rvt-views", [source, "--versioned", *limits], work, args.bin_dir, log, summary)
                view_rows(wb, catalog, summary)
            else:
                summary.append(["view_catalog", "not requested"])
            if args.takeoff or args.recover_quantities:
                sidecar = work / "takeoff.json"
                options = [source, "-o", work / "temporary.ifc", "--mode", "geometry",
                           "--revit-property-sets", "--takeoff-report", sidecar, *limits]
                if args.recover_quantities:
                    options.append("--recover-quantities")
                if args.phase:
                    options.extend(["--phase", args.phase])
                run_native("rvt-ifc", options, work, args.bin_dir, log, summary)
                takeoff_rows(wb, sidecar, summary)
            else:
                summary.append(["takeoff", "not requested (no IFC conversion)"])
            if args.generated_schedules:
                for kind in ("elements", "rooms"):
                    options = [source, "--schedule", kind, "--metric", "-o", "-"]
                    if args.phase:
                        options.extend(["--phase", args.phase])
                    schedule = run_native("rvt-schedule", options, work, args.bin_dir, log, summary, extension="csv")
                    generated_schedule_rows(wb, schedule, kind)
                if args.large_model:
                    summary.append(["generated_schedule.reader_limits", "rvt-schedule does not support --large-model; native default limits apply"])
            else:
                summary.append(["generated_schedules.status", "not requested"])
            for name, table in list(wb.tables.items()):
                if name != "Read me":
                    summary.append([f"rows.{name}", table.total])
            stat_after = source.stat()
            if (stat_before.st_size, stat_before.st_mtime_ns, stat_before.st_ino) != (
                stat_after.st_size, stat_after.st_mtime_ns, stat_after.st_ino
            ):
                raise RuntimeError("source changed during extraction; rerun with stable RVT bytes")
        finally:
            db.close()
            wb.close()
        # Workbook was completed before publishing. An exclusive same-volume
        # hard link prevents an existing destination/symlink overwrite race.
        os.link(target, output)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="new .xlsx file (default: <input>.xlsx)")
    parser.add_argument("--bin-dir", type=Path, help="directory containing the rvt-rs CLIs; default PATH")
    parser.add_argument("--large-model", action="store_true", help="use native large-model reader limits")
    parser.add_argument("--skip-views", action="store_true", help="skip native views/sheets/schedule metadata")
    parser.add_argument("--takeoff", action="store_true", help="include standard IFC quantities and review evidence from a temporary same-file conversion")
    parser.add_argument("--recover-quantities", action="store_true", help="include opt-in verified M10 quantity recovery; implies --takeoff")
    parser.add_argument("--generated-schedules", action="store_true",
                        help="include separate exporter-generated element/room schedules with metric dimensions and known level/material names")
    parser.add_argument("--phase", help="phase for optional IFC takeoff/generated schedules only (name or ID)")
    args = parser.parse_args(argv)
    try:
        output = build(args)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, sqlite3.Error, xlsxwriter.exceptions.XlsxWriterException) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
