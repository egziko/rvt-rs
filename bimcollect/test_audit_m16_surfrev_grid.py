"""Exact SurfRev source trace membership controls (synthetic)."""
import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path
from audit_m16_surfrev_grid import audit


def bits(x):return struct.pack(">d",float(x)).hex()
def rows(values):return [[bits(x) for x in p] for p in values]


def fixture():
    p={"kind":"face","source_owner_id":8,"face_object":2,"source_object":3,
       "surface_class":"SurfRev","face_tag":9,"render_style_id":-1,
       "vertices":rows([(0,0,0),(1,0,0),(0,1e-8,0),(1,1e-8,0)]),
       "triangles":[[0,1,3],[0,3,2]],
       "replay":{"rectangular":True,"exact_grid_position_order":True,"profile":"Arc",
                 "u":[bits(0),bits(1)],"v":[bits(0),bits(1e-8)],
                 "trim":rows([(0,0),(1,0),(1,1e-8),(0,1e-8)])}}
    row={"source_owner_id":8,"face_object":2,"source_object":3,"source_class":"SurfRev",
         "face_tag":9,"render_style_id":-1,"vertex_count":4,"triangle_count":2,
         "vertex_start":10,"triangle_start":20,"primitive":4,
         "suspects":[{"primitive_triangle":0,"triangle":20,"coord_index":[11,12,14],
                      "intrinsic":[list(p["vertices"][i]) for i in (0,1,3)]}]}
    return p,{"entity_index":1,"rows":[row]}


class SurfRevGrid(unittest.TestCase):
    def call(self,p,b):
        with tempfile.TemporaryDirectory() as d:
            a,c=Path(d)/"probe",Path(d)/"trace";a.write_text(json.dumps(p)+"\n")
            c.write_text("M16S\t"+json.dumps(b)+"\n")
            return audit(a,c)

    def test_two_distinct_raw_trim_samples(self):
        r=self.call(*fixture())
        self.assertEqual(r["matched_intrinsic_suspect_triangles"],1)
        self.assertEqual(r["shortest_intrinsic_edge_by_adjacent_grid_axis_and_trim_membership"],
                         {"v_axis_2_exact_raw_trim_samples":1})

    def test_only_one_exact_trim_sample(self):
        p,b=fixture();p["replay"]["trim"]=rows([(0,0),(1,0)])
        r=self.call(p,b)
        self.assertEqual(r["shortest_intrinsic_edge_by_adjacent_grid_axis_and_trim_membership"],
                         {"v_axis_1_exact_raw_trim_samples":1})

    def test_source_intrinsic_mismatch(self):
        p,b=fixture();b["rows"][0]["suspects"][0]["intrinsic"][0][0]=bits(2)
        with self.assertRaises(ValueError):self.call(p,b)

    def test_nonrectangular_refused(self):
        p,b=fixture();p["replay"]["rectangular"]=False
        with self.assertRaises(ValueError):self.call(p,b)


if __name__=="__main__":unittest.main()
