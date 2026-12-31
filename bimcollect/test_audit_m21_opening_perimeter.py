"""Small negative contracts for the independent M21 perimeter oracle."""
import unittest
import ifcopenshell
from audit_m21_opening_perimeter import close, unique, raw_quantity_sets

class TestM21OpeningPerimeter(unittest.TestCase):
    def test_close_requires_positive_finite_exact_units_value(self):
        self.assertTrue(close(4.2672,4.267200000000005))
        self.assertFalse(close(4.2672,4.2673))
        for x in [None,0,-1,float("nan"),float("inf"),True]:
            self.assertFalse(close(4.2672,x))

    def test_duplicate_identity_refused(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            unique([{"id":1},{"id":1}], lambda r:r["id"])

    def test_raw_qto_includes_all_quantity_values_not_just_profile(self):
        model=ifcopenshell.file(schema="IFC4")
        q=model.create_entity("IfcQuantityCount",Name="Count",CountValue=1)
        s=model.create_entity("IfcElementQuantity", GlobalId=ifcopenshell.guid.new(),
                              Name="Qto_Test", Quantities=[q])
        before=raw_quantity_sets(model)
        q.CountValue=2
        self.assertNotEqual(before,raw_quantity_sets(model))
        q2=model.create_entity("IfcQuantityCount",Name="Count",CountValue=3)
        s.Quantities=(q,q2)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            raw_quantity_sets(model)

if __name__=="__main__":
    unittest.main()
