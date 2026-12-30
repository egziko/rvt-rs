#!/usr/bin/env python3
"""Synthetic admission controls for the M18 source switch aggregate."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_m18_hermite_source as audit

def rows(enabled=False, result=None):
    return [
        {"kind":"release","saved":2024,"layout":2024,"hermite_recovery_switch":enabled},
        {"kind":"selection","root":42,"root_sha":"a"*64,"selected":1,
         "primitives":[], "unbounded":0,"diagnostics":["refusal"],
         "collapsed_ruled_profile":False},
        {"kind":"carrier","root":42,"owner":43,"sha":"b"*64,
         "index":3,"class":"Geometry","hidden":False,"filtered":False,
         "finite_transform":True,"unique_within_root":True},
        {"kind":"face","root":42,"owner":43,"carrier":3,"face_index":4,
         "tag":5,"surface":"HermiteSurf","surface_index":6,
         "parts":[] if result else [[10,8]],"refusal":result},
    ]

class SourceAggregateTests(unittest.TestCase):
    def compare(self, a, b):
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit,"TARGETS",{"office":(42,)}), patch.object(audit,"sha256",return_value=audit.SOURCE_PINS["office"]):
            x,y=Path(tmp)/"a.jsonl",Path(tmp)/"b.jsonl"
            for p,r in ((x,a),(y,b)):
                p.write_text("\n".join(json.dumps(obj) for obj in r))
            return audit.pair("office", x, y, Path(tmp)/"unused.rvt")

    def test_actual_switch_gain_is_not_complete_body(self):
        x=rows(False,"unsupported"); y=rows(True,None)
        r=self.compare(x,y)
        self.assertEqual(r["hermite_direct_face_pass_transitions"]["new_pass"],1)
        self.assertEqual(r["counts"]["on"]["roots_without_diagnostics"],0)
        self.assertEqual(r["counts"]["on"]["emitted_primitives"],0)
        self.assertEqual(r["counts"]["on"]["hermite_triangles"],8)

    def test_missing_root_refused(self):
        x=rows(False); y=rows(True)
        with self.assertRaisesRegex(ValueError,"root set"):
            self.compare(x,y[:1])

    def test_duplicate_selection_refused(self):
        x=rows(False); y=rows(True)
        y.append(copy.deepcopy(y[1]))
        with self.assertRaisesRegex(ValueError,"duplicate selection"):
            self.compare(x,y)

    def test_carrier_drift_refused(self):
        x=rows(False); y=rows(True)
        y[2]["sha"]="c"*64
        with self.assertRaisesRegex(ValueError,"carrier selection drift"):
            self.compare(x,y)

    def test_face_drift_refused(self):
        x=rows(False); y=rows(True)
        y[3]["tag"]=6
        with self.assertRaisesRegex(ValueError,"direct face selection drift"):
            self.compare(x,y)

    def test_wrong_switch_refused(self):
        x=rows(False); y=rows(False)
        with self.assertRaisesRegex(ValueError,"wrong probe switch"):
            self.compare(x,y)

    def test_nonvisible_carrier_refused(self):
        x=rows(False); y=rows(True)
        y[2]["hidden"]=True
        with self.assertRaisesRegex(ValueError,"nonvisible"):
            self.compare(x,y)

    def test_repeated_carrier_refused(self):
        x=rows(False); y=rows(True)
        y[2]["unique_within_root"]=False
        with self.assertRaisesRegex(ValueError,"repeated source carrier"):
            self.compare(x,y)

    def test_invalid_primitive_refused(self):
        x=rows(False); y=rows(True)
        y[1]["primitives"]=[{"finite_positions":True,"finite_normals":True,"valid_indices":False}]
        with self.assertRaisesRegex(ValueError,"invalid primitive"):
            self.compare(x,y)

if __name__ == "__main__":
    unittest.main()

