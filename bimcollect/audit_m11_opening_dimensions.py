#!/usr/bin/env python3
"""Audit raw native nominal door/window dimensions before decoder deduplication.

Read-only local utility. No IFC, takeoff, quantities or model data are changed.
A positive source witness is review evidence, not proof of standard Qto meaning.
The optional reference must be an independently established same-save native IFC.
"""
import argparse
import collections
import json
import math
import pathlib

FIELDS = {"Width": -1001301, "Height": -1001300}
CLASSES = {"IFCDOOR", "IFCWINDOW"}
VALID = {"unique_typed_double", "unique_owner_family_double"}
FT = 0.3048


def load(path):
    return json.loads(pathlib.Path(path).read_text())


def save(path, data):
    # Never replace an input model or a previously generated report.
    with pathlib.Path(path).open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def positive_id(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value < 2**64 else None
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        result = int(value)
        return result if str(result) == value and 0 < result < 2**64 else None
    return None


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def close(a, b, tol=1e-6):
    return number(a) and number(b) and math.isclose(a, b, rel_tol=tol, abs_tol=tol)


def selected_rows(report):
    counts = collections.Counter(positive_id(row.get("element_id")) for row in report["elements"])
    return {
        positive_id(row["element_id"]): row for row in report["elements"]
        if row.get("ifc_class") in CLASSES and positive_id(row.get("element_id")) is not None
        and counts[positive_id(row["element_id"])] == 1
    }


def record_for(census, owner, expected_class):
    rec = census.get("records", {}).get(str(owner), {})
    if not isinstance(rec, dict):
        return None
    if (rec.get("status") == "complete_owner_census" and rec.get("class") == expected_class
            and positive_id(rec.get("record_id")) == owner):
        return rec
    return None


def dimension_state(rec, field):
    """Validate compact census counts instead of trusting a positive label."""
    if rec is None:
        return "owner_census_refused", None
    d = rec.get("dimensions", {}).get(field)
    if not isinstance(d, dict) or d.get("parameter_id") != FIELDS[field]:
        return "malformed_census", None
    names = ("typed_occurrences", "family_slot_occurrences", "projected_occurrences", "resolved_slot_occurrences",
             "raw_occurrences", "resolved_occurrences")
    vals = [d.get(k) for k in names]
    if any(type(n) is not int or n < 0 for n in vals):
        return "malformed_census", None
    typed, slots, projected, resolved, raw, total = vals
    if raw != typed + slots + projected or total != typed + resolved + projected:
        return "malformed_census", None
    status = d.get("status")
    value = d.get("raw_value_feet")
    if status == "absent":
        if raw == total == 0 and value is None:
            return "absent", None
        return "malformed_census", None
    if status in VALID:
        if raw != 1 or total != 1 or projected != 0 or not number(value) or value <= 0 or not number(value * FT):
            return "malformed_census", None
        if status == "unique_typed_double" and (typed, slots, resolved) != (1, 0, 0):
            return "malformed_census", None
        if status == "unique_owner_family_double" and (typed, slots, resolved) != (0, 1, 1):
            return "malformed_census", None
        return status, value
    if status not in {"duplicate_raw_or_resolved", "unproven_direct_field_projection", "unresolved_family_slot",
                      "wrong_storage", "ambiguous_slot_scope", "invalid_dimension"} or value is not None:
        return "malformed_census", None
    return status, None


def candidate_agrees(row, field, source, level, raw):
    parameters = [p for p in row.get("native_dimension_parameters", [])
                  if p.get("field") == field or p.get("parameter_id") == FIELDS[field]]
    if not parameters:
        return "not_previously_reported"
    if len(parameters) != 1:
        return "conflicting_previous_evidence"
    p = parameters[0]
    q = p.get("quantity", {})
    if (p.get("field") == field and p.get("parameter_id") == FIELDS[field]
            and positive_id(p.get("source_element_id")) == source and p.get("level") == level
            and p.get("source_class") == ("FamilyInstance" if level == "instance" else "FamilySymbol")
            and p.get("identity_basis") == ("native_instance_id" if level == "instance" else "native_and_model_type_id")
            and p.get("review_required") is True and q.get("unit") == "m"
            and q.get("source") == "decoded_native_builtin_parameter"
            and close(p.get("raw_value_feet"), raw, 1e-12) and close(q.get("value"), raw * FT, 1e-12)):
        return "agrees_previous_evidence"
    return "conflicting_previous_evidence"


def alias_link(census, own, occurrence_id, native_type, model_type_id):
    """Require both ends of the current drawn-symbol alias, not a guessed name."""
    drawn = positive_id(own.get("native_drawn_symbol_id"))
    if drawn is None or drawn == native_type or drawn == occurrence_id or drawn != model_type_id:
        return "drawn_symbol_does_not_match_ifc_type", None, None
    master = record_for(census, native_type, "FamilySymbol")
    variant = record_for(census, drawn, "FamilySymbol")
    if master is None or variant is None:
        return "master_or_drawn_record_unavailable", None, None
    if positive_id(variant.get("native_symbol_master_id")) != native_type:
        return "drawn_variant_backref_uncorroborated", None, None
    family = positive_id(master.get("native_symbol_family_id"))
    if family is None or positive_id(variant.get("native_symbol_family_id")) != family:
        return "drawn_variant_family_uncorroborated", None, None
    return "owned_drawn_symbol_master_backref_and_family", master, variant


def witness(census, row, occurrence_id, model_type_id, field):
    out = {"parameter_id": FIELDS[field], "review_required": True,
           "previous_evidence": any(p.get("field") == field for p in row.get("native_dimension_parameters", []))}
    if census.get("schema_version") != 1 or census.get("read_complete") is not True:
        return {**out, "status": "incomplete_native_read"}
    own = record_for(census, occurrence_id, "FamilyInstance")
    own_status, raw = dimension_state(own, field)
    if own_status in VALID:
        source, level, status = occurrence_id, "instance", own_status
    elif own_status == "absent":
        native_type = positive_id(own.get("native_master_symbol_id"))
        if native_type is None or native_type == occurrence_id:
            return {**out, "status": "uncorroborated_native_type"}
        if model_type_id != native_type:
            link, master, drawn = alias_link(census, own, occurrence_id, native_type, model_type_id)
            if master is None or drawn is None:
                return {**out, "status": "uncorroborated_native_type", "alias_refusal": link}
            status, raw = dimension_state(master, field)
            if status not in VALID:
                return {**out, "status": "master_type_" + status, "identity_basis": link}
            previous = candidate_agrees(row, field, native_type, "type", raw)
            if previous == "conflicting_previous_evidence":
                return {**out, "status": previous}
            drawn_status, drawn_raw = dimension_state(drawn, field)
            comparison = ("matches_master_nominal" if close(raw, drawn_raw, 1e-12) else "differs_from_master_nominal") if drawn_status in VALID else drawn_status
            # The alias is real but the drawn representation may be a size
            # variant. Report the master TYPE's stored value, never the
            # occurrence's effective size, Overall dimensions or Qto.
            return {**out, "status": "strict_native_master_type_nominal_review", "source_status": status,
                    "measurement_scope": "master_type_nominal_not_effective_instance", "identity_basis": link,
                    "level": "type", "source_element_id": native_type, "drawn_symbol_id": model_type_id,
                    "drawn_dimension_status": comparison, "raw_value_feet": raw,
                    "value": raw * FT, "unit": "m", "previous_evidence_relation": previous}
        type_record = record_for(census, native_type, "FamilySymbol")
        status, raw = dimension_state(type_record, field)
        if status not in VALID:
            return {**out, "status": "type_" + status}
        source, level = native_type, "type"
    else:
        # Even an unresolved own slot prevents inherited nominal evidence.
        return {**out, "status": "instance_" + own_status}

    agreement = candidate_agrees(row, field, source, level, raw)
    if agreement == "conflicting_previous_evidence":
        return {**out, "status": agreement}
    return {**out, "status": "strict_native_nominal_review", "source_status": status,
            "level": level, "source_element_id": source, "raw_value_feet": raw,
            "value": raw * FT, "unit": "m", "previous_evidence_relation": agreement}


def rectangle(w, h):
    if (w.get("status") == h.get("status") == "strict_native_nominal_review"
            and w.get("source_element_id") == h.get("source_element_id") and w.get("level") == h.get("level")):
        area = w["value"] * h["value"]
        if number(area) and area > 0:
            return {"status": "strict_native_nominal_rectangle_review", "source_element_id": w["source_element_id"],
                    "level": w["level"], "review_required": True, "value": area, "unit": "m2"}
    if (w.get("status") == h.get("status") == "strict_native_master_type_nominal_review"
            and w.get("source_element_id") == h.get("source_element_id")
            and w.get("drawn_symbol_id") == h.get("drawn_symbol_id")
            and w.get("level") == h.get("level") == "type"):
        area = w["value"] * h["value"]
        if number(area) and area > 0:
            return {"status": "strict_native_master_type_nominal_rectangle_review", "source_element_id": w["source_element_id"],
                    "drawn_symbol_id": w["drawn_symbol_id"], "level": "type", "review_required": True,
                    "measurement_scope": "master_type_nominal_not_effective_instance", "value": area, "unit": "m2"}
    return {"status": "no_same_record_rectangle_witness", "review_required": True}


def model_index(model):
    # Count tags across physical IFC elements, not just fittings. The
    # generated exporter intentionally gives the related IfcOpeningElement
    # void the same numeric Tag as its filling (opening_ids explicitly skips
    # Placement::Opening). A void is not a second physical occurrence.
    # GUID uniqueness still covers all IfcElement rows, including voids.
    elements = model.by_type("IfcElement")
    tags = collections.Counter(positive_id(getattr(e, "Tag", None)) for e in elements
                               if not e.is_a("IfcOpeningElement"))
    guids = collections.Counter(getattr(e, "GlobalId", None) for e in elements)
    return {e.GlobalId: e for e in elements if e.is_a().upper() in CLASSES
            and positive_id(e.Tag) is not None and tags[positive_id(e.Tag)] == 1
            and e.GlobalId and guids[e.GlobalId] == 1}


def match_occurrence(index, row, occurrence_id):
    e = index.get(row.get("ifc_global_id"))
    if e is None or e.is_a().upper() != row["ifc_class"] or positive_id(e.Tag) != occurrence_id:
        return None
    return e


def type_of(e):
    # IFC4 current native or generated IFC. One strict actual type relation.
    relations = [r for r in (getattr(e, "IsTypedBy", ()) or ()) if r.is_a("IfcRelDefinesByType")]
    if len(relations) != 1:
        return None
    t = relations[0].RelatingType
    wanted = "IfcDoorType" if e.is_a() == "IfcDoor" else "IfcWindowType"
    if t is not None and t.is_a() == wanted:
        return t
    return None


def type_id(e):
    t = type_of(e)
    return positive_id(getattr(t, "Tag", None))


def native_reference_property(ref, scope, expected_source, occurrence_id, pset, prop, default_units):
    from quantity_oracle import scale, DIMENSIONS
    if scope == "type":
        t = type_of(ref)
        if t is None or positive_id(t.Tag) != expected_source:
            return None
        sets = tuple(getattr(t, "HasPropertySets", ()) or ())
    elif scope == "instance" and expected_source == occurrence_id:
        sets = []
        for relation in (getattr(ref, "IsDefinedBy", ()) or ()):
            if relation.is_a("IfcRelDefinesByProperties"):
                definition = relation.RelatingPropertyDefinition
                sets.extend(definition if isinstance(definition, (list, tuple)) else [definition])
    else:
        return None
    matching_sets = [s for s in sets if s is not None and s.is_a("IfcPropertySet") and s.Name == pset]
    if len(matching_sets) != 1:
        return None
    matching = [p for p in matching_sets[0].HasProperties if p.Name == prop]
    if len(matching) != 1:
        return None
    p = matching[0]
    if not p.is_a("IfcPropertySingleValue") or p.NominalValue is None or not p.NominalValue.is_a("IfcLengthMeasure"):
        return None
    factor = scale(p.Unit or default_units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
    raw = p.NominalValue.wrappedValue
    return raw * factor if factor is not None and number(raw) and raw > 0 else None


def compare_measure(out, field, qto, units, unresolved, set_name, label):
    if out.get("status") not in {"strict_native_nominal_review", "strict_native_nominal_rectangle_review"}:
        return
    key = (set_name, field)
    if key in unresolved:
        out[label] = "unresolved"
    elif key not in qto:
        out[label] = "not_present"
    elif units.get(key) != out["unit"]:
        out[label] = "unit_mismatch"
    else:
        out[label] = "matches" if close(out["value"], qto[key]) else "differs"


def audit(report, census, model, reference=None, native_pset=None, width_prop=None, height_prop=None):
    from quantity_oracle import dimensional_qtos, project_units, PROFILES
    selected = selected_rows(report)
    eligible = set(selected)
    requested = census.get("requested_ids")
    if not isinstance(requested, list) or any(type(i) is not int for i in requested) or set(requested) != eligible or len(requested) != len(eligible):
        raise ValueError("census ID set does not match the takeoff's unique opening tags")
    index = model_index(model)
    current_units = project_units(model)
    ref_index = model_index(reference) if reference else {}
    ref_units = project_units(reference) if reference else {}
    output = []
    totals = collections.Counter()
    for eid, row in selected.items():
        current = match_occurrence(index, row, eid)
        if current is None:
            totals["occurrence_identity_refused"] += 1
            continue
        direct_qto, direct_units, direct_bad = dimensional_qtos(current, current_units)
        ref = match_occurrence(ref_index, row, eid) if reference else None
        rq, ru, rb = dimensional_qtos(ref, ref_units, reference=True) if ref is not None else ({}, {}, {})
        expected_set = PROFILES[row["ifc_class"]][0]
        fields = {f: witness(census, row, eid, type_id(current), f) for f in FIELDS}
        fields["Area"] = rectangle(fields["Width"], fields["Height"])
        for f, out in fields.items():
            missing = f in row.get("missing_fields", [])
            out["missing_standard_quantity"] = missing
            compare_measure(out, f, direct_qto, direct_units, direct_bad, expected_set, "candidate_qto_comparison")
            if ref is not None:
                # A type-source reference comparison also requires reference
                # occurrence's own type Tag, not only the same GUID.
                if out.get("measurement_scope") == "master_type_nominal_not_effective_instance":
                    out["reference_qto_comparison"] = "not_instance_quantity"
                elif out.get("level") == "type" and type_id(ref) != out.get("source_element_id"):
                    out["reference_qto_comparison"] = "reference_type_uncorroborated"
                else:
                    compare_measure(out, f, rq, ru, rb, expected_set, "reference_qto_comparison")
                    if native_pset and f in FIELDS and out.get("status") == "strict_native_nominal_review":
                        prop = width_prop if f == "Width" else height_prop
                        value = native_reference_property(ref, out["level"], out["source_element_id"], eid, native_pset, prop, ref_units)
                        out["reference_native_property"] = "not_present_or_ambiguous" if value is None else (
                            "matches" if close(out["value"], value) else "differs")
            totals[(f, out["status"])] += 1
            if missing and out.get("value") is not None:
                if out.get("measurement_scope") == "master_type_nominal_not_effective_instance":
                    totals[(f, "missing_qto_with_strict_master_type_review")] += 1
                else:
                    totals[(f, "missing_qto_with_strict_review")] += 1
            for k in ("alias_refusal", "drawn_dimension_status"):
                if k in out:
                    totals[(f, k + ":" + out[k])] += 1
            for k in ("previous_evidence_relation", "candidate_qto_comparison", "reference_qto_comparison", "reference_native_property"):
                if k in out:
                    totals[(f, k + ":" + out[k])] += 1
        output.append({"element_id": eid, "ifc_global_id": row["ifc_global_id"], "ifc_class": row["ifc_class"], "fields": fields})
    return {"schema_version": 1, "basis": "raw_owner_uniqueness_and_review_only",
            "saved_release": census.get("saved_release"), "layout_release": census.get("layout_release"),
            "read_complete": census.get("read_complete"), "selected_openings": len(selected), "reference_supplied": reference is not None,
            "counts": {"/".join(k) if isinstance(k, tuple) else k: v for k, v in totals.items()}, "elements": output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="Create unique occurrence IDs to feed the source probe")
    p.add_argument("takeoff")
    p.add_argument("ids")
    p = sub.add_parser("audit", help="Cross-check the source census, generated IFC, and takeoff")
    p.add_argument("takeoff")
    p.add_argument("ifc")
    p.add_argument("census")
    p.add_argument("output")
    p.add_argument("--reference")
    p.add_argument("--native-reference-pset")
    p.add_argument("--width-reference-name")
    p.add_argument("--height-reference-name")
    a = parser.parse_args()
    report = load(a.takeoff)
    if a.cmd == "prepare":
        ids = sorted(selected_rows(report))
        if not ids:
            raise ValueError("no unique numeric opening IDs")
        save(a.ids, ids)
        return
    if any((a.native_reference_pset, a.width_reference_name, a.height_reference_name)) and not all(
        (a.reference, a.native_reference_pset, a.width_reference_name, a.height_reference_name)
    ):
        raise ValueError("native reference properties require --reference and all three exact names")
    import ifcopenshell
    candidate = ifcopenshell.open(a.ifc)
    reference = ifcopenshell.open(a.reference) if a.reference else None
    result = audit(report, load(a.census), candidate, reference, a.native_reference_pset,
                   a.width_reference_name, a.height_reference_name)
    save(a.output, result)
    print(json.dumps({k: v for k, v in result.items() if k != "elements"}, sort_keys=True))


if __name__ == "__main__":
    main()
