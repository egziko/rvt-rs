#!/usr/bin/env python3
"""Read two RVT saves and write an identity-gated revision comparison workbook."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

import xlsxwriter
from rvt_excel import Workbook, array_rows, report_rows, compact, run_native, QTO_SETS, json_text

SCHEMA_VERSION = 1
UID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}-[0-9a-fA-F]{8,16}")
IFC_GUID = re.compile(r"[0-3][0-9A-Za-z_$]{21}")
NATIVE_REFS = ("level_id", "owner_view_id", "family_id", "owner_id",
               "created_phase_id", "demolished_phase_id", "design_option_id")
META_SCALARS = ("category_id", "family_name", "type_name", "decoded_name")
META_REFS = ("type_id", "decoded_level_id")
TYPED_FIELDS = {
    "Level": ("name", "elevation_feet", "level_type_id", "is_building_story"),
    "Wall": ("base_level_id", "base_offset_feet", "top_level_id", "top_offset_feet",
             "unconnected_height_feet", "structural_usage", "location_line", "type_id", "host_id"),
    "Floor": ("level_id", "height_offset_feet", "structural", "is_slab_edge",
              "type_id", "span_direction_radians"),
    "Door": ("level_id", "host_id", "symbol_id", "location", "rotation_radians", "flip_hand", "flip_facing"),
    "Window": ("level_id", "host_id", "symbol_id", "location", "rotation_radians", "sill_height_feet"),
    "Room": ("name", "number", "level_id", "upper_limit_id", "base_offset_feet",
             "upper_offset_feet", "area_square_feet", "volume_cubic_feet"),
    "Material": ("name", "color", "transparency", "shininess", "appearance_asset_id",
                 "physical_asset_id", "thermal_asset_id", "surface_pattern_id", "cut_pattern_id"),
}
PHYSICAL_DECODED = {"Wall", "Floor", "Door", "Window", "Beam", "Column",
                    "Pipe", "Duct", "Roof", "Stair", "Railing", "Ceiling"}
SOURCE_QTO = "exported_ifc_qto"

ELEMENT_COLUMNS = ["unique_id", "before_id", "after_id", "native_class_before",
                   "native_class_after", "status", "confirmed_changed_fields", "coverage_notes",
                   "before_category", "after_category", "before_family", "after_family",
                   "before_type", "after_type", "before_material_names", "after_material_names",
                   "before_decoded", "after_decoded",
                   "before_takeoff", "after_takeoff"]
FIELD_COLUMNS = ["unique_id", "before_id", "after_id", "field", "status", "before", "after", "unit", "note"]
PARAM_COLUMNS = ["unique_id", "before_id", "after_id", "parameter_identity", "scope", "status",
                 "before_name", "after_name", "before_parameter_id", "after_parameter_id",
                 "before_source_uid", "after_source_uid", "before_storage", "after_storage",
                 "before_raw", "after_raw", "before_si", "after_si", "before_si_unit", "after_si_unit",
                 "before_spec", "after_spec", "note"]
QUANTITY_COLUMNS = ["unique_id", "before_id", "after_id", "before_ifc_guid", "after_ifc_guid",
                    "before_ifc_class", "after_ifc_class", "qto_set", "quantity", "status",
                    "before_value", "after_value", "before_unit", "after_unit", "delta_si",
                    "delta_decimal", "before_geometry_source", "after_geometry_source",
                    "before_bbox_approximation", "after_bbox_approximation", "note"]
AMBIG_COLUMNS = ["side", "unique_id", "element_id", "native_class", "reason"]
UNLINKED_COLUMNS = ["side", "reader", "element_id", "ifc_guid", "class", "reason"]


def valid_id(value):
    # No coercion of boolean, float, signed or arbitrarily formatted strings.
    if type(value) is int:
        n = value
    elif type(value) is str and value.isascii() and value.isdecimal() and value == value.lstrip("0"):
        try:
            n = int(value)
        except ValueError:
            return None
    else:
        return None
    return str(n) if 0 < n < 2**64 else None


def valid_uid(value):
    return value if isinstance(value, str) and UID.fullmatch(value) and value[:36].replace("-", "").strip("0") else None


def raw_id(value):
    return str(value) if value is not None and isinstance(value, (str, int)) else None


def digest(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def fingerprint(path):
    s = path.stat()
    return (s.st_size, s.st_mtime_ns, s.st_ino, s.st_dev, digest(path))


def numeric(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def canonical(value):
    # Compare type as well as value: False is not zero, and a string "1" is
    # not a number. Numeric int/float values can represent the same quantity.
    if numeric(value):
        return ("number", Decimal(str(value)))
    return (type(value).__name__, value)


def equal(a, b):
    return canonical(a) == canonical(b)


def decimal_difference(after, before):
    with localcontext() as ctx:
        # A finite IEEE f64 may span exponents -324 to +308. Retain the
        # complete decimal observation difference even at extreme scales.
        ctx.prec = 800
        return after - before


def decimal_sum(a, b):
    with localcontext() as ctx:
        ctx.prec = 800
        return a + b


class Index:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE native(side INTEGER, seq INTEGER, eid TEXT, uid TEXT, payload TEXT,
                                PRIMARY KEY(side, seq));
            CREATE TABLE decoded(side INTEGER, seq INTEGER, eid TEXT, payload TEXT,
                                 PRIMARY KEY(side, seq));
            CREATE TABLE qto(side INTEGER, seq INTEGER, eid TEXT, guid TEXT, payload TEXT,
                             PRIMARY KEY(side, seq));
            CREATE INDEX native_eid ON native(side,eid);
            CREATE INDEX native_uid ON native(side,uid);
            CREATE INDEX native_uid_order ON native(uid);
            CREATE INDEX decoded_eid ON decoded(side,eid);
            CREATE INDEX qto_eid ON qto(side,eid);
            CREATE INDEX qto_guid ON qto(side,guid);
        """)
        self.complete = {}
        self.identity_complete = {}
        self.takeoff = {}
        self.counts = Counter()

    def load(self, side, native, decoded, takeoff=None, complete=True):
        self.complete[side] = bool(complete)
        self.takeoff[side] = takeoff is not None
        for n, row in enumerate(array_rows(native), 1):
            self.db.execute("INSERT INTO native VALUES (?,?,?,?,?)",
                            (side, n, valid_id(row["id"]), valid_uid(row["unique_id"]), json_text(row)))
            self.counts[(side, "native")] += 1
        # A missing/invalid UniqueId might hide a counterpart to a record
        # on the other side. Do not claim additions or removals in that case.
        self.identity_complete[side] = self.db.execute(
            "SELECT count(*) FROM native WHERE side=? AND uid IS NULL", (side,)).fetchone()[0] == 0
        if self.counts[(side, "native")] == 0:
            raise ValueError("native inventory is empty; cannot compare revisions")
        for n, row in enumerate(array_rows(decoded), 1):
            self.db.execute("INSERT INTO decoded VALUES (?,?,?,?)",
                            (side, n, valid_id(row["id"]), json_text(row)))
            self.counts[(side, "decoded")] += 1
        if takeoff:
            version = None
            for key, item in report_rows(takeoff, {"elements", "recovered_quantities", "supplemental_review_quantities"}):
                if key == "schema_version":
                    version = item
                elif key == "elements":
                    self.counts[(side, "qto")] += 1
                    guid = item.get("ifc_global_id")
                    self.db.execute("INSERT INTO qto VALUES (?,?,?,?,?)",
                                    (side, self.counts[(side, "qto")], valid_id(item.get("element_id")),
                                     guid if isinstance(guid, str) and IFC_GUID.fullmatch(guid) else None,
                                     json_text(item)))
                    self.counts[(side, "review_alternatives_excluded")] += len(item.get("review_alternatives", []))
                elif key == "supplemental_review_quantities":
                    self.counts[(side, "supplemental_review_excluded")] += 1
                elif key == "recovered_quantities":
                    self.counts[(side, "recovered_provenance_not_double_counted")] += 1
            if type(version) is not int or version not in (3, 4):
                raise ValueError("unsupported or missing takeoff schema_version; expected 3 or 4")
        self.db.commit()

    def count(self, table, column, side, value):
        if value is None:
            return 0
        return self.db.execute(f"SELECT count(*) FROM {table} WHERE side=? AND {column}=?", (side, value)).fetchone()[0]

    def lookup_uid(self, side, eid):
        eid = valid_id(eid)
        if self.count("native", "eid", side, eid) != 1:
            return None
        uid = self.db.execute("SELECT uid FROM native WHERE side=? AND eid=?", (side, eid)).fetchone()[0]
        return uid if self.count("native", "uid", side, uid) == 1 else None

    def unique_payload(self, table, side, eid):
        if not eid or self.lookup_uid(side, eid) is None:
            return None, "native_identity_unavailable"
        count = self.count(table, "eid", side, eid)
        if count != 1:
            return None, "not_observed" if count == 0 else "ambiguous_duplicate_observations"
        row = self.db.execute(f"SELECT payload FROM {table} WHERE side=? AND eid=?", (side, eid)).fetchone()
        return json.loads(row[0]), "one_observation"

    def qto_payload(self, side, eid):
        if not self.takeoff[side]:
            return None, "not_requested"
        row, status = self.unique_payload("qto", side, eid)
        if row is None:
            return None, status
        guid = row.get("ifc_global_id")
        if not isinstance(guid, str) or not IFC_GUID.fullmatch(guid) or self.count("qto", "guid", side, guid) != 1:
            return None, "invalid_or_duplicate_ifc_guid"
        return row, status

    def physical_anchor_count(self):
        anchors = 0
        shared = self.db.execute("""
            SELECT a.eid,b.eid,a.uid,a.payload,b.payload
            FROM native a JOIN native b ON b.uid=a.uid AND b.side=1
            WHERE a.side=0 AND a.uid IS NOT NULL AND a.eid IS NOT NULL AND b.eid IS NOT NULL
            GROUP BY a.uid
            HAVING count(*)=1
        """)
        for before, after, uid, ap, bp in shared:
            if self.lookup_uid(0, before) != uid or self.lookup_uid(1, after) != uid:
                continue
            if json.loads(ap)["class_name"] != json.loads(bp)["class_name"]:
                continue
            a, _ = self.qto_payload(0, before)
            b, _ = self.qto_payload(1, after)
            if (a and b and a.get("ifc_class") in QTO_SETS and a.get("ifc_class") != "IFCSPACE"
                    and a.get("ifc_class") == b.get("ifc_class") and a["ifc_global_id"] == b["ifc_global_id"]):
                anchors += 1
                continue
            a, _ = self.unique_payload("decoded", 0, before)
            b, _ = self.unique_payload("decoded", 1, after)
            if a and b and a["class_name"] == b["class_name"] and a["class_name"] in PHYSICAL_DECODED:
                anchors += 1
        return anchors

    def native_for_uid(self, side, uid):
        rec = self.db.execute("SELECT eid,payload FROM native WHERE side=? AND uid=?", (side, uid)).fetchone()
        return (rec[0], json.loads(rec[1])) if rec else (None, None)

    def observed_fields(self, side, native, decoded):
        fields = {}
        for key in NATIVE_REFS:
            if native.get(key) is not None:
                fields["native." + key.removesuffix("_id") + "_uid"] = (self.lookup_uid(side, native[key]), None,
                                                                         "native_reference")
        if not decoded:
            return fields, {}
        meta = compact(decoded, 0)
        for key in META_SCALARS:
            if meta.get(key) is not None:
                fields["decoded." + key] = (meta[key], None, "decoded")
        for key in META_REFS:
            if meta.get(key) is not None:
                fields["decoded." + key.removesuffix("_id") + "_uid"] = (self.lookup_uid(side, meta[key]), None,
                                                                         "decoded_reference")
        mats = meta.get("materials")
        if mats:
            fields["decoded.material_names"] = (sorted(mats), None, "decoded_names_only_not_layer_assignment")
        typed = decoded.get("typed") or {}
        for key in TYPED_FIELDS.get(decoded["class_name"], ()):
            v = typed.get(key)
            if v is None:
                continue
            if key.endswith("_id"):
                fields["typed." + key.removesuffix("_id") + "_uid"] = (self.lookup_uid(side, v), None, "typed_reference")
            elif key == "location":
                # Source coordinate observations only, not shape comparisons.
                if isinstance(v, dict) and all(numeric(v.get(axis)) for axis in ("x", "y", "z")):
                    for axis in ("x", "y", "z"):
                        fields["typed.location." + axis] = (v[axis], "ft", "typed_location")
            else:
                unit = ("ft2" if key.endswith("_square_feet") else "ft3" if key.endswith("_cubic_feet")
                        else "ft" if key.endswith("_feet") else "rad" if key.endswith("_radians") else None)
                fields["typed." + key] = (v, unit, "typed")
        return fields, meta

    def parameters(self, side, eid, decoded, meta):
        result = defaultdict(list)
        unresolved = 0
        if not decoded:
            return result, unresolved
        for p in decoded.get("parameters", []):
            pid = p.get("parameter_id")
            kind = p.get("kind")
            scope = p.get("level")
            owner = valid_id(p.get("source_element_id"))
            owner_uid = self.lookup_uid(side, owner)
            owner_record = self.native_for_uid(side, owner_uid)[1] if owner_uid else None
            if not owner_record or owner_record.get("class_name") != p.get("source_class"):
                unresolved += 1
                continue
            ident = None
            if type(pid) is int and kind == "built_in" and pid < 0:
                ident = f"builtin:{pid}"
            elif type(pid) is int and pid > 0 and kind in {"family", "shared", "global", "project"}:
                definition_uid = self.lookup_uid(side, pid)
                definition = self.native_for_uid(side, definition_uid)[1] if definition_uid else None
                # The kind comes from the reader's definition lookup; for
                # positive IDs corroborate the native definition record as well.
                native_class = definition.get("class_name", "") if definition else ""
                expected = {"family": "ParamElemFamily", "shared": "ParamElemExternal", "global": "ParamElemGlobal"}
                if definition and (native_class == expected.get(kind) or
                                   kind == "project" and native_class.startswith("ParamElem") and native_class not in expected.values()):
                    ident = f"definition:{definition_uid}"
            owned = (scope == "instance" and owner == eid or
                     scope == "type" and owner == valid_id(meta.get("type_id")))
            if ident is None or not owner_uid or not owned:
                unresolved += 1
                continue
            p = dict(p, owner_uid=owner_uid)
            # Reference-valued parameters compare referenced native UniqueId,
            # not local numbers whose assignments may change across saves.
            storage = p.get("storage_type")
            raw = p.get("value")
            if storage == "ElementId":
                if type(raw) is int and raw < 0:
                    comparable = f"builtin_or_sentinel:{raw}"
                else:
                    comparable = self.lookup_uid(side, raw)
            elif storage == "String" and isinstance(raw, str):
                comparable = raw
            elif storage == "Integer" and type(raw) in (bool, int):
                comparable = raw
            elif storage == "Double" and numeric(raw):
                # Internal units exist in both, but unknown spec only gives a
                # raw value comparison; no guessed conversion or delta.
                comparable = raw
            else:
                comparable = None
            p["comparable"] = comparable
            result[(ident, scope)].append(p)
        return result, unresolved


