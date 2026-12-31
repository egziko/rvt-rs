#!/usr/bin/env python3
"""Self-consistency audit of RVT-RS IFC output; no native IFC reference required.

No recovered quantity, source-faithfulness or complete geometric accuracy is
certified by this audit. Direct indexed topology is measured, not repaired.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
import sys

from quantity_oracle import DIMENSIONS, LEGACY_PROFILES, PROFILES, dimensional_qtos
from quantity_oracle import finite_number, project_units, scale

GUID = re.compile(r"^[0-3][0-9A-Za-z_$]{21}$")
# Ignore #123 in STEP strings, doubled apostrophes, binary strings, comments.
# Match a definition only when the numeric token is followed by an equals sign.
STEP_TOKEN = re.compile(rb"'(?:''|[^'])*'|\"[^\"]*\"|/\*[\s\S]*?\*/|#([0-9]+)(\s*=)?")
BOX_SOURCES = {
    "partition_element_record_bbox", "partition_beam_box_along_axis",
    "partition_family_instance_turned_box", "partition_family_instance_oriented_box",
}
UNITS = {"m", "m2", "m3"}
VALUE_TOL = 5.1e-7  # RVT-RS STEP writer rounds dimensional SI values to 6 decimals.
SCHEMAS = {"IFC4", "IFC2X3", "IFC4X3"}
NUMERIC_QTO = {
    "IfcQuantityLength": "LengthValue", "IfcQuantityArea": "AreaValue",
    "IfcQuantityVolume": "VolumeValue", "IfcQuantityCount": "CountValue",
    "IfcQuantityWeight": "WeightValue", "IfcQuantityTime": "TimeValue",
    "IfcQuantityNumber": "NumberValue",
}


@dataclass
class Findings:
    sample_limit: int = 0
    counts: dict = field(default_factory=lambda: {
        "error": Counter(), "warning": Counter(), "info": Counter()})
    samples: dict = field(default_factory=lambda: defaultdict(list))

    def add(self, severity, code, identity=None, count=1):
        if count <= 0:
            return
        self.counts[severity][code] += count
        key = f"{severity}:{code}"
        if identity is not None and len(self.samples[key]) < self.sample_limit:
            self.samples[key].append(str(identity))

    def report(self):
        result = {"status": "fail" if self.counts["error"] else
                  ("pass_with_warnings" if self.counts["warning"] else "pass")}
        result.update({f"{k}_count": sum(v.values()) for k, v in self.counts.items()})
        result["findings"] = {k: dict(sorted(v.items())) for k, v in self.counts.items()}
        if self.sample_limit:
            result["step_or_guid_samples"] = {k: v for k, v in sorted(self.samples.items()) if v}
        return result


def step_references(path, max_bytes):
    """Read standard local IFC STEP identifiers; never silently ignore skipped scan."""
    nbytes = path.stat().st_size
    if nbytes > max_bytes:
        return None
    definitions, refs, duplicate = set(), set(), set()
    for token in STEP_TOKEN.finditer(path.read_bytes()):
        if token.group(1) is None:
            continue
        number = int(token.group(1))
        if token.group(2):
            if number in definitions:
                duplicate.add(number)
            definitions.add(number)
        else:
            refs.add(number)
    return definitions, refs - definitions, duplicate


def kind(entity, name):
    return entity is not None and entity.is_a(name)


def by_type(model, typename):
    # A type absent from an older schema is out of scope, not an empty error.
    try:
        return model.by_type(typename)
    except RuntimeError:
        return []


def step_id(entity):
    return f"#{entity.id()}"


def direct_psets(entity):
    for rel in getattr(entity, "IsDefinedBy", ()) or ():
        if not kind(rel, "IfcRelDefinesByProperties"):
            continue
        defs = rel.RelatingPropertyDefinition
        if not isinstance(defs, (list, tuple)):
            defs = [defs]
        yield from (d for d in defs if d is not None)


def body_source(entity):
    """Exact single-valued exported BodySource, not a guessed mesh shape."""
    sources = []
    for pset in direct_psets(entity):
        if not kind(pset, "IfcPropertySet"):
            continue
        for prop in pset.HasProperties or ():
            if (kind(prop, "IfcPropertySingleValue") and prop.Name == "BodySource"):
                value = getattr(getattr(prop, "NominalValue", None), "wrappedValue", None)
                if isinstance(value, str):
                    sources.append(value)
    return sources[0] if len(sources) == 1 else None


def geometry_inventory(model):
    classes, shapes, sources = Counter(), Counter(), Counter()
    for product in model.by_type("IfcProduct"):
        classes[product.is_a()] += 1
        source = body_source(product)
        if source:
            sources[source] += 1
            if source in BOX_SOURCES:
                shapes["products_with_explicit_box_source"] += 1
        reps = getattr(getattr(product, "Representation", None), "Representations", ()) or ()
        bodies = [r for r in reps if getattr(r, "RepresentationIdentifier", None) == "Body"]
        shapes["products_with_body_representation" if bodies else "products_without_body_representation"] += 1
        if any(kind(item, "IfcBoundingBox") for rep in reps for item in (rep.Items or ())):
            shapes["products_with_direct_ifc_boundingbox_item"] += 1
        if any(kind(item, "IfcMappedItem") for rep in bodies for item in (rep.Items or ())):
            shapes["products_with_mapped_body_item"] += 1
    return {"product_classes": dict(sorted(classes.items())),
            "representation_observations": dict(sorted(shapes.items())),
            "unique_explicit_body_source_by_name": dict(sorted(sources.items()))}


def audit_triangles(coords, indices, pni=None):
    """Measure index topology; PnIndex is an indirection, not vertex welding.

    Result is not a volumetric or self-intersection test. Exactly collinear
    triangles are counted, with no arbitrary near-degeneracy tolerance.
    """
    out = Counter()
    if not coords or any(len(point) != 3 or not all(finite_number(v) for v in point)
                         for point in coords):
        out["invalid_coordinate_list"] += 1
        return out
    if pni is not None and (not pni or any(type(v) is not int or not 1 <= v <= len(coords) for v in pni)):
        out["invalid_point_indirection"] += 1
        return out
    n = len(pni) if pni is not None else len(coords)
    edges, faces = Counter(), Counter()
    orientation = Counter()
    for face in indices:
        out["triangles"] += 1
        if len(face) != 3 or any(type(v) is not int or not 1 <= v <= n for v in face):
            out["invalid_triangle_indices"] += 1
            continue
        a, b, c = [pni[k-1] if pni is not None else k for k in face]
        if len({a,b,c}) != 3:
            out["repeated_vertex_triangle"] += 1
            continue
        origin, end, third = [coords[v-1] for v in (a,b,c)]
        ab = [end[i]-origin[i] for i in range(3)]
        ac = [third[i]-origin[i] for i in range(3)]
        cross = [ab[1]*ac[2]-ab[2]*ac[1], ab[2]*ac[0]-ab[0]*ac[2], ab[0]*ac[1]-ab[1]*ac[0]]
        if not all(math.isfinite(v) for v in cross):
            out["nonfinite_triangle_cross_product"] += 1
            continue
        if not any(cross):
            out["exact_zero_area_triangle"] += 1
        faces[tuple(sorted((a,b,c)))] += 1
        for x,y in ((a,b),(b,c),(c,a)):
            k = min(x,y),max(x,y)
            edges[k] += 1
            orientation[k] += 1 if x < y else -1
    out["duplicate_triangle_occurrences"] = sum(v-1 for v in faces.values())
    out["boundary_edges"] = sum(v == 1 for v in edges.values())
    out["nonmanifold_edges"] = sum(v > 2 for v in edges.values())
    out["opposite_winding_failure_edges"] = sum(v == 2 and orientation[k] != 0 for k,v in edges.items())
    return out


def geometry_topology(model, findings, max_triangles):
    stats = Counter()
    budget = max_triangles
    for mesh in by_type(model,"IfcTriangulatedFaceSet"):
        stats["triangulated_face_sets"] += 1
        tris = mesh.CoordIndex or ()
        # Whole face sets are either tested in full or not tested.
        if len(tris) > budget:
            stats["skipped_triangle_sets_budget"] += 1
            stats["skipped_triangles_budget"] += len(tris)
            continue
        budget -= len(tris)
        stats["audited_triangle_sets"] += 1
        coords = getattr(mesh.Coordinates, "CoordList", ())
        result = audit_triangles(coords, tris, getattr(mesh, "PnIndex", None))
        stats.update(result)
        closed = getattr(mesh, "Closed", None)
        stats["declared_closed_sets" if closed is True else
              "declared_open_sets" if closed is False else "closure_unspecified_sets"] += 1
        for key in ("invalid_coordinate_list", "invalid_point_indirection", "invalid_triangle_indices",
                    "nonfinite_triangle_cross_product"):
            if result[key]:
                findings.add("error", key, step_id(mesh), result[key])
        for key in ("repeated_vertex_triangle", "exact_zero_area_triangle",
                    "duplicate_triangle_occurrences", "nonmanifold_edges", "opposite_winding_failure_edges"):
            if result[key]:
                findings.add("warning", key, step_id(mesh), result[key])
        if closed is True and any(result[k] for k in ("boundary_edges", "nonmanifold_edges",
                                                       "opposite_winding_failure_edges")):
            # Coordinate welding/boolean union could change this finding; do
            # not promote a closed claim or reject an otherwise valid surface.
            findings.add("warning", "declared_closed_index_topology_unproven", step_id(mesh))
        if closed is not True and result["boundary_edges"]:
            stats["not_declared_closed_sets_with_boundary_edges"] += 1
    for typename in ("IfcPolygonalFaceSet", "IfcFacetedBrep", "IfcAdvancedBrep",
                     "IfcExtrudedAreaSolid", "IfcBooleanResult"):
        stats[f"not_topologically_audited_{typename}"] = len(by_type(model,typename))
    if stats["skipped_triangle_sets_budget"]:
        findings.add("warning", "triangle_budget_exhausted", count=stats["skipped_triangle_sets_budget"])
    return dict(sorted(stats.items()))


def quantity_inventory(model, occurrences, units, findings):
    counts, per_class, normalized = Counter(), defaultdict(Counter), {}
    for guid, element in occurrences.items():
        label = element.is_a()
        stat = per_class[label]
        seen = set()
        for qset in direct_psets(element):
            if not kind(qset,"IfcElementQuantity"):
                continue
            for q in qset.Quantities or ():
                key = qset.Name, q.Name
                stat["instance_quantity_occurrences"] += 1
                if key in seen:
                    findings.add("error", "duplicate_instance_quantity_key", guid)
                seen.add(key)
                attr = NUMERIC_QTO.get(q.is_a())
                if not attr:
                    stat["other_or_composite_quantities_not_audited"] += 1
                    continue
                raw = getattr(q, attr, None)
                if not finite_number(raw) or raw < 0:
                    findings.add("error", "negative_or_nonfinite_quantity", guid)
                elif raw == 0:
                    # Zero may be legitimate IFC; it is not useful positive
                    # estimating evidence. Never mark it as positive coverage.
                    stat["zero_quantities"] += 1
                    findings.add("warning", "zero_quantity_not_positive", guid)
                else:
                    stat["positive_numeric_quantities"] += 1
        vals, si, unresolved = dimensional_qtos(element, units)
        normalized[guid] = (vals,si,unresolved)
        stat["resolved_dimensional_quantities"] += len(vals)
        stat["unresolved_dimensional_quantities"] += len(unresolved)
        for why in unresolved.values():
            if why == "unsupported_or_missing_unit":
                findings.add("error", "unresolved_dimensional_unit", guid)
            # other conditions already reported above. Overflow in unit
            # multiplication can be absent from the raw-value check.
            if why == "invalid_quantity":
                findings.add("error", "invalid_normalized_dimensional_quantity", guid)
    for stat in per_class.values():
        counts.update(stat)
    return normalized, {"totals": dict(sorted(counts.items())),
                        "by_class": {k: dict(sorted(v.items())) for k,v in sorted(per_class.items())}}


def valid_value(data, positive=False):
    return (isinstance(data,dict) and finite_number(data.get("value")) and
            (data["value"] > 0 if positive else data["value"] >= 0)
            and data.get("unit") in UNITS and isinstance(data.get("source"),str)
            and bool(data["source"]))


def close(a,b):
    return finite_number(a) and finite_number(b) and math.isclose(a,b,rel_tol=1e-12,abs_tol=VALUE_TOL)


def check_takeoff(report, occurrences, normalized, findings):
    stats = Counter()
    if not isinstance(report,dict) or report.get("schema_version") not in (1,2,3):
        findings.add("error","unsupported_takeoff_schema")
        return dict(stats)
    version = report["schema_version"]
    profiles = PROFILES if version >= 3 else LEGACY_PROFILES
    rows = report.get("elements")
    if not isinstance(rows,list):
        findings.add("error","malformed_takeoff_elements")
        return dict(stats)
    observed = defaultdict(Counter)
    seen, rowmap = set(), {}
    for row in rows:
        stats["report_rows"] += 1
        if not isinstance(row,dict):
            findings.add("error","malformed_takeoff_row")
            continue
        guid, klass = row.get("ifc_global_id"), row.get("ifc_class")
        if klass not in profiles:
            findings.add("error","unsupported_takeoff_profile", guid)
            continue
        qto, expected = profiles[klass]
        quantities, missing, alts = (row.get("quantities"),row.get("missing_fields"),row.get("review_alternatives"))
        if not (isinstance(quantities,dict) and isinstance(missing,list) and
                all(isinstance(f,str) for f in missing) and isinstance(alts,list)):
            findings.add("error","malformed_takeoff_fields",guid)
            continue
        counts = observed[klass]
        counts["elements"] += 1
        counts["expected_fields"] += len(expected)
        counts["reported_fields"] += len(expected)-len(missing)
        counts["missing_fields"] += len(missing)
        stats["reported_missing_fields"] += len(missing)
        if len(set(missing)) != len(missing) or set(missing) != set(expected)-set(quantities):
            findings.add("error","takeoff_inconsistent_missing_fields",guid)
        targets = set()
        buckets = defaultdict(list)
        for alt in alts:
            stats["review_alternatives"] += 1
            if not isinstance(alt,dict) or not isinstance(alt.get("candidate_for"),str):
                findings.add("error","malformed_review_alternative",guid)
                continue
            target = alt["candidate_for"]
            quantity = alt.get("quantity")
            targets.add(target)
            unit = "m2" if "Area" in target else "m3" if "Volume" in target else "m"
            if alt.get("review_required") is not True or target not in missing:
                findings.add("error","unapproved_review_alternative",guid)
            if not valid_value(quantity,True) or quantity["unit"] != unit:
                findings.add("error","invalid_review_alternative_quantity",guid)
            else:
                buckets[target].append(quantity["value"])
        counts["missing_fields_with_review_alternative"] += len(set(missing)&targets)
        if version >= 2:
            conflicts = {target for target,vs in buckets.items()
                         if max(vs)-min(vs) > max(0.01*max(vs),1e-5)}
            held = row.get("conflicting_fields")
            if not isinstance(held,list) or not all(isinstance(f,str) for f in held) or set(held) != conflicts:
                findings.add("error","takeoff_conflict_fields_disagree",guid)
            stats["review_conflicting_fields"] += len(conflicts)
        approx = row.get("bounding_box_approximation")
        report_source = row.get("geometry_source")
        if approx is True:
            stats["report_bbox_approximation_rows"] += 1
        if version >= 3 and (type(approx) is not bool or
                report_source is not None and not isinstance(report_source,str)):
            findings.add("error","invalid_takeoff_body_source_evidence",guid)
        elif version >= 3 and approx != (isinstance(report_source,str) and report_source in BOX_SOURCES):
            findings.add("error","takeoff_box_flag_source_mismatch",guid)
        observations = row.get("diagnostics",{})
        if not isinstance(observations,dict) or any(not valid_value(obs,True) for obs in observations.values()):
            findings.add("error","invalid_takeoff_diagnostic_observation",guid)
        if version >= 3 and row.get("ifc_global_id_source") not in (
                "revit_or_revit_derived_guid", "generated_ifc_guid"):
            findings.add("error","invalid_takeoff_guid_provenance",guid)
        if not isinstance(guid,str):
            findings.add("error" if version >= 3 else "warning","takeoff_guid_missing")
            continue
        if guid in seen:
            findings.add("error","duplicate_takeoff_guid",guid)
            continue
        seen.add(guid)
        rowmap[guid] = row
        if guid not in occurrences:
            findings.add("error","takeoff_guid_not_in_ifc",guid)
            continue
        stats["matched_report_rows"] += 1
        element = occurrences[guid]
        if klass != element.is_a().upper():
            findings.add("error","takeoff_ifc_class_mismatch",guid)
        actual_source=body_source(element)
        if isinstance(report_source,str) and actual_source is not None:
            if report_source != actual_source:
                findings.add("error","takeoff_ifc_body_source_mismatch",guid)
            else:
                stats["matched_explicit_body_source_rows"] += 1
        elif isinstance(report_source,str) and actual_source is None:
            findings.add("warning","takeoff_source_not_explicit_in_ifc",guid)
        tag = getattr(element,"Tag",None)
        if tag and str(tag) != row.get("element_id"):
            findings.add("error","takeoff_element_tag_mismatch",guid)
        vals, si, bad = normalized[guid]
        actual = {f for q,f in vals if q == qto}
        if set(quantities) != actual or any(q == qto for q,_ in bad):
            findings.add("error","takeoff_quantity_set_mismatch",guid)
        for name,data in quantities.items():
            k = qto,name
            if (not valid_value(data) or data["source"] != "exported_ifc_qto"
                    or k not in vals or data["unit"] != si[k] or not close(data["value"],vals[k])):
                findings.add("error","takeoff_quantity_value_unit_provenance_mismatch",guid)
            else:
                stats["matched_report_quantity_fields"] += 1
        parameter_fields=set()
        for param in row.get("native_dimension_parameters",[]) or []:
            stats["native_dimension_evidence_rows"] += 1
            if not isinstance(param,dict):
                findings.add("error","malformed_native_dimension_evidence",guid)
                continue
            q, feet = param.get("quantity"), param.get("raw_value_feet")
            field, level = param.get("field"),param.get("level")
            if isinstance(field,str):
                if field in parameter_fields:
                    findings.add("error","duplicate_native_dimension_field",guid)
                parameter_fields.add(field)
            owner = param.get("source_element_id")
            owner_ok = type(owner) is int and owner > 0 and (
                (level == "instance" and str(owner) == row.get("element_id")
                 and param.get("source_class") == "FamilyInstance"
                 and param.get("identity_basis") == "native_instance_id")
                or (level == "type" and str(owner) != row.get("element_id")
                    and param.get("source_class") == "FamilySymbol"
                    and param.get("identity_basis") in ("native_and_model_type_id","native_master_symbol_only")))
            if not (klass in ("IFCDOOR","IFCWINDOW") and field in ("Width","Height")
                    and param.get("parameter_id") == {"Width":-1001301,"Height":-1001300}.get(field)
                    and owner_ok and param.get("review_required") is True
                    and valid_value(q,True) and q["unit"] == "m" and q["source"]=="decoded_native_builtin_parameter"
                    and finite_number(feet) and feet>0 and math.isclose(feet*0.3048,q["value"],rel_tol=1e-12,abs_tol=1e-12)):
                findings.add("error","invalid_native_dimension_evidence",guid)
    expected_guids = {g for g,e in occurrences.items() if e.is_a().upper() in profiles}
    if expected_guids-seen:
        findings.add("error" if version>=3 else "warning","candidate_profile_missing_takeoff",
                     count=len(expected_guids-seen))
    if seen-expected_guids:
        findings.add("error","takeoff_outside_candidate_profile", count=len(seen-expected_guids))
    fields=("elements","expected_fields","reported_fields","missing_fields","missing_fields_with_review_alternative")
    declared=report.get("coverage_by_class")
    if not isinstance(declared,dict) or declared.keys()!=observed.keys():
        findings.add("error","takeoff_coverage_classes_disagree")
    else:
        for klass, counts in observed.items():
            if not isinstance(declared[klass],dict) or any(declared[klass].get(k) != counts[k] for k in fields):
                findings.add("error","takeoff_coverage_counts_disagree",klass)
    evidence_keys=set()
    for section in ("recovered_quantities","supplemental_review_quantities"):
        values=report.get(section,[])
        if not isinstance(values,list):
            findings.add("error","malformed_recovery_evidence_section",section)
            continue
        for data in values:
            stats[section] += 1
            if not isinstance(data,dict):
                findings.add("error","malformed_recovery_evidence")
                continue
            guid, qto, field=(data.get("ifc_global_id"),data.get("qto_set"),data.get("field"))
            if not all(isinstance(v,str) and v for v in (guid,qto,field)):
                findings.add("error","malformed_recovery_evidence_key")
                continue
            key=(guid,qto,field)
            if key in evidence_keys:
                findings.add("error","duplicate_recovery_evidence_key",guid)
            evidence_keys.add(key)
            if guid not in occurrences:
                findings.add("error","orphan_recovery_evidence",guid)
                continue
            e=occurrences[guid]
            tag=getattr(e,"Tag",None) or rowmap.get(guid,{}).get("element_id")
            v,u,bad=normalized[guid]
            k=qto,field
            method=data.get("method")
            valid = (data.get("element_id") == str(tag) and tag is not None
                     and data.get("ifc_class")==e.is_a().upper()
                     and finite_number(data.get("value")) and data["value"]>0 and data.get("unit") in UNITS
                     and isinstance(method,str) and bool(method))
            if not valid:
                findings.add("error","invalid_recovery_evidence_identity_value_provenance",guid)
            elif section=="recovered_quantities":
                if k not in v or u[k]!=data["unit"] or not close(v[k],data["value"]):
                    findings.add("error","recovered_quantity_not_in_emitted_ifc",guid)
                elif method.endswith("_review"):
                    findings.add("error","review_only_method_in_recovery",guid)
            elif k in v or k in bad or not method.endswith("_review"):
                findings.add("error","supplemental_review_conflicts_with_standard_qto",guid)
    # Coverage is not reference completeness; missing fields are expected.
    return dict(sorted(stats.items()))


def diagnostic_summary(data, findings):
    """A diagnostic's model-entity counts are not IFC STEP entity counts."""
    if not isinstance(data,dict) or data.get("schema_version") != 1 or not isinstance(data.get("exported"),dict):
        findings.add("error","unsupported_diagnostics_schema")
        return {}
    exp=data["exported"]
    out={}
    for name in ("building_elements","building_elements_with_geometry","building_elements_carried_by_parts",
                 "bounding_box_bodies","bounding_box_spaces","total_entities"):
        if name not in exp:
            continue
        v=exp[name]
        if type(v) is not int or v<0:
            findings.add("error","invalid_diagnostics_count",name)
        else:
            out[name]=v
    for name in ("body_sources","saved_mesh_refusals","area_body_refusals","slab_shape_refusals",
                 "port_joins_left_out"):
        if name not in exp:
            continue
        counts=exp[name]
        if not isinstance(counts,dict) or any(type(v) is not int or v<0 for v in counts.values()):
            findings.add("error","invalid_diagnostics_counter",name)
        else:
            # Do not print arbitrary diagnostic reason text or source values.
            out[f"{name}_total"]=sum(counts.values())
            out[f"{name}_distinct_keys"]=len(counts)
    if ("building_elements" in out and "building_elements_with_geometry" in out and
            out["building_elements_with_geometry"] > out["building_elements"]):
        findings.add("error","diagnostics_geometry_count_exceeds_elements")
    out["count_semantics"]="native exporter internal counters; not STEP entity counts"
    out["sidecar_consistency"]="observational only; diagnostics do not identify every STEP occurrence"
    return out


