#!/usr/bin/env python3
"""Small verifier contracts; no real models, CLI builds, or conversions."""
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest

from verify_colors import (compare_native_ifc, explicit_material_styles,
                           validate_report, verify_artifacts)


def one_native_material():
    return {"element_id": 12, "name": "Mat", "srgb": [1, 2, 255],
            "hex": "#0102FF", "opacity": 0.75, "transparency": 0.25,
            "shininess": 10}


def fixture():
    n = one_native_material()
    evidence = {k: v for k, v in n.items() if k != "element_id"}
    evidence.update(native_material_id=12, native_match="unique_exact_name_rgb_and_transparency",
                    color_source="native_material_record_match",
                    alpha_source="native_material_record_match")
    model = dict(evidence, material_index=0)
    part = dict(evidence, material_index=0, role="saved_mesh_part", order=0,
                assignment_source="saved_mesh_render_style_material_reference",
                label=None, width_m=None, triangle_start=0, triangle_count=2)
    element = {"entity_index": 3, "element_id": "1000", "ifc_global_id": "0" * 22,
               "ifc_global_id_source": "revit", "ifc_class": "IFCWINDOW",
               "material_assignments": [part]}
    return {
        "schema_version": 1, "scope": "native_material_and_decoded_geometry_assignments",
        "native_catalog_status": "records_recovered_completeness_unknown", "limitations": "test",
        "native_materials": [n], "model_materials": [model], "elements": [element],
        "coverage": {
            "native_materials": 1, "native_materials_with_color": 1, "model_materials": 1,
            "model_materials_with_color": 1, "model_materials_with_native_match": 1,
            "elements": 1, "elements_with_color": 1, "elements_with_native_match": 1,
            "elements_with_saved_mesh_parts": 1, "saved_mesh_parts": 1,
            "saved_mesh_parts_with_color": 1,
        },
    }


class ReportContracts(unittest.TestCase):
    def test_valid_report_and_counts(self):
        _, _, _, summary = validate_report(fixture())
        self.assertEqual(summary["assignment_roles"], {"saved_mesh_part": 1})

    def test_ambiguous_material_id_rejected(self):
        report = fixture()
        report["native_materials"].append(dict(one_native_material(), element_id=13))
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_bad_hex_rejected(self):
        report = fixture()
        report["native_materials"][0]["hex"] = "#FF0201"
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_wrong_model_reference_rejected(self):
        report = fixture()
        report["elements"][0]["material_assignments"][0]["material_index"] = 99
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_pseudo_palette_rejected(self):
        report = fixture()
        report["model_materials"][0]["color_source"] = "generated_category_palette"
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_invented_alpha_rejected(self):
        report = fixture()
        report["native_materials"][0]["transparency"] = None
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_invalid_triangle_span_rejected(self):
        report = fixture()
        report["elements"][0]["material_assignments"][0]["triangle_start"] = 1
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_bad_coverage_rejected(self):
        report = fixture()
        report["coverage"]["elements_with_color"] = 0
        with self.assertRaises(ValueError):
            validate_report(report)

    def test_unchanged_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = (Path(directory) / n for n in ("baseline.ifc", "candidate.ifc"))
            a.write_bytes(b"sample")
            b.write_bytes(a.read_bytes())
            self.assertTrue(verify_artifacts([(a, b)])[0]["byte_identical"])
            b.write_bytes(b"different")
            with self.assertRaises(ValueError):
                verify_artifacts([(a, b)])


class IFCContracts(unittest.TestCase):
    def setUp(self):
        try:
            import ifcopenshell
        except ImportError:
            self.skipTest("IfcOpenShell optional for synthetic IFC contracts")
        self.ifc = ifcopenshell.file(schema="IFC4")
        self.material = self.ifc.create_entity("IfcMaterial", Name="Mat")
        rgb = self.ifc.create_entity("IfcColourRgb", Red=1/255, Green=2/255, Blue=1.0)
        shading = self.ifc.create_entity("IfcSurfaceStyleShading", SurfaceColour=rgb, Transparency=0.25)
        self.style = self.ifc.create_entity("IfcSurfaceStyle", Name="Mat", Side="BOTH",
                                           Styles=[shading])

    def test_unlinked_named_style_remains_candidate(self):
        comparison = compare_native_ifc({12: one_native_material()}, self.ifc)
        confirmed = comparison["explicit_relationship_matches"]
        candidates = comparison["name_only_review_candidates"]
        self.assertEqual(confirmed["explicit_material_style_missing"], 1)
        self.assertEqual(candidates["rgb_and_transparency_match"], 1)
        self.assertNotIn("rgb_and_transparency_match", confirmed)

    def test_material_relationship_and_float_rounding(self):
        item = self.ifc.create_entity("IfcStyledItem", Styles=[self.style])
        rep = self.ifc.create_entity("IfcStyledRepresentation", Items=[item])
        self.ifc.create_entity("IfcMaterialDefinitionRepresentation",
                               Representations=[rep], RepresentedMaterial=self.material)
        self.assertEqual(len(explicit_material_styles(self.material)), 1)
        result = compare_native_ifc({12: one_native_material()}, self.ifc)
        self.assertEqual(result["explicit_relationship_matches"]["rgb_and_transparency_match"], 1)
        n = dict(one_native_material(), srgb=[2, 2, 255])
        result = compare_native_ifc({12: n}, self.ifc)
        self.assertEqual(result["explicit_relationship_matches"]["rgb_mismatch"], 1)
        self.assertEqual(result["explicit_relationship_matches"]["transparency_match"], 1)


if __name__ == "__main__":
    unittest.main()
