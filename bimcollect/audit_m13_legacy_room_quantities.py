#!/usr/bin/env python3
"""Strict M13 2022 room standard quantity audit on exact public native pairs.

Checks the actual prior-on and candidate-on IFC + takeoff, with independent
typed SI Qto values AND an analytic unvoided reference prism oracle. The
new room rows must be exact promotions of previously reported review values.
Other lanes' explicitly audited Qto additions are permitted, but no non-Qto
graph changes. Emits only aggregate counts, never model data or source IDs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import ifcopenshell
from quantity_oracle import dimensional_qtos, project_units
from room_prism_oracle import (
    reference_room_prism_area, reference_room_prism_depth, reference_room_prism_volume,
)
from verify_recovery_geometry import signatures

QTO = "Qto_SpaceBaseQuantities"
METHOD_AREA = "revit_2022_native_unvoided_room_rectangle_prism_area"
METHOD_VOLUME = "revit_2022_native_unvoided_room_rectangle_prism_gross_volume"
FIELDS = {"GrossFloorArea": "m2", "NetFloorArea": "m2", "GrossCeilingArea": "m2", "GrossVolume": "m3"}
# Frozen from independent raw 2022 RoomElem owner/solid-face inspection,
# not learned from a candidate's success or failure. House room 587405
# has two caps and FIVE full-height wall faces (one wall split into two
# collinear spans). It does not satisfy the production six-face guard.
APPROVED_ROOM_IDS = {
    "house22": {"587407", "587409", "587412"},
    "office22": {"587298", "587300", "587302", "587304"},
}
WITHHELD_ROOM_IDS = {"house22": {"587405"}, "office22": set()}
PINS = {
    "house22": ("rvt-holdout-2022", "59216547964bf69855fb14260cd52fa41c2d0e2ffba63c96ec4ca33d2307788f", "7d0a01d7258256977aa95726a07b48c971ff4d0fc01d2049e6e9129e5ba33be5"),
    "office22": ("rvt-holdout-office-2022", "1b421b8b717a030acb5eef600191b62d1bcbc9eae2f095c4193e2ba78f2c639e", "3a2057868fbdc10463ce4661ed78ce03b925e6b80cc614538feba48c89f9bb64"),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def close(a, b):
    return all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in (a, b)) and math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-8)


def serialized_close(a, b):
    # STEP values are written to six decimal places. Source/reference
    # agreement is still checked separately at the unrounded tolerance.
    return all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in (a, b)) and math.isclose(a, b, rel_tol=1e-12, abs_tol=5.1e-7)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_text())


def indexed(rows, key):
    out = {key(r): r for r in rows}
    require(len(out) == len(rows), "Duplicate identity")
    return out


def room_entities(model):
    rows = model.by_type("IfcSpace")
    return indexed(rows, lambda e: e.GlobalId)


def row_key(r):
    return (r["ifc_global_id"], r["qto_set"], r["field"])


def scoped_rows(report, name):
    return indexed([r for r in report.get(name, []) if r["ifc_class"] == "IFCSPACE"], row_key)


def check(name, fixtures, prior, candidate=None):
    prefix, rvt_sha, ifc_sha = PINS[name]
    source = fixtures / f"{prefix}.rvt"
    reference = fixtures / f"{prefix}.ifc"
    require(digest(source) == rvt_sha and digest(reference) == ifc_sha, "Same-save native pair pin mismatch")
    pmodel = ifcopenshell.open(str(prior / "model.ifc"))
    rmodel = ifcopenshell.open(str(reference))
    require(pmodel.schema == rmodel.schema == "IFC4", "Unexpected schema")
    pre = load(prior / "takeoff.json")
    old, ref = map(room_entities, (pmodel, rmodel))
    require(len(old) == len(ref) == 4 and old.keys() == ref.keys(), "Wrong same-save room identity set")
    old_q = {g: dimensional_qtos(e, project_units(pmodel)) for g, e in old.items()}
    ref_units = project_units(rmodel)
    ref_q = {g: dimensional_qtos(e, ref_units) for g, e in ref.items()}
    pre_rows = indexed([r for r in pre["elements"] if r["ifc_class"] == "IFCSPACE"], lambda r:r["ifc_global_id"])
    pre_recovered = scoped_rows(pre, "recovered_quantities")
    reviews = scoped_rows(pre, "supplemental_review_quantities")
    keys = {(g, QTO, field) for g in old for field in FIELDS}
    require(len(keys) == 16 and set(reviews) == keys, "Missing/unexpected prior review evidence")
    require({r["element_id"] for r in pre_rows.values()} ==
            APPROVED_ROOM_IDS[name] | WITHHELD_ROOM_IDS[name], "Frozen source room identity cohort drift")
    promotion_keys = {k for k in keys if pre_rows[k[0]]["element_id"] in APPROVED_ROOM_IDS[name]}
    withheld_keys = keys - promotion_keys
    evidence = []
    for guid, entity in ref.items():
        area = reference_room_prism_area(entity, ref_units)
        depth = reference_room_prism_depth(entity, ref_units)
        volume = reference_room_prism_volume(entity, ref_units)
        require(close(volume, area * depth), "Reference geometry not a single unvoided horizontal prism")
        for field, expected, method, unit in [
            ("Height", depth, "legacy_native_room_height_prism_confirmed", "m"),
            ("NetVolume", volume, "legacy_native_room_stored_prism_volume", "m3"),
        ]:
            row = pre_recovered.get((guid, QTO, field))
            actual, units, unresolved = old_q[guid]
            require(row is not None and row["method"] == method and row["unit"] == unit and close(row["value"], expected), "Prior own native room proof unavailable")
            require((QTO, field) not in unresolved and units.get((QTO, field)) == unit and close(actual.get((QTO, field)), expected), "Prior exact IFC height/volume missing")
        for field, unit in FIELDS.items():
            qkey = (QTO, field)
            row = reviews[guid, QTO, field]
            expected = volume if field == "GrossVolume" else area
            actual, units, unresolved = ref_q[guid]
            require(qkey not in old_q[guid][0] and qkey not in old_q[guid][2], "Prior Qto already held/unresolved")
            require(qkey not in unresolved and units.get(qkey) == unit and close(actual.get(qkey), expected), "Reference native Qto geometry/dimension mismatch")
            review_method = "unvoided_native_room_prism_net_volume_consensus_review" if field == "GrossVolume" else "unvoided_native_room_prism_outline_area_review"
            require(row["element_id"] == pre_rows[guid]["element_id"] and row["method"] == review_method and row["unit"] == unit and close(row["value"], expected) and close(row["value"], actual[qkey]), "Prior review identity/measurement mismatch")
            evidence.append(abs(row["value"] - actual[qkey]) / actual[qkey])
    result = {"rooms": len(old), "prior_review_values_independently_verified": len(keys),
              "maximum_prior_relative_error": max(evidence), "reference_body_prisms_verified": len(ref),
              "six_face_approved_room_quantity_fields": len(promotion_keys),
              "seven_face_withheld_room_quantity_fields": len(withheld_keys)}
    if candidate is None:
        result["actual_candidate_verified"] = False
        return result
    cmodel = ifcopenshell.open(str(candidate / "model.ifc"))
    post = load(candidate / "takeoff.json")
    require(cmodel.schema == pmodel.schema and signatures(pmodel) == signatures(cmodel), "Non-Qto IFC graph changed")
    new = room_entities(cmodel)
    require(new.keys() == old.keys(), "Room identity drift")
    new_q = {g: dimensional_qtos(e, project_units(cmodel)) for g,e in new.items()}
    recovered = scoped_rows(post, "recovered_quantities")
    supplements = scoped_rows(post, "supplemental_review_quantities")
    require(pre_recovered.keys() <= recovered.keys() and all(recovered[k] == v for k,v in pre_recovered.items()), "Prior room recovery drift")
    require(recovered.keys() - pre_recovered.keys() == promotion_keys, "Room recovery delta not exact")
    require(supplements.keys() == withheld_keys and all(supplements[k] == reviews[k] for k in withheld_keys),
            "Withheld native review evidence not preserved")
    post_rows = indexed([r for r in post["elements"] if r["ifc_class"] == "IFCSPACE"], lambda r:r["ifc_global_id"])
    require(post_rows.keys() == pre_rows.keys(), "Room report identity drift")
    measured = []
    counts = Counter()
    for guid, entity in old.items():
        old_values, old_units, old_bad = old_q[guid]
        new_values, new_units, new_bad = new_q[guid]
        require(old_bad == new_bad and old_values.keys() <= new_values.keys(), "Room Qto coverage drift")
        require(all(new_units[k] == old_units[k] and close(v, new_values[k]) for k,v in old_values.items()), "Prior room Qto value drift")
        before, after = pre_rows[guid], post_rows[guid]
        expected = set(FIELDS) if before["element_id"] in APPROVED_ROOM_IDS[name] else set()
        require(new_values.keys() - old_values.keys() == {(QTO,f) for f in expected}, "Undeclared room Qto addition")
        if not expected:
            require(before == after, "Withheld room takeoff changed")
            continue
        require(set(after["quantities"]) - set(before["quantities"]) == expected and all(after["quantities"][k] == v for k,v in before["quantities"].items()), "Old takeoff room field drift")
        mutable = {"quantities", "missing_fields", "review_alternatives", "conflicting_fields"}
        require({k:v for k,v in after.items() if k not in mutable} == {k:v for k,v in before.items() if k not in mutable}, "Unrelated room report evidence changed")
        require(after["missing_fields"] == [f for f in before["missing_fields"] if f not in FIELDS], "Room missing-field evidence drift")
        require(after["review_alternatives"] == [r for r in before["review_alternatives"] if r["candidate_for"] not in FIELDS], "Unrelated room review alternative changed")
        require(after["conflicting_fields"] == [f for f in before["conflicting_fields"] if f not in FIELDS], "Unrelated room conflict changed")
        for field, unit in FIELDS.items():
            key = (guid, QTO, field)
            row = recovered[key]
            old_review = reviews[key]
            qkey = (QTO, field)
            value = new_values[qkey]
            ref_value = ref_q[guid][0][qkey]
            method = METHOD_VOLUME if field == "GrossVolume" else METHOD_AREA
            report_value = after["quantities"][field]
            require(row["element_id"] == old_review["element_id"] == before["element_id"] and row["method"] == method and row["unit"] == new_units[qkey] == unit, "Room promotion provenance mismatch")
            require(serialized_close(value, row["value"]) and close(row["value"], old_review["value"]) and close(row["value"], ref_value), "Room promotion disagrees with review/reference")
            require(report_value["unit"] == unit and report_value["source"] == "exported_ifc_qto" and close(report_value["value"], row["value"]) and serialized_close(report_value["value"], value), "Takeoff exported room quantity mismatch")
            counts[method] += 1
            measured.append(abs(value-ref_value)/ref_value)
    result.update(actual_candidate_verified=True, standard_qto_promotions=len(promotion_keys),
                  added_by_method=dict(counts), prior_room_recoveries_preserved=len(pre_recovered),
                  prior_supplementals_promoted=len(promotion_keys), prior_supplementals_withheld=len(withheld_keys),
                  non_qto_graph_exact=True,
                  maximum_candidate_relative_error=max(measured))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture-root", type=Path, required=True, help="Directory containing pinned .rvt/.ifc pairs")
    p.add_argument("--prior-root", type=Path, required=True, help="Directory containing house22 and office22 prior-on outputs")
    p.add_argument("--candidate-root", type=Path, help="Directory containing actual combined candidate-on outputs; omit only for prior review census")
    a = p.parse_args()
    result = {name: check(name, a.fixture_root, a.prior_root / name,
                          a.candidate_root / name if a.candidate_root else None) for name in PINS}
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