def read_strict_json(path):
    def pairs(items):
        obj={}
        for k,v in items:
            if k in obj:
                raise ValueError(f"Duplicate JSON key: {k}")
            obj[k]=v
        return obj
    def constant(token):
        raise ValueError(f"Unsupported JSON number: {token}")
    with path.open(encoding="utf8") as handle:
        return json.load(handle,object_pairs_hook=pairs,parse_constant=constant)


def attribute_validation(model, findings):
    """Optional IfcOpenShell attribute/type/inverse-cardinality pass.

    Express WHERE rules are not evaluated; aggregate counts only so invalid
    entities/values are never serialized to the audit result.
    """
    import ifcopenshell.validate as validation
    levels=Counter()
    class CountLogger(validation.json_logger):
        def log(self,level,message,*args):
            levels[level.lower()] += 1
            severity="error" if level.lower() in ("error","critical") else "warning"
            findings.add(severity,"ifcopenshell_schema_attribute_finding")
    validation.validate(model,CountLogger(),express_rules=False)
    return {"status":"checked","express_where_rules":False,"diagnostic_levels":dict(sorted(levels.items()))}


def audit(ifc, takeoff=None, diagnostics=None, *, max_step_bytes=512*1024**2,
          max_triangles=2_000_000, sample_limit=0, validate_schema=False,
          _loaded_model=None, _takeoff_data=None, _diagnostic_data=None):
    # Internal worker path may reuse a model parsed from this same immutable
    # staged IFC and sidecars already read with read_strict_json. The public
    # CLI always opens its own files; the caller must bind the supplied data.
    import ifcopenshell
    findings=Findings(sample_limit)
    model=ifcopenshell.open(str(ifc)) if _loaded_model is None else _loaded_model
    schema=model.schema
    if schema not in SCHEMAS:
        findings.add("error","unsupported_ifc_schema")
    root_ids={}
    for e in model.by_type("IfcRoot"):
        guid=e.GlobalId
        if not isinstance(guid,str) or not GUID.fullmatch(guid):
            findings.add("error","invalid_ifc_globalid",step_id(e))
        elif guid in root_ids:
            findings.add("error","duplicate_ifc_root_globalid",guid)
        else:
            root_ids[guid]=e
    step=step_references(ifc,max_step_bytes)
    reference={"status":"not_scanned_byte_budget"} if step is None else {"status":"checked"}
    if step is None:
        findings.add("warning","step_reference_scan_byte_budget")
    else:
        definitions,dangling,duplicates=step
        parsed={e.id() for e in model}
        reference.update({"defined_step_ids":len(definitions),"parsed_step_ids":len(parsed),
                          "dangling_step_ids":len(dangling),"duplicate_step_ids":len(duplicates),
                          "definitions_missing_from_parser":len(definitions-parsed),
                          "parsed_ids_without_definition":len(parsed-definitions)})
        for code,ids in (("dangling_step_reference",dangling),("duplicate_step_definition",duplicates),
                         ("step_definition_not_parsed",definitions-parsed),
                         ("parsed_step_id_not_defined",parsed-definitions)):
            for i in sorted(ids):
                findings.add("error",code,f"#{i}")
    projects=model.by_type("IfcProject")
    if len(projects)!=1:
        findings.add("error","ifc_project_count_not_one")
    units=project_units(model)
    unit_report={}
    for dimension in DIMENSIONS.values():
        factor=scale(units.get(dimension[0]),dimension)
        unit_report[dimension[0]]={"si_unit":dimension[1],"scale_to_si":factor}
        if factor is None:
            findings.add("error","missing_ambiguous_or_unsupported_project_dimension",dimension[0])
    occurrence_rows=[e for e in model.by_type("IfcElement") if not kind(e,"IfcOpeningElement")]
    occurrence_rows.extend(model.by_type("IfcSpace"))
    occurrences={e.GlobalId:e for e in occurrence_rows if isinstance(e.GlobalId,str)}
    normalized,quantities=quantity_inventory(model,occurrences,units,findings)
    geometry=geometry_inventory(model)
    geometry["direct_index_topology"]=geometry_topology(model,findings,max_triangles)
    result={"audit_schema_version":1,"ifc_schema":schema,"reference_ifc":"not_supplied",
            "root_globalids_unique_valid":len(root_ids),"occurrences_indexed_for_quantity_check":len(occurrences),
            "step_reference_check":reference,"project_units":unit_report,"quantities":quantities,"geometry":geometry,
            "takeoff":None,"diagnostics":None}
    if takeoff is not None:
        result["takeoff"]=check_takeoff(read_strict_json(takeoff) if _takeoff_data is None else _takeoff_data,occurrences,normalized,findings)
    if diagnostics is not None:
        result["diagnostics"]=diagnostic_summary(read_strict_json(diagnostics) if _diagnostic_data is None else _diagnostic_data,findings)
    result["schema_attribute_validation"]=(attribute_validation(model,findings) if validate_schema
                                            else {"status":"not_requested"})
    result.update(findings.report())
    result["limits"]=[
        "Self-consistency checks, not native Revit/IFC accuracy or completeness validation.",
        "Not full EXPRESS/IDS validation; STEP references, IFC root identity and dimensional SI conversions are checked. Optional attribute/type/inverse-cardinality validation does not evaluate WHERE rules.",
        "Indexed triangles only: no geometric welding, self-intersection, boolean union or solid-volume assertion.",
        "Open surfaces are allowed; absent body can be legitimate or carried by parts.",
        "Recovery provenance is matched to emitted IFC/sidecar, not independently authenticated to native RVT.",
        "Bounding-box indicators and missing fields are observations, not automatically defects.",
    ]
    return result


