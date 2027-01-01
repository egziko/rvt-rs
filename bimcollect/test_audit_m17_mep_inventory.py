import json
import unittest

import ifcopenshell
import ifcopenshell.guid

from audit_m17_mep_inventory import (
    audit_model, representation_observation, descendants, RECORD_SET, OTHER_SET,
    ASSEMBLY_REFUSAL, report_maps,
)

BOX = "partition_element_record_bbox"
NATIVE = "saved_graphics_mesh"

def model():
    return ifcopenshell.file(schema="IFC4")

def occurrence(f, cls="IfcDuctFitting", tag="11"):
    return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), Tag=tag)

def pset(f, e, name, **props):
    values = [f.create_entity("IfcPropertySingleValue", Name=k,
        NominalValue=f.create_entity("IfcBoolean" if type(v) is bool else "IfcText", v))
        for k, v in props.items()]
    s = f.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(),
        Name=name, HasProperties=values)
    f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
        RelatingPropertyDefinition=s, RelatedObjects=[e])
    return s

def mesh(f):
    c = f.create_entity("IfcCartesianPointList3D", CoordList=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.)))
    return f.create_entity("IfcTriangulatedFaceSet", Coordinates=c, CoordIndex=((1,2,3),), Closed=False)

def box(f):
    return f.create_entity("IfcBoundingBox",
        Corner=f.create_entity("IfcCartesianPoint", Coordinates=(0.,0.,0.)), XDim=1.,YDim=2.,ZDim=3.)

def rectangular_extrusion(f):
    profile = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=1.,YDim=2.)
    direction = f.create_entity("IfcDirection", DirectionRatios=(0.,0.,1.))
    return f.create_entity("IfcExtrudedAreaSolid", SweptArea=profile, ExtrudedDirection=direction, Depth=3.)

def shaperep(f, items, identifier="Body"):
    return f.create_entity("IfcShapeRepresentation", RepresentationIdentifier=identifier,
        RepresentationType="Tessellation", Items=items)

def body(f,e,items,identifier="Body",extra=()):
    reps = [shaperep(f,items,identifier),*extra]
    e.Representation = f.create_entity("IfcProductDefinitionShape", Representations=reps)
    return reps[0]

def mapped(f, shape):
    o = f.create_entity("IfcCartesianPoint", Coordinates=(0.,0.,0.))
    origin = f.create_entity("IfcAxis2Placement3D", Location=o)
    target = f.create_entity("IfcCartesianTransformationOperator3D", LocalOrigin=o)
    source = f.create_entity("IfcRepresentationMap", MappingOrigin=origin, MappedRepresentation=shape)
    return f.create_entity("IfcMappedItem", MappingSource=source, MappingTarget=target)

def aggregate(f, whole, parts):
    return f.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(),
        RelatingObject=whole, RelatedObjects=parts)

