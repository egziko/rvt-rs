import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import ifcopenshell
import ifcopenshell.guid

from rvt_ifc_quality import audit, audit_triangles, step_references, read_strict_json

GUID=ifcopenshell.guid.compress("aabbccdd11223344556677889900aabb")
POINTS=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
TETRA=((1,3,2),(1,2,4),(1,4,3),(2,3,4))

def make_model():
    f=ifcopenshell.file(schema="IFC4")
    us=[f.create_entity("IfcSIUnit",UnitType=kind,Name=name)
        for kind,name in (("LENGTHUNIT","METRE"),("AREAUNIT","SQUARE_METRE"),("VOLUMEUNIT","CUBIC_METRE"))]
    f.create_entity("IfcProject",GlobalId=ifcopenshell.guid.new(),Name="Test",UnitsInContext=f.create_entity("IfcUnitAssignment",Units=us))
    wall=f.create_entity("IfcWall",GlobalId=GUID,Tag="17")
    q=f.create_entity("IfcQuantityLength",Name="Height",LengthValue=2.5)
    group=f.create_entity("IfcElementQuantity",GlobalId=ifcopenshell.guid.new(),
                          Name="Qto_WallBaseQuantities",Quantities=[q])
    f.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[wall],RelatingPropertyDefinition=group)
    return f,wall,q,group

def takeoff():
    missing=["Length","Width","GrossSideArea","NetSideArea","GrossVolume","NetVolume","GrossFootprintArea"]
    return {"schema_version":3,"coverage_by_class":{"IFCWALL":{"elements":1,"expected_fields":8,
            "reported_fields":1,"missing_fields":7,"missing_fields_with_review_alternative":0}},
            "elements":[{"ifc_global_id":GUID,"ifc_global_id_source":"revit_or_revit_derived_guid","ifc_class":"IFCWALL",
            "element_id":"17","geometry_source":None,"bounding_box_approximation":False,
            "quantities":{"Height":{"value":2.5,"unit":"m","source":"exported_ifc_qto"}},
            "missing_fields":missing,"review_alternatives":[],"conflicting_fields":[],"diagnostics":{}}],
            "recovered_quantities":[{"ifc_global_id":GUID,"ifc_class":"IFCWALL","element_id":"17",
                "qto_set":"Qto_WallBaseQuantities","field":"Height","value":2.5,"unit":"m","method":"native_wall_height"}]}

def write_mesh(f, coords, faces, closed=None, pn=None):
    c=f.create_entity("IfcCartesianPointList3D",CoordList=coords)
    return f.create_entity("IfcTriangulatedFaceSet",Coordinates=c,Closed=closed,CoordIndex=faces,PnIndex=pn)

