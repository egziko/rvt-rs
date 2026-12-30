"""Synthetic strict source-census and cross-identity audit tests."""
import copy
import unittest
from audit_m11_opening_dimensions import (
    FIELDS, dimension_state, witness, rectangle, selected_rows, positive_id, model_index,
)


def census_dimension(field, status="unique_typed_double", value=3.0):
    counts = {
        "unique_typed_double": (1, 0, 0, 0),
        "unique_owner_family_double": (0, 1, 0, 1),
        "absent": (0, 0, 0, 0),
        "duplicate_raw_or_resolved": (2, 0, 0, 0),
        "unresolved_family_slot": (0, 1, 0, 0),
        "wrong_storage": (1, 0, 0, 0),
        "ambiguous_slot_scope": (0, 1, 0, 1),
    }[status]
    typed, slot, projected, resolved = counts
    return {"parameter_id": FIELDS[field], "status": status,
            "raw_value_feet": value if status.startswith("unique_") else None,
            "typed_occurrences": typed, "family_slot_occurrences": slot,
            "projected_occurrences": projected, "resolved_slot_occurrences": resolved,
            "raw_occurrences": typed + slot + projected, "resolved_occurrences": typed + resolved + projected}


def record(eid, cls, width, height, master=None):
    return {"record_id": eid, "class": cls, "status": "complete_owner_census",
            "native_master_symbol_id": master, "dimensions": {
                "Width": census_dimension("Width", *width), "Height": census_dimension("Height", *height)}}


def census():
    return {"schema_version": 1, "read_complete": True, "requested_ids": [1],
            "records": {"1": record(1, "FamilyInstance", ("absent",), ("absent",), 2),
                        "2": record(2, "FamilySymbol", ("unique_typed_double", 3.0), ("unique_owner_family_double", 7.0))}}


def sidecar(field, value, level="type", source=2):
    return {"field": field, "parameter_id": FIELDS[field], "level": level, "source_element_id": source,
            "source_class": "FamilySymbol" if level == "type" else "FamilyInstance",
            "identity_basis": "native_and_model_type_id" if level == "type" else "native_instance_id",
            "raw_value_feet": value, "review_required": True,
            "quantity": {"value": value * 0.3048, "unit": "m", "source": "decoded_native_builtin_parameter"}}


