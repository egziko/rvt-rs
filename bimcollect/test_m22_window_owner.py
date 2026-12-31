"""Small mutation checks for the independent 2027 source-owner oracle."""
import copy
import unittest
from audit_m22_window_perimeter import owner
from audit_m11_opening_dimensions import FIELDS

def state(field, value=None):
    return {
        "parameter_id": FIELDS[field], "typed_occurrences": 0,
        "family_slot_occurrences": int(value is not None),
        "projected_occurrences": 0,
        "resolved_slot_occurrences": int(value is not None),
        "raw_occurrences": int(value is not None),
        "resolved_occurrences": int(value is not None),
        "status": "unique_owner_family_double" if value is not None else "absent",
        "raw_value_feet": value,
    }

def census():
    def rec(id, kind, values):
        return {"record_id":id,"class":kind,"status":"complete_owner_census",
                "dimensions":{f:state(f,v) for f,v in zip(("Width","Height"),values)}}
    i=rec(1,"FamilyInstance",(None,None))
    i.update(native_master_symbol_id=2,native_drawn_symbol_id=3)
    m=rec(2,"FamilySymbol",(3.5,4.5))
    m.update(native_symbol_family_id=9)
    d=rec(3,"FamilySymbol",(3.5,4.5))
    d.update(native_symbol_family_id=9,native_symbol_master_id=2)
    return {"schema_version":1,"layout_release":2027,"saved_release":2027,
            "read_complete":True,"records":{"1":i,"2":m,"3":d}}

class OwnerMutationTests(unittest.TestCase):
    def test_positive(self):
        self.assertEqual(owner(census(),1,2),([3.5,4.5],2,3))
    def test_wrong_layout_release(self):
        c=census();c["layout_release"]=2026
        with self.assertRaisesRegex(ValueError,"incomplete"):owner(c,1,2)
    def test_incomplete(self):
        c=census();c["read_complete"]=False
        with self.assertRaisesRegex(ValueError,"incomplete"):owner(c,1,2)
    def test_wrong_master(self):
        with self.assertRaisesRegex(ValueError,"identity mismatch"):owner(census(),1,3)
    def test_missing_owner(self):
        c=census();del c["records"]["3"]
        with self.assertRaisesRegex(ValueError,"alias mismatch"):owner(c,1,2)
    def test_cross_family_drawn(self):
        c=census();c["records"]["3"]["native_symbol_family_id"]=10
        with self.assertRaisesRegex(ValueError,"alias mismatch"):owner(c,1,2)
    def test_own_slot_refuses_type_inheritance(self):
        c=census();c["records"]["1"]["dimensions"]["Width"]=state("Width",3.5)
        with self.assertRaisesRegex(ValueError,"not proven absent"):owner(c,1,2)
    def test_duplicate_raw_slot_refused(self):
        c=census();c["records"]["2"]["dimensions"]["Width"].update(family_slot_occurrences=2,raw_occurrences=2)
        with self.assertRaisesRegex(ValueError,"contradiction"):owner(c,1,2)
    def test_drawn_dimension_disagreement(self):
        c=census();c["records"]["3"]["dimensions"]["Height"]=state("Height",4.6)
        with self.assertRaisesRegex(ValueError,"contradiction"):owner(c,1,2)

if __name__=="__main__":
    unittest.main()
