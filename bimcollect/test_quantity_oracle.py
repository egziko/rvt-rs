#!/usr/bin/env python3
"""Dependency-light quantity oracle contracts plus optional real IFC checks."""
import unittest
from types import SimpleNamespace
from quantity_oracle import DIMENSIONS, dimensional_qtos, quantity_relation, scale


class Entity:
    next_id = 1
    def __init__(self, kind, **attrs):
        self.kind = kind
        self._id = Entity.next_id
        Entity.next_id += 1
        self.__dict__.update(attrs)
    def id(self): return self._id
    def is_a(self, kind=None): return self.kind if kind is None else self.kind == kind


def si(unit_type, name, prefix=None):
    return Entity('IfcSIUnit', UnitType=unit_type, Name=name, Prefix=prefix)


def wall(set_name, **kwargs):
    qset = Entity('IfcElementQuantity', Name=set_name, Quantities=kwargs.pop('quantities'))
    return Entity('IfcWall', IsDefinedBy=[Entity('IfcRelDefinesByProperties', RelatingPropertyDefinition=qset)])


class QuantityOracleTests(unittest.TestCase):
    def test_si_dimensions_and_explicit_conversion_based_unit(self):
        millimetres = si('LENGTHUNIT','METRE','MILLI')
        square_mm = si('AREAUNIT','SQUARE_METRE','MILLI')
        cubic_mm = si('VOLUMEUNIT','CUBIC_METRE','MILLI')
        self.assertEqual(scale(millimetres, DIMENSIONS['IfcQuantityLength']), .001)
        self.assertEqual(scale(square_mm, DIMENSIONS['IfcQuantityArea']), 1e-6)
        self.assertEqual(scale(cubic_mm, DIMENSIONS['IfcQuantityVolume']), 1e-9)
        foot = Entity('IfcConversionBasedUnit', UnitType='LENGTHUNIT', ConversionFactor=SimpleNamespace(ValueComponent=SimpleNamespace(wrappedValue=.3048), UnitComponent=si('LENGTHUNIT','METRE')))
        q = Entity('IfcQuantityLength', Name='Length', LengthValue=10, Unit=foot)
        row = wall('BaseQuantities', quantities=[q])
        values, units, unresolved = dimensional_qtos(row, {'LENGTHUNIT':millimetres}, reference=True)
        self.assertEqual(values, {('Qto_WallBaseQuantities','Length'):3.048})
        self.assertEqual(units, {('Qto_WallBaseQuantities','Length'):'m'})
        self.assertFalse(unresolved)

    def test_missing_unit_or_dimension_mismatch_unavailable(self):
        missing = Entity('IfcQuantityLength', Name='Length', LengthValue=1, Unit=None)
        wrong = Entity('IfcQuantityArea', Name='Area', AreaValue=1, Unit=si('LENGTHUNIT','METRE'))
        invalid = Entity('IfcQuantityLength', Name='Width', LengthValue=float('nan'), Unit=si('LENGTHUNIT','METRE'))
        values, units, unresolved = dimensional_qtos(wall('Qto_WallBaseQuantities', quantities=[missing, wrong, invalid]), {})
        self.assertFalse(values); self.assertFalse(units)
        self.assertEqual(set(unresolved.values()), {'unsupported_or_missing_unit','invalid_quantity'})
        self.assertEqual(len(unresolved), 3)

    def test_dup_qto_key_never_silently_chosen(self):
        a = Entity('IfcQuantityLength', Name='Length', LengthValue=1, Unit=si('LENGTHUNIT','METRE'))
        values, _, bad = dimensional_qtos(wall('Qto_WallBaseQuantities', quantities=[a,a]), {})
        self.assertFalse(values); self.assertEqual(bad, {('Qto_WallBaseQuantities','Length'):'duplicate_qto_key'})

    def test_type_relationship_ignored(self):
        obj = Entity('IfcWall', IsDefinedBy=[Entity('IfcRelDefinesByType')])
        self.assertEqual(dimensional_qtos(obj, {}), ({},{},{}))

    def test_full_reference_census_includes_missing_wrong_and_unavailable(self):
        cand = ({'match':1.,'wrong':2.,'onlyc':3.,'mismatch':4.}, {'match':'m','wrong':'m','onlyc':'m','mismatch':'m'}, {'badc':'missing'})
        ref = ({'match':1.,'wrong':3.,'onlyr':4.,'mismatch':4.,'badc':5.}, {'match':'m','wrong':'m','onlyr':'m','mismatch':'m2','badc':'m'}, {'badref':'invalid'})
        counts = quantity_relation(cand, ref, lambda a,b: abs(a-b) < .01)
        self.assertEqual(counts['within_1pct'],1)
        self.assertEqual(counts['outside_1pct'],1)
        self.assertEqual(counts['missing_candidate'],1)
        self.assertEqual(counts['missing_reference'],1)
        self.assertEqual(counts['unit_mismatch'],1)
        self.assertEqual(counts['candidate_unresolved'],1)
        self.assertEqual(counts['reference_unresolved'],1)
        self.assertEqual(counts['reference_values'],5)
        self.assertEqual(counts['candidate_values'],4)

    def test_conversion_cycle_rejected(self):
        cycle = Entity('IfcConversionBasedUnit', UnitType='LENGTHUNIT')
        cycle.ConversionFactor = SimpleNamespace(ValueComponent=SimpleNamespace(wrappedValue=1), UnitComponent=cycle)
        self.assertIsNone(scale(cycle, DIMENSIONS['IfcQuantityLength']))


if __name__ == '__main__': unittest.main()
