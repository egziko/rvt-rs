#!/usr/bin/env python3
import copy
import unittest
from audit_m18_nurbs_source import compare_witness

class IndependentNurbsWitnessTests(unittest.TestCase):
    def setUp(self):
        # Rational degree-one curve, nonuniform weights. Homogeneous points
        # (0,0,0,1) and (6,0,0,3) give x(t)=6t/(1+2t).
        times=[0,1e-6,0.5,1-1e-6,1]
        self.w={
            "degree":1,"knots":[0,0,1,1],
            "homogeneous_control":[[0,0,0,1],[6,0,0,3]],"range":[0,1],
            "raw_degree":1,"raw_knots":[0,0,1,1],"raw_range":[0,1],
            "raw_control_rows":[{"m_Point":[0,0,0],"m_w":1},{"m_Point":[2,0,0],"m_w":3}],
            "samples":[{"t":t,"point":[6*t/(1+2*t),0,0],
                        "derivative":[6/(1+2*t)**2,0,0]} for t in times],
        }
        self.p={"degree":1,"knot_count":4,"control_count":2}
    def result(self,w=None):
        return compare_witness({"witness":self.w if w is None else w},self.p)
    def test_independent_rational_weight_and_derivative(self):
        r=self.result()
        self.assertTrue(r["passed"])
        self.assertTrue(r["raw_control_reconstruction"])
        self.assertEqual(r["samples"],5)
    def test_homogeneous_only_witness_explicitly_not_raw_proof(self):
        w={k:v for k,v in self.w.items() if not k.startswith("raw_")}
        r=self.result(w)
        self.assertTrue(r["passed"])
        self.assertFalse(r["raw_control_reconstruction"])
    def test_altered_point_is_numeric_failure(self):
        w=copy.deepcopy(self.w)
        w["samples"][2]["point"][0]+=0.001
        self.assertFalse(self.result(w)["passed"])
    def test_altered_derivative_is_numeric_failure(self):
        w=copy.deepcopy(self.w)
        w["samples"][2]["derivative"][0]+=0.001
        self.assertFalse(self.result(w)["passed"])
    def test_raw_weight_mismatch_refused(self):
        w=copy.deepcopy(self.w)
        w["raw_control_rows"][1]["m_w"]=2
        with self.assertRaisesRegex(ValueError,"raw stored control conversion drift"):
            self.result(w)
    def test_missing_knot_span_sample_refused(self):
        w=copy.deepcopy(self.w)
        w["samples"].pop(2)
        with self.assertRaisesRegex(ValueError,"sample set"):
            self.result(w)

if __name__=="__main__":
    unittest.main()

