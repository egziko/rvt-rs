#!/usr/bin/env python3
"""Local, quiet-host reproduction of an unmerged duplicate-material-scan experiment.

Only the exact already-pinned public inputs are accepted. No downloads,
production admission, runtime import, or automatic promotion.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "color.json")
PIN_PATH = Path(__file__).with_name("public-results.json")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def convert(binary, source, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith("RVT_") and k != "LD_PRELOAD"}
    env["SOURCE_DATE_EPOCH"] = "0"
    argv = [
        str(binary), str(source), "-o", "model.ifc", "--mode", "geometry",
        "--diagnostics", "diagnostics.json", "--element-provenance",
        "--export-decisions", "--takeoff-report", "takeoff.json",
        "--color-report", "color.json", "--recover-quantities", "--profile-timings",
    ]

    def timeout(*_):
        raise TimeoutError("conversion exceeded 120 seconds")

    with (folder / "cli.log").open("xb") as log:
        start = time.monotonic_ns()
        child = subprocess.Popen(
            argv, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        old = signal.signal(signal.SIGALRM, timeout)
        signal.setitimer(signal.ITIMER_REAL, 120)
        try:
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old)
            if child.returncode is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _, status, _ = os.wait4(child.pid, 0)
                child.returncode = os.waitstatus_to_exitcode(status)
        wall = (time.monotonic_ns() - start) / 1e9
    require(child.returncode == 0, f"converter exited {child.returncode}; retain local logs")
    artifacts = {name: folder / name for name in ARTIFACTS}
    require(all(p.is_file() and p.stat().st_size > 0 for p in artifacts.values()),
            "missing or empty artifact")
    profile = [
        json.loads(line.split(": ", 1)[1])
        for line in (folder / "cli.log").read_text().splitlines()
        if line.startswith("rvt-ifc-profile: ")
    ]
    require(len(profile) == 1, "missing or duplicate stage profile")
    return {
        "wall": wall,
        "cpu": usage.ru_utime + usage.ru_stime,
        "user": usage.ru_utime,
        "sys": usage.ru_stime,
        "rss": usage.ru_maxrss,
        "stage": profile[0],
        "hashes": {name: digest(path) for name, path in artifacts.items()},
        "sizes": {name: path.stat().st_size for name, path in artifacts.items()},
    }


def metrics(pairs):
    result = {}
    for name, extract in {
        "wall": lambda row: row["wall"],
        "cpu": lambda row: row["cpu"],
        "rss": lambda row: row["rss"],
        "decode_build": lambda row: row["stage"]["decode_and_build"],
    }.items():
        a = [extract(pair["A"]) for pair in pairs]
        b = [extract(pair["B"]) for pair in pairs]
        changes = [100 * (y / x - 1) for x, y in zip(a, b)]
        result[name] = {
            "A_median": statistics.median(a), "B_median": statistics.median(b),
            "A_range": [min(a), max(a)], "B_range": [min(b), max(b)],
            "paired_changes_percent": changes,
            "paired_median_percent": statistics.median(changes),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--source", action="append", metavar="LABEL=PATH", required=True)
    parser.add_argument("--pairs", type=int, choices=(2, 4, 6), default=6)
    parser.add_argument("--candidate-first", action="store_true")
    parser.add_argument("--confirm-quiet", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.confirm_quiet:
        print("No execution: quiet host confirmation required.")
        return 0
    require(sys.platform.startswith("linux"), "Linux per-child wait4 required")
    pins = json.loads(PIN_PATH.read_text())
    sources = {}
    for item in args.source:
        label, sep, value = item.partition("=")
        require(sep and label in pins["source_sha256"] and label not in sources,
                "source label must be an exact unique pinned public fixture")
        path = Path(value).resolve(strict=True)
        require(digest(path) == pins["source_sha256"][label], f"{label} public input digest mismatch")
        sources[label] = path
    bins = {"A": args.baseline.resolve(strict=True), "B": args.candidate.resolve(strict=True)}
    binary_pins = {label: digest(path) for label, path in bins.items()}
    require(binary_pins["A"] != binary_pins["B"], "baseline and candidate binaries must differ")
    out = args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {
        "status": "running", "source_date_epoch": 0,
        "binary_sha256": binary_pins,
        "matches_original_binary_digests": binary_pins == pins["binary_sha256"],
        "source_sha256": {label: pins["source_sha256"][label] for label in sources},
        "pairs_per_fixture": args.pairs, "runs": {},
    }

    def save():
        temp = out / "summary.tmp"
        temp.write_text(json.dumps(report, indent=2) + "\n")
        temp.replace(out / "summary.json")

    def run(label, variant, suffix):
        source = sources[label]
        bin = bins[variant]
        require(digest(bin) == binary_pins[variant] and digest(source) == pins["source_sha256"][label],
                "source or binary drift before conversion")
        folder = out / label / suffix
        result = convert(bin, source, folder)
        require(digest(bin) == binary_pins[variant] and digest(source) == pins["source_sha256"][label],
                "source or binary drift after conversion")
        return folder, result

    save()
    try:
        for label in sources:
            case = {"warmups": {}, "pairs": []}
            report["runs"][label] = case
            expected = pins["timed"][label]["expected_artifact_hashes"]
            warmup_order = "BA" if args.candidate_first else "AB"
            orders = [warmup_order] + [
                "BA" if (index + int(args.candidate_first)) % 2 else "AB"
                for index in range(args.pairs)
            ]
            for index, order in enumerate(orders):
                pair = {}
                for variant in order:
                    folder, result = run(label, variant, f"{index:02}-{variant}")
                    require(result["hashes"] == expected,
                            f"{label} {variant} output mismatch; retain local artifacts")
                    pair[variant] = result
                    if index:
                        for name in ARTIFACTS:
                            (folder / name).unlink()
                if index == 0:
                    case["warmups"] = pair
                else:
                    case["pairs"].append(pair)
                save()
            case["metrics"] = metrics(case["pairs"])
            case["all_artifacts_exact"] = True
            print(label, json.dumps(case["metrics"]), flush=True)
            save()
        report["status"] = "complete"
        save()
        return 0
    except BaseException as error:
        report["status"] = "failed"
        report["error_type"] = type(error).__name__
        save()
        raise


if __name__ == "__main__":
    raise SystemExit(main())