def field_diff(table, uid, before, after, a, b):
    changed = 0
    unknown = 0
    for field in sorted(a.keys() | b.keys()):
        old, u1, note1 = a.get(field, (None, None, None))
        new, u2, note2 = b.get(field, (None, None, None))
        if old is None or new is None or u1 != u2:
            status = "unavailable_or_incompatible"
            unknown += 1
        elif equal(old, new):
            continue
        else:
            status = "changed"
            changed += 1
        table.append([uid, before, after, field, status, old, new, u1 if u1 == u2 else None,
                      note1 or note2])
    return changed, unknown


def parameter_diff(index, table, uid, before, after, a, b, am, bm):
    # Missing decoded observation on either side is coverage only; report
    # one-sided saved values as unavailable, never as parameter deletion.
    pa, ua = index.parameters(0, before, a, am)
    pb, ub = index.parameters(1, after, b, bm)
    changed = unknown = 0
    for (identity, scope) in sorted(pa.keys() | pb.keys()):
        old_values = pa.get((identity, scope), [])
        new_values = pb.get((identity, scope), [])
        old = old_values[0] if len(old_values) == 1 else {}
        new = new_values[0] if len(new_values) == 1 else {}
        if len(old_values) > 1 or len(new_values) > 1:
            status = "ambiguous_parameter_observations"
            note = f"before={len(old_values)}, after={len(new_values)}; no value selected"
            unknown += 1
        elif (not old or not new or old.get("comparable") is None or new.get("comparable") is None):
            status, note = "unavailable", "No proof of parameter addition or deletion"
            unknown += 1
        elif (old["kind"], old["storage_type"], old.get("spec_type_id"), old.get("si_unit")) != (
                new["kind"], new["storage_type"], new.get("spec_type_id"), new.get("si_unit")):
            status, note = "incompatible_parameter_contract", "Different kind, storage, spec or unit; not a comparable value"
            unknown += 1
        elif (not equal(old["comparable"], new["comparable"]) or old.get("owner_uid") != new.get("owner_uid")):
            status, note = "changed", "Saved parameter observation; owner and raw value compared"
            changed += 1
        else:
            continue
        def raw(p):
            return raw_id(p.get("value")) if p.get("storage_type") == "ElementId" else p.get("value")
        table.append([uid, before, after, identity, scope, status,
                      old.get("name"), new.get("name"), raw_id(old.get("parameter_id")), raw_id(new.get("parameter_id")),
                      old.get("owner_uid"), new.get("owner_uid"), old.get("storage_type"), new.get("storage_type"),
                      raw(old), raw(new), old.get("si_value"), new.get("si_value"), old.get("si_unit"), new.get("si_unit"),
                      old.get("spec_type_id"), new.get("spec_type_id"), note])
    return changed, unknown, ua + ub


