#!/usr/bin/env python3
"""Attach raw saved native view settings to an existing RVT plan manifest.

This separate opt-in JSON sidecar never changes plan SVGs, never evaluates
visibility/membership, and does not inherit settings or apply filters.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from rvt_plans import (require, valid_id, finite, close, sha_file, stat_key,
                       write_json_exclusive, validate_svg, SVG)

SCHEMA_VERSION = 1
VIEWER_CLASSES = {"Viewer", "Viewer3d", "Section", "InteriorElevArrow"}
MAX_LINE_BYTES = 64 * 1024 * 1024
MAX_SELECTED_BYTES = 128 * 1024 * 1024
DIGEST = re.compile(r"[0-9a-f]{64}")
VIEW_PARAMETER_IDS = {-1011002: ("detail", "ParamValueSetInt"),
                      -1005163: ("discipline", "ParamValueSetInt"),
                      -1012102: ("phase", "ParamValueSetElementId"),
                      -1012103: ("phase_filter", "ParamValueSetElementId")}
DETAIL_ENUM = {0: "Undefined", 1: "Coarse", 2: "Medium", 3: "Fine"}
DISCIPLINE_ENUM = {1: "Architectural", 2: "Structural", 4: "Mechanical",
                   8: "Electrical", 16: "Plumbing", 4095: "Coordination"}
CATEGORY_ID_SETS = {"m_halftones", "m_backgroundFillHiddenCut", "m_backgroundFillHiddenProj",
                    "m_fillHiddenCut", "m_fillHiddenProj"}
CATEGORY_ID_MAPS = {"m_detailLevels", "m_gStylesCut", "m_gStylesProj", "m_surfacesTransparency",
                    "m_fillPatternsCut", "m_fillPatternsProj", "m_fillColorsCut", "m_fillColorsProj",
                    "m_backgroundFillColorsCut", "m_backgroundFillColorsProj",
                    "m_backgroundFillPatternsCut", "m_backgroundFillPatternsProj"}
LIMITATIONS = [
    "Raw current native owner record evidence; never evaluated Revit visibility or element membership.",
    "Raw detail, discipline, phase, category, filter and override fields are uninterpreted.",
    "Nested setting objects retain their record-local object indices and incoming owner-graph edges.",
    "Template and viewer references are native stored IDs; no template inheritance or effective values are resolved.",
    "No filtering, drawing, repainting, omission or other modification of the linked plan SVGs.",
    "Absence, unread or incomplete record evidence is not proof of hidden/visible state or absence of overrides.",
]


def strict_json(value):
    def invalid(v):
        raise ValueError(f"invalid numeric token {v}")
    def pairs(items):
        out = {}
        for k, v in items:
            require(k not in out, f"duplicate JSON key {k!r}")
            out[k] = v
        return out
    return json.loads(value, parse_constant=invalid, object_pairs_hook=pairs)


def signed_id(value):
    """Native Id wrapper. Never select one of two conflicting aliases."""
    if type(value) is int:
        return value if -(2**63) <= value < 2**64 else None
    if not isinstance(value, dict):
        return None
    candidates = [k for k in ("m_id", "m_id64") if k in value]
    if len(candidates) != 1:
        return None
    return signed_id(value[candidates[0]])


def optional_id(value):
    n = signed_id(value)
    return n if valid_id(n) else None


def valid_digest(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def read_manifest(path):
    raw = path.read_bytes()
    manifest = strict_json(raw)
    require(isinstance(manifest, dict) and manifest.get("schema_version") == 1,
            "unsupported plan manifest schema")
    require(valid_digest(manifest.get("source_sha256")) and
            type(manifest.get("source_bytes")) is int and manifest["source_bytes"] > 0,
            "unbound plan manifest: source digest/size missing")
    rows = manifest.get("plans")
    require(isinstance(rows, list) and rows, "manifest has no selected plan rows")
    ids = set()
    for row in rows:
        require(isinstance(row, dict) and valid_id(row.get("view_id")),
                "invalid plan manifest view ID")
        require(row["view_id"] not in ids, "duplicate manifest view ID")
        ids.add(row["view_id"])
    return manifest, ids, hashlib.sha256(raw).hexdigest()


def read_lines(path):
    """Stream the bounded research JSONL output (no input path execution)."""
    with path.open("rb") as fh:
        while True:
            raw = fh.readline(MAX_LINE_BYTES + 1)
            if not raw:
                break
            require(len(raw) <= MAX_LINE_BYTES, "native census line exceeds reader budget")
            row = strict_json(raw)
            require(isinstance(row, dict), "native census row is not an object")
            yield row, len(raw)


def owner_record_valid(record, expected_class=None):
    if record.get("status") != "complete_owner_graph":
        return False
    if record.get("channel") != 102:
        return False
    if expected_class is not None and record.get("class") != expected_class:
        return False
    if not valid_id(record.get("id")) or not isinstance(record.get("class"), str):
        return False
    if not isinstance(record.get("source"), dict) or not valid_digest(record["source"].get("body_sha256")):
        return False
    fields = record.get("root_setting_fields")
    if not isinstance(fields, dict) or signed_id(fields.get("m_id")) != record["id"]:
        return False
    n = record.get("object_count")
    reach = record.get("reachable_object_count")
    if type(n) is not int or n <= 0 or type(reach) is not int or not 1 <= reach <= n:
        return False
    objects = record.get("setting_objects")
    if not isinstance(objects, list):
        return False
    indices = set()
    for o in objects:
        if not isinstance(o, dict):
            return False
        idx = o.get("object_index")
        if type(idx) is not int or not 0 < idx < n or idx in indices:
            return False
        indices.add(idx)
        if not isinstance(o.get("class"), str) or not isinstance(o.get("raw_fields"), dict):
            return False
        if type(o.get("class_tag")) is not int or not 0 <= o["class_tag"] <= 65535:
            return False
        if type(o.get("token")) is not int or not 0 <= o["token"] < 2**32:
            return False
        if not (type(o.get("start")) is int and type(o.get("fields_end")) is int and
                0 <= o["start"] <= o["fields_end"] <= record["source"].get("body_bytes", -1)):
            return False
        edges = o.get("incoming_owner_graph_edges")
        if not isinstance(edges, list) or not edges:
            return False
        for e in edges:
            if not isinstance(e, dict):
                return False
            if (e.get("target_object_index") != idx or e.get("target_class_tag") != o["class_tag"] or
                    e.get("pointer_token") != o["token"]):
                return False
            if type(e.get("source_object_index")) is not int or not 0 <= e["source_object_index"] < n:
                return False
            if type(e.get("pointer_offset")) is not int or not 0 <= e["pointer_offset"] < record["source"].get("body_bytes", -1):
                return False
    return True


def direct_target(record, source_index, pointer, target_class):
    """Strict current owner graph pointer, never search by equal class/name alone."""
    if not isinstance(pointer, dict) or set(pointer) != {"offset", "pointer_token", "class_tag"}:
        return None
    offset, token, tag = (pointer.get(k) for k in ("offset", "pointer_token", "class_tag"))
    if (type(offset) is not int or type(token) is not int or type(tag) is not int or
            token <= 0 or offset < 0):
        return None
    matches = []
    for obj in record.get("setting_objects", []):
        if obj.get("class") != target_class or obj.get("class_tag") != tag or obj.get("token") != token:
            continue
        for edge in obj.get("incoming_owner_graph_edges", []):
            if (edge.get("source_object_index") == source_index and edge.get("pointer_offset") == offset
                    and edge.get("pointer_token") == token and edge.get("target_class_tag") == tag
                    and edge.get("target_object_index") == obj.get("object_index")):
                matches.append(obj)
    return matches[0] if len(matches) == 1 else None


def root_target(record, field, cls):
    return direct_target(record, 0, record["root_setting_fields"].get(field), cls)


def id_list(raw, *, positive):
    if not isinstance(raw, list):
        return None
    if any(not isinstance(v, dict) for v in raw):
        return None
    values = [signed_id(v) for v in raw]
    if any(a is None or (not valid_id(a) if positive else a == 0) for a in values):
        return None
    if len(set(values)) != len(values):
        return None
    return values


def pair_map(raw, *, positive):
    if not isinstance(raw, list):
        return None
    out = {}
    for row in raw:
        if (not isinstance(row, dict) or set(row) != {"first", "second"} or
                not isinstance(row["first"], dict)):
            return None
        k = signed_id(row["first"])
        if k is None or (not valid_id(k) if positive else k == 0) or k in out:
            return None
        out[k] = row["second"]
    return out


def saved_hidden(record):
    o = root_target(record, "m_oHiddenElementsViewSettings", "HiddenElementsViewSettings")
    if o is None:
        return {"status": "direct_owner_pointer_unresolved", "direct_saved_hidden_ids": None}
    raw = o["raw_fields"]
    local = id_list(raw.get("m_hiddenElements"), positive=True)
    foreign = raw.get("m_foreignElements")
    if local is None or not isinstance(foreign, list):
        return {"status": "raw_list_refused", "direct_saved_hidden_ids": None}
    return {"status": "direct_saved_native_list", "native_object_index": o["object_index"],
            "direct_saved_hidden_ids": local, "foreign_entries_raw": foreign,
            "scope": "serialized_local_id_list_not_effective_visibility"}


def saved_category_maps(record):
    o = root_target(record, "m_oGraphicOverrides", "GraphicOverrides")
    if o is None:
        return {"status": "direct_owner_pointer_unresolved", "maps": {}, "sets": {}}
    raw = o["raw_fields"]
    maps, sets, refused, missing = {}, {}, [], []
    for k in sorted(CATEGORY_ID_MAPS | CATEGORY_ID_SETS):
        if k not in raw:
            missing.append(k)
            continue
        if k in CATEGORY_ID_MAPS:
            values = pair_map(raw[k], positive=False)
            if values is None:
                refused.append(k)
            else:
                maps[k] = [{"stored_key_id": i, "raw_value": v} for i, v in values.items()]
        else:
            values = id_list(raw[k], positive=False)
            if values is None:
                refused.append(k)
            else:
                sets[k] = values
    return {"status": "direct_saved_graphic_maps", "native_object_index": o["object_index"],
            "maps": maps, "sets": sets, "refused_fields": refused, "missing_fields": missing,
            "scope": "serialized_graphic_key_ids_and_values_not_category_visibility"}


def saved_parameters(record):
    candidates = {}
    for cls, field in (("ParamValueSetInt", "m_pParamValueSetInt"),
                       ("ParamValueSetElementId", "m_pParamValueSetElementId")):
        obj = root_target(record, field, cls)
        if obj is None:
            continue
        raw = obj["raw_fields"]
        selected_ids = raw.get("selected_parameter_ids")
        if (not isinstance(selected_ids, list) or any(type(x) is not int for x in selected_ids) or
                len(selected_ids) != len(VIEW_PARAMETER_IDS) or set(selected_ids) != set(VIEW_PARAMETER_IDS)):
            continue
        rows = raw.get("m_paramSet")
        if (not isinstance(rows, list) or type(raw.get("raw_entry_count")) is not int or
                raw["raw_entry_count"] < len(rows)):
            continue
        for r in rows:
            if not isinstance(r, dict):
                continue
            pid = signed_id(r.get("m_paramId"))
            if pid in VIEW_PARAMETER_IDS:
                candidates.setdefault(pid, []).append((cls, obj["object_index"], r.get("m_value")))
    values = {}
    for pid, (name, expected_cls) in VIEW_PARAMETER_IDS.items():
        rows = candidates.get(pid, [])
        if len(rows) != 1 or rows[0][0] != expected_cls:
            values[name] = {"status": "absent_or_ambiguous_current_owner_parameter", "built_in_id": pid}
            continue
        cls, index, value = rows[0]
        val = value if cls == "ParamValueSetInt" else optional_id(value)
        if (type(val) is not int or (cls == "ParamValueSetElementId" and not valid_id(val))):
            values[name] = {"status": "invalid_native_parameter_value", "built_in_id": pid}
            continue
        values[name] = {"status": "direct_saved_parameter", "built_in_id": pid,
                        "native_parameter_set_object_index": index, "stored_raw_value": val,
                        "api_enum_label": (DETAIL_ENUM if name == "detail" else DISCIPLINE_ENUM if name == "discipline" else {}).get(val),
                        "scope": "saved_value_only_not_effective_template_or_visibility"}
    return values


def setting_slots(record, parent, slot_class):
    """Resolve every stored array pointer exactly; an unsupported member refuses slot indexing."""
    pointers = parent["raw_fields"].get("m_oaSettings")
    if not isinstance(pointers, list):
        return None
    slots = [direct_target(record, parent["object_index"], p, slot_class) for p in pointers]
    if any(o is None for o in slots) or len({o["object_index"] for o in slots}) != len(slots):
        return None
    return slots


def graphic_value(record, slot):
    p = slot["raw_fields"].get("m_pOverrideGraphicSettings")
    return direct_target(record, slot["object_index"], p, "OverrideGraphicSettings")


def saved_ad_hoc(record):
    parent = root_target(record, "m_oAdHocOverrides", "AdHocOverrides")
    if parent is None:
        return {"status": "direct_owner_pointer_unresolved", "element_settings": []}
    slots = setting_slots(record, parent, "AdHocGraphicSettings")
    mapping = pair_map(parent["raw_fields"].get("m_elementMap"), positive=True)
    if slots is None or mapping is None or any(type(i) is not int or not 0 <= i < len(slots) for i in mapping.values()):
        return {"status": "stored_slot_map_refused", "element_settings": []}
    counts = Counter(mapping.values())
    # Independent serialized ref counters corroborate the alleged array indexing.
    if any(type(slot["raw_fields"].get("m_nRefCounter")) is not int or
           slot["raw_fields"].get("m_nRefCounter") != counts.get(i, 0)
           for i, slot in enumerate(slots)):
        return {"status": "stored_other_or_stale_ref_counter", "element_settings": []}
    values = [graphic_value(record, slot) for slot in slots]
    if any(o is None for i,o in enumerate(values) if counts[i] > 0):
        return {"status": "stored_override_pointer_refused", "element_settings": []}
    return {"status": "direct_stored_slot_map_with_refcounter_agreement",
            "native_object_index": parent["object_index"],
            "element_settings": [{"native_element_id": eid, "raw_setting_slot": i,
                                  "setting_object_index": slots[i]["object_index"],
                                  "graphic_settings_object_index": values[i]["object_index"]}
                                 for eid, i in mapping.items()],
            "scope": "serialized_slot_bindings_not_effective_override_or_visibility"}


def saved_filters(record):
    parent = root_target(record, "m_oFilterOverrides", "FilterOverrides")
    if parent is None:
        return {"status": "direct_owner_pointer_unresolved", "bindings": []}
    slots = setting_slots(record, parent, "FilterGraphicSettings")
    if slots is None:
        return {"status": "stored_filter_settings_pointer_refused", "bindings": []}
    rows = []
    ids = set()
    for slot in slots:
        raw = slot["raw_fields"]
        fid = optional_id(raw.get("m_filterElemId"))
        override = graphic_value(record, slot)
        if fid is None or fid in ids or override is None:
            return {"status": "stored_filter_binding_refused", "bindings": []}
        ids.add(fid)
        enabled = raw.get("m_bEnabledFlag")
        visible = raw.get("m_bVisibilityFlag")
        if type(enabled) is not bool or type(visible) is not bool:
            return {"status": "stored_filter_flags_refused", "bindings": []}
        rows.append({"native_filter_id": fid, "serialized_enabled_flag": enabled,
                     "serialized_visibility_flag": visible,
                     "setting_object_index": slot["object_index"],
                     "graphic_settings_object_index": override["object_index"]})
    return {"status": "direct_saved_filter_bindings", "native_object_index": parent["object_index"],
            "bindings": rows, "scope": "serialized_filter_bindings_and_flags_not_filter_results"}


def filter_record(records, fid):
    row = records.get(fid)
    if (row is None or not owner_record_valid(row) or
            row["class"] not in {"ParameterFilterElement", "SelectionFilterElement"}):
        return {"native_id": fid, "status": "named_filter_record_unavailable_or_refused"}
    return {"native_id": fid, "status": "raw_named_filter_owner_record", "record": row}


def measured_crop_flag(manifest, viewer):
    # #1117 independent Revit 2020 API truth: all 11 crop-active owners
    # stored flags 7; 3 crop-inactive owners stored flags 5 (mask 2 differs).
    # Bit 0 is constant in the witness; CropBoxVisible true for all is
    # not sufficient to prove the semantics of bit 0. Never extrapolate
    # the mask to other save/layout releases or apply it to the preview.
    if (manifest["source_release"], manifest["layout_release"]) != (2020, 2020):
        return {"status": "outside_measured_2020_layout"}
    if viewer.get("status") != "raw_named_owner_record":
        return {"status": "native_viewer_unavailable"}
    fields = viewer["record"]["root_setting_fields"]
    raw = fields.get("m_viewerFlags")
    if type(raw) is not int or raw not in (5, 7):
        return {"status": "outside_measured_2020_raw_flag_values", "raw_flags": raw}
    bounded = fields.get("m_boundedSpace")
    active = bounded.get("m_boundActive") if isinstance(bounded, dict) else None
    mask_active = bool(raw & 2)
    if not (isinstance(active, list) and len(active) == 3 and
            all(isinstance(axis, list) and len(axis) == 2 and
                all(type(b) is bool for b in axis) for axis in active) and
            all(b is mask_active for axis in active[:2] for b in axis)):
        return {"status": "unqualified_native_xy_bounds", "raw_flags": raw}
    return {"status": "measured_2020_mask2_and_xy_bounds_observation", "raw_flags": raw,
            "crop_active_flag_observed": mask_active, "mask": 2, "raw_bounds_active": active,
            "scope": "native_2020_crop_active_flag_only_not_effective_visibility"}


def preview_hidden_overlap(plan, manifest_path, hidden):
    if manifest_path is None or plan.get("status") != "exported_preview":
        return {"status": "preview_not_available"}
    filename = f"view-{plan['view_id']}.svg"
    if plan.get("svg_file") != filename or plan.get("preview") is None:
        return {"status": "preview_identity_refused"}
    path = manifest_path.parent / filename
    if path.is_symlink() or not path.is_file():
        return {"status": "preview_unavailable_or_symlink"}
    try:
        before = stat_key(path)
        measured = validate_svg(path, plan)
        if measured["sha256"] != plan["preview"].get("sha256"):
            return {"status": "preview_hash_refused"}
        if hidden["status"] != "direct_saved_native_list":
            return {"status": "direct_saved_hidden_list_unavailable"}
        preview_ids = {int(g.get("data-element-id")) for g in ET.parse(path).getroot().findall(SVG+"g")}
        if before != stat_key(path) or sha_file(path) != measured["sha256"]:
            return {"status": "preview_changed_during_validation"}
        overlap = sorted(preview_ids & set(hidden["direct_saved_hidden_ids"]))
        return {"status": "measured_overlap_only", "preview_element_count": len(preview_ids),
                "direct_saved_hidden_ids_drawn_in_preview": overlap,
                "scope": "preview_overlap_with_serialized_list_not_native_view_membership"}
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError):
        return {"status": "preview_validation_refused"}


def scan_census(path, manifest_ids, manifest):
    before = stat_key(path)
    digest = sha_file(path)
    records = {}
    seen = set()
    summary = None
    first = None
    selected_bytes = 0
    for row, count in read_lines(path):
        kind = row.get("kind")
        require(summary is None, "data after native census summary")
        if first is None:
            require(kind == "header", "native census header missing")
            first = row
            require(row.get("schema_version") == 1 and
                    row.get("semantic_scope") == "raw_current_owner_view_context_only" and
                    row.get("effective_visibility") == "not_evaluated",
                    "unsupported native context census")
            require(row.get("source_sha256") == manifest["source_sha256"] and
                    row.get("source_bytes") == manifest["source_bytes"] and
                    row.get("source_release") == manifest["source_release"],
                    "native census belongs to another source model")
        elif kind == "record":
            rid = row.get("id")
            require(valid_id(rid) and rid not in seen, "duplicate or invalid native census record ID")
            seen.add(rid)
            if rid in manifest_ids:
                selected_bytes += count
                require(selected_bytes <= MAX_SELECTED_BYTES, "selected view evidence exceeds reader budget")
                records[rid] = row
        elif kind == "summary":
            summary = row
            require(row.get("source_stable") is True and row.get("source_sha256") == manifest["source_sha256"],
                    "native census source changed or was not verified")
            require(row.get("layout_release") == manifest["layout_release"],
                    "native census layout release disagrees with manifest")
            require(row.get("effective_visibility") == "not_evaluated" and
                    row.get("emitted_records") == len(seen),
                    "native census count or scope mismatch")
        else:
            raise ValueError("unexpected native census row")
    require(first is not None and summary is not None, "incomplete native census")
    # Resolve only independently named native Viewer/Template record identities;
    # settings are never propagated through those references.
    links = set()
    for r in records.values():
        if owner_record_valid(r):
            fields = r["root_setting_fields"]
            for field in ("m_viewerId", "m_viewTemplateId"):
                ref = optional_id(fields.get(field))
                if ref and ref not in records:
                    links.add(ref)
            for binding in saved_filters(r)["bindings"]:
                if binding["native_filter_id"] not in records:
                    links.add(binding["native_filter_id"])
    if links:
        for row, count in read_lines(path):
            if row.get("kind") == "record" and row.get("id") in links:
                selected_bytes += count
                require(selected_bytes <= MAX_SELECTED_BYTES, "linked view evidence exceeds reader budget")
                records[row["id"]] = row
    require(before == stat_key(path) and digest == sha_file(path),
            "native census changed during scan")
    return records, first, summary


def plan_matches(row, record):
    if row.get("native_class") != "DBViewPlan" or row.get("kind") != "plan":
        return False, "not_native_plan_scope"
    if record is None:
        return False, "native_context_record_unavailable"
    if not owner_record_valid(record, "DBViewPlan"):
        return False, "native_context_record_refused_or_invalid"
    f = record["root_setting_fields"]
    if f.get("m_viewName") != row.get("name"):
        return False, "native_view_name_disagrees"
    expected_scale = row.get("scale_reciprocal")
    scale = f.get("m_scale")
    if (expected_scale is not None and
            not (finite(scale) and finite(expected_scale) and close(scale, expected_scale, 1e-10))):
        return False, "native_view_scale_disagrees"
    if optional_id(f.get("m_genElemId")) != row.get("associated_level_id"):
        return False, "native_associated_level_disagrees"
    if optional_id(f.get("m_viewTemplateId")) != optional_id(row.get("template_id")):
        return False, "native_template_reference_disagrees"
    expected_template = row.get("is_template")
    if expected_template is not None and f.get("m_isTemplate") is not expected_template:
        return False, "native_template_flag_disagrees"
    return True, None


def linked_record(records, ref, *, kind):
    if ref is None:
        return {"native_id": None, "status": "no_positive_native_reference"}
    row = records.get(ref)
    if row is None or not owner_record_valid(row):
        return {"native_id": ref, "status": "named_native_record_unavailable_or_refused"}
    if kind == "viewer" and row["class"] not in VIEWER_CLASSES:
        return {"native_id": ref, "status": "named_native_record_class_unqualified"}
    if kind == "template" and not row["class"].startswith("DBView"):
        return {"native_id": ref, "status": "named_native_record_class_unqualified"}
    return {"native_id": ref, "status": "raw_named_owner_record", "record": row}


def build(manifest, records, summary, manifest_sha256, manifest_path=None):
    rows = []
    for plan in manifest["plans"]:
        vid = plan["view_id"]
        record = records.get(vid)
        matches, reason = plan_matches(plan, record)
        out = {
            "view_id": vid, "name": plan.get("name"),
            "effective_visibility": "not_evaluated", "applied_to_preview": False,
            "status": "raw_native_context_linked" if matches else "refused",
            "reason": reason,
            "owner_record": None, "viewer_record": None, "template_record": None,
            "saved_view_parameters": None, "saved_hidden_elements": None,
            "saved_category_graphic_maps": None, "saved_element_override_slots": None,
            "saved_filter_bindings": None, "measured_2020_crop_activity": None,
            "preview_saved_hidden_overlap": None,
        }
        if matches:
            fields = record["root_setting_fields"]
            viewer = linked_record(records, optional_id(fields.get("m_viewerId")), kind="viewer")
            hidden = saved_hidden(record)
            filters = saved_filters(record)
            for binding in filters["bindings"]:
                binding["filter_record"] = filter_record(records, binding["native_filter_id"])
            out.update(
                owner_record=record, viewer_record=viewer,
                template_record=linked_record(records, optional_id(fields.get("m_viewTemplateId")), kind="template"),
                saved_view_parameters=saved_parameters(record),
                saved_hidden_elements=hidden,
                saved_category_graphic_maps=saved_category_maps(record),
                saved_element_override_slots=saved_ad_hoc(record),
                saved_filter_bindings=filters,
                measured_2020_crop_activity=measured_crop_flag(manifest, viewer),
                preview_saved_hidden_overlap=preview_hidden_overlap(plan, manifest_path, hidden),
            )
        rows.append(out)
    return {
        "schema_version": SCHEMA_VERSION, "kind": "native_plan_saved_view_context",
        "source_sha256": manifest["source_sha256"], "source_bytes": manifest["source_bytes"],
        "source_release": manifest["source_release"], "layout_release": manifest["layout_release"],
        "plan_manifest_sha256": manifest_sha256,
        "effective_visibility": "not_evaluated", "applied_to_preview": False,
        "limitations": LIMITATIONS, "native_census_diagnostics": summary,
        "plans": rows, "status_counts": dict(Counter(r["status"] for r in rows)),
    }


def execute(args):
    source = args.input.resolve(strict=True)
    require(source.is_file() and source.suffix.lower() == ".rvt", "source must be an existing RVT")
    manifest_path = args.manifest.resolve(strict=True)
    manifest, ids, mh = read_manifest(manifest_path)
    before = stat_key(source)
    require(before[0] == manifest["source_bytes"] and sha_file(source) == manifest["source_sha256"],
            "plan manifest does not match selected source RVT")
    output = args.output.absolute()
    require(output.suffix.lower() == ".json" and not output.exists() and not output.is_symlink(),
            "output must be a new .json file")
    if args.probe is not None:
        probe = args.probe.resolve(strict=True)
        require(probe.is_file(), "compiled probe executable missing")
        with tempfile.TemporaryDirectory(prefix=".view-context-", dir=output.parent) as temp:
            draft = Path(temp) / "native-context.jsonl"
            with draft.open("xb") as target:
                proc = subprocess.run([str(probe), str(source)], stdout=target, stderr=subprocess.PIPE,
                                      timeout=args.timeout, check=False)
            require(proc.returncode == 0, "native view context probe failed: " +
                    proc.stderr.decode("utf-8", errors="replace")[-2000:])
            records, _, summary = scan_census(draft, ids, manifest)
    else:
        records, _, summary = scan_census(args.census.resolve(strict=True), ids, manifest)
    require(before == stat_key(source) and sha_file(source) == manifest["source_sha256"] and
            sha_file(manifest_path) == mh, "source or manifest changed during native context extraction")
    result = build(manifest, records, summary, mh, manifest_path)
    write_json_exclusive(output, result)
    print(f"wrote {output}: {result['status_counts']}", file=sys.stderr)
    return 0 if all(r["status"] == "raw_native_context_linked" for r in result["plans"]) else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--manifest", type=Path, required=True, help="same-source plan list/export manifest")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--probe", type=Path, help="compiled probe_m12_view_context")
    group.add_argument("--census", type=Path, help="previous successful same-source JSONL census")
    p.add_argument("-o", "--output", type=Path, required=True, help="new JSON sidecar (never overwrite)")
    p.add_argument("--timeout", type=float, default=None)
    args = p.parse_args(argv)
    if args.timeout is not None and (not finite(args.timeout) or args.timeout <= 0):
        p.error("--timeout must be finite and positive")
    try:
        return execute(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
