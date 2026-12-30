import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from audit_m16_native_source import (
    exact_area,mesh_sha,update_suspect,point_bits,audit_body,audit,
    classify_source
)

POINTS=((0.,0.,0.),(1e-9,0.,0.),(0.,1.,0.))
FACES=((1,2,3),)
INTRINSIC=((0.,0.,0.),(.5,0.,0.),(1.,0.,0.))
def row_bits(points):
    return [list(p) for p in point_bits(points)]

def fixture():
    h=hashlib.sha256()
    update_suspect(h,0,FACES[0],POINTS)
    expect={"mesh_sha256":mesh_sha(POINTS,FACES),"triangle_count":1,
        "vertex_count":3,"zero_count":1,"zero_sha256":h.hexdigest(),"role":"direct"}
    item={"triangle":0,"primitive_triangle":0,"coord_index":[1,2,3],
        "intrinsic":row_bits(INTRINSIC),"world":row_bits(POINTS),"local":row_bits(POINTS),
        "normals":row_bits(((0.,0.,1.),)*3)}
    row={"primitive":0,"vertex_start":0,"vertex_count":3,"triangle_start":0,"triangle_count":1,
         "source_owner_id":None,"object_index":3,"face_tag":0,"render_style_id":9,"material_id":None,
         "object_class":"Geometry","source_class":"Plane","source_object":5,"face_object":4,
         "constant_world_normals":True,"part_run":None,"suspects":[item]}
    body={"entity_index":0,"element_id":1,"ifc_type":"IFCPIPEFITTING","mesh_sha256":expect["mesh_sha256"],
          "vertex_count":3,"triangle_count":1,"split_regions":False,"primitive_count":1,"rows":[row],
          "part_runs_present":False}
    return expect,body

class M16TraceTests(unittest.TestCase):
    def test_exact_zero_and_bin(self):
        self.assertEqual(exact_area(INTRINSIC),("zero","zero"))
        self.assertEqual(exact_area(POINTS),("nonzero","1e-12..<1e-9"))
    def test_exact_bits_and_ordinal_join(self):
        e,b=fixture()
        counts,groups=audit_body(b,e)
        self.assertEqual(counts["triangles"],1)
        self.assertEqual(counts["stage:zero|nonzero|nonzero"],1)
        self.assertIn(("IFCPIPEFITTING","Geometry:Plane"),groups)
    def test_wrong_order_changes_mesh_digest(self):
        self.assertNotEqual(mesh_sha(POINTS,FACES),mesh_sha(POINTS,((1,3,2),)))
    def test_body_hash_refusal(self):
        e,b=fixture()
        b["mesh_sha256"]="0"*64
        with self.assertRaises(ValueError): audit_body(b,e)
    def test_local_coordinate_change_refusal(self):
        e,b=fixture()
        b["rows"][0]["suspects"][0]["local"]=row_bits(((0.,0.,0.),(2e-9,0.,0.),(0.,1.,0.)))
        with self.assertRaises(ValueError): audit_body(b,e)
    def test_local_order_change_refusal(self):
        e,b=fixture()
        b["rows"][0]["suspects"][0]["coord_index"]=[1,3,2]
        with self.assertRaises(ValueError): audit_body(b,e)
    def test_missing_face_refusal(self):
        e,b=fixture()
        b["rows"][0]["suspects"]=[]
        with self.assertRaises(ValueError): audit_body(b,e)
    def test_native_unknown_is_not_class_evidence(self):
        e,b=fixture();r=b["rows"][0]
        r["face_object"]=None
        self.assertEqual(classify_source(r),"unknown")
        totals,groups=audit_body(b,e)
        self.assertEqual(totals["native_class_known"],0)
        self.assertIn(("IFCPIPEFITTING","unknown"),groups)
    def test_part_run_flag_mismatch_refused(self):
        e,b=fixture(); b["part_runs_present"]=True
        with self.assertRaises(ValueError): audit_body(b,e)
    def test_file_join_and_actual_emitter(self):
        e,b=fixture()
        ifc=b"#1=IFCCARTESIANPOINTLIST3D(((0.000000,0.000000,0.000000),(0.000000,0.000000,0.000000),(0.000000,0.304800,0.000000)));\n#2=IFCTRIANGULATEDFACESET(#1,$,$,((1,2,3)),$);\n#3=IFCSHAPEREPRESENTATION(#99,'Body','Tessellation',(#2));\n"
        witness="M15W\t2\t1\t"+",".join("("+",".join(p)+")" for p in point_bits(POINTS))+"\t(1,2,3)\n"
        # One extra non-emitted body must not be attributed even if identical.
        extra=copy.deepcopy(b);extra["entity_index"]=9
        logs="M16S\t"+json.dumps(extra)+"\nM16S\t"+json.dumps(b)+"\n"+witness+"M16E\t0\t3\tmap_representative\n"
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)/"base";trace=Path(td)/"trace"
            base.mkdir();trace.mkdir()
            for d in (base,trace):
                (d/"model.ifc").write_bytes(ifc)
                for name in ("diagnostics.json","takeoff.json","colors.json"):
                    (d/name).write_text("{}")
            (trace/"witness.log").write_text(logs)
            result=audit(base,trace)
            self.assertEqual(result["coverage"]["attributed_map_representative_triangles"],1)
            self.assertEqual(result["coverage"]["unconsumed_saved_body_trace"],1)
            self.assertEqual(result["coverage"]["held_unattributed_triangles"],0)
            # A duplicate matching M16S row makes source ownership ambiguous.
            (trace/"witness.log").write_text(logs+"M16S\t"+json.dumps(b)+"\n")
            result=audit(base,trace)
            self.assertEqual(result["coverage"]["held_unattributed_triangles"],1)
            self.assertEqual(result["coverage"]["ambiguous_owner_traces_held"],1)
            # A source failure on even one trace of the actual owner withholds it.
            (trace/"witness.log").write_text(logs+"M16_FAIL\t0\tchanged\n")
            result=audit(base,trace)
            self.assertEqual(result["coverage"]["expected_owner_failures_held"],1)
            self.assertEqual(result["coverage"]["held_unattributed_triangles"],1)
            # A missing M15 witness must fail closed.
            (trace/"witness.log").write_text(logs.replace(witness,""))
            with self.assertRaises(ValueError): audit(base,trace)

if __name__=="__main__": unittest.main()