def quantity_map(row):
    if not row:
        return {}
    qset = QTO_SETS.get(row.get("ifc_class"))
    if qset is None:
        return {}
    result = {}
    for field, q in row.get("quantities", {}).items():
        v, unit, source = q.get("value"), q.get("unit"), q.get("source")
        if source == SOURCE_QTO and unit in {"m", "m2", "m3"} and numeric(v) and v >= 0:
            result[(qset, field)] = ("exported", v, unit)
        else:
            result[(qset, field)] = ("invalid_or_nonexported", None, None)
    for field in row.get("missing_fields", []):
        k = (qset, field)
        result[k] = ("ambiguous_field", None, None) if k in result else ("missing", None, None)
    return result


def quantity_diff(table, uid, before, after, a, b, sa, sb, stats, totals, coverage):
    qa, qb = quantity_map(a), quantity_map(b)
    if not qa and not qb:
        return 0, 0
    a, b = a or {}, b or {}
    compatible = (before is not None and after is not None and sa == sb == "one_observation"
                  and a.get("ifc_class") == b.get("ifc_class")
                  and a.get("ifc_global_id") == b.get("ifc_global_id"))
    changed = unknown = 0
    for k in sorted(qa.keys() | qb.keys()):
        astatus, v1, u1 = qa.get(k, ("not_observed", None, None))
        bstatus, v2, u2 = qb.get(k, ("not_observed", None, None))
        delta = delta_text = None
        if compatible and astatus == bstatus == "exported" and u1 == u2:
            # Exact decimal difference of the exported JSON numeric observations.
            # Excel's numeric presentation rounds to ~15 significant digits;
            # a text companion preserves this calculation.
            old_decimal, new_decimal = Decimal(str(v1)), Decimal(str(v2))
            difference = decimal_difference(new_decimal, old_decimal)
            delta = float(difference)
            delta_text = str(difference)
            status = "changed" if difference != 0 else "unchanged"
            changed += difference != 0
            total = totals[(a["ifc_class"], k[0], k[1], u1)]
            total["before"] = decimal_sum(total["before"], old_decimal)
            total["after"] = decimal_sum(total["after"], new_decimal)
            total["count"] += 1
            total["changed"] += difference != 0
            note = "Both observed exported IFC Qto; no review alternatives. Not independently verified native quantity."
        else:
            status = "not_comparable"
            unknown += 1
            note = f"before={astatus}/{sa}; after={bstatus}/{sb}; no zero-fill or inferred delta"
            if not compatible:
                note += "; occurrence class/GUID/availability must match"
            if u1 != u2:
                note += "; unit mismatch or unavailable"
        stats[status] += 1
        coverage[k][status] += 1
        table.append([uid, before, after, a.get("ifc_global_id"), b.get("ifc_global_id"), a.get("ifc_class"), b.get("ifc_class"),
                      k[0], k[1], status, v1, v2, u1, u2, delta, delta_text,
                      a.get("geometry_source"), b.get("geometry_source"),
                      a.get("bounding_box_approximation"), b.get("bounding_box_approximation"), note])
    return changed, unknown


