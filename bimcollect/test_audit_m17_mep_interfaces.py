"""Strict source identity, relationship, flow-axis and declared-frame controls."""
import json
from pathlib import Path
import tempfile
import unittest

import ifcopenshell
import numpy as np

from audit_m17_mep_interfaces import (
    Frame, body_leaf_ids, check_item_coverage, derived_guid, direction_metrics, frame_status, ifc_edges,
    local_matrix, native_report, omitted_endpoint_evidence, port_rows, pin, source_frame_metrics, stats, sha
)

U = "01234567-89ab-cdef-0123-456789abcdef-0000002a"
G = derived_guid(U, "42")
NATIVE = {"42":{"guid": G, "class": "FamilyInstance"}}


def lp(f, parent=None, coords=(0.,0.,0.)):
    a = f.create_entity("IfcAxis2Placement3D",
        Location=f.create_entity("IfcCartesianPoint", Coordinates=list(coords)))
    return f.create_entity("IfcLocalPlacement", PlacementRelTo=parent, RelativePlacement=a)


def setup(flow="SINK", name="InPort_42_0", hosttag="42", guid=G, attached=True):
    f = ifcopenshell.file(schema="IFC4")
    site = lp(f)
    owner = f.create_entity("IfcPipeFitting", GlobalId=guid, Tag=hosttag,
                            ObjectPlacement=lp(f,site))
    port = f.create_entity("IfcDistributionPort", GlobalId=ifcopenshell.guid.new(),
                           Name=name, FlowDirection=flow,
                           ObjectPlacement=lp(f,owner.ObjectPlacement if attached else site))
    rel = f.create_entity("IfcRelNests", GlobalId=ifcopenshell.guid.new(),
                          RelatingObject=owner, RelatedObjects=[port])
    fr = Frame(1., np.eye(4), np.eye(4), site.id(), 0)
    return f, owner, port, rel, fr


class IdentityTests(unittest.TestCase):
    def test_exact_native_guid(self):
        with self.assertRaises(ValueError):
            derived_guid(U,"41")
        with self.assertRaises(ValueError):
            derived_guid("bad","42")

    def test_unique_host_and_name_positive(self):
        f, _, p, _, fr = setup()
        rows, c, _ = port_rows(f,fr,NATIVE)
        self.assertEqual(set(rows),{("42",0)})
        self.assertEqual(c["usable_placement"],1)
        self.assertEqual(rows["42",0].entity,p)

    def test_reference_name_mismatch_refused(self):
        for name in ("InPort_042_0", "Port_42_unknown", "Port_43_0", "xPort_42_0"):
            f, _, _, _, fr = setup(name=name)
            self.assertFalse(port_rows(f,fr,NATIVE)[0])

    def test_host_tag_and_guid_not_nearest(self):
        for tag, guid in [("43",G),("42",ifcopenshell.guid.new())]:
            f, _, _, _, fr = setup(hosttag=tag,guid=guid)
            self.assertFalse(port_rows(f,fr,NATIVE)[0])

    def test_duplicate_host_tag_and_relation_refused(self):
        f, owner, p, _, fr = setup()
        f.create_entity("IfcPipeFitting", GlobalId=ifcopenshell.guid.new(), Tag="42",
                        ObjectPlacement=owner.ObjectPlacement)
        self.assertFalse(port_rows(f,fr,NATIVE)[0])
        f, owner, p, _, fr = setup()
        f.create_entity("IfcRelNests", GlobalId=ifcopenshell.guid.new(),
                        RelatingObject=owner, RelatedObjects=[p])
        self.assertFalse(port_rows(f,fr,NATIVE)[0])

    def test_duplicate_port_identity_refused(self):
        f, owner, _, _, fr = setup()
        p = f.create_entity("IfcDistributionPort", GlobalId=ifcopenshell.guid.new(),
                            Name="OutPort_42_0", FlowDirection="SOURCE",
                            ObjectPlacement=lp(f,owner.ObjectPlacement))
        f.create_entity("IfcRelNests", GlobalId=ifcopenshell.guid.new(),
                        RelatingObject=owner, RelatedObjects=[p])
        self.assertFalse(port_rows(f,fr,NATIVE)[0])

    def test_no_owner_ancestry_means_no_pose_not_identity_loss(self):
        f, _, _, _, fr = setup(attached=False)
        rows, c, _ = port_rows(f,fr,NATIVE)
        self.assertEqual(set(rows),{("42",0)})
        self.assertIsNone(rows["42",0].world)
        self.assertEqual(c["missing_or_unproven_placement"],1)

    def test_flow_mismatch_no_inference(self):
        f, _, _, _, fr = setup(flow="SOURCE",name="InPort_42_0")
        rows, c, _ = port_rows(f,fr,NATIVE)
        self.assertIsNone(rows["42",0].flow)
        self.assertEqual(c["port_name_flow_mismatch"],1)

    def test_duplicate_edge_refused(self):
        f, owner, p, rel, fr = setup()
        guid2 = derived_guid(U.replace("0000002a","0000002b"),"43")
        owner2 = f.create_entity("IfcPipeFitting", GlobalId=guid2, Tag="43",
                                 ObjectPlacement=lp(f,owner.ObjectPlacement.PlacementRelTo))
        q = f.create_entity("IfcDistributionPort", GlobalId=ifcopenshell.guid.new(),
                            Name="OutPort_43_0", FlowDirection="SOURCE",
                            ObjectPlacement=lp(f,owner2.ObjectPlacement))
        f.create_entity("IfcRelNests", GlobalId=ifcopenshell.guid.new(),
                        RelatingObject=owner2, RelatedObjects=[q])
        rows, _, _ = port_rows(f,fr,{**NATIVE,"43":{"guid":guid2,"class":"FamilyInstance"}})
        f.create_entity("IfcRelConnectsPorts",GlobalId=ifcopenshell.guid.new(),
                        RelatingPort=p,RelatedPort=q)
        self.assertEqual(len(ifc_edges(f,rows)[0]),1)
        f.create_entity("IfcRelConnectsPorts",GlobalId=ifcopenshell.guid.new(),
                        RelatingPort=q,RelatedPort=p)
        self.assertFalse(ifc_edges(f,rows)[0])


