import unittest,tempfile,json,os
from pathlib import Path
from rvt_identity_alias import *
DOC="c3bbf02f-efc9-4f5b-8404-7e71002962a6"
RAW="01234567-89ab-cdef-1234-56789abcdef0-000000ab"
G=derived(RAW)
def row(i,raw=RAW):
 return dict(declared=True,current_records=1,current_owner=dict(base_owner_verified=True,source_record_status="element_base",native_class="Fixture",native_unique_id=raw,native_default_ifc_guid=derived(raw),current_partition=1),stored_scan_present=False,stored_owner_records=0)
class AliasTests(unittest.TestCase):
 def test_derive(self):
  self.assertEqual(ifcopenshell.guid.expand(G),"0123456789abcdef123456789abcde5b")
 def test_exact_link(self):
  a,_=source_aliases({1:row(1)},dict(stored_scanner_ok=True))
  self.assertEqual(link_candidate(1,generated(DOC,1),"exporter_generated",DOC,a[1]),"verified_document_seeded_writer_fallback")
  self.assertEqual(link_candidate(1,G,"revit",DOC,a[1]),"verified_native_default")
  self.assertIsNone(link_candidate(1,generated(DOC,2),"exporter_generated",DOC,a[1]))
  self.assertIsNone(link_candidate(1,G,"exporter_generated",DOC,a[1]))
  self.assertIsNone(link_candidate(1,G,"unknown",DOC,a[1]))
 def test_ambiguous_owner_and_default(self):
  r=row(1);r["current_records"]=2
  a,b=source_aliases({1:r},dict(stored_scanner_ok=True));self.assertFalse(a);self.assertEqual(b["current_owner_absent_ambiguous"],1)
  a,b=source_aliases({1:row(1),2:row(2)},dict(stored_scanner_ok=True));self.assertFalse(a);self.assertEqual(b["default_alias_collision"],2)
 def test_stored_witness_and_precedence(self):
  r=row(1);r.update(stored_scan_present=True,stored_owner_records=1,stored_own_ifc_guid=generated(DOC,2))
  a,_=source_aliases({1:r},dict(stored_scanner_ok=True))
  self.assertEqual(a[1]["source_alias_precedence"],"unique_current_stored_own")
  self.assertEqual(link_candidate(1,generated(DOC,2),"revit",DOC,a[1]),"verified_current_stored_own")
  r["stored_own_ifc_guid"]=None;a,_=source_aliases({1:r},dict(stored_scanner_ok=True));self.assertIsNone(a[1]["preferred_source_alias"])
 def test_conflict(self):
  r=row(1);r["legacy_default_ifc_guid"]=generated(DOC,2)
  a,b=source_aliases({1:r},dict(stored_scanner_ok=True));self.assertFalse(a);self.assertEqual(b["legacy_schema_default_conflict"],1)
 def test_private_create_only(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/"o";write_new(p,{"test":1});self.assertEqual(p.stat().st_mode&0o777,0o600)
   with self.assertRaises(FileExistsError):write_new(p,{"test":2})
   self.assertEqual(json.loads(p.read_text()),{"test":1})
 def test_numeric_tag_strict(self):
  for s in ["0","-1","01","4294967296"," 4",4,None]:self.assertIsNone(unique_tag(s))
  self.assertEqual(unique_tag("4294967295"),4294967295)
if __name__=="__main__":unittest.main()