def compare(index, wb, identical=False):
    elements = wb.table("Element comparison", ELEMENT_COLUMNS)
    fields = wb.table("Field changes", FIELD_COLUMNS)
    params = wb.table("Parameter changes", PARAM_COLUMNS)
    quantities = wb.table("IFC quantity comparison", QUANTITY_COLUMNS)
    totals_table = wb.table("Comparable Qto totals", ["ifc_class", "qto_set", "quantity", "unit", "included_rows", "changed_rows", "before_sum", "after_sum", "net_delta", "net_delta_decimal", "basis"])
    coverage_table = wb.table("Qto coverage", ["qto_set", "quantity", "comparable_changed", "comparable_unchanged", "not_comparable"])
    totals = defaultdict(lambda: {"before": Decimal(0), "after": Decimal(0), "count": 0, "changed": 0})
    coverage = defaultdict(Counter)
    ambiguous = wb.table("Ambiguous identity", AMBIG_COLUMNS)
    unlinked = wb.table("Unlinked observations", UNLINKED_COLUMNS)
    statuses, qstats, pstats = Counter(), Counter(), Counter()
    for side, eid, uid, payload in index.db.execute("SELECT side,eid,uid,payload FROM native WHERE uid IS NULL ORDER BY side,seq"):
        row = json.loads(payload)
        ambiguous.append([("before", "after")[side], row.get("unique_id"), raw_id(row.get("id")),
                          row.get("class_name"), "invalid_or_missing_native_unique_id"])
        statuses["ambiguous_native_rows"] += 1
    for (uid,) in index.db.execute("SELECT DISTINCT uid FROM native WHERE uid IS NOT NULL ORDER BY uid"):
        cs = [index.count("native", "uid", s, uid) for s in (0, 1)]
        if max(cs) > 1:
            reason = "duplicate_native_unique_id"
        else:
            before, n0 = index.native_for_uid(0, uid)
            after, n1 = index.native_for_uid(1, uid)
            reason = None
            if n0 and index.lookup_uid(0, before) != uid or n1 and index.lookup_uid(1, after) != uid:
                reason = "invalid_or_duplicate_native_element_id"
            elif n0 and n1 and n0["class_name"] != n1["class_name"]:
                reason = "same_unique_id_native_class_conflict"
        if reason:
            statuses["ambiguous_identity_groups"] += 1
            for side, eid, payload in index.db.execute("SELECT side,eid,payload FROM native WHERE uid=? ORDER BY side,seq", (uid,)):
                row = json.loads(payload)
                ambiguous.append([("before", "after")[side], uid, raw_id(row.get("id")), row.get("class_name"), reason])
                statuses["ambiguous_native_rows"] += 1
            continue
        d0, d0s = index.unique_payload("decoded", 0, before) if n0 else (None, "no_inventory_observation")
        d1, d1s = index.unique_payload("decoded", 1, after) if n1 else (None, "no_inventory_observation")
        q0, q0s = index.qto_payload(0, before) if n0 else (None, "no_inventory_observation")
        q1, q1s = index.qto_payload(1, after) if n1 else (None, "no_inventory_observation")
        f0, m0 = index.observed_fields(0, n0, d0) if n0 else ({}, {})
        f1, m1 = index.observed_fields(1, n1, d1) if n1 else ({}, {})
        count = 0
        notes = []
        if not n0:
            status = "added" if all(index.complete.values()) and all(index.identity_complete.values()) else "only_observed_after_unproven_addition"
        elif not n1:
            status = "removed" if all(index.complete.values()) and all(index.identity_complete.values()) else "only_observed_before_unproven_removal"
        else:
            if d0 and d1 and d0.get("class_name") != d1.get("class_name"):
                # Different decoder classifications are evidence, but avoid
                # comparing class-specific fields and parameters across them.
                fields.append([uid, before, after, "decoded.class_name", "decoder_class_conflict",
                               d0.get("class_name"), d1.get("class_name"), None, "Typed comparison withheld"])
                f0 = {k:v for k,v in f0.items() if k.startswith("native.")}
                f1 = {k:v for k,v in f1.items() if k.startswith("native.")}
                notes.append("decoded_class_conflict")
                pc = pu = ur = 0
            else:
                pc, pu, ur = parameter_diff(index, params, uid, before, after, d0, d1, m0, m1)
            fc, fu = field_diff(fields, uid, before, after, f0, f1)
            count += fc + pc
            pstats["changed"] += pc
            pstats["unavailable_or_ambiguous"] += pu
            pstats["unbound_or_unresolved_observations"] += ur
            if fu or pu or ur:
                notes.append(f"unavailable_fields={fu}; unavailable_parameter_pairs={pu}; unresolved_parameter_observations={ur}")
            if before != after:
                notes.append("native_element_id_changed_but_unique_id_matched")
        qc, qu = quantity_diff(quantities, uid, before, after, q0, q1, q0s, q1s, qstats, totals, coverage)
        if n0 and n1:
            count += qc
            # This describes the measured projection only. An equal or
            # partially read model is not guaranteed geometrically unchanged.
            if count:
                status = "modified_observed"
            elif "decoded_class_conflict" in notes or any(v.startswith("ambiguous") for v in (d0s, d1s, q0s, q1s)):
                status = "matched_comparison_limited"
            elif d0s == d1s == "one_observation" or q0s == q1s == "one_observation":
                status = "unchanged_observed"
            else:
                status = "matched_inventory_only"
        if d0s != "one_observation" or d1s != "one_observation":
            notes.append(f"decoded_before={d0s}; decoded_after={d1s}")
        if q0s != "one_observation" or q1s != "one_observation" or qu:
            notes.append(f"takeoff_before={q0s}; takeoff_after={q1s}; incomparable_qto={qu}")
        statuses[status] += 1
        elements.append([uid, before, after, n0.get("class_name") if n0 else None, n1.get("class_name") if n1 else None,
                         status, count if n0 and n1 else None, "; ".join(notes) or None,
                         m0.get("category"), m1.get("category"), m0.get("family_name"), m1.get("family_name"),
                         m0.get("type_name"), m1.get("type_name"), m0.get("materials") or None,
                         m1.get("materials") or None, d0s, d1s, q0s, q1s])
    # Retain uncertain observations in an explicit inventory instead of
    # assigning names and quantities to the wrong native identity.
    for table in ("decoded", "qto"):
        for side, eid, payload in index.db.execute(f"SELECT side,eid,payload FROM {table} ORDER BY side,seq"):
            row = json.loads(payload)
            if not eid or index.lookup_uid(side, eid) is None:
                why = "no_unique_native_identity_join"
            elif index.count(table, "eid", side, eid) != 1:
                why = "duplicate_observations_for_element_id"
            elif table == "qto" and index.qto_payload(side, eid)[0] is None:
                why = "invalid_or_duplicate_ifc_guid"
            else:
                continue
            unlinked.append([("before", "after")[side], table, raw_id(row.get("element_id", row.get("id"))),
                             row.get("ifc_global_id"), row.get("ifc_class", row.get("class_name")), why])
            statuses["unlinked_observations"] += 1
    for (cls, qset, field, unit), t in sorted(totals.items()):
        delta = decimal_difference(t["after"], t["before"])
        totals_table.append([cls, qset, field, unit, t["count"], t["changed"],
                             float(t["before"]), float(t["after"]), float(delta), str(delta),
                             "Matched comparable exported rows only; excludes all additions, removals, missing and review-only. Not whole-model or nonoverlap total."])
    for (qset, field), c in sorted(coverage.items()):
        coverage_table.append([qset, field, c["changed"], c["unchanged"], c["not_comparable"]])
    return statuses, qstats, pstats


