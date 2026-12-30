"""Negative controls for the independent style/ownership semantic gate."""
import unittest
import json
import tempfile
from pathlib import Path
import ifcopenshell
from audit_m17_mixed_semantics import visual_inventory, compare_visual, inspect_candidate, refusal_diagnostics, positive_diagnostics, TARGETS, SOURCE_FRAME_OFFSETS, REVIEW


def mesh_model():
    f = ifcopenshell.file(schema="IFC4")
    pts = f.create_entity("IfcCartesianPointList3D", CoordList=((0.,0.,0.), (1.,0.,0.), (0.,1.,0.)))
    t = f.create_entity("IfcTriangulatedFaceSet", Coordinates=pts,
                        CoordIndex=tuple((1,2,3) for _ in range(976)))
    body=f.create_entity("IfcShapeRepresentation", RepresentationIdentifier="Body",
                         RepresentationType="Tessellation", Items=(t,))
    rep=f.create_entity("IfcProductDefinitionShape",Representations=(body,))
    e=f.create_entity("IfcSanitaryTerminal",GlobalId=ifcopenshell.guid.new(),Tag="17",Representation=rep)
    return f,e,t,body,rep


def attach_style(f, item=None):
    colour=f.create_entity("IfcColourRgb",Red=0.1,Green=0.2,Blue=0.3)
    rendering=f.create_entity("IfcSurfaceStyleShading",SurfaceColour=colour)
    style=f.create_entity("IfcSurfaceStyle",Name="material",Side="BOTH",Styles=(rendering,))
    styled=f.create_entity("IfcStyledItem",Item=item,Styles=(style,))
    return colour,style,styled


