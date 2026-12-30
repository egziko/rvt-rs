"""Strict diagonal witness and refusal controls; no generated IFC modifications."""
import unittest
import tempfile
from pathlib import Path
import struct

from audit_m16_diagonal_flip import (
    audit, investigate_set, geometry_proof, integer_dyadic, boundary, ARTIFACTS,
)
from audit_m15_precision import quantize


def feet(x,y,z=0):
    return x/0.3048,y/0.3048,z/0.3048


def good_quad():
    # Convex source, one zero rounded triangle along horizontal boundary.
    return (feet(0,0),feet(2e-6,0),feet(1e-6,1e-8),feet(1e-6,-2e-6))


class FlipTests(unittest.TestCase):
    def test_recover_collinear_without_moving_vertices(self):
        out=investigate_set(good_quad(),((1,2,3),(2,1,4)))
        self.assertEqual(out["serialized_zero_faces"],1)
        self.assertEqual(out["three_position_collinear_zero_faces"],1)
        self.assertEqual(out["preliminary_planar_pair_witnesses"],1)
        self.assertEqual(out["collinear_faces_with_preliminary_witness"],1)
        self.assertEqual(out["faces_admitted_for_edit"],0)

    def test_reject_coincident_positions(self):
        points=list(good_quad()); points[2]=feet(0,1e-8)
        out=investigate_set(tuple(points),((1,2,3),(2,1,4)))
        self.assertEqual(out["coincident_or_repeated_zero_faces"],1)
        self.assertFalse(out["candidate_edge_attempts"])

    def test_no_index_neighbor_despite_equal_coordinates(self):
        points=good_quad()+(good_quad()[1],good_quad()[0])
        out=investigate_set(points,((1,2,3),(5,6,4)))
        self.assertEqual(out["no_exact_index_neighbor"],3)
        self.assertFalse(out["preliminary_planar_pair_witnesses"])

    def test_same_winding_refused(self):
        out=investigate_set(good_quad(),((1,2,3),(1,2,4)))
        self.assertEqual(out["same_index_winding"],1)
        self.assertFalse(out["preliminary_planar_pair_witnesses"])

    def test_nonplanar_source_refused(self):
        points=list(good_quad());points[3]=feet(1e-6,-2e-6,1e-14)
        out=investigate_set(tuple(points),((1,2,3),(2,1,4)))
        self.assertEqual(out["source_feet_not_exact_planar_strict_convex"],1)

    def test_concave_source_refused(self):
        points=list(good_quad()); points[2]=feet(3e-6,1e-8)
        out=investigate_set(tuple(points),((1,2,3),(2,1,4)))
        self.assertFalse(out["preliminary_planar_pair_witnesses"])
        self.assertEqual(out["source_feet_not_exact_planar_strict_convex"],1)

    def test_position_alias_old_edge_refused(self):
        points=good_quad()+good_quad()[:2]+(feet(0,1e-6,1e-6),)
        out=investigate_set(points,((1,2,3),(2,1,4),(5,6,7)))
        self.assertEqual(out["old_position_edge_not_pair"],1)
        self.assertFalse(out["preliminary_planar_pair_witnesses"])

    def test_existing_new_edge_refused_even_other_indices(self):
        points=good_quad()+good_quad()[2:]+(feet(5e-6,1e-6,1e-6),)
        out=investigate_set(points,((1,2,3),(2,1,4),(5,6,7)))
        self.assertEqual(out["new_position_edge_already_present"],1)
        self.assertFalse(out["preliminary_planar_pair_witnesses"])

    def test_nonmanifold_exact_index_refused(self):
        points=good_quad()+(feet(3e-6,4e-6,1e-6),)
        out=investigate_set(points,((1,2,3),(2,1,4),(1,2,5)))
        self.assertEqual(out["ambiguous_index_neighbor"],1)

    def test_exact_boundary_and_coplanarity(self):
        a,b,c,d=integer_dyadic(good_quad())
        self.assertIsNone(geometry_proof((a,b,c,d),True))
        self.assertEqual(boundary(((1,2,3),(2,1,4))),boundary(((2,3,4),(3,1,4))))
        self.assertIsNone(geometry_proof(quantize(good_quad(),6),False))
        self.assertIsNotNone(geometry_proof(quantize(good_quad(),6),True))

    def test_invalid_indices_refused(self):
        with self.assertRaises(ValueError):
            investigate_set(good_quad(),((1,2,9),))

    def test_complete_cli_input_artifact_gate(self):
        points=good_quad()
        faces="(1,2,3),(2,1,4)"
        coord_tokens=",".join("("+",".join(f"{v/1e6:.6f}" for v in p)+")" for p in quantize(points,6))
        ifc=f"#1=IFCCARTESIANPOINTLIST3D(({coord_tokens}));\n#2=IFCTRIANGULATEDFACESET(#1,$,$,({faces}),$);\n"
        bits=",".join("("+",".join(struct.pack(">d",v).hex() for v in p)+")" for p in points)
        with tempfile.TemporaryDirectory() as d:
            base,wit=Path(d)/"base",Path(d)/"wit";base.mkdir();wit.mkdir()
            for folder in (base,wit):
                for n in ARTIFACTS:
                    (folder/n).write_text(ifc if n=="model.ifc" else "{}")
            log=wit/"witness.log"
            log.write_text(f"M15W\t2\t1\t{bits}\t{faces}\n")
            self.assertEqual(audit(base,wit)["counts"]["preliminary_planar_pair_witnesses"],1)
            (wit/"colors.json").write_text("changed")
            with self.assertRaises(ValueError):audit(base,wit)


if __name__=="__main__":
    unittest.main()
