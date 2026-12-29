#!/usr/bin/env python3
"""Check a new missing-only recovery stage against the previous opt-in output."""
import argparse
import collections
import json
import math

from quantity_oracle import dimensional_qtos, project_units
from verify_takeoff import elements


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prior_ifc")
    parser.add_argument("new_ifc")
    parser.add_argument("prior_report")
    parser.add_argument("new_report")
    args = parser.parse_args()
    import ifcopenshell
    prior, new = map(ifcopenshell.open, (args.prior_ifc, args.new_ifc))
    pe, ne = elements(prior), elements(new)
    pu, nu = project_units(prior), project_units(new)
    assert pe.keys() == ne.keys(), "Element identities changed"
    additions = set()
    for guid, element in pe.items():
        assert element.is_a() == ne[guid].is_a(), f"Class changed {guid}"
        p, punit, pbad = dimensional_qtos(element, pu)
        n, nunit, nbad = dimensional_qtos(ne[guid], nu)
        assert p.keys() <= n.keys() and pbad == nbad, f"Quantity coverage regressed {guid}"
        for k, v in p.items():
            assert punit[k] == nunit[k] and math.isclose(v, n[k], rel_tol=1e-7, abs_tol=1e-7), f"Existing quantity changed {guid}: {k}"
        additions.update((guid, k[0], k[1]) for k in n.keys() - p.keys())

    def entries(filename, field):
        data = json.load(open(filename, encoding="utf8"))
        rows = data.get(field, [])
        by_key = {(r["ifc_global_id"], r["qto_set"], r["field"]): r for r in rows}
        assert len(by_key) == len(rows), "Duplicate provenance"
        return by_key

    p = entries(args.prior_report, "recovered_quantities")
    n = entries(args.new_report, "recovered_quantities")
    assert p.keys() <= n.keys(), "Lost previous recovery evidence"
    assert all(n[k] == row for k, row in p.items()), "Changed previous recovery evidence"
    assert additions == n.keys() - p.keys(), "New quantities do not agree with new provenance"
    # Previous supplemental evidence may disappear only when its exact
    # measurement is promoted to a standard IFC Qto.
    ps = entries(args.prior_report, "supplemental_review_quantities")
    ns = entries(args.new_report, "supplemental_review_quantities")
    for k, row in ps.items():
        if k in ns:
            assert ns[k] == row, "Changed previous review evidence"
        else:
            assert k in additions and math.isclose(n[k]["value"], row["value"], rel_tol=1e-7, abs_tol=1e-7), "Removed review evidence without same measurement promotion"
    print(json.dumps({
        "elements_unchanged": len(pe),
        "prior_recoveries_preserved": len(p),
        "prior_supplemental_preserved": len(ps.keys() & ns.keys()),
        "supplemental_promoted": len(ps.keys() - ns.keys()),
        "added_by_method": dict(collections.Counter(n[k]["method"] for k in additions)),
    }, indent=2))


if __name__ == "__main__":
    main()