class SemanticControls(unittest.TestCase):
    def test_direct_unique_open_body(self):
        f,e,*_ = mesh_model()
        self.assertEqual(inspect_candidate(f,{17:e.GlobalId}),{17:976})

    def test_asserted_closed_refused(self):
        f,e,t,*_ = mesh_model();t.Closed=True
        with self.assertRaises(ValueError):inspect_candidate(f,{17:e.GlobalId})

    def test_shared_product_definition_refused(self):
        f,e,t,b,r = mesh_model()
        f.create_entity("IfcSanitaryTerminal",GlobalId=ifcopenshell.guid.new(),Tag="18",Representation=r)
        with self.assertRaises(ValueError):inspect_candidate(f,{17:e.GlobalId})

    def test_shared_item_refused(self):
        f,e,t,b,r = mesh_model()
        f.create_entity("IfcShapeRepresentation",RepresentationIdentifier="Body",Items=(t,))
        with self.assertRaises(ValueError):inspect_candidate(f,{17:e.GlobalId})

    def test_style_attachment_refused_even_with_same_coordinates(self):
        f,e,t,*_ = mesh_model();attach_style(f,t)
        with self.assertRaises(ValueError):inspect_candidate(f,{17:e.GlobalId})

    def test_wrong_scope_refused(self):
        f,e,*_ = mesh_model()
        with self.assertRaises(ValueError):inspect_candidate(f,{18:e.GlobalId})

    def test_material_inverse_style_detected_without_product_representation_change(self):
        f,e,*_ = mesh_model()
        c,s,i=attach_style(f)
        mat=f.create_entity("IfcMaterial",Name="material")
        rep=f.create_entity("IfcStyledRepresentation",RepresentationIdentifier="Style",Items=(i,))
        f.create_entity("IfcMaterialDefinitionRepresentation",Representations=(rep,),RepresentedMaterial=mat)
        a=visual_inventory(f)
        c.Red=0.9
        with self.assertRaises(ValueError):compare_visual(a,visual_inventory(f))

    def test_style_reattachment_detected(self):
        f,e,t,*_ = mesh_model();c,s,i=attach_style(f,t)
        a=visual_inventory(f)
        i.Item=None
        with self.assertRaises(ValueError):compare_visual(a,visual_inventory(f))

    def test_material_relationship_drift_refused(self):
        f,e,*_=mesh_model()
        mat=f.create_entity("IfcMaterial",Name="material")
        rel=f.create_entity("IfcRelAssociatesMaterial",GlobalId=ifcopenshell.guid.new(),RelatedObjects=(e,),RelatingMaterial=mat)
        mat2=f.create_entity("IfcMaterial",Name="different")
        a=visual_inventory(f)
        rel.RelatingMaterial=mat2
        with self.assertRaises(ValueError):compare_visual(a,visual_inventory(f))

    def test_equivalent_graph_independent_step_ids(self):
        f,e,*_=mesh_model();attach_style(f)
        g=ifcopenshell.file(schema="IFC4")
        g.create_entity("IfcCartesianPoint",(1.,2.,3.))
        attach_style(g)
        self.assertEqual(compare_visual(visual_inventory(f),visual_inventory(g))["IfcStyledItem"],1)


    def refusal_data(self):
        tags=sorted(TARGETS)
        x={"mode":"geometry","exported":{"total_entities":10,"saved_mesh_refusals":{"partial: unsupported faceted topology":2,"other":1}},"export_decisions":{"entries":[{"element_id":tag,"class":"IFCSANITARYTERMINAL","stage":"body_left_as_box","reason":"saved_mesh_not_used","detail":"partial: unsupported faceted topology"} for tag in tags],"dropped":0}}
        y=json.loads(json.dumps(x))
        del y["exported"]["saved_mesh_refusals"]["partial: unsupported faceted topology"]
        y["exported"]["saved_mesh_refusals"]["review faceted gate refused"]=2
        for row in y["export_decisions"]["entries"]:row["detail"]="review faceted gate refused"
        return x,y

    def refusal_check(self,x,y):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a.json",Path(tmp)/"b.json"
            a.write_text(json.dumps(x));b.write_text(json.dumps(y))
            return refusal_diagnostics(a,b)

    def test_refusal_exact_two_reasons(self):
        self.assertTrue(self.refusal_check(*self.refusal_data())["only_two_exact_refusal_diagnostic_reasons_changed"])

    def test_refusal_count_wrong(self):
        x,y=self.refusal_data();y["exported"]["saved_mesh_refusals"]["review faceted gate refused"]=3
        with self.assertRaises(ValueError):self.refusal_check(x,y)

    def test_refusal_unrelated_export_count(self):
        x,y=self.refusal_data();y["exported"]["total_entities"]=11
        with self.assertRaises(ValueError):self.refusal_check(x,y)

    def test_refusal_wrong_owner_or_reason(self):
        x,y=self.refusal_data();y["export_decisions"]["entries"][0]["element_id"]=999
        with self.assertRaises(ValueError):self.refusal_check(x,y)


    def positive_data(self):
        tags=sorted(TARGETS)
        sources={str(tag):{"value_sources":[{"reader":"selected_frame","rule":"selected","copies":1,"stream":"Partitions/425","offset":SOURCE_FRAME_OFFSETS[tag]}],"keep":"other"} for tag in tags}
        reasons={"body_is_record_box":(69,"partition_element_record_bbox"),"saved_mesh_not_used":(76,"partial: unsupported faceted topology")}
        entries=[{"stage":"body_left_as_box","reason":r,"element_id":t,"class":"IFCSANITARYTERMINAL","stream":"Partitions/425","offset":SOURCE_FRAME_OFFSETS[t],"detail":v[1]} for r,v in reasons.items() for t in tags]
        x={"decoded":{"element_provenance":{"elements":sources,"value_source_counts":{"selected_frame":{"elements":885,"differ_from_frame":0}}}},"exported":{"bounding_box_bodies":69,"body_sources":{"partition_element_record_bbox":349,"unrelated":1},"saved_mesh_refusals":{"partial: unsupported faceted topology":2,"other":1},"total_entities":3},"export_decisions":{"entries":entries,"reasons":{r:{"stage":"body_left_as_box","total":v[0],"recorded":v[0],"dropped":0} for r,v in reasons.items()}}}
        y=json.loads(json.dumps(x))
        for row in y["decoded"]["element_provenance"]["elements"].values():del row["value_sources"]
        y["decoded"]["element_provenance"]["value_source_counts"]["selected_frame"]["elements"]=883
        y["exported"]["bounding_box_bodies"]=67
        y["exported"]["body_sources"]["partition_element_record_bbox"]=347
        y["exported"]["body_sources"][REVIEW]=2
        del y["exported"]["saved_mesh_refusals"]["partial: unsupported faceted topology"]
        y["export_decisions"]["entries"]=[]
        for row in y["export_decisions"]["reasons"].values():
            row["total"]-=2;row["recorded"]-=2
        return x,y

    def positive_check(self,x,y):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a.json",Path(tmp)/"b.json"
            a.write_text(json.dumps(x));b.write_text(json.dumps(y))
            return positive_diagnostics(a,b)

    def test_positive_exact_review_delta(self):
        self.assertTrue(self.positive_check(*self.positive_data())["exact_two_target_diagnostic_delta_only"])

    def test_positive_unrelated_provenance_drift(self):
        x,y=self.positive_data();y["decoded"]["element_provenance"]["elements"][str(min(TARGETS))]["keep"]="changed"
        with self.assertRaises(ValueError):self.positive_check(x,y)

    def test_positive_decision_scope_drift(self):
        x,y=self.positive_data();x["export_decisions"]["entries"][0]["offset"]=1
        with self.assertRaises(ValueError):self.positive_check(x,y)

    def test_positive_unrelated_count_drift(self):
        x,y=self.positive_data();y["exported"]["total_entities"]=4
        with self.assertRaises(ValueError):self.positive_check(x,y)


if __name__=="__main__":
    unittest.main()
