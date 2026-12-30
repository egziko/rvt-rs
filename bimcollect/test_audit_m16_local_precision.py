from __future__ import annotations

import io
import unittest
from audit_m15_degenerate import witness_records
from test_audit_m15_degenerate import writer_rows, witness
from audit_m16_local_precision import (
    GRID, cross, experiment, injective_replacement, native_cross,
    partition_equal, surface_gate, matched_sets_with_id,
)


def feet(*points):
    return tuple(tuple(v/0.3048 for v in p) for p in points)


class MemoryPath:
    def __init__(self,text):
        self.data=text.encode("ascii")
    def open(self,mode):
        if mode!="rb":
            raise AssertionError("audit attempted a write")
        return io.BytesIO(self.data)


class LocalPrecisionTests(unittest.TestCase):
    def test_recover_three_position_collinear(self):
        pts=feet((0,0,0),(1,0,0),(.5,.0000002,0))
        s=experiment(pts,((1,2,3),))
        self.assertEqual(s["baseline_three_position_zero"],1)
        self.assertEqual(s["baseline_zero_recovered"],1)
        self.assertEqual(s["admitted_precision_9"],1)
        self.assertEqual(s["admitted_refined_groups"],1)
        self.assertEqual(s["position_groups_split"],0)

    def test_repeated_position_never_split(self):
        pts=feet((0,0,0),(1,0,0),(0,.0000002,0))
        s=experiment(pts,((1,2,3),))
        self.assertEqual(s["baseline_repeated_position_zero"],1)
        self.assertEqual(s["baseline_zero_recovered"],0)

    def test_unstable_alias_in_unused_position_blocks(self):
        pts=feet((0,0,0),(1,0,0),(.5,.0000002,0),(.5,.0000003,0))
        s=experiment(pts,((1,2,3),))
        self.assertEqual(s["baseline_zero_recovered"],0)
        self.assertGreater(s["proposal_refused_no_stable_group"],0)

    def test_identical_aliases_move_together(self):
        # Separate indices in another triangle, same metric point. A local
        # move affects both and must preserve the entire equivalence class.
        pts=feet((0,0,0),(1,0,0),(.5,.0000002,0),
                 (.5,.0000002,0),(0,1,0),(1,1,0))
        s=experiment(pts,((1,2,3),(4,5,6)))
        self.assertEqual(s["baseline_zero_recovered"],1)
        self.assertEqual(s["refined_point_rows"],2)
        self.assertEqual(s["faces_touched"],2)

    def test_nonzero_neighbor_blocks_area_regression(self):
        pts=feet((0,0,0),(1,0,0),(.5,.0000004,0),
                 (.5,.000001,0),(.500001,0,0))
        s=experiment(pts,((1,2,3),(3,4,5)))
        self.assertEqual(s["baseline_zero_recovered"],0)
        self.assertGreater(s["proposal_refused_baseline_surface"],0)

    def test_source_exact_zero_not_promoted(self):
        pts=((0.,0.,0.),(1.,0.,0.),(.5,0.,0.))
        s=experiment(pts,((1,2,3),))
        self.assertEqual(s["source_zero_targets"],1)
        self.assertEqual(s["baseline_zero_recovered"],0)

    def test_feet_zero_not_revived_by_metric_roundoff(self):
        pts=((1.,1.,0.),(2.,3.,0.),(3.,5.,0.))
        face=(1,2,3)
        self.assertFalse(any(native_cross(pts,face,metric=False)[0]))
        self.assertTrue(any(native_cross(pts,face,metric=True)[0]))
        s=experiment(pts,(face,))
        self.assertEqual(s["source_zero_targets"],1)
        self.assertEqual(s["baseline_zero_recovered"],0)

    def test_nonzero_source_but_too_small_at_12_decimal(self):
        pts=feet((0,0,0),(1,0,0),(.5,.0000000000001,0))
        s=experiment(pts,((1,2,3),))
        self.assertEqual(s["source_zero_targets"],0)
        self.assertEqual(s["baseline_zero_recovered"],0)

    def test_source_area_gate_rejects_bad_rounding(self):
        # At 12 decimals the y value rounds to one picometre but true
        # nonzero area differs by 33%; no finer option.
        pts=feet((0,0,0),(1,0,0),(.5,.00000000000075,0))
        s=experiment(pts,((1,2,3),))
        self.assertEqual(s["baseline_zero_recovered"],0)
        self.assertGreater(s["proposal_refused_native_surface"],0)

    def test_surface_exact_integer_gates(self):
        self.assertTrue(surface_gate((0,0,100),100,(0,0,1000),1000))
        self.assertTrue(surface_gate((0,0,99),1,(0,0,100),1))
        self.assertTrue(surface_gate((0,0,101),1,(0,0,100),1))
        self.assertFalse(surface_gate((0,0,98),1,(0,0,100),1))
        self.assertFalse(surface_gate((0,0,102),1,(0,0,100),1))
        self.assertFalse(surface_gate((0,0,-100),1,(0,0,100),1))
        self.assertFalse(surface_gate((5,0,100),1,(0,0,100),1))
        self.assertFalse(surface_gate((0,0,0),1,(0,0,100),1))

    def test_partition_injectivity_even_unused_points(self):
        a,b,c=(0,0,0),(1,0,0),(2,0,0)
        self.assertTrue(partition_equal((a,a,b),(c,c,b)))
        self.assertFalse(partition_equal((a,a,b),(a,c,b)))
        self.assertFalse(partition_equal((a,a,b),(c,c,c)))
        self.assertFalse(injective_replacement({a:b},{a:a,b:b}))
        self.assertFalse(injective_replacement({a:c,b:c},{a:a,b:b}))
        self.assertTrue(injective_replacement({a:c},{a:a,b:b}))

    def test_invalid_face_refused(self):
        with self.assertRaises(ValueError):
            experiment(feet((0,0,0),(1,0,0),(.5,.0000002,0)),((0,2,3),))

    def test_sparse_parse_exact_order_and_coordinates(self):
        pts=feet((0,0,0),(1,0,0),(.5,.0000002,0))
        faces=((1,2,3),)
        ifc=MemoryPath(writer_rows(pts,faces))
        self.assertEqual(list(matched_sets_with_id(ifc,MemoryPath(witness(2,1,pts,faces)))),
                         [(2,b"$",pts,faces)])
        with self.assertRaisesRegex(ValueError,"sequence mismatch"):
            list(matched_sets_with_id(ifc,MemoryPath(witness(2,1,pts,((1,3,2),)))))
        changed=pts[:2]+((2.,3.,4.),)
        with self.assertRaisesRegex(ValueError,"coordinates mismatch"):
            list(matched_sets_with_id(ifc,MemoryPath(witness(2,1,changed,faces))))

    def test_missing_and_duplicate_sparse_witness_refused(self):
        pts=feet((0,0,0),(1,0,0),(.5,.0000002,0))
        f=((1,2,3),); row=writer_rows(pts,f); log=witness(2,1,pts,f)
        with self.assertRaisesRegex(ValueError,"missing sparse witness"):
            list(matched_sets_with_id(MemoryPath(row),MemoryPath("")))
        with self.assertRaisesRegex(ValueError,"unmatched or duplicate"):
            list(matched_sets_with_id(MemoryPath(row),MemoryPath(log+log)))
        with self.assertRaisesRegex(ValueError,"duplicate face-set"):
            list(matched_sets_with_id(MemoryPath(row+row),MemoryPath(log)))

    def test_no_zero_witness_refused(self):
        with self.assertRaises(ValueError):
            experiment(feet((0,0,0),(1,0,0),(.5,1,0)),((1,2,3),))


if __name__=="__main__":
    unittest.main()
