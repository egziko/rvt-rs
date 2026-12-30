"""Conservative owner identity, native fragment and simple RTF contracts."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from copy import deepcopy
import rvt_text_notes as notes


def rtf(body):
    return (b"{\\rtf1\\ansi\\ansicpg1252\\deff0\\nouicompat\\deflang1035"
            b"{\\fonttbl{\\f0\\fnil\\fcharset0 Arial;}}\r\n"
            b"{\\colortbl ;\\red0\\green0\\blue0;}\r\n"
            b"{\\*\\generator Riched20 10.0.19041}\\viewkind4\\uc1 \r\n"
            b"\\pard\\cf1\\fs14 " + body + b"\\par\r\n}\r\n\x00")


def record(id=8,owner=10):
    return {"id":id,"owner_view_id":owner,"unique_id":"revit-uuid","class_name":"TextNote"}


def manifest():
    return {
        "kind":"native-sheet-layout-preview","schema_version":1,"source_release":2020,"layout_release":2020,
        "sheets":[{"sheet_id":10,"viewports":[{"view_id":11,"view_kind":"plan"}]}],
        "owner_inventory":{"not_view_membership_or_printed_annotation":True,
          "source":"rvt-elements --all native owner_view_id",
          "owner_views":{"10":{"records":[record()]},
                         "11":{"records":[record(9,11)]}}},
    }


def observed(native_fragments=True):
    b=rtf(b"abc")
    row={"id":8,"owner_view_id":10,"unique_id":"revit-uuid",
         "status":"observed_native_fragments" if native_fragments else "observed_native_rtf",
         "source":{"channel":102,"class":"TextNote","status":"complete_bounded_graph","body_sha256":"1"*64},
         "native_fragment_field":"TextNote.m_arrTextFragments",
         "native_fragments":[{"m_text":"abc","m_nLengthInRichEditCtrl":3,"m_dwEffects":0,
                              "m_dwMask":0,"m_paragraphNumberingStyle":0,"utf16_length_matches_declared":True}]
                             if native_fragments else [],
         "single_simple_fragment_text":"abc" if native_fragments else None,
         "native_origin_as_stored":[0.,1.,0.],"native_base_vector_as_stored":[1.,0.,0.],
         "native_up_vector_as_stored":[0.,1.,0.],"not_rendered_printed_annotation":True,
         "native_rtf":{"source_field":"TextNote.m_oSavedRtfData -> RtfData.m_arrRtfStream",
            "pointer_offset":99,"pointer_token":4294967295,"target_class_tag":10,
            "target_object_index":1,"byte_count":len(b),"hex":b.hex()}}
    return {"schema_version":1,"source_release":2020,"layout_release":2020,"requested":1,"rows":[row]}


class TextTests(unittest.TestCase):
    def test_exact_owner_and_duplicate_refusal(self):
        m=manifest()
        self.assertEqual([r["id"] for r in notes.requests(m,None)],[8,9])
        self.assertEqual(notes.requests(m,[11])[0]["owner_kind"],"plan")
        for owner in ([10,10],[100]):
            with self.assertRaises(ValueError):notes.requests(m,owner)
        m["owner_inventory"]["owner_views"]["11"]["records"][0]["id"]=8
        with self.assertRaisesRegex(ValueError,"identity mismatch"):notes.requests(m,None)

    def test_exact_simple_rtf(self):
        self.assertEqual(notes.simple_rtf(rtf(b"one\\par\r\ntwo")),"one\ntwo")
        self.assertEqual(notes.simple_rtf(rtf(b"abc ")),"abc ")
        self.assertEqual(notes.simple_rtf(rtf(b"abc\\par\r\n")),"abc\n")

    def test_complex_or_malformed_rtf_never_flattened(self):
        for body in (b"a\\b bold",b"a{group}",b"a\\u1041?",b"a\\'e9",b"a\x00b",b"a\r\nb",b"a\xff"):
            self.assertIsNone(notes.simple_rtf(rtf(body)))
        for raw in (rtf(b"x")[:-1],rtf(b"x")+b"extra",rtf(b"x").replace(b"\\cf1",b"\\cf4"),b"{\\rtf1 crude}"):
            self.assertIsNone(notes.simple_rtf(raw))

    def test_native_fragments_and_rtf_metadata_separate(self):
        m=manifest();sel=notes.requests(m,[10])
        a=notes.verify_result(observed(),sel,m)[0]
        self.assertEqual(a["single_simple_fragment_text"],"abc")
        self.assertEqual(a["simple_ascii_rtf_text_projection"],"abc")
        self.assertTrue(a["rtf_projection_agrees_simple_fragment"])
        b=notes.verify_result(observed(False),sel,m)[0]
        self.assertIsNone(b["single_simple_fragment_text"])
        self.assertEqual(b["simple_ascii_rtf_text_projection"],"abc")
        self.assertIsNone(b["rtf_projection_agrees_simple_fragment"])

    def test_bad_probe_provenance_or_unproven_flattening_refused(self):
        m=manifest();sel=notes.requests(m,[10])
        for change in (
            lambda a:a["rows"][0].update(owner_view_id=11),
            lambda a:a["rows"][0].update(unique_id="other"),
            lambda a:a["rows"][0].update(single_simple_fragment_text="invented"),
            lambda a:a["rows"][0]["native_rtf"].update(source_field="other pointer"),
            lambda a:a["rows"][0]["native_rtf"].update(byte_count=1),
            lambda a:a["rows"][0]["native_rtf"].update(hex="garbled"),
            lambda a:a["rows"][0]["native_fragments"][0].update(m_nLengthInRichEditCtrl=9),
            lambda a:a["rows"].append(deepcopy(a["rows"][0])),
        ):
            a=observed();change(a)
            with self.assertRaises(ValueError):notes.verify_result(a,sel,m)

    def test_refused_record_never_claims_content(self):
        m=manifest(); a=observed()
        a["rows"]=[{"id":8,"owner_view_id":10,"unique_id":"revit-uuid",
                    "status":"refused_current_record_not_emitted"}]
        r=notes.verify_result(a,notes.requests(m,[10]),m)[0]
        self.assertNotIn("native_fragments",r)
        a["rows"][0]["native_fragments"]=["guess"]
        with self.assertRaises(ValueError):notes.verify_result(a,notes.requests(m,[10]),m)


if __name__=="__main__":
    unittest.main()
