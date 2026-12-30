import copy
import json
import unittest
import numpy as np
import audit_m19_complete_body as a

SHA="a"*64
HASH="b"*64
T=2
M=np.eye(4).tolist()
PIN={"rvt":SHA,"targets":{T}}
def scope_mock():
    header={"kind":"header","file_sha":SHA,"saved":2024,"layout":2024,"roots":[T],"detail":3,"schema_sha":HASH}
    selection={"kind":"selection","root":T,"root_sha":HASH,"selected_carriers":1,"traversal_diagnostics":[]}
    c={"kind":"carrier","root":T,"owner":3,"owner_sha":SHA,"carrier":4,"class":"Geometry",
       "face_count":1,"faces":[{"face_index":5,"tag":6,"surface":"Plane"}],"hidden":False,"filtered":False,"transform":copy.deepcopy(M)}
    census={"kind":"pointer_census","successful_resolver_calls_not_unique_spans":{"owning":1,"external":1,"null":0}}
    return [header,selection,c,census]

def mesh_mock():
    h={"kind":"header","model_sha256":SHA,"roots":[T],"detail":3,"coordinate_frame":"local_feet"}
    q={"kind":"selection","root":T,"root_sha":HASH,"selected_carriers":1,"traversal_diagnostics":[],"diagnostics":[],"unbounded":0}
    c=copy.deepcopy(scope_mock()[2])
    # Fourteen distinct valid triangles, arbitrary synthetic numerical data.
    v=[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]
    for i in range(1,14):v.extend([[0.,0.,float(i)],[1.,0.,float(i)],[0.,1.,float(i)]])
    p={"kind":"primitive","root":T,"owner":3,"carrier":4,"face_index":5,"tag":6,"vertices":v,
       "triangles":[[3*i,3*i+1,3*i+2] for i in range(14)]}
    return [h,q,c,p]

class CompleteSourceGate(unittest.TestCase):
    def gate(self, mesh=None, scope=None):
        h,s,c=a.scope_rows(scope or scope_mock(),PIN)
        return a.source_rows(mesh or mesh_mock(),h,s,c)
    def test_positive(self):
        data,w=self.gate();self.assertEqual(data[T][(3,4)].shape,(14,3,3))
        self.assertEqual(w[str(T)],{"owners":{"2":HASH,"3":SHA},"carrier_count":1})
    def test_no_mesh(self):
        with self.assertRaises(ValueError):self.gate(mesh=mesh_mock()[:-1])
    def test_face_tag_mutation(self):
        m=mesh_mock();m[-1]["tag"]=7
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_stale_owner(self):
        m=mesh_mock();m[2]["owner_sha"]="c"*64
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_duplicate_source_face(self):
        m=mesh_mock();m.append(copy.deepcopy(m[-1]))
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_refusal(self):
        m=mesh_mock();m[1]["diagnostics"]=["unmeasured source"]
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_missing_raw_pointer_proof(self):
        r=scope_mock();r[-1]["successful_resolver_calls_not_unique_spans"]["external"]=0
        with self.assertRaises(ValueError):self.gate(scope=r)
    def test_wrong_detail(self):
        m=mesh_mock();m[0]["detail"]=1
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_bad_index(self):
        m=mesh_mock();m[-1]["triangles"][0]=[0,1,10000]
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_bad_duplicate_index(self):
        m=mesh_mock();m[-1]["triangles"][0]=[0,1,1]
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_nonrigid(self):
        r=scope_mock();r[2]["transform"][0][0]=2
        with self.assertRaises(ValueError):self.gate(scope=r)
    def test_world_transform_not_matched(self):
        m=mesh_mock();m[0]["coordinate_frame"]="world_feet"
        m[-1]["transform"]=np.eye(4).tolist();m[-1]["transform"][1][3]=1
        with self.assertRaises(ValueError):self.gate(mesh=m)
    def test_mirrored_winding(self):
        r=scope_mock();m=mesh_mock()
        mirror=np.diag([-1.,1.,1.,1.]).tolist()
        r[2]["transform"]=mirror;m[2]["transform"]=mirror
        data,_=self.gate(mesh=m,scope=r)
        np.testing.assert_array_equal(data[T][(3,4)][0],[[0,0,0],[0,1,0],[-1,0,0]])
    def test_absent_visible_carrier(self):
        r=scope_mock();r[1]["selected_carriers"]=2
        with self.assertRaises(ValueError):self.gate(scope=r)
    def test_multiple_visible_face_missing(self):
        r=scope_mock();m=mesh_mock()
        for c in (r[2],m[2]):
            c["face_count"]+=1;c["faces"].append({"face_index":7,"tag":8,"surface":"Plane"})
        r[-1]["successful_resolver_calls_not_unique_spans"]["external"]=3
        with self.assertRaises(ValueError):self.gate(mesh=m,scope=r)
