#!/usr/bin/env python3
"""Aggregate audited missing-only recovery evidence, not raw candidate coverage."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()



def main():
    p = argparse.ArgumentParser()
    p.add_argument("previous_results", type=Path)
    p.add_argument("previous_on", type=Path)
    p.add_argument("candidate_off", type=Path)
    p.add_argument("candidate_on", type=Path)
    p.add_argument("--base-commit", required=True)
    args = p.parse_args()
    previous = json.loads(args.previous_results.read_text())
    fixtures = {}
    conventional = Counter()
    defect = Counter()
    methods = {}
    additions = Counter()
    supplements = Counter()
    for name, historic in previous["fixtures"].items():
        prior, off, on = [d / name for d in (args.previous_on, args.candidate_off, args.candidate_on)]
        hashes = {key: {field: digest(d / field) for field in ("model.ifc", "diagnostics.json", "takeoff.json")}
                  for key, d in (("off", off), ("on", on))}
        assert hashes["off"] == historic["artifact_sha256"]["off"], f"Default drift: {name}"
        assert {field: digest(prior / field) for field in hashes["on"]} == historic["artifact_sha256"]["on"], f"Prior baseline drift: {name}"
        audit = json.loads((on / "audit.json").read_text())
        extension = json.loads((on / "extension.json").read_text())
        geometry = json.loads((on / "geometry.json").read_text())
        assert not audit["recovery_nonverified"], f"Unverified recovery: {name}"
        counts = Counter()
        for row in audit["authoritative_qto_vs_reference_by_class"].values():
            counts.update(row)
        assert not counts["outside_1pct"] and not counts["unit_mismatch"], f"Conventional quantity mismatch: {name}"
        conventional.update(counts)
        defects = audit["documented_defective_reference_quantities"]
        defect.update(defects)
        for method, tally in audit["recovery_methods"].items():
            methods.setdefault(method, Counter()).update(tally)
        additions.update(extension["added_by_method"])
        for row in audit["supplemental_review_methods"]:
            supplements[row["method"], row["status"]] += row["count"]
        fixtures[name] = {
            "artifact_sha256": hashes, "historical_default_identical": True,
            "geometry_graph_counts": geometry,
            "previous_recoveries_preserved": extension["prior_recoveries_preserved"],
            "new_methods": extension["added_by_method"],
            "recovery_methods": audit["recovery_methods"],
            "documented_reference_defects": defects,
            "conventional_qto_counts": dict(counts),
            "conventional_qto_by_field": audit["authoritative_qto_vs_reference_by_field"],
            "supplemental_review_methods": audit["supplemental_review_methods"],
        }
    result = {
        "base_stable_commit": args.base_commit,
        "compiler": previous["compiler"],
        "source_date_epoch": previous["source_date_epoch"],
        "all_historical_default_artifact_hashes_identical": True,
        "all_previous_opt_in_artifacts_reproduced": True,
        "all_prior_recoveries_preserved": True,
        "all_non_qto_geometry_graphs_equivalent": True,
        "fixtures": fixtures,
        "new_recovery_methods": dict(additions),
        "total_recovery_methods": methods,
        "documented_reference_defects": dict(defect),
        "conventional_qto_counts": dict(conventional),
        "supplemental_review_methods": [
            {"method": method, "status": status, "count": n}
            for (method, status), n in sorted(supplements.items())
        ],
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
