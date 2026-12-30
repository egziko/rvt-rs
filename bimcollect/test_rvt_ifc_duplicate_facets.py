#!/usr/bin/env python3
"""Negative controls for local duplicate-facet evidence; synthetic geometry only."""
import unittest
from pathlib import Path
import tempfile
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from rvt_ifc_duplicate_facets import mesh_audit, area_category, attribute_evidence, audit

P=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
F=((1,3,2),(1,2,4),(2,3,4),(3,1,4))
D=(3,2,1)  # cyclic permutation of F[0]


class MeshTests(unittest.TestCase):
    def test_exact_cyclic_dup_in_closed_tetra_passes(self):
        r=mesh_audit(P,F+(D,))
        self.assertEqual(r["same_winding_exact_index_candidate_faces"],1)
        self.assertEqual(r["index_before_nonmanifold"],3)
        self.assertEqual(r["index_tentative_after_nonmanifold"],0)
        self.assertEqual(r["same_winding_exact_index_faces_passing_local_edge_gate"],1)

    def test_isolated_double_face_refuses_new_boundary(self):
        r=mesh_audit(P,(F[0],D))
        self.assertEqual(r["index_before_boundary"],0)
        self.assertEqual(r["index_tentative_new_boundary"],3)
        self.assertEqual(r["sets_refused_new_edge_defect"],1)
        self.assertEqual(r["sets_passing_local_edge_gate"],0)

    def test_reverse_winding(self):
        r=mesh_audit(P,F+((1,2,3),))
        self.assertEqual(r["mixed_reverse_winding_position_groups"],1)
        self.assertEqual(r["same_winding_exact_index_candidate_faces"],0)

    def test_coordinate_alias_distinct_indices(self):
        r=mesh_audit(P+P[:3],F+((5,7,6),))
        self.assertEqual(r["coordinate_alias_records"],3)
        self.assertEqual(r["duplicate_position_face_occurrences"],1)
        self.assertEqual(r["duplicate_index_face_occurrences"],0)
        self.assertEqual(r["additional_duplicate_faces_visible_only_by_position"],1)
        self.assertEqual(r["same_winding_exact_index_candidate_faces"],0)
        self.assertEqual(r["position_before_nonmanifold"],3)
        self.assertEqual(r["index_before_nonmanifold"],0)

    def test_color_conflict_and_equal_colors_both_block(self):
        red=(1.,0.,0.,1.)
        blue=(0.,0.,1.,1.)
        conflict=mesh_audit(P,F+(D,),face_colors=[red]*4+[blue])
        same=mesh_audit(P,F+(D,),face_colors=[red]*5)
        self.assertEqual(conflict["face_color_conflict_position_groups"],1)
        self.assertEqual(same["face_color_conflict_position_groups"],0)
        for r in (conflict,same):
            self.assertEqual(r["candidate_block_indexed_color_map"],1)
            self.assertEqual(r["same_winding_exact_index_faces_hypothetical_tested"],0)

    def test_normal_texture_or_unknown_inverse_block(self):
        for key in ("normals","indexed_texture_map","unhandled_mesh_inverse"):
            r=mesh_audit(P,F+(D,),blockers={key})
            self.assertEqual(r["candidate_block_"+key],1)
            self.assertEqual(r["same_winding_exact_index_faces_hypothetical_tested"],0)

    def testpni(self):
        r=mesh_audit(P,F+(D,),pni=(1,2,3,4))
        self.assertEqual(r["duplicate_index_face_occurrences"],1)
        self.assertEqual(r["candidate_block_point_indirection"],1)
        self.assertEqual(r["sets_passing_local_edge_gate"],0)

    def test_pni_invalid(self):
        r=mesh_audit(P,F,pni=(1,2,3,5))
        self.assertEqual(r["invalid_point_indirection"],1)

    def test_degenerate_count_never_eligible(self):
        r=mesh_audit(P+(P[0],),(F[0],D,(1,5,2),(1,1,2),(1,1,2)))
        self.assertEqual(r["repeated_position_distinct_index_faces"],1)
        self.assertEqual(r["repeated_index_faces"],2)
        self.assertEqual(r["all_valid_position_duplicate_face_occurrences"],3)
        self.assertEqual(r["candidate_block_non_surface_or_invalid_faces"],1)
        self.assertEqual(r["sets_passing_local_edge_gate"],0)

    def test_invalid_face_blocks_other_good_faces(self):
        r=mesh_audit(P,F+(D,(1,2,5)))
        self.assertEqual(r["invalid_face"],1)
        self.assertEqual(r["same_winding_exact_index_candidate_faces"],1)
        self.assertEqual(r["sets_passing_local_edge_gate"],0)

    def test_zero_roundoff_not_mistaken_for_exact_zero(self):
        self.assertEqual(area_category(((0.,0.,0.),(1e-200,0.,0.),(0.,1e-200,0.))),
                         "cross_roundoff_zero")
        self.assertEqual(area_category(((0.,0.,0.),(1.,1.,1.),(2.,2.,2.))),"zero")

    def test_rounded_nonzero_collinear_companion_blocks_candidate(self):
        more=tuple((x*2**-48,y*2**-48,0.) for x,y in
                   ((-4464402954048089,-3501643129075831),
                    (274892741938816,-3132057752351436),
                    (5962047577123102,-2688555300282162)))
        self.assertEqual(area_category(more),"nonzero")
        r=mesh_audit(P+more,F+(D,(5,6,7)))
        self.assertEqual(r["candidate_block_other_rounded_nonzero_exact_zero_face"],1)
        self.assertEqual(r["sets_passing_local_edge_gate"],0)

    def test_nonfinite(self):
        r=mesh_audit(P+((float("nan"),1.,1.),),F)
        self.assertEqual(r["invalid_coordinate_list"],1)

    def test_no_dup_no_hypothesis(self):
        r=mesh_audit(P,F)
        for key in ("index_before_boundary","index_before_nonmanifold","index_before_winding_failure",
                    "duplicate_position_face_occurrences","sets_passing_local_edge_gate"):
            self.assertEqual(r[key],0)

    def test_nonadjacent_coordinate_alias_not_welded(self):
        r=mesh_audit(P+P[:3],((1,2,3),(5,6,7)))
        self.assertEqual(r["index_before_boundary"],6)
        self.assertEqual(r["position_before_winding_failure"],3)
        self.assertEqual(r["coordinate_alias_records"],3)
        self.assertEqual(r["sets_passing_local_edge_gate"],0)