def nonnegative(value):
    v=int(value)
    if v<0: raise argparse.ArgumentTypeError("must be nonnegative")
    return v


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ifc",type=Path)
    p.add_argument("--takeoff",type=Path)
    p.add_argument("--diagnostics",type=Path)
    p.add_argument("--max-step-bytes",type=nonnegative,default=512*1024**2)
    p.add_argument("--max-triangles",type=nonnegative,default=2_000_000)
    p.add_argument("--validate-schema",action="store_true",help="run additional IfcOpenShell attribute/type/inverse-cardinality validation (no EXPRESS WHERE rules)")
    p.add_argument("--sample-limit",type=nonnegative,default=0,
                   help="include up to this many local STEP/GUID samples per finding (default: aggregate only)")
    a=p.parse_args()
    try:
        result=audit(a.ifc,a.takeoff,a.diagnostics,max_step_bytes=a.max_step_bytes,max_triangles=a.max_triangles,sample_limit=a.sample_limit,validate_schema=a.validate_schema)
    except (OSError,RuntimeError,ValueError,TypeError,AttributeError,IndexError,ImportError,OverflowError) as exc:
        # Input errors should not expose model contents or private paths.
        print(json.dumps({"audit_schema_version":1,"status":"input_error","error_type":type(exc).__name__,
                          "reference_ifc":"not_supplied"}))
        return 1
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
    return 2 if result["status"]=="fail" else 0


if __name__=="__main__":
    raise SystemExit(main())
