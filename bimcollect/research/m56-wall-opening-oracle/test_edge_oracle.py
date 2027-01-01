import hashlib
from pathlib import Path
import tempfile
import unittest

import ifcopenshell

from edge_oracle import audit_model, audit_path, generate, guid
from rvt_ifc_quality import audit as consistency_audit


class EdgeOpeningOracle(unittest.TestCase):
    def test_clean_and_poison_both_units_and_consistency(self):
        for unit in ("m","mm"):
            for variant in ("clean","poisoned"):
                with self.subTest(unit=unit,variant=variant), tempfile.TemporaryDirectory() as tmp:
                    path=Path(tmp)/"a.ifc"; report=Path(tmp)/"takeoff.json"
                    f,t=generate(variant,unit); f.write(str(path))
                    import json
                    report.write_text(json.dumps(t))
                    before=hashlib.sha256(path.read_bytes()).hexdigest()
                    self.assertEqual(generate(variant,unit)[0].to_string(), f.to_string())
                    c=consistency_audit(path,report,validate_schema=True)
                    self.assertEqual(c["status"],"pass")
                    self.assertEqual(c["takeoff"]["matched_report_quantity_fields"],24)
                    r=audit_path(path)
                    self.assertEqual(r["status"],"pass" if variant=="clean" else "discrepancy")
                    self.assertEqual(r["dimensioned_fields_checked"],24)
                    self.assertEqual(r["input_sha256"],before)
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)
                    self.assertEqual(len(r["discrepancies"]),0 if variant=="clean" else 2)
                    for row in r["cases"]:
                        self.assertAlmostEqual(row["kernel_gross_volume_m3"],3.)
                        self.assertAlmostEqual(row["kernel_net_volume_m3"],3. if row["case"]=="control" else 2.6)
                        for area in row["kernel_gross_side_areas_m2"]:
                            self.assertAlmostEqual(area,15.)
                        for area in row["kernel_net_side_areas_m2"]:
                            self.assertAlmostEqual(area,15. if row["case"]=="control" else 13.)
                    if variant=="poisoned":
                        self.assertEqual({(d["case"],d["field"]) for d in r["discrepancies"]},
                                         {("base","GrossSideArea"),("base","GrossVolume")})

    def test_mutations_refuse(self):
        def opening(f): return f.by_guid(guid("base-cut"))
        def wall(f): return f.by_guid(guid("base"))
        def solid(f): return opening(f).Representation.Representations[0].Items[0]
        def profile(f): return solid(f).SweptArea
        def qty(f): return f.by_guid(guid("base-qto"))
        def partial(f): profile(f).YDim=.1
        def off_frame(f): opening(f).ObjectPlacement.RelativePlacement.Location.Coordinates=(2.,0.,-.1)
        def rotate(f): opening(f).ObjectPlacement.RelativePlacement.RefDirection=f.create_entity("IfcDirection",(0.,1.,0.))
        def recess(f): opening(f).PredefinedType="RECESS"
        def join(f): f.create_entity("IfcRelConnectsElements",GlobalId=guid("join"),
                                     RelatingElement=wall(f),RelatedElement=f.by_guid(guid("control")))
        def duplicate(f): qty(f).Quantities=list(qty(f).Quantities)+[
            f.create_entity("IfcQuantityVolume",Name="GrossVolume",VolumeValue=3.)]
        def wrong_type(f): qty(f).Quantities=[q for q in qty(f).Quantities if q.Name!="GrossVolume"]+[
            f.create_entity("IfcQuantityArea",Name="GrossVolume",AreaValue=3.)]
        def wrong_unit(f):
            q=next(q for q in qty(f).Quantities if q.Name=="GrossVolume")
            q.Unit=f.create_entity("IfcSIUnit",UnitType="AREAUNIT",Name="SQUARE_METRE")
        def missing(f): qty(f).Quantities=[q for q in qty(f).Quantities if q.Name!="GrossVolume"]
        def no_void(f): f.remove(f.by_guid(guid("base-void")))
        def wrong_owner(f): opening(f).ObjectPlacement.PlacementRelTo=f.by_guid(guid("control")).ObjectPlacement
        def duplicate_owner(f): wall(f).GlobalId=guid("control")
        def wrong_label(f): f.by_type("IfcProject")[0].Name="Other"
        def wrong_sweep(f): solid(f).ExtrudedDirection=f.create_entity("IfcDirection",(0.,1.,1.))
        def ambiguous_units(f):
            a=f.by_type("IfcProject")[0].UnitsInContext
            a.Units=list(a.Units)+[f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Name="METRE",Prefix="MILLI")]
        def unsupported_rep(f): opening(f).Representation.Representations[0].RepresentationType="MappedRepresentation"
        def wrong_context(f): f.by_type("IfcGeometricRepresentationContext")[0].WorldCoordinateSystem.Location.Coordinates=(1.,0.,0.)
        def shared_relation(f):
            f.by_guid(guid("interior-qrel")).RelatedObjects=[f.by_guid(guid("interior")),wall(f)]
            f.remove(f.by_guid(guid("base-qrel")))
        def shared_definition(f):
            f.by_guid(guid("base-qrel")).RelatingPropertyDefinition=f.by_guid(guid("interior-qto"))
        def wrong_relation_guid(f): f.by_guid(guid("base-qrel")).GlobalId=guid("wrong-qrel")
        def wrong_definition_guid(f): qty(f).GlobalId=guid("wrong-qto")
        def shared_leaf(f):
            q=next(q for q in f.by_guid(guid("interior-qto")).Quantities if q.Name=="GrossSideArea")
            qty(f).Quantities=[v for v in qty(f).Quantities if v.Name!="GrossSideArea"]+[q]
        controls=(partial,off_frame,rotate,recess,join,duplicate,wrong_type,wrong_unit,missing,no_void,
                  wrong_owner,duplicate_owner,wrong_label,wrong_sweep,ambiguous_units,unsupported_rep,wrong_context,
                  shared_relation,shared_definition,wrong_relation_guid,wrong_definition_guid,shared_leaf)
        for mutate in controls:
            with self.subTest(mutation=mutate.__name__), tempfile.TemporaryDirectory() as tmp:
                f,_=generate();mutate(f)
                p=Path(tmp)/"test.ifc"; f.write(str(p))
                r=audit_path(p)
                self.assertEqual(r["status"],"refused",r)

    def test_file_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bad.ifc";p.write_bytes(b"x"*(2<<20))
            self.assertEqual(audit_path(p)["reason"],"synthetic_byte_budget")

if __name__=="__main__":
    unittest.main()
