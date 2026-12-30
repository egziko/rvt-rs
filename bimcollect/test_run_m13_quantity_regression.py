import copy
import unittest
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import run_m9_regression as m9
from run_m13_quantity_regression import diagnostic_delta, room_approvals, convert_or_reuse
from audit_m13_legacy_room_quantities import FIELDS, METHOD_AREA, METHOD_VOLUME, APPROVED_ROOM_IDS, WITHHELD_ROOM_IDS


class M13RegressionGateTest(unittest.TestCase):
    def test_exact_diagnostics_entity_count(self):
        prior={"exported":{"total_entities":100,"geometry":50},"source":{"other":1}}
        candidate=copy.deepcopy(prior)
        candidate["exported"]["total_entities"]+=15
        self.assertEqual(diagnostic_delta(prior,candidate,15),15)
        self.assertEqual(diagnostic_delta(prior,prior,0),0)
        with self.assertRaisesRegex(ValueError,"entity-count"):
            diagnostic_delta(prior,candidate,14)
        candidate["exported"]["geometry"]+=1
        with self.assertRaisesRegex(ValueError,"beyond"):
            diagnostic_delta(prior,candidate,15)

    def test_reuse_requires_producing_binary_and_actual_artifact_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            args=SimpleNamespace(reuse_artifacts=True)
            for file in m9.FILES:
                (root/file).write_text(file)
            (root/"binary.sha256").write_text("binary-a")
            expected=m9.hashes(root)
            (root/"hashes.json").write_text(json.dumps(expected))
            self.assertEqual(convert_or_reuse(args,None,"binary-a",None,root,True),expected)
            with self.assertRaisesRegex(ValueError,"producing binary"):
                convert_or_reuse(args,None,"binary-b",None,root,True)
            (root/m9.FILES[0]).write_text("changed")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                convert_or_reuse(args,None,"binary-a",None,root,True)

    def test_room_approvals_from_prior_only(self):
        rows=[dict(ifc_global_id=f"g{i}",element_id=id,qto_set="Qto_SpaceBaseQuantities",
                   ifc_class="IFCSPACE",field=f,method="old_review") for i,id in enumerate(sorted(APPROVED_ROOM_IDS["house22"] | WITHHELD_ROOM_IDS["house22"])) for f in FIELDS]
        approvals=room_approvals({"supplemental_review_quantities":rows})
        self.assertEqual(len(approvals),12)
        self.assertEqual(sum(k[-1]==METHOD_AREA for k in approvals),9)
        self.assertEqual(sum(k[-1]==METHOD_VOLUME for k in approvals),3)
        self.assertFalse(any(k[1] in WITHHELD_ROOM_IDS["house22"] for k in approvals))
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            room_approvals({"supplemental_review_quantities":rows[:15]})
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            room_approvals({"supplemental_review_quantities":rows[:15]+[rows[0]]})


if __name__=="__main__":
    unittest.main()
