"""Tiny synthetic STEP envelope and real-checker production admission tests."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

import ifcopenshell

import test_acceptance_gate as gate_fixture
from rvt_ifc_quality import audit, step_preflight, StepEnvelopeError

TERMINAL="END-ISO-10303-21;"
LAST="ENDSEC;\n"+TERMINAL

class StrictStepTests(unittest.TestCase):
    def setUp(self):
        self.fixture=gate_fixture.GateTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.path=self.fixture.paths["ifc"]
        self.valid=self.path.read_text()
        self.checker=Path(__file__).resolve().parents[1] / "rvt_ifc_quality.py"

    def quality_cli(self):
        r=subprocess.run([sys.executable,str(self.checker),str(self.path),"--validate-schema"],
                         capture_output=True,text=True,timeout=20)
        return r.returncode,json.loads(r.stdout)

    def test_legal_quotes_comments_and_reference_spacing(self):
        # Strings containing semicolons/STEP markers and doubled apostrophes,
        # plus comment tokens hiding apparent references and definitions.
        t=self.valid
        t=t.replace("'Test'","'test; ENDSEC; #999; ''quoted'' /*text*/'")
        t=t.replace("#1=","#1 /* comment #999 = X(); */ =")
        t=t.replace("DATA;","DATA;\n/* #999=FAKE(); ENDSEC; */",1)
        self.path.write_text(t+"\n/* trailing closed comment #666 */\n")
        self.assertEqual(self.quality_cli()[0],0)
        self.fixture.qualify()
        self.assertTrue(self.fixture.gate()["admitted"])

    def test_legal_utf8_and_step_escape(self):
        for name in ("CAFÉ", r"CAF\X2\00C9\X0"+"\\"):
            with self.subTest(name=name):
                self.path.write_text(self.valid.replace("'Test'", "'" + name + "'"), encoding="utf-8")
                self.assertEqual(self.quality_cli()[0],0)
                self.fixture.qualify()
                self.assertTrue(self.fixture.gate()["admitted"])

    def test_supported_lexical_parameter_forms(self):
        # Lexical-only fixture deliberately not an EXPRESS type/arity claim.
        other = """#999=IFCEXAMPLE((),(1,+2,-3.,4.E-2,5.e+3),
        .ENUM_VALUE.,$,*,IFCLENGTHMEASURE(1.),'it''s OK',"0A",
        #1, /* ignored #666 */ IFCLABEL /* comment */ ('text'));"""
        self.path.write_text(self.valid.replace(LAST,other+"\n"+LAST))
        self.assertIn(999,step_preflight(self.path,100000)[0])

    def test_captures_lexical_refusal_before_ifcopenshell(self):
        # Inject invalid separators into the coordinate list actually used
        # by the positive fixture's wall body, not just an orphan record.
        pointlist = re.search(r"(IFCCARTESIANPOINTLIST3D\(\(\([^)]*)\)", self.valid)
        self.assertIsNotNone(pointlist)
        used = pointlist.group()
        # Header structure is data required by the native parser even before
        # schema checks. In particular FILE_SCHEMA() previously SIGSEGV'd.
        def header(name, replacement):
            return re.sub(r"^"+name+r"\([^\n]*\);$",replacement,self.valid,count=1,flags=re.M)
        cases={
            "missing_footer":self.valid.replace(TERMINAL,""),
            "missing_endsec":self.valid.replace(LAST,TERMINAL),
            "trailing_text":self.valid+"trailing text;",
            "trailing_comment_unclosed":self.valid+"/*unclosed",
            "trailing_endsec":self.valid+"ENDSEC;",
            "post_terminal_entity":self.valid+"#999=IFCCARTESIANPOINT((1.,2.,3.));",
            "duplicate":self.valid.replace(LAST,"#1=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);\n"+LAST),
            "numeric_alias_duplicate":self.valid.replace(LAST,"#0001=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);\n"+LAST),
            "dangling":self.valid.replace(LAST,"#999=IFCPOLYLINE((#123456,#123457));\n"+LAST),
            "missing_header":self.valid.replace("HEADER;",""),
            "duplicate_header_schema":self.valid.replace("DATA;","DATA;",1).replace("ENDSEC;","FILE_SCHEMA(('IFC4'));\nENDSEC;",1),
            "multiple_data":self.valid.replace(LAST,"ENDSEC;\nDATA;\n#999=IFCCARTESIANPOINT((1.,2.,3.));\n"+LAST),
            "truncated_record":self.valid.replace(LAST,"#999=IFCCARTESIANPOINT((1.,2.,3.);\n"+LAST),
            "unterminated_literal":self.valid.replace(LAST,"#999=IFCLABEL('unterminated);\n"+LAST),
            "negative_id":self.valid.replace("#1=","#-1=",1),
            "oversized_id":self.valid.replace(LAST,"#2147483648=IFCCARTESIANPOINT((1.,2.,3.));\n"+LAST),
            "nested_definition":self.valid.replace(LAST,"#999=IFCCARTESIANPOINT((#888=3.,2.,3.));\n"+LAST),
            "parameterized_data":self.valid.replace("DATA;","DATA('x');",1),
            "empty_schema":header("FILE_SCHEMA","FILE_SCHEMA();"),
            "empty_schema_aggregate":header("FILE_SCHEMA","FILE_SCHEMA(());"),
            "schema_scalar":header("FILE_SCHEMA","FILE_SCHEMA('IFC4');"),
            "schema_number":header("FILE_SCHEMA","FILE_SCHEMA((1));"),
            "schema_empty_name":header("FILE_SCHEMA","FILE_SCHEMA((''));"),
            "schema_multiple":header("FILE_SCHEMA","FILE_SCHEMA(('IFC4','IFC2X3'));"),
            "schema_unknown":header("FILE_SCHEMA","FILE_SCHEMA(('IFC_FAKE'));"),
            "file_name_trailing_comma":header("FILE_NAME","FILE_NAME('','',(''),(''),'','','',);"),
            "file_name_empty":header("FILE_NAME","FILE_NAME();"),
            "file_name_wrong_author_type":header("FILE_NAME","FILE_NAME('','','',(''),'','','');"),
            "file_name_empty_author_list":header("FILE_NAME","FILE_NAME('','',(),(''),'','','');"),
            "file_name_number":header("FILE_NAME","FILE_NAME(1,'',(''),(''),'','','');"),
            "description_empty":header("FILE_DESCRIPTION","FILE_DESCRIPTION();"),
            "description_nonstring":header("FILE_DESCRIPTION","FILE_DESCRIPTION((1),'2;1');"),
            "description_wrong_level":header("FILE_DESCRIPTION","FILE_DESCRIPTION((''),1);"),
            "unexpected_header_extension":self.valid.replace("ENDSEC;","FILE_POPULATION('x','y',());\nENDSEC;",1),
            "invalid_utf8":self.valid.encode().replace(b"'Test'",b"'bad\xff'"),
            "orphan_tuple_junk":self.valid.replace(LAST,"#999=IFCCARTESIANPOINT((1.,2.,3.)junk);\n"+LAST),
            "orphan_tuple_trailing_comma":self.valid.replace(LAST,"#999=IFCCARTESIANPOINT((1.,2.,3.,));\n"+LAST),
            "used_tuple_junk":self.valid.replace(used,used+"junk",1),
            "used_tuple_trailing_comma":self.valid.replace(used,used[:-1]+",)",1),
            "used_tuple_double_comma":self.valid.replace(used,used.replace(",",",,",1),1),
            "bare_identifier":self.valid.replace(LAST,"#999=IFCLABEL(bare);\n"+LAST),
            "typed_zero_values":self.valid.replace(LAST,"#999=IFCEXAMPLE(IFCLENGTHMEASURE());\n"+LAST),
            "typed_multiple_values":self.valid.replace(LAST,"#999=IFCEXAMPLE(IFCLENGTHMEASURE(1.,2.));\n"+LAST),
            "malformed_number":self.valid.replace(LAST,"#999=IFCCARTESIANPOINT((1.E+,2.,3.));\n"+LAST),
            "unterminated_enum":self.valid.replace(LAST,"#999=IFCEXAMPLE(.ENUM);\n"+LAST),
            "missing_separator":self.valid.replace(LAST,"#999=IFCEXAMPLE('a' 1.);\n"+LAST),
        }
        for label,content in cases.items():
            with self.subTest(label=label):
                self.path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
                with patch.object(ifcopenshell,"open",side_effect=AssertionError("native parser must not run")):
                    with self.assertRaises(StepEnvelopeError): audit(self.path)
                    self.fixture.qualify()
                    with self.assertRaises(StepEnvelopeError): self.fixture.gate()
                rc,report=self.quality_cli()
                self.assertEqual(rc,1)
                self.assertEqual(report["status"],"input_error")
                self.assertIn("step_preflight_error",report)
                result=self.fixture.cli(self.fixture.root/(label+".json"))
                gate_report=json.loads((self.fixture.root/(label+".json")).read_text())
                self.assertEqual(result.returncode,1)
                self.assertFalse(gate_report["admitted"])
                self.assertEqual(gate_report["step_preflight_error"],report["step_preflight_error"])

    def test_header_profile_and_budgets(self):
        for schema in ("IFC2X3","IFC4","IFC4X3","IFC4X3_ADD1","IFC4X3_ADD2"):
            with self.subTest(schema=schema):
                self.path.write_text(self.valid.replace("FILE_SCHEMA(('IFC4'));","FILE_SCHEMA((/* comment */ '"+schema+"'));"))
                self.assertTrue(step_preflight(self.path,100000)[0])
        self.path.write_text(self.valid)
        with patch("rvt_ifc_quality._STEP_MAX_HEADER_BYTES",10):
            with self.assertRaisesRegex(StepEnvelopeError,"step_header_budget"):
                step_preflight(self.path,100000)
        self.path.write_text(re.sub(r"^FILE_DESCRIPTION\([^\n]*\);$","FILE_DESCRIPTION(('a','b'),'2;1');",self.valid,count=1,flags=re.M))
        with patch("rvt_ifc_quality._STEP_MAX_HEADER_STRINGS",1):
            with self.assertRaisesRegex(StepEnvelopeError,"step_header_budget"):
                step_preflight(self.path,100000)

    def test_local_id_and_nesting_caps(self):
        self.path.write_text(self.valid)
        with patch("rvt_ifc_quality._STEP_MAX_LOCAL_IDS",1):
            with self.assertRaisesRegex(StepEnvelopeError,"step_identity_budget"):
                step_preflight(self.path,100000)
        t=self.valid.replace(LAST,"#999=IFCCARTESIANPOINT("+"("*257+"1."+")"*257+");\n"+LAST)
        self.path.write_text(t)
        with self.assertRaisesRegex(StepEnvelopeError,"step_nesting_budget"):
            step_preflight(self.path,100000)

    def test_budget_explicitly_not_scanned_and_gate_refuses(self):
        self.assertIsNone(step_preflight(self.path,1))
        r=audit(self.path,max_step_bytes=1)
        self.assertEqual(r["step_reference_check"]["status"],"not_scanned_byte_budget")
        self.assertEqual(r["status"],"pass_with_warnings")
        self.fixture.p["limits"]["max_step_bytes"]=1
        self.fixture.qualify()
        with patch.object(ifcopenshell,"open",side_effect=AssertionError("native parser must not run")):
            with self.assertRaisesRegex(ValueError,"artifact_type_or_size"): self.fixture.gate()

if __name__=="__main__":
    unittest.main()