class AuditTests(unittest.TestCase):
    def audit_temp(self, model, report=None, diag=None, **kwargs):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); ifc=p/"test.ifc"; model.write(str(ifc))
            t=d=None
            if report is not None:
                t=p/"takeoff.json";t.write_text(json.dumps(report))
            if diag is not None:
                d=p/"diagnostics.json";d.write_text(json.dumps(diag))
            return audit(ifc,t,d,**kwargs)

    def test_valid_si_identity_and_sidecars(self):
        f,wall,q,group=make_model()
        r=self.audit_temp(f,takeoff(),{"schema_version":1,"exported":{"total_entities":99,"bounding_box_bodies":1}})
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["reference_ifc"],"not_supplied")
        self.assertEqual(r["takeoff"]["matched_report_quantity_fields"],1)
        self.assertEqual(r["diagnostics"]["total_entities"],99)
        self.assertGreater(r["step_reference_check"]["defined_step_ids"],0)
        self.assertNotEqual(r["step_reference_check"]["defined_step_ids"],99)

    def test_quantity_totals_do_not_accumulate_class_totals_twice(self):
        f,wall,q,group=make_model()
        wall2=f.create_entity("IfcWall",GlobalId=ifcopenshell.guid.new(),Tag="18")
        q2=f.create_entity("IfcQuantityLength",Name="Height",LengthValue=2.5)
        g2=f.create_entity("IfcElementQuantity",GlobalId=ifcopenshell.guid.new(),Name="Qto_WallBaseQuantities",Quantities=[q2])
        f.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[wall2],RelatingPropertyDefinition=g2)
        r=self.audit_temp(f)
        self.assertEqual(r["quantities"]["totals"]["resolved_dimensional_quantities"],2)
        self.assertEqual(r["quantities"]["by_class"]["IfcWall"]["resolved_dimensional_quantities"],2)

    def test_duplicate_global_id_and_quantity(self):
        f,wall,q,group=make_model()
        f.create_entity("IfcWall",GlobalId=GUID)
        group.Quantities=[q,f.create_entity("IfcQuantityLength",Name="Height",LengthValue=2.5)]
        r=self.audit_temp(f)
        self.assertEqual(r["status"],"fail")
        self.assertEqual(r["findings"]["error"]["duplicate_ifc_root_globalid"],1)
        # duplicate guid has ambiguous occurrence mapping, so test Qto
        # duplicate independently with otherwise unique identity.
        f,wall,q,group=make_model()
        group.Quantities=[q,f.create_entity("IfcQuantityLength",Name="Height",LengthValue=2.5)]
        self.assertEqual(self.audit_temp(f)["findings"]["error"]["duplicate_instance_quantity_key"],1)

    def test_zero_not_positive_and_negative_is_failure(self):
        f,wall,q,group=make_model()
        q.LengthValue=0.0
        r=self.audit_temp(f)
        self.assertEqual(r["status"],"pass_with_warnings")
        self.assertEqual(r["findings"]["warning"]["zero_quantity_not_positive"],1)
        q.LengthValue=-1.0
        self.assertEqual(self.audit_temp(f)["status"],"fail")

    def test_explicit_wrong_dimensional_unit(self):
        f,wall,q,group=make_model()
        q.Unit=f.create_entity("IfcSIUnit",UnitType="AREAUNIT",Name="SQUARE_METRE")
        self.assertEqual(self.audit_temp(f)["findings"]["error"]["unresolved_dimensional_unit"],1)

    def test_si_conversion_from_explicit_millimetres(self):
        f,wall,q,group=make_model()
        q.Unit=f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Prefix="MILLI",Name="METRE")
        q.LengthValue=2500.0
        self.assertEqual(self.audit_temp(f,takeoff())["status"],"pass")

    def test_wrong_sidecar_value_invented_qto_and_recovery(self):
        f,wall,q,group=make_model()
        t=takeoff()
        t["elements"][0]["quantities"]["Height"]["value"]=3.0
        t["recovered_quantities"][0]["value"]=3.0
        r=self.audit_temp(f,t)
        self.assertEqual(r["findings"]["error"]["takeoff_quantity_value_unit_provenance_mismatch"],1)
        self.assertEqual(r["findings"]["error"]["recovered_quantity_not_in_emitted_ifc"],1)
        self.assertEqual(r["status"],"fail")

    def test_review_quantities_cannot_override(self):
        f,wall,q,group=make_model()
        t=takeoff()
        t["recovered_quantities"][0]["method"]="candidate_review"
        e=copy.deepcopy(t["recovered_quantities"][0]);t["supplemental_review_quantities"]=[e]
        r=self.audit_temp(f,t)
        self.assertEqual(r["findings"]["error"]["review_only_method_in_recovery"],1)
        self.assertEqual(r["findings"]["error"]["supplemental_review_conflicts_with_standard_qto"],1)
        self.assertEqual(r["findings"]["error"]["duplicate_recovery_evidence_key"],1)

    def test_taken_as_approximation_not_failure(self):
        f,wall,q,group=make_model()
        t=takeoff();t["elements"][0]["bounding_box_approximation"]=True
        t["elements"][0]["geometry_source"]="partition_element_record_bbox"
        prop=f.create_entity("IfcPropertySingleValue",Name="BodySource",NominalValue=f.create_entity("IfcLabel","partition_element_record_bbox"))
        s=f.create_entity("IfcPropertySet",GlobalId=ifcopenshell.guid.new(),Name="RvtGeometry",HasProperties=[prop])
        f.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[wall],RelatingPropertyDefinition=s)
        r=self.audit_temp(f,t)
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["takeoff"]["report_bbox_approximation_rows"],1)

    def test_inconsistent_approximation_and_body_source(self):
        f,wall,q,group=make_model()
        t=takeoff();t["elements"][0]["bounding_box_approximation"]=True
        r=self.audit_temp(f,t)
        self.assertEqual(r["findings"]["error"]["takeoff_box_flag_source_mismatch"],1)

    def test_optional_schema_attribute_validation(self):
        f,wall,q,group=make_model()
        # Deliberately remove mandatory project GlobalId; both identity and
        # IfcOpenShell optional schema attribute checks must flag this.
        f.by_type("IfcProject")[0].GlobalId="invalid"
        r=self.audit_temp(f,validate_schema=True)
        self.assertEqual(r["schema_attribute_validation"]["status"],"checked")
        self.assertEqual(r["findings"]["error"]["invalid_ifc_globalid"],1)
        self.assertGreaterEqual(r["findings"]["error"]["ifcopenshell_schema_attribute_finding"],1)

    def test_valid_open_surface_and_inconsistent_closed_claim(self):
        f,wall,q,group=make_model()
        mesh=write_mesh(f,POINTS,((1,2,3),),False)
        r=self.audit_temp(f)
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["geometry"]["direct_index_topology"]["boundary_edges"],3)
        mesh.Closed=True
        r=self.audit_temp(f)
        self.assertEqual(r["status"],"pass_with_warnings")
        self.assertEqual(r["findings"]["warning"]["declared_closed_index_topology_unproven"],1)

    def test_invalid_triangle_index_error_and_budget_skip(self):
        f,wall,q,group=make_model()
        mesh=write_mesh(f,POINTS,((1,2,8),),False)
        r=self.audit_temp(f)
        self.assertEqual(r["findings"]["error"]["invalid_triangle_indices"],1)
        r=self.audit_temp(f,max_triangles=0,max_step_bytes=0)
        self.assertEqual(r["step_reference_check"]["status"],"not_scanned_byte_budget")
        self.assertEqual(r["findings"]["warning"]["triangle_budget_exhausted"],1)
        self.assertEqual(r["status"],"pass_with_warnings")

    def test_tetrahedron_orientation_and_point_indirection(self):
        r=audit_triangles(POINTS,TETRA)
        self.assertEqual(r["boundary_edges"],0)
        self.assertEqual(r["opposite_winding_failure_edges"],0)
        self.assertEqual(r["nonmanifold_edges"],0)
        r=audit_triangles(POINTS,TETRA, (4,3,2,1))
        self.assertEqual(r["boundary_edges"],0)
        self.assertEqual(r["opposite_winding_failure_edges"],0)
        r=audit_triangles(POINTS,TETRA+((1,3,2),))
        self.assertGreater(r["duplicate_triangle_occurrences"],0)
        self.assertGreater(r["nonmanifold_edges"],0)

    def test_degenerate_and_bad_indirection(self):
        r=audit_triangles(((0.,0.,0.),(1.,1.,1.),(2.,2.,2.)),((1,2,3),(1,1,3)))
        self.assertEqual(r["repeated_vertex_triangle"],1)
        self.assertEqual(r["exact_zero_area_triangle"],1)
        self.assertEqual(audit_triangles(POINTS,TETRA,(1,2,3,8))["invalid_point_indirection"],1)

    def test_step_reference_lexer_and_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"test.ifc"
            p.write_text("#1=ABC('#99 and ''quote''');/* #88 = fake */\n#2=DEF(#1,#7,\"#55\");\n#2=DEF(#1);")
            defs,bad,dup=step_references(p,9999)
            self.assertEqual(defs,{1,2}); self.assertEqual(bad,{7}); self.assertEqual(dup,{2})
            self.assertIsNone(step_references(p,1))

    def test_strict_json_catches_ambiguous_values(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"data.json"
            for value in ('{"a":1,"a":2}','{"x":NaN}'):
                p.write_text(value)
                with self.assertRaises(ValueError):read_strict_json(p)

    def test_entrypoint_exit_status_and_no_default_identifiers(self):
        with tempfile.TemporaryDirectory() as folder:
            f,wall,q,group=make_model()
            p=Path(folder)/"test.ifc";f.write(str(p))
            app=Path(__file__).with_name("rvt_ifc_quality.py")
            cmd=[sys.executable,str(app),str(p)]
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,0);self.assertNotIn(GUID,r.stdout)
            q.LengthValue=-1.;f.write(str(p))
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,2);self.assertNotIn(GUID,r.stdout)
            r=subprocess.run([sys.executable,str(app),str(p)+"-absent"],capture_output=True,text=True)
            self.assertEqual(r.returncode,1);self.assertEqual(json.loads(r.stdout)["status"],"input_error")

if __name__=="__main__":
    unittest.main()
