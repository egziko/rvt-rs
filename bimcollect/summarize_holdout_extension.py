#!/usr/bin/env python3
"""Aggregate a holdout comparison without exposing model identities or values."""
import argparse
import collections
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prior_audit", type=Path)
    ap.add_argument("candidate_audit", type=Path)
    ap.add_argument("extension_audit", type=Path)
    args = ap.parse_args()
    stable, candidate, extension = [json.loads(path.read_text()) for path in (args.prior_audit, args.candidate_audit, args.extension_audit)]
    result = {"old_opt_in": {}, "new_opt_in": {}, "new_recoveries_only_by_method": {}}
    for audit, key in [(stable, "old_opt_in"), (candidate, "new_opt_in")]:
        totals = collections.Counter()
        for counts in audit["authoritative_qto_vs_reference_by_class"].values():
            totals.update(counts)
        result[key] = {
            "reference_oracle": audit["reference_dimensional_qto_oracle"],
            "dimensional_qto_counts": dict(totals),
            "identity": audit["reference_element_identity"],
            "documented_reference_defects": audit["documented_defective_reference_quantities"],
        }
    for method, tally in candidate["recovery_methods"].items():
        delta = collections.Counter(tally)
        delta.subtract(stable["recovery_methods"].get(method, {}))
        assert all(v >= 0 for v in delta.values()), f"Previous status changed: {method}"
        if delta.get("added"):
            result["new_recoveries_only_by_method"][method] = {key: n for key, n in delta.items() if n}
    added = sum(row["added"] for row in result["new_recoveries_only_by_method"].values())
    verified = sum(row.get("reference_verified", 0) + row.get("geometry_verified", 0) for row in result["new_recoveries_only_by_method"].values())
    assert added == sum(extension["added_by_method"].values())
    result.update(new_recoveries=added, new_verified=verified, new_unverified=added-verified,
                  prior_recoveries_preserved=extension["prior_recoveries_preserved"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