class InventoryTests(unittest.TestCase):
    def test_current_takeoff_schema_backward_compatible(self):
        row={"ifc_global_id":"test-guid"}
        self.assertEqual(report_maps({"schema_version":3,"elements":[row]},None),
                         report_maps({"schema_version":4,"elements":[row]},None))
        for invalid in (True,4.0,5,None):
            with self.assertRaises(ValueError):
                report_maps({"schema_version":invalid,"elements":[row]},None)

    def test_bounded_record_box_and_true_source_body(self):
        f=model()
        a,b=occurrence(f),occurrence(f,tag="12")
        pset(f,a,RECORD_SET,BodySource=BOX,ProfileResolved=False,
             SavedMeshRefusal="partial: unsupported surface HermiteSurf")
        pset(f,b,RECORD_SET,BodySource=NATIVE,ProfileResolved=True)
        body(f,a,[rectangular_extrusion(f)])
        body(f,b,[mesh(f)])
        r=audit_model(f)
        self.assertEqual(r["actual_box_fallback_candidates"],1)
        self.assertEqual(r["source_declared_shape_occurrences"],1)
        self.assertEqual(r["selected_occurrences"],2)
        self.assertFalse(r["source_shape_accuracy_proven"])
        self.assertNotIn("local_only_candidate_and_control_samples",r)

    def test_rectangle_not_a_fallback_without_source(self):
        f=model();e=occurrence(f)
        body(f,e,[rectangular_extrusion(f)])
        r=audit_model(f)
        self.assertEqual(r["actual_box_fallback_candidates"],0)
        self.assertEqual(r["classifications"]["unclassified_body_source"],1)

    def test_box_label_with_resolved_profile_is_separate(self):
        f=model();e=occurrence(f)
        body(f,e,[rectangular_extrusion(f)])
        pset(f,e,RECORD_SET,BodySource=BOX,ProfileResolved=True)
        r=audit_model(f)
        self.assertEqual(r["actual_box_fallback_candidates"],0)
        self.assertEqual(r["classifications"]["box_partial_profile"],1)

    def test_box_label_with_missing_profile_unverified(self):
        f=model();e=occurrence(f)
        body(f,e,[rectangular_extrusion(f)])
        pset(f,e,RECORD_SET,BodySource=BOX)
        self.assertEqual(audit_model(f)["classifications"]["box_profile_unverified"],1)

    def test_explicit_body_box_and_separate_box_representation(self):
        f=model();a,b=occurrence(f),occurrence(f,tag="12")
        body(f,a,[box(f)])
        body(f,b,[mesh(f)],extra=[shaperep(f,[box(f)],"Box")])
        pset(f,b,RECORD_SET,BodySource=NATIVE)
        r=audit_model(f)
        self.assertEqual(r["classifications"]["explicit_ifc_box_body"],1)
        self.assertEqual(r["classifications"]["source_declared_shape"],1)
        self.assertEqual(r["body_leaf_type_occurrences"]["IfcBoundingBox"],1)

    def test_map_resolution_and_shared_item_count_per_occurrence(self):
        f=model();a,b=occurrence(f),occurrence(f,tag="12")
        shape=shaperep(f,[mesh(f)])
        item=mapped(f,shape)
        for e in (a,b):
            body(f,e,[item])
            pset(f,e,RECORD_SET,BodySource=NATIVE)
        r=audit_model(f)
        self.assertEqual(r["source_declared_shape_occurrences"],2)
        self.assertEqual(r["body_leaf_type_occurrences"]["IfcTriangulatedFaceSet"],2)
        self.assertEqual(r["representation_routes"]["mapped_item_occurrences"],2)

    def test_map_cycle_and_budgets_not_valid_shapes(self):
        f=model();e=occurrence(f)
        rep=shaperep(f,[mesh(f)])
        item=mapped(f,rep)
        rep.Items=[item]
        body(f,e,[item])
        r=representation_observation(e)
        self.assertEqual(r["errors"]["mapping_cycle"],1)
        self.assertEqual(audit_model(f)["classifications"]["invalid_or_empty_body"],1)
        f=model();e=occurrence(f)
        body(f,e,[mesh(f),mesh(f)])
        self.assertIn("body_item_budget",representation_observation(e,max_items=1)["errors"])

    def test_part_drawn_container_not_independent_box_candidate(self):
        f=model();whole=occurrence(f,"IfcElementAssembly");part=occurrence(f,tag="12")
        pset(f,whole,RECORD_SET,BodySource=BOX,ProfileResolved=False,SavedMeshRefusal=ASSEMBLY_REFUSAL)
        body(f,whole,[rectangular_extrusion(f)])
        pset(f,part,RECORD_SET,BodySource=NATIVE)
        body(f,part,[mesh(f)])
        aggregate(f,whole,[part])
        r=audit_model(f)
        self.assertEqual(r["selected_occurrences"],2)
        self.assertEqual(r["classifications"]["assembly_parts_drawn"],1)
        self.assertEqual(r["actual_box_fallback_candidates"],0)
        self.assertEqual(r["other_observations"]["assembly_claims_with_own_body"],1)

    def test_assembly_claim_without_represented_descendants_withheld(self):
        f=model();whole=occurrence(f);part=occurrence(f,tag="12")
        pset(f,whole,RECORD_SET,BodySource=BOX,ProfileResolved=False,SavedMeshRefusal=ASSEMBLY_REFUSAL)
        body(f,whole,[rectangular_extrusion(f)])
        aggregate(f,whole,[part])
        r=audit_model(f)
        self.assertEqual(r["classifications"]["box_assembly_unverified"],1)
        self.assertEqual(r["classifications"]["missing_body"],1)

    def test_native_category_proxy_and_insulation_scope(self):
        f=model()
        a=occurrence(f,"IfcBuildingElementProxy")
        b=occurrence(f,"IfcCovering","12")
        c=occurrence(f,"IfcBuildingElementProxy","13")
        pset(f,a,OTHER_SET,Category="Mechanical Equipment")
        pset(f,b,RECORD_SET,RevitClass="DuctInsulation")
        pset(f,c,OTHER_SET,Category="Generic Models")
        r=audit_model(f)
        self.assertEqual(r["selected_occurrences"],2)
        self.assertEqual(r["by_scope_basis_nonexclusive"]["exact_native_category"]["missing_body"],1)
        self.assertEqual(r["by_scope_basis_nonexclusive"]["exact_native_class"]["missing_body"],1)

    def test_assembly_descendant_cycle_and_diamond(self):
        self.assertEqual(descendants(1,{1:{2,3},2:{4},3:{4}}),({2,3,4},None))
        self.assertEqual(descendants(1,{1:{2},2:{1}}),(set(),"aggregate_cycle"))

    def test_ambiguous_body_source_and_spoofed_pset(self):
        f=model();a,b=occurrence(f),occurrence(f,tag="12")
        for e in (a,b): body(f,e,[mesh(f)])
        pset(f,a,RECORD_SET,BodySource=BOX,ProfileResolved=False)
        pset(f,a,RECORD_SET,BodySource=NATIVE)
        pset(f,b,"OtherUserSet",BodySource=BOX,ProfileResolved=False)
        r=audit_model(f)
        self.assertEqual(r["actual_box_fallback_candidates"],0)
        self.assertEqual(r["warnings"]["ambiguous_body_source"],1)
        self.assertEqual(r["classifications"]["unclassified_body_source"],2)

    def test_takeoff_and_diagnostic_join_uses_exact_identity(self):
        f=model();e=occurrence(f)
        body(f,e,[rectangular_extrusion(f)])
        pset(f,e,RECORD_SET,BodySource=BOX,ProfileResolved=False)
        row={"ifc_global_id":e.GlobalId,"ifc_class":"IFCDUCTFITTING","element_id":"11",
             "geometry_source":BOX,"bounding_box_approximation":True}
        t={"schema_version":3,"elements":[row]}
        d={"export_decisions":{"entries":[{"element_id":11,"class":"IFCDUCTFITTING",
             "stage":"body_left_as_box","reason":"body_is_record_box"},
             {"element_id":11,"class":"IFCPIPEFITTING","stage":"body_left_as_box",
             "reason":"irrelevant_wrong_class"}],"dropped":1,"cap_per_reason":1}}
        r=audit_model(f,t,d,1)
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["other_observations"]["takeoff_rows_matched_guid"],1)
        self.assertEqual(r["other_observations"]["diagnostic_body_decision_rows"],1)
        self.assertEqual(r["local_only_candidate_and_control_samples"]["record_box_body"][0]["body_decision_reasons"],
                         ["body_is_record_box"])
        row["geometry_source"]=NATIVE
        r=audit_model(f,t,d)
        self.assertEqual(r["errors"]["takeoff_body_source_mismatch"],1)
        self.assertEqual(r["errors"]["takeoff_box_flag_mismatch"],1)

    def test_duplicate_tag_not_diagnostic_identity(self):
        f=model();a,b=occurrence(f),occurrence(f,"IfcPipeFitting")
        for e in (a,b):
            body(f,e,[mesh(f)])
            pset(f,e,RECORD_SET,BodySource=NATIVE)
        d={"export_decisions":{"entries":[{"element_id":11,"class":"IFCDUCTFITTING",
            "stage":"body_left_as_box","reason":"body_is_record_box"}]}}
        r=audit_model(f,diagnostics=d,sample_limit=1)
        self.assertEqual(r["warnings"]["missing_or_nonunique_tag"],2)
        self.assertNotIn("diagnostic_body_decision_rows",r["other_observations"])
        self.assertFalse(r["local_only_candidate_and_control_samples"]["source_declared_shape"][0]["instance_identity_usable"])

    def test_takeoff_absent_for_uncovered_class_is_not_fidelity_error(self):
        f=model();e=occurrence(f)
        body(f,e,[mesh(f)])
        pset(f,e,RECORD_SET,BodySource=NATIVE)
        r=audit_model(f,{"schema_version":3,"elements":[]})
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["other_observations"]["takeoff_row_absent_or_unmatched"],1)

    def test_review_only_body_is_not_positive_control(self):
        f=model();e=occurrence(f)
        body(f,e,[mesh(f)])
        pset(f,e,RECORD_SET,BodySource="research_review_native_faceted_surface")
        r=audit_model(f,sample_limit=1)
        self.assertEqual(r["classifications"]["review_only_shape"],1)
        self.assertEqual(r["source_declared_shape_occurrences"],0)
        self.assertNotIn("source_declared_shape",r["local_only_candidate_and_control_samples"])

    def test_model_local_type_id_grouping_counts_occurrences_not_names(self):
        f=model()
        for index,type_id in enumerate(("450","450","451"),1):
            e=occurrence(f,tag=str(index))
            body(f,e,[rectangular_extrusion(f)])
            pset(f,e,RECORD_SET,BodySource=BOX,ProfileResolved=False,
                 FamilyName="Same family",TypeName="Same type label")
            pset(f,e,OTHER_SET,**{"Type Id":type_id})
        r=audit_model(f,sample_limit=3)
        self.assertEqual(r["fallback_rows_with_exact_native_type_id"],3)
        self.assertEqual(r["fallback_model_local_native_type_id_groups"],2)
        self.assertEqual(r["fallback_unique_named_family_type_class_groups"],1)
        self.assertEqual(r["local_only_candidate_and_control_samples"]["record_box_body"][0]["native_type_id"],"450")

    def test_conflicting_type_labels_are_visible(self):
        f=model()
        for index,label in enumerate(("A","B"),1):
            e=occurrence(f,tag=str(index))
            body(f,e,[rectangular_extrusion(f)])
            pset(f,e,RECORD_SET,BodySource=BOX,ProfileResolved=False,
                 FamilyName="Same family",TypeName=label)
            pset(f,e,OTHER_SET,**{"Type Id":"450"})
        r=audit_model(f)
        self.assertEqual(r["fallback_model_local_native_type_id_groups"],1)
        self.assertEqual(r["warnings"]["fallback_type_id_multiple_class_or_label_groups"],1)

    def test_invalid_sidecars_refuse(self):
        f=model();occurrence(f)
        with self.assertRaises(ValueError):
            audit_model(f,{"schema_version":2,"elements":[]})
        with self.assertRaises(ValueError):
            audit_model(f,diagnostics={"exported":{}})

if __name__ == "__main__":
    unittest.main()
