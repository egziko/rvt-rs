"""CLI integration tests: the fake subprocesses are protocol doubles, not RVT/IFC validators."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

HOST = Path(__file__).with_name("host_convert.py").resolve()
FAKE_CONVERTER = """#!/usr/bin/python3
import os, pathlib, sys, time, subprocess
args = sys.argv[1:]
assert args == ["input.rvt", "-o", "model.ifc", "--mode", "geometry",
 "--revit-property-sets", "--diagnostics", "diagnostics.json",
 "--takeoff-report", "takeoff.json", "--recover-quantities",
 "--color-report", "colors.json", "--element-provenance", "--export-decisions"], args
assert os.environ.get("SOURCE_DATE_EPOCH") == "946684800"
assert "RVT_M20_REVIEW_NO_CACHE" not in os.environ
assert "AWS_SECRET_ACCESS_KEY" not in os.environ
mode = pathlib.Path("input.rvt").read_text()
if mode in ("group_child", "timeout_group_child"):
 subprocess.Popen([sys.executable, "-c", "import pathlib,sys,time;time.sleep(0.8);pathlib.Path(sys.argv[1]).write_text('late')", str(pathlib.Path.cwd().parent / 'delayed-child.sentinel')])
if mode in ("timeout", "timeout_group_child"):
 time.sleep(10)
if mode == "crash":
 sys.exit(139)
if mode == "missing":
 sys.exit(0)
for name in ["model.ifc", "diagnostics.json", "takeoff.json", "colors.json"]:
 pathlib.Path(name).write_text("fake-" + name)
if mode == "empty":
 pathlib.Path("model.ifc").write_bytes(b"")
if mode == "symlink_artifact":
 pathlib.Path("model.ifc").unlink()
 pathlib.Path("model.ifc").symlink_to("input.rvt")
if mode == "mutate_source":
 pathlib.Path("input.rvt").chmod(0o600)
 pathlib.Path("input.rvt").write_text("modified")
"""

FAKE_GATE = """import argparse, hashlib, json, pathlib, sys, time
p = argparse.ArgumentParser()
for f in ("ifc", "diagnostics", "takeoff", "colors", "policy", "report", "input", "converter-sha256"):
 p.add_argument("--" + f, required=True)
a = p.parse_args()
def sha(p):
 return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
mode = pathlib.Path(a.input).read_text()
if mode == "gate_timeout":
 time.sleep(10)
if mode == "gate_refused":
 sys.exit(2)
if mode == "gate_no_report":
 sys.exit(0)
r = {"schema_version": 1, "status": "admitted", "admitted": True,
 "bindings": {"policy_sha256": sha(a.policy), "input_sha256": sha(a.input),
 "converter_sha256": a.converter_sha256, "artifact_sha256":
 {k: sha(getattr(a,k)) for k in ("ifc","diagnostics","takeoff","colors")}}}
if mode == "gate_false":
 r["admitted"] = False
if mode == "gate_bad_hash":
 r["bindings"]["artifact_sha256"]["ifc"] = "0"*64
if mode == "gate_mutate_ifc":
 pathlib.Path(a.ifc).write_text("changed after report calculation")
if mode == "gate_mutate_policy":
 pathlib.Path(a.policy).chmod(0o600)
 pathlib.Path(a.policy).write_text("{}changed")
if mode == "gate_badjson":
 pathlib.Path(a.report).write_text('{"admitted":true,"admitted":false}')
elif mode == "gate_symlink":
 pathlib.Path(a.report).symlink_to(a.policy)
else:
 pathlib.Path(a.report).write_text(json.dumps(r))
"""


# Deterministic test-only hook driver in a child process. It runs the actual
# wrapper main(), original converter/gate doubles, and real publication
# syscalls, injecting signals or IO failures at precise boundaries. Nothing
# about this driver is exposed as a production wrapper flag or environment.
FAULT_DRIVER = r"""
import importlib.util, os, pathlib, signal, stat, sys, tempfile
wrapper, fault = sys.argv[1:3]
sys.argv = [wrapper] + sys.argv[3:]
out = pathlib.Path(sys.argv[sys.argv.index("--output") + 1])
spec = importlib.util.spec_from_file_location("host_under_test", wrapper)
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)
fsync, link, cleanup = os.fsync, os.link, tempfile.TemporaryDirectory.cleanup
unlink = pathlib.Path.unlink