class RetainedControlGate(unittest.TestCase):
    def inputs(self):
        r=scope_mock();m=mesh_mock()
        r[2]["carrier"]=148;m[2]["carrier"]=148;m[3]["carrier"]=148
        h,s,c=a.scope_rows(r,PIN)
        ctrl=[{"kind":"header","model_sha256":SHA,"roots":[T],"coordinate_frame":"world_feet"},
              {**copy.deepcopy(m[2]),"detail":3},
              {**copy.deepcopy(m[-1]),"kind":"complete_carrier_primitive","detail":3,"transform":copy.deepcopy(M)}]
        return h,s,c,m,ctrl
    def test_exact_source_control_retained(self):
        h,s,c,m,ctrl=self.inputs()
        # Deliberately differ from proposed recut. Existing source must win.
        ctrl[-1]["vertices"][0]=[0.,0.,1.]
        mixed,w=a.merge_complete_source_controls(m,ctrl,h,s,c)
        self.assertEqual(mixed[0]["coordinate_frame"],"mixed_native")
        self.assertEqual(mixed[-1]["vertices"],ctrl[-1]["vertices"])
        self.assertNotEqual(mixed[-1]["vertices"],m[-1]["vertices"])
        self.assertEqual(mixed[-1]["coordinate_frame"],"world_feet")
        self.assertEqual(len(w),1)
    def test_missing_source_control_refused(self):
        h,s,c,m,ctrl=self.inputs()
        with self.assertRaises(ValueError):a.merge_complete_source_controls(m,ctrl[:-1],h,s,c)
    def test_wrong_control_face_refused(self):
        h,s,c,m,ctrl=self.inputs()
        ctrl[-1]["tag"]=7
        with self.assertRaises(ValueError):a.merge_complete_source_controls(m,ctrl,h,s,c)
    def test_wrong_control_pose_refused(self):
        h,s,c,m,ctrl=self.inputs()
        ctrl[-1]["transform"][0][3]=5
        with self.assertRaises(ValueError):a.merge_complete_source_controls(m,ctrl,h,s,c)
    def test_exact_empty_carrier_requires_raw_zero_proof(self):
        r=scope_mock();r[1]["selected_carriers"]=2
        c=copy.deepcopy(r[2]);c["carrier"]=7;c["face_count"]=0;c["faces"]=[]
        r.insert(3,c)
        with self.assertRaises(ValueError):a.scope_rows(r,PIN)
        c["exact_empty_vectors"]=True
        self.assertEqual(len(a.scope_rows(r,PIN)[2][T]),2)

class WriterKernelGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        a.ref.wc.setup(Path(__file__).resolve().parents[1])
    def test_exact_triangle(self):
        t=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        self.assertEqual(a.kernel_diagnostic(t,t)["kernel_direct_sampled_surface_score"]["worst_sample_mm"],0)
    def test_reversed_kernel_triangle_refused(self):
        t=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        with self.assertRaises(ValueError):a.kernel_diagnostic(t[:,[0,2,1]],t)
    def test_new_kernel_vertex_refused(self):
        t=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]]);k=t.copy();k[0,1,0]+=.00001
        with self.assertRaises(ValueError):a.kernel_diagnostic(k,t)
    def test_unmatched_kernel_shape_refused(self):
        # Kernel can only use original vertices but this triangle fills a gap.
        d=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],
                    [[4.,0.,0.],[5.,0.,0.],[4.,1.,0.]]])
        k=np.array([[[0.,0.,0.],[5.,0.,0.],[0.,1.,0.]]])
        with self.assertRaises(ValueError):a.kernel_diagnostic(k,d)

class RuledChordProofGate(unittest.TestCase):
    def proof(self):
        return {"source_sha":a.ref.PINS["office"]["rvt"],"reference_sha":a.ref.PINS["office"]["reference"],"faces":[
            {"tag":12,"source_samples_above_1mm":352,"classified_coarse_reference_chord_samples":343,
             "maximum_reference_corner_to_native_ruled_surface_mm":.88139,
             "maximum_source_sample_to_native_ruled_surface_mm":.12638,"maximum_forward_sample_mm":2.401002},
            {"tag":58,"source_samples_above_1mm":4,"classified_coarse_reference_chord_samples":4,
             "maximum_reference_corner_to_native_ruled_surface_mm":1.9e-7,
             "maximum_source_sample_to_native_ruled_surface_mm":1e-11,"maximum_forward_sample_mm":1.068466}]}
    def test_partial_proof_explicitly_reported(self):
        r=a.validate_ruled_chord_proof(self.proof())
        self.assertEqual(r["unclassified_samples"],9);self.assertFalse(r["all_outliers_classified"])
    def test_reduced_classification_refused(self):
        p=self.proof();p["faces"][0]["classified_coarse_reference_chord_samples"]=342
        with self.assertRaises(ValueError):a.validate_ruled_chord_proof(p)
    def test_wrong_reference_pin_refused(self):
        p=self.proof();p["reference_sha"]="c"*64
        with self.assertRaises(ValueError):a.validate_ruled_chord_proof(p)
    def test_excess_trim_residual_refused(self):
        p=self.proof();p["faces"][1]["maximum_source_sample_to_native_ruled_surface_mm"]=.21
        with self.assertRaises(ValueError):a.validate_ruled_chord_proof(p)
    def test_invalid_tag58_corner_residual_refused(self):
        p=self.proof();p["faces"][1]["maximum_reference_corner_to_native_ruled_surface_mm"]=.01
        with self.assertRaises(ValueError):a.validate_ruled_chord_proof(p)
if __name__=="__main__":unittest.main()
