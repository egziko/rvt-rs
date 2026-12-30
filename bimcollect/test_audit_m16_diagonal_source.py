import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit_m16_diagonal_source import source_gate, source_bodies, exact_emitter_links


def body():
    return {
        "entity_index": 2, "mesh_sha256": "sha", "vertex_count": 8,
        "triangle_count": 4, "split_regions": False,
        "rows": [{
            "triangle_start": 0, "triangle_count": 2,
            "suspects": [{"triangle": 0}],
            "object_class": "Geometry", "source_class": "Plane",
            "source_object": 10, "face_object": 9,
            "constant_world_normals": True,
        }],
    }


class DiagonalSourceTest(unittest.TestCase):
    def test_same_plane_run(self):
        self.assertEqual(source_gate(body(), 0, 1)[0],
                         "plane_same_primitive_constant_normals")

    def test_neighbor_other_run(self):
        self.assertEqual(source_gate(body(), 0, 2)[0], "mate_outside_suspect_primitive")

    def test_nonplane(self):
        b=body()
        b["rows"][0]["source_class"]="CylSurf"
        self.assertEqual(source_gate(b,0,1)[0], "same_primitive_not_plane")

    def test_unknown_class_not_plane(self):
        b=body()
        b["rows"][0]["source_object"]=None
        self.assertEqual(source_gate(b,0,1)[0], "same_primitive_not_plane")

    def test_nonconstant_normals(self):
        b=body()
        b["rows"][0]["constant_world_normals"]=False
        self.assertEqual(source_gate(b,0,1)[0], "plane_not_constant_world_normals")

    def test_split_regions_withheld(self):
        b=body()
        b["split_regions"]=True
        self.assertEqual(source_gate(b,0,1)[0], "plane_split_region_policy_withheld")

    def test_ambiguous_suspect_run(self):
        b=body()
        b["rows"] *= 2
        with self.assertRaises(ValueError):
            source_gate(b,0,1)

    @patch("audit_m16_diagonal_source.audit_body")
    def test_source_body_duplicate_failed_changed(self, guard):
        b=body()
        expect={2:{"mesh_sha256":"sha","vertex_count":8,"triangle_count":4}}
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/"w"
            def write(rows):
                log.write_text("".join("M16S\t"+json.dumps(row)+"\n" for row in rows))
            write([b])
            self.assertEqual(source_bodies(log,expect,set()),{2:b})
            self.assertEqual(source_bodies(log,expect,{2}),{})
            write([b,b])
            self.assertEqual(source_bodies(log,expect,set()),{})
            write([{**b,"mesh_sha256":"changed"}])
            self.assertEqual(source_bodies(log,expect,set()),{})
            self.assertGreaterEqual(guard.call_count,2)

    def test_emitter_join(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.ifc"
            p.write_text("#7=IFCSHAPEREPRESENTATION(#1,'Body','Tessellation',(#8));\n"
                         "#9=IFCSHAPEREPRESENTATION(#1,'Body','MappedRepresentation',(#10));\n")
            self.assertEqual(exact_emitter_links(p,{7:(2,"direct")}),{8:(2,"direct")})
            p.write_text(p.read_text()+"#11=IFCSHAPEREPRESENTATION(#1,'Body','Tessellation',(#8));\n")
            with self.assertRaises(ValueError):
                exact_emitter_links(p,{7:(2,"direct"),11:(3,"direct")} )

if __name__=="__main__":
    unittest.main()