class TestWitness(unittest.TestCase):
    def test_exact_type_inheritance(self):
        result = witness(census(), {"native_dimension_parameters": [sidecar("Width", 3.0)]}, 1, 2, "Width")
        self.assertEqual(result["status"], "strict_native_nominal_review")
        self.assertEqual(result["previous_evidence_relation"], "agrees_previous_evidence")
        self.assertAlmostEqual(result["value"], 0.9144)
        self.assertTrue(result["review_required"])

    def test_new_review_not_qto(self):
        result = witness(census(), {}, 1, 2, "Width")
        self.assertEqual(result["previous_evidence_relation"], "not_previously_reported")
        self.assertTrue(result["review_required"])

    def test_unresolved_instance_blocks_type(self):
        c = census()
        c["records"]["1"]["dimensions"]["Width"] = census_dimension("Width", "unresolved_family_slot")
        result = witness(c, {}, 1, 2, "Width")
        self.assertEqual(result["status"], "instance_unresolved_family_slot")
        self.assertNotIn("value", result)

    def test_same_value_duplicates_block_type(self):
        c = census()
        c["records"]["1"]["dimensions"]["Width"] = census_dimension("Width", "duplicate_raw_or_resolved")
        self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "instance_duplicate_raw_or_resolved")

    def test_stale_type(self):
        self.assertEqual(witness(census(), {}, 1, 3, "Width")["status"], "uncorroborated_native_type")
        self.assertEqual(witness(census(), {}, 1, None, "Width")["status"], "uncorroborated_native_type")

    def test_wrong_record_class_or_id(self):
        for key, value in [("class", "FamilyInstance"), ("record_id", 3)]:
            c = census()
            c["records"]["2"][key] = value
            self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "type_owner_census_refused")

    def test_ambiguous_type_default(self):
        c = census()
        c["records"]["2"]["dimensions"]["Width"] = census_dimension("Width", "ambiguous_slot_scope")
        self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "type_ambiguous_slot_scope")

    def test_incomplete_read(self):
        c = census()
        c["read_complete"] = False
        self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "incomplete_native_read")

    def test_malformed_positive_count(self):
        c = census()
        c["records"]["2"]["dimensions"]["Width"]["raw_occurrences"] = 2
        self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "type_malformed_census")

    def test_malformed_absence_not_inherited(self):
        c = census()
        c["records"]["1"]["dimensions"]["Width"]["raw_value_feet"] = 4.0
        self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "instance_malformed_census")

    def test_invalid_numeric(self):
        for value in [0.0, -1.0, True, float("nan"), float("inf")]:
            c = census()
            c["records"]["2"]["dimensions"]["Width"]["raw_value_feet"] = value
            self.assertEqual(witness(c, {}, 1, 2, "Width")["status"], "type_malformed_census")

    def test_sidecar_mismatch_or_duplicate(self):
        for params in [[sidecar("Width", 4.0)], [sidecar("Width", 3.0), sidecar("Width", 3.0)]]:
            result = witness(census(), {"native_dimension_parameters": params}, 1, 2, "Width")
            self.assertEqual(result["status"], "conflicting_previous_evidence")

    def test_area_only_same_source_record(self):
        c = census()
        w, h = [witness(c, {}, 1, 2, f) for f in FIELDS]
        area = rectangle(w, h)
        self.assertEqual(area["status"], "strict_native_nominal_rectangle_review")
        self.assertAlmostEqual(area["value"], 21 * 0.3048**2)
        c["records"]["1"]["dimensions"]["Height"] = census_dimension("Height", "unique_typed_double", 7.0)
        self.assertEqual(rectangle(w, witness(c, {}, 1, 2, "Height"))["status"], "no_same_record_rectangle_witness")

    def test_scope_of_unique_instance(self):
        c = census()
        c["records"]["1"]["dimensions"]["Width"] = census_dimension("Width", "unique_owner_family_double", 4.0)
        self.assertEqual(witness(c, {}, 1, 2, "Width")["level"], "instance")

    def test_selected_unique_numeric_tags(self):
        rows = {"elements": [
            {"ifc_class": "IFCDOOR", "element_id": "1"},
            {"ifc_class": "IFCWINDOW", "element_id": "2"},
            {"ifc_class": "IFCWALL", "element_id": "2"},
            {"ifc_class": "IFCWINDOW", "element_id": "03"},
            {"ifc_class": "IFCDOOR", "element_id": None},
        ]}
        self.assertEqual(set(selected_rows(rows)), {1})
        for invalid in [True, "0", "-1", "001", "1.0", " 3", 0]:
            self.assertIsNone(positive_id(invalid))

    def test_generated_void_tag_is_not_a_duplicate_filling(self):
        class Element:
            def __init__(self, cls, tag, guid):
                self.cls, self.Tag, self.GlobalId = cls, tag, guid
            def is_a(self, cls=None):
                return self.cls if cls is None else self.cls == cls
        class Model:
            def __init__(self, entries):
                self.entries = entries
            def by_type(self, cls):
                return self.entries
        filling = Element("IfcDoor", "1", "door")
        void = Element("IfcOpeningElement", "1", "void")
        self.assertEqual(set(model_index(Model([filling, void]))), {"door"})
        self.assertFalse(model_index(Model([filling, void, Element("IfcWindow", "1", "window")])))
        self.assertFalse(model_index(Model([filling, Element("IfcOpeningElement", "1", "door")])))

    def alias_census(self):
        c = census()
        c["records"]["1"]["native_drawn_symbol_id"] = 3
        c["records"]["2"]["native_symbol_family_id"] = 10
        c["records"]["3"] = record(3, "FamilySymbol", ("absent",), ("unique_typed_double", 9.0))
        c["records"]["3"]["native_symbol_master_id"] = 2
        c["records"]["3"]["native_symbol_family_id"] = 10
        return c

    def test_master_variant_nominal_value_explicitly_not_effective_instance(self):
        c = self.alias_census()
        w, h = [witness(c, {}, 1, 3, f) for f in FIELDS]
        self.assertEqual(w["status"], "strict_native_master_type_nominal_review")
        self.assertEqual(w["measurement_scope"], "master_type_nominal_not_effective_instance")
        self.assertEqual(w["drawn_symbol_id"], 3)
        self.assertEqual(w["source_element_id"], 2)
        self.assertEqual(w["drawn_dimension_status"], "absent")
        self.assertEqual(h["drawn_dimension_status"], "differs_from_master_nominal")
        self.assertAlmostEqual(h["value"], 7.0 * 0.3048)
        self.assertEqual(rectangle(w, h)["status"], "strict_native_master_type_nominal_rectangle_review")
        self.assertTrue(rectangle(w, h)["review_required"])

    def test_variant_requires_actual_ifc_type(self):
        c = self.alias_census()
        self.assertEqual(witness(c, {}, 1, 4, "Width")["alias_refusal"], "drawn_symbol_does_not_match_ifc_type")
        self.assertEqual(witness(c, {}, 1, None, "Width")["alias_refusal"], "drawn_symbol_does_not_match_ifc_type")

    def test_variant_requires_current_raw_backreference_and_family(self):
        for key, val, reason in [
            ("native_symbol_master_id", 4, "drawn_variant_backref_uncorroborated"),
            ("native_symbol_family_id", 11, "drawn_variant_family_uncorroborated"),
            ("class", "FamilyInstance", "master_or_drawn_record_unavailable"),
            ("status", "owner_census_refused", "master_or_drawn_record_unavailable"),
        ]:
            c = self.alias_census()
            c["records"]["3"][key] = val
            self.assertEqual(witness(c, {}, 1, 3, "Width")["alias_refusal"], reason)

    def test_variant_own_override_blocks_type_nominal_candidate(self):
        c = self.alias_census()
        c["records"]["1"]["dimensions"]["Width"] = census_dimension("Width", "unresolved_family_slot")
        result = witness(c, {}, 1, 3, "Width")
        self.assertEqual(result["status"], "instance_unresolved_family_slot")

    def test_variant_master_duplicate_blocks_value(self):
        c = self.alias_census()
        c["records"]["2"]["dimensions"]["Width"] = census_dimension("Width", "duplicate_raw_or_resolved")
        self.assertEqual(witness(c, {}, 1, 3, "Width")["status"], "master_type_duplicate_raw_or_resolved")

    def test_rectangle_does_not_mix_master_nominal_and_instance(self):
        c = self.alias_census()
        c["records"]["1"]["dimensions"]["Width"] = census_dimension("Width", "unique_typed_double", 4.0)
        w, h = [witness(c, {}, 1, 3, f) for f in FIELDS]
        self.assertEqual(w["status"], "strict_native_nominal_review")
        self.assertEqual(h["status"], "strict_native_master_type_nominal_review")
        self.assertEqual(rectangle(w, h)["status"], "no_same_record_rectangle_witness")


if __name__ == "__main__":
    unittest.main()
