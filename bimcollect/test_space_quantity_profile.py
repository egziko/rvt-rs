"""Exact IFC4 space profile naming and historical sidecar compatibility."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import ifcopenshell
import ifcopenshell.guid
import ifcopenshell.util.pset

from quantity_oracle import PROFILES, V3_PROFILES, profiles_for_takeoff
from audit_space_profile_v4 import compare_reports
from run_m10_regression import coverage as historical_coverage
from rvt_ifc_quality import audit
sys.path.insert(0, str(Path(__file__).resolve().parent / "production"))
from acceptance_gate import check_coverage, PROFILE_DIMENSIONS

DIMENSION = {"m": ("IfcQuantityLength", "LengthValue"),
             "m2": ("IfcQuantityArea", "AreaValue"),
             "m3": ("IfcQuantityVolume", "VolumeValue")}
GROSS = "GrossFloorArea"
NET = "NetFloorArea"
GUID = ifcopenshell.guid.compress("00000000000000000000000000000011")


def fixture(version=4, floor_names=(GROSS, NET), floor_values=(100., 90.), gross_unit="m2"):
    f = ifcopenshell.file(schema="IFC4")
    units = [f.create_entity("IfcSIUnit", UnitType=kind, Name=name)
             for kind, name in (("LENGTHUNIT", "METRE"), ("AREAUNIT", "SQUARE_METRE"),
                                ("VOLUMEUNIT", "CUBIC_METRE"))]
    f.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(),
                    UnitsInContext=f.create_entity("IfcUnitAssignment", Units=units))
    space = f.create_entity("IfcSpace", GlobalId=GUID)
    quantities = {"Height": (3., "m"), "GrossVolume": (300., "m3"), "NetVolume": (270., "m3")}
    quantities.update({name:(value,unit) for name,value,unit in
                       zip(floor_names, floor_values, (gross_unit,"m2"))})
    leaves = []
    for name,(value,unit) in quantities.items():
        subtype,value_attr = DIMENSION[unit]
        leaves.append(f.create_entity(subtype, Name=name, **{value_attr:value}))
    qset = f.create_entity("IfcElementQuantity", GlobalId=ifcopenshell.guid.new(),
                           Name="Qto_SpaceBaseQuantities", Quantities=leaves)
    f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                    RelatedObjects=[space], RelatingPropertyDefinition=qset)
    expected = profiles_for_takeoff(version)["IFCSPACE"][1]
    missing = [name for name in expected if name not in quantities]
    row = {"ifc_global_id":GUID, "ifc_global_id_source":"revit_or_revit_derived_guid",
           "ifc_class":"IFCSPACE", "element_id":"17", "geometry_source":None,
           "bounding_box_approximation":False, "review_alternatives":[],
           "conflicting_fields":[], "diagnostics":{},
           "quantities":{name:{"value":value,"unit":unit,"source":"exported_ifc_qto"}
                         for name,(value,unit) in quantities.items()},
           "missing_fields":missing}
    report = {"schema_version":version, "elements":[row],
              "coverage_by_class":{"IFCSPACE":{"elements":1, "expected_fields":len(expected),
                "reported_fields":len(expected)-len(missing), "missing_fields":len(missing),
                "missing_fields_with_review_alternative":0}}}
    return f, qset, report


class SpaceProfileTests(unittest.TestCase):
    def quality(self, model, report):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            ifc=folder/"space.ifc"
            takeoff=folder/"takeoff.json"
            model.write(str(ifc))
            takeoff.write_text(json.dumps(report))
            return audit(ifc, takeoff)

    def test_every_v4_profile_name_exists_and_space_dimensions_match_ifc4(self):
        template = ifcopenshell.util.pset.get_template("IFC4")
        dims = {"Q_LENGTH":"m", "Q_AREA":"m2", "Q_VOLUME":"m3"}
        for klass,(name, fields) in PROFILES.items():
            with self.subTest(klass=klass):
                actual={p.Name:p.TemplateType for p in template.get_by_name(name).HasPropertyTemplates}
                for field in fields:
                    self.assertIn(field,actual)
                    if klass=="IFCSPACE":
                        self.assertEqual(dims[actual[field]], PROFILE_DIMENSIONS[field])
        self.assertEqual(set(V3_PROFILES["IFCSPACE"][1])-set(PROFILES["IFCSPACE"][1]), {"GrossArea","NetArea"})
        self.assertEqual(set(PROFILES["IFCSPACE"][1])-set(V3_PROFILES["IFCSPACE"][1]), {GROSS,NET})
        self.assertEqual({k for k,v in PROFILES.items() if V3_PROFILES[k]!=v}, {"IFCSPACE"})

    def test_v4_correct_typed_occurrence_counts_floor_area(self):
        f,_,t=fixture()
        r=self.quality(f,t)
        self.assertIn(r["status"], ("pass","pass_with_warnings"), r)
        self.assertEqual(r["takeoff"]["matched_report_quantity_fields"],5)
        self.assertEqual(t["elements"][0]["missing_fields"],[])
        cov,rs=check_coverage(t,1.,{"IFCSPACE":1.})
        self.assertEqual(cov["positive"],5)
        self.assertFalse(rs)

    def test_v3_correctly_audits_historical_misnamed_missing_checklist(self):
        f,_,t=fixture(version=3)
        r=self.quality(f,t)
        self.assertIn(r["status"], ("pass","pass_with_warnings"),r)
        self.assertEqual(r["takeoff"]["matched_report_quantity_fields"],5)
        self.assertEqual(t["elements"][0]["missing_fields"],["GrossArea","NetArea"])
        cov,rs=check_coverage(t,0.,{})
        self.assertEqual(cov["positive"],3)
        self.assertIn("legacy_space_quantity_profile_unqualified",rs)
        # Merely changing the version number must not relabel the checklist.
        t["schema_version"]=4
        self.assertEqual(self.quality(f,t)["status"],"fail")

    def test_legacy_names_are_not_aliases_and_gross_net_remain_distinct(self):
        f,_,t=fixture(floor_names=("GrossArea","NetArea"))
        self.assertEqual(t["elements"][0]["missing_fields"],[GROSS,NET])
        r=self.quality(f,t)
        self.assertIn(r["status"],("pass","pass_with_warnings"),r)
        cov,rs=check_coverage(t,1.,{"IFCSPACE":1.})
        self.assertEqual(cov["positive"],3)
        self.assertIn("insufficient_quantity_coverage",rs)
        self.assertIn("insufficient_class_quantity_coverage:IFCSPACE",rs)

    def test_one_missing_net_floor_does_not_substitute_gross(self):
        f,_,t=fixture(floor_names=(GROSS,))
        self.assertEqual(t["elements"][0]["missing_fields"],[NET])
        self.assertNotEqual(self.quality(f,t)["status"],"fail")
        cov,rs=check_coverage(t,1.,{"IFCSPACE":1.})
        self.assertEqual(cov["positive"],4)
        self.assertIn("insufficient_quantity_coverage",rs)

    def test_zero_and_wrong_dimension_not_positive(self):
        f,_,t=fixture(floor_values=(0.,90.))
        cov,rs=check_coverage(t,1.,{})
        self.assertEqual(cov["positive"],4)
        self.assertIn("insufficient_quantity_coverage",rs)
        f,_,t=fixture(gross_unit="m3")
        cov,rs=check_coverage(t,1.,{})
        self.assertEqual(cov["positive"],4)
        self.assertIn("wrong_profile_quantity_dimension",rs)

    def test_duplicate_occurrence_quantity_refused(self):
        f,qset,t=fixture()
        qset.Quantities=[*qset.Quantities,f.create_entity("IfcQuantityArea",Name=GROSS,AreaValue=100.)]
        self.assertEqual(self.quality(f,t)["status"],"fail")

    def test_delta_audit_only_permits_version_and_space_checklist(self):
        _,_,old=fixture(version=3)
        _,_,new=fixture(version=4)
        result=compare_reports(old,new)
        self.assertEqual(result["standard_floor_fields_reported"],2)
        self.assertTrue(result["all_other_report_values_exact"])
        for field,value in [("element_id","18"),("geometry_source","unproven")]:
            tampered=copy.deepcopy(new)
            tampered["elements"][0][field]=value
            with self.assertRaises(ValueError):
                compare_reports(old,tampered)
        tampered=copy.deepcopy(new)
        tampered["elements"][0]["quantities"][GROSS]["value"]=101.
        with self.assertRaises(ValueError):
            compare_reports(old,tampered)

    def test_private_audit_uses_explicit_current_profile_not_historical_default(self):
        _,_,old=fixture(version=3)
        _,_,new=fixture(version=4)
        self.assertEqual(historical_coverage(old["elements"]),old["coverage_by_class"])
        self.assertEqual(historical_coverage(new["elements"],profiles_for_takeoff(4)),new["coverage_by_class"])
        with self.assertRaises(ValueError):
            historical_coverage(new["elements"])

    def test_unsupported_versions_rejected(self):
        for version in (True,4.0,5,None):
            with self.assertRaises(ValueError):
                profiles_for_takeoff(version)
            f,_,t=fixture()
            t["schema_version"]=version
            self.assertEqual(self.quality(f,t)["status"],"fail")
            with self.assertRaises(ValueError):
                check_coverage(t,0.,{})

if __name__ == "__main__":
    unittest.main()
