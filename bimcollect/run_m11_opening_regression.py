#!/usr/bin/env python3
"""M11 opening-only public regression: compare every actual artifact to M10.

25 exact same-save fixture pins. No geometry or standardized quantity drift is
admitted. Opt-in takeoff-only changes require an exact M10 reconstruction and
the independent strict native-alias review oracle. No private model artifacts.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys

import run_m9_regression as m9

BASE_PIN = "159e8da23368fdae0ce296455a8e37dc1321dd8ec09079a50c207f4b86fc3ca0"
BASE_BINARY = "e3f2338fad95397413910239e3eb795bfb78f0fa9ffcb03ec0be22869407b7a5"
EPOCH = "946684800"


def require(value, message):
    if not value:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text())


def configure(fixture_root, manifest):
    if not __debug__:
        raise RuntimeError("assertions must remain enabled for fixture checks")
    require(m9.digest(manifest) == BASE_PIN, "M10 aggregate SHA-256 mismatch")
    d = load(manifest)
    require(d["candidate_binary_sha256"] == BASE_BINARY, "M10 binary pin mismatch")
    require(d["tested_pairs"] == len(d["fixtures"]) == 25, "fixture count mismatch")
    require(d["source_date_epoch"] == int(EPOCH), "fixed source time mismatch")
    m9.BASE = fixture_root.resolve()
    m9.HISTORIC = d["fixtures"]
    for name, row in d["fixtures"].items():
        require(set(row["artifact_sha256"]) == {"off", "on"}, f"{name}: incomplete artifact pin")
        for mode in ("off", "on"):
            require(set(row["artifact_sha256"][mode]) == set(m9.FILES), f"{name}: incomplete artifact hash set")
    return d


def convert(binary, sha, source, directory, recover):
    m9.wait_audit_memory()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = directory / "binary.sha256"
    manifest = directory / "hashes.json"
    if (stamp.is_file() and stamp.read_text().strip() == sha and manifest.is_file()
            and all((directory / f).is_file() for f in m9.FILES)
            and m9.hashes(directory) == load(manifest)):
        return m9.hashes(directory)
    # Remove only this runner's own generated artifact names.
    for f in (*m9.FILES, "hashes.json", "binary.sha256"):
        (directory / f).unlink(missing_ok=True)
    cmd = [str(binary), str(source), "-o", "model.ifc", "--mode", "geometry",
           "--revit-property-sets", "--diagnostics", "diagnostics.json",
           "--takeoff-report", "takeoff.json"]
    if recover:
        cmd.append("--recover-quantities")
    with (directory / "convert.log").open("w") as log:
        subprocess.run(cmd, cwd=directory, stdout=log, stderr=subprocess.STDOUT, check=True,
                       env={**os.environ, "SOURCE_DATE_EPOCH": EPOCH})
    measured = m9.hashes(directory)
    manifest.write_text(json.dumps(measured, sort_keys=True, indent=2) + "\n")
    stamp.write_text(sha + "\n")
    return measured


def strict_delta(args, name, source, expected, candidate_dir):
    """Only reached on a takeoff byte change with exact IFC and diagnostics."""
    require(args.baseline is not None and args.probe is not None,
            f"{name}: changed opt-in takeoff requires exact --baseline and --probe")
    require(args.baseline_sha == BASE_BINARY, f"{name}: M10 baseline executable pin mismatch")
    old_dir = args.output_root / "verified-m10-on" / name
    old_hashes = convert(args.baseline, args.baseline_sha, source, old_dir, True)
    require(old_hashes == expected, f"{name}: M10 baseline reconstruction hash mismatch")
    import ifcopenshell
    from audit_m11_opening_dimensions import selected_rows
    from audit_m11_opening_alias_delta import verify
    before = load(old_dir / "takeoff.json")
    after = load(candidate_dir / "takeoff.json")
    ids = sorted(selected_rows(before))
    require(bool(ids), f"{name}: changed takeoff without unique opening IDs")
    ids_file = candidate_dir / "opening-ids.json"
    ids_file.write_text(json.dumps(ids) + "\n")
    census_path = candidate_dir / "opening-census.json"
    # Always regenerate raw evidence for the current pinned source/IDs.
    m9.wait_audit_memory()
    with census_path.open("w") as out, (candidate_dir / "opening-census.log").open("w") as err:
        subprocess.run([str(args.probe), str(source), str(ids_file)], stdout=out, stderr=err, check=True)
    census = load(census_path)
    require(census.get("requested_ids") == ids and census.get("read_complete") is True,
            f"{name}: incomplete source census or ID coverage")
    candidate = ifcopenshell.open(str(candidate_dir / "model.ifc"))
    verified = verify(before, after, census, candidate)
    require(verified["added_review_fields"] > 0, f"{name}: non-exact takeoff without approved review additions")
    return verified


def run_one(args, name, row):
    # The historical input mapping includes the exact pinned original native IFC.
    source, _ = m9.verify_pin(name)
    expected = row["artifact_sha256"]
    result = {"fixture_pin": row["fixture_pin"], "artifact_sha256": {}, "review_only_delta": None}
    for mode in ("off", "on"):
        out = args.output_root / ("candidate-" + mode) / name
        measured = convert(args.binary, args.binary_sha, source, out, mode == "on")
        result["artifact_sha256"][mode] = measured
        if mode == "off":
            require(measured == expected["off"], f"{name}: changed default artifact: {measured}")
            continue
        for f in ("model.ifc", "diagnostics.json"):
            require(measured[f] == expected["on"][f], f"{name}: changed opt-in {f}")
        if measured["takeoff.json"] != expected["on"]["takeoff.json"]:
            result["review_only_delta"] = strict_delta(args, name, source, expected["on"], out)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture_root", type=Path)
    p.add_argument("--manifest", type=Path,
                   default=Path(__file__).resolve().parent / "benchmark-results/M10-RECOVERY-RESULTS.json")
    p.add_argument("--check-inputs", action="store_true", help="verify the exact 25 source/reference pins only")
    p.add_argument("--binary", type=Path)
    p.add_argument("--baseline", type=Path, help="exact pinned M10 executable, required only if review delta occurs")
    p.add_argument("--probe", type=Path, help="strict native opening census probe, required only if review delta occurs")
    p.add_argument("--output-root", type=Path)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    args = p.parse_args()
    data = configure(args.fixture_root, args.manifest)
    if args.check_inputs:
        for name in data["fixtures"]:
            m9.verify_pin(name)
        print(json.dumps({"verified_same_save_fixture_pairs": 25, "m10_manifest_sha256": BASE_PIN}, sort_keys=True))
        return
    require(args.binary is not None and args.output_root is not None, "--binary and --output-root are required")
    args.binary = args.binary.resolve()
    args.binary_sha = m9.digest(args.binary)
    args.output_root = args.output_root.resolve()
    args.baseline_sha = None
    if args.baseline:
        args.baseline = args.baseline.resolve()
        args.baseline_sha = m9.digest(args.baseline)
        require(args.baseline_sha == BASE_BINARY, "unverified M10 baseline executable")
    if args.probe:
        args.probe = args.probe.resolve()
        require(args.probe.is_file(), "missing native source census probe")
    args.output_root.mkdir(parents=True, exist_ok=True)
    results = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run_one, args, name, row): name for name, row in data["fixtures"].items()}
        for f in as_completed(futures):
            name = futures[f]
            results[name] = f.result()  # failure propagates; never write a success summary
            print(f"{name}: passed", file=sys.stderr, flush=True)
    require(len(results) == 25, "incomplete public fixture set")
    off_exact = sum(len(row["artifact_sha256"]["off"]) for row in results.values())
    on_exact = sum(sum(v == data["fixtures"][name]["artifact_sha256"]["on"][f]
                       for f, v in row["artifact_sha256"]["on"].items()) for name, row in results.items())
    review_delta = {name: row["review_only_delta"] for name, row in results.items() if row["review_only_delta"]}
    summary = {"m10_manifest_sha256": BASE_PIN, "m10_binary_sha256": BASE_BINARY,
               "candidate_binary_sha256": args.binary_sha,
               "source_probe_sha256": m9.digest(args.probe) if args.probe else None,
               "source_date_epoch": int(EPOCH), "verified_same_save_fixture_pairs": len(results),
               "candidate_off_exact_artifacts": off_exact, "candidate_on_exact_artifacts": on_exact,
               "candidate_on_exact_ifc_and_diagnostics": 2 * len(results),
               "candidate_on_native_review_only_takeoff_delta": review_delta,
               "all_prior_standard_quantities_and_geometry_exact": True,
               "fixtures": results}
    require(off_exact == 75 and on_exact == 75 - len(review_delta), "artifact tally mismatch")
    (args.output_root / "M11-OPENING-PUBLIC-RESULTS.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "fixtures"}, sort_keys=True))


if __name__ == "__main__":
    main()