def close_event_reader():
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    os.dup2(write_fd, sys.stdout.fileno())
    os.close(write_fd)

def fsync_hook(fd):
    if fault == "before_link_cancel" and stat.S_ISREG(os.fstat(fd).st_mode):
        fsync(fd)
        signal.raise_signal(signal.SIGTERM)
        return
    if fault in ("directory_fsync_error", "foreign_replacement", "rollback_denied") and stat.S_ISDIR(os.fstat(fd).st_mode):
        if fault == "foreign_replacement":
            out.unlink()
            out.write_text("other writer")
        raise OSError("synthetic directory fsync failure")
    return fsync(fd)

def link_hook(src, dst, *args, **kwargs):
    if fault == "concurrent_existing":
        out.write_text("other writer")
    result = link(src, dst, *args, **kwargs)
    if fault == "commit_window_cancel":
        signal.raise_signal(signal.SIGTERM)
    return result

def cleanup_hook(directory):
    if out.exists() and fault == "cleanup_cancel":
        signal.raise_signal(signal.SIGTERM)
        signal.raise_signal(signal.SIGINT)
    if out.exists() and fault == "closed_stdout_after_commit":
        close_event_reader()
    cleanup(directory)
    if out.exists() and fault == "cleanup_error":
        raise OSError("synthetic cleanup failure after commit")

def unlink_hook(path, *args, **kwargs):
    if fault == "rollback_denied" and path == out:
        raise OSError("synthetic unlink failure")
    return unlink(path, *args, **kwargs)

os.fsync, os.link, tempfile.TemporaryDirectory.cleanup = fsync_hook, link_hook, cleanup_hook
pathlib.Path.unlink = unlink_hook
if fault == "closed_stdout_before_commit":
    close_event_reader()
