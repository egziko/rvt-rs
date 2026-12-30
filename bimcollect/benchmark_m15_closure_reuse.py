#!/usr/bin/env python3
"""M15 exact singleton-closure reuse A/B benchmark for public RVT fixtures.

Use one identical research binary with the switch on and off. Optional
unpatched binary is a separate correctness check, not a timed comparison.
Run on Linux (wait4 RSS in KiB) while no other heavy jobs are running.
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
METRICS = ("wall_seconds", "cpu_seconds", "peak_rss_kib")
COUNTS = ("candidate_pairs", "retained_pairs", "refused_pairs", "cache_hits",
          "walks_avoided")
MAXIMA = ("max_retained_body_bytes", "max_retained_objects", "max_retained_edges")
BOUNDS = (16 * 1024 * 1024, 250_000, 1_000_000)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(binary, source, folder, enabled, stats, extra):
    folder.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, SOURCE_DATE_EPOCH="946684800",
               RVT_PERF_REUSE_OVERSIZED_CLOSURE="1" if enabled else "0",
               RVT_PERF_CLOSURE_STATS="1" if stats else "0")
    command = [
        str(binary), str(source), "-o", str(folder / ARTIFACTS[0]),
        "--mode", "geometry", "--revit-property-sets",
        "--diagnostics", str(folder / ARTIFACTS[1]),
        "--takeoff-report", str(folder / ARTIFACTS[2]),
        "--color-report", str(folder / ARTIFACTS[3]),
        "--profile-timings", *extra,
    ]
    with (folder / "cli.log").open("wb") as log:
        started = time.monotonic()
        with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        seconds = time.monotonic() - started
    if proc.returncode:
        raise RuntimeError(f"CLI exited {proc.returncode}; inspect {folder / 'cli.log'}")
    timing, passes = [], []
    for line in (folder / "cli.log").read_text(encoding="utf8", errors="replace").splitlines():
        if line.startswith("rvt-ifc-profile: "):
            timing.append(json.loads(line.split(": ", 1)[1]))
        if line.startswith("rvt-native-closure-cache: "):
            passes.append(json.loads(line.split(": ", 1)[1]))
    if len(timing) != 1 or (not stats and passes):
        raise RuntimeError("Expected exactly one CLI timing record and stats only on the feature binary")
    for p in passes:
        assert p["enabled"] == enabled, p
        assert p["cache_hits"] == p["retained_pairs"], p
        assert p["walks_avoided"] >= p["cache_hits"], p
        assert p["retained_pairs"] + p["refused_pairs"] == (p["candidate_pairs"] if enabled else 0), p
        assert all(0 <= p[m] <= bound for m, bound in zip(MAXIMA, BOUNDS)), p
        if not enabled:
            assert all(p[k] == 0 for k in COUNTS if k != "candidate_pairs"), p
        if not p["eligible"] or "--element-provenance" in extra:
            assert p["candidate_pairs"] == p["cache_hits"] == p["walks_avoided"] == 0, p
    totals = {k: sum(p[k] for p in passes) for k in COUNTS}
    totals.update({k: max((p[k] for p in passes), default=0) for k in MAXIMA})
    return {
        "wall_seconds": seconds,
        "cpu_seconds": usage.ru_utime + usage.ru_stime,
        "peak_rss_kib": usage.ru_maxrss,
        "artifacts": {name: digest(folder / name) for name in ARTIFACTS},
        "stages_ms": timing[0],
        "closure_passes": passes,
        "closure_totals": totals,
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
    p.add_argument("--recover", action="store_true")
    p.add_argument("--placement", action="store_true")
    p.add_argument("--provenance", action="store_true")
    p.add_argument("models", type=Path, nargs="+")
    args = p.parse_args()
    if args.repeat < 1:
        p.error("repeat must be positive")
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    binary = args.binary.resolve()
    default = args.default_binary.resolve() if args.default_binary else None
    extras = (["--recover-quantities"] if args.recover else []) + (
        ["--revit-set-placement"] if args.placement else []) + (
        ["--element-provenance", "--export-decisions"] if args.provenance else [])
    result = {"feature_binary_sha256": digest(binary),
              "default_binary_sha256": digest(default) if default else None,
              "extra_flags": extras, "samples": []}
    for i, model in enumerate(args.models):
        path = model.resolve()
        samples = {"off": [], "on": []}
        default_control = run(default, path, out / str(i) / "default", False, False, extras) if default else None
        expected = default_control["artifacts"] if default_control else None
        for j in range(args.repeat):
            choices = [("off", False), ("on", True)]
            if (j + int(args.candidate_first)) % 2:
                choices.reverse()
            for label, enabled in choices:
                row = run(binary, path, out / str(i) / f"{j}-{label}", enabled, True, extras)
                if expected is None:
                    expected = row["artifacts"]
                if row["artifacts"] != expected:
                    raise AssertionError(f"Artifact drift: model {i}, trial {j}, {label}")
                samples[label].append(row)
                print(f"model {i} {j+1}/{args.repeat} {label}: "
                      f"{row['wall_seconds']:.3f}s; {row['cpu_seconds']:.3f}s CPU; "
                      f"{row['closure_totals']}", flush=True)
            off, on = (samples[mode][-1]["closure_passes"] for mode in ("off", "on"))
            assert [(r["eligible"], r["candidate_pairs"]) for r in off] == [
                (r["eligible"], r["candidate_pairs"]) for r in on], "batch candidate schedule changed"
        medians = {label: {metric: statistics.median(r[metric] for r in rows)
                           for metric in METRICS} for label, rows in samples.items()}
        counts = {label: {key: sorted(set(r["closure_totals"][key] for r in rows))
                          for key in (*COUNTS, *MAXIMA)} for label, rows in samples.items()}
        pairs = [{k: 100 * (1 - b[k] / a[k]) if a[k] else None for k in METRICS}
                 for a, b in zip(samples["off"], samples["on"])]
        result["samples"].append(
            {"fixture": path.name, "input_bytes": path.stat().st_size, "input_sha256": digest(path),
             "artifact_equality": True, "feature_vs_default_equality": bool(default_control),
             "default_control": default_control, "runs": samples, "medians": medians,
             "count_sets": counts, "paired_percent_reductions": pairs})
        (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(f"All {len(result['samples'])} input groups passed exact artifacts; "
          "inspect repeats and closure counts before claiming speed.", flush=True)

if __name__ == "__main__":
    main()
