#!/usr/bin/env python3
"""Isolated, fallback-compatible host command for qualified RVT-RS jobs.

Only an explicitly enabled canary with a valid, digest-bound gate decision may
create the requested IFC. This runner is Linux-only; a job cgroup/container
must separately constrain aggregate CPU, RAM, disk and network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import stat
import subprocess
import sys
import tempfile
import time

EPOCH = "946684800"
CHUNK = 1024 * 1024
ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
MAX_POLICY = 16 * CHUNK
MAX_REPORT = 16 * CHUNK
EXIT_ERROR = 1
EXIT_FALLBACK = 2
SHADOW = 3


class Refusal(Exception):
    def __init__(self, reason: str, code: int = EXIT_FALLBACK):
        super().__init__(reason)
        self.reason = reason
        self.code = code


def event(name: str, **fields):
    # Logs consumed by the parent worker must not include client filenames,
    # content, source hashes, paths, or the native subprocess's diagnostic text.
    try:
        # Do not leave failed writes buffered on sys.stdout: a closed parent
        # reader could otherwise cause Python's final flush to exit 120 after
        # an already-committed publication, incorrectly signaling fallback.
        data = memoryview((json.dumps({"schema_version": 1, "provider": "rvt-rs",
                                      "event": name, **fields}, separators=(",", ":")) + "\n").encode("ascii"))
        fd = sys.stdout.fileno()
        while data:
            written = os.write(fd, data)
            if written <= 0:
                break
            data = data[written:]
    except (OSError, ValueError):
        pass


def check_deadline(deadline):
    if time.monotonic() >= deadline:
        raise Refusal("job_timeout")


def sha_hex(value):
    if not re.fullmatch(r"[a-f0-9]{64}", value):
        raise argparse.ArgumentTypeError("expected lowercase SHA-256")
    return value


def positive_bytes(value):
    v = int(value)
    if not 0 < v < (1 << 63):
        raise argparse.ArgumentTypeError("positive byte count required")
    return v


def positive_seconds(value):
    v = float(value)
    if not math.isfinite(v) or v <= 0:
        raise argparse.ArgumentTypeError("positive finite timeout required")
    return v


def stat_signature(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def open_regular(path, bound, reason):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        f = os.fdopen(fd, "rb")
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or not 0 < s.st_size <= bound:
            f.close()
            raise Refusal(reason)
        return f, s
    except OSError:
        raise Refusal(reason) from None


def hash_or_copy(path, bound, deadline, reason, target=None):
    """Hash a stable, nonempty regular file; optionally snapshot bytes."""
    h = hashlib.sha256()
    n = 0
    f, before = open_regular(path, bound, reason)
    with f:
        writer = None
        try:
            if target is not None:
                writer = target.open("xb")
            while True:
                check_deadline(deadline)
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                n += len(chunk)
                if n > bound:
                    raise Refusal(reason)
                h.update(chunk)
                if writer is not None:
                    writer.write(chunk)
            if n != before.st_size or stat_signature(os.fstat(f.fileno())) != stat_signature(before):
                raise Refusal(reason + "_changed")
        finally:
            if writer is not None:
                writer.close()
    if target is not None:
        target.chmod(0o400)
    return h.hexdigest(), n


def read_json_stable(path, bound, deadline, reason):
    f, before = open_regular(path, bound, reason)
    try:
        with f:
            check_deadline(deadline)
            data = f.read(bound + 1)
            if len(data) != before.st_size or stat_signature(os.fstat(f.fileno())) != stat_signature(before):
                raise Refusal(reason + "_changed")
            parsed = json.loads(data, parse_constant=reject_nonfinite,
                                object_pairs_hook=reject_duplicate_keys)
            if not isinstance(parsed, dict):
                raise Refusal(reason)
            return parsed
    except (ValueError, RecursionError):
        raise Refusal(reason) from None


def reject_nonfinite(_):
    raise ValueError("nonfinite JSON")


def reject_duplicate_keys(items):
    out = {}
    for k, v in items:
        if k in out:
            raise ValueError("duplicate JSON key")
        out[k] = v
    return out


def limit_child(max_artifact):
    # No crash dumps containing model data; cap each file. Aggregate disk,
    # memory and CPU are enforced by the outer container/cgroup.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    cap = min(max_artifact, hard) if hard != resource.RLIM_INFINITY else max_artifact
    resource.setrlimit(resource.RLIMIT_FSIZE, (cap, cap))


def wait_child_unreaped(p, timeout):
    """Observe exit without reaping the session leader.

    Reaping before killpg makes its numeric PID/PGID available for reuse,
    risking a signal to an unrelated group on a shared host. Keep the leader
    reserved until all members of its original process group are killed.
    """
    deadline = time.monotonic() + timeout
    while True:
        result = os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        if result is not None:
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(p.args, timeout)
        time.sleep(min(0.015, remaining))


def stop_group(p):
    # An unexpectedly reaped child must not lead to an unsafe signal on a
    # reusable numeric group identifier. The outer cgroup remains required.
    if p.returncode is not None:
        return p.returncode
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        return p.wait(timeout=2)
    except subprocess.TimeoutExpired:
        # Host cgroup is the final containment boundary.
        pass


def run(argv, stage, timeout, deadline, max_artifact, label):
    check_deadline(deadline)
    seconds = min(timeout, deadline - time.monotonic())
    if seconds <= 0:
        raise Refusal("job_timeout")
    # No research flags, LD_PRELOAD, user credentials, PATH configuration,
    # PYTHONPATH or application secrets are inherited by native code.
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
           "TZ": "UTC", "HOME": str(stage), "TMPDIR": str(stage),
           "SOURCE_DATE_EPOCH": EPOCH}
    started = time.monotonic()
    p = None
    try:
        p = subprocess.Popen([str(x) for x in argv], cwd=stage, env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True,
                             preexec_fn=lambda: limit_child(max_artifact))
        wait_child_unreaped(p, seconds)
    except subprocess.TimeoutExpired:
        raise Refusal(label + "_timeout") from None
    except (OSError, subprocess.SubprocessError):
        raise Refusal(label + "_launch_failed", EXIT_ERROR) from None
    finally:
        if p is not None:
            # No forked descendants from a trusted converter/gate should remain.
            # Also ensures a child timeout/cancellation cannot publish later.
            rc = stop_group(p)
    if rc is None:
        raise Refusal(label + "_cleanup_failed")
    event(label + "_finished", duration_ms=round((time.monotonic() - started) * 1000),
          exit_code=rc)
    return rc


FINAL_SIGNALS = {signal.SIGTERM, signal.SIGINT}


class PublicationState:
    """A successful durable link is the host command's commit point.

    Cooperative cancellation before the final publication window must refuse;
    after commit it must not turn a valid, published IFC into a fallback.
    The application still owns user cancellation and result disposal.
    """
    def __init__(self):
        self.committed_bytes: int | None = None
        self.cleanup_warning = False
        self.rollback_failed = False

    def interrupt(self, _signum, _frame):
        if self.committed_bytes is None and not self.rollback_failed:
            raise Refusal("job_cancelled")

    def check_pending(self):
        if signal.sigpending() & FINAL_SIGNALS:
            raise Refusal("job_cancelled")


def ensure_pin(path, expected, deadline, label, max_bytes=4 * 1024**3):
    actual, _ = hash_or_copy(path, max_bytes, deadline, label + "_invalid")
    if actual != expected:
        raise Refusal(label + "_pin_mismatch", EXIT_ERROR)


def artifact_hashes(stage, max_artifact, deadline):
    return {key: hash_or_copy(stage / name, max_artifact, deadline,
                             "artifact_" + key + "_invalid")[0]
            for key, name in zip(("ifc", "diagnostics", "takeoff", "colors"), ARTIFACTS)}


def verify_gate_bindings(report, source_sha, converter_sha, policy_sha, hashes):
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        raise Refusal("gate_report_invalid")
    expected = {"input_sha256": source_sha,
                "converter_sha256": converter_sha,
                "policy_sha256": policy_sha,
                "artifact_sha256": hashes}
    if report.get("bindings") != expected:
        raise Refusal("gate_binding_mismatch")


def refusal_metrics(report):
    # A pinned gate emits machine-safe reason codes. Do not print arbitrary
    # report contents or any source identity/path. Bound count and lengths.
    reasons = report.get("reasons")
    if not isinstance(reasons, list):
        return
    codes = [x for x in reasons[:32] if isinstance(x, str)
             and len(x) <= 96 and re.fullmatch(r"[a-zA-Z0-9_:.]+", x)]
    event("gate_refusal", reason_codes=codes, reason_count=len(reasons))


def rollback_publication(target: Path, owned_inode):
    # Trusted per-job directory is required; no atomic compare-and-unlink
    # syscall exists. Never knowingly unlink a replacement by another writer.
    try:
        actual = target.lstat()
        if (actual.st_dev, actual.st_ino) == owned_inode:
            target.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        raise Refusal("publish_rollback_failed", EXIT_ERROR) from None


def publish(source: Path, target: Path, publication: PublicationState, deadline):
    # Same-filesystem hard link performs a no-replace atomic publication.
    # Block cancellation until the durable link has committed or any failed
    # publication is rolled back. A signal after the last pre-link checkpoint
    # is handled as commit-window cancellation: successful commit wins.
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, FINAL_SIGNALS)
    owned_inode = None
    linked = False
    try:
        with source.open("rb") as f:
            s = os.fstat(f.fileno())
            owned_inode = (s.st_dev, s.st_ino)
            os.fsync(f.fileno())
        check_deadline(deadline)
        publication.check_pending()
        os.link(source, target, follow_symlinks=False)
        linked = True
        dfd = os.open(target.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        # This state is set before restoring the signal mask. Any pending or
        # later SIGINT/SIGTERM will then be harmless, including during stage
        # cleanup, terminal event emission and process exit.
        publication.committed_bytes = s.st_size
    except (OSError, Refusal) as exc:
        if linked:
            try:
                rollback_publication(target, owned_inode)
            except Refusal:
                # Preserve the fatal rollback diagnostic even if cancellation
                # was pending; the supervisor must quarantine the job dir.
                publication.rollback_failed = True
                raise
        if isinstance(exc, Refusal):
            raise
        raise Refusal("publish_failed", EXIT_ERROR) from None
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def convert(args, publication):
    deadline = time.monotonic() + args.job_timeout_seconds
    if sys.platform != "linux":
        raise Refusal("linux_required", EXIT_ERROR)
    if args.input.suffix.lower() != ".rvt" or args.output.suffix.lower() != ".ifc":
        raise Refusal("unsupported_file_type")
    if os.path.lexists(args.output):
        raise Refusal("output_already_exists", EXIT_ERROR)
    # Operator paths belong to the pinned read-only worker image or mount.
    binary = args.converter.resolve(strict=True)
    gate = args.gate.resolve(strict=True)
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise Refusal("converter_not_executable", EXIT_ERROR)
    ensure_pin(binary, args.converter_sha256, deadline, "converter")
    ensure_pin(gate, args.gate_sha256, deadline, "gate", MAX_POLICY)
    parent = args.output.parent.resolve(strict=True)
    output = parent / args.output.name
    # Caller-specific job directory is trusted, but never permit an accidental
    # overwrite (including a concurrent writer) at the publication boundary.
    with tempfile.TemporaryDirectory(prefix=".rvt-rs-", dir=parent,
                                     ignore_cleanup_errors=True) as stage_name:
        stage = Path(stage_name)
        staged_input = stage / "input.rvt"
        staged_policy = stage / "policy.json"
        source_sha, source_size = hash_or_copy(args.input, args.max_input_bytes,
                                              deadline, "input_invalid", target=staged_input)
        policy_sha, _ = hash_or_copy(args.policy, MAX_POLICY, deadline, "policy_invalid",
                                     target=staged_policy)
        if policy_sha != args.policy_sha256:
            raise Refusal("policy_pin_mismatch", EXIT_ERROR)
        event("started", input_bytes=source_size, shadow=not args.admit_qualified)
        if args.admit_qualified:
            # Exact-file canary: avoid spending a conversion and validation
            # budget on a source the pinned policy cannot admit. Shadow stays
            # deliberately capable of measuring unqualified inputs. The full
            # acceptance gate remains mandatory for every publication.
            preflight = read_json_stable(staged_policy, MAX_POLICY, deadline, "policy_preflight_invalid")
            if (type(preflight.get("schema_version")) is not int or preflight["schema_version"] != 1
                    or preflight.get("converter_sha256") != args.converter_sha256
                    or not isinstance(preflight.get("qualified_sources"), dict)):
                raise Refusal("policy_preflight_invalid", EXIT_ERROR)
            if source_sha not in preflight["qualified_sources"]:
                raise Refusal("source_not_qualified")
        convert_argv = [binary, "input.rvt", "-o", ARTIFACTS[0],
                        "--mode", "geometry", "--revit-property-sets",
                        "--diagnostics", ARTIFACTS[1], "--takeoff-report", ARTIFACTS[2],
                        "--recover-quantities", "--color-report", ARTIFACTS[3],
                        "--element-provenance", "--export-decisions"]
        if run(convert_argv, stage, args.converter_timeout_seconds, deadline,
               args.max_artifact_bytes, "converter") != 0:
            raise Refusal("converter_failed")
        ensure_pin(binary, args.converter_sha256, deadline, "converter")
        if hash_or_copy(staged_input, args.max_input_bytes, deadline, "input_invalid")[0] != source_sha:
            raise Refusal("input_changed")
        hashes = artifact_hashes(stage, args.max_artifact_bytes, deadline)
        gate_report = stage / "gate.json"
        gate_argv = [sys.executable, "-I", gate, "--ifc", ARTIFACTS[0],
                     "--diagnostics", ARTIFACTS[1], "--takeoff", ARTIFACTS[2],
                     "--colors", ARTIFACTS[3], "--policy", staged_policy.name,
                     "--report", gate_report.name, "--input", staged_input.name,
                     "--converter-sha256", args.converter_sha256]
        rc = run(gate_argv, stage, args.gate_timeout_seconds, deadline,
                 args.max_artifact_bytes, "gate")
        if rc not in (0, 2):
            raise Refusal("gate_failed")
        if rc == 2 and not gate_report.exists():
            raise Refusal("gate_refused")
        report = read_json_stable(gate_report, MAX_REPORT, deadline, "gate_report_invalid")
        verify_gate_bindings(report, source_sha, args.converter_sha256, policy_sha, hashes)
        if rc == 2:
            if report.get("status") == "fallback" and report.get("admitted") is False:
                refusal_metrics(report)
            raise Refusal("gate_refused")
        if report.get("status") != "admitted" or report.get("admitted") is not True:
            raise Refusal("gate_not_admitted")
        ensure_pin(gate, args.gate_sha256, deadline, "gate", MAX_POLICY)
        if artifact_hashes(stage, args.max_artifact_bytes, deadline) != hashes:
            raise Refusal("artifacts_changed_after_gate")
        if hash_or_copy(staged_policy, MAX_POLICY, deadline, "policy_invalid")[0] != policy_sha:
            raise Refusal("policy_changed")
        if hash_or_copy(staged_input, args.max_input_bytes, deadline, "input_invalid")[0] != source_sha:
            raise Refusal("input_changed")
        check_deadline(deadline)
        if not args.admit_qualified:
            event("shadow_admitted", output_bytes=(stage / ARTIFACTS[0]).stat().st_size)
            return SHADOW
        publish(stage / ARTIFACTS[0], output, publication, deadline)
    # TemporaryDirectory may suppress some cleanup errors by design. Surface
    # any observed remaining stage without falsely reporting fallback.
    publication.cleanup_warning = os.path.lexists(stage)
    return 0


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--converter", required=True, type=Path)
    p.add_argument("--converter-sha256", required=True, type=sha_hex)
    p.add_argument("--gate", required=True, type=Path)
    p.add_argument("--gate-sha256", required=True, type=sha_hex)
    p.add_argument("--policy", required=True, type=Path)
    p.add_argument("--policy-sha256", required=True, type=sha_hex)
    p.add_argument("--admit-qualified", action="store_true",
                   help="explicitly enable publication of exact qualified inputs; default is shadow")
    p.add_argument("--max-input-bytes", type=positive_bytes, default=1024**3)
    p.add_argument("--max-artifact-bytes", type=positive_bytes, default=2 * 1024**3)
    p.add_argument("--converter-timeout-seconds", type=positive_seconds, default=600)
    p.add_argument("--gate-timeout-seconds", type=positive_seconds, default=180)
    p.add_argument("--job-timeout-seconds", type=positive_seconds, default=900)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    publication = PublicationState()
    signal.signal(signal.SIGTERM, publication.interrupt)
    signal.signal(signal.SIGINT, publication.interrupt)
    started = time.monotonic()
    try:
        rc = convert(args, publication)
    except Exception as exc:
        if publication.committed_bytes is None:
            if not isinstance(exc, (Refusal, OSError, ValueError, RuntimeError, RecursionError)):
                raise
            reason, code = (exc.reason, exc.code) if isinstance(exc, Refusal) else ("host_error", EXIT_ERROR)
            event("not_admitted", reason=reason, code=code,
                  duration_ms=round((time.monotonic() - started) * 1000))
            return code
        # Admission is already durable. Do not tell the parent to start an
        # incumbent conversion merely because stage teardown failed. The
        # parent owns cleanup of the entire isolated job directory.
        publication.cleanup_warning = True
        rc = 0
    if publication.committed_bytes is not None:
        fields = {"output_bytes": publication.committed_bytes}
        if publication.cleanup_warning:
            fields["cleanup_warning"] = True
        event("admitted", **fields)
    return rc


if __name__ == "__main__":
    sys.exit(main())

