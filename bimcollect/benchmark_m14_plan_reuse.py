#!/usr/bin/env python3
"""M14 native schema class-plan reuse A/B study.

Run on the same research executable with the scope enabled/disabled. An
optional exact default binary is used ONLY for artifact comparison. Do not
publish private input labels/digests without approval. No IFC reference file
is needed for byte-identical regression on an unchanged conversion.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
RETAINED_COST = 256_000

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def run(binary, source, folder, enabled, stats, extra):
    folder.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, SOURCE_DATE_EPOCH="946684800")
    env["RVT_PERF_REUSE_NATIVE_PLANS"] = "1" if enabled else "0"
    env["RVT_PERF_PLAN_STATS"] = "1" if stats else "0"
    command = [
        str(binary), str(source), "-o", str(folder / ARTIFACTS[0]),
        "--mode", "geometry", "--revit-property-sets",
        "--diagnostics", str(folder / ARTIFACTS[1]),
        "--takeoff-report", str(folder / ARTIFACTS[2]),
        "--color-report", str(folder / ARTIFACTS[3]),
        "--profile-timings", *extra,
    ]
    with (folder / "cli.log").open("wb") as log:
        start = time.monotonic()
        with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        seconds = time.monotonic() - start
    if proc.returncode:
        raise RuntimeError(f"CLI exited {proc.returncode}; inspect {folder / 'cli.log'}")
    timing = []
    plan = []
    for line in (folder / "cli.log").read_text(encoding="utf8", errors="replace").splitlines():
        if line.startswith("rvt-ifc-profile: "):
            timing.append(json.loads(line.split(": ", 1)[1]))
        if line.startswith("rvt-native-plan-cache: "):
            plan.append(json.loads(line.split(": ", 1)[1]))
    if len(timing) != 1 or len(plan) != int(stats):
        raise RuntimeError("Expected exactly one timing record and one scoped cache record (stats)")
    plan_state = plan[0] if plan else None
    if stats:
        assert plan_state["reuse"] == enabled
        assert plan_state["completed"] <= plan_state["started"]
        if not enabled:
            assert plan_state["warm_passes"] == 0
        if enabled and plan_state["completed"] == plan_state["started"]:
            # No callback/pass failure; ordinary CLI does not re-enter itself.
            assert plan_state["max_cost"] <= RETAINED_COST
    return {
        "wall_seconds": seconds,
        "cpu_seconds": usage.ru_utime + usage.ru_stime,
        "peak_rss_kib": usage.ru_maxrss,
        "artifacts": {name: digest(folder / name) for name in ARTIFACTS},
        "stages_ms": timing[0],
        "plan_state": plan_state,
    }

def main():
    if not hasattr(os, "wait4") or not sys.platform.startswith("linux"):
        raise SystemExit("Run on Linux (wait4 peak RSS is in KiB)")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", required=True, type=Path)
    p.add_argument("--default-binary", type=Path)
    p.add_argument("--out-dir", required=True, type=Path)
    p.add_argument("--repeat", default=3, type=int)
    p.add_argument("--candidate-first", action="store_true")
    p.add_argument("--recover", action="store_true", help="Additionally enable strict prior Qto recovery")
    p.add_argument("--placement", action="store_true", help="Additionally use native set placement")
    p.add_argument("--provenance", action="store_true", help="Additionally record element provenance and decisions")
    p.add_argument("models", type=Path, nargs="+")
    args = p.parse_args()
    assert args.repeat > 0
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    binary = args.binary.resolve()
    default = args.default_binary.resolve() if args.default_binary else None
    extra = (["--recover-quantities"] if args.recover else []) + (
        ["--revit-set-placement"] if args.placement else []) + (
        ["--element-provenance", "--export-decisions"] if args.provenance else [])
    result = {"feature_binary_sha256": digest(binary),
              "default_binary_sha256": digest(default) if default else None,
              "extra_flags": extra, "samples": []}
    for i, model in enumerate(args.models):
        path = model.resolve()
        samples = {"off": [], "on": []}
        default_artifact = run(default, path, out / str(i) / "default", False, False, extra) if default else None
        for j in range(args.repeat):
            choices = [("off", False), ("on", True)]
            if (j + int(args.candidate_first)) % 2:
                choices.reverse()
            for label, enabled in choices:
                row = run(binary, path, out / str(i) / f"{j}-{label}", enabled, True, extra)
                samples[label].append(row)
                expected = (default_artifact or samples["off"][0] if samples["off"] else samples["on"][0])
                if row["artifacts"] != expected["artifacts"]:
                    raise AssertionError(f"Artifact drift: model {i}, trial {j}, {label}")
                print(f"model {i} {j+1}/{args.repeat} {label}: "
                      f"{row['wall_seconds']:.3f}s; {row['cpu_seconds']:.3f}s CPU; "
                      f"{row['plan_state']}", flush=True)
        values = samples["off"] + samples["on"]
        assert len({tuple(s["artifacts"].items()) for s in values}) == 1
        if default_artifact:
            assert all(s["artifacts"] == default_artifact["artifacts"] for s in values)
        metrics = ("wall_seconds", "cpu_seconds", "peak_rss_kib")
        medians = {label: {metric: statistics.median(r[metric] for r in rows)
                           for metric in metrics} for label, rows in samples.items()}
        counts = ("started", "completed", "warm_passes", "plan_constructions", "cache_clears", "max_entries", "max_cost")
        count_sets = {label: {key: sorted(set(r["plan_state"][key] for r in rows))
                             for key in counts} for label, rows in samples.items()}
        pairs = [{k: 100 * (1 - b[k]/a[k]) if a[k] else None for k in metrics}
                 for a, b in zip(samples["off"], samples["on"])]
        row = {"fixture": path.name, "input_bytes": path.stat().st_size, "input_sha256": digest(path),
               "artifact_equality": True, "feature_vs_default_equality": bool(default_artifact),
               "runs": samples, "medians": medians, "count_sets": count_sets,
               "paired_percent_reductions": pairs}
        result["samples"].append(row)
        (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"All {len(result['samples'])} input groups passed the exact artifact gate.", flush=True)
if __name__ == "__main__":
    main()

