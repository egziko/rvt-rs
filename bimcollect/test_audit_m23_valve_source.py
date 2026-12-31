"""Mutations against local pinned native proof. Native .jsonl not published."""
import copy,json,unittest,os
from pathlib import Path
from audit_m23_valve_source import verify_closed_shell, disconnected_source_gate
HERE=Path(__file__).parent
WITNESS=Path(os.environ.get("M23_VALVE_WITNESS",str(HERE/"census-final.jsonl")))
@unittest.skipUnless(WITNESS.is_file(),"generate pinned native witness first")
class TestSourceProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows=[json.loads(l) for l in WITNESS.read_text().splitlines()]
        cls.positive=[x for x in rows if x["kind"]=="raw_face" and x["owner"]==5918188]
        cls.disconnected=[x for x in rows if x["kind"]=="raw_face" and x["owner"]==4931787 and x["carrier"]==11]
    def mutate(self,fn):
        rows=copy.deepcopy(self.positive);fn(rows)
        with self.assertRaises(ValueError):verify_closed_shell(rows)
    def test_positive(self):
        r=verify_closed_shell(self.positive);self.assertEqual(r["candidate_triangles"],384)
        self.assertEqual(r["common_angle_stations"],48);self.assertTrue(r["candidate_closed_opposite_winding"])
        self.assertFalse(r["qto_promoted"])
    def test_face_missing(self):self.mutate(lambda r:r.pop())
    def test_regions(self):self.mutate(lambda r:r[0].update(face_regions=[1]))
    def test_render_style(self):self.mutate(lambda r:r[2]["source_render_style"]["m_id"].update(m_id64=1))
    def test_bad_orientation(self):self.mutate(lambda r:r[0].update(face_flags=6))
    def test_missing_edge(self):self.mutate(lambda r:r[2]["loops"][0]["edges"].pop())
    def test_wrong_raw_reciprocal_face(self):self.mutate(lambda r:r[0]["loops"][0]["edges"][0]["faces"].__setitem__(1,777))
    def test_wrong_raw_station(self):self.mutate(lambda r:r[0]["loops"][0]["edges"][0]["rust_samples"][0]["point"].__setitem__(0,1.0))
    def test_wrong_cone_axis(self):self.mutate(lambda r:r[2]["surface_fields"].update(m_zVec=[0,1,0]))
    def test_wrong_cone_angle(self):self.mutate(lambda r:r[2]["surface_fields"].update(m_halfAngle=.09))
    def test_wrong_plane_centre(self):self.mutate(lambda r:r[0]["surface_fields"]["m_origin"].__setitem__(0,2.0))
    def test_disconnected_is_withheld(self):
        r=disconnected_source_gate(self.disconnected,{75,76});self.assertEqual(sum(x["native_bridge_edge_count"] for x in r["source_gaps"]),0)
        self.assertTrue(all(abs(x["gap_mm"]-.2)<1e-6 for x in r["source_gaps"]))
        with self.assertRaises(ValueError):verify_closed_shell(self.disconnected)
if __name__=="__main__":unittest.main()
