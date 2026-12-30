"""M18 exact semantic and diagnostic refusal controls."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import ifcopenshell

from audit_m18_hermite_semantics import (
    ARTIFACTS, BOX, POLICY, REFUSAL, REVIEW, extra_graph, inspect_body,
    positive_diagnostics, refusal_diagnostics, verify_source_labels, exact_controls, sha,
    refusal_only_step_changes, switch_refusal_delta,
)


class M18Controls(unittest.TestCase):
    @staticmethod
    def mesh():
        f=ifcopenshell.file(schema="IFC4")
        pts=f.create_entity("IfcCartesianPointList3D",CoordList=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.)))
        t=f.create_entity("IfcTriangulatedFaceSet",Coordinates=pts,
                          Closed=False,CoordIndex=tuple((1,2,3) for _ in range(13)))
        b=f.create_entity("IfcShapeRepresentation",RepresentationIdentifier="Body",
                          RepresentationType="Tessellation",Items=(t,))
        rep=f.create_entity("IfcProductDefinitionShape",Representations=(b,))
        e=f.create_entity("IfcSanitaryTerminal",GlobalId=ifcopenshell.guid.new(),Tag="17",Representation=rep)
        return f,e,t,b,rep

    def test_direct_open_review(self):
        f,e,*_=self.mesh()
        self.assertEqual(inspect_body(f,{17:e.GlobalId},False),{17:13})

    def test_closed_mesh_refused(self):
        f,e,t,*_=self.mesh()
        t.Closed=True
        with self.assertRaises(ValueError):
            inspect_body(f,{17:e.GlobalId},False)

    def test_invalid_index_refused(self):
        f,e,t,*_=self.mesh()
        t.CoordIndex=tuple((1,2,4) for _ in range(13))
        with self.assertRaises(ValueError):
            inspect_body(f,{17:e.GlobalId},False)

    def test_wrong_body_tag_refused(self):
        f,e,*_=self.mesh()
        with self.assertRaises(ValueError):
            inspect_body(f,{18:e.GlobalId},False)

    def test_shared_body_refused(self):
        f,e,t,b,rep=self.mesh()
        f.create_entity("IfcSanitaryTerminal",GlobalId=ifcopenshell.guid.new(),Tag="18",Representation=rep)
        with self.assertRaises(ValueError):
            inspect_body(f,{17:e.GlobalId},False)

    def test_shared_item_refused(self):
        f,e,t,*_=self.mesh()
        f.create_entity("IfcShapeRepresentation",RepresentationIdentifier="Body",Items=(t,))
        with self.assertRaises(ValueError):
            inspect_body(f,{17:e.GlobalId},False)

    def test_full_direct_attribute_change_detected(self):
        f,e,*_=self.mesh()
        door=f.create_entity("IfcDoor",GlobalId=ifcopenshell.guid.new(),OverallHeight=2.0)
        a=extra_graph(f,{e.GlobalId})
        door.OverallHeight=2.1
        self.assertNotEqual(a,extra_graph(f,{e.GlobalId}))

    def test_product_shape_metadata_change_detected(self):
        f,e,t,b,rep=self.mesh()
        a=extra_graph(f,{e.GlobalId})
        rep.Name="unknown"
        self.assertNotEqual(a,extra_graph(f,{e.GlobalId}))

    def test_target_body_items_permitted_not_context(self):
        f,e,t,b,rep=self.mesh()
        a=extra_graph(f,{e.GlobalId})
        t.Coordinates.CoordList=((0.,0.,0.),(2.,0.,0.),(0.,1.,0.))
        self.assertEqual(a,extra_graph(f,{e.GlobalId}))
        b.ContextOfItems=f.create_entity("IfcRepresentationContext",ContextIdentifier="Model")
        self.assertNotEqual(a,extra_graph(f,{e.GlobalId}))

    def test_duplicate_root_guid_refused(self):
        f,e,*_=self.mesh()
        f.create_entity("IfcDoor",GlobalId=e.GlobalId)
        with self.assertRaises(ValueError):
            extra_graph(f,{e.GlobalId})

    @staticmethod
    def labels():
        return {"BodySource":REVIEW,"GeometryReviewRequired":True,
                "GeometryReviewPolicy":POLICY,"ProfileResolved":False,
                "GeometryReviewNativeCarrierCount":0,
                "GeometryReviewNativeSourceOwners":f"17:{'a'*64};22:{'b'*64}"}

    def test_exact_native_witness(self):
        self.assertEqual(verify_source_labels(self.labels(),17,{"17":"a"*64,"22":"b"*64},0),(2,0))

    def test_wrong_native_owner_digest_refused(self):
        p=self.labels()
        p["GeometryReviewNativeSourceOwners"]=f"17:{'a'*64};22:{'c'*64}"
        with self.assertRaises(ValueError):
            verify_source_labels(p,17,{"17":"a"*64,"22":"b"*64},0)

    def test_missing_root_digest_refused(self):
        p=self.labels()
        p["GeometryReviewNativeSourceOwners"]=f"18:{'a'*64};22:{'b'*64}"
        with self.assertRaises(ValueError):
            verify_source_labels(p,17)

    def test_quantity_promotion_policy_refused(self):
        p=self.labels()
        p["ProfileResolved"]=True
        with self.assertRaises(ValueError):
            verify_source_labels(p,17)

    @staticmethod
    def diagnostic_pair():
        selected={17,18}
        source={str(t):{"value_sources":[{"reader":"selected_frame","rule":"selected",
                                          "copies":1,"stream":"Partitions/425","offset":t+100}],
                        "other":"keep"} for t in (17,18,19)}
        names={"body_is_record_box":BOX,"saved_mesh_not_used":REFUSAL}
        rows=[{"stage":"body_left_as_box","reason":r,"element_id":t,"class":"IFCSANITARYTERMINAL",
               "stream":"Partitions/425","offset":t+100,"detail":d}
              for t in (17,18,19) for r,d in names.items()]
        a={"decoded":{"element_provenance":{"elements":source,
                                            "value_source_counts":{"selected_frame":{"elements":3,
                                                                                    "differ_from_frame":0}}}},
           "exported":{"bounding_box_bodies":3,"body_sources":{BOX:3,"other":10},
                       "saved_mesh_refusals":{REFUSAL:3},"some_total":13},
           "export_decisions":{"entries":rows,"reasons":{k:{"stage":"body_left_as_box","total":3,
                                                            "recorded":3,"dropped":0} for k in names}}}
        b=copy.deepcopy(a)
        p=b["decoded"]["element_provenance"]
        for t in selected:
            del p["elements"][str(t)]["value_sources"]
        p["value_source_counts"]["selected_frame"]["elements"]=1
        b["exported"]["bounding_box_bodies"]=1
        b["exported"]["body_sources"]={BOX:1,"other":10,REVIEW:2}
        b["exported"]["saved_mesh_refusals"]={REFUSAL:1}
        b["export_decisions"]["entries"]=[copy.deepcopy(r) for r in rows if r["element_id"] not in selected]
        for r in b["export_decisions"]["reasons"].values():
            r["total"]=1
            r["recorded"]=1
        return a,b,selected

    def test_exact_reconstructed_diagnostics(self):
        a,b,ids=self.diagnostic_pair()
        self.assertEqual(positive_diagnostics(a,b,ids)["box_bodies_after"],1)

    def test_unrelated_decision_change_refused(self):
        a,b,ids=self.diagnostic_pair()
        b["export_decisions"]["entries"][0]["detail"]="unrelated drift"
        with self.assertRaises(ValueError):
            positive_diagnostics(a,b,ids)

    def test_target_decision_source_conflict_refused(self):
        a,b,ids=self.diagnostic_pair()
        a["export_decisions"]["entries"][0]["offset"]=999
        with self.assertRaises(ValueError):
            positive_diagnostics(a,b,ids)

    def test_unrelated_source_modified_refused(self):
        a,b,ids=self.diagnostic_pair()
        b["decoded"]["element_provenance"]["elements"]["19"]["other"]="modified"
        with self.assertRaises(ValueError):
            positive_diagnostics(a,b,ids)

    def test_refusal_counter_drift_refused(self):
        a,b,ids=self.diagnostic_pair()
        b["exported"]["saved_mesh_refusals"]={REFUSAL:0}
        with self.assertRaises(ValueError):
            positive_diagnostics(a,b,ids)

    def test_refusal_diagnostics_exact(self):
        a,_,ids=self.diagnostic_pair()
        b=copy.deepcopy(a)
        reason="review hermite gate refused"
        b["exported"]["saved_mesh_refusals"]={REFUSAL:1,reason:2}
        for row in b["export_decisions"]["entries"]:
            if row["element_id"] in ids and row["reason"]=="saved_mesh_not_used":
                row["detail"]=reason
        self.assertTrue(refusal_diagnostics(a,b,ids,reason)["only_exact_selected_refusal_diagnostic_details_changed"])
        b["exported"]["bounding_box_bodies"]=1
        with self.assertRaises(ValueError):
            refusal_diagnostics(a,b,ids,reason)

    def test_step_only_refusal_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"old",Path(tmp)/"new"
            a.write_bytes(b"#1=IFCPROPERTYSINGLEVALUE('SavedMeshRefusal',$,IFCTEXT('old'),$);\n#2=IFCTEST(1);\n")
            b.write_bytes(b"#1=IFCPROPERTYSINGLEVALUE('SavedMeshRefusal',$,IFCTEXT('new'),$);\n#2=IFCTEST(1);\n")
            self.assertEqual(refusal_only_step_changes(a,b),1)
            b.write_bytes(b"#1=IFCPROPERTYSINGLEVALUE('SavedMeshRefusal',$,IFCTEXT('new'),$);\n#2=IFCTEST(2);\n")
            self.assertIsNone(refusal_only_step_changes(a,b))

    def test_step_refusal_reindex_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"old",Path(tmp)/"new"
            a.write_bytes(b"#1=IFCPROPERTYSINGLEVALUE('SavedMeshRefusal',$,IFCTEXT('old'),$);\n")
            b.write_bytes(b"#2=IFCPROPERTYSINGLEVALUE('SavedMeshRefusal',$,IFCTEXT('new'),$);\n")
            self.assertIsNone(refusal_only_step_changes(a,b))

    def test_switch_diagnostics_from_ifc_labels(self):
        a,_,ids=self.diagnostic_pair()
        b=copy.deepcopy(a)
        reason="native trim refused"
        b["exported"]["saved_mesh_refusals"]={REFUSAL:1,reason:2}
        for row in b["export_decisions"]["entries"]:
            if row["element_id"] in ids and row["reason"]=="saved_mesh_not_used":
                row["detail"]=reason
        transitions={t:(REFUSAL,reason) for t in ids}
        self.assertEqual(switch_refusal_delta(a,b,transitions),2)
        b["export_decisions"]["entries"][-1]["offset"]=999
        with self.assertRaises(ValueError):
            switch_refusal_delta(a,b,transitions)

    def test_artifact_pin_change_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for n in ARTIFACTS:
                (d/n).write_text(n)
            pins={n:sha(d/n) for n in ARTIFACTS}
            self.assertEqual(exact_controls(pins,d),pins)
            (d/"takeoff.json").write_text("changed")
            with self.assertRaises(ValueError):
                exact_controls(pins,d)

if __name__=="__main__":
    unittest.main()
