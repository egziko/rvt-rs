import unittest
import tempfile
from pathlib import Path
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch
import audit_m17_wc_review as audit
import numpy as np
from audit_m17_wc_review import (
    checked_triangles, face_bijection, exact_zero, exact_position_topology,
    diagnostics_delta, FT_TO_MM,
)

class MatchTests(unittest.TestCase):
    def setUp(self):
        self.tri=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        self.other=np.array([[1.,0.,0.],[1.,1.,0.],[0.,1.,0.]])
    def test_cyclic_orientation(self):
        a=np.array([self.tri,self.other])
        b=np.array([np.roll(self.other,1,axis=0),np.roll(self.tri,2,axis=0)])
        result,p=face_bijection(a,b,0)
        self.assertTrue(result['complete_correspondence'])
        self.assertEqual(result['continuous_surface_correspondence_upper_mm'],0)
        self.assertEqual(p,{0:(1,0),1:(0,0)})
    def test_reversed_refused_oriented(self):
        a=np.array([self.tri]);b=a[:,[0,2,1]]
        self.assertFalse(face_bijection(a,b,0,oriented=True)[0]['complete_correspondence'])
        result,_=face_bijection(a,b,0,oriented=False)
        self.assertTrue(result['complete_correspondence'])
        self.assertFalse(result['orientation_preserved'])
    def test_translation_no_registration(self):
        a=np.array([self.tri]);b=a+[0,0,1]
        self.assertFalse(face_bijection(a,b,0.001)[0]['complete_correspondence'])
    def test_long_corner_bound(self):
        a=np.array([self.tri]);b=a+[0,0,1e-6]
        r,_=face_bijection(a,b,0.001)
        self.assertTrue(r['complete_correspondence'])
        self.assertAlmostEqual(r['continuous_surface_correspondence_upper_mm'],1e-6*FT_TO_MM)
    def test_duplicate_can_only_match_one(self):
        a=np.array([self.tri,self.tri]);b=np.array([self.tri])
        r,_=face_bijection(a,b,0)
        self.assertEqual(r['matched'],1)
        self.assertFalse(r['complete_correspondence'])
        self.assertEqual(r['left_unmatched'],1)
    def test_duplicate_ambiguous_but_geometric_bound(self):
        a=np.array([self.tri,self.tri])
        r,_=face_bijection(a,a,0)
        self.assertTrue(r['complete_correspondence'])
        self.assertEqual(r['left_ambiguous_candidates'],2)
    def test_augmenting_path_not_greedy(self):
        # Adjacency must support a bijection even when an early face could
        # match two neighbors and the later face has only one.
        a=np.array([self.tri+[0,0,1e-6],self.tri])
        b=np.array([self.tri,self.tri+[0,0,2e-6]])
        r,p=face_bijection(a,b,1.1e-6*FT_TO_MM)
        self.assertTrue(r['complete_correspondence'])
        self.assertEqual(p[1][0],0)
    def test_missing_triangle_refused_complete(self):
        a=np.array([self.tri]);b=np.array([self.tri,self.other])
        r,_=face_bijection(a,b,0)
        self.assertEqual(r['right_unmatched'],1)
        self.assertIsNone(r['continuous_surface_correspondence_upper_mm'])
    def test_nonfinite_bad_shape(self):
        self.assertRaises(ValueError,checked_triangles,[[[np.nan,0,0]]*3])
        self.assertRaises(ValueError,checked_triangles,[[[0,0,0]]*2])
    def test_bad_tolerance(self):
        a=np.array([self.tri])
        self.assertRaises(ValueError,face_bijection,a,a,-1)
        self.assertRaises(ValueError,face_bijection,a,a,float("nan"))
    def test_exact_dyadic_zero(self):
        self.assertTrue(exact_zero(np.array([[0.,0.,0.],[1.,3.,0.],[2.,6.,0.]])))
        self.assertFalse(exact_zero(np.array([[0.,0.,0.],[1.,3.,0.],[2.,6.+1e-14,0.]])))
    def test_edge_orientation_count(self):
        t=exact_position_topology(np.array([self.tri,self.other]))
        self.assertEqual(t['boundary_edges'],4)
        self.assertEqual(t['same_winding_two_use_edges'],0)
        self.assertFalse(t['closed_solid_certified'])
        t=exact_position_topology(np.array([self.tri,self.other[[0,2,1]]]))
        self.assertEqual(t['same_winding_two_use_edges'],1)
    def test_degenerate_duplicates(self):
        d=self.tri[[0,0,2]]
        t=exact_position_topology(np.array([self.tri,self.tri,d]))
        self.assertEqual(t['duplicate_position_facets'],1)
        self.assertEqual(t['exact_dyadic_zero_area_triangles'],1)
        self.assertEqual(t['identical_position_edge_occurrences'],1)
    def test_diagnostic_paths_no_raw_values(self):
        self.assertEqual(diagnostics_delta({"a":[1,2],"x":"private-a"},{"a":[1,3,4],"x":"private-b"}),
                         ["/a/#length","/a/1","/x"])

    def test_visual_score_omits_untrusted_box_volume(self):
        fake=SimpleNamespace(score=lambda a,b:{"candidate":{"volume_cuft":10},"reference":{"volume_cuft":20}})
        with patch.object(audit,"m11",fake,create=True):
            s=audit.visual_score(None,None)
        self.assertNotIn("volume_cuft",s["candidate"])
        self.assertNotIn("volume_cuft",s["reference"])
        self.assertFalse(s["solid_volume_certified"])


    def test_raw_step_exact_zero_duplicate_and_omission(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sample.ifc"
            path.write_bytes(b"#1=IFCCARTESIANPOINTLIST3D(((0.000000,0.000000,0.000000),(1.000000,0.000000,0.000000),(0.000000,1.000000,0.000000)));\n"
                             b"#2=IFCTRIANGULATEDFACESET(#1,$,$,((1,2,3),(2,1,3),(1,1,2)),$);\n")
            tris=audit.serialized_mesh_triangles(path,{2})[2]
            r=audit.serialized_omissions(tris,[1,2])
        self.assertEqual(r["all_direct_ifc_serialized_zero_area_triangles"],1)
        self.assertEqual(r["all_direct_ifc_duplicate_position_group_members"],2)
        self.assertEqual(r["unmeshed_ifc_duplicate_position_group_members"],1)
        self.assertEqual(r["unmeshed_ifc_serialized_exact_zero_triangles"],1)
        self.assertEqual(r["unmeshed_ifc_nonzero_not_duplicate_group_members"],0)
    def test_raw_step_target_requires_point_list_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bad.ifc"
            p.write_bytes(b"#1=IFCCARTESIANPOINTLIST3D(((0.000000,0.000000,0.000000)));\n"
                          b"#2=IFCTRIANGULATEDFACESET(#3,$,$,((1,1,1)),$);\n")
            self.assertRaises(ValueError,audit.serialized_mesh_triangles,p,{2})

class FakeEntity(SimpleNamespace):
    def is_a(self,x):
        return self.cls==x

class MarkerTests(unittest.TestCase):
    def setUp(self):
        self.m11=SimpleNamespace(ROOT_SOURCE_SHA={1:"a"*64},FACET_OWNER_SHA="b"*64)
        self.lab=SimpleNamespace(REVIEW="review",BOX={"box"})
    def element(self,props,with_quantity=False):
        pset=FakeEntity(cls="IfcPropertySet",Name="RvtElementRecordGeometry",
             HasProperties=[FakeEntity(cls="IfcPropertySingleValue",Name=k,
                 NominalValue=SimpleNamespace(wrappedValue=v)) for k,v in props.items()])
        definitions=[pset]
        if with_quantity:
            definitions.append(FakeEntity(cls="IfcElementQuantity",Name="Qto",Quantities=[1]))
        return SimpleNamespace(IsDefinedBy=[FakeEntity(cls="IfcRelDefinesByProperties",RelatingPropertyDefinition=d)
                                               for d in definitions])
    def call(self,e,**kw):
        with patch.object(audit,"m11",self.m11,create=True),patch.object(audit,"lab",self.lab,create=True),patch.object(audit,"ANALYTIC_OWNER",{1:(2,"d"*64)}):
            return audit.target_properties(e,1,**kw)
    def candidate(self):
        return dict(BodySource="review", GeometryReviewRequired=True, ProfileResolved=False,
                    GeometryReviewPolicy="M17 pinned mixed native sanitary surface review only; not proven closed; no new quantities",
                    GeometryReviewNativeSourceOwners="1:"+"a"*64+";1414247:"+"b"*64+";2:"+"d"*64,
                    GeometryReviewNativeCarrierCount=1)
    def test_exact_review_marker(self):
        self.assertTrue(self.call(self.element(self.candidate()),candidate=True)["exact_source_owner_hashes"])
    def test_wrong_or_duplicate_owner_refused(self):
        p=self.candidate();p["GeometryReviewNativeSourceOwners"]+=";1:"+"a"*64
        self.assertRaises(ValueError,self.call,self.element(p),candidate=True)
        p=self.candidate();p["GeometryReviewNativeSourceOwners"]=p["GeometryReviewNativeSourceOwners"].replace("b"*64,"c"*64)
        self.assertRaises(ValueError,self.call,self.element(p),candidate=True)
    def test_wrong_policy_refused(self):
        p=self.candidate();p["GeometryReviewPolicy"]="native solid"
        self.assertRaises(ValueError,self.call,self.element(p),candidate=True)
    def test_reference_quantity_refused(self):
        self.assertRaises(ValueError,self.call,self.element({},with_quantity=True),reference=True)
    def test_baseline_explicit_refusal_required(self):
        self.assertEqual(self.call(self.element({"BodySource":"box","SavedMeshRefusal":"partial: unsupported faceted topology"}))["body_source"],"box")
        self.assertRaises(ValueError,self.call,self.element({"BodySource":"box"}))

if __name__=="__main__":unittest.main()
