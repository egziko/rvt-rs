"""Synthetic independent opening-only A/B gate tests."""
import copy
import unittest
from audit_m11_opening_alias_delta import SOURCE, NAMES, verify, conflict_fields


class Ifc:
    def __init__(self, cls, tag=None, guid=None, **attributes):
        self.cls, self.Tag, self.GlobalId = cls, tag, guid
        self.__dict__.update(attributes)

    def is_a(self, cls=None):
        return self.cls if cls is None else self.cls == cls


class Model:
    def __init__(self):
        t = Ifc("IfcDoorType", "3", "type")
        self.door = Ifc("IfcDoor", "1", "item", IsTypedBy=[Ifc("IfcRelDefinesByType", RelatingType=t)])
        self.void = Ifc("IfcOpeningElement", "1", "void")

    def by_type(self, cls):
        return [self.door, self.void]


def dim(pid, raw):
    count = int(raw is not None)
    return {"parameter_id": pid, "raw_occurrences": count, "resolved_occurrences": count,
            "typed_occurrences": count, "family_slot_occurrences": 0, "projected_occurrences": 0,
            "resolved_slot_occurrences": 0, "status": "unique_typed_double" if count else "absent",
            "raw_value_feet": raw}


def dims(w, h):
    return {"Width": dim(-1001301, w), "Height": dim(-1001300, h)}


def census():
    return {"schema_version": 1, "saved_release": 2024, "layout_release": 2023, "read_complete": True,
            "records": {
                "1": {"class": "FamilyInstance", "status": "complete_owner_census", "record_id": 1,
                      "native_master_symbol_id": 2, "native_drawn_symbol_id": 3, "dimensions": dims(None, None)},
                "2": {"class": "FamilySymbol", "status": "complete_owner_census", "record_id": 2,
                      "native_symbol_family_id": 7, "dimensions": dims(3.0, 7.0)},
                "3": {"class": "FamilySymbol", "status": "complete_owner_census", "record_id": 3,
                      "native_symbol_family_id": 7, "native_symbol_master_id": 2, "dimensions": dims(3.0, 7.0)},
            }}


def pair():
    old = {"schema_version": 1, "coverage_by_class": {"IFCDOOR": {
        "elements": 1, "reported_fields": 0, "expected_fields": 3, "missing_fields": 3,
        "missing_fields_with_review_alternative": 1,
    }}, "elements": [{
        "element_id": "1", "ifc_global_id": "item", "ifc_class": "IFCDOOR",
        "quantities": {}, "missing_fields": ["Width", "Height", "Area"],
        "review_alternatives": [{"name": "ifc_overall_width", "candidate_for": "Width",
                                 "quantity": {"value": 1.1, "unit": "m", "source": "overall"},
                                 "review_required": True}],
        "conflicting_fields": [],
    }]}
    new = copy.deepcopy(old)
    w, h = 3 * 0.3048, 7 * 0.3048
    for f, v in {"Width": w, "Height": h, "Area": w * h}.items():
        new["elements"][0]["review_alternatives"].append({
            "name": NAMES[f], "candidate_for": f, "quantity": {"value": v,
                "unit": "m2" if f == "Area" else "m", "source": SOURCE}, "review_required": True,
        })
    new["elements"][0]["conflicting_fields"] = conflict_fields(new["elements"][0])
    new["coverage_by_class"]["IFCDOOR"]["missing_fields_with_review_alternative"] = 3
    return old, new


class TestDelta(unittest.TestCase):
    def test_review_only(self):
        old, new = pair()
        result = verify(old, new, census(), Model())
        self.assertEqual(result["added_review_fields"], 3)
        self.assertEqual(result["counts"]["IFCDOOR/previously_no_alternative"], 2)
        self.assertEqual(result["counts"]["IFCDOOR/additional_conflicts"], 1)

    def test_variant_differs_disallow_additions(self):
        old, new = pair()
        c = census()
        c["records"]["3"]["dimensions"]["Width"]["raw_value_feet"] = 3.000000000001
        with self.assertRaises(AssertionError):
            verify(old, new, c, Model())

    def test_new_standard_quantity_not_allowed(self):
        old, new = pair()
        new["elements"][0]["quantities"]["Width"] = {"value": 3.0}
        with self.assertRaises(AssertionError):
            verify(old, new, census(), Model())

    def test_wrong_source_not_allowed(self):
        old, new = pair()
        new["elements"][0]["review_alternatives"][-1]["quantity"]["source"] = "guess"
        with self.assertRaises(AssertionError):
            verify(old, new, census(), Model())

    def test_conflict_and_coverage_must_recompute(self):
        old, new = pair()
        new["elements"][0]["conflicting_fields"] = []
        with self.assertRaises(AssertionError):
            verify(old, new, census(), Model())
        old, new = pair()
        new["coverage_by_class"]["IFCDOOR"]["missing_fields_with_review_alternative"] = 1
        with self.assertRaises(AssertionError):
            verify(old, new, census(), Model())


if __name__ == "__main__":
    unittest.main()
