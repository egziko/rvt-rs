#!/usr/bin/env python3
"""M17 emitted MEP body coverage inventory (read-only, not native fidelity).

Use explicit IFC source/refusal evidence and actual Body items. Record boxes
are not native geometry, rectangular extrusions alone do not prove a fallback,
and a container drawn by its children is not an independently missing shape.
No source data or candidate rows are published by default.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

from rvt_ifc_quality import BOX_SOURCES, direct_psets, kind

RECORD_SET = "RvtElementRecordGeometry"
OTHER_SET = "Other"
# Exact English category labels from src/research/partition_element_records.rs.
MEP_CATEGORIES = {
    "Electrical Equipment", "Electrical Fixtures", "Lighting Fixtures",
    "Mechanical Equipment", "Plumbing Fixtures", "Ducts", "Duct Fittings",
    "Air Terminals", "Flex Ducts", "Pipes", "Pipe Fittings", "Pipe Accessories",
    "Lighting Devices", "Sprinklers", "Pipe Insulations", "Duct Insulations",
    "Cable Tray Fittings", "Conduit Fittings", "Cable Trays", "Plumbing Equipment",
    "Conduits",
}
# Explicit class labels whose converter mappings in src/ifc/category_map.rs
# may produce proxies or covering elements, not only IfcDistributionElement.
MEP_NATIVE_CLASSES = {
    "ElectricalEquipment", "ElectricalFixture", "LightingFixture",
    "MechanicalEquipment", "PlumbingFixture", "Duct", "DuctFitting",
    "DuctTerminal", "FlexDuct", "Pipe", "PipeFitting", "PipeAccessory",
    "DuctAccessory", "PipeInsulation", "DuctInsulation", "LightingDevice",
    "FireAlarmDevice", "DataDevice", "CommunicationDevice", "Sprinkler",
    "Conduit", "ConduitFitting", "CableTray", "CableTrayFitting",
    "PlumbingEquipment",
}
SOURCE_BACKED = {"saved_graphics_mesh", "family_extrusions", "family_revolution",
                 "partition_pipe_axis", "native_duct_line"}
REVIEW_SOURCE = "research_review_native_faceted_surface"
ASSEMBLY_REFUSAL = "not_a_candidate: whole_drawn_by_its_parts"
ASSEMBLY_SOURCE = "none_nested_parts_only"
TRUE_BOX = {"record_box_body", "explicit_ifc_box_body"}
CANDIDATE = TRUE_BOX | {"box_profile_unverified", "box_assembly_unverified",
                       "box_partial_profile", "missing_body",
                       "invalid_or_empty_body", "assembly_claim_unverified"}
CONTROL = {"source_declared_shape"}
BODY_STAGE = {"body_left_as_box", "body_not_drawn"}


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def props(element):
    """Direct named source psets only; duplicate property values are ambiguous."""
    found = defaultdict(list)
    for pset in direct_psets(element):
        if not kind(pset, "IfcPropertySet"):
            continue
        for prop in getattr(pset, "HasProperties", ()) or ():
            if pset.Name not in (RECORD_SET, OTHER_SET):
                if pset.Name is None:
                    continue
                # Do not accept arbitrary user-defined BodySource in other sets.
                continue
            if not kind(prop, "IfcPropertySingleValue"):
                # Duplicate/malformed selected record fields also remain ambiguous.
                found[(pset.Name, prop.Name)].append(None)
                continue
            val = getattr(getattr(prop, "NominalValue", None), "wrappedValue", None)
            found[(pset.Name, prop.Name)].append(val)
    return found


def field(values, pset, name, typ):
    choices = values.get((pset, name), [])
    if not choices:
        return None, "missing"
    if len(choices) != 1 or type(choices[0]) is not typ:
        return None, "ambiguous"
    return choices[0], "explicit"


def mep_basis(element, values):
    category, _ = field(values, OTHER_SET, "Category", str)
    native, _ = field(values, RECORD_SET, "RevitClass", str)
    basis = []
    if kind(element, "IfcDistributionElement"):
        basis.append("ifc_distribution_element")
    if category in MEP_CATEGORIES:
        basis.append("exact_native_category")
    if native in MEP_NATIVE_CLASSES:
        basis.append("exact_native_class")
    return basis, category, native


def representation_observation(element, max_depth=32, max_items=10000):
    """Walk Body shape representation maps, not geometry or visual proxies."""
    rep = getattr(element, "Representation", None)
    reps = getattr(rep, "Representations", ()) or ()
    bodies = [r for r in reps if getattr(r, "RepresentationIdentifier", None) == "Body"]
    leaves, routes, profiles = Counter(), Counter(), Counter()
    errors = Counter()
    visited = 0

    def visit(item, mapped, active, depth):
        nonlocal visited
        visited += 1
        if visited > max_items:
            errors["body_item_budget"] += 1
            return
        if depth > max_depth:
            errors["mapped_depth_budget"] += 1
            return
        if item is None:
            errors["null_body_item"] += 1
            return
        if kind(item, "IfcMappedItem"):
            routes["mapped_item_occurrences"] += 1
            source = getattr(item, "MappingSource", None)
            shape = getattr(source, "MappedRepresentation", None)
            if shape is None or not getattr(shape, "Items", None):
                errors["broken_or_empty_mapping"] += 1
                return
            ident = shape.id()
            if ident in active:
                errors["mapping_cycle"] += 1
                return
            for child in shape.Items:
                visit(child, True, active | {ident}, depth + 1)
            return
        leaves[item.is_a()] += 1
        routes["mapped_leaf_occurrences" if mapped else "direct_leaf_occurrences"] += 1
        if kind(item, "IfcSweptAreaSolid"):
            profile = getattr(item, "SweptArea", None)
            profiles[profile.is_a() if profile is not None else "missing"] += 1

    for body in bodies:
        items = getattr(body, "Items", ()) or ()
        if not items:
            errors["empty_body_representation"] += 1
        for item in items:
            visit(item, False, {body.id()}, 0)
    if visited > max_items:
        # No partial item walk is promoted as a valid resolved body.
        errors["body_item_budget"] = 1
    return {
        "body_representations": len(bodies),
        "non_body_representations": len(reps) - len(bodies),
        "leaves": dict(sorted(leaves.items())),
        "routes": dict(sorted(routes.items())),
        "swept_profiles": dict(sorted(profiles.items())),
        "errors": dict(sorted(errors.items())),
    }


def has_resolved_body(obs):
    return bool(obs["body_representations"] and obs["leaves"] and not obs["errors"])


def classify(source, profile, refusal, obs, assembly_claim=False, drawn_parts=0):
    """Disjoint categories. The actual body and explicit source label both matter."""
    valid = has_resolved_body(obs)
    if assembly_claim and drawn_parts:
        return "assembly_parts_drawn"
    if assembly_claim:
        if source in BOX_SOURCES and valid:
            return "box_assembly_unverified"
        return "assembly_claim_unverified"
    if not obs["body_representations"]:
        return "missing_body"
    if not valid:
        return "invalid_or_empty_body"
    # Explicit IfcBoundingBox as a Body leaf is not a complete shape. A
    # bounding box in a separate non-Body representation is not considered.
    if obs["leaves"].get("IfcBoundingBox"):
        return "explicit_ifc_box_body"
    if source in BOX_SOURCES:
        if profile is True:
            return "box_partial_profile"
        if profile is False or (isinstance(refusal, str) and
                refusal != ASSEMBLY_REFUSAL):
            return "record_box_body"
        return "box_profile_unverified"
    if source == REVIEW_SOURCE:
        return "review_only_shape"
    if source in SOURCE_BACKED:
        return "source_declared_shape"
    return "unclassified_body_source"


def aggregate_children(model):
    children = defaultdict(set)
    relation_errors = Counter()
    for rel in model.by_type("IfcRelAggregates"):
        whole = getattr(rel, "RelatingObject", None)
        if not kind(whole, "IfcElement"):
            continue  # spatial hierarchy is not a physical assembly
        for part in getattr(rel, "RelatedObjects", ()) or ():
            if not kind(part, "IfcElement"):
                relation_errors["non_element_part"] += 1
                continue
            if whole.id() == part.id():
                relation_errors["self_aggregate"] += 1
                continue
            children[whole.id()].add(part.id())
    return children, relation_errors


def descendants(start, children, budget=100000):
    """Bounded cycle-aware graph walk; returning siblings twice is not a cycle."""
    visited, active = set(), {start}
    stack = [(start, iter(children.get(start, ()))) ]
    while stack:
        _, it = stack[-1]
        try:
            child = next(it)
        except StopIteration:
            node, _ = stack.pop()
            active.remove(node)
            continue
        if child in active:
            return set(), "aggregate_cycle"
        if child in visited:
            continue
        visited.add(child)
        if len(visited) > budget:
            return set(), "aggregate_budget"
        active.add(child)
        stack.append((child, iter(children.get(child, ()))))
    return visited, None


def report_maps(takeoff, diagnostics):
    rows, decisions = defaultdict(list), defaultdict(list)
    if takeoff is not None:
        if type(takeoff.get("schema_version")) is not int or takeoff["schema_version"] not in (3, 4) or not isinstance(takeoff.get("elements"), list):
            raise ValueError("expected takeoff schema 3 or 4")
        for row in takeoff["elements"]:
            if not isinstance(row, dict):
                raise ValueError("malformed takeoff row")
            guid = row.get("ifc_global_id")
            if isinstance(guid, str) and guid:
                rows[guid].append(row)
    bounded = {}
    if diagnostics is not None:
        log = diagnostics.get("export_decisions")
        if not isinstance(log, dict) or not isinstance(log.get("entries"), list):
            raise ValueError("diagnostics require --export-decisions")
        for row in log["entries"]:
            if not isinstance(row, dict):
                raise ValueError("malformed decision entry")
            if row.get("stage") in BODY_STAGE:
                ident = row.get("element_id")
                klass = row.get("class")
                if type(ident) is int and isinstance(klass, str):
                    decisions[(str(ident), klass.upper())].append(row)
        bounded = {"recorded_entries": len(log["entries"]),
                   "dropped": log.get("dropped"),
                   "cap_per_reason": log.get("cap_per_reason")}
    return rows, decisions, bounded


def audit_model(model, takeoff=None, diagnostics=None, sample_limit=0):
    if type(sample_limit) is not int or not 0 <= sample_limit <= 1000:
        raise ValueError("sample limit must be 0..1000")
    elements = {e.id(): e for e in model.by_type("IfcElement")}
    children, relation_errors = aggregate_children(model)
    prop_cache, body_cache, basis_cache = {}, {}, {}
    tag_counts, guid_counts = Counter(), Counter()

    def values(idx):
        if idx not in prop_cache:
            prop_cache[idx] = props(elements[idx])
        return prop_cache[idx]

    def body(idx):
        if idx not in body_cache:
            body_cache[idx] = representation_observation(elements[idx])
        return body_cache[idx]

    def selection(idx):
        if idx not in basis_cache:
            basis_cache[idx] = mep_basis(elements[idx], values(idx))
        return basis_cache[idx]

    for idx, e in elements.items():
        tag = getattr(e, "Tag", None)
        guid = getattr(e, "GlobalId", None)
        if isinstance(tag, str) and tag:
            tag_counts[tag] += 1
        if isinstance(guid, str) and guid:
            guid_counts[guid] += 1
    selected = {idx for idx in elements if selection(idx)[0]}
    original_scope = set(selected)
    descendant_cache = {}
    for idx in sorted(children):
        desc, error = descendants(idx, children)
        descendant_cache[idx] = (desc, error)
        v = values(idx)
        source, _ = field(v, RECORD_SET, "BodySource", str)
        refusal, _ = field(v, RECORD_SET, "SavedMeshRefusal", str)
        parent_claim = (kind(elements[idx], "IfcElementAssembly") or
                        source == ASSEMBLY_SOURCE or refusal == ASSEMBLY_REFUSAL)
        if parent_claim and desc & original_scope:
            selected.add(idx)
    take_rows, decisions, bounded = report_maps(takeoff, diagnostics)
    totals, body_sources, refusals, leaves, profiles, routes = (
        Counter() for _ in range(6))
    by_class, by_category, by_refusal, by_basis = (
        defaultdict(Counter) for _ in range(4))
    errors, warnings, samples = Counter(), Counter(), defaultdict(list)
    fallback_families = set()
    fallback_type_ids = defaultdict(set)
    native_type_rows = 0
    for idx in sorted(selected):
        e = elements[idx]
        vals = values(idx)
        scope, native_category, native_class = selection(idx)
        if idx not in original_scope:
            scope = ["aggregate_of_mep_elements"]
        source, source_state = field(vals, RECORD_SET, "BodySource", str)
        refusal, refusal_state = field(vals, RECORD_SET, "SavedMeshRefusal", str)
        profile, profile_state = field(vals, RECORD_SET, "ProfileResolved", bool)
        family, _ = field(vals, RECORD_SET, "FamilyName", str)
        typename, _ = field(vals, RECORD_SET, "TypeName", str)
        type_id, type_id_state = field(vals, OTHER_SET, "Type Id", str)
        valid_type_id = (isinstance(type_id, str) and type_id.isascii() and type_id.isdecimal()
                         and not type_id.startswith("0") and 0 < len(type_id) <= 20
                         and int(type_id) <= 2**64-1)
        if not valid_type_id:
            type_id = None
        obs = body(idx)
        desc, error = descendant_cache.get(idx, (set(), None))
        # An explicit part-drawn claim is necessary even for an aggregate.
        # An inferred assembly is accepted only if it has no independent Body.
        assembly_claim = (source == ASSEMBLY_SOURCE or refusal == ASSEMBLY_REFUSAL or
                          kind(e, "IfcElementAssembly") and not obs["body_representations"])
        drawn = sum(has_resolved_body(body(j)) for j in desc if j in elements) if assembly_claim else 0
        state = classify(source, profile, refusal, obs, assembly_claim, drawn)
        totals[state] += 1
        cls = e.is_a()
        by_class[cls][state] += 1
        cat = native_category if native_category in MEP_CATEGORIES else "unknown_or_other_category"
        by_category[cat][state] += 1
        for b in scope:
            by_basis[b][state] += 1
        if state in TRUE_BOX:
            if family is not None and typename is not None:
                fallback_families.add((cls, family, typename))
            if type_id is not None:
                native_type_rows += 1
                fallback_type_ids[type_id].add((cls, family, typename))
            elif type_id_state == "ambiguous":
                warnings["ambiguous_fallback_native_type_id"] += 1
        body_sources[source or "unknown"] += 1
        if source_state == "ambiguous":
            warnings["ambiguous_body_source"] += 1
        if profile_state == "ambiguous":
            warnings["ambiguous_profile_resolution"] += 1
        if refusal_state == "ambiguous":
            warnings["ambiguous_saved_mesh_refusal"] += 1
        if refusal is not None:
            refusals[refusal] += 1
            by_refusal[refusal][state] += 1
        leaves.update(obs["leaves"])
        profiles.update(obs["swept_profiles"])
        routes.update(obs["routes"])
        if obs["body_representations"]:
            totals["body_representation_present"] += 1
        else:
            totals["no_body_representation"] += 1
        if assembly_claim:
            totals["assembly_claims"] += 1
            totals["assembly_claims_with_aggregate_body_descendant"] += bool(drawn)
            totals["assembly_claims_with_own_body"] += bool(obs["body_representations"])
            if error:
                warnings[error] += 1
        warnings.update(obs["errors"])

        guid = getattr(e, "GlobalId", None)
        tag = getattr(e, "Tag", None)
        valid_guid = isinstance(guid, str) and guid and guid_counts[guid] == 1
        valid_tag = isinstance(tag, str) and tag and tag_counts[tag] == 1
        if not valid_guid:
            errors["missing_or_duplicate_ifc_guid"] += 1
        if not valid_tag:
            warnings["missing_or_nonunique_tag"] += 1
        if takeoff is not None:
            matches = take_rows.get(guid, []) if valid_guid else []
            if len(matches) == 1:
                row = matches[0]
                totals["takeoff_rows_matched_guid"] += 1
                if row.get("ifc_class") != cls.upper():
                    errors["takeoff_class_mismatch"] += 1
                if tag is not None and str(row.get("element_id")) != str(tag):
                    errors["takeoff_tag_mismatch"] += 1
                rs = row.get("geometry_source")
                if source is not None and rs != source:
                    errors["takeoff_body_source_mismatch"] += 1
                if rs is not None and source is None:
                    warnings["takeoff_source_not_explicit_in_record_pset"] += 1
                if type(row.get("bounding_box_approximation")) is not bool or (
                    row["bounding_box_approximation"] != (rs in BOX_SOURCES)
                ):
                    errors["takeoff_box_flag_mismatch"] += 1
            elif matches:
                errors["duplicate_takeoff_guid"] += 1
            else:
                totals["takeoff_row_absent_or_unmatched"] += 1
        matched = decisions.get((tag, cls.upper()), []) if valid_tag else []
        if matched:
            totals["diagnostic_body_decisions_matched_tag_class"] += 1
            totals["diagnostic_body_decision_rows"] += len(matched)
        decision_reasons = sorted({str(r.get("reason")) for r in matched})
        if state in CANDIDATE | CONTROL and sample_limit and len(samples[state]) < sample_limit:
            samples[state].append({
                "step_id": idx, "element_id": tag, "ifc_guid": guid,
                "ifc_class": cls, "native_class": native_class,
                "native_category": native_category, "family": family, "type": typename,
                "native_type_id": type_id,
                "source": source, "profile_resolved": profile, "refusal": refusal,
                "body": obs, "body_decision_reasons": decision_reasons,
                "instance_identity_usable": bool(valid_guid and valid_tag),
            })
    inconsistent_type_labels = sum(len(labels) > 1 for labels in fallback_type_ids.values())
    if inconsistent_type_labels:
        warnings["fallback_type_id_multiple_class_or_label_groups"] += inconsistent_type_labels
    classifications = {k: totals[k] for k in sorted(set(CANDIDATE) | CONTROL |
                {"assembly_parts_drawn", "unclassified_body_source", "review_only_shape"})}
    if sum(classifications.values()) != len(selected):
        raise ValueError("classification accounting mismatch")
    nested = lambda d: {k: dict(sorted(v.items())) for k, v in sorted(d.items())}
    result = {
        "schema_version": 1, "status": "fail" if errors else "pass_with_warnings" if warnings else "pass",
        "scope": "emitted IfcElement occurrences; IFC distribution class, exact native MEP category/class, or explicit MEP-parts container",
        "selected_occurrences": len(selected),
        "classifications": classifications,
        "actual_box_fallback_candidates": sum(classifications[k] for k in TRUE_BOX),
        "source_declared_shape_occurrences": classifications["source_declared_shape"],
        "source_shape_accuracy_proven": False,
        "fallback_unique_named_family_type_class_groups": len(fallback_families),
        "fallback_rows_with_exact_native_type_id": native_type_rows,
        "fallback_model_local_native_type_id_groups": len(fallback_type_ids),
        "fallback_native_type_groups_multiple_class_or_label_groups": inconsistent_type_labels,
        "by_ifc_class": nested(by_class), "by_native_category": nested(by_category),
        "by_scope_basis_nonexclusive": nested(by_basis),
        "body_source_observations": dict(sorted(body_sources.items())),
        "saved_mesh_refusal_observations": dict(sorted(refusals.items())),
        "by_saved_mesh_refusal": nested(by_refusal),
        "body_leaf_type_occurrences": dict(sorted(leaves.items())),
        "swept_profile_type_occurrences": dict(sorted(profiles.items())),
        "representation_routes": dict(sorted(routes.items())),
        "other_observations": {k:v for k,v in sorted(totals.items()) if k not in classifications},
        "aggregate_relation_errors": dict(sorted(relation_errors.items())),
        "diagnostic_export_decision_log_bounded": bounded,
        "errors": dict(sorted(errors.items())), "warnings": dict(sorted(warnings.items())),
        "limitations": [
            "No IFC geometry, RVT data, source facet, native port location or quantity is changed or certified.",
            "Source-declared geometry is not proof of complete, connected, reference-accurate geometry.",
            "Bounding rectangle sweeps alone do not prove fallback; only explicit source/profile/refusal or IfcBoundingBox in Body does.",
            "An assembly claim with a represented descendant is separated from independent shape candidates; this does not prove all parts are represented.",
            "IfcDistributionPort, spaces, type objects, native omitted elements and unclassified proxies are outside scope.",
            "Takeoff does not contain every IFC class; absence of a row is not proof of missing geometry.",
            "Diagnostic export decisions are bounded samples, joined only by unique occurrence Tag and exact IFC class; absence is not evidence of no refusal.",
            "Type grouping uses the unique positive decimal Other.Type Id property within this IFC, not a guessed family-name match.",
        ],
    }
    if sample_limit:
        result["local_only_candidate_and_control_samples"] = dict(sorted(samples.items()))
    return result


def audit(ifc, diagnostics, takeoff, sample_limit=0):
    import ifcopenshell
    model = ifcopenshell.open(str(ifc))
    diag = json.loads(Path(diagnostics).read_text()) if diagnostics else None
    report = json.loads(Path(takeoff).read_text()) if takeoff else None
    result = audit_model(model, report, diag, sample_limit)
    result["schema"] = model.schema
    result["artifact_sha256"] = {"model.ifc": digest(ifc)}
    if diagnostics:
        result["artifact_sha256"]["diagnostics.json"] = digest(diagnostics)
    if takeoff:
        result["artifact_sha256"]["takeoff.json"] = digest(takeoff)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ifc", type=Path)
    p.add_argument("--diagnostics", type=Path)
    p.add_argument("--takeoff", type=Path)
    p.add_argument("--sample-limit", type=int, default=0,
        help="include local-only candidate/control identities per class state, never publish project samples")
    args = p.parse_args()
    result = audit(args.ifc, args.diagnostics, args.takeoff, args.sample_limit)
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(result["status"] == "fail")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as err:
        sys.exit("M17 MEP coverage audit refused: " + str(err))
