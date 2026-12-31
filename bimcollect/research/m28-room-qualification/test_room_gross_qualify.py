"""Tiny synthetic CLI fixtures. No real RVT provenance is asserted by tests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import ifcopenshell as I
import rvt_room_gross_qualify as Q

GUID = I.guid.compress("00000000000000000000000000000001")
PROJECT = I.guid.compress("00000000000000000000000000000002")
QSET = I.guid.compress("00000000000000000000000000000003")
REL = I.guid.compress("00000000000000000000000000000004")


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False))


def make_ifc(path, new=False, reference=False, omit=False, wrong_type=False,
             mismatch=False, unrelated=False, duplicate=False, prefix=None, schema="IFC4", share_type=False,
             formula=None, description=None, held_height=4., held_net=24., wrong_height_type=False,
             wrong_net_type=False):
    f = I.file(schema=schema)
    f.header.file_name.time_stamp = "2000-01-01T00:00:00"
    def E(kind, *args, **kwargs):
        return f.create_entity(kind, *args, **kwargs)
    length = E("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE", Prefix="MILLI" if reference else None)
    vol = E("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE", Prefix=prefix)
    origin = E("IfcCartesianPoint", (0.,0.,0.))
    placement = E("IfcAxis2Placement3D", origin)
    context = E("IfcGeometricRepresentationContext", ContextType="Model", CoordinateSpaceDimension=3,
                Precision=1e-5, WorldCoordinateSystem=placement)
    E("IfcProject", GlobalId=PROJECT, Name="Synthetic", RepresentationContexts=(context,),
      UnitsInContext=E("IfcUnitAssignment", (length,vol)))
    scale = 1000. if reference else 1.
    rp = E("IfcRectangleProfileDef", ProfileType="AREA", XDim=2.*scale, YDim=3.*scale)
    solid = E("IfcExtrudedAreaSolid", rp, placement, E("IfcDirection",(0.,0.,1.)), 4.*scale)
    shape = E("IfcShapeRepresentation", context, "Body", "SweptSolid", (solid,))
    product = E("IfcProductDefinitionShape", Representations=(shape,))
    room = E("IfcSpace", GlobalId=GUID, Name="changed" if unrelated else "Synthetic room",
             ObjectPlacement=E("IfcLocalPlacement", RelativePlacement=placement),
             Representation=product, CompositionType="ELEMENT")
    qs = [E("IfcQuantityArea", Name="Height", AreaValue=held_height*scale) if wrong_height_type else
          E("IfcQuantityLength", Name="Height", LengthValue=held_height*scale),
          E("IfcQuantityArea", Name="NetVolume", AreaValue=held_net) if wrong_net_type else
          E("IfcQuantityVolume", Name="NetVolume", VolumeValue=held_net/(Q.PREFIX[prefix]**3))]
    if (new or reference) and not omit:
        value = (23. if mismatch else 24.)/(Q.PREFIX[prefix]**3)
        qs.append(E("IfcQuantityLength", Name="GrossVolume", LengthValue=value) if wrong_type
                  else E("IfcQuantityVolume", Name="GrossVolume", VolumeValue=value, Formula=formula,
                         Description=description))
        if duplicate:
            qs.append(E("IfcQuantityVolume", Name="GrossVolume", VolumeValue=value))
    q = E("IfcElementQuantity", GlobalId=QSET, Name=Q.SPACE, Quantities=tuple(qs))
    E("IfcRelDefinesByProperties", GlobalId=REL, RelatedObjects=(room,), RelatingPropertyDefinition=q)
    if share_type:
        E("IfcSpaceType", GlobalId=I.guid.compress("00000000000000000000000000000005"),
          HasPropertySets=(q,), PredefinedType="NOTDEFINED")
    f.write(str(path))


def duplicate_step_entity(path):
    text=path.read_text()
    record=next(line for line in text.splitlines() if line.startswith("#") and "IFCQUANTITYVOLUME(" in line)
    # Duplicate a real STEP identifier under the same bytes. A permissive
    # parser may overwrite it and still yield an apparently identical graph.
    path.write_text(text.replace(record+"\n", record+"\n"+record+"\n", 1))


def make_takeoff(path, new=False, extra=False, held_height=4., held_net=24., height_unit="m", net_unit="m3"):
    obj = {"element_id": "1", "ifc_global_id": GUID, "ifc_global_id_source": "revit_or_revit_derived_guid",
           "ifc_class": "IFCSPACE", "geometry_source":"synthetic", "bounding_box_approximation":False,
           "quantities":{"Height":{"value":held_height,"source":"exported_ifc_qto","unit":height_unit},
                         "NetVolume":{"value":held_net,"source":"exported_ifc_qto","unit":net_unit}},
           "missing_fields":["GrossVolume"],"review_alternatives":[],"diagnostics":{},"conflicting_fields":[]}
    row = {"element_id":"1","ifc_global_id":GUID,"ifc_class":"IFCSPACE","qto_set":Q.SPACE,
           "field":"GrossVolume","value":24.,"unit":"m3","method":Q.METHOD if new else Q.REVIEW}
    if new:
        obj["missing_fields"]=[]
        obj["quantities"]["GrossVolume"]={"value":24.,"source":"exported_ifc_qto","unit":"m3"}
    dump(path, {"schema_version":1,"elements":[obj],"coverage_by_class":{"IFCSPACE":{
        "elements":1,"expected_fields":3,"reported_fields":3 if new else 2,"missing_fields":0 if new else 1}},
        "recovered_quantities":[row] if new else [],"supplemental_review_quantities":[] if new else [row],
        "basis":"changed" if extra else "synthetic"})


class Fixture:
    def __init__(self, root):
        self.root=root
        self.paths={}
        for name, contents in (("source",b"SYNTHETIC RVT fixture, not real evidence"),
                               ("native_owner_evidence",b"SYNTHETIC independent source fixture"),
                               ("baseline_binary", b"synthetic baseline executable"),
                               ("candidate_binary", b"synthetic candidate executable")):
            p=root/name
            p.write_bytes(contents)
            self.paths[name]=p
        self.paths["reference"]=root/"ref.ifc"
        make_ifc(self.paths["reference"],reference=True)
        for label in ("baseline","candidate"):
            d=root/label
            d.mkdir()
            for name in Q.ARTIFACTS:
                self.paths[label+"/"+name]=d/name
            make_ifc(d/"model.ifc",new=label=="candidate")
            make_takeoff(d/"takeoff.json",new=label=="candidate")
            for name in ("diagnostics.json","colors.json"):
                dump(d/name,[])
            self.paths[label+"_run"]=root/(label+".json")
        self.w= root/"witness.json"
        self.out=root/"result.json"
        self.witness={
            "schema_version":1, "operator":"SYNTHETIC TEST ONLY", "native_revision":"test-r1",
            "reference_revision":"test-r1", "phase":"synthetic", "export_preset":"synthetic preset",
            "exporter_build":"synthetic", "native_owner_proof_description":"synthetic test witness",
            "same_saved_revision_attested":True, "same_phase_and_scope_attested":True,
            "base_quantities_enabled":True,"native_ifc4_export_attested":True,
            "both_run_manifests_attested":True,"independent_native_owner_proof_attested":True,
            "owners":[{"ifc_global_id":GUID,"element_id":"1","reference_ifc_global_id":GUID,
                      "exact_current_native_room_and_shell_attested":True,"strict_source_volume_m3":24.,
                      "strict_source_height_m":4.}]}
        self.refresh()
    def refresh(self, run_mutation=None):
        for label in ("baseline","candidate"):
            run={"schema_version":1,"source_sha256":Q.digest(self.paths["source"]),
                 "binary_sha256":Q.digest(self.paths[label+"_binary"]),"exit_code":0,
                 "recover_quantities":True,"cli_profile":Q.PROFILE,"rvt_environment":{},
                 "source_date_epoch":"946684800",
                 "artifact_sha256":{n:Q.digest(self.paths[label+"/"+n]) for n in Q.ARTIFACTS}}
            if run_mutation and label=="candidate":
                run_mutation(run)
            dump(self.paths[label+"_run"],run)
        self.rebind()
    def rebind(self):
        self.witness["sha256"]={k:Q.digest(p) for k,p in self.paths.items()}
        dump(self.w,self.witness)
    def run(self):
        args=[sys.executable,str(Path(Q.__file__))]
        for k,v in (("source",self.paths["source"]),("reference",self.paths["reference"]),
                    ("evidence",self.paths["native_owner_evidence"]),("witness",self.w),
                    ("baseline-binary",self.paths["baseline_binary"]),("candidate-binary",self.paths["candidate_binary"]),
                    ("baseline-run",self.paths["baseline_run"]),("candidate-run",self.paths["candidate_run"]),
                    ("baseline-dir",self.root/"baseline"),("candidate-dir",self.root/"candidate"),("out",self.out)):
            args += ["--"+k,str(v)]
        return subprocess.run(args, capture_output=True,text=True,timeout=30)


class AuditCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f=Fixture(Path(self.tmp.name))
    def refuse(self, reason=None):
        r=self.f.run()
        self.assertEqual(r.returncode,2,r.stdout+r.stderr)
        self.assertFalse(self.f.out.exists(),r.stdout+r.stderr)
        if reason is not None:
            self.assertIn(reason,r.stderr)
    def test_exact_synthetic_pair(self):
        r=self.f.run()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        result=Q.load(self.f.out)
        self.assertTrue(result["qualification_pass"])
        self.assertTrue(result["not_automatic_release_admission"])
        self.assertEqual(result["results"]["qualified_new_volume_fields"],1)
        self.assertEqual(result["results"]["typed_reference_absolute_max_m3"],0)
    def test_reference_missing_typed_quantity(self):
        make_ifc(self.f.paths["reference"],reference=True,omit=True)
        self.f.refresh()
        self.refuse()
    def test_reference_wrong_quantity_type(self):
        make_ifc(self.f.paths["reference"],reference=True,wrong_type=True)
        self.f.refresh()
        self.refuse()
    def test_reference_value_mismatch(self):
        make_ifc(self.f.paths["reference"],reference=True,mismatch=True)
        self.f.refresh()
        self.refuse()
    def test_duplicate_reference_value(self):
        make_ifc(self.f.paths["reference"],reference=True,duplicate=True)
        self.f.refresh()
        self.refuse()
    def test_unrelated_ifc_change(self):
        make_ifc(self.f.paths["candidate/model.ifc"],new=True,unrelated=True)
        self.f.refresh()
        self.refuse()
    def test_unrelated_takeoff_change(self):
        make_takeoff(self.f.paths["candidate/takeoff.json"],new=True,extra=True)
        self.f.refresh()
        self.refuse()
    def test_diagnostics_change(self):
        dump(self.f.paths["candidate/diagnostics.json"],[1])
        self.f.refresh()
        self.refuse()
    def test_source_hash_drift(self):
        self.f.paths["source"].write_bytes(b"changed")
        self.refuse()
    def test_stale_revision(self):
        self.f.witness["reference_revision"]="different"
        self.f.rebind()
        self.refuse()
    def test_no_base_quantities_attestation(self):
        self.f.witness["base_quantities_enabled"]=False
        self.f.rebind()
        self.refuse()
    def test_duplicate_owner(self):
        self.f.witness["owners"]*=2
        self.f.rebind()
        self.refuse()
    def test_wrong_native_owner(self):
        self.f.witness["owners"][0]["element_id"]="2"
        self.f.rebind()
        self.refuse()
    def test_missing_cli_provenance(self):
        self.f.refresh(lambda r:r.pop("cli_profile"))
        self.refuse()
    def test_profile_mismatch(self):
        self.f.refresh(lambda r:r.update(cli_profile=[]))
        self.refuse()
    def test_same_volume_reference_si_prefix(self):
        make_ifc(self.f.paths["reference"],reference=True,prefix="MILLI")
        self.f.refresh()
        r=self.f.run()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_reference_phase_not_attested(self):
        self.f.witness["same_phase_and_scope_attested"]=False
        self.f.rebind()
        self.refuse()
    def test_native_owner_proof_missing(self):
        self.f.witness["owners"][0]["exact_current_native_room_and_shell_attested"]=False
        self.f.rebind()
        self.refuse()
    def test_native_volume_mismatch(self):
        self.f.witness["owners"][0]["strict_source_volume_m3"]=23.
        self.f.rebind()
        self.refuse()
    def test_run_artifact_hash_mismatch(self):
        self.f.refresh(lambda r:r["artifact_sha256"].update({"model.ifc":"0"*64}))
        self.refuse()
    def test_run_environment_override(self):
        self.f.refresh(lambda r:r.update(rvt_environment={"RVT_RESEARCH":"1"}))
        self.refuse()
    def test_wrong_candidate_qto_value(self):
        make_ifc(self.f.paths["candidate/model.ifc"],new=True,mismatch=True)
        self.f.refresh()
        self.refuse()
    def test_changed_candidate_geometry(self):
        f=I.open(str(self.f.paths["candidate/model.ifc"]))
        f.by_type("IfcExtrudedAreaSolid")[0].Depth=3.5
        f.write(str(self.f.paths["candidate/model.ifc"]))
        self.f.refresh()
        self.refuse()
    def test_reference_duplicate_candidate_bytes(self):
        self.f.paths["reference"].write_bytes(self.f.paths["candidate/model.ifc"].read_bytes())
        self.f.refresh()
        self.refuse("reference bytes duplicate converter output")
    def test_reference_duplicate_baseline_bytes(self):
        self.f.paths["reference"].write_bytes(self.f.paths["baseline/model.ifc"].read_bytes())
        self.f.refresh()
        self.refuse("reference bytes duplicate converter output")
    def test_candidate_formula_noncanonical(self):
        make_ifc(self.f.paths["candidate/model.ifc"],new=True,formula="arbitrary formula")
        self.f.refresh()
        self.refuse("candidate GrossVolume leaf is not canonical stock-writer form")
    def test_candidate_description_noncanonical(self):
        make_ifc(self.f.paths["candidate/model.ifc"],new=True,description="arbitrary description")
        self.f.refresh()
        self.refuse("candidate GrossVolume leaf is not canonical stock-writer form")
    def test_occurrence_qto_shared_with_type_in_both_outputs(self):
        make_ifc(self.f.paths["baseline/model.ifc"],share_type=True)
        make_ifc(self.f.paths["candidate/model.ifc"],new=True,share_type=True)
        self.f.refresh()
        self.refuse("quantity set is not exclusively attached to intended occurrence")
    def test_reference_qto_shared_with_type(self):
        make_ifc(self.f.paths["reference"],reference=True,share_type=True)
        self.f.refresh()
        self.refuse("quantity set is not exclusively attached to intended occurrence")
    def test_duplicate_step_declaration_candidate(self):
        duplicate_step_entity(self.f.paths["candidate/model.ifc"])
        self.f.refresh()
        self.refuse("IFC parser emitted diagnostics")
    def test_duplicate_step_declaration_reference(self):
        duplicate_step_entity(self.f.paths["reference"])
        self.f.refresh()
        self.refuse("IFC parser emitted diagnostics")
    def test_duplicate_step_declaration_baseline(self):
        duplicate_step_entity(self.f.paths["baseline/model.ifc"])
        self.f.refresh()
        self.refuse("IFC parser emitted diagnostics")
    def test_held_net_volume_disagrees_with_source(self):
        for label in ("baseline", "candidate"):
            make_ifc(self.f.paths[label+"/model.ifc"],new=label=="candidate",held_net=999.)
            make_takeoff(self.f.paths[label+"/takeoff.json"],new=label=="candidate",held_net=999.)
        self.f.refresh()
        self.refuse("held takeoff quantity disagrees with typed IFC or independent source")
    def test_held_height_disagrees_with_source(self):
        for label in ("baseline", "candidate"):
            make_ifc(self.f.paths[label+"/model.ifc"],new=label=="candidate",held_height=5.)
            make_takeoff(self.f.paths[label+"/takeoff.json"],new=label=="candidate",held_height=5.)
        self.f.refresh()
        self.refuse("held takeoff quantity disagrees with typed IFC or independent source")
    def test_held_height_wrong_quantity_type(self):
        for label in ("baseline", "candidate"):
            make_ifc(self.f.paths[label+"/model.ifc"],new=label=="candidate",wrong_height_type=True)
        self.f.refresh()
        self.refuse("invalid typed held room Height")
    def test_held_net_wrong_quantity_type(self):
        for label in ("baseline", "candidate"):
            make_ifc(self.f.paths[label+"/model.ifc"],new=label=="candidate",wrong_net_type=True)
        self.f.refresh()
        self.refuse("invalid typed held room NetVolume")
    def test_held_takeoff_wrong_unit(self):
        for label in ("baseline", "candidate"):
            make_takeoff(self.f.paths[label+"/takeoff.json"],new=label=="candidate",height_unit="m2")
        self.f.refresh()
        self.refuse("held takeoff quantity lacks positive exported typed SI evidence")
    def test_held_takeoff_typed_disagreement(self):
        for label in ("baseline", "candidate"):
            make_takeoff(self.f.paths[label+"/takeoff.json"],new=label=="candidate",held_height=4.000002)
        self.f.refresh()
        self.refuse("held takeoff quantity disagrees with typed IFC or independent source")
    def test_held_native_height_witness_missing(self):
        self.f.witness["owners"][0].pop("strict_source_height_m")
        self.f.rebind()
        self.refuse()
    def test_explicit_reference_cubic_millimetre_unit(self):
        f=I.open(str(self.f.paths["reference"]))
        v=next(q for q in f.by_type("IfcQuantityVolume") if q.Name=="GrossVolume")
        v.Unit=f.create_entity("IfcSIUnit",UnitType="VOLUMEUNIT",Name="CUBIC_METRE",Prefix="MILLI")
        v.VolumeValue=24e9
        f.write(str(self.f.paths["reference"]))
        self.f.refresh()
        r=self.f.run()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_existing_report_not_overwritten(self):
        self.f.out.write_bytes(b"original")
        r=self.f.run()
        self.assertEqual(r.returncode,2,r.stdout+r.stderr)
        self.assertEqual(self.f.out.read_bytes(),b"original")


if __name__ == "__main__":
    unittest.main(verbosity=2)

