#!/usr/bin/env python3
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest

import audit_m15_degenerate as audit


def grid(source):
    coords = tuple(audit.point_micrometers_from_feet(p) for p in source)
    floats = tuple(tuple(x / 1_000_000 for x in p) for p in coords)
    return coords, floats


def run(source, faces, **kwargs):
    p,f = grid(source)
    return audit.audit_set(p,f,faces,source,**kwargs)


def bits(v):
    return struct.pack(">d",v).hex()


def witness(set_id, list_id, source, faces):
    points = ",".join("(" + ",".join(bits(v) for v in p) + ")" for p in source)
    indices = ",".join("(" + ",".join(str(v) for v in p) + ")" for p in faces)
    return f"M15W\t{set_id}\t{list_id}\t{points}\t{indices}\n"


def writer_rows(source, faces):
    points = ",".join("(" + ",".join(format(v*0.3048,".6f") for v in p) + ")"
                      for p in source)
    indices = ",".join("(" + ",".join(str(v) for v in p) + ")" for p in faces)
    return (f"#1=IFCCARTESIANPOINTLIST3D(({points}));\n"
            f"#2=IFCTRIANGULATEDFACESET(#1,$,$,({indices}),$);\n")


class ExactDegeneracyTest(unittest.TestCase):
    base = ((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,-1.,0.))
    paired = ((1,2,3),(2,1,4))

    def test_exact_decimal_zero_not_float_zero(self):
        coords = ((-43902267,-96871468,39939938),(-43900746,-96874246,39937907),
                  (-43898718,-96877950,39935199))
        floats = tuple(tuple(x/1e6 for x in p) for p in coords)
        stats, selected = audit.audit_set(coords,floats,((1,2,3),))
        self.assertEqual(stats["exact_decimal_zero_but_float_nonzero"],1)
        self.assertEqual(stats["exact_zero_three_distinct_collinear_points"],1)
        self.assertFalse(selected)

    def test_exact_decimal_nonzero_float_zero(self):
        coords = ((0,0,0),(356570588,356570589,0),(356570589,356570590,0))
        floats = tuple(tuple(x/1e6 for x in p) for p in coords)
        stats, selected = audit.audit_set(coords,floats,((1,2,3),))
        self.assertEqual(stats["float_zero_but_nonzero_exact_decimal"],1)
        self.assertEqual(stats["exact_decimal_zero"],0)
        self.assertFalse(selected)

    def test_missing_witness_never_candidate(self):
        coords,floats = grid(self.base)
        stats, selected = audit.audit_set(coords,floats,self.paired+((1,1,2),))
        self.assertEqual(stats["held_missing_prewriter_witness"],1)
        self.assertFalse(selected)

    def test_source_zero_repeated_index_supported(self):
        stats, selected = run(self.base,self.paired+((1,1,2),))
        self.assertEqual(selected,(2,))
        self.assertEqual(stats["prewriter_collapsed_vertex"],1)

    def test_distinct_aliased_indices_cancel_in_opposed_pair(self):
        pts = self.base+(self.base[0],)
        stats, selected = run(pts,self.paired+((1,5,2),(1,2,5)))
        self.assertEqual(selected,(2,3))
        self.assertEqual(stats["exact_zero_distinct_indices_coincident_coordinates"],2)

    def test_non_cancelling_distinct_indices_rejected(self):
        pts = self.base+(self.base[0],)
        stats, selected = run(pts,self.paired+((1,5,2),))
        self.assertEqual(stats["held_nonzero_signed_boundary"],1)
        self.assertFalse(selected)

    def test_rounded_nonzero_held(self):
        pts = self.base+((0.,0.00000001,0.),)
        stats,selected = run(pts,self.paired+((1,5,2),))
        self.assertEqual(stats["six_decimal_serialization_created_exact_zero"],1)
        self.assertEqual(stats["held_nonzero_prewriter"],1)
        self.assertFalse(selected)

    def test_source_exact_collinear_with_three_points_held(self):
        pts = self.base+((0.5,0.,0.),)
        stats,selected = run(pts,self.paired+((1,5,2),))
        self.assertEqual(stats["prewriter_exact_collinear"],1)
        self.assertEqual(stats["held_distinct_collinear_geometry"],1)
        self.assertFalse(selected)

    def test_rounding_revived_source_zero_not_support(self):
        pts = ((0.,0.,0.),(1e-6,2e-6,0.),(2e-6,4e-6,0.))
        stats,selected = run(pts,((1,2,3),(1,1,2)))
        self.assertEqual(stats["held_no_surviving_support"],1)
        self.assertFalse(selected)

    def test_isolated_line_rejected(self):
        pts = self.base+((2.,0.,0.),)
        stats,selected = run(pts,self.paired+((1,1,5),))
        self.assertEqual(stats["held_no_surviving_support"],1)
        self.assertFalse(selected)

    def test_declared_closed_and_other_roles_held(self):
        stats,selected = run(self.base,self.paired+((1,1,2),),allow_cleanup=False)
        self.assertEqual(stats["held_declared_closed_or_unsupported_closure"],1)
        self.assertFalse(selected)

    def test_no_new_bad_edges_even_if_total_bad_count_falls(self):
        from collections import Counter
        total = Counter({(1,2): 2,(2,3): 3})
        signed = Counter({(1,2):0,(2,3):1})
        self.assertFalse(audit.no_new_bad(total,signed,Counter({(1,2):1,(2,3):1}),
                                        Counter({(1,2):1,(2,3):1})))

    def test_changed_source_coordinates_rejected(self):
        coords,floats=grid(self.base)
        with self.assertRaisesRegex(ValueError,"reproduce"):
            audit.audit_set(coords,floats,self.paired,
                            ((4.,0.,0.),)+self.base[1:])

    def test_sparse_witness_missing_or_extra_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp); p=d/"model.ifc"; w=d/"witness.txt"
            p.write_text(writer_rows(self.base,self.paired+((1,1,2),)))
            w.write_text("")
            with self.assertRaisesRegex(ValueError,"missing pre-writer"):
                audit.scan_ifc(p,w)
            p.write_text(writer_rows(self.base,self.paired))
            w.write_text(witness(2,1,self.base,self.paired))
            with self.assertRaisesRegex(ValueError,"unexpected witness"):
                audit.scan_ifc(p,w)

    def test_wrong_ordered_face_witness_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp); p=d/"model.ifc"; w=d/"witness.txt"
            faces=self.paired+((1,1,2),)
            p.write_text(writer_rows(self.base,faces))
            w.write_text(witness(2,1,self.base,faces[::-1]))
            with self.assertRaisesRegex(ValueError,"sequence mismatch"):
                audit.scan_ifc(p,w)

    def test_unknown_inverse_blocks_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"model.ifc"
            p.write_text(writer_rows(self.base,self.paired+((1,1,2),))
                         +"#3=IFCSHAPEREPRESENTATION(#10,'Body','Tessellation',(#2));\n"
                         +"#4=IFCINDEXEDCOLOURMAP(#2,$,#20,(1,1,1));\n")
            kept,blocks=audit.inverse_gate(p,{2:(2,)})
            self.assertFalse(kept)
            self.assertIn("IFCINDEXEDCOLOURMAP",blocks[2])

    def test_shared_representation_map_refused(self):
        import ifcopenshell
        import ifcopenshell.guid
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"model.ifc"
            m=ifcopenshell.file(schema="IFC4")
            coord=m.create_entity("IfcCartesianPointList3D",CoordList=[(0.,0.,0.),(1.,0.,0.),(0.,1.,0.)])
            mesh=m.create_entity("IfcTriangulatedFaceSet",Coordinates=coord,CoordIndex=[(1,2,3),(1,1,2)])
            point=m.create_entity("IfcCartesianPoint",Coordinates=(0.,0.,0.))
            axis=m.create_entity("IfcAxis2Placement3D",Location=point)
            context=m.create_entity("IfcGeometricRepresentationContext",CoordinateSpaceDimension=3,
                                    WorldCoordinateSystem=axis)
            rep=m.create_entity("IfcShapeRepresentation",ContextOfItems=context,RepresentationIdentifier="Body",
                                RepresentationType="Tessellation",Items=[mesh])
            pds=m.create_entity("IfcProductDefinitionShape",Representations=[rep])
            m.create_entity("IfcBuildingElementProxy",GlobalId=ifcopenshell.guid.new(),Representation=pds)
            m.write(str(p))
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            admitted,blocked=audit.inverse_gate(p,{mesh.id():(1,)},digest)
            self.assertEqual(admitted,{mesh.id():(1,)})
            self.assertFalse(blocked)
            m.create_entity("IfcRepresentationMap",MappingOrigin=axis,MappedRepresentation=rep)
            m.write(str(p))
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            admitted,blocked=audit.inverse_gate(p,{mesh.id():(1,)},digest)
            self.assertFalse(admitted)
            self.assertIn("NOT_UNIQUE_DIRECT_NONFEATURE_BODY",blocked[mesh.id()])


if __name__ == "__main__":
    unittest.main()
