"""Synthetic refusal and same-source join tests for saved view context."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from rvt_view_context import (build, linked_record, optional_id, owner_record_valid, plan_matches,
                              scan_census, signed_id, strict_json, main, saved_hidden, saved_parameters,
                              saved_category_maps, saved_ad_hoc, saved_filters, filter_record,
                              measured_crop_flag, VIEW_PARAMETER_IDS)

SHA = "a" * 64


def eid(n):
    return {"m_id": {"m_id64": n}}


def owner(rid, cls="DBViewPlan", **fields):
    return {
        "kind": "record", "id": rid, "class": cls, "status": "complete_owner_graph",
        "channel": 102, "source": {"body_sha256": SHA, "body_bytes": 2000},
        "root_setting_fields": {"m_id": eid(rid), **fields}, "object_count": 1,
        "reachable_object_count": 1, "setting_objects": [],
    }


def fixture():
    plan = {"view_id": 10, "name": "Ground plan", "native_class": "DBViewPlan", "kind": "plan",
            "is_template": False, "template_id": 20, "associated_level_id": 11,
            "scale_reciprocal": 0.01}
    manifest = {"schema_version": 1, "source_sha256": SHA, "source_bytes": 100,
                "source_release": 2024, "layout_release": 2024, "plans": [plan]}
    view = owner(10, m_viewName="Ground plan", m_scale=0.01, m_isTemplate=False,
                 m_genElemId=eid(11), m_viewTemplateId=eid(20), m_viewerId=eid(30),
                 m_detailLevel=2)
    viewer = owner(30, "Viewer", m_viewerFlags=3)
    template = owner(20, m_viewName="Template", m_isTemplate=True, m_detailLevel=3)
    return manifest, [view, viewer, template]


def save_census(path, records, manifest, **summary_updates):
    header = {"kind": "header", "schema_version": 1, "source_sha256": manifest["source_sha256"],
              "source_bytes": manifest["source_bytes"], "source_release": manifest["source_release"],
              "effective_visibility": "not_evaluated", "semantic_scope": "raw_current_owner_view_context_only"}
    summary = {"kind": "summary", "source_stable": True, "source_sha256": manifest["source_sha256"],
               "layout_release": manifest["layout_release"], "effective_visibility": "not_evaluated",
               "emitted_records": len(records), **summary_updates}
    path.write_text("\n".join(json.dumps(x) for x in [header, *records, summary])+"\n")


def pointer(index):
    return {"class_tag": 100+index, "pointer_token": 4294967295, "offset": index*10}


def node(r, index, cls, raw, parent=0):
    p = pointer(index)
    o = {"object_index": index, "class": cls, "class_tag": p["class_tag"], "token": p["pointer_token"],
         "start": 100+index*10, "fields_end": 109+index*10, "raw_fields": raw,
         "incoming_owner_graph_edges": [{"source_object_index": parent, "pointer_offset": p["offset"],
              "pointer_token": p["pointer_token"], "target_class_tag": p["class_tag"],
              "target_object_index": index}]}
    r["setting_objects"].append(o)
    r["object_count"] = r["reachable_object_count"] = len(r["setting_objects"])+1
    return o


class ViewContextTests(unittest.TestCase):
    def scan(self, manifest, records, **summary):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "census.jsonl"
            save_census(p, records, manifest, **summary)
            return scan_census(p, {10}, manifest)

    def test_link_exact_current_owner_and_named_references_no_inheritance(self):
        m, rows = fixture()
        rs, _, summary = self.scan(m, rows)
        result = build(m, rs, summary, SHA)
        r = result["plans"][0]
        self.assertEqual(r["status"], "raw_native_context_linked")
        self.assertEqual(r["owner_record"]["root_setting_fields"]["m_detailLevel"], 2)
        self.assertEqual(r["template_record"]["record"]["root_setting_fields"]["m_detailLevel"], 3)
        self.assertEqual(r["viewer_record"]["native_id"], 30)
        self.assertEqual(r["effective_visibility"], "not_evaluated")
        self.assertFalse(r["applied_to_preview"])

    def test_no_unverified_plan_owner_join(self):
        m, rows = fixture()
        for key, value in [("m_viewName", "wrong"), ("m_scale", 0.02),
                           ("m_isTemplate", True), ("m_genElemId", eid(99)),
                           ("m_viewTemplateId", eid(99)), ("m_id", eid(99))]:
            bad = copy.deepcopy(rows[0])
            bad["root_setting_fields"][key] = value
            self.assertFalse(plan_matches(m["plans"][0], bad)[0])

    def test_refused_owner_has_no_context(self):
        m, rows = fixture()
        rows[0]["status"] = "unsupported_graph"
        rs, _, summary = self.scan(m, rows)
        p = build(m, rs, summary, SHA)["plans"][0]
        self.assertEqual(p["status"], "refused")
        self.assertIsNone(p["owner_record"])

    def test_missing_named_reference_is_not_empty_template(self):
        m, rows = fixture()
        rs, _, summary = self.scan(m, rows[:1])
        p = build(m, rs, summary, SHA)["plans"][0]
        self.assertEqual(p["template_record"]["native_id"], 20)
        self.assertEqual(p["template_record"]["status"], "named_native_record_unavailable_or_refused")

    def test_named_wrong_class_refused(self):
        self.assertEqual(linked_record({30: owner(30, "Wall")}, 30, kind="viewer")["status"],
                         "named_native_record_class_unqualified")

    def test_duplicate_any_record_refused(self):
        m, rows = fixture()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.scan(m, rows + [rows[-1]])

    def test_unstable_source_and_count_refused(self):
        m, rows = fixture()
        for kw in ({"source_stable": False}, {"emitted_records": 99},
                   {"effective_visibility": "visible"}, {"layout_release": 2025}):
            with self.assertRaises(ValueError):
                self.scan(m, rows, **kw)

    def test_no_effect_from_uninterpreted_raw_fields(self):
        m, rows = fixture()
        rows[0]["root_setting_fields"]["m_visibility"] = 0
        rows[0]["object_count"] = rows[0]["reachable_object_count"] = 2
        rows[0]["setting_objects"] = [{
            "object_index": 1, "class": "GraphicOverrides", "class_tag": 100, "token": 9,
            "start": 100, "fields_end": 120, "raw_fields": {"m_visibility": 0},
            "incoming_owner_graph_edges": [{"source_object_index": 0, "pointer_offset": 50,
                "target_object_index": 1, "target_class_tag": 100, "pointer_token": 9}],
        }]
        rs, _, summary = self.scan(m, rows)
        result = build(m, rs, summary, SHA)
        self.assertEqual(result["plans"][0]["status"], "raw_native_context_linked")
        self.assertEqual(result["effective_visibility"], "not_evaluated")
        self.assertFalse(result["plans"][0]["applied_to_preview"])
        bad = copy.deepcopy(rows[0])
        bad["setting_objects"][0]["incoming_owner_graph_edges"][0]["target_class_tag"] = 200
        self.assertFalse(owner_record_valid(bad))

    def test_bad_pointer_bounds_refused(self):
        m, rows = fixture()
        rows[0]["object_count"] = rows[0]["reachable_object_count"] = 2
        rows[0]["setting_objects"] = [{
            "object_index": 1, "class": "GraphicOverrides", "class_tag": 100, "token": 9,
            "start": 100, "fields_end": 9999, "raw_fields": {},
            "incoming_owner_graph_edges": [{"source_object_index": 0, "pointer_offset": 10,
                "target_object_index": 1, "target_class_tag": 100, "pointer_token": 9}],
        }]
        self.assertFalse(owner_record_valid(rows[0]))

    def test_native_id_no_alias_or_float_coercion(self):
        self.assertEqual(signed_id(eid(2**53+1)), 2**53+1)
        self.assertIsNone(signed_id({"m_id": 1, "m_id64": 2}))
        self.assertIsNone(signed_id({"m_id": 1.0}))
        self.assertIsNone(optional_id(eid(-1)))
        self.assertIsNone(optional_id(True))

    def test_duplicate_or_nonfinite_json_refused(self):
        for invalid in ('{"x":1,"x":2}', '{"x":NaN}'):
            with self.assertRaises(ValueError):
                strict_json(invalid)

    def test_exact_direct_saved_hidden_list_and_duplicates_refused(self):
        _, rows = fixture()
        r = rows[0]
        r["root_setting_fields"]["m_oHiddenElementsViewSettings"] = pointer(1)
        h = node(r, 1, "HiddenElementsViewSettings", {"m_hiddenElements": [eid(42), eid(99)], "m_foreignElements": []})
        self.assertEqual(saved_hidden(r)["direct_saved_hidden_ids"], [42,99])
        h["raw_fields"]["m_hiddenElements"].append(eid(42))
        self.assertIsNone(saved_hidden(r)["direct_saved_hidden_ids"])
        h["raw_fields"]["m_hiddenElements"] = [42]  # no untyped integer guessing
        self.assertIsNone(saved_hidden(r)["direct_saved_hidden_ids"])
        r["root_setting_fields"]["m_oHiddenElementsViewSettings"]["offset"] += 1
        self.assertEqual(saved_hidden(r)["status"], "direct_owner_pointer_unresolved")

    def test_exact_saved_category_maps_and_sets_no_semantics(self):
        _, rows = fixture()
        r = rows[0]
        r["root_setting_fields"]["m_oGraphicOverrides"] = pointer(1)
        o = node(r,1,"GraphicOverrides",{"m_surfacesTransparency":[{"first":eid(-2000011),"second":100}],
                                              "m_halftones":[eid(-2000200)]})
        g = saved_category_maps(r)
        self.assertEqual(g["maps"]["m_surfacesTransparency"], [{"stored_key_id":-2000011,"raw_value":100}])
        self.assertEqual(g["sets"]["m_halftones"],[-2000200])
        o["raw_fields"]["m_halftones"].append(eid(-2000200))
        self.assertIn("m_halftones", saved_category_maps(r)["refused_fields"])

    def test_parameter_owner_pointer_storage_and_uniqueness(self):
        _, rows = fixture()
        r = rows[0]
        f = r["root_setting_fields"]
        f["m_pParamValueSetInt"] = pointer(1)
        f["m_pParamValueSetElementId"] = pointer(2)
        i = node(r,1,"ParamValueSetInt",{"selected_parameter_ids":list(VIEW_PARAMETER_IDS),"raw_entry_count":3,
            "m_paramSet":[{"m_paramId":eid(-1011002),"m_value":2},{"m_paramId":eid(-1005163),"m_value":4095}]})
        e = node(r,2,"ParamValueSetElementId",{"selected_parameter_ids":list(VIEW_PARAMETER_IDS),"raw_entry_count":2,
            "m_paramSet":[{"m_paramId":eid(-1012102),"m_value":eid(101)},{"m_paramId":eid(-1012103),"m_value":eid(102)}]})
        p = saved_parameters(r)
        self.assertEqual(p["detail"]["api_enum_label"], "Medium")
        self.assertEqual(p["discipline"]["api_enum_label"], "Coordination")
        self.assertEqual(p["phase"]["stored_raw_value"], 101)
        self.assertEqual(p["phase_filter"]["stored_raw_value"], 102)
        i["raw_fields"]["m_paramSet"].append({"m_paramId":eid(-1011002),"m_value":2})
        self.assertNotIn("stored_raw_value", saved_parameters(r)["detail"])
        e["raw_fields"]["m_paramSet"][1]["m_value"] = eid(-1)
        self.assertEqual(saved_parameters(r)["phase_filter"]["status"], "invalid_native_parameter_value")

    def test_ad_hoc_slot_map_requires_refcounter_and_exact_pointer(self):
        _, rows = fixture()
        r = rows[0]
        r["root_setting_fields"]["m_oAdHocOverrides"] = pointer(1)
        parent = node(r,1,"AdHocOverrides",{"m_elementMap":[{"first":eid(42),"second":0}], "m_oaSettings":[pointer(2)]})
        slot = node(r,2,"AdHocGraphicSettings",{"m_nRefCounter":1,"m_pOverrideGraphicSettings":pointer(3)},parent=1)
        node(r,3,"OverrideGraphicSettings",{},parent=2)
        s = saved_ad_hoc(r)
        self.assertEqual(s["status"], "direct_stored_slot_map_with_refcounter_agreement")
        self.assertEqual(s["element_settings"][0]["native_element_id"],42)
        slot["raw_fields"]["m_nRefCounter"] = 2
        self.assertEqual(saved_ad_hoc(r)["status"], "stored_other_or_stale_ref_counter")
        slot["raw_fields"]["m_nRefCounter"] = 1
        parent["raw_fields"]["m_elementMap"][0]["second"] = 1
        self.assertEqual(saved_ad_hoc(r)["status"], "stored_slot_map_refused")

    def test_filter_binding_and_flags_require_exact_pointer(self):
        _, rows = fixture()
        r = rows[0]
        r["root_setting_fields"]["m_oFilterOverrides"] = pointer(1)
        node(r,1,"FilterOverrides",{"m_oaSettings":[pointer(2)]})
        slot = node(r,2,"FilterGraphicSettings",{"m_filterElemId":eid(77),
            "m_bEnabledFlag":True,"m_bVisibilityFlag":False,"m_pOverrideGraphicSettings":pointer(3)},parent=1)
        node(r,3,"OverrideGraphicSettings",{},parent=2)
        b = saved_filters(r)["bindings"][0]
        self.assertEqual(b["native_filter_id"],77)
        self.assertIs(b["serialized_enabled_flag"],True)
        self.assertIs(b["serialized_visibility_flag"],False)
        self.assertEqual(filter_record({77:owner(77,"ParameterFilterElement")},77)["status"],"raw_named_filter_owner_record")
        slot["raw_fields"]["m_bVisibilityFlag"] = 0
        self.assertEqual(saved_filters(r)["status"],"stored_filter_flags_refused")
        slot["raw_fields"]["m_bVisibilityFlag"] = False
        slot["raw_fields"]["m_pOverrideGraphicSettings"]["offset"] += 1
        self.assertEqual(saved_filters(r)["status"],"stored_filter_binding_refused")

    def test_measured_2020_crop_activity_scope_and_negative(self):
        m, rows = fixture()
        m["source_release"] = m["layout_release"] = 2020
        v = linked_record({30:owner(30,"Viewer",m_viewerFlags=5,m_boundedSpace={"m_boundActive":[[False,False],[False,False],[False,False]]})},30,kind="viewer")
        self.assertIs(measured_crop_flag(m,v)["crop_active_flag_observed"],False)
        v["record"]["root_setting_fields"]["m_viewerFlags"] = 7
        self.assertEqual(measured_crop_flag(m,v)["status"],"unqualified_native_xy_bounds")
        v["record"]["root_setting_fields"]["m_boundedSpace"]["m_boundActive"] = [[True,True],[True,True],[False,False]]
        self.assertIs(measured_crop_flag(m,v)["crop_active_flag_observed"],True)
        v["record"]["root_setting_fields"]["m_viewerFlags"] = 3
        self.assertEqual(measured_crop_flag(m,v)["status"],"outside_measured_2020_raw_flag_values")
        m["source_release"] = 2024
        self.assertEqual(measured_crop_flag(m,v)["status"],"outside_measured_2020_layout")

    def test_actual_cli_exclusive_output_and_source_match(self):
        m, rows = fixture()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "source.rvt"
            src.write_bytes(b"native test input")
            m.update(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(), source_bytes=src.stat().st_size)
            manifest, census, output = root / "manifest.json", root / "context.jsonl", root / "report.json"
            manifest.write_text(json.dumps(m))
            save_census(census, rows, m)
            argv = [str(src), "--manifest", str(manifest), "--census", str(census), "-o", str(output)]
            self.assertEqual(main(argv), 0)
            old = output.read_bytes()
            self.assertEqual(main(argv), 2)
            self.assertEqual(output.read_bytes(), old)
            src.write_bytes(b"changed")
            bad = root / "bad.json"
            self.assertEqual(main([*argv[:-1], str(bad)]), 2)
            self.assertFalse(bad.exists())


if __name__ == "__main__":
    unittest.main()
