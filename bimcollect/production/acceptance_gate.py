#!/usr/bin/env python3
"""Fail-closed, local admission policy for RVT-RS IFC canaries.

This checks artifact consistency AND an operator-controlled, exact-file
qualification record. It does not independently certify Revit geometry.
No unqualified model is admitted, even when all self-checks pass.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rvt_ifc_quality as quality
import verify_colors

ARTIFACTS = ("ifc", "diagnostics", "takeoff", "colors")
SHA = re.compile(r"^[0-9a-f]{64}$")
COUNTERS = (
    "max_box_bodies", "max_box_spaces", "max_missing_geometry",
    "max_uncut_openings", "max_dropped_decisions", "max_diag_warnings",
    "max_unexported_records", "max_step_bytes", "max_triangles",
    "max_input_bytes", "max_sidecar_bytes",
)
POLICY_KEYS = {"schema_version", "converter_sha256", "qualified_sources", "limits",
               "allowed_unsupported_features", "allowed_audit_warning_counts",
               "minimum_qto_coverage", "minimum_qto_by_class"}
QUALIFICATION_KEYS = {"revit_version", "reference_evidence_sha256", "artifacts"}
# The estimating profile is a semantic contract: matching normalized IFC and
# takeoff numbers alone would accept an IfcQuantityArea named "Height".
# Explicit standard field names only; do not guess units for arbitrary psets.
PROFILE_DIMENSIONS = {
    "Length": "m", "Width": "m", "Height": "m", "Perimeter": "m",
    "GrossSideArea": "m2", "NetSideArea": "m2", "GrossFootprintArea": "m2",
    "Area": "m2", "GrossArea": "m2", "NetArea": "m2", "ProjectedArea": "m2",
    "CrossSectionArea": "m2", "NetSurfaceArea": "m2",
    "GrossCrossSectionArea": "m2", "OuterSurfaceArea": "m2",
    "GrossFloorArea": "m2", "NetFloorArea": "m2",
    "GrossVolume": "m3", "NetVolume": "m3",
}
LIMITS_TEXT = [
    "Exact-file canary only; unknown RVT files must use the incumbent converter.",
    "Self-consistency, not independently established native geometry or Qto accuracy.",
    "Quantity-field fractions cover only the explicitly defined estimating profile; any unprofiled non-opening IFC element class forces fallback.",
    "Qualification records must be written by an authorized release operator after paired reference and viewer acceptance.",
    "The gate checks policy bindings, not the truth of the operator's external reference evidence.",
]

def require(ok, code):
    if not ok:
        raise ValueError(code)

def integer(x):
    return type(x) is int and x >= 0

def fraction(x):
    return type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 1

def digest_ok(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

def obj(x, fields, code):
    require(type(x) is dict and set(x) == fields, code)

def count_map(x):
    return type(x) is dict and all(type(k) is str and k and integer(v) for k, v in x.items())

def read_policy(path):
    p = quality.read_strict_json(path)
    obj(p, POLICY_KEYS, "policy_fields")
    require(type(p["schema_version"]) is int and p["schema_version"] == 1, "policy_version")
    require(digest_ok(p["converter_sha256"]), "policy_converter_sha256")
    obj(p["limits"], set(COUNTERS), "policy_limits_fields")
    require(all(integer(v) for v in p["limits"].values()), "policy_numeric_limits")
    require(all(p["limits"][k] > 0 for k in ("max_step_bytes", "max_triangles", "max_input_bytes", "max_sidecar_bytes")),
            "policy_resource_limits")
    u = p["allowed_unsupported_features"]
    require(type(u) is list and all(type(k) is str and k for k in u) and len(u) == len(set(u)), "policy_unsupported_features")
    require(count_map(p["allowed_audit_warning_counts"]), "policy_audit_warnings")
    require(fraction(p["minimum_qto_coverage"]), "policy_quantity_coverage")
    c = p["minimum_qto_by_class"]
    require(type(c) is dict and all(k in quality.PROFILES and fraction(v) for k, v in c.items()), "policy_class_coverage")
    qs = p["qualified_sources"]
    require(type(qs) is dict, "policy_qualified_sources")
    for source, rec in qs.items():
        require(digest_ok(source), "policy_source_digest")
        obj(rec, QUALIFICATION_KEYS, "policy_qualification_fields")
        require(type(rec["revit_version"]) is int and rec["revit_version"] >= 2000, "policy_revit_version")
        require(digest_ok(rec["reference_evidence_sha256"]), "policy_evidence_digest")
        obj(rec["artifacts"], set(ARTIFACTS), "policy_artifact_fields")
        require(all(digest_ok(v) for v in rec["artifacts"].values()), "policy_artifact_digest")
    return p

def regular_file(path, cap):
    # The caller must have isolated the job directory and excluded concurrent
    # mutation. Symlinks and devices are never accepted as staged artifacts.
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= cap, "artifact_type_or_size")
    return info

def check_diagnostics(d, limits, allowed):
    reasons = []
    require(type(d) is dict and type(d.get("schema_version")) is int
            and d["schema_version"] == 1 and d.get("mode") == "default", "diagnostics_schema")
    inp, exp, conf = d["input"], d["exported"], d["confidence"]
    require(type(inp["revit_version"]) is int, "diagnostics_release")
    fmt = d.get("formats_latest_integrity")
    if (type(fmt) is not dict or fmt.get("integrity_status") != "ok"
            or fmt.get("schema_scan_truncated") is not False):
        reasons.append("source_stream_integrity_unproven")
    if (conf.get("level") != "geometry" or conf.get("has_typed_elements") is not True
            or conf.get("has_geometry") is not True or conf.get("has_diagnostic_proxies") is not False):
        reasons.append("source_geometry_confidence_unproven")
    for field in ("building_elements", "building_elements_with_geometry",
                  "building_elements_carried_by_parts", "bounding_box_bodies", "bounding_box_spaces"):
        require(integer(exp[field]), "diagnostics_geometry_count")
    total = exp["building_elements"]
    geom, parts = exp["building_elements_with_geometry"], exp["building_elements_carried_by_parts"]
    require(total > 0 and geom + parts <= total, "diagnostics_geometry_count_inconsistent")
    require(count_map(exp["body_sources"]), "diagnostic_body_source_counts")
    if any(k.startswith("research_") and v > 0 for k, v in exp["body_sources"].items()):
        reasons.append("review_geometry_forbidden")
    features = d["unsupported_features"]
    require(type(features) is list and all(type(k) is str for k in features), "unsupported_feature_list")
    if set(features) - set(allowed):
        reasons.append("unapproved_unsupported_features")
    warnings = d["warnings"]
    require(type(warnings) is list and all(type(k) is str for k in warnings), "diagnostic_warning_list")
    require(integer(conf["unexported_element_records"]), "diagnostic_unexported_count")
    skipped = d.get("skipped", [])
    require(type(skipped) is list and all(type(item) is dict and type(item.get("reason")) is str
            and integer(item.get("count")) for item in skipped), "diagnostic_skipped_counts")
    terrain_reasons = {"native_site_surface_not_exported", "native_site_surface_scope_unproven",
                       "native_site_surface_census_unproven"}
    withheld = exp.get("toposolid_bodies_withheld", 0)
    require(integer(withheld) and withheld <= total - geom - parts,
            "diagnostic_toposolid_withheld_count")
    # Retain fail-closed behavior for older converters lacking the explicit
    # final-body count (and contradictory/stale marker reports).
    terrain_unproven = (withheld > 0
                        or exp["body_sources"].get("none_toposolid_record_box_withheld", 0) > 0
                        or any(item["reason"] in terrain_reasons and item["count"] > 0 for item in skipped))
    dec = d["export_decisions"]
    require(integer(dec["dropped"]) and type(dec["reasons"]) is dict, "diagnostic_decision_counts")
    uncut = 0
    for k, v in dec["reasons"].items():
        require(type(k) is str and type(v) is dict and type(v["stage"]) is str
                and all(integer(v[key]) for key in ("total", "recorded", "dropped"))
                and v["total"] == v["recorded"] + v["dropped"], "diagnostic_decision_counter")
        if v["stage"] == "opening_not_cut":
            uncut += v["total"]
        if k in terrain_reasons and v["total"] > 0:
            terrain_unproven = True
    if terrain_unproven:
        # Open terrain is not represented by the building-element count, so
        # neither a perfect geometry fraction nor operator warning allowance
        # can qualify a known missing or scope-unproven legacy ground, or
        # an emitted native Toposolid without a verified body.
        reasons.append("native_terrain_coverage_unproven")
    require(sum(v["dropped"] for v in dec["reasons"].values()) == dec["dropped"], "diagnostic_dropped_count")
    # Some additional reasons are recorded outside export_decisions. With
    # no per-opening identity intersection available, their sum is a safe
    # conservative upper bound (possibly counting the same refusal twice).
    # Taking the maximum instead could admit disjoint omissions above a
    # nonzero operator limit.
    wallcuts = exp.get("wall_cut_openings_left_out", {})
    require(count_map(wallcuts), "diagnostic_wall_cut_count")
    counts = {
        "max_box_bodies": exp["bounding_box_bodies"],
        "max_box_spaces": exp["bounding_box_spaces"],
        "max_missing_geometry": total - geom - parts,
        "max_uncut_openings": uncut + sum(wallcuts.values()),
        "max_dropped_decisions": dec["dropped"],
        "max_diag_warnings": len(warnings),
        "max_unexported_records": conf["unexported_element_records"],
    }
    for key, val in counts.items():
        if val > limits[key]:
            reasons.append("limit_" + key[4:])
    return inp["revit_version"], counts, reasons

def check_coverage(t, global_min, class_min):
    require(type(t) is dict and type(t.get("schema_version")) is int and t["schema_version"] in (3, 4),
            "takeoff_schema")
    profiles = quality.profiles_for_takeoff(t["schema_version"])
    cov = t["coverage_by_class"]
    require(type(cov) is dict, "takeoff_coverage")
    total = present = positive = 0
    by_class = {}
    positive_counts = {}
    wrong_dimension = False
    rows = t["elements"]
    require(type(rows) is list, "takeoff_elements")
    for row in rows:
        require(type(row) is dict and row["ifc_class"] in profiles and type(row["quantities"]) is dict, "takeoff_row")
        klass = row["ifc_class"]
        expected = profiles[klass][1]
        require(all(field in PROFILE_DIMENSIONS for field in expected), "unknown_profile_quantity_dimension")
        for field, value in row["quantities"].items():
            if field in PROFILE_DIMENSIONS and (type(value) is not dict or value.get("unit") != PROFILE_DIMENSIONS[field]):
                wrong_dimension = True
        positive_counts[klass] = positive_counts.get(klass, 0) + sum(
            quality.valid_value(row["quantities"].get(field), positive=True)
            and row["quantities"][field]["unit"] == PROFILE_DIMENSIONS[field]
            for field in expected)
    for k, row in cov.items():
        require(k in profiles and type(row) is dict, "takeoff_coverage_class")
        e, r, m = (row[x] for x in ("expected_fields", "reported_fields", "missing_fields"))
        require(all(integer(x) for x in (e, r, m)) and r + m == e, "takeoff_coverage_count")
        require(e > 0, "takeoff_empty_class")
        total += e
        present += r
        pos = positive_counts.get(k, 0)
        require(pos <= r, "takeoff_positive_count")
        positive += pos
        by_class[k] = {"expected": e, "reported": r, "positive": pos, "fraction": pos / e}
    reasons = ["wrong_profile_quantity_dimension"] if wrong_dimension else []
    # Historical reports remain readable using their exact original checklist,
    # but the legacy space checklist cannot establish standard floor coverage.
    if t["schema_version"] == 3 and "IFCSPACE" in by_class:
        reasons.append("legacy_space_quantity_profile_unqualified")
    # A bounded source census refusal is not an allowance-controlled warning:
    # even exact artifact qualification cannot override incomplete evidence.
    if "modern_slab_quantity_scope_refusal" in t:
        refusal = t["modern_slab_quantity_scope_refusal"]
        if type(refusal) is str and refusal in (
            "modern_slab_candidate_budget",
            "modern_slab_incomplete_or_bounded_native_owner_read",
            "modern_slab_incomplete_or_bounded_graphics_read",
        ):
            reasons.append("modern_slab_quantity_scope_refusal:" + refusal)
        else:
            # Never echo untrusted, potentially sensitive sidecar contents.
            reasons.append("malformed_modern_slab_quantity_scope_refusal")
    # An explicitly suppressed provisional quantity has no replacement native
    # reference qualification. Exact artifact allowlisting cannot admit it.
    if "suppressed_quantities" in t:
        reasons.append("suppressed_provisional_quantities_unqualified")
    # No tracked estimating profile is not automatically sufficient.
    if total == 0 or positive / total < global_min:
        reasons.append("insufficient_quantity_coverage")
    for klass, limit in class_min.items():
        if klass in by_class and by_class[klass]["fraction"] < limit:
            reasons.append("insufficient_class_quantity_coverage:" + klass)
    return {"expected": total, "reported": present, "positive": positive, "fraction": positive / total if total else None,
            "by_class": by_class}, reasons

def check_profile_scope(model):
    """Count actual non-opening IfcElement occurrences, not only takeoff rows.

    Do not invent expected quantities for elements without a proven estimating
    profile. Opening features are not independently estimated physical
    elements in this writer contract; spaces remain in the existing quantity
    profile but are not included in the physical-element census. A class
    outside PROFILES remains unqualified even if source hashes match.
    """
    counts = Counter(e.is_a().upper() for e in model.by_type("IfcElement")
                     if not e.is_a("IfcOpeningElement"))
    omitted = {k: v for k, v in sorted(counts.items()) if k not in quality.PROFILES}
    total = sum(counts.values())
    supported = total - sum(omitted.values())
    scope = {
        "nonopening_ifc_element_occurrences": total,
        "profile_supported_nonopening_occurrences": supported,
        "unprofiled_nonopening_occurrences": total - supported,
        "profile_supported_nonopening_occurrence_fraction": supported / total if total else None,
        "nonopening_occurrences_by_class": dict(sorted(counts.items())),
        "unprofiled_nonopening_occurrences_by_class": omitted,
    }
    return scope, ["unprofiled_ifc_element_class:" + k for k in omitted]


# Exact public legacy-terrain bytes permitted by the research reader, not
# production qualifications. An independent IFC-side guard protects the site
# aggregate even if all editable diagnostic/quantity/color markers are removed.
_TERRAIN_REVIEW_SOURCE_SHA256 = frozenset((
    "b8649916734ffbaf5eec0a0c374836c9021b65804194bc0efa3886ce796be794",
    "c3805c523b5bec657ac651e2c37e4bbf631df031bd600480316e183643188b0c",
))


def terrain_review_ifc_forbidden(model, source_sha256):
    # Do not extend a fixture-pinned review refusal to unrelated future source
    # files, nor claim a generic terrain detector. Exact source binding is
    # recomputed and rechecked by evaluate().
    if source_sha256 not in _TERRAIN_REVIEW_SOURCE_SHA256:
        return False
    if any(site.Representation is not None for site in model.by_type("IfcSite")):
        return True
    return model.schema == "IFC4" and bool(model.by_type("IfcGeographicElement"))


# Unlike the legacy terrain review above, the selected planar review has no
# fixture-specific source authorization. Its IFC writer reserves this exact
# property-set name exclusively for review (never for native evidence).
_PLANAR_TERRAIN_REVIEW_PSET = "Pset_BIMCollectPlanarTerrainReview"
_PLANAR_TERRAIN_REVIEW_KEY = "planar_terrain_review"
_PLANAR_TERRAIN_REVIEW_REASON = "planar_terrain_review_forbidden"


def planar_terrain_review_ifc_forbidden(model):
    """Refuse any actual reserved Pset, even detached from its occurrence.

    Do not interpret ReviewOnly/ProductionEligible values: missing, invalid
    or contradictory values, duplicate markers, or removal of the defining
    relationship cannot make review evidence production eligible. This scans
    parsed IFC property-set entities, not incidental strings or STEP comments.
    """
    return any(pset.Name == _PLANAR_TERRAIN_REVIEW_PSET
               for pset in model.by_type("IfcPropertySet"))


def check_ifc_occurrence_evidence(model, diag, takeoff, color_elements, limits):
    """Cross-check writer counters against actual exported occurrence identities.

    This is a strict RVT-RS writer contract, not generic IFC validation:
    the native summary counts non-opening emitted BuildingElement records,
    including spaces, and directly aggregated parts can carry a whole's body.
    Do not admit a qualified hash set with absent geometry or incomplete colors
    merely because the independent sidecars are internally well formed.
    """
    occurrences = [e for e in model.by_type("IfcElement") if not e.is_a("IfcOpeningElement")]
    occurrences.extend(model.by_type("IfcSpace"))
    occurrence_ids = {e.GlobalId for e in occurrences}
    body_ids = set()
    source_counts = Counter()
    occurrence_sources = {}
    direct_boxes = set()
    source_boxes = set()
    for occurrence in occurrences:
        oid = occurrence.id()
        rep = getattr(occurrence, "Representation", None)
        body_items = [item for r in getattr(rep, "Representations", ()) or ()
                      if r.RepresentationIdentifier == "Body" for item in r.Items or ()]
        if body_items:
            body_ids.add(oid)
        if any(item.is_a("IfcBoundingBox") for item in body_items):
            direct_boxes.add(oid)
        source = quality.body_source(occurrence)
        occurrence_sources[occurrence.GlobalId] = source
        if source:
            source_counts[source] += 1
            # Record-derived boxes with an independently decoded native
            # profile are intentionally excluded by native diagnostics.
            if oid not in body_ids or source not in quality.BOX_SOURCES:
                continue
            resolved = any(p.is_a("IfcPropertySingleValue") and p.Name == "ProfileResolved"
                           and getattr(p.NominalValue, "wrappedValue", None) is True
                           for ps in quality.direct_psets(occurrence) if ps.is_a("IfcPropertySet")
                           for p in ps.HasProperties or ())
            if not resolved:
                source_boxes.add(oid)
    parts = defaultdict(list)
    for relation in model.by_type("IfcRelAggregates"):
        parts[relation.RelatingObject.id()].extend(e.id() for e in relation.RelatedObjects)
    carried = sum(e.id() not in body_ids and any(x in body_ids for x in parts[e.id()])
                  for e in occurrences)
    actual = {
        "building_elements": len(occurrences),
        "building_elements_with_geometry": len(body_ids),
        "building_elements_carried_by_parts": carried,
    }
    reasons = []
    exported = diag["exported"]
    if any(exported[k] != v for k, v in actual.items()):
        reasons.append("ifc_diagnostic_occurrence_geometry_disagreement")
    if dict(source_counts) != exported["body_sources"]:
        reasons.append("ifc_diagnostic_body_source_disagreement")
    if source_counts["none_toposolid_record_box_withheld"]:
        # A tampered sidecar cannot clear the actual IFC provenance marker.
        reasons.append("native_terrain_coverage_unproven")
    if any(row.get("geometry_source") != occurrence_sources.get(row["ifc_global_id"])
           for row in takeoff["elements"]):
        reasons.append("ifc_takeoff_body_source_disagreement")
    # The color emitter iterates every emitted non-opening BuildingElement
    # record (including spaces), not merely records having decoded colors.
    # Missing/unknown color values are legitimate; missing occurrence rows aren't.
    color_ids = {row["ifc_global_id"] for row in color_elements.values()}
    if len(occurrence_ids) != len(occurrences) or color_ids != occurrence_ids:
        reasons.append("incomplete_color_occurrence_identity")
    if not body_ids:
        reasons.append("empty_ifc_body_geometry")
    if len(source_boxes | direct_boxes) > limits["max_box_bodies"]:
        reasons.append("limit_observed_ifc_box_bodies")
    return {**actual, "color_occurrences": len(color_ids),
            "observed_ifc_box_bodies": len(source_boxes | direct_boxes)}, reasons


def evaluate(policy_path, input_path, converter_sha, paths):
    # Parse policy strictly, including unknown fields and duplicate keys.
    regular_file(policy_path, 16 * 1024 * 1024)
    policy = read_policy(policy_path)
    limits = policy["limits"]
    require(digest_ok(converter_sha), "converter_digest_format")
    regular_file(input_path, limits["max_input_bytes"])
    for name in ARTIFACTS:
        regular_file(paths[name], limits["max_step_bytes"] if name == "ifc" else limits["max_sidecar_bytes"])
    bindings = {"policy_sha256": sha256(policy_path), "input_sha256": sha256(input_path),
                "converter_sha256": converter_sha,
                "artifact_sha256": {n: sha256(paths[n]) for n in ARTIFACTS}}
    reasons = []
    if converter_sha != policy["converter_sha256"]:
        reasons.append("converter_not_qualified")
    record = policy["qualified_sources"].get(bindings["input_sha256"])
    if record is None:
        reasons.append("source_not_qualified")
    elif record["artifacts"] != bindings["artifact_sha256"]:
        reasons.append("artifact_not_qualified")
    diag = quality.read_strict_json(paths["diagnostics"])
    version, diagnostic_counts, rs = check_diagnostics(diag, limits, policy["allowed_unsupported_features"])
    reasons.extend(rs)
    if "terrain_review" in diag or "native_site_surface_exported_review_only" in diag["export_decisions"]["reasons"]:
        reasons.append("native_terrain_review_forbidden")
    if _PLANAR_TERRAIN_REVIEW_KEY in diag:
        reasons.append(_PLANAR_TERRAIN_REVIEW_REASON)
    if record is not None and record["revit_version"] != version:
        reasons.append("release_not_qualified")
    t = quality.read_strict_json(paths["takeoff"])
    if type(t) is dict and "terrain_review" in t:
        reasons.append("native_terrain_review_forbidden")
    if type(t) is dict and _PLANAR_TERRAIN_REVIEW_KEY in t:
        reasons.append(_PLANAR_TERRAIN_REVIEW_REASON)
    coverage, rs = check_coverage(t, policy["minimum_qto_coverage"], policy["minimum_qto_by_class"])
    reasons.extend(rs)
    preflight = quality.step_preflight(paths["ifc"], limits["max_step_bytes"])
    require(preflight is not None, "step_preflight_byte_budget")
    import ifcopenshell
    model = ifcopenshell.open(str(paths["ifc"]))
    if terrain_review_ifc_forbidden(model, bindings["input_sha256"]):
        reasons.append("native_terrain_review_forbidden")
    if planar_terrain_review_ifc_forbidden(model):
        reasons.append(_PLANAR_TERRAIN_REVIEW_REASON)
    coverage["physical_scope"], rs = check_profile_scope(model)
    reasons.extend(rs)
    a = quality.audit(paths["ifc"], paths["takeoff"], paths["diagnostics"],
                      max_step_bytes=limits["max_step_bytes"], max_triangles=limits["max_triangles"],
                      validate_schema=True, sample_limit=0, _loaded_model=model,
                      _takeoff_data=t, _diagnostic_data=diag, _preflight_result=preflight)
    if a["ifc_schema"] != "IFC4":
        reasons.append("unexpected_ifc_schema")
    if a["error_count"] or a["status"] == "fail":
        reasons.append("ifc_self_consistency_failed")
    if a["step_reference_check"]["status"] != "checked" or a["schema_attribute_validation"]["status"] != "checked":
        reasons.append("ifc_validation_incomplete")
    if any(unit["scale_to_si"] != 1.0 for unit in a["project_units"].values()):
        reasons.append("unexpected_ifc_units")
    if a["geometry"]["direct_index_topology"].get("skipped_triangle_sets_budget", 0):
        reasons.append("triangle_budget_exhausted")
    if a["occurrences_indexed_for_quantity_check"] == 0:
        reasons.append("empty_ifc_occurrences")
    if any(n > policy["allowed_audit_warning_counts"].get(code, 0)
           for code, n in a["findings"]["warning"].items()):
        reasons.append("unapproved_ifc_audit_warning")
    # BodySource can prove review geometry even if a diagnostic is tampered.
    if any(k.startswith("research_") and v
           for k, v in a["geometry"]["unique_explicit_body_source_by_name"].items()):
        reasons.append("review_geometry_forbidden")
    colors = quality.read_strict_json(paths["colors"])
    if type(colors) is dict and "terrain_review" in colors:
        reasons.append("native_terrain_review_forbidden")
    if type(colors) is dict and _PLANAR_TERRAIN_REVIEW_KEY in colors:
        reasons.append(_PLANAR_TERRAIN_REVIEW_REASON)
    _, _, elements, _ = verify_colors.validate_report(colors)
    c = verify_colors.compare_elements(elements, model, strict=True)
    if c.get("report_guid_missing", 0):
        reasons.append("unlinked_color_report_rows")
    observed, rs = check_ifc_occurrence_evidence(model, diag, t, elements, limits)
    reasons.extend(rs)
    # No positive claim when input or outputs changed during the check.
    if bindings != {"policy_sha256": sha256(policy_path), "input_sha256": sha256(input_path),
                    "converter_sha256": converter_sha, "artifact_sha256": {n: sha256(paths[n]) for n in ARTIFACTS}}:
        reasons.append("artifact_changed_during_validation")
    admitted = not reasons
    return {"schema_version": 1, "status": "admitted" if admitted else "fallback",
            "admitted": admitted, "reasons": sorted(set(reasons)), "bindings": bindings,
            "revit_version": version, "qualification_evidence_sha256": record["reference_evidence_sha256"] if record else None,
            "diagnostic_counts": diagnostic_counts, "quantity_coverage": coverage,
            "audit": {"status": a["status"], "error_count": a["error_count"], "warning_count": a["warning_count"],
                      "findings": a["findings"], "occurrence_count": a["occurrences_indexed_for_quantity_check"]},
            "color_identity": c, "observed_occurrence_geometry": observed, "limits": LIMITS_TEXT}

def atomic_json(path, data):
    # No pre-existing destination may be overwritten (job directory is fresh).
    path = Path(path)
    fd, temp = tempfile.mkstemp(prefix=".gate-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf8") as f:
            json.dump(data, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.link(temp, path)
    finally:
        os.unlink(temp)

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in (*ARTIFACTS, "policy", "report", "input"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--converter-sha256", required=True)
    args = p.parse_args(argv)
    try:
        result = evaluate(args.policy, args.input, args.converter_sha256,
                          {n: getattr(args, n) for n in ARTIFACTS})
    except Exception as exc:
        # Do not surface potentially sensitive parser messages or paths.
        result = {"schema_version": 1, "status": "input_error", "admitted": False,
                  "reasons": ["validation_input_error"], "error_type": type(exc).__name__, "limits": LIMITS_TEXT}
        if isinstance(exc, quality.StepEnvelopeError):
            result["step_preflight_error"] = exc.code
    try:
        atomic_json(args.report, result)
    except OSError:
        print("Gate report could not be published", file=sys.stderr)
        return 1
    return 0 if result["admitted"] else (2 if result["status"] == "fallback" else 1)

if __name__ == "__main__":
    raise SystemExit(main())
