import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import benchmark_m20_review_cache as b


class CacheBenchmarkTests(unittest.TestCase):
    def test_environment_isolated(self):
        with patch.dict(os.environ, {"RVT_FOO": "1", b.CONTROL: "1", "PATH": "/bin", "SOURCE_DATE_EPOCH": "5"}, clear=True):
            self.assertEqual(b.child_env("cached"), {"PATH":"/bin", "SOURCE_DATE_EPOCH":"946684800"})
            self.assertEqual(b.child_env("uncached")[b.CONTROL], "1")
            with self.assertRaises(ValueError):
                b.child_env("unknown")

    def test_exact_artifact_mismatch_rejected(self):
        self.assertEqual(b.expect_exact([("a",1),("a",1)]), ("a",1))
        with self.assertRaises(ValueError):
            b.expect_exact([("a",1),("a",2)])
        with self.assertRaises(ValueError):
            b.expect_exact([{"model.ifc":"a"}], {"model.ifc":"b"})

    def test_paired_summary_not_ratio_of_unpaired_timings(self):
        s=b.paired_summary([{"cached":{"wall_seconds":2}, "uncached":{"wall_seconds":4}},
                            {"cached":{"wall_seconds":1}, "uncached":{"wall_seconds":5}},
                            {"cached":{"wall_seconds":3}, "uncached":{"wall_seconds":6}}])
        self.assertEqual(s["cached_wall_seconds_median"],2)
        self.assertEqual(s["uncached_wall_seconds_median"],5)
        self.assertEqual(s["median_paired_speedup_uncached_over_cached"],2)
        self.assertEqual(s["median_paired_wall_reduction_percent"],50)

    def test_actual_probe_order_exact_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            probe=folder/"probe.sh"
            probe.write_text("#!/bin/sh\nprintf 'native source witness\\n'\n")
            probe.chmod(0o755)
            r=b.run_probe(probe,folder/"unused.rvt",folder,3,drop_raw=True)
            self.assertEqual([p["order"] for p in r["pairs"]],
                [["cached","uncached"],["uncached","cached"],["cached","uncached"]])
            self.assertTrue(r["all_probe_runs_byte_identical"])
            self.assertFalse(list(folder.glob("*.jsonl")))

    def test_actual_probe_changed_cache_output_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            probe=folder/"probe.sh"
            probe.write_text("#!/bin/sh\nprintf '%s\\n' \"$RVT_M20_REVIEW_NO_CACHE\"\n")
            probe.chmod(0o755)
            with self.assertRaises(ValueError):
                b.run_probe(probe,folder/"unused.rvt",folder,1)


if __name__ == "__main__":
    unittest.main()