class IFCIntegrationTests(unittest.TestCase):
    def test_serialized_face_color_and_budget(self):
        import ifcopenshell
        model=ifcopenshell.file(schema="IFC4")
        coords=model.create_entity("IfcCartesianPointList3D",CoordList=P)
        item=model.create_entity("IfcTriangulatedFaceSet",Coordinates=coords,Closed=True,
                                 CoordIndex=F+(D,))
        rgb=model.create_entity("IfcColourRgbList",ColourList=((1.,0.,0.),(0.,0.,1.)))
        model.create_entity("IfcIndexedColourMap",MappedTo=item,Opacity=1.,Colours=rgb,
                            ColourIndex=(1,1,1,1,2))
        colors,block=attribute_evidence(model,item,5)
        self.assertIn("indexed_color_map",block)
        self.assertEqual(colors[0],(1.,0.,0.,1.))
        self.assertNotEqual(colors[0],colors[-1])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"test.ifc"
            model.write(str(path))
            r=audit(path,5)
            self.assertEqual(r["totals"]["face_color_conflict_position_groups"],1)
            self.assertEqual(r["totals"].get("sets_passing_local_edge_gate",0),0)
            self.assertEqual(r["by_unique_body_owner_class"]["no_direct_or_mapped_body_owner"]["triangles"],5)
            skip=audit(path,4)
            self.assertEqual(skip["totals"]["face_sets_skipped_budget"],1)
            self.assertEqual(skip["totals"]["triangles_skipped_budget"],5)
            self.assertEqual(r["totals"]["candidate_block_no_unique_body_owner"],1)
            self.assertEqual(r["totals"]["candidate_block_declared_closed"],1)

    def test_body_owner_and_closed_blockers(self):
        import ifcopenshell
        import ifcopenshell.guid
        model=ifcopenshell.file(schema="IFC4")
        coords=model.create_entity("IfcCartesianPointList3D",CoordList=P)
        item=model.create_entity("IfcTriangulatedFaceSet",Coordinates=coords,Closed=False,
                                 CoordIndex=F+(D,))
        pt=model.create_entity("IfcCartesianPoint",Coordinates=(0.,0.,0.))
        axis=model.create_entity("IfcAxis2Placement3D",Location=pt)
        ctx=model.create_entity("IfcGeometricRepresentationContext",CoordinateSpaceDimension=3,
                                WorldCoordinateSystem=axis)
        rep=model.create_entity("IfcShapeRepresentation",ContextOfItems=ctx,
                                RepresentationIdentifier="Body",RepresentationType="Tessellation",
                                Items=(item,))
        shape=model.create_entity("IfcProductDefinitionShape",Representations=(rep,))
        model.create_entity("IfcSanitaryTerminal",GlobalId=ifcopenshell.guid.new(),Representation=shape)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"test.ifc"
            model.write(str(path))
            r=audit(path,5)
            self.assertEqual(r["by_mep_owner"]["MEP"]["triangles"],5)
            self.assertEqual(r["totals"]["sets_passing_local_edge_gate"],1)
            item.Closed=True
            model.write(str(path))
            r=audit(path,5)
            self.assertEqual(r["totals"]["candidate_block_declared_closed"],1)
            self.assertEqual(r["totals"].get("sets_passing_local_edge_gate",0),0)
            item.Closed=False
            model.create_entity("IfcSanitaryTerminal",GlobalId=ifcopenshell.guid.new(),Representation=shape)
            model.write(str(path))
            r=audit(path,5)
            self.assertEqual(r["totals"]["candidate_block_multiple_body_owners"],1)
            self.assertEqual(r["totals"].get("sets_passing_local_edge_gate",0),0)
            self.assertEqual(r["by_mep_owner"]["multiple_product_owners"]["triangles"],5)


if __name__=="__main__":
    unittest.main()
