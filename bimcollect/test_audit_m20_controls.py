import copy
import tempfile
from pathlib import Path
import unittest
import numpy as np
from audit_m20_default_controls import ARTIFACTS,sha,verify_artifacts,performance,clean_env
from audit_m20_native_review import normalize_scene,exact_retained
from audit_m19_complete_body import source_rows

SHA="b"*64
ROOTSHA="c"*64
OWNERSHA="d"*64
M=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
V=[[0,0,0],[1,0,0],[0,1,0]]
T=[[0,1,2]]
N=[[0,0,1]]*3

def fixture():
    h={"file_sha":SHA,"detail":3}
    s={1:{"root_sha":ROOTSHA}}
    c={1:{(2,148):{"kind":"carrier","root":1,"owner":2,"carrier":148,
          "owner_sha":OWNERSHA,"transform":M,"hidden":False,"filtered":False,
          "face_count":1,"faces":[{"face_index":20,"tag":6,"surface":"Plane"}]},
        (2,7):{"kind":"carrier","root":1,"owner":2,"carrier":7,
          "owner_sha":OWNERSHA,"transform":M,"hidden":False,"filtered":False,
          "face_count":0,"faces":[],"exact_empty_vectors":True}}}
    rows=[{"kind":"header","algorithm":"M20-native-selected-review","model_sha256":SHA,
           "roots":[1],"saved":2024,"layout":2024,"detail":3,"coordinate_frame":"world_feet"},
          {"kind":"source_element","root":1,"root_sha":ROOTSHA,"status":"decoded_saved_graphics","owners":[{"owner":2,"sha":OWNERSHA}],
           "meshes":{"diagnostics":[],"unbounded_faces":0,"m12_review_faceted_carriers":2,"m12_review_faceted_surface":True,"m20_review_sink_surface":True,
             "primitives":[{"source_owner_id":2,"object_index":148,"face_tag":6,
                            "vertices":V,"triangles":T,"normals":N}]}},
          {"kind":"footer","roots":[1]}]
    control=[{"kind":"header","model_sha256":SHA,"roots":[1],"coordinate_frame":"world_feet"},
             {**c[1][(2,148)],"detail":3},
             {"kind":"complete_carrier_primitive","root":1,"owner":2,"carrier":148,
               "face_index":20,"tag":6,"vertices":V,"triangles":T,"transform":M,"detail":3}]
    return copy.deepcopy((rows,h,s,c,control))

class NativeControls(unittest.TestCase):
    def test_source_face_and_retained(self):
        rows,h,s,c,control=fixture()
        normalized=normalize_scene(rows,h,s,c)
        self.assertEqual(len(normalized),5)
        self.assertEqual(len(exact_retained(normalized,control,h,s,c)),1)
    def test_missing_face(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["primitives"]=[]
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_duplicate_face(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["primitives"]*=2
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_wrong_owner_hash(self):
        rows,h,s,c,_=fixture();rows[1]["owners"][0]["sha"]="e"*64
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_wrong_tag(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["primitives"][0]["face_tag"]=9
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_missing_footer(self):
        rows,h,s,c,_=fixture()
        with self.assertRaises(ValueError):normalize_scene(rows[:-1],h,s,c)
    def test_wrong_face_index_in_prior_control(self):
        rows,h,s,c,control=fixture();control[2]["face_index"]=22
        with self.assertRaises(ValueError):exact_retained(normalize_scene(rows,h,s,c),control,h,s,c)
    def test_mutated_native_retained_geometry(self):
        rows,h,s,c,control=fixture();normalized=normalize_scene(rows,h,s,c)
        # Replace the emitted row without mutating prior witness (one fixture
        # object retains shared list identities).
        normalized[-1]={**normalized[-1],"vertices":[[0,0,0],[2,0,0],[0,1,0]]}
        with self.assertRaisesRegex(ValueError,"actual retained native source arrays differ"):
            exact_retained(normalized,control,h,s,c)
    def test_hidden_face(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["primitives"][0]["hidden"]=True
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_nonfinite_geometry(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["primitives"][0]["vertices"][0][0]=float("nan")
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_invalid_normal_census(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["primitives"][0]["normals"]=[]
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)
    def test_source_diagnostic(self):
        rows,h,s,c,_=fixture();rows[1]["meshes"]["diagnostics"]=["refused"]
        with self.assertRaises(ValueError):normalize_scene(rows,h,s,c)

class DefaultControls(unittest.TestCase):
    def test_exact_artifact_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for n in ARTIFACTS:(p/n).write_text(n)
            q={n:sha(p/n) for n in ARTIFACTS}
            self.assertEqual(q,verify_artifacts(p,q))
            (p/"takeoff.json").write_text("changed")
            with self.assertRaisesRegex(ValueError,"takeoff.json"):verify_artifacts(p,q)
    def test_paired_timing(self):
        def row(lane,t,rep):return {"model":"office","repeat":rep,"lane":lane,
            "elapsed_seconds":t,"cpu_seconds":t*2,"peak_rss_kib":123}
        p=performance([row("baseline",4,1),row("candidate",3,1),row("baseline",5,2),row("candidate",5,2)])
        self.assertEqual(p["office"]["pairs"],2)
        self.assertAlmostEqual(p["office"]["paired_wall_ratio_median"],.875)
    def test_unpaired_no_claim(self):
        self.assertEqual(performance([{"model":"office","lane":"baseline","repeat":1}]),{})
    def test_no_research_environment(self):
        env=clean_env()
        self.assertFalse(any(k.startswith("RVT_") for k in env))
        self.assertEqual(env["SOURCE_DATE_EPOCH"],"946684800")

class KernelExactWinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import audit_m19_complete_body as g
        g.ref.wc.setup(Path(__file__).resolve().parents[1])
    def test_exact_reverse_fails_meaningful_orientation(self):
        from audit_m20_native_review import kernel_native_diagnostic
        d=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        r=kernel_native_diagnostic(d[:,[0,2,1]],d)
        self.assertEqual(r["exact_same_position_triple_reversed_matches"],1)
        self.assertEqual(r["meaningful_exact_reversed_triples"],1)
        self.assertFalse(r["passed"])
    def test_exact_oriented_pass(self):
        from audit_m20_native_review import kernel_native_diagnostic
        d=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        r=kernel_native_diagnostic(d,d)
        self.assertEqual(r["exact_same_position_triple_oriented_matches"],1)
        self.assertEqual(r["exact_same_position_triple_reversed_matches"],0)
        self.assertTrue(r["passed"])
    def test_different_triples_not_exact_reverse(self):
        from audit_m20_native_review import kernel_native_diagnostic
        a,b,c,d=(np.array(v,float) for v in ((0,0,0),(1,0,0),(1,1,0),(0,1,0)))
        direct=np.array([[a,b,c],[a,c,d]])
        kernel=np.array([[a,b,d],[b,c,d]])
        r=kernel_native_diagnostic(kernel,direct)
        self.assertEqual(r["different_kernel_position_triples"],2)
        self.assertEqual(r["exact_same_position_triple_reversed_matches"],0)
        self.assertTrue(r["no_winding_claim_for_retriangulated_triples"])
        self.assertTrue(r["passed"])
    def test_foreign_kernel_vertex_refused(self):
        from audit_m20_native_review import kernel_native_diagnostic
        d=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        k=d.copy();k[0,0]=[.2,.2,0.]
        with self.assertRaisesRegex(ValueError,"kernel vertex"):
            kernel_native_diagnostic(k,d)

if __name__=="__main__":unittest.main()