sys.exit(host.main())
"""


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class HostConvert(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rvt-host-test-")
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.exe = self.d / "trusted converter"
        self.exe.write_text(FAKE_CONVERTER)
        self.exe.chmod(0o700)
        self.gate = self.d / "trusted gate.py"
        self.gate.write_text(FAKE_GATE)
        self.policy = self.d / "policy.json"
        self.policy.write_text('{"policy":"fake"}')
        # Quoting regressions: no shell expansion or interpolation allowed.
        self.src = self.d / "client's model; echo BAD.rvt"
        self.out = self.d / "result 'with spaces';.ifc"

    def call(self, mode="ok", admit=True, extra=(), input_path=None, write_input=True,
             converter_pin=None, gate_pin=None, policy_pin=None, qualify=True,
             fault=None, foreign_output=False):
        if write_input:
            self.src.write_text(mode)
        # The synthetic gate protocol double accepts this synthetic record.
        # The real gate independently requires all exact artifact pins and
        # independently approved reference qualification.
        self.policy.write_text(json.dumps({"schema_version":1, "converter_sha256":sha(self.exe),
                               "qualified_sources":{sha(self.src):{}} if qualify else {}}))
        args = [sys.executable, str(HOST), "--input", str(input_path or self.src),
                "--output", str(self.out), "--converter", str(self.exe),
                "--converter-sha256", converter_pin or sha(self.exe), "--gate", str(self.gate),
                "--gate-sha256", gate_pin or sha(self.gate), "--policy", str(self.policy),
                "--policy-sha256", policy_pin or sha(self.policy)]
        if admit:
            args.append("--admit-qualified")
        args.extend(extra)
        if fault:
            args = [sys.executable, "-c", FAULT_DRIVER, str(HOST), fault] + args[2:]
        env = dict(os.environ, RVT_M20_REVIEW_NO_CACHE="1",
                   AWS_SECRET_ACCESS_KEY="synthetic-secret-not-real",
                   SOURCE_DATE_EPOCH="999")
        proc = subprocess.run(args, capture_output=True, text=True, timeout=12, env=env)
        if proc.returncode != 0 and not foreign_output:
            # A caller should only see output generated by the final promotion.
            self.assertFalse(self.out.exists(), proc.stdout + proc.stderr)
        self.assertNotIn("synthetic-secret-not-real", proc.stdout + proc.stderr)
        self.assertNotIn(str(self.src), proc.stdout + proc.stderr)
        self.assertNotIn(str(self.out), proc.stdout + proc.stderr)
        self.assertFalse(list(self.d.glob(".rvt-rs-*")), proc.stdout + proc.stderr)
        return proc

    def test_success_qualified_and_atomic(self):
        p = self.call()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.out.read_text(), "fake-model.ifc")
        self.assertIn('"event":"admitted"', p.stdout)

    def test_cancel_before_publication(self):
        p = self.call(fault="before_link_cancel")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn('"reason":"job_cancelled"', p.stdout)
        self.assertNotIn('"event":"admitted"', p.stdout)

    def test_cancellation_in_commit_window_and_cleanup(self):
        for fault in ("commit_window_cancel", "cleanup_cancel"):
            with self.subTest(fault):
                p = self.call(fault=fault)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual(self.out.read_text(), "fake-model.ifc")
                self.assertIn('"event":"admitted"', p.stdout)
                self.assertNotIn('"event":"not_admitted"', p.stdout)
                self.out.unlink()

    def test_cleanup_error_after_commit_is_not_fallback(self):
        p = self.call(fault="cleanup_error")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.out.read_text(), "fake-model.ifc")
        self.assertIn('"event":"admitted"', p.stdout)
        self.assertIn('"cleanup_warning":true', p.stdout)
        self.assertNotIn('"event":"not_admitted"', p.stdout)

    def test_closed_stdout_after_commit_is_not_fallback(self):
        p = self.call(fault="closed_stdout_after_commit")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.out.read_text(), "fake-model.ifc")
        # The reader is gone, so this event cannot be observed; exit status
        # and verified output are authoritative, not delivery of the log.
        self.assertNotIn('"event":"admitted"', p.stdout)
        self.assertNotIn('BrokenPipeError', p.stderr)

    def test_closed_stdout_before_failed_conversion_is_not_success(self):
        p = self.call(mode="crash", fault="closed_stdout_before_commit")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertNotIn('BrokenPipeError', p.stderr)

    def test_directory_fsync_failure_rolls_back_own_link(self):
        p = self.call(fault="directory_fsync_error")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('"reason":"publish_failed"', p.stdout)
        self.assertNotIn('"event":"admitted"', p.stdout)

    def test_rollback_failure_is_fatal_not_admitted(self):
        # A filesystem that denies rollback cannot guarantee absent output.
        # The isolated job must be quarantined, not handed to the incumbent.
        p = self.call(fault="rollback_denied", foreign_output=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('"reason":"publish_rollback_failed"', p.stdout)
        self.assertNotIn('"event":"admitted"', p.stdout)
        self.assertEqual(self.out.read_text(), "fake-model.ifc")

    def test_publication_failure_preserves_foreign_output(self):
        for fault in ("concurrent_existing", "foreign_replacement"):
            with self.subTest(fault):
                p = self.call(fault=fault, foreign_output=True)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn('"reason":"publish_failed"', p.stdout)
                self.assertEqual(self.out.read_text(), "other writer")
                self.assertNotIn('"event":"admitted"', p.stdout)
                self.out.unlink()

    def test_default_shadow(self):
        p = self.call(admit=False)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertIn('"event":"shadow_admitted"', p.stdout)

    def test_unqualified_canary_skips_conversion_shadow_still_runs(self):
        p = self.call("crash", qualify=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn('"reason":"source_not_qualified"', p.stdout)
        self.assertNotIn('"event":"converter_finished"', p.stdout)
        p = self.call("crash", admit=False, qualify=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn('"reason":"converter_failed"', p.stdout)
        self.assertIn('"event":"converter_finished"', p.stdout)

    def test_converter_refusals(self):
        for mode, reason in [("crash", "converter_failed"), ("missing", "artifact_ifc_invalid"),
                             ("empty", "artifact_ifc_invalid"), ("symlink_artifact", "artifact_ifc_invalid"),
                             ("mutate_source", "input_changed")]:
            with self.subTest(mode):
                p = self.call(mode)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(f'"reason":"{reason}"', p.stdout)

    def test_gate_refusals(self):
        cases = [("gate_refused", "gate_refused"), ("gate_no_report", "gate_report_invalid"),
                 ("gate_false", "gate_not_admitted"), ("gate_bad_hash", "gate_binding_mismatch"),
                 ("gate_mutate_ifc", "artifacts_changed_after_gate"),
                 ("gate_mutate_policy", "policy_changed"),
                 ("gate_badjson", "gate_report_invalid"), ("gate_symlink", "gate_report_invalid")]
        for mode, reason in cases:
            with self.subTest(mode):
                p = self.call(mode)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(f'"reason":"{reason}"', p.stdout)

    def test_child_group_cleanup_on_exit_and_timeout(self):
        for mode in ("group_child", "timeout_group_child"):
            with self.subTest(mode):
                p = self.call(mode, extra=("--converter-timeout-seconds", "0.3") if mode.startswith("timeout") else ())
                self.assertEqual(p.returncode, 2 if mode.startswith("timeout") else 0, p.stdout)
                time.sleep(0.95)
                self.assertFalse((self.d / "delayed-child.sentinel").exists())
                if self.out.exists():
                    self.out.unlink()

    def test_timeouts(self):
        for mode, flag, reason in [("timeout", "--converter-timeout-seconds", "converter_timeout"),
            ("gate_timeout", "--gate-timeout-seconds", "gate_timeout")]:
            with self.subTest(mode):
                start = time.monotonic()
                p = self.call(mode, extra=(flag, "0.3"))
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertLess(time.monotonic() - start, 5)
                self.assertIn(f'"reason":"{reason}"', p.stdout)

    def test_pinning(self):
        for key, reason in [("converter_pin", "converter_pin_mismatch"),
                            ("gate_pin", "gate_pin_mismatch"), ("policy_pin", "policy_pin_mismatch")]:
            with self.subTest(key):
                p = self.call(**{key: "0"*64})
                self.assertEqual(p.returncode, 1)
                self.assertIn(f'"reason":"{reason}"', p.stdout)

    def test_bounds(self):
        p = self.call(extra=("--max-input-bytes", "1"))
        self.assertEqual(p.returncode, 2)
        self.assertIn('"reason":"input_invalid"', p.stdout)

    def test_input_symlink_refused(self):
        self.src.write_text("ok")
        link = self.d / "link.rvt"
        link.symlink_to(self.src)
        p = self.call(input_path=link, write_input=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn('"reason":"input_invalid"', p.stdout)

    def test_non_rvt_refused(self):
        nonrvt = self.d / "family.rfa"
        nonrvt.write_text("ok")
        p = self.call(input_path=nonrvt)
        self.assertEqual(p.returncode, 2)
        self.assertIn('"reason":"unsupported_file_type"', p.stdout)

    def test_existing_output_not_overwritten(self):
        self.src.write_text("ok")
        self.out.write_text("previous")
        args = [sys.executable, str(HOST), "--input", str(self.src), "--output", str(self.out),
                "--converter", str(self.exe), "--converter-sha256", sha(self.exe),
                "--gate", str(self.gate), "--gate-sha256", sha(self.gate),
                "--policy", str(self.policy), "--policy-sha256", sha(self.policy), "--admit-qualified"]
        p = subprocess.run(args, capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.out.read_text(), "previous")
        self.assertIn('"reason":"output_already_exists"', p.stdout)


if __name__ == "__main__":
    unittest.main()