class FrameTests(unittest.TestCase):
    def test_local_composition_and_cycle(self):
        f = ifcopenshell.file(schema="IFC4")
        a = lp(f,coords=(1.,2.,3.))
        b = lp(f,a,coords=(4.,5.,6.))
        np.testing.assert_array_equal(local_matrix(b)[0][:3,3], [5.,7.,9.])
        a.PlacementRelTo = b
        with self.assertRaises(ValueError):
            local_matrix(b)

    def test_no_registration_fit(self):
        native = np.eye(4)
        a = Frame(1.,native.copy(),native.copy(),1,0)
        b = Frame(.001,native.copy(),native.copy(),1,0)
        self.assertTrue(frame_status(a,b,native)["source_frame_comparison_admitted"])
        b.site[0,3] = .015
        verdict = frame_status(a,b,native)
        self.assertFalse(verdict["source_frame_comparison_admitted"])
        self.assertFalse(verdict["registration_fitted"])

    def test_flow_axis_sign_and_unknown(self):
        a,b = np.eye(4),np.diag([1.,-1.,-1.,1.])
        d = direction_metrics(a,b,"SINK","SOURCE")
        self.assertEqual(d["declared_z_difference"],2.)
        self.assertEqual(d["unsigned_z_line_difference"],0.)
        self.assertEqual(d["physical_axis_difference"],0.)
        self.assertIsNone(direction_metrics(a,b,"NOTDEFINED","SOURCE")["physical_axis_difference"])


