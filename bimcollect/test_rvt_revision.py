# SPDX-License-Identifier: Apache-2.0
import contextlib
from decimal import Decimal
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import openpyxl

from rvt_excel import Workbook
from rvt_revision import Index, compare, decimal_difference, main, quantity_map, valid_id, valid_uid


def uid(n):
    return f"12345678-1234-1234-1234-123456789abc-{n:08x}"


def guid(n):
    return "0" + str(n).zfill(21)


def native(eid, token, cls="SWall", **kwargs):
    return dict(id=eid, unique_id=uid(token), class_name=cls, **kwargs)


def param(pid, source, value, *, level="instance", kind="built_in", storage="Double", source_class="SWall"):
    return dict(parameter_id=pid, name=f"P{pid}", kind=kind, level=level, source_element_id=source,
                source_class=source_class, value=value, storage_type=storage,
                si_value=value if storage == "Double" else None,
                si_unit="m" if storage == "Double" else None,
                spec_type_id="length" if storage == "Double" else None)


def decoded(eid, *, name="Wall", level=None, type_id=None, parameters=(), **typed):
    fields = [dict(name="m_builtinCategory", kind="integer", value=-2000011),
              dict(name="m_family_name", kind="string", value="Basic Wall"),
              dict(name="m_type_name", kind="string", value=name)]
    if type_id:
        fields.append(dict(name="m_type_id", kind="element_id", id=type_id))
    body = dict(typed)
    if level:
        body["base_level_id"] = level
    return dict(id=eid, class_name="Wall", parameters=list(parameters), fields=fields,
                provenance={"confidence": 1.0}, typed=body)


def q(value, unit="m", source="exported_ifc_qto"):
    return dict(value=value, unit=unit, source=source)


def takeoff_row(eid, token, quantities=None, missing=(), cls="IFCWALL", **kwargs):
    return dict(element_id=str(eid), ifc_global_id=guid(token), ifc_class=cls,
                quantities=quantities or {}, missing_fields=list(missing),
                review_alternatives=[{"candidate_for": "Length", "quantity": q(999)}],
                geometry_source="saved_mesh", bounding_box_approximation=False, **kwargs)


def sheet_rows(wb, name):
    r = iter(wb[name].values)
    header = next(r)
    return [dict(zip(header, vals)) for vals in r]


class RevisionFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = sqlite3.connect(self.root / "index.sqlite")
        self.index = Index(self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def load(self, side, n, d, qrows, complete=True, schema_version=3):
        native_file = self.root / f"{side}-native.json"
        decoded_file = self.root / f"{side}-decoded.json"
        qto_file = self.root / f"{side}-qto.json"
        native_file.write_text(json.dumps(n))
        decoded_file.write_text(json.dumps(d))
        qto_file.write_text(json.dumps({"schema_version": schema_version, "elements": qrows,
                                        "recovered_quantities": [], "supplemental_review_quantities": []}))
        self.index.load(side, native_file, decoded_file, qto_file, complete)

    def readback(self):
        output = self.root / "comparison.xlsx"
        wb = Workbook(output, self.root)
        status, qty, params = compare(self.index, wb)
        wb.close()
        return status, qty, params, openpyxl.load_workbook(output, read_only=True, data_only=False)

    def test_v4_room_floor_qto_comparison_only_exact_names(self):
        for side, qty, schema in [(0,20.,3),(1,22.,4)]:
            self.load(side,[native(17,1,"Room")],[decoded(17)],[
                takeoff_row(17,1,{"GrossFloorArea":q(qty,"m2")},
                            missing=["NetArea" if schema==3 else "NetFloorArea"],
                            cls="IFCSPACE")], schema_version=schema)
        _,_,_,wb=self.readback()
        try:
            qtos={r["quantity"]:r for r in sheet_rows(wb,"IFC quantity comparison")}
            self.assertEqual(qtos["GrossFloorArea"]["delta_si"],2.)
            self.assertIsNone(qtos["NetFloorArea"]["delta_si"])
            self.assertIsNone(qtos["NetArea"]["delta_si"])
        finally:
            wb.close()

    def test_exact_uid_not_local_id_and_missing_quantities(self):
        big_before, big_after = 9_007_199_254_740_993, 9_007_199_254_740_999
        self.load(0, [native(big_before,1,level_id=10), native(10,10,"Level"), native(300,30,"BasicWallType"),
                      native(999,3)],
                  [decoded(big_before, level=10, type_id=300, name="old", unconnected_height_feet=8,
                           parameters=[param(-1,big_before,1), param(-2,big_before,10,storage="ElementId"),
                                       param(-4,300,1,level="type",source_class="BasicWallType")])],
                  [takeoff_row(big_before,1,{"Length":q(2),"Width":q(0),"GrossSideArea":q(5,"m2")},
                               missing=["NetVolume"]), takeoff_row(999,3,{"Length":q(1)})])
        self.load(1, [native(big_after,1,level_id=20), native(20,10,"Level"), native(400,30,"BasicWallType"),
                      native(999,2)],
                  [decoded(big_after, level=20,type_id=400,name="=SUM(1,1)",unconnected_height_feet=10,
                           parameters=[param(-1,big_after,2), param(-2,big_after,20,storage="ElementId"),
                                       param(-4,400,1,level="type",source_class="BasicWallType")])],
                  [takeoff_row(big_after,1,{"Length":q(3),"Width":q(0),"GrossSideArea":q(5,"m3"),
                                          "NetVolume":q(4,"m3")}), takeoff_row(999,2,{"Length":q(4)})])
        self.assertEqual(self.index.physical_anchor_count(),1)
        st, qs, ps, wb = self.readback()
        try:
            self.assertEqual(st["added"],1)
            self.assertEqual(st["removed"],1)
            self.assertEqual(st["modified_observed"],1)
            self.assertEqual(ps["changed"],1)
            self.assertEqual(qs["changed"],1)
            self.assertEqual(qs["unchanged"],1)
            row = next(x for x in sheet_rows(wb,"Element comparison") if x["unique_id"]==uid(1))
            self.assertEqual(row["before_id"], str(big_before))
            self.assertEqual(row["after_id"], str(big_after))
            self.assertEqual(row["after_type"], "=SUM(1,1)")
            self.assertTrue(all(c.data_type!="f" for sh in wb for r in sh.iter_rows() for c in r))
            diffs = sheet_rows(wb,"Field changes")
            self.assertNotIn("native.level_uid",[r["field"] for r in diffs])
            self.assertNotIn("typed.base_level_uid",[r["field"] for r in diffs])
            self.assertNotIn("decoded.type_uid",[r["field"] for r in diffs])
            p = sheet_rows(wb,"Parameter changes")
            self.assertEqual([x["parameter_identity"] for x in p],["builtin:-1"])
            qt = {r["quantity"]:r for r in sheet_rows(wb,"IFC quantity comparison") if r["unique_id"]==uid(1)}
            self.assertEqual(qt["Length"]["delta_si"],1)
            self.assertEqual(qt["Width"]["delta_si"],0)
            self.assertIsNone(qt["GrossSideArea"]["delta_si"])
            self.assertIsNone(qt["NetVolume"]["before_value"])
            self.assertIsNone(qt["NetVolume"]["delta_si"])
            self.assertFalse(any(r["before_value"]==999 or r["after_value"]==999
                                 for r in sheet_rows(wb,"IFC quantity comparison")))
            for r in sheet_rows(wb,"IFC quantity comparison"):
                if r["unique_id"] in {uid(2),uid(3)}:
                    self.assertIsNone(r["delta_si"])
            totals = {r["quantity"]: r for r in sheet_rows(wb,"Comparable Qto totals")}
            self.assertEqual(set(totals), {"Length", "Width"})
            self.assertEqual(totals["Length"]["included_rows"], 1)
            self.assertEqual(totals["Length"]["before_sum"], 2)
            self.assertEqual(totals["Length"]["after_sum"], 3)
            self.assertEqual(totals["Length"]["net_delta"], 1)
            coverage = {r["quantity"]:r for r in sheet_rows(wb,"Qto coverage")}
            self.assertEqual(coverage["Length"]["not_comparable"],2)
            self.assertEqual(coverage["NetVolume"]["not_comparable"],1)
        finally:
            wb.close()

    def test_ambiguous_native_uid_id_class_conflict_and_guid_duplicates(self):
        n0=[native(10,1),native(11,2),native(12,2),native(13,3),native(13,4),native(15,5),
            native(16,6),native(17,7)]
        n1=[native(20,1),native(21,2),native(23,3),native(24,4),native(25,5,"SWindow"),
            native(26,6),native(27,7)]
        self.load(0,n0,[decoded(10),decoded(10)], [takeoff_row(10,1,{"Length":q(1)}),
                    takeoff_row(16,6,{"Length":q(2)}),takeoff_row(17,6,{"Length":q(3)})])
        self.load(1,n1,[decoded(20)], [takeoff_row(20,1,{"Length":q(1)}),
                    takeoff_row(26,6,{"Length":q(3)}),takeoff_row(27,7,{"Length":q(4)})])
        st,_,_,wb=self.readback()
        try:
            self.assertEqual(st["ambiguous_identity_groups"],4)
            self.assertEqual(st["unlinked_observations"],4)
            self.assertEqual({r["reason"] for r in sheet_rows(wb,"Ambiguous identity")},
                             {"duplicate_native_unique_id","invalid_or_duplicate_native_element_id","same_unique_id_native_class_conflict"})
            qrows=sheet_rows(wb,"IFC quantity comparison")
            self.assertTrue(all(r["delta_si"] is None for r in qrows if r["unique_id"] in {uid(6),uid(7)}))
        finally:
            wb.close()

    def test_partial_inventory_and_invalid_uid_no_add_or_remove(self):
        self.load(0,[native(10,1),dict(id=11,unique_id="",class_name="SWall")],
                  [decoded(10)],[takeoff_row(10,1,{"Length":q(1)})],complete=False)
        self.load(1,[native(20,1),native(22,2)],[decoded(20)], [takeoff_row(20,1,{"Length":q(1)})])
        st,_,_,wb=self.readback()
        try:
            self.assertEqual(st["only_observed_after_unproven_addition"],1)
            self.assertNotIn("added",st)
            self.assertEqual(st["ambiguous_native_rows"],1)
        finally:
            wb.close()

    def test_quantity_requires_same_guid_class_and_exported_unique_field(self):
        self.load(0,[native(10,1)],[decoded(10)],
                  [takeoff_row(10,1,{"Length":q(1),"Width":q(2),"NetVolume":q(2,"m3","review_only")},missing=["Width"])])
        self.load(1,[native(20,1)],[decoded(20)],
                  [takeoff_row(20,9,{"Length":q(2),"Width":q(4),"NetVolume":q(3,"m3")})])
        st, qs, _, wb=self.readback()
        try:
            self.assertNotIn("modified_observed",st)
            self.assertEqual(qs["not_comparable"],3)
            self.assertTrue(all(x["delta_si"] is None for x in sheet_rows(wb,"IFC quantity comparison")))
            values=quantity_map(takeoff_row(10,1,{"Length":q(1),"Width":q(1)},missing=["Width"]))
            self.assertEqual(values[("Qto_WallBaseQuantities","Width")][0],"ambiguous_field")
        finally:
            wb.close()

    def test_parameter_ambiguous_and_unresolved_definition_not_matched(self):
        self.load(0,[native(10,1),native(80,80,"ParamElemExternal")],
                  [decoded(10,parameters=[param(-1,10,1),param(-1,10,1),param(80,10,4,kind="shared"),
                                          param(81,10,3,kind="shared"),param(-2,10,1,source_class="Wrong")])],
                  [])
        self.load(1,[native(20,1),native(90,80,"ParamElemExternal")],
                  [decoded(20,parameters=[param(-1,20,2),param(90,20,6,kind="shared"),
                                          param(81,20,4,kind="shared"),param(-2,20,2,source_class="Wrong")])],
                  [])
        _,_,ps,wb=self.readback()
        try:
            self.assertEqual(ps["changed"],1)
            self.assertEqual(ps["unavailable_or_ambiguous"],1)
            self.assertEqual(ps["unbound_or_unresolved_observations"],4)
            p=sheet_rows(wb,"Parameter changes")
            self.assertEqual({r["parameter_identity"]:r["status"] for r in p},
                             {"builtin:-1":"ambiguous_parameter_observations",f"definition:{uid(80)}":"changed"})
        finally:
            wb.close()

    def test_no_physical_anchor_for_shared_template_like_records(self):
        self.load(0,[native(1,1,"Level"),native(10,2)],[decoded(10)],[takeoff_row(10,2,{"Length":q(1)})])
        self.load(1,[native(1,1,"Level"),native(10,3)],[decoded(10)],[takeoff_row(10,3,{"Length":q(1)})])
        self.assertEqual(self.index.physical_anchor_count(),0)


class CliControls(unittest.TestCase):
    def test_id_contract(self):
        for v in (False,0,-1,1.0,"01"," 1",None,"１"):
            self.assertIsNone(valid_id(v))
        self.assertEqual(valid_id(2**64-1), str(2**64-1))
        self.assertIsNone(valid_id(2**64))
        self.assertEqual(valid_uid(uid(1).upper()),uid(1).upper())
        self.assertIsNone(valid_uid(" " + uid(1)))
        self.assertIsNone(valid_uid("00000000-0000-0000-0000-000000000000-00000001"))

    def test_decimal_difference_retains_small_observation(self):
        delta = decimal_difference(Decimal("1e300"), Decimal("1e-300"))
        self.assertNotEqual(delta, Decimal("1e300"))
        self.assertEqual(delta.as_tuple().exponent,-300)

    def test_cli_distinct_requires_lineage_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            a,b,x=root/"a.rvt",root/"b.rvt",root/"revision.xlsx"
            a.write_bytes(b"a")
            b.write_bytes(b"b")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main([str(a),str(b),"-o",str(x)]),1)
            self.assertIn("--same-lineage",error.getvalue())
            self.assertFalse(x.exists())
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main([str(a),str(b),"-o",str(x),"--same-lineage","--phase","123"]),1)
            self.assertIn("phase name",error.getvalue())
            self.assertFalse(x.exists())
            x.write_bytes(b"existing")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main([str(a),str(a),"-o",str(x)]),1)
            self.assertIn("overwrite",error.getvalue())
            self.assertEqual(x.read_bytes(),b"existing")


if __name__ == "__main__":
    unittest.main()
