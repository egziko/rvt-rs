from __future__ import annotations
import copy
import unittest

from audit_m16_local_provenance import transaction_proof


def control():
    row={
        "triangle_start":0,"triangle_count":2,"vertex_start":0,"vertex_count":4,
        "object_class":"Geometry","source_class":"Plane","source_object":42,"face_object":5,
        "constant_world_normals":True,"material_id":73,"part_run":{"material_index":1},
        "suspects":[{"triangle":0,"intrinsic":[1],"normals":[1]},
                    {"triangle":1,"intrinsic":[1],"normals":[1]}],
    }
    b={"rows":[row],"part_runs_present":True,"split_regions":False}
    f=((1,2,3),(2,3,4),(4,5,6))
    p={"seed":0,"touched":(0,1),"point_rows":(0,1)}
    return b,f,p


class ProvenanceTests(unittest.TestCase):
    def test_single_primitive_and_complete_evidence(self):
        b,f,p=control()
        self.assertTrue(transaction_proof(b,f,p)["strict"])

    def test_cross_primitive_face_and_unused_point_refused(self):
        b,f,p=control();p["touched"]=(0,1,2)
        proof=transaction_proof(b,f,p)
        self.assertFalse(proof["same_primitive"])
        self.assertFalse(proof["strict"])
        b,f,p=control();p["point_rows"]=(0,4)
        self.assertFalse(transaction_proof(b,f,p)["same_primitive"])

    def test_touched_neighbor_without_intrinsic_bits_refused(self):
        b,f,p=control();b["rows"][0]["suspects"]=b["rows"][0]["suspects"][:1]
        proof=transaction_proof(b,f,p)
        self.assertTrue(proof["same_primitive"])
        self.assertEqual(proof["intrinsic"],1)
        self.assertFalse(proof["strict"])

    def test_material_normal_and_split_region_refused(self):
        for key,val in (("constant_world_normals",False),("material_id",None),
                        ("part_run",None),("source_class","HermiteFace")):
            b,f,p=control();b["rows"][0][key]=val
            self.assertFalse(transaction_proof(b,f,p)["strict"])
        b,f,p=control();b["split_regions"]=True
        self.assertFalse(transaction_proof(b,f,p)["strict"])
        b,f,p=control();b["rows"][0]["part_run"]={"material_index":None}
        self.assertFalse(transaction_proof(b,f,p)["strict"])


if __name__=="__main__":
    unittest.main()
