"""Precision sensitivity tests: synthetic geometry only."""
import tempfile
import unittest
from pathlib import Path
import struct
from audit_m15_precision import quantize, sensitivity, matched_sets, audit, ARTIFACTS


def feet(x,y,z):
    return x/0.3048,y/0.3048,z/0.3048


class PrecisionTests(unittest.TestCase):
    def test_lost_area_recovers_without_moving_native_points(self):
        points=(feet(0,0,0),feet(1,0,0),feet(0,1e-8,0))
        out=sensitivity(points,((1,2,3),))
        self.assertEqual(out["6"]["zero_faces"],1)
        self.assertEqual(out["9"]["zero_faces"],0)
        self.assertEqual(out["12"]["baseline_zero_recovered"],1)
        self.assertEqual(out["9"]["baseline_position_groups_split"],1)

    def test_subnanometre_recovered_only_at_twelve(self):
        points=(feet(0,0,0),feet(1,0,0),feet(0,1e-10,0))
        out=sensitivity(points,((1,2,3),))
        self.assertEqual(out["9"]["baseline_zero_still_zero"],1)
        self.assertEqual(out["12"]["baseline_zero_recovered"],1)

    def test_real_coincident_remains_zero(self):
        out=sensitivity((feet(0,0,0),feet(1,0,0),feet(0,0,0)),((1,2,3),))
        self.assertEqual(out["12"]["baseline_zero_still_zero"],1)
        self.assertEqual(out["9"]["baseline_position_groups_split"],0)

    def test_nonnested_grids_can_merge_coarse_points(self):
        points=(feet(0,0,0),feet(1,0,0),feet(0,1e-8,0),
                feet(1.0000004999,0,0),feet(1.0000005001,0,0))
        out=sensitivity(points,((1,2,3),))
        self.assertEqual(out["9"]["fine_position_groups_merging_baseline_positions"],1)

    def test_reject_out_of_range_or_non_suspect(self):
        with self.assertRaises(ValueError):
            sensitivity(((0,0,0),),((1,2,3),))
        with self.assertRaises(ValueError):
            sensitivity((feet(0,0,0),feet(1,0,0),feet(0,1,0)),((1,2,3),))

    def test_witness_identity_and_artifact_parity(self):
        points=(feet(0,0,0),feet(1,0,0),feet(0,1e-8,0))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            base,wit=root/"base",root/"wit"
            base.mkdir();wit.mkdir()
            coords=quantize(points,6)
            coord_tokens=",".join("("+",".join(f"{v/1e6:.6f}" for v in p)+")" for p in coords)
            ifc=f"#1=IFCCARTESIANPOINTLIST3D(({coord_tokens}));\n#2=IFCTRIANGULATEDFACESET(#1,$,$,((1,2,3)),$);\n"
            for folder in (base,wit):
                for name in ARTIFACTS:
                    (folder/name).write_text(ifc if name=="model.ifc" else "{}")
            bits=",".join("("+",".join(struct.pack(">d",v).hex() for v in p)+")" for p in points)
            log=wit/"witness.log"
            log.write_text(f"M15W\t2\t1\t{bits}\t(1,2,3)\n")
            self.assertEqual(audit(base,wit)["matched_face_sets"],1)
            log.write_text(f"M15W\t2\t1\t{bits}\t(1,3,2)\n")
            with self.assertRaises(ValueError):
                list(matched_sets(wit/"model.ifc",log))
            (wit/"takeoff.json").write_text("modified")
            with self.assertRaises(ValueError):
                audit(base,wit)


if __name__=="__main__":
    unittest.main()
