#!/usr/bin/env python3
"""Strict M10 missing-only public A/B gate. No private fixture names or reports.

Reuses M9's same-save IFC oracle and immutable fixture manifest. Candidate default
artifacts must be exact M9; candidate opt-in diagnostics must be exact M9 and
only explicitly enumerated new recovery rows may change quantities. No geometry
correction is admitted by this gate; a separately scoped geometry oracle must
be used for that work.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys

import run_m9_regression as m9
from quantity_oracle import V3_PROFILES as PROFILES  # M10 pinned historical schema 3

M9_SHA = "8f1c8c84ad05709555a45fd96cb5043c01db391f0822cd77f571bce2711fb3db"
M9_REPORT_SHA = "8c9ed3d14d4c7877a02531beb0c0d9aee03ad65042993171b5d83bf9a936d903"
EXPECTED_ENTRY_KEYS = {"ifc_global_id", "element_id", "qto_set", "field", "method"}
META_EXCEPTIONS = {"elements", "coverage_by_class", "recovered_quantities",
                   "supplemental_review_quantities"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def key(row):
    return row["ifc_global_id"], row["qto_set"], row["field"]


def approval_key(row):
    return tuple(row[k] for k in ("ifc_global_id", "element_id", "qto_set", "field", "method"))


def index_rows(rows, key_fn):
    result = {key_fn(r): r for r in rows}
    require(len(result) == len(rows), "Duplicate report key")
    return result


def read_approved(path, names):
    data = json.loads(path.read_text()) if path else {}
    require(isinstance(data, dict) and data.keys() <= set(names), "Unrecognized approved fixture")
    approved = {}
    for name, rows in data.items():
        require(isinstance(rows, list), f"{name}: expected entry array")
        require(all(isinstance(r, dict) and set(r) == EXPECTED_ENTRY_KEYS and
                    all(isinstance(v, str) and v for v in r.values()) for r in rows),
                f"{name}: malformed allowlist entry")
        approved[name] = set(index_rows(rows, approval_key))
    return approved


def coverage(rows, profiles=PROFILES):
    out = {}
    for row in rows:
        c = out.setdefault(row["ifc_class"], Counter())
        missing = row["missing_fields"]
        require(len(missing) == len(set(missing)), "Duplicate missing field")
        expected = set(profiles[row["ifc_class"]][1])
        require(set(missing) == expected - row["quantities"].keys(), "Incorrect tracked missing fields")
        targets = {a["candidate_for"] for a in row["review_alternatives"]}
        require(targets <= set(missing), "Review target is not missing")
        c["elements"] += 1
        c["expected_fields"] += len(expected)
        c["reported_fields"] += len(expected) - len(missing)
        c["missing_fields"] += len(missing)
        c["missing_fields_with_review_alternative"] += len(set(missing) & targets)
    return {k: dict(v) for k, v in out.items()}


def report_extension(prior, candidate, approved, allow_subset=False):
    """Exact old row preservation; only promoted fields may lose review alternatives."""
    pmeta = {k: v for k, v in prior.items() if k not in META_EXCEPTIONS}
    nmeta = {k: v for k, v in candidate.items() if k not in META_EXCEPTIONS}
    require(pmeta == nmeta, "Changed report schema/metadata")
    p = index_rows(prior.get("recovered_quantities", []), key)
    n = index_rows(candidate.get("recovered_quantities", []), key)
    require(p.keys() <= n.keys(), "Lost old recovery")
    require(all(n[k] == v for k, v in p.items()), "Changed old recovery")
    added = [n[k] for k in n.keys() - p.keys()]
    added_approval = set(index_rows(added, approval_key))
    require(added_approval <= approved, f"Unapproved additions: {sorted(added_approval - approved)}")
    missing_approvals = approved - added_approval
    require(allow_subset or not missing_approvals, f"Missing expected additions: {sorted(missing_approvals)}")

    ps = index_rows(prior.get("supplemental_review_quantities", []), key)
    ns = index_rows(candidate.get("supplemental_review_quantities", []), key)
    require(ns.keys() <= ps.keys(), "Unexpected new supplemental review")
    require(all(ps[k] == v for k, v in ns.items()), "Changed old supplemental review")
    # verify_recovery_extension independently checks value/units of promotions.
    require(ps.keys() - ns.keys() <= n.keys() - p.keys(), "Removed unpromoted supplemental review")

    before = index_rows(prior["elements"], lambda r: r["ifc_global_id"])
    after = index_rows(candidate["elements"], lambda r: r["ifc_global_id"])
    require(before.keys() == after.keys(), "Report element set changed")
    additions_by_guid = {}
    for row in added:
        additions_by_guid.setdefault(row["ifc_global_id"], {})[row["field"]] = row
    for guid, old in before.items():
        new = after[guid]
        fields = additions_by_guid.get(guid, {})
        if not fields:
            require(old == new, f"Unchanged row drift: {guid}")
            continue
        require(not (fields.keys() & old["quantities"].keys()), f"Not missing-only: {guid}")
        require(all(r["qto_set"] == PROFILES[old["ifc_class"]][0] for r in fields.values()),
                f"Recovery quantity set differs from report profile: {guid}")
        require(new["quantities"].keys() == old["quantities"].keys() | fields.keys(), f"Quantity key drift: {guid}")
        require(all(new["quantities"][f] == v for f, v in old["quantities"].items()), f"Existing report quantity changed: {guid}")
        require(new["missing_fields"] == [f for f in old["missing_fields"] if f not in fields], f"Missing field drift: {guid}")
        require(new["review_alternatives"] == [r for r in old["review_alternatives"] if r["candidate_for"] not in fields], f"Changed unpromoted review alternatives: {guid}")
        require(new["conflicting_fields"] == [f for f in old["conflicting_fields"] if f not in fields], f"Changed unrelated conflict evidence: {guid}")
        mutable = {"quantities", "missing_fields", "review_alternatives", "conflicting_fields"}
        require({k: v for k, v in old.items() if k not in mutable} ==
                {k: v for k, v in new.items() if k not in mutable}, f"Changed unrelated native evidence: {guid}")
    require(additions_by_guid.keys() <= before.keys(), "Recovery GUID not in takeoff report")
    require(coverage(prior["elements"]) == prior["coverage_by_class"], "Old coverage incorrect")
    require(coverage(candidate["elements"]) == candidate["coverage_by_class"], "New coverage incorrect")
    return {"added": len(added), "added_by_method": dict(Counter(r["method"] for r in added)),
            "old_recovery_rows_preserved": len(p), "prior_supplemental_preserved": len(ns),
            "supplemental_promoted": len(ps)-len(ns),
            "missing_approved": [list(k) for k in sorted(missing_approvals)]}


def configure(args):
    m9.configure(args)
    # M9 is the real baseline; its on/off bytes matched M8 in every fixture.
    # Verify the explicit M9 aggregate pin and exact identity/hash equivalence.
    path = args.historical_results / "M9-VIEW-RESULTS.json"
    require(m9.digest(path) == M9_REPORT_SHA, "M9 aggregate report pin mismatch")
    summary = json.loads(path.read_text())
    require(summary["quantity_candidate_binary_sha256"] == M9_SHA, "Wrong M9 baseline binary pin")
    require(summary["model_pairs"] == len(m9.HISTORIC) == 25, "Fixture count drift")
    require(summary["quantity_artifacts"].keys() == m9.HISTORIC.keys(), "Fixture key drift")
    for name, row in summary["quantity_artifacts"].items():
        require(row["fixture_pin"] == m9.HISTORIC[name]["fixture_pin"], f"Fixture pin drift: {name}")
        require(row["artifact_sha256"] == m9.HISTORIC[name]["artifact_sha256"], f"Baseline artifact drift: {name}")
    m9.M8_BINARY_SHA256 = M9_SHA


def run_convert(name, mode, binary):
    m9.wait_audit_memory()
    if mode != "candidate-on":
        return m9.run_convert(name, mode, binary)
    # Unlike M9, approved opt-in additions may change IFC and report bytes.
    # Preserve strict diagnostics and use an exact executable/artifact resume stamp.
    source, _ = m9.verify_pin(name)
    out = m9.BASE / mode / name
    out.mkdir(parents=True, exist_ok=True)
    sha = m9.digest(binary)
    stamp = out / "binary.sha256"
    manifest = out / "hashes.json"
    if (stamp.is_file() and stamp.read_text().strip() == sha and manifest.is_file() and
            all((out / f).is_file() for f in m9.FILES) and m9.hashes(out) == json.loads(manifest.read_text())):
        measured = m9.hashes(out)
    else:
        for name_ in (*m9.FILES, "hashes.json", "binary.sha256"):
            (out / name_).unlink(missing_ok=True)
        cmd = [str(binary), str(source), "-o", "model.ifc", "--mode", "geometry",
               "--revit-property-sets", "--diagnostics", "diagnostics.json",
               "--takeoff-report", "takeoff.json", "--recover-quantities"]
        with (out / "convert.log").open("w") as log:
            subprocess.run(cmd, check=True, cwd=out, stdout=log, stderr=subprocess.STDOUT,
                           env={**os.environ, "SOURCE_DATE_EPOCH": "946684800"})
        measured = m9.hashes(out)
        manifest.write_text(json.dumps(measured, indent=2) + "\n")
        stamp.write_text(sha + "\n")
    expected = m9.HISTORIC[name]["artifact_sha256"]["on"]
    require(measured["diagnostics.json"] == expected["diagnostics.json"],
            f"{name}: changed opt-in diagnostics")
    return {"name": name, "mode": mode, "artifact_sha256": measured}


def verify_stamped_artifacts(directory, expected, executable_sha):
    """Verify actual stamped artifacts, never manufacture a baseline stamp."""
    require((directory / "binary.sha256").read_text().strip() == executable_sha,
            f"Unexpected producing executable for {directory.name}")
    require(json.loads((directory / "hashes.json").read_text()) == expected,
            f"Unexpected recorded artifacts for {directory.name}")
    require(m9.hashes(directory) == expected, f"Actual artifact hash drift for {directory.name}")


def verified_prior_audit(name, candidate_binary):
    """Independent M9 opt-in audit using actual, byte-exact M9-equivalent default files."""
    _, ref = m9.verify_pin(name)
    prior_on = m9.BASE / "prior-on" / name
    candidate_off = m9.BASE / "candidate-off" / name
    hist = m9.HISTORIC[name]
    candidate_sha = m9.digest(candidate_binary)
    verify_stamped_artifacts(prior_on, hist["artifact_sha256"]["on"], M9_SHA)
    verify_stamped_artifacts(candidate_off, hist["artifact_sha256"]["off"], candidate_sha)
    audit = m9.run_json("verify_takeoff.py", [
        candidate_off / "model.ifc", prior_on / "model.ifc", ref,
        prior_on / "takeoff.json", "--allow-recovered"],
        prior_on / "audit.json", stable=True)
    require(not audit["recovery_nonverified"], f"{name}: unverified baseline recoveries")
    geometry = m9.run_json("verify_recovery_geometry.py", [
        candidate_off / "model.ifc", prior_on / "model.ifc"],
        prior_on / "geometry.json", stable=True)
    counts = m9.conventional(audit)
    require(geometry == hist["geometry_graph_counts"], f"{name}: baseline geometry counts drift")
    require(counts == Counter(hist["conventional_qto_counts"]), f"{name}: baseline reference counts drift")
    return {"name": name, "mode": "prior-on", "conventional": dict(counts),
            "geometry": geometry, "artifact_sha256": {"off": m9.hashes(candidate_off),
            "on": m9.hashes(prior_on)}, "fixture_pin": hist["fixture_pin"],
            "prior_on_executable_sha256": M9_SHA,
            "prior_off_artifact_source": "actual_candidate_off_conversion_exact_m9_bytes",
            "candidate_off_executable_sha256": candidate_sha,
            "prior_off_baseline_rerun": False}


def run_audit(name, mode, approved, allow_subset, prior_off_candidate_binary=None):
    if mode == "prior-on":
        if prior_off_candidate_binary is not None:
            return verified_prior_audit(name, prior_off_candidate_binary)
        return m9.run_audit(name, mode)
    prior = m9.BASE / "prior-on" / name
    on = m9.BASE / "candidate-on" / name
    off = m9.BASE / "candidate-off" / name
    expected = m9.HISTORIC[name]["artifact_sha256"]
    require(m9.hashes(prior) == expected["on"], f"{name}: previous opt-in pin mismatch")
    require(m9.hashes(off) == expected["off"], f"{name}: default pin mismatch")
    require(m9.hashes(on)["diagnostics.json"] == expected["on"]["diagnostics.json"],
            f"{name}: changed opt-in diagnostics")
    ext = report_extension(json.loads((prior / "takeoff.json").read_text()),
                           json.loads((on / "takeoff.json").read_text()), approved, allow_subset)
    # If no quantities were added, neither IFC nor takeoff bytes may drift.
    if not ext["added"]:
        require(m9.hashes(on) == expected["on"], f"{name}: unapproved opt-in byte drift")
    # M9's independent reference oracle, specialized geometry checks, prior IFC
    # Qto and non-Qto graph comparison remain mandatory.
    row = m9.run_audit(name, mode)
    require(row["new_recoveries"] == row["new_verified"] == ext["added"],
            f"{name}: independent verification count mismatch")
    row["strict_report_extension"] = ext
    return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["manifest", "convert", "audit"])
    p.add_argument("--fixture-root", type=Path, required=True)
    p.add_argument("--repo", type=Path, required=True, help="Candidate checkout with bimcollect/ oracles")
    p.add_argument("--historical-results", type=Path, required=True)
    p.add_argument("--stable-oracle", type=Path, required=True)
    p.add_argument("--python", type=Path)
    p.add_argument("--mode", choices=["prior-on", "prior-off", "candidate-on", "candidate-off"], default="prior-on")
    p.add_argument("--binary", type=Path)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--names", nargs="+")
    p.add_argument("--approved", type=Path, help="JSON mapping fixture names to explicit approved rows; default none")
    p.add_argument("--allow-subset", action="store_true", help="Probe only: allow fewer than approved additions, never unapproved additions")
    p.add_argument("--allow-baseline-feature-build", action="store_true", help="Different M9 executable allowed only with exact historical bytes")
    p.add_argument("--verified-candidate-off-for-prior-audit", action="store_true",
                   help="Prior-on audit only: reuse actual candidate-off artifacts after exact full M9 pin check; requires --binary candidate executable and canonical M9 prior-on stamp")
    args = p.parse_args(argv)
    configure(args)
    if args.command == "convert" and args.binary is None:
        p.error("--binary is required")
    if args.command == "audit" and not args.mode.endswith("-on"):
        p.error("audit requires prior-on or candidate-on")
    if args.verified_candidate_off_for_prior_audit and (args.command != "audit" or args.mode != "prior-on" or args.binary is None or args.allow_baseline_feature_build):
        p.error("verified candidate-off reuse requires prior-on audit, --binary candidate, and canonical M9 baseline")
    if not 1 <= args.jobs <= 2:
        p.error("--jobs must be 1 or 2")
    names = args.names or list(m9.HISTORIC)
    require(len(set(names)) == len(names) and set(names) <= m9.HISTORIC.keys(), "Invalid fixture selection")
    approved = read_approved(args.approved, m9.HISTORIC)
    if args.command == "manifest":
        for name in names:
            for path in m9.verify_pin(name):
                print(name, path, "pin_verified", sep="\t")
        return 0
    results, errors = {}, {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        tasks = {}
        for name in names:
            if args.command == "convert":
                f = pool.submit(run_convert, name, args.mode, args.binary.resolve())
            else:
                f = pool.submit(run_audit, name, args.mode, approved.get(name, set()), args.allow_subset,
                                args.binary.resolve() if args.verified_candidate_off_for_prior_audit else None)
            tasks[f] = name
        for f in as_completed(tasks):
            name = tasks[f]
            try:
                results[name] = f.result()
                print("PASS", args.command, args.mode, name, flush=True)
            except Exception as exc:
                errors[name] = str(exc)
                print("FAIL", args.command, args.mode, name, exc, flush=True)
    totals = Counter()
    for row in results.values():
        totals.update(row.get("conventional_qto_counts", {}))
    missing = sum(len(r.get("strict_report_extension", {}).get("missing_approved", [])) for r in results.values())
    out = {"all_selected_passed": not errors and len(results) == len(names),
           "all_25_passed": not errors and len(results) == 25 and missing == 0,
           "missing_approved": missing, "selected_count": len(names), "results": results,
           "errors": errors, "conventional_qto_totals": dict(totals)}
    suffix = "-subset" if args.names else ""
    report = m9.BASE / f"m10-{args.command}-{args.mode}{suffix}.json"
    report.write_text(json.dumps(out, indent=2) + "\n")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