class SideLog:
    def __init__(self, table, side):
        self.table, self.side = table, side

    def append(self, values):
        self.table.append([self.side, *values])


class SideSummary:
    def __init__(self, table, side):
        self.table, self.side = table, side

    def append(self, values):
        self.table.append([self.side + "." + values[0], values[1]])


def build(args):
    before = args.before.resolve(strict=True)
    after = args.after.resolve(strict=True)
    for p in (before, after):
        if not p.is_file() or p.suffix.lower() != ".rvt":
            raise ValueError("both inputs must be RVT project files")
    output = args.output.absolute()
    if output.suffix.lower() != ".xlsx":
        raise ValueError("output must end in .xlsx")
    if os.path.lexists(output):
        raise FileExistsError(f"refusing to overwrite existing output: {output}")
    if args.no_takeoff and (args.recover_quantities or args.phase is not None):
        raise ValueError("--recover-quantities and --phase require takeoff")
    stamps = [fingerprint(p) for p in (before, after)]
    identical = stamps[0][-1] == stamps[1][-1]
    if not identical and args.phase and args.phase.strip().lstrip("+-").isdecimal():
        raise ValueError("distinct RVT saves require phase name rather than numeric local ElementId")
    if not identical and not args.same_lineage:
        raise ValueError("distinct RVT bytes require --same-lineage (operator acknowledgement of common document lineage)")
    with tempfile.TemporaryDirectory(prefix=".rvt-revision-", dir=output.parent) as tmp:
        work = Path(tmp)
        target = work / "revision.xlsx"
        wb = Workbook(target, work)
        db = sqlite3.connect(work / "identity.sqlite")
        try:
            summary = wb.table("Summary", ["item", "detail"])
            log = wb.table("Reader messages", ["side", "reader", "detail"])
            for k, v in [
                ("schema_version", SCHEMA_VERSION), ("before_file", before.name), ("after_file", after.name),
                ("before_sha256", stamps[0][-1]), ("after_sha256", stamps[1][-1]),
                ("document_lineage", "byte_identical" if identical else "operator_asserted_same_document_lineage"),
                ("identity_policy", "Case-sensitive native UniqueId, unique on each side with unique positive local ElementId; class conflict withheld. Different files require the operator assertion and a shared physical anchor. An anchor does not prove document provenance."),
                ("scope", "Native inventory includes internal/view/type objects, not only physical instances. Reported changes are decoded observations, not complete geometry/authoring comparison."),
                ("comparison", "Modified = at least one comparable observed value differs exactly. Unchanged observed or matched inventory only means no comparable difference was detected, not identical geometry."),
                ("coverage", "If either native list emits warnings or has a missing/invalid UniqueId, one-sided observations are not claimed additions/removals. Missing parameters or Qto remain unavailable, never zero."),
                ("parameter_policy", "Unique built-in ID or uniquely resolved definition UniqueId, scope and corroborated owner; unbound/ambiguous values withheld. ElementId-valued references use per-side target UniqueId."),
                ("quantity_policy", "Only unique emitted Qto mapped to exact matched native UID and same IFC GUID/class, Qto set/name and SI unit on both sides receive deltas; review-only, alternatives and recovered provenance are never summed."),
                ("quantity_totals", "Comparable subset only, by IFC class and unit; no added, removed, unavailable or review-only rows. These are not whole-model totals and do not prove absence of overlapping geometry."),
                ("quantity_precision", "Numeric Excel values have ~15 significant digits. Delta_decimal records the decimal difference of parsed source JSON observations; no tolerance, no inferred missing values."),
                ("takeoff", "not_requested" if args.no_takeoff else "recover_quantities" if args.recover_quantities else "default_exported_qto"),
                ("phase", args.phase or "same default exporter selection on both sides; native inventory all phases. Use explicit matching phase names if needed; numeric phase IDs may differ across revisions."),
            ]:
                summary.append([k,v])
            index = Index(db)
            limits = ["--large-model"] if args.large_model else []
            for side, path in enumerate((before, after)):
                label = ("before", "after")[side]
                subdir = work / label
                subdir.mkdir()
                sl, ss = SideLog(log, label), SideSummary(summary, label)
                native = run_native("rvt-elements", [path, "--all", *limits], subdir, args.bin_dir, sl, ss)
                # The all-elements CLI reports partial inventory via stderr.
                # Conservatively withhold additions/removals on any message.
                partial = bool(native.with_suffix(".stderr").read_bytes().strip())
                decoded = run_native("rvt-elements", [path, *limits], subdir, args.bin_dir, sl, ss)
                takeoff = None
                if not args.no_takeoff:
                    takeoff = subdir / "takeoff.json"
                    options = [path, "-o", subdir / "temporary.ifc", "--mode", "geometry",
                               "--revit-property-sets", "--takeoff-report", takeoff, *limits]
                    if args.recover_quantities:
                        options.append("--recover-quantities")
                    if args.phase:
                        options += ["--phase", args.phase]
                    run_native("rvt-ifc", options, subdir, args.bin_dir, sl, ss)
                index.load(side, native, decoded, takeoff, complete=not partial)
                summary.append([label + ".inventory_warning_free", not partial])
                summary.append([label + ".all_native_unique_ids_well_formed", index.identity_complete[side]])
            anchors = index.physical_anchor_count()
            summary.append(["shared_exact_physical_anchors", anchors])
            if not identical and anchors == 0:
                raise ValueError("no shared exact unique physical identity anchor; refusing possibly unrelated RVTs")
            status, qs, ps = compare(index, wb, identical)
            for (side, k), count in sorted(index.counts.items()):
                summary.append([f"{('before','after')[side]}.{k}", count])
            for k, count in sorted(status.items()):
                summary.append(["elements." + k,count])
            for k, count in sorted(qs.items()):
                summary.append(["quantity_rows." + k,count])
            for k, count in sorted(ps.items()):
                summary.append(["parameters." + k,count])
            for name, table in list(wb.tables.items()):
                if name != "Summary":
                    summary.append(["rows." + name, table.total])
            if [fingerprint(p) for p in (before, after)] != stamps:
                raise RuntimeError("input changed during extraction; rerun with stable RVT bytes")
        finally:
            db.close()
            wb.close()
        os.link(target, output)
    return output, status, qs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("-o", "--output", required=True, type=Path)
    p.add_argument("--same-lineage", action="store_true",
                   help="Assert distinct files are saves of the same Revit document lineage; required for nonidentical bytes")
    p.add_argument("--bin-dir", type=Path)
    p.add_argument("--large-model", action="store_true")
    p.add_argument("--no-takeoff", action="store_true", help="Native metadata/parameters only")
    p.add_argument("--recover-quantities", action="store_true", help="Enable the same verified IFC recovery options for both saves")
    p.add_argument("--phase", help="Use an explicitly matching named phase in both saves")
    args = p.parse_args(argv)
    try:
        out, statuses, qstats = build(args)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, sqlite3.Error, xlsxwriter.exceptions.XlsxWriterException) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out}: {dict(statuses)}; IFC quantity rows {dict(qstats)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
