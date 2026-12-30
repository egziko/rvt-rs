"""Review-only source grid alias controls; synthetic probe and M16S rows."""
import copy
import math
import struct
import unittest
from audit_m16_native_grid import audit_face


def bits(x): return struct.pack(">d",float(x)).hex()
def rows(points): return [[bits(v) for v in p] for p in points]


def fixture():
    us=(0.0,1.0,1.0+1.225e-12,2.0,3.0)
    vs=(0.0,1.0)
    # Simulate exact identical XYZ evaluation in two adjacent columns.
    xyz=tuple((x,v,0.0) for v in vs for x in (0.,1.,1.,2.,3.))
    normals=tuple((math.cos(u),math.sin(u),0.0) for v in vs for u in us)
    triangles=[]
    for j in range(len(vs)-1):
        for i in range(len(us)-1):
            a=j*len(us)+i;b=a+1;c=a+len(us);d=c+1
            triangles.extend(((a,b,d),(a,d,c)))
    probe={
        "surface_class":"CylSurf","loop_count":1,"region_count":0,"source_object":11,
        "face_tag":2,"render_style_id":-1,"vertices":rows(xyz),"normals":rows(normals),
        "triangles":[list(t) for t in triangles],
        "replay":{"rectangular":True,"exact_grid_replay":True,"positions_match":True,
            "normals_match":True,"triangles_match":True,
            "u":[bits(u) for u in us],"v":[bits(v) for v in vs],
            "u_origins_regular_trim":[[True,True],[True,False],[False,True],[True,True],[True,True]],
            "trim":rows([(0,0),(us[2],0),(2,0),(3,0),(3,1),(0,1)]),
            "angular_step":bits(1.01),"radius":bits(1.0)}}
    row={"source_class":"CylSurf","source_object":11,"face_tag":2,"render_style_id":-1,
         "part_run":None,"vertex_start":10,"vertex_count":len(xyz),"triangle_start":20,
         "triangle_count":len(triangles),"suspects":[]}
    for i in [2,3]:
        t=triangles[i]
        row["suspects"].append({"primitive_triangle":i,"triangle":20+i,
              "coord_index":[x+11 for x in t],"intrinsic":rows([xyz[x] for x in t]),
              "normals":rows([normals[x] for x in t])})
    return probe,row,{"part_runs_present":False}


class GridAliasTests(unittest.TestCase):
    def test_exact_review_but_strict_refusal(self):
        r=audit_face(*fixture())
        self.assertEqual(r["review_removed_zero_triangles"],2)
        self.assertEqual(r["review_preserved_nonzero_coordinate_triangles"],6)
        self.assertTrue(r["review_exact_coordinate_winding_and_multiplicity_unchanged"])
        self.assertTrue(r["review_exact_signed_geometric_and_redirected_index_boundary_unchanged"])
        self.assertTrue(r["review_exact_oriented_area_and_tetrahedral_numerator_unchanged"])
        self.assertFalse(r["strict_bit_identical_native_parameter_and_normal_admitted"])
        self.assertGreater(r["positive_uv_gap_rad"],0)
        self.assertGreater(r["max_native_normal_angle_rad"],0)

    def test_native_trace_bits_mismatch(self):
        p,r,b=fixture();r["suspects"][0]["intrinsic"][0][0]=bits(9)
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_wrong_source_face_identity(self):
        p,r,b=fixture();r["source_object"]+=1
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_incomplete_source_zero_witness(self):
        p,r,b=fixture();r["suspects"].pop()
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_trim_anchor_conflict(self):
        p,r,b=fixture();p["replay"]["trim"].append([p["replay"]["u"][1],bits(0)])
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_original_chord_bound_exceeded(self):
        p,r,b=fixture();p["replay"]["angular_step"]=bits(0.99)
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_native_region_or_material_run_refusal(self):
        p,r,b=fixture();p["region_count"]=1
        with self.assertRaises(ValueError):audit_face(p,r,b)
        p,r,b=fixture();b["part_runs_present"]=True
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_normal_difference_review_cap(self):
        p,r,b=fixture()
        # The regular column has deliberately incorrect different normals.
        p["normals"][1]=[bits(0),bits(0),bits(1)]
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_exact_index_neighbor_not_ordered(self):
        p,r,b=fixture();r["suspects"][0]["coord_index"][0]+=1
        with self.assertRaises(ValueError):audit_face(p,r,b)

    def test_not_exact_grid_replay(self):
        p,r,b=fixture();p["replay"]["positions_match"]=False
        with self.assertRaises(ValueError):audit_face(p,r,b)


if __name__=="__main__":unittest.main()
