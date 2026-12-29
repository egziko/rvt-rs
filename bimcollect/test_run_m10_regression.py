"""Synthetic contract tests for the strict M10 report extension gate."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from run_m10_regression import approval_key, coverage, report_extension, verify_stamped_artifacts, m9


def q(value, unit="m"):
    return {"value": value, "unit": unit, "source": "exported_ifc_qto"}


def make_report():
    row = {"ifc_global_id":"guid", "element_id":"45", "ifc_class":"IFCSLAB",
           "ifc_global_id_source":"revit_or_revit_derived_guid",
           "geometry_source":"partition_element_record_sketch_lines",
           "bounding_box_approximation":False,
           "quantities":{"GrossArea":q(10, "m2")},
           "missing_fields":["NetArea", "GrossVolume", "NetVolume"],
           "review_alternatives":[{"name":"candidate", "candidate_for":"NetVolume",
                                   "quantity":q(3,"m3"), "review_required":True},
                                  {"name":"another", "candidate_for":"NetArea",
                                   "quantity":q(10,"m2"), "review_required":True}],
           "conflicting_fields":["NetVolume"], "diagnostics":{}}
    report={"schema_version":3, "basis":"test", "quantity_source":"test",
            "native_dimension_parameter_read":"read_attempted",
            "elements":[row]}
    report["coverage_by_class"]=coverage(report["elements"])
    return report


def add(report, field, value, unit, method="test_method"):
    row = report["elements"][0]
    evidence = {"ifc_global_id":row["ifc_global_id"], "element_id":row["element_id"],
                "ifc_class":row["ifc_class"], "qto_set":"Qto_SlabBaseQuantities",
                "field":field, "value":value, "unit":unit, "method":method}
    report.setdefault("recovered_quantities", []).append(evidence)
    row["quantities"][field] = q(value, unit)
    for name in ("missing_fields", "conflicting_fields"):
        if field in row[name]:
            row[name].remove(field)
    row["review_alternatives"]=[r for r in row["review_alternatives"] if r["candidate_for"]!=field]
    report["coverage_by_class"]=coverage(report["elements"])
    return approval_key(evidence)


class StrictExtension(unittest.TestCase):
    def setUp(self):
        self.old = make_report()
        self.new = copy.deepcopy(self.old)

    def test_identity(self):
        self.assertEqual(report_extension(self.old, self.new, set())["added"], 0)

    def test_missing_only_and_nonprofile_fields(self):
        approved={add(self.new,"NetVolume",3,"m3"), add(self.new,"Width",0.3,"m")}
        result=report_extension(self.old,self.new,approved)
        self.assertEqual(result["added"],2)
        self.assertEqual(self.new["coverage_by_class"]["IFCSLAB"]["reported_fields"],2)

    def test_unapproved_recovery(self):
        add(self.new,"NetVolume",3,"m3")
        with self.assertRaisesRegex(ValueError,"Unapproved additions"):
            report_extension(self.old,self.new,set())

    def test_expected_row_absent(self):
        approved={("guid","45","Qto_SlabBaseQuantities","Width","test_method")}
        with self.assertRaisesRegex(ValueError,"Missing expected"):
            report_extension(self.old,self.new,approved)
        r=report_extension(self.old,self.new,approved,allow_subset=True)
        self.assertEqual(len(r["missing_approved"]),1)

    def test_old_quantity_changed(self):
        approved={add(self.new,"NetVolume",3,"m3")}
        self.new["elements"][0]["quantities"]["GrossArea"]["value"]=11
        with self.assertRaisesRegex(ValueError,"Existing report quantity"):
            report_extension(self.old,self.new,approved)

    def test_unrelated_review_changed(self):
        approved={add(self.new,"NetVolume",3,"m3")}
        self.new["elements"][0]["review_alternatives"][0]["quantity"]["value"]=11
        with self.assertRaisesRegex(ValueError,"unpromoted review"):
            report_extension(self.old,self.new,approved)

    def test_geometry_evidence_changed(self):
        approved={add(self.new,"NetVolume",3,"m3")}
        self.new["elements"][0]["bounding_box_approximation"]=True
        with self.assertRaisesRegex(ValueError,"unrelated native evidence"):
            report_extension(self.old,self.new,approved)

    def test_same_tag_wrong_guid_refused(self):
        approved={add(self.new,"NetVolume",3,"m3")}
        copied=dict(self.new["recovered_quantities"][0])
        copied["ifc_global_id"]="otherguid"
        self.new["recovered_quantities"].append(copied)
        with self.assertRaisesRegex(ValueError,"Unapproved additions"):
            report_extension(self.old,self.new,approved)

    def test_extra_supplemental_disallowed(self):
        self.new["supplemental_review_quantities"]=[{"ifc_global_id":"guid",
            "qto_set":"Qto_SlabBaseQuantities","field":"NetVolume"}]
        with self.assertRaisesRegex(ValueError,"Unexpected new supplemental"):
            report_extension(self.old,self.new,set())

    def test_bad_coverage_refused(self):
        self.new["coverage_by_class"]["IFCSLAB"]["expected_fields"]=6
        with self.assertRaisesRegex(ValueError,"New coverage incorrect"):
            report_extension(self.old,self.new,set())

    def test_previous_recovery_evidence_preserved(self):
        add(self.old,"Width",.3,"m")
        self.new=copy.deepcopy(self.old)
        self.new["recovered_quantities"][0]["method"]="other_method"
        with self.assertRaisesRegex(ValueError,"Changed old recovery"):
            report_extension(self.old,self.new,set())


class ArtifactStampTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        for name in m9.FILES:
            (self.path/name).write_text(name)
        self.expected=m9.hashes(self.path)
        (self.path/"binary.sha256").write_text("testsha\n")
        (self.path/"hashes.json").write_text(json.dumps(self.expected))
    def test_all_exact(self):
        verify_stamped_artifacts(self.path,self.expected,"testsha")
    def test_forged_binary_stamp(self):
        with self.assertRaisesRegex(ValueError,"producing executable"):
            verify_stamped_artifacts(self.path,self.expected,"other")
    def test_artifact_drift(self):
        (self.path/"model.ifc").write_text("corrupted")
        with self.assertRaisesRegex(ValueError,"Actual artifact hash drift"):
            verify_stamped_artifacts(self.path,self.expected,"testsha")
    def test_manifest_drift(self):
        (self.path/"hashes.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"recorded artifacts"):
            verify_stamped_artifacts(self.path,self.expected,"testsha")

if __name__ == "__main__":
    unittest.main()
