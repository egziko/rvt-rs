#!/usr/bin/env python3
"""Verify M11 nominal opening alternatives against M10 and the raw alias census.

Run this only on the narrow opening-only A/B; no geometry or Qto change is
allowed. It independently checks source identity against the generated IFC,
every review row, prior data and conflict/coverage recomputation.
"""
import argparse
import collections
import hashlib
import json
import math
import pathlib

from audit_m11_opening_dimensions import (
    alias_link, dimension_state, model_index, match_occurrence, type_id,
    record_for, selected_rows, VALID, FIELDS, FT, positive_id,
)

SOURCE = "current_native_master_and_drawn_symbol_nominal_double_agreement"
NAMES = {"Width": "native_master_drawn_agree_nominal_width",
         "Height": "native_master_drawn_agree_nominal_height",
         "Area": "native_master_drawn_agree_nominal_rectangle_area"}


def digest(path):
    h = hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    return json.loads(pathlib.Path(path).read_text())


def known_values(census, row, candidate_element):
    eid = positive_id(row.get("element_id"))
    if not eid or candidate_element is None or census.get("read_complete") is not True:
        return {}
    if (census.get("schema_version"), census.get("saved_release"), census.get("layout_release")) != (1, 2024, 2023):
        return {}
    own = record_for(census, eid, "FamilyInstance")
    if own is None or any(dimension_state(own, f) != ("absent", None) for f in FIELDS):
        return {}
    master_id = positive_id(own.get("native_master_symbol_id"))
    if master_id is None:
        return {}
    link, master, drawn = alias_link(census, own, eid, master_id, type_id(candidate_element))
    if link != "owned_drawn_symbol_master_backref_and_family" or master is None or drawn is None:
        return {}
    dims = {}
    for field in FIELDS:
        a, va = dimension_state(master, field)
        b, vb = dimension_state(drawn, field)
        # Deliberately stricter than the investigation-only nominal comparison:
        # the production gate requires exact raw Double agreement on both.
        if a not in VALID or b not in VALID or va != vb:
            return {}
        dims[field] = va * FT
    dims["Area"] = dims["Width"] * dims["Height"]
    return {f: v for f, v in dims.items() if f in row["missing_fields"]}


def conflict_fields(row):
    fields = []
    for field in row["missing_fields"]:
        vals = [alt["quantity"]["value"] for alt in row["review_alternatives"] if alt["candidate_for"] == field]
        if vals and max(vals) > 0 and max(vals) - min(vals) > max(0.01 * max(vals), 1e-5):
            fields.append(field)
    return fields


def coverage_counts(report):
    counts = collections.Counter()
    for row in report["elements"]:
        for field in row["missing_fields"]:
            if any(alt["candidate_for"] == field for alt in row["review_alternatives"]):
                counts[row["ifc_class"]] += 1
    return counts


def verify(before, after, census, model):
    old, new = before["elements"], after["elements"]
    assert len(old) == len(new), "element row count changed"
    assert {k: v for k, v in before.items() if k not in {"elements", "coverage_by_class"}} == {
        k: v for k, v in after.items() if k not in {"elements", "coverage_by_class"}
    }, "top-level prior evidence changed, including recoveries or supplement"
    old_unique = selected_rows(before)
    index = model_index(model)
    additions = collections.Counter()
    for old_row, new_row in zip(old, new):
        ignored = {"review_alternatives", "conflicting_fields"}
        assert {k: v for k, v in old_row.items() if k not in ignored} == {
            k: v for k, v in new_row.items() if k not in ignored
        }, "prior element evidence or standard Qto changed"
        prior = old_row["review_alternatives"]
        assert not any(a["name"] in NAMES.values() for a in prior), "baseline already contains review"
        actual = [a for a in new_row["review_alternatives"] if a["name"] in NAMES.values()]
        kept = [a for a in new_row["review_alternatives"] if a["name"] not in NAMES.values()]
        assert kept == prior, "prior review evidence/order changed"
        eid = positive_id(old_row.get("element_id"))
        candidate = match_occurrence(index, old_row, eid) if old_unique.get(eid) is old_row else None
        expected = known_values(census, old_row, candidate)
        assert len(actual) == len(expected), "missing or unexpected nominal review fields"
        found = set()
        for a in actual:
            f = a["candidate_for"]
            assert f not in found and f in expected and a["name"] == NAMES[f], "invalid nominal field"
            found.add(f)
            assert a["review_required"] is True, "nominal promoted to Qto"
            q = a["quantity"]
            assert q["unit"] == ("m2" if f == "Area" else "m") and q["source"] == SOURCE, "wrong source/unit"
            assert math.isclose(q["value"], expected[f], abs_tol=1e-12, rel_tol=1e-12), "source value mismatch"
            additions[(old_row["ifc_class"], f)] += 1
            if not any(p["candidate_for"] == f for p in prior):
                additions[(old_row["ifc_class"], "previously_no_alternative")] += 1
        assert found == set(expected), "missing expected nominal review field"
        assert new_row["conflicting_fields"] == conflict_fields(new_row), "conflict fields not recomputed"
        before_conflicts = set(old_row["conflicting_fields"])
        additions[(old_row["ifc_class"], "additional_conflicts")] += len(set(new_row["conflicting_fields"]) - before_conflicts)
    baseline_cov, actual_cov = before["coverage_by_class"], after["coverage_by_class"]
    assert baseline_cov.keys() == actual_cov.keys(), "coverage class changed"
    counts = coverage_counts(after)
    for cls, baseline in baseline_cov.items():
        for k, v in baseline.items():
            expected = counts[cls] if k == "missing_fields_with_review_alternative" else v
            assert actual_cov[cls][k] == expected, "coverage mismatch"
    return {"counts": {"/".join(k): v for k, v in additions.items() if v},
            "added_review_fields": sum(v for (cls, f), v in additions.items() if f in NAMES),
            "prior_quantities_and_geometry_unchanged": True}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("m10_dir", type=pathlib.Path)
    a.add_argument("m11_dir", type=pathlib.Path)
    a.add_argument("census", type=pathlib.Path)
    args = a.parse_args()
    for filename in ("model.ifc", "diagnostics.json", "colors.json"):
        old, new = args.m10_dir / filename, args.m11_dir / filename
        if filename == "colors.json" and not old.exists() and not new.exists():
            continue
        assert digest(old) == digest(new), "non-takeoff artifact changed: " + filename
    import ifcopenshell
    model = ifcopenshell.open(str(args.m11_dir / "model.ifc"))
    result = verify(load(args.m10_dir / "takeoff.json"), load(args.m11_dir / "takeoff.json"),
                    load(args.census), model)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
