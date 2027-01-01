"""Synthetic gate contracts, including actual IFC parser and both sidecars."""
from __future__ import annotations
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from acceptance_gate import ARTIFACTS, check_coverage, check_diagnostics, check_profile_scope, evaluate, read_policy, sha256, terrain_review_ifc_forbidden, planar_terrain_review_ifc_forbidden
from test_rvt_ifc_quality import make_model, takeoff, write_mesh, POINTS, TETRA, GUID
from test_verify_colors import fixture as color_fixture

HERE = Path(__file__).resolve().parent
BINARY = "a" * 64


def diagnostics():
    return {"schema_version": 1, "mode": "default", "input": {"revit_version": 2025},
            "exported": {"building_elements": 1, "building_elements_with_geometry": 1,
                         "building_elements_carried_by_parts": 0, "bounding_box_bodies": 0,
                         "bounding_box_spaces": 0, "body_sources": {"saved_graphics_mesh": 1}},
            "warnings": [], "unsupported_features": [],
            "confidence": {"unexported_element_records": 0, "level":"geometry",
                           "has_typed_elements":True,"has_geometry":True,"has_diagnostic_proxies":False},
            "formats_latest_integrity":{"integrity_status":"ok","schema_scan_truncated":False},
            "export_decisions": {"dropped": 0, "reasons": {}}}


class GateTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.input = self.root / "input.rvt"
        self.input.write_bytes(b"synthetic input, not a Revit file")
        self.paths = {name: self.root / ("model.ifc" if name == "ifc" else name + ".json")
                      for name in ARTIFACTS}
        f, wall, _, _ = make_model()
        # The positive fixture must really contain the body claimed below.
        import ifcopenshell.guid
        axis = f.create_entity("IfcAxis2Placement3D", Location=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0)))
        context = f.create_entity("IfcGeometricRepresentationContext", ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=axis)
        f.by_type("IfcProject")[0].RepresentationContexts = [context]
        mesh = write_mesh(f, POINTS, TETRA, closed=True)
        rep = f.create_entity("IfcShapeRepresentation", ContextOfItems=context, RepresentationIdentifier="Body", RepresentationType="Tessellation", Items=[mesh])
        wall.Representation = f.create_entity("IfcProductDefinitionShape", Representations=[rep])
        prop = f.create_entity("IfcPropertySingleValue", Name="BodySource", NominalValue=f.create_entity("IfcLabel", "saved_graphics_mesh"))
        pset = f.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name="RvtBodyEvidence", HasProperties=[prop])
        f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[wall], RelatingPropertyDefinition=pset)
        f.write(str(self.paths["ifc"]))
        self.write("diagnostics", diagnostics())
        t = takeoff()
        t["elements"][0]["geometry_source"] = "saved_graphics_mesh"
        self.write("takeoff", t)
        c = color_fixture()
        c["elements"][0].update(ifc_global_id=GUID, element_id="17", ifc_class="IFCWALL")
        self.write("colors", c)
        self.policy_path = self.root / "policy.json"
        self.p = json.loads((HERE / "policy.shadow.example.json").read_text())
        self.p["converter_sha256"] = BINARY
        # Explicitly lower coverage only for this deliberately incomplete
        # synthetic positive fixture; not a real release qualification.
        self.p["minimum_qto_coverage"] = 0.125
        self.p["minimum_qto_by_class"] = {"IFCWALL": 0.125}
        self.save_policy()

    def write(self, key, data):
        self.paths[key].write_text(json.dumps(data))

    def save_policy(self):
        self.policy_path.write_text(json.dumps(self.p))

    def qualify(self):
        self.p["qualified_sources"][sha256(self.input)] = {
            "revit_version": 2025, "reference_evidence_sha256": "b" * 64,
            "artifacts": {k: sha256(v) for k, v in self.paths.items()}}
        self.save_policy()

    def gate(self, binary=BINARY):
        return evaluate(self.policy_path, self.input, binary, self.paths)

    def cli(self, report):
        args = [sys.executable, str(HERE / "acceptance_gate.py"),
                "--input", str(self.input), "--policy", str(self.policy_path),
                "--report", str(report), "--converter-sha256", BINARY]
        for key, path in self.paths.items():
            args += ["--" + key, str(path)]
        return subprocess.run(args, capture_output=True, text=True)

    def test_synthetic_current_space_floor_profile_full_gate_and_legacy_refusal(self):
        # Exact-file synthetic positive only; this never qualifies a real RVT.
        import ifcopenshell
        import ifcopenshell.guid
        f=ifcopenshell.open(str(self.paths["ifc"]))
        context=f.by_type("IfcGeometricRepresentationContext")[0]
        guid=ifcopenshell.guid.new()
        space=f.create_entity("IfcSpace", GlobalId=guid, CompositionType="ELEMENT")
        mesh=write_mesh(f, POINTS, TETRA, closed=True)
        rep=f.create_entity("IfcShapeRepresentation", ContextOfItems=context,
                            RepresentationIdentifier="Body", RepresentationType="Tessellation", Items=[mesh])
        space.Representation=f.create_entity("IfcProductDefinitionShape", Representations=[rep])
        prop=f.create_entity("IfcPropertySingleValue", Name="BodySource",
                             NominalValue=f.create_entity("IfcLabel","saved_graphics_mesh"))
        pset=f.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(),
                             Name="RvtBodyEvidence", HasProperties=[prop])
        f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                        RelatedObjects=[space], RelatingPropertyDefinition=pset)
        fields={"Height":("IfcQuantityLength","LengthValue",3.,"m"),
                "GrossFloorArea":("IfcQuantityArea","AreaValue",10.,"m2"),
                "NetFloorArea":("IfcQuantityArea","AreaValue",9.,"m2"),
                "GrossVolume":("IfcQuantityVolume","VolumeValue",30.,"m3"),
                "NetVolume":("IfcQuantityVolume","VolumeValue",27.,"m3")}
        qset=f.create_entity("IfcElementQuantity", GlobalId=ifcopenshell.guid.new(),
                            Name="Qto_SpaceBaseQuantities",
                            Quantities=[f.create_entity(kind,Name=name,**{attr:value})
                                        for name,(kind,attr,value,unit) in fields.items()])
        f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                        RelatedObjects=[space], RelatingPropertyDefinition=qset)
        f.write(str(self.paths["ifc"]))
        d=diagnostics()
        d["exported"]["building_elements"]=2
        d["exported"]["building_elements_with_geometry"]=2
        d["exported"]["body_sources"]["saved_graphics_mesh"]=2
        self.write("diagnostics",d)
        t=json.loads(self.paths["takeoff"].read_text())
        t["schema_version"]=4
        t["coverage_by_class"]["IFCSPACE"]={"elements":1,"expected_fields":5,"reported_fields":5,
                                            "missing_fields":0,"missing_fields_with_review_alternative":0}
        t["elements"].append({"ifc_global_id":guid,"ifc_global_id_source":"revit_or_revit_derived_guid",
                     "ifc_class":"IFCSPACE","element_id":"18","geometry_source":"saved_graphics_mesh",
                     "bounding_box_approximation":False,"missing_fields":[],"review_alternatives":[],
                     "conflicting_fields":[],"diagnostics":{},
                     "quantities":{name:{"value":value,"unit":unit,"source":"exported_ifc_qto"}
                                   for name,(_,_,value,unit) in fields.items()}})
        self.write("takeoff",t)
        c=json.loads(self.paths["colors"].read_text())
        row=copy.deepcopy(c["elements"][0])
        row.update(entity_index=4, element_id="18",ifc_global_id=guid,ifc_class="IFCSPACE")
        c["elements"].append(row)
        for k in ("elements","elements_with_color","elements_with_native_match",
                  "elements_with_saved_mesh_parts","saved_mesh_parts","saved_mesh_parts_with_color"):
            c["coverage"][k]+=1
        self.write("colors",c)
        self.p["minimum_qto_by_class"]["IFCSPACE"]=1.
        self.qualify()
        result=self.gate()
        self.assertTrue(result["admitted"],result)
        self.assertEqual(result["quantity_coverage"]["by_class"]["IFCSPACE"]["positive"],5)
        # Change the exact report to legacy V3, retaining the same actual IFC.
        legacy=copy.deepcopy(t)
        legacy["schema_version"]=3
        legacy["elements"][-1]["missing_fields"]=["GrossArea","NetArea"]
        legacy["coverage_by_class"]["IFCSPACE"].update(reported_fields=3,missing_fields=2)
        self.write("takeoff",legacy)
        self.p["minimum_qto_by_class"]["IFCSPACE"]=0.
        self.qualify()
        result=self.gate()
        self.assertFalse(result["admitted"],result)
        self.assertIn("legacy_space_quantity_profile_unqualified",result["reasons"])
        # Even an exact synthetic policy update cannot authorize mismatched data.
        t["elements"][-1]["quantities"]["GrossFloorArea"]["value"]=999.
        self.write("takeoff",t)
        self.qualify()
        result=self.gate()
        self.assertFalse(result["admitted"])
        self.assertIn("ifc_self_consistency_failed",result["reasons"])

    def test_synthetic_qualified_positive_real_ifc(self):
        self.qualify()
        r = self.gate()
        self.assertTrue(r["admitted"], r)
        self.assertEqual(r["status"], "admitted")
        self.assertEqual(r["bindings"]["input_sha256"], sha256(self.input))
        self.assertEqual(r["bindings"]["artifact_sha256"], {k:sha256(v) for k,v in self.paths.items()})
        self.assertEqual(r["quantity_coverage"]["positive"], 1)
        self.assertEqual(r["quantity_coverage"]["physical_scope"]["unprofiled_nonopening_occurrences"], 0)

    def test_terrain_review_sidecar_markers_never_admitted(self):
        original = {k: json.loads(self.paths[k].read_text()) for k in
                    ("diagnostics", "takeoff", "colors")}
        for key, prior in original.items():
            for marker in (None, False, 0, [], {}, {"review_only": False}):
                with self.subTest(key=key, marker=marker):
                    altered = copy.deepcopy(prior)
                    altered["terrain_review"] = marker
                    self.write(key, altered)
                    self.qualify()
                    r = self.gate()
                    self.assertFalse(r["admitted"], r)
                    self.assertEqual(r["reasons"], ["native_terrain_review_forbidden"], r)
            self.write(key, prior)
        altered = copy.deepcopy(original["diagnostics"])
        altered["export_decisions"]["reasons"]["native_site_surface_exported_review_only"] = {
            "stage": "body_review_only", "total": 4, "recorded": 4, "dropped": 0}
        self.write("diagnostics", altered)
        self.qualify()
        r = self.gate()
        self.assertFalse(r["admitted"], r)
        self.assertEqual(r["reasons"], ["native_terrain_review_forbidden"], r)

    def test_terrain_review_ifc_guard_independent_of_sidecars(self):
        import ifcopenshell
        import ifcopenshell.guid
        from unittest.mock import patch
        import acceptance_gate
        f = ifcopenshell.open(str(self.paths["ifc"]))
        site = f.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), Name="ordinary site",
                               CompositionType="ELEMENT")
        f.write(str(self.paths["ifc"]))
        self.qualify()
        bound_source = sha256(self.input)
        with patch.object(acceptance_gate, "_TERRAIN_REVIEW_SOURCE_SHA256",
                          frozenset((bound_source,))):
            self.assertFalse(terrain_review_ifc_forbidden(f, bound_source))
            # No sidecar marker/decision. Actual site representation is
            # independently sufficient, including exact qualified hashes.
            context = f.by_type("IfcGeometricRepresentationContext")[0]
            mesh = write_mesh(f, POINTS, TETRA, closed=False)
            rep = f.create_entity("IfcShapeRepresentation", ContextOfItems=context,
                                  RepresentationIdentifier="Body",
                                  RepresentationType="SurfaceModel", Items=[mesh])
            site.Representation = f.create_entity("IfcProductDefinitionShape", Representations=[rep])
            self.assertFalse(terrain_review_ifc_forbidden(f, "0" * 64))
            self.assertTrue(terrain_review_ifc_forbidden(f, bound_source))
            f.write(str(self.paths["ifc"]))
            self.qualify()
            r = self.gate()
            self.assertFalse(r["admitted"], r)
            self.assertIn("native_terrain_review_forbidden", r["reasons"], r)
            # 2026 also has genuine geographic products. Even without a
            # represented site the exact-source independent guard refuses.
            site.Representation = None
            f.create_entity("IfcGeographicElement", GlobalId=ifcopenshell.guid.new())
            self.assertTrue(terrain_review_ifc_forbidden(f, bound_source))
            self.assertFalse(terrain_review_ifc_forbidden(f, "0" * 64))

    def test_planar_terrain_review_sidecar_key_never_admitted(self):
        # Each sidecar independently refuses, without an IFC marker, even
        # when the operator qualification is re-bound to the altered bytes.
        for key in ("diagnostics", "takeoff", "colors"):
            prior = json.loads(self.paths[key].read_text())
            for marker in (None, False, 0, "", [], {},
                           {"review_only": False, "production_eligible": True},
                           {"review_only": True, "production_eligible": False}):
                with self.subTest(key=key, marker=marker):
                    altered = copy.deepcopy(prior)
                    altered["planar_terrain_review"] = marker
                    self.write(key, altered)
                    self.qualify()
                    r = self.gate()
                    self.assertEqual(r["status"], "fallback")
                    self.assertFalse(r["admitted"], r)
                    self.assertEqual(r["reasons"], ["planar_terrain_review_forbidden"], r)
                    self.assertEqual(r["bindings"]["artifact_sha256"],
                                     {k: sha256(v) for k, v in self.paths.items()})
            self.write(key, prior)
        self.qualify()
        self.assertTrue(self.gate()["admitted"])

    @staticmethod
    def add_planar_review_pset(f, properties, *, attached=True):
        import ifcopenshell.guid
        pset = f.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(),
                               Name="Pset_BIMCollectPlanarTerrainReview")
        if properties is not None:
            pset.HasProperties = [f.create_entity("IfcPropertySingleValue", Name=name,
                                                   NominalValue=f.create_entity(kind, value))
                                  for name, kind, value in properties]
        if attached:
            f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                            RelatedObjects=[f.by_type("IfcWall")[0]],
                            RelatingPropertyDefinition=pset)
        return pset

    def test_planar_terrain_review_ifc_only_guard_exact_qualification(self):
        import ifcopenshell
        f = ifcopenshell.open(str(self.paths["ifc"]))
        self.assertFalse(planar_terrain_review_ifc_forbidden(f))
        original_sidecars = {k: self.paths[k].read_bytes()
                             for k in ("diagnostics", "takeoff", "colors")}
        properties = [("ReviewOnly", "IfcBoolean", True),
                      ("ProductionEligible", "IfcBoolean", False)]
        self.add_planar_review_pset(f, properties)
        self.assertTrue(planar_terrain_review_ifc_forbidden(f))
        f.write(str(self.paths["ifc"]))
        # The fixture has neither the legacy terrain source pin nor an M41
        # withheld BodySource nor any sidecar markers. No warning allowance
        # can override this reserved IFC marker, and exact hashes bind it.
        self.assertFalse(terrain_review_ifc_forbidden(f, sha256(self.input)))
        for key, raw in original_sidecars.items():
            self.assertEqual(self.paths[key].read_bytes(), raw)
            self.assertNotIn("planar_terrain_review", json.loads(raw))
        self.p["allowed_audit_warning_counts"]["planar_terrain_review_forbidden"] = 100
        self.qualify()
        r = self.gate()
        self.assertFalse(r["admitted"], r)
        self.assertEqual(r["status"], "fallback")
        self.assertEqual(r["reasons"], ["planar_terrain_review_forbidden"], r)
        self.assertEqual(r["bindings"]["input_sha256"], sha256(self.input))
        self.assertEqual(r["bindings"]["artifact_sha256"],
                         {k: sha256(v) for k, v in self.paths.items()})
        report = self.root / "planar-review-refused.json"
        self.assertEqual(self.cli(report).returncode, 2)
        self.assertEqual(json.loads(report.read_text())["reasons"], r["reasons"])

    def test_planar_terrain_review_ifc_malformed_duplicate_detached_markers(self):
        import ifcopenshell
        original = self.paths["ifc"].read_text()
        valid = [("ReviewOnly", "IfcBoolean", True),
                 ("ProductionEligible", "IfcBoolean", False)]
        for label, properties, attached, duplicate in (
                ("empty", [], True, False),
                ("missing", None, True, False),
                ("contradictory", [("ReviewOnly", "IfcBoolean", False),
                                  ("ProductionEligible", "IfcBoolean", True)], True, False),
                ("malformed", [("ReviewOnly", "IfcLabel", "no")], True, False),
                ("duplicate_properties", valid + [valid[0]], True, False),
                ("duplicate_psets", valid, True, True),
                ("detached_pset", valid, False, False)):
            with self.subTest(label=label):
                f = ifcopenshell.file.from_string(original)
                self.add_planar_review_pset(f, properties, attached=attached)
                if duplicate:
                    self.add_planar_review_pset(f, valid)
                f.write(str(self.paths["ifc"]))
                self.qualify()
                self.assertTrue(planar_terrain_review_ifc_forbidden(
                    ifcopenshell.open(str(self.paths["ifc"]))))
                r = self.gate()
                self.assertFalse(r["admitted"], r)
                self.assertEqual(r["status"], "fallback")
                # Invalid IFC can also fail schema checks; the reserved-name
                # refusal must not rely on those separate failures.
                self.assertIn("planar_terrain_review_forbidden", r["reasons"], r)
                self.assertNotIn("artifact_not_qualified", r["reasons"], r)
                self.assertEqual(r["bindings"]["artifact_sha256"],
                                 {k: sha256(v) for k, v in self.paths.items()})

    def test_planar_terrain_review_reserved_pset_name_not_incidental_text(self):
        import ifcopenshell
        f = ifcopenshell.open(str(self.paths["ifc"]))
        text = "Pset_BIMCollectPlanarTerrainReview"
        f.by_type("IfcWall")[0].Description = text
        pset = next(p for p in f.by_type("IfcPropertySet") if p.Name == "RvtBodyEvidence")
        pset.HasProperties = list(pset.HasProperties) + [f.create_entity(
            "IfcPropertySingleValue", Name=text, NominalValue=f.create_entity("IfcLabel", text))]
        f.write(str(self.paths["ifc"]))
        # A real STEP comment and string are not an actual named Pset.
        raw = self.paths["ifc"].read_text().replace("DATA;", "DATA;\n/* " + text + " */", 1)
        self.paths["ifc"].write_text(raw)
        self.assertFalse(planar_terrain_review_ifc_forbidden(ifcopenshell.open(str(self.paths["ifc"]))))
        self.qualify()
        r = self.gate()
        self.assertTrue(r["admitted"], r)
        self.assertEqual(r["reasons"], [])

    def test_modern_slab_scope_refusal_never_admitted_with_exact_qualification(self):
        t = json.loads(self.paths["takeoff"].read_text())
        key = "modern_slab_quantity_scope_refusal"
        known = (
            "modern_slab_candidate_budget",
            "modern_slab_incomplete_or_bounded_native_owner_read",
            "modern_slab_incomplete_or_bounded_graphics_read",
        )
        for value in (*known, None, False, True, 0, 3.5, [], {}, "", "unrecognized", [known[0]]):
            with self.subTest(value=value):
                t[key] = value
                self.write("takeoff", t)
                self.qualify()  # exact hashes include the mutated takeoff
                reason = (key + ":" + value if type(value) is str and value in known
                          else "malformed_" + key)
                # Even allowlists cannot make this evidence refusal admissible.
                self.p["allowed_audit_warning_counts"][reason] = 100
                self.save_policy()
                r = self.gate()
                self.assertFalse(r["admitted"], r)
                self.assertEqual(r["status"], "fallback")
                self.assertEqual(r["reasons"], [reason], r)
                self.assertEqual(r["quantity_coverage"]["positive"], 1)
                self.assertEqual(r["bindings"]["artifact_sha256"],
                                 {k: sha256(v) for k, v in self.paths.items()})
        # CLI contract as invoked by the production worker: malformed marker.
        report = self.root / "scope-refused.json"
        self.assertEqual(self.cli(report).returncode, 2)
        self.assertEqual(json.loads(report.read_text())["reasons"], ["malformed_" + key])
        # The same otherwise-qualified model without the optional field passes.
        del t[key]
        self.write("takeoff", t)
        self.qualify()
        self.assertTrue(self.gate()["admitted"])

    def test_suppressed_provisional_quantities_never_admitted(self):
        t=json.loads(self.paths["takeoff"].read_text())
        # Presence of even a malformed suppression field is independently
        # disqualifying; exact hashes and a warning allowance do not help.
        for marker in ([{"ifc_global_id":GUID,"element_id":"17","ifc_class":"IFCSLAB",
                        "qto_set":"Qto_SlabBaseQuantities","field":"GrossArea",
                        "prior_value":224.0,"unit":"m2",
                        "method":"native_2024_uncut_floor_disproves_provisional_rectangle"}],
                       [], {}, None, True, "not a report"):
            with self.subTest(marker=marker):
                t["suppressed_quantities"]=marker
                self.write("takeoff",t)
                self.qualify()
                self.p["allowed_audit_warning_counts"]["suppressed_provisional_quantities_unqualified"]=100
                self.save_policy()
                r=self.gate()
                self.assertFalse(r["admitted"],r)
                self.assertEqual(r["reasons"],["suppressed_provisional_quantities_unqualified"],r)
        del t["suppressed_quantities"]
        self.write("takeoff",t)
        self.qualify()
        self.assertTrue(self.gate()["admitted"])

    def test_qualified_slab_with_correction_provenance_not_a_scope_refusal(self):
        import ifcopenshell
        import ifcopenshell.util.schema
        f = ifcopenshell.open(str(self.paths["ifc"]))
        ifcopenshell.util.schema.reassign_class(f, f.by_type("IfcWall")[0], "IfcSlab")
        group = f.by_type("IfcElementQuantity")[0]
        group.Name = "Qto_SlabBaseQuantities"
        group.Quantities = [f.create_entity("IfcQuantityArea", Name="GrossArea", AreaValue=2.5)]
        f.write(str(self.paths["ifc"]))
        t = json.loads(self.paths["takeoff"].read_text())
        row = t["elements"][0]
        row.update(ifc_class="IFCSLAB", quantities={"GrossArea": {"value": 2.5, "unit": "m2",
                   "source": "exported_ifc_qto"}}, missing_fields=["NetArea", "GrossVolume", "NetVolume"])
        cov = t["coverage_by_class"].pop("IFCWALL")
        cov.update(expected_fields=4, missing_fields=3)
        t["coverage_by_class"]["IFCSLAB"] = cov
        del t["recovered_quantities"]
        t["corrected_quantities"] = [{"ifc_global_id": GUID, "element_id": "17", "ifc_class": "IFCSLAB",
            "qto_set": "Qto_SlabBaseQuantities", "field": "GrossArea", "prior_value": 3.5,
            "value": 2.5, "unit": "m2", "method": "native_2027_uncut_floor_complete_profile_corrected_provisional_rectangle"}]
        self.write("takeoff", t)
        c = json.loads(self.paths["colors"].read_text())
        c["elements"][0]["ifc_class"] = "IFCSLAB"
        self.write("colors", c)
        d = diagnostics()
        d["input"]["revit_version"] = 2027
        self.write("diagnostics", d)
        self.p["minimum_qto_by_class"] = {"IFCSLAB": 0.25}
        self.qualify()
        self.p["qualified_sources"][sha256(self.input)]["revit_version"] = 2027
        self.save_policy()
        r = self.gate()
        self.assertTrue(r["admitted"], r)
        # Provenance is optional metadata, not independent source validation.
        # It must not bypass a simultaneous scope refusal either.
        t["modern_slab_quantity_scope_refusal"] = "modern_slab_candidate_budget"
        self.write("takeoff", t)
        self.qualify()
        self.p["qualified_sources"][sha256(self.input)]["revit_version"] = 2027
        self.save_policy()
        self.assertEqual(self.gate()["reasons"], ["modern_slab_quantity_scope_refusal:modern_slab_candidate_budget"])

    def test_native_terrain_diagnostic_refused_even_with_exact_qualification(self):
        for reason in ("native_site_surface_not_exported", "native_site_surface_scope_unproven",
                       "native_site_surface_census_unproven"):
            with self.subTest(reason=reason):
                d = diagnostics()
                d["skipped"] = [{"reason": reason, "count": 4, "classes": {"SiteSurface": 4}}]
                self.write("diagnostics", d)
                self.qualify()
                r = self.gate()
                self.assertFalse(r["admitted"], r)
                self.assertIn("native_terrain_coverage_unproven", r["reasons"])
                # A retained per-record decision independently forces refusal.
                d["skipped"] = []
                d["export_decisions"]["reasons"][reason] = {"stage": "element_skipped", "total": 4, "recorded": 4, "dropped": 0}
                self.write("diagnostics", d)
                self.qualify()
                self.assertIn("native_terrain_coverage_unproven", self.gate()["reasons"])

    def test_toposolid_body_withheld_unconditionally_refused(self):
        limits = dict(self.p["limits"], max_missing_geometry=4, max_diag_warnings=1)
        marker = "none_toposolid_record_box_withheld"
        d = diagnostics()
        d["exported"]["building_elements"] = 5
        d["exported"]["toposolid_bodies_withheld"] = 4
        d["exported"]["body_sources"][marker] = 4
        for remove in (None, "toposolid_bodies_withheld", "body_sources"):
            with self.subTest(remove=remove):
                test = copy.deepcopy(d)
                if remove == "body_sources":
                    del test["exported"]["body_sources"][marker]
                elif remove is not None:
                    del test["exported"][remove]
                _, counts, reasons = check_diagnostics(test, limits, [])
                self.assertEqual(counts["max_missing_geometry"], 4)
                self.assertEqual(reasons, ["native_terrain_coverage_unproven"])
        unchanged = diagnostics()
        unchanged["exported"]["toposolid_bodies_withheld"] = 0
        self.assertEqual(check_diagnostics(unchanged, limits, [])[2], [])
        malformed = copy.deepcopy(d)
        malformed["exported"]["toposolid_bodies_withheld"] = 5
        with self.assertRaisesRegex(ValueError, "diagnostic_toposolid_withheld_count"):
            check_diagnostics(malformed, limits, [])

        # Actual IFC marker independently refuses even when the diagnostic
        # marker/count are absent and exact source/artifact hashes qualify.
        import ifcopenshell
        f = ifcopenshell.open(str(self.paths["ifc"]))
        prop = next(p for p in f.by_type("IfcPropertySingleValue") if p.Name == "BodySource")
        prop.NominalValue = f.create_entity("IfcLabel", marker)
        f.write(str(self.paths["ifc"]))
        self.qualify()
        r = self.gate()
        self.assertFalse(r["admitted"], r)
        self.assertIn("native_terrain_coverage_unproven", r["reasons"])
        self.assertIn("ifc_diagnostic_body_source_disagreement", r["reasons"])

    def test_unprofiled_physical_element_refused_even_with_exact_qualification(self):
        import ifcopenshell
        import ifcopenshell.guid
        f = ifcopenshell.open(str(self.paths["ifc"]))
        wall = f.by_type("IfcWall")[0]
        context = f.by_type("IfcGeometricRepresentationContext")[0]
        guid = ifcopenshell.guid.new()
        footing = f.create_entity("IfcFooting", GlobalId=guid, Tag="18")
        mesh = write_mesh(f, POINTS, TETRA, closed=True)
        rep = f.create_entity("IfcShapeRepresentation", ContextOfItems=context,
                              RepresentationIdentifier="Body", RepresentationType="Tessellation",
                              Items=[mesh])
        footing.Representation = f.create_entity("IfcProductDefinitionShape", Representations=[rep])
        body_pset = next(p for p in f.by_type("IfcPropertySet") if p.Name == "RvtBodyEvidence")
        f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                        RelatedObjects=[footing], RelatingPropertyDefinition=body_pset)
        f.write(str(self.paths["ifc"]))
        d = diagnostics()
        d["exported"].update(building_elements=2, building_elements_with_geometry=2,
                             body_sources={"saved_graphics_mesh": 2})
        self.write("diagnostics", d)
        color = json.loads(self.paths["colors"].read_text())
        extra = copy.deepcopy(color["elements"][0])
        extra.update(entity_index=4, element_id="18", ifc_global_id=guid, ifc_class="IFCFOOTING")
        color["elements"].append(extra)
        for k in ("elements", "elements_with_color", "elements_with_native_match",
                  "elements_with_saved_mesh_parts", "saved_mesh_parts", "saved_mesh_parts_with_color"):
            color["coverage"][k] = 2
        self.write("colors", color)
        self.qualify()
        r = self.gate()
        self.assertFalse(r["admitted"], r)
        self.assertEqual(r["reasons"], ["unprofiled_ifc_element_class:IFCFOOTING"], r)
        scope = r["quantity_coverage"]["physical_scope"]
        self.assertEqual(scope["nonopening_ifc_element_occurrences"], 2)
        self.assertEqual(scope["profile_supported_nonopening_occurrences"], 1)
        self.assertEqual(scope["unprofiled_nonopening_occurrences"], 1)
        self.assertEqual(scope["profile_supported_nonopening_occurrence_fraction"], 0.5)
        self.assertEqual(scope["unprofiled_nonopening_occurrences_by_class"], {"IFCFOOTING": 1})
        self.assertEqual(r["quantity_coverage"]["expected"], 8)
        self.assertEqual(r["quantity_coverage"]["positive"], 1)

    def test_profile_scope_excludes_openings_ports_and_spaces(self):
        import ifcopenshell
        import ifcopenshell.guid
        f = ifcopenshell.file(schema="IFC4")
        for klass in ("IfcPipeSegment", "IfcDuctSegment", "IfcCableCarrierSegment",
                      "IfcCableCarrierSegment", "IfcOpeningElement", "IfcDistributionPort", "IfcSpace"):
            f.create_entity(klass, GlobalId=ifcopenshell.guid.new())
        scope, reasons = check_profile_scope(f)
        self.assertEqual(scope["nonopening_ifc_element_occurrences"], 4)
        self.assertEqual(scope["unprofiled_nonopening_occurrences_by_class"], {"IFCCABLECARRIERSEGMENT": 2})
        self.assertEqual(reasons, ["unprofiled_ifc_element_class:IFCCABLECARRIERSEGMENT"])

    def test_qualified_body_absent_or_diagnostic_count_conflict(self):
        import ifcopenshell
        f = ifcopenshell.open(str(self.paths["ifc"]))
        wall = f.by_type("IfcWall")[0]
        wall.Representation = None
        f.write(str(self.paths["ifc"]))
        self.qualify()
        r = self.gate()
        self.assertFalse(r["admitted"], r)
        self.assertIn("ifc_diagnostic_occurrence_geometry_disagreement", r["reasons"])
        self.assertIn("empty_ifc_body_geometry", r["reasons"])

    def test_qualified_takeoff_missing_body_source(self):
        self.write("takeoff", takeoff())  # valid quantities but hides IFC BodySource
        self.qualify()
        self.assertIn("ifc_takeoff_body_source_disagreement", self.gate()["reasons"])

    def test_uncut_openings_conservative_upper_bound(self):
        d = diagnostics()
        d["export_decisions"]["reasons"]["opening"] = {"stage":"opening_not_cut","total":1,"recorded":1,"dropped":0}
        d["exported"]["wall_cut_openings_left_out"] = {"another_opening":1}
        self.p["limits"]["max_uncut_openings"] = 1
        self.write("diagnostics", d)
        self.qualify()
        r = self.gate()
        self.assertEqual(r["diagnostic_counts"]["max_uncut_openings"], 2)
        self.assertIn("limit_uncut_openings", r["reasons"])

    def test_qualified_color_report_empty(self):
        color = json.loads(self.paths["colors"].read_text())
        color["elements"] = []
        for key in color["coverage"]:
            if key.startswith("elements") or key.startswith("saved_mesh_parts"):
                color["coverage"][key] = 0
        self.write("colors", color)
        self.qualify()
        r = self.gate()
        self.assertFalse(r["admitted"], r)
        self.assertIn("incomplete_color_occurrence_identity", r["reasons"])

    def test_qualified_body_source_conflict(self):
        d = diagnostics()
        d["exported"]["body_sources"] = {"invented_source": 1}
        self.write("diagnostics", d)
        self.qualify()
        self.assertIn("ifc_diagnostic_body_source_disagreement", self.gate()["reasons"])

    def test_unqualified_unknown_source_fallback(self):
        r = self.gate()
        self.assertFalse(r["admitted"])
        self.assertIn("source_not_qualified", r["reasons"])
        self.qualify()
        self.input.write_bytes(b"modified input")
        self.assertIn("source_not_qualified", self.gate()["reasons"])

    def test_converter_pin(self):
        self.qualify()
        self.assertIn("converter_not_qualified", self.gate("c"*64)["reasons"])

    def test_artifact_pin_even_consistent(self):
        self.qualify()
        self.paths["colors"].write_text(self.paths["colors"].read_text()+"\n")
        self.assertIn("artifact_not_qualified", self.gate()["reasons"])

    def test_wrong_release(self):
        self.qualify()
        self.p["qualified_sources"][sha256(self.input)]["revit_version"] = 2024
        self.save_policy()
        self.assertIn("release_not_qualified", self.gate()["reasons"])

    def test_review_forbidden_even_with_matched_record(self):
        d = diagnostics()
        d["exported"]["body_sources"] = {"research_review_native_hermite_surface": 1}
        self.write("diagnostics", d)
        self.qualify()
        self.assertIn("review_geometry_forbidden", self.gate()["reasons"])

    def test_geometric_diagnostics_thresholds(self):
        d = diagnostics()
        d["exported"]["building_elements_with_geometry"] = 0
        d["exported"]["bounding_box_bodies"] = 1
        d["export_decisions"]["reasons"]["x"] = {"stage":"opening_not_cut","total":2,"recorded":2,"dropped":0}
        d["unsupported_features"] = ["unknown_unsupported_feature"]
        self.write("diagnostics", d)
        self.qualify()
        r = self.gate()["reasons"]
        self.assertTrue({"limit_missing_geometry","limit_box_bodies","limit_uncut_openings",
                         "unapproved_unsupported_features"}.issubset(r))

    def test_corrupt_source_and_proxy_confidence(self):
        d = diagnostics()
        d["formats_latest_integrity"]["schema_scan_truncated"] = True
        d["confidence"]["has_diagnostic_proxies"] = True
        self.write("diagnostics",d)
        self.qualify()
        self.assertTrue({"source_stream_integrity_unproven","source_geometry_confidence_unproven"}.issubset(self.gate()["reasons"]))

    def test_quantity_thresholds_and_zero(self):
        self.p["minimum_qto_coverage"] = 1
        self.p["minimum_qto_by_class"] = {"IFCWALL": 1}
        self.qualify()
        r=self.gate()["reasons"]
        self.assertIn("insufficient_quantity_coverage",r)
        self.assertIn("insufficient_class_quantity_coverage:IFCWALL",r)
        t=takeoff()
        t["elements"][0]["quantities"]["Height"]["value"] = 0
        cov, rs=check_coverage(t, 0.125, {})
        self.assertEqual(cov["reported"],1)
        self.assertEqual(cov["positive"],0)
        self.assertIn("insufficient_quantity_coverage",rs)

    def test_ifc_and_takeoff_agree_on_wrong_dimension(self):
        import ifcopenshell
        f = ifcopenshell.open(str(self.paths["ifc"]))
        f.by_type("IfcElementQuantity")[0].Quantities = [f.create_entity("IfcQuantityArea", Name="Height", AreaValue=2.5)]
        f.write(str(self.paths["ifc"]))
        t = json.loads(self.paths["takeoff"].read_text())
        t["elements"][0]["quantities"]["Height"]["unit"] = "m2"
        t["recovered_quantities"][0]["unit"] = "m2"
        self.write("takeoff", t)
        self.qualify()
        r = self.gate()
        self.assertIn("wrong_profile_quantity_dimension", r["reasons"])
        self.assertEqual(r["quantity_coverage"]["positive"], 0)
        self.assertFalse(r["admitted"])

    def test_invented_quantity_fails_even_when_digest_qualified(self):
        t=takeoff()
        t["elements"][0]["geometry_source"] = "saved_graphics_mesh"
        t["elements"][0]["quantities"]["Height"]["value"] = 12.0
        self.write("takeoff",t)
        self.qualify()
        self.assertIn("ifc_self_consistency_failed",self.gate()["reasons"])

    def test_invalid_color_identity_fails_closed(self):
        c=json.loads(self.paths["colors"].read_text())
        c["elements"][0]["element_id"]="18"
        self.write("colors",c)
        self.qualify()
        report=self.root/"report.json"
        self.assertEqual(self.cli(report).returncode,1)
        self.assertEqual(json.loads(report.read_text())["status"],"input_error")

    def test_symlink_and_duplicate_policy_rejected(self):
        self.paths["colors"].unlink()
        self.paths["colors"].symlink_to(self.paths["takeoff"])
        with self.assertRaises(ValueError): self.gate()
        self.policy_path.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaises(ValueError): read_policy(self.policy_path)

    def test_cli_report_exit_and_no_clobber(self):
        report=self.root/"report.json"
        self.assertEqual(self.cli(report).returncode,2)
        stored=report.read_bytes()
        self.qualify()
        self.assertEqual(self.cli(report).returncode,1)
        self.assertEqual(report.read_bytes(),stored)
        report.unlink()
        self.assertEqual(self.cli(report).returncode,0)
        self.assertTrue(json.loads(report.read_bytes())["admitted"])

    def test_invalid_policy_types_and_unknown_fields(self):
        for key,value in (("schema_version",True),("minimum_qto_coverage",True),("extra",True)):
            old=copy.deepcopy(self.p)
            self.p[key]=value;self.save_policy()
            with self.assertRaises(ValueError): read_policy(self.policy_path)
            self.p=old;self.save_policy()

if __name__ == "__main__":
    unittest.main()