class NativePoseTests(unittest.TestCase):
    def test_source_pose_must_match_native_owner_graph(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); network=d/"n.json"; network.write_text("{}")
            framefile=d/"f.json"
            row={"element_id":"42","connector_index":0,"instance_body_sha256":"a"*64,
                 "drawn_symbol_id":"17","symbol_body_sha256":"b"*64,
                 "native_centre_internal_feet":[0.,0.,0.],"native_outward_axis":[0.,0.,-1.]}
            v={"source_sha256":"src","network_sha256":sha(network),"saved_release":2025,
               "layout_release":2025,"status":"source_only_coordinate_witness",
               "selected_family_owners":1,"withheld":{},"rows":[row]}
            framefile.write_text(json.dumps(v))
            f,_,_,_,fr=setup()
            ports,_,_=port_rows(f,fr,NATIVE)
            owners={"42":{**NATIVE["42"],"body_sha256":"a"*64}}
            r=source_frame_metrics(framefile,network,"src",2025,owners,{("42",0)},np.eye(4),ports,ports,True)
            self.assertEqual(r["candidate"]["centres"]["within_threshold"],1)
            self.assertEqual(r["candidate"]["flow_normalized_outward_axis"]["within_threshold"],1)
            row["instance_body_sha256"]="c"*64
            framefile.write_text(json.dumps(v))
            with self.assertRaises(ValueError):
                source_frame_metrics(framefile,network,"src",2025,owners,{("42",0)},np.eye(4),ports,ports,True)


class BodyCoverageTests(unittest.TestCase):
    def test_exact_body_leaf_coverage(self):
        check_item_coverage({11,22}, [11,11,22], 3)
        for values in ([11,11,11],[11,22,33],[11,22]):
            with self.assertRaises(ValueError):
                check_item_coverage({11,22},values,3)

    def test_empty_body_refused(self):
        f, owner, _, _, _ = setup()
        with self.assertRaises(ValueError):
            body_leaf_ids(owner)


class OmissionTests(unittest.TestCase):
    def test_only_explicit_reason_not_inferred(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"diagnostics.json"
            p.write_text(json.dumps({"export_decisions":{"entries":[
                {"element_id":43,"stage":"element_skipped","reason":"draws_nothing"}]}}))
            out=omitted_endpoint_evidence(p,{("42",0),("43",0),("43",1),("44",0)},
                                         {("42",0):1},{})
            self.assertEqual(out["native_physical_endpoints_absent_both_ifcs"],3)
            self.assertEqual(out["candidate_only_native_physical_endpoints"],1)
            self.assertEqual(out["candidate_reported_omission_reasons_by_owner_count"],
                             {"element_skipped:draws_nothing":1,"diagnostic_reason_missing_or_ambiguous":1})


class ManifestTests(unittest.TestCase):
    def test_pin_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/"x.rvt"; src.write_bytes(b"x")
            manifest=root/"pins.tsv"
            manifest.write_text(f"file\tx.rvt\t{sha(src)}\t1\n")
            self.assertEqual(pin(src,manifest),sha(src))
            src.write_bytes(b"y")
            with self.assertRaises(ValueError):
                pin(src,manifest)

    def test_native_edge_not_just_claim(self):
        rows=[]
        for eid,other in [("42","43"),("43","42")]:
            uid=U if eid=="42" else U.replace("0000002a","0000002b")
            rows.append({"source":{"element_id":eid,"unique_id":uid,
              "native_record_status":"complete_bounded_graph","indexed_routed_partition":1,
              "actual_source_partition":1,"body_sha256":"a"*64},
              "native_class":"FamilyInstance","ports":[{
                "endpoint":{"element_id":eid,"connector_index":0},
                "source":{"m_nIndex":0,"manager_edge":{}},
                "native_references":[{"native_connection_type":1,"target_element_id_raw":other,
                                      "target_connector_index":0,"ordinal":1}]}]})
        edge={"native_connection_type":1,"endpoints":[{"element_id":"42","connector_index":0},
             {"element_id":"43","connector_index":0}],"a_to_b_reference_ordinals":[1],"b_to_a_reference_ordinals":[1]}
        data={"schema_version":1,"source_sha256":"abc","saved_release":2025,"layout_release":2025,
              "semantics":{"connector_indices":"native Connector.m_nIndex only","geometry_proximity_used":False},
              "counts":{"connectors":2,"reciprocal_connections":1},"owners":rows,"reciprocal_connections":[edge]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"native.json"; p.write_text(json.dumps(data))
            self.assertEqual(len(native_report(p,"abc")[3]),1)
            rows[1]["ports"][0]["native_references"].clear()
            p.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                native_report(p,"abc")


if __name__=="__main__":
    unittest.main()
