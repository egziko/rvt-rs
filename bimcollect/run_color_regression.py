#!/usr/bin/env python3
"""Run paired local color-report regression, never uploading model data."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from verify_colors import file_digest, verify_artifacts


def convert(binary, rvt, directory, colors=False):
    directory.mkdir()
    cmd = [str(binary), str(rvt), "-o", str(directory / "model.ifc"),
           "--mode", "geometry", "--revit-property-sets",
           "--diagnostics", str(directory / "diagnostics.json"),
           "--takeoff-report", str(directory / "takeoff.json")]
    if colors:
        cmd.extend(("--color-report", str(directory / "colors.json")))
    start = time.monotonic()
    with (directory / "cli.log").open("wb") as log:
        subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT,
                       env={**os.environ, "SOURCE_DATE_EPOCH": "946684800"})
    return time.monotonic() - start


def exercise_collision_guards(binary, work):
    """Exercise pre-open guards on disposable sentinel files, never the RVT."""
    work.mkdir()
    results = []
    for collision in ("input", "output", "diagnostics", "takeoff", "observation",
                      "partial", "input_alias", "anonymize", "placeholder", "diagnostic-proxies"):
        case = work / collision
        case.mkdir()
        source = case / "input.rvt"
        source.write_bytes(b"not a real file; pre-open guards should catch this")
        before = file_digest(source)
        out, diag, takeoff, observation = (case / stem for stem in
                                          ("out.ifc", "diag.json", "takeoff.json", "observation.json"))
        colors = {"input": source, "output": out, "diagnostics": diag,
                  "takeoff": takeoff, "observation": observation,
                  "partial": out.with_name(out.name + ".partial")}.get(collision, case / "colors.json")
        extra = []
        if collision == "input_alias":
            try:
                colors.symlink_to(source)
            except (NotImplementedError, OSError):
                results.append({"case": collision, "skipped": "symlink unavailable"})
                continue
        if collision in ("placeholder", "anonymize", "diagnostic-proxies"):
            # Isolate color-report's clap conflict; takeoff already conflicts
            # with these modes and would otherwise mask the new guard.
            extra.append("--" + collision)
        else:
            extra.extend(("--takeoff-report", str(takeoff)))
        cmd = [str(binary), str(source), "-o", str(out),
               "--diagnostics", str(diag), "--observation", str(observation),
               "--color-report", str(colors), *extra]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        message = result.stdout + result.stderr
        if result.returncode == 0 or "color-report" not in message:
            raise RuntimeError(f"{collision}: expected an explicit CLI conflict")
        if file_digest(source) != before:
            raise RuntimeError(f"{collision}: input overwritten")
        for path in (out, diag, takeoff, observation, out.with_name(out.name + ".partial")):
            if path.exists():
                raise RuntimeError(f"{collision}: unexpected output written")
        if colors != source and collision != "input_alias" and colors.exists():
            raise RuntimeError(f"{collision}: unexpected color report written")
        results.append({"case": collision, "rejected_before_writes": True})
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--rvt", type=Path, required=True)
    ap.add_argument("--reference-ifc", type=Path)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--repeat-report", action="store_true",
                    help="run third conversion with color to check report byte determinism")
    ap.add_argument("--check-collision-guards", action="store_true")
    args = ap.parse_args()
    binary = args.binary.resolve()
    rvt = args.rvt.resolve()
    root = args.out_dir.resolve()
    root.mkdir(parents=True, exist_ok=False)
    before = file_digest(rvt)
    baseline, candidate = root / "baseline", root / "candidate"
    data = {}
    if args.check_collision_guards:
        data["collision_guards"] = exercise_collision_guards(binary, root / "collisions")
    data["seconds_without_color"] = convert(binary, rvt, baseline)
    data["seconds_with_color"] = convert(binary, rvt, candidate, colors=True)
    verifier = Path(__file__).with_name("verify_colors.py")
    cmd = [sys.executable, str(verifier), str(candidate / "colors.json"),
           "--candidate-ifc", str(candidate / "model.ifc"),
           "--baseline-dir", str(baseline), "--candidate-dir", str(candidate)]
    if args.reference_ifc:
        cmd.extend(("--reference-ifc", str(args.reference_ifc.resolve())))
    result = subprocess.run(cmd, stdout=subprocess.PIPE, check=True, text=True)
    data["validation"] = json.loads(result.stdout)
    if args.repeat_report:
        repeat = root / "repeat"
        data["seconds_repeat"] = convert(binary, rvt, repeat, colors=True)
        data["repeat_artifacts"] = verify_artifacts((candidate / n, repeat / n) for n in
                                                    ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json"))
    if file_digest(rvt) != before:
        raise RuntimeError("RVT input changed")
    data["source_sha256"] = before
    data["color_report_sha256"] = file_digest(candidate / "colors.json")
    (root / "summary.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
