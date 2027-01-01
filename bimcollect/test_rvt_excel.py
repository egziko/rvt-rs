# SPDX-License-Identifier: Apache-2.0
"""Independent XLSX reader checks and CLI contract tests."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import openpyxl

from rvt_excel import (
    CATEGORY_NAMES, QTO_SETS, JsonStream, Workbook, MAX_TEXT, compact,
    array_rows, report_rows, decoded_rows, saved_rows, view_rows, takeoff_rows,
    generated_schedule_rows, GENERATED_SCHEDULE_COLUMNS,
)
import sqlite3

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "rvt_excel.py"
HUGE_ID = 987654321012345678
LONG_TEXT = "🧱" * (MAX_TEXT + 100)


def decoded(element_id, cls="Door", fields=None, typed=None, parameters=None):
    return {
        "id": element_id, "class_name": cls, "byte_range": {"start": 1, "end": 8},
        "fields": fields or [], "typed": typed or {},
        "parameters": parameters or [],
        "provenance": {
            "source_stream": "Partitions/1", "source_offset": 42, "decoder": "test",
            "confidence": 0.8, "missing_required_fields": [], "warnings": [],
        },
    }


def saved(element_id, cls="FamilyInstance", **kw):
    return {"id": element_id, "unique_id": f"uuid-{element_id}", "class_name": cls, **kw}


def parameter(parameter_id, name, value, *, scope="instance", source=7, unit=None, si=None,
              storage="Double"):
    return {
        "parameter_id": parameter_id, "name": name, "kind": "built_in",
        "storage_type": storage, "spec_type_id": "demo:spec-1.0.0",
        "group_type_id": None, "value": value, "si_value": si,
        "si_unit": unit, "target_name": None, "target_family": None,
        "level": scope, "source_element_id": source, "source_class": "FamilySymbol" if scope == "type" else "FamilyInstance",
    }


def field(name, kind, value):
    return {"name": name, "kind": kind, "id" if kind == "element_id" else "value": value}


def rows(book, sheet):
    data = list(book[sheet].values)
    return [dict(zip(data[0], row)) for row in data[1:]]


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class JsonStreamTests(unittest.TestCase):
    def test_takeoff_v4_room_actual_and_missing_names(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            wb = Workbook(p/"room.xlsx",p)
            summary = wb.table("Read me", ["item", "detail"])
            report = dump(p/"qto.json", {
                "schema_version":4, "elements":[{
                    "ifc_class":"IFCSPACE", "element_id":"17", "ifc_global_id":"room-guid",
                    "quantities":{"GrossFloorArea":{"value":20.,"unit":"m2","source":"exported_ifc_qto"}},
                    "missing_fields":["NetFloorArea"], "review_alternatives":[],
                    "conflicting_fields":[], "diagnostics":{},
                }]})
            takeoff_rows(wb,report,summary)
            wb.close()
            book = openpyxl.load_workbook(p/"room.xlsx",read_only=True)
            try:
                actual=rows(book,"IFC quantities")
                self.assertEqual([(r["quantity_name"],r["value"],r["status"]) for r in actual],
                                 [("GrossFloorArea",20.,"exported"),("NetFloorArea",None,"missing")])
            finally:
                book.close()

    def test_chunk_boundaries(self):
        sample = [{"integer": HUGE_ID, "number": -1.2e-20, "text": "🧱" * 1000},
                  12345, -2.45e100, True, None, "text"]
        for chunk in (1, 2, 7, 64, 1024):
            reader = JsonStream(io.StringIO(json.dumps(sample, ensure_ascii=False)), chunk)
            self.assertEqual(list(reader.array()), sample)
            reader.finish()

    def test_report_and_errors(self):
        r = JsonStream(io.StringIO('{"schema_version":3,"elements":[{},{"id":11}],"basis":"x"}'), 2)
        self.assertEqual(list(r.report({"elements"})),
                         [("schema_version", 3), ("elements", {}), ("elements", {"id": 11}), ("basis", "x")])
        r.finish()
        for bad in ('[1,]', '[1]extra', '[1e]', '[{}', '[1 2]', '[]x'):
            with self.assertRaises(ValueError):
                r = JsonStream(io.StringIO(bad), 2)
                list(r.array())
                r.finish()
        with self.assertRaises(ValueError):
            r = JsonStream(io.StringIO('{"x":1,"x":2}'), 1)
            list(r.report(set()))


class ExcelTests(unittest.TestCase):
    def test_native_identity_and_quantities(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            a = decoded(7, fields=[
                field("m_builtinCategory", "integer", -2000023),
                field("m_family_name", "string", "=HYPERLINK(\"https://evil.invalid\")"),
                field("m_type_name", "string", "Tête de porte"),
                field("m_type_id", "element_id", 22),
                field("m_type_material", "string", "Steel"),
            ], typed={"level_id": 40, "symbol_id": 22}, parameters=[
                parameter(-1001301, "Width", 3, scope="type", source=22, unit="m", si=0.9144),
                parameter(-1001300, "Height", 0, unit="m", si=0),
                parameter(400, "=Danger", "=1+1", storage="String"),
                parameter(401, "Reference", HUGE_ID, storage="ElementId"),
                parameter(402, "Long", LONG_TEXT, storage="String"),
                parameter(403, "Yes/No", False, storage="Integer"),
                {"name": None, "source_class": "APropertyInteger", "kind": "integer", "value": 0},
            ])
            decoded_file = dump(p/"decoded.json", [
                a, decoded(40, "Level", typed={"name": "Ground"}),
                decoded(9), decoded(9), decoded(11), decoded(None),
                decoded(13, "Material", typed={"name": "Concrete", "color": 123}),
                decoded(15),
            ])
            saved_file = dump(p/"saved.json", [
                saved(7, level_id=40, family_id=21, owner_view_id=5), saved(9),
                saved(40, "Level"), saved(HUGE_ID), saved(13, "MaterialElem"),
                saved(15), saved(15),
            ])
            wb = Workbook(p/"test.xlsx", p)
            summary = wb.table("Read me", ["item", "detail"])
            db = sqlite3.connect(":memory:")
            decoded_rows(wb, db, decoded_file)
            statuses = saved_rows(wb, db, saved_file)
            self.assertEqual(statuses["ambiguous_decoded_observations"], 1)
            self.assertEqual(statuses["ambiguous_native_id"], 2)
            report = dump(p/"qto.json", {
                "schema_version": 3, "basis": "test", "elements": [{
                    "element_id": "7", "ifc_global_id": "guid-7", "ifc_class": "IFCDOOR",
                    "geometry_source": "native", "bounding_box_approximation": False,
                    "quantities": {"Width": {"value": 0.9144, "unit": "m", "source": "exporter"}},
                    "missing_fields": ["Height"],
                    "review_alternatives": [{"name": "review_only", "candidate_for": "Height",
                                             "quantity": {"value": 2, "unit": "m", "source": "native"},
                                             "review_required": True}],
                    "conflicting_fields": ["Height"],
                    "diagnostics": {"bad": {"value": 1, "unit": "m", "source": "math"}},
                }],
                "recovered_quantities": [{
                    "element_id": "7", "ifc_global_id": "guid-7", "ifc_class": "IFCDOOR",
                    "qto_set": "Qto_DoorBaseQuantities", "field": "Width",
                    "value": 0.9144, "unit": "m", "method": "native",
                }],
            })
            takeoff_rows(wb, report, summary)
            view_rows(wb, dump(p/"views.json", {
                "schema_version": 1, "views": [{"id": HUGE_ID, "class": "DBViewSchedule",
                    "kind": "schedule", "name": "Schedule", "is_template": False}],
                "sheets": [], "viewports": [], "diagnostics": {"view_count": 1},
            }), summary)
            db.close()
            wb.close()
            book = openpyxl.load_workbook(p/"test.xlsx", read_only=True)
            try:
                element_rows = rows(book, "Elements")
                by_id = {r["element_id"]: r for r in element_rows}
                self.assertEqual(by_id[str(HUGE_ID)]["element_id"], str(HUGE_ID))
                self.assertEqual(by_id["7"]["category_en"], "Doors")
                self.assertEqual(by_id["7"]["saved_level_name"], "Ground")
                self.assertEqual(by_id["7"]["family_name"], '=HYPERLINK("https://evil.invalid")')
                self.assertEqual(by_id["9"]["decoded_match_status"], "ambiguous_decoded_observations")
                self.assertIsNone(by_id["9"]["decoded_class"])
                self.assertEqual(by_id["15"]["decoded_match_status"], "ambiguous_native_id")
                cell = list(book["Elements"].iter_rows())[1][16]
                self.assertEqual(cell.data_type, "s")
                records = rows(book, "Parameters")
                self.assertEqual(records[0]["scope"], "type")
                self.assertEqual(records[0]["ownership_check"], "matches_decoded_type")
                self.assertEqual(records[1]["si_value"], 0)
                self.assertEqual(records[2]["raw_value"], "=1+1")
                self.assertEqual(records[3]["raw_value"], str(HUGE_ID))
                self.assertIs(records[5]["raw_value"], False)
                self.assertEqual(records[6]["scope"], "unbound_carrier")
                long_rows = rows(book, "Long text")
                self.assertEqual("".join(r["text"] for r in long_rows), LONG_TEXT)
                self.assertEqual(len(rows(book, "Saved measurements")), 2)
                qto_rows = rows(book, "IFC quantities")
                self.assertEqual(qto_rows[0]["qto_set"], "Qto_DoorBaseQuantities")
                self.assertEqual(qto_rows[0]["value"], 0.9144)
                self.assertEqual(qto_rows[1]["status"], "missing")
                self.assertIsNone(qto_rows[1]["value"])
                review = rows(book, "Quantity review only")[0]
                self.assertTrue(review["review_required"])
                self.assertTrue(review["conflicting"])
                self.assertEqual(rows(book, "Authored schedule catalog")[0]["schedule_view_id"], str(HUGE_ID))
                self.assertIn("catalog_only", rows(book, "Authored schedule catalog")[0]["contents_status"])
            finally:
                book.close()

    def test_row_split_formula_and_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            wb = Workbook(p/"split.xlsx", p, max_rows=3)
            table = wb.table("Test", ["text", "number"])
            for i in range(5):
                table.append(["=1+1" if i == 0 else f"row{i}", i])
            wb.close()
            book = openpyxl.load_workbook(p/"split.xlsx", read_only=True)
            try:
                self.assertEqual(book.sheetnames, ["Test", "Test_2", "Test_3"])
                self.assertEqual([len(rows(book, name)) for name in book.sheetnames], [2, 2, 1])
                self.assertEqual(book["Test"]["A2"].data_type, "s")
                self.assertEqual(book["Test"]["B2"].value, 0)
            finally:
                book.close()

    def test_generated_schedules_are_typed_and_separate(self):
        import csv
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            wb = Workbook(p/"generated.xlsx", p)
            for kind, values in [
                ("elements", [str(HUGE_ID), "IFCDOOR", "", "=formula", "Ground", "0", "Wood",
                              "", "", "2.5", "0", "1", "0.2", "2.1", "42", "native", "true"]),
                ("rooms", ["3", "001", "Room", "Ground", "0", "12.5", "native", "room"]),
            ]:
                path = p/f"{kind}.csv"
                with path.open("w", encoding="utf-8-sig", newline="") as fp:
                    writer = csv.writer(fp)
                    writer.writerow(GENERATED_SCHEDULE_COLUMNS[kind])
                    writer.writerow(values)
                self.assertEqual(generated_schedule_rows(wb, path, kind), 1)
            wb.close()
            book = openpyxl.load_workbook(p/"generated.xlsx", read_only=True)
            try:
                element = rows(book, "Generated element schedule")[0]
                self.assertEqual(element["revit_element_id"], str(HUGE_ID))
                self.assertEqual(element["name"], "=formula")
                self.assertEqual(book["Generated element schedule"]["D2"].data_type, "s")
                self.assertEqual(element["level_elevation_m"], 0)
                self.assertIs(element["profile_resolved"], True)
                room = rows(book, "Generated room schedule")[0]
                self.assertEqual(room["number"], "001")
                self.assertEqual(room["area_m2"], 12.5)
                self.assertNotIn("Authored schedule catalog", book.sheetnames)
            finally:
                book.close()

    def test_conflicting_type_no_fallback(self):
        row = decoded(7, fields=[field("m_type_id", "element_id", 1), field("m_type_id", "element_id", 2)],
                      typed={"symbol_id": 3})
        self.assertIsNone(compact(row, 1)["type_id"])

    def test_source_maps_match_rust(self):
        root = HERE.parent
        category_path = root/"src/research/partition_element_records.rs"
        takeoff_path = root/"src/ifc/bimcollect_takeoff.rs"
        if not category_path.exists():
            self.skipTest("source map parity only in actual repo")
        import re
        source = category_path.read_text()
        body = source.split("pub const BUILTIN_CATEGORY_NAMES:", 1)[1].split("];", 1)[0]
        expected = {int(n.replace("_", "")): label for n, label in re.findall(r'\((-\d[\d_]*), "([^"]+)"\)', body)}
        self.assertEqual(CATEGORY_NAMES, expected)
        for label in QTO_SETS.values():
            self.assertIn(f'"{label}"', takeoff_path.read_text())


@unittest.skipIf(sys.platform == "win32", "fake executable fixtures are POSIX scripts")
class CliTests(unittest.TestCase):
    def fake(self, p, name, body):
        path = p/name
        path.write_text("#!"+sys.executable+"\nimport json, sys\nfrom pathlib import Path\n"+body)
        path.chmod(0o700)

    def test_cli_no_ifc_required_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            model = p/"source.rvt"
            model.write_bytes(b"fake model bytes for CLI contract test")
            self.fake(p, "rvt-elements",
                      "print(json.dumps("+repr([saved(7)])+" if '--all' in sys.argv else "+repr([decoded(7)])+"))\n")
            self.fake(p, "rvt-views", "print(json.dumps({'schema_version':1,'views':[],'sheets':[],'viewports':[]}))\n")
            cmd = [sys.executable, str(SCRIPT), str(model), "--bin-dir", str(p)]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            output = p/"source.xlsx"
            old = output.read_bytes()
            book = openpyxl.load_workbook(output, read_only=True)
            try:
                self.assertEqual(rows(book, "Elements")[0]["element_id"], "7")
                self.assertNotIn("IFC quantities", book.sheetnames)
            finally:
                book.close()
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(output.read_bytes(), old)
            self.assertEqual(model.read_bytes(), b"fake model bytes for CLI contract test")

    def test_failed_reader_creates_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            model = p/"source.rvt"
            model.write_bytes(b"fake")
            self.fake(p, "rvt-elements", "print('failed native read',file=sys.stderr)\nsys.exit(3)\n")
            proc = subprocess.run([sys.executable, str(SCRIPT), str(model), "--bin-dir", str(p)],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("failed native read", proc.stderr)
            self.assertFalse((p/"source.xlsx").exists())
            self.assertFalse(list(p.glob(".rvt-excel-*")))


if __name__ == "__main__":
    unittest.main()
