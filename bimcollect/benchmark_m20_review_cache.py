#!/usr/bin/env python3
"""Bounded, source-pinned M20 native review cache A/B benchmark.

The direct source probe calls the same selected native Rust extraction as
rvt-ifc, without the IFC writer or reference input. Measure complete probe
wall time (source open/hash/graph read, native mesh and JSONL output).
Alternate AB/BA orders; require exact output bytes for every run, not just
similar triangle counts. Raw source arrays and IFCs stay local.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import time

PINS = {
    "office": ("ARK_NordicLCA_Office_Concrete_As-Built.rvt",
               "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906",
               (1448650, 1764626, 1764999, 2318627, 2607190, 2634594, 2634765, 3117816)),
    "housing": ("ARK_NordicLCA_Housing_Concrete_As-Built.rvt",
                "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c",
                (1496176, 1550897, 1566651, 1715502, 1961431, 1974894, 1975382)),
}
ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
CONTROL = "RVT_M20_REVIEW_NO_CACHE"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def exact_source(fixtures, model):
    name, sha, ids = PINS[model]
    p = fixtures / name
    if digest(p) != sha:
        raise ValueError(f"wrong pinned source {model}")
    return p, sha, ids


def child_env(mode):
    # Do not inherit optional research flags, worker overrides or geometry
    # toggles from the invoking shell. Only M20's source-qualified timing
    # control may vary between the identical measured commands.
    env = {k: v for k, v in os.environ.items() if not k.startswith("RVT_")}
    env["SOURCE_DATE_EPOCH"] = "946684800"
    if mode == "uncached":
        env[CONTROL] = "1"
    elif mode != "cached":
        raise ValueError("unknown cache mode")
    return env


def capture(args, stdout, stderr, mode):
    started = time.monotonic_ns()
    with stdout.open("wb") as out, stderr.open("wb") as log:
        subprocess.run(list(map(str, args)), stdout=out, stderr=log,
                       env=child_env(mode), check=True)
    return (time.monotonic_ns() - started) / 1e9


def expect_exact(rows, expected=None):
    first = rows[0]
    if any(r != first for r in rows[1:]) or (expected is not None and first != expected):
        raise ValueError("cache on/off exact artifact parity failed")
    return first


def paired_summary(pairs):
    cached = [p["cached"]["wall_seconds"] for p in pairs]
    uncached = [p["uncached"]["wall_seconds"] for p in pairs]
    if not cached or min(cached + uncached) <= 0:
        raise ValueError("invalid paired wall timings")
    return {
        "cached_wall_seconds_median": statistics.median(cached),
        "uncached_wall_seconds_median": statistics.median(uncached),
        "cached_wall_seconds_range": [min(cached), max(cached)],
        "uncached_wall_seconds_range": [min(uncached), max(uncached)],
        "median_paired_speedup_uncached_over_cached": statistics.median([u/c for c, u in zip(cached, uncached)]),
        "median_paired_wall_reduction_percent": statistics.median([100*(1-c/u) for c,u in zip(cached,uncached)]),
    }


def run_probe(probe, source, model_dir, pair_count, drop_raw=False):
    pairs = []
    hashes = []
    for i in range(pair_count):
        order = ("cached", "uncached") if i % 2 == 0 else ("uncached", "cached")
        pair = {"pair": i+1, "order": list(order)}
        for mode in order:
            output = model_dir / f"probe-{i+1}-{mode}.jsonl"
            log = model_dir / f"probe-{i+1}-{mode}.log"
            wall = capture([probe, source], output, log, mode)
            sha = digest(output)
            size = output.stat().st_size
            if size == 0:
                raise ValueError("empty native source probe output")
            pair[mode] = {"wall_seconds": wall, "sha256": sha, "bytes": size}
            hashes.append((sha, size))
            if drop_raw:
                output.unlink()
        pairs.append(pair)
    sha, size = expect_exact(hashes)
    return {
        "pairs": pairs, "direct_source_jsonl_sha256": sha,
        "direct_source_jsonl_bytes": size,
        "all_probe_runs_byte_identical": True,
        "timing_scope": "source-only native review probe end-to-end including JSONL output",
        **paired_summary(pairs),
    }


def artifact_hashes(folder):
    return {name: digest(folder / name) for name in ARTIFACTS}


def run_ifc(converter, source, ids, model_dir, mode):
    target = model_dir / f"ifc-{mode}"
    target.mkdir()
    args = [converter, source, "-o", target/"model.ifc", "--mode", "geometry",
            "--revit-property-sets", "--diagnostics", target/"diagnostics.json",
            "--takeoff-report", target/"takeoff.json", "--color-report", target/"colors.json",
            "--element-provenance", "--export-decisions"]
    for root in ids:
        args += ["--review-faceted-id", root]
    wall = capture(args, target/"stdout.log", target/"run.log", mode)
    return {"wall_seconds": wall, "sha256": artifact_hashes(target)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--probe", type=Path, help="direct-linked v3 native selected source probe")
    ap.add_argument("--converter", type=Path, help="same v3 rvt-ifc feature binary")
    ap.add_argument("--fixtures", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--models", nargs="+", choices=PINS, default=["office", "housing"])
    ap.add_argument("--pairs", type=int, default=3)
    ap.add_argument("--timing-label", choices=("quiet", "uncontrolled"), default="uncontrolled",
                    help="quiet only if the caller has verified a quiet timing window")
    ap.add_argument("--drop-probe-output", action="store_true", help="discard local raw JSONL after hashing")
    ap.add_argument("--skip-probe", action="store_true")
    ap.add_argument("--ifc-control", choices=("none", "existing", "pair"), default="none")
    ap.add_argument("--ifc-models", nargs="+", choices=PINS, default=["office"],
                    help="model(s) for optional full native writer control")
    ap.add_argument("--existing-cached-root", type=Path,
                    help="root containing MODEL/native-review-v3/{model.ifc,diagnostics.json,takeoff.json,colors.json}")
    a = ap.parse_args()
    if not a.skip_probe and (not a.probe or not 1 <= a.pairs <= 10):
        ap.error("probe binary and 1–10 pairs required")
    if a.ifc_control != "none" and not a.converter:
        ap.error("native converter binary required for optional writer control")
    if a.ifc_control == "existing" and not a.existing_cached_root:
        ap.error("existing cached artifact directory root required")
    if a.skip_probe and a.ifc_control == "none":
        ap.error("no experiment selected")
    if len(set(a.models)) != len(a.models) or len(set(a.ifc_models)) != len(a.ifc_models):
        ap.error("duplicate model")
    a.output.mkdir(parents=True, exist_ok=False)
    report = {"schema_version": 1, "scope": "M20 exact public selected native sink review cache",
              "timing_label": a.timing_label, "default_converter_affected": False,
              "reference_geometry_used": False,
              "probe_binary_sha256": digest(a.probe) if a.probe else None,
              "native_converter_sha256": digest(a.converter) if a.converter else None,
              "models": {}}
    models = list(dict.fromkeys(([] if a.skip_probe else a.models) +
                               ([] if a.ifc_control == "none" else a.ifc_models)))
    for model in models:
        source, sha, ids = exact_source(a.fixtures, model)
        folder = a.output / model
        folder.mkdir()
        row = {"source_sha256": sha, "selected_roots": len(ids)}
        if not a.skip_probe and model in a.models:
            row["direct_source_probe"] = run_probe(a.probe.resolve(), source.resolve(), folder,
                                                  a.pairs, a.drop_probe_output)
        if a.ifc_control != "none" and model in a.ifc_models:
            prior = (artifact_hashes(a.existing_cached_root / model / "native-review-v3")
                     if a.existing_cached_root else None)
            if a.ifc_control == "pair":
                cached = run_ifc(a.converter.resolve(), source.resolve(), ids, folder, "cached")
                uncached = run_ifc(a.converter.resolve(), source.resolve(), ids, folder, "uncached")
                expect_exact([cached["sha256"], uncached["sha256"]], prior)
                row["native_ifc_control"] = {"cached": cached, "uncached": uncached,
                    "all_four_artifacts_byte_identical": True,
                    "same_window_pair": True,
                    "paired_speedup_uncached_over_cached": uncached["wall_seconds"]/cached["wall_seconds"]}
            else:
                uncached = run_ifc(a.converter.resolve(), source.resolve(), ids, folder, "uncached")
                expect_exact([uncached["sha256"]], prior)
                row["native_ifc_control"] = {"uncached": uncached,
                    "all_four_artifacts_byte_identical": True,
                    "same_window_pair": False,
                    "timing_caveat": "cached artifacts were generated separately; no cached/uncached speed comparison claimed"}
        report["models"][model] = row
    summary = json.dumps(report, sort_keys=True, indent=2, allow_nan=False)
    (a.output/"aggregate.json").write_text(summary+"\n")
    print(summary)


if __name__ == "__main__":
    main()
