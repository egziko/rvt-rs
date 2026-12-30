"""Actual-output gate adversarial controls using tiny writer-shaped STEP text."""
import tempfile
import unittest
from pathlib import Path
from audit_m16_cylinder_lab import compare_rows, compare_logs, signature


POINTS="#1=IFCCARTESIANPOINTLIST3D(((0.000000,0.000000,0.000000),(0.000000,0.000000,0.000000),(1.000000,0.000000,0.000000),(0.000000,1.000000,0.000000)));\n"
OLD="#2=IFCTRIANGULATEDFACESET(#1,$,$,((1,2,3),(2,3,4)),$);\n"
NEW="#2=IFCTRIANGULATEDFACESET(#1,$,$,((1,3,4)),$);\n"
BODY="#3=IFCSHAPEREPRESENTATION(#4,'Body','Tessellation',(#2));\n"


class ActualLabGate(unittest.TestCase):
    def rows(self,new=NEW,body=BODY,points=POINTS,rep=3):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/"a.ifc",Path(d)/"b.ifc"
            a.write_text(POINTS+OLD+BODY)
            b.write_text(points+new+body)
            return compare_rows(a,b,rep,{0},{2:1})

    def test_exact_intended_index_redirect_and_omission(self):
        fid, result=self.rows()
        self.assertEqual(fid,2)
        self.assertEqual(result["removed_zero_triangles"],1)
        self.assertTrue(result["every_other_ifc_line_byte_exact"])

    def test_extra_step_change_refused(self):
        with self.assertRaises(ValueError):
            self.rows(body=BODY.replace("Body","Foo"))

    def test_wrong_candidate_winding_refused(self):
        with self.assertRaises(ValueError):
            self.rows(new=NEW.replace("1,3,4","1,4,3"))

    def test_wrong_target_rep_refused(self):
        with self.assertRaises(ValueError):
            self.rows(rep=9)

    def test_vertex_movement_refused(self):
        with self.assertRaises(ValueError):
            self.rows(points=POINTS.replace("1.000000","2.000000",1))

    def test_candidate_log_repeated_decode_events_allowed(self):
        s="a"*64;a=(7,s,70,60,10)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"run.log";line=f"M16GRID\t7\t{s}\t70\t60\t10\n"
            p.write_text(line+line)
            self.assertEqual(compare_logs(p,{a})["actual_source_decode_invocations"],2)
            p.write_text(line.replace("70","71"))
            with self.assertRaises(ValueError):compare_logs(p,{a})

    def test_missing_signature_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"run.log";p.write_text("unrelated\n")
            with self.assertRaises(ValueError):compare_logs(p,{(1,"a"*64,70,60,10)})

    def test_mesh_signature_includes_coordinates_normals_indices(self):
        bits="0000000000000000"
        p={"vertices":[[bits]*3],"normals":[[bits]*3],"triangles":[[0,0,0]]}
        one=signature(p)
        p["normals"][0][1]="3ff0000000000000"
        self.assertNotEqual(one,signature(p))


if __name__=="__main__":unittest.main()
