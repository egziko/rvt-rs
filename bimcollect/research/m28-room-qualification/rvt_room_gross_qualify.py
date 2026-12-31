#!/usr/bin/env python3
"""Offline pair-specific room GrossVolume qualifier; never writes or publishes IFC."""
import argparse
from collections import Counter
import copy
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

import ifcopenshell as I
import ifcopenshell.geom as G
from ifcopenshell.util.shape import get_vertices, get_faces, get_volume

ARTIFACTS = ("model.ifc", "diagnostics.json", "takeoff.json", "colors.json")
SPACE = "Qto_SpaceBaseQuantities"
METHOD = "revit_2024_native_room_rectangular_reciprocal_shell_gross_volume"
REVIEW = "unvoided_native_room_prism_net_volume_consensus_review"
PROFILE = [
    "-o", "model.ifc", "--mode", "geometry", "--revit-property-sets",
    "--diagnostics", "diagnostics.json", "--takeoff-report", "takeoff.json",
    "--color-report", "colors.json", "--element-provenance",
    "--export-decisions", "--recover-quantities",
]
SOURCE_TOL = 2e-10
STEP_TOL = 5.01e-7  # six-decimal STEP rounding in the applicable SI unit
HELD_REL = 1e-6  # exact existing native room corroboration predicate
RESERVE = int(1.25 * 1024**3)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    require(path.is_file(), "input must be a regular file")
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON object key")
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError("non-finite JSON constant")


def load(path):
    return json.loads(path.read_text(), object_pairs_hook=no_duplicates, parse_constant=reject_constant)


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def nonempty(s):
    return isinstance(s, str) and bool(s.strip())



def index(rows, key, message):
    require(isinstance(rows, list), message)
    out = {}
    for row in rows:
        require(isinstance(row, dict) and nonempty(row.get(key)), message)
        k = row[key]
        require(k not in out, message)
        out[k] = row
    return out


def validate_run(run, src_hash, binary_hash, arts):
    # The local operator attests the actual process invocation. A digest alone
    # does NOT prove that this executable actually produced these files.
    require(run.get("schema_version") == 1
            and run.get("source_sha256") == src_hash
            and run.get("binary_sha256") == binary_hash
            and type(run.get("exit_code")) is int and run["exit_code"] == 0
            and run.get("recover_quantities") is True
            and run.get("cli_profile") == PROFILE
            and run.get("rvt_environment") == {}
            and isinstance(run.get("source_date_epoch"), str)
            and run["source_date_epoch"].isascii()
            and run["source_date_epoch"].isdigit()
            and run.get("artifact_sha256") == arts,
            "run lacks exact witnessed source, binary, flags, environment or output provenance")
    return run["source_date_epoch"]


def validate_witness(w, pins):
    require(w.get("schema_version") == 1 and w.get("sha256") == pins,
            "witness digest binding mismatch")
    require(all(nonempty(w.get(k)) for k in
                ("operator", "native_revision", "reference_revision", "phase", "export_preset",
                 "exporter_build", "native_owner_proof_description")),
            "missing explicit operator/revision/phase/preset/exporter/independent owner evidence description")
    require(w["native_revision"] == w["reference_revision"]
            and w.get("same_saved_revision_attested") is True
            and w.get("same_phase_and_scope_attested") is True
            and w.get("base_quantities_enabled") is True
            and w.get("native_ifc4_export_attested") is True
            and w.get("both_run_manifests_attested") is True
            and w.get("independent_native_owner_proof_attested") is True,
            "operator must explicitly witness same revision, phase/scope, native IFC4 base quantities, runs and owner proof")
    owners = index(w.get("owners"), "ifc_global_id", "duplicate/missing owner GUID witness")
    require(owners and len(index(list(owners.values()), "element_id", "duplicate/missing native owner witness")) == len(owners),
            "empty owner witness")
    for guid, row in owners.items():
        require(row.get("reference_ifc_global_id") == guid
                and row.get("exact_current_native_room_and_shell_attested") is True
                and positive(row.get("strict_source_volume_m3"))
                and positive(row.get("strict_source_height_m")),
                "owner has no exact current room/source shell and identity witness")
        try:
            require(len(guid) == 22 and I.guid.compress(I.guid.expand(guid)) == guid,
                    "invalid IFC owner GUID")
        except Exception as exc:
            raise ValueError("invalid IFC owner GUID") from exc
    return owners


# Restrict supported units to explicit SI units (including prefixes where
# unambiguous). Unsupported or missing project/explicit units fail closed.
PREFIX = {"EXA": 1e18, "PETA": 1e15, "TERA": 1e12, "GIGA": 1e9,
          "MEGA": 1e6, "KILO": 1e3, "HECTO": 1e2, "DECA": 1e1,
          None: 1.0, "DECI": 1e-1, "CENTI": 1e-2, "MILLI": 1e-3,
          "MICRO": 1e-6, "NANO": 1e-9, "PICO": 1e-12,
          "FEMTO": 1e-15, "ATTO": 1e-18}


def si_unit(unit, kind):
    names = {"LENGTHUNIT": ("METRE", 1), "VOLUMEUNIT": ("CUBIC_METRE", 3)}
    name, power = names[kind]
    require(unit is not None and unit.is_a("IfcSIUnit") and unit.UnitType == kind
            and unit.Name == name and unit.Prefix in PREFIX,
            "unsupported or ambiguous SI unit")
    return PREFIX[unit.Prefix] ** power


def project_unit(f, kind):
    projects = f.by_type("IfcProject")
    require(len(projects) == 1 and projects[0].UnitsInContext is not None,
            "missing or ambiguous IFC project units")
    units = [u for u in projects[0].UnitsInContext.Units if getattr(u, "UnitType", None) == kind]
    require(len(units) == 1, "missing or duplicate project unit")
    return si_unit(units[0], kind)


def volume(q, scale):
    require(q.is_a() == "IfcQuantityVolume" and positive(q.VolumeValue),
            "missing or invalid typed GrossVolume")
    result = q.VolumeValue * (scale if q.Unit is None else si_unit(q.Unit, "VOLUMEUNIT"))
    require(positive(result), "invalid SI GrossVolume")
    return result


def held_length(q, scale):
    require(q.is_a() == "IfcQuantityLength" and positive(q.LengthValue), "invalid typed held room Height")
    result = q.LengthValue * (scale if q.Unit is None else si_unit(q.Unit, "LENGTHUNIT"))
    require(positive(result), "invalid typed held room Height")
    return result


def relative_agrees(a, b):
    return positive(a) and positive(b) and abs(a-b) <= HELD_REL * min(a,b)


def qtos(f):
    result = {}
    for rel in f.by_type("IfcRelDefinesByProperties"):
        p = rel.RelatingPropertyDefinition
        # A property definition set is not supported in this narrow audit.
        require(isinstance(p, I.entity_instance), "unsupported property definition select")
        if not p.is_a("IfcElementQuantity"):
            continue
        qs = {a.Name: a for a in p.Quantities}
        require(len(qs) == len(p.Quantities), "duplicate quantity name")
        for e in rel.RelatedObjects:
            k = (e.GlobalId, p.Name)
            require(k not in result, "duplicate occurrence quantity set")
            result[k] = (p, qs)
    return result


def require_exclusive_occurrence_qto(f, p, guid):
    # The entire set must have exactly one incoming association, not merely
    # one indexed occurrence. In particular, a type HasPropertySets inverse
    # would make a new quantity implicitly affect unqualified type owners.
    incoming = list(f.get_inverse(p))
    require(len(incoming) == 1 and incoming[0].is_a() == "IfcRelDefinesByProperties"
            and incoming[0].RelatingPropertyDefinition == p
            and len(incoming[0].RelatedObjects) == 1
            and incoming[0].RelatedObjects[0] == f.by_guid(guid),
            "quantity set is not exclusively attached to intended occurrence")


def root_census(f):
    rows = f.by_type("IfcRoot")
    result = {r.GlobalId: r.is_a() for r in rows}
    require(len(result) == len(rows), "duplicate IFC root GUID")
    return result


def canonical_graph(f, omit):
    # Value-structural comparison of all forward STEP entities, independent of
    # STEP numbering. The permitted leaf must not be referenced elsewhere.
    active = set()
    skip = set(omit.values())

    @functools.lru_cache(None)
    def rec(eid):
        require(eid not in active, "cycle in forward IFC graph")
        active.add(eid)
        try:
            e = f.by_id(eid)
            fields = []
            for i, v in enumerate(e):
                if eid in omit and e.attribute_name(i) == "Quantities":
                    require(sum(p.id() == omit[eid] for p in v) == 1,
                            "new quantity leaf not uniquely owned")
                    v = tuple(p for p in v if p.id() != omit[eid])
                fields.append(value(v))
            return hashlib.sha256(json.dumps([e.is_a(), fields], separators=(",", ":"),
                                             allow_nan=False).encode()).hexdigest()
        finally:
            active.remove(eid)

    def value(v):
        if isinstance(v, I.entity_instance):
            if not v.id():
                return ("typed", v.is_a(), value(v.wrappedValue))
            require(v.id() not in skip, "new quantity leaf used outside its intended set")
            return ("entity", rec(v.id()))
        if isinstance(v, (tuple, list)):
            return tuple(value(x) for x in v)
        return v

    out = Counter(rec(e.id()) for e in f if e.id() not in skip)
    rec.cache_clear()
    return out


def header(f):
    return tuple(str(getattr(f.header, k)) for k in ("file_description", "file_name", "file_schema"))


def mesh(settings, e):
    s = G.create_shape(settings, e)
    v = get_vertices(s.geometry).copy()
    t = get_faces(s.geometry).copy()
    vol = float(get_volume(s.geometry))
    require(len(v) and len(t) and positive(vol), "invalid kernel room shape")
    tris = [[tuple(p) for p in v[x]] for x in t]
    require(all(math.isfinite(c) for tri in tris for pt in tri for c in pt), "non-finite kernel vertex")
    return Counter(min(tuple(tri[i:] + tri[:i]) for i in range(3)) for tri in tris), vol


def open_strict(path):
    # IfcOpenShell may return a seemingly valid model while warning about
    # duplicate STEP IDs (which it then overwrites) or other parse defects.
    # Refuse all such diagnostics; never emit the model-specific log text.
    I.get_log()
    model = I.open(str(path))
    require(not I.get_log().strip(), "IFC parser emitted diagnostics")
    return model


def audit_ifcs(base, candidate, reference, owners):
    f, g, ref = (open_strict(x) for x in (base, candidate, reference))
    require(f.schema == g.schema == ref.schema == "IFC4", "all files must be IFC4")
    require(header(f) == header(g), "IFC header metadata changed")
    require(project_unit(f, "LENGTHUNIT") == project_unit(g, "LENGTHUNIT") == 1.0
            and project_unit(f, "VOLUMEUNIT") == project_unit(g, "VOLUMEUNIT") == 1.0,
            "ordinary/candidate IFC project units must be metres and cubic metres")
    project_unit(ref, "LENGTHUNIT")
    ref_scale = project_unit(ref, "VOLUMEUNIT")
    roots = root_census(f)
    require(roots == root_census(g), "IFC root identity/class changed")
    ref_roots = root_census(ref)
    old, new, ref_q = qtos(f), qtos(g), qtos(ref)
    require(set(old) == set(new), "occurrence Qto association census changed")
    omitted, values = {}, {}
    source_ref_max = typed_ref_max = 0.0
    for key, (p, qs) in old.items():
        qset, ns = new[key]
        guid, name = key
        if guid not in owners or name != SPACE:
            require(set(qs) == set(ns), "unrelated Qto names changed")
            continue
        require(roots[guid] == ref_roots.get(guid) == "IfcSpace"
                and "GrossVolume" not in qs and {"Height", "NetVolume"} <= set(qs)
                and set(ns) == set(qs) | {"GrossVolume"},
                "witnessed room must add exactly one occurrence GrossVolume to existing standard Qto")
        require(qset.id() not in omitted, "new GrossVolume set shared by multiple rooms")
        rq = ref_q.get(key, (None, {}))[1].get("GrossVolume")
        require(rq is not None, "reference room has no typed occurrence GrossVolume")
        # Require the exact sole intended inverse, in all three artifacts.
        require_exclusive_occurrence_qto(f, p, guid)
        require_exclusive_occurrence_qto(g, qset, guid)
        require_exclusive_occurrence_qto(ref, ref_q[key][0], guid)
        require(len(ref.get_inverse(rq)) == 1 and ref_q[key][0] in ref.get_inverse(rq),
                "reference GrossVolume leaf is not exclusively owned")
        v = ns["GrossVolume"]
        # Only the actual stock-writer leaf is permitted. Omitting an entire
        # leaf from the forward-graph fingerprint otherwise conceals arbitrary
        # Description/Formula metadata or a non-canonical unit.
        require(v.is_a() == "IfcQuantityVolume" and len(v) == 5
                and tuple(v.attribute_name(i) for i in range(len(v)))
                    == ("Name", "Description", "Unit", "VolumeValue", "Formula")
                and v.Name == "GrossVolume" and v.Description is None
                and v.Unit is None and v.Formula is None,
                "candidate GrossVolume leaf is not canonical stock-writer form")
        converted = volume(v, 1.0)
        rv = volume(rq, ref_scale)
        held_height = held_length(qs["Height"], 1.0)
        require(qs["NetVolume"].is_a() == "IfcQuantityVolume" and positive(qs["NetVolume"].VolumeValue),
                "invalid typed held room NetVolume")
        held_net = volume(qs["NetVolume"], 1.0)
        source = owners[guid]["strict_source_volume_m3"]
        require(abs(source - rv) <= SOURCE_TOL and abs(converted - rv) <= STEP_TOL,
                "native or emitted GrossVolume does not match independent typed reference")
        source_ref_max = max(source_ref_max, abs(source-rv))
        typed_ref_max = max(typed_ref_max, abs(converted-rv))
        require(len(g.get_inverse(v)) == 1 and qset in g.get_inverse(v),
                "new GrossVolume leaf not exclusively referenced by intended Qto")
        omitted[qset.id()] = v.id()
        values[guid] = (source, rv, converted, held_height, held_net)
    require(set(values) == set(owners), "source witness is not exactly the candidate delta cohort")
    a, b = canonical_graph(f, {}), canonical_graph(g, omitted)
    require(a == b, "forward IFC graph changed outside exact new quantity leaves")
    # Catch any delayed parser diagnostics before the geometry kernel runs.
    require(not I.get_log().strip(), "IFC parser emitted diagnostics")
    settings = G.settings()
    settings.set("use-world-coords", True)
    settings.set("convert-back-units", False)
    tris = 0
    kernel_ref_max = kernel_source_max = 0.0
    for guid, (source, rv, _, _, _) in values.items():
        old_mesh, old_vol = mesh(settings, f.by_guid(guid))
        new_mesh, new_vol = mesh(settings, g.by_guid(guid))
        _, ref_vol = mesh(settings, ref.by_guid(guid))
        require(old_mesh == new_mesh and old_vol == new_vol, "candidate directed world kernel triangles changed")
        require(abs(ref_vol-rv) <= max(1e-4, rv*2e-6)
                and abs(new_vol-source) <= max(1e-4, source*2e-6),
                "kernel volume contradicts reference or source witness")
        tris += sum(old_mesh.values())
        kernel_ref_max = max(kernel_ref_max, abs(ref_vol-rv))
        kernel_source_max = max(kernel_source_max, abs(new_vol-source))
    # Geometry can warn about omitted cosmetic styles/plane-angle units even
    # for valid prisms. Refuse kernel errors, not those harmless warnings; the
    # independent positive finite volume and directed triangle gates remain.
    kernel_log = I.get_log()
    require(not any(line.lower().startswith("[error]") for line in kernel_log.splitlines()),
            "IFC geometry kernel emitted errors")
    return values, {
        "qualified_new_volume_fields": len(values),
        "root_guid_class_count_exact": len(roots),
        "forward_value_graph_entity_count_exact": sum(a.values()),
        "directed_world_triangles_exact_for_changed_rooms": tris,
        "source_reference_absolute_max_m3": source_ref_max,
        "typed_reference_absolute_max_m3": typed_ref_max,
        "kernel_reference_absolute_max_m3": kernel_ref_max,
        "kernel_source_absolute_max_m3": kernel_source_max,
    }


def audit_takeoff(base_path, candidate_path, owners, values):
    a, b = load(base_path), load(candidate_path)
    old = index(a["elements"], "ifc_global_id", "duplicate/missing baseline takeoff GUID")
    new = index(b["elements"], "ifc_global_id", "duplicate/missing candidate takeoff GUID")
    require(set(old) == set(new), "takeoff occurrence census changed")
    # Native room ID must be unique in the takeoff inventory for each target.
    ids = Counter(r["element_id"] for r in old.values())
    max_error = 0.0
    for guid, x in old.items():
        y = new[guid]
        if guid not in owners:
            require(x == y, "unrelated takeoff row changed")
            continue
        source, rv, typed, held_height, held_net = values[guid]
        eid = owners[guid]["element_id"]
        require(x["element_id"] == eid and ids[eid] == 1 and x["ifc_class"] == "IFCSPACE"
                and x["ifc_global_id_source"] == "revit_or_revit_derived_guid",
                "takeoff native room identity mismatch")
        require("GrossVolume" not in x["quantities"] and x["missing_fields"].count("GrossVolume") == 1,
                "baseline takeoff room has ambiguous prior GrossVolume")
        for name, unit, step, independent in (("Height", "m", held_height, owners[guid]["strict_source_height_m"]),
                                               ("NetVolume", "m3", held_net, source)):
            row = x["quantities"].get(name)
            require(isinstance(row, dict) and positive(row.get("value"))
                    and row == {"value": row["value"], "source": "exported_ifc_qto", "unit": unit},
                    "held takeoff quantity lacks positive exported typed SI evidence")
            require(abs(row["value"]-step) <= STEP_TOL and relative_agrees(row["value"], independent),
                    "held takeoff quantity disagrees with typed IFC or independent source")
        val = y["quantities"]["GrossVolume"]["value"]
        require(positive(val) and abs(val-source) <= SOURCE_TOL and abs(val-rv) <= SOURCE_TOL
                and abs(val-typed) <= STEP_TOL, "takeoff volume differs from source, reference or emitted quantity")
        expected = copy.deepcopy(x)
        expected["quantities"]["GrossVolume"] = {"value": val, "source": "exported_ifc_qto", "unit": "m3"}
        expected["missing_fields"].remove("GrossVolume")
        require(expected == y, "target takeoff row changed beyond single typed GrossVolume")
        max_error = max(max_error, abs(val-source))
    require(set(owners) <= set(old), "qualifying owner absent from takeoff")
    n = len(owners)
    cov = copy.deepcopy(a["coverage_by_class"])
    cov["IFCSPACE"]["reported_fields"] += n
    cov["IFCSPACE"]["missing_fields"] -= n
    require(cov == b["coverage_by_class"], "coverage counts changed beyond target additions")
    def is_new(row):
        return row.get("method") == METHOD
    require(not any(is_new(r) for r in a["recovered_quantities"]), "experimental method already in baseline")
    recover = index([r for r in b["recovered_quantities"] if is_new(r)], "ifc_global_id",
                    "duplicate/missing new recovery provenance")
    require(set(recover) == set(owners), "unexpected source method cohort")
    require([r for r in b["recovered_quantities"] if not is_new(r)] == a["recovered_quantities"],
            "unrelated recovery provenance changed")
    def is_old_review(r):
        return r.get("ifc_global_id") in owners and r.get("field") == "GrossVolume" and r.get("method") == REVIEW
    retired = index([r for r in a["supplemental_review_quantities"] if is_old_review(r)],
                    "ifc_global_id", "duplicate/missing prior review alternative")
    require(set(retired) == set(owners)
            and [r for r in a["supplemental_review_quantities"] if not is_old_review(r)] == b["supplemental_review_quantities"],
            "review rows changed beyond exact retired source alternatives")
    for guid in owners:
        source = values[guid][0]
        for row, method in ((recover[guid], METHOD), (retired[guid], REVIEW)):
            require(positive(row.get("value")) and abs(row["value"]-source) <= SOURCE_TOL
                    and row == {"element_id": owners[guid]["element_id"], "ifc_global_id": guid,
                                "ifc_class": "IFCSPACE", "qto_set": SPACE, "field": "GrossVolume",
                                "value": row["value"], "unit": "m3", "method": method},
                    "source/review method, value, unit or native owner differs")
    skip = {"elements", "coverage_by_class", "recovered_quantities", "supplemental_review_quantities"}
    require({k:v for k,v in a.items() if k not in skip} == {k:v for k,v in b.items() if k not in skip},
            "takeoff summary changed")
    return {"takeoff_source_absolute_max_m3": max_error, "prior_review_alternatives_retired": n}


def qualify(args):
    # Explicit inputs only; no external tools, no conversion, no IFC rewriting.
    inputs = {"source": args.source, "reference": args.reference, "native_owner_evidence": args.evidence,
              "baseline_binary": args.baseline_binary, "candidate_binary": args.candidate_binary,
              "baseline_run": args.baseline_run, "candidate_run": args.candidate_run}
    for label, folder in (("baseline", args.baseline_dir), ("candidate", args.candidate_dir)):
        for name in ARTIFACTS:
            inputs[label + "/" + name] = folder / name
    paths = {label: path.resolve() for label, path in inputs.items()}
    require(len(set(paths.values())) == len(paths), "input roles must not alias the same path")
    pins = {k: digest(v) for k, v in paths.items()}
    require(all(v.stat().st_size > 0 for v in paths.values()), "empty evidence or input file")
    require(pins["baseline_binary"] != pins["candidate_binary"], "baseline and candidate binaries must differ")
    require(pins["reference"] not in (pins["baseline/model.ifc"], pins["candidate/model.ifc"]),
            "reference bytes duplicate converter output")
    witness_hash = digest(args.witness)
    owners = validate_witness(load(args.witness), pins)
    def arts(label):
        return {n: pins[label+"/"+n] for n in ARTIFACTS}
    epochs = []
    for label in ("baseline", "candidate"):
        epochs.append(validate_run(load(paths[label+"_run"]), pins["source"], pins[label+"_binary"], arts(label)))
    require(epochs[0] == epochs[1], "run deterministic clock setting changed")
    for name in ("diagnostics.json", "colors.json"):
        require(pins["baseline/"+name] == pins["candidate/"+name], "diagnostics/colors bytes changed")
    values, result = audit_ifcs(paths["baseline/model.ifc"], paths["candidate/model.ifc"], paths["reference"], owners)
    result.update(audit_takeoff(paths["baseline/takeoff.json"], paths["candidate/takeoff.json"], owners, values))
    require({k:digest(v) for k,v in paths.items()} == pins and digest(args.witness) == witness_hash,
            "input changed during audit")
    return {
        "schema_version": 1, "qualification_pass": True, "scope": "exact supplied artifact only",
        "not_automatic_release_admission": True, "same_saved_revision_operator_attested_not_independently_certified": True,
        "reference_origin_operator_attested_not_independently_verified": True,
        "native_owner_evidence_operator_attested_not_independently_decoded": True,
        "sha256": pins, "witness_sha256": witness_hash, "tool_sha256": digest(Path(__file__).resolve()),
        "ifcopenshell_version": getattr(I, "version", "unknown"),
        "diagnostics_and_colors_byte_exact": True, "results": result,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "reference", "evidence", "witness", "baseline-binary", "candidate-binary",
                 "baseline-run", "candidate-run", "baseline-dir", "candidate-dir", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    args = p.parse_args(argv)
    try:
        require(not args.out.exists() and args.out.parent.is_dir(), "output report must be a new file in an existing directory")
        require(shutil.disk_usage(args.out.parent).free >= RESERVE + 16*1024**2, "disk reserve insufficient")
        report = qualify(args)
        # Atomic no-replace publish of the private report, never of an IFC.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=args.out.parent, prefix=".room-qualification-",
                                             delete=False) as f:
                temporary = Path(f.name)
                json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.link(temporary, args.out)
        finally:
            if temporary is not None:
                temporary.unlink()
        print("PASS: exact artifact qualified for private operator review; no release or IFC mutation")
        return 0
    except Exception as exc:
        # Don't include untrusted parser strings/paths/IDs in a public log.
        print("REFUSED: " + (str(exc) if type(exc) is ValueError and exc.args and str(exc) in SAFE_ERRORS
                             else type(exc).__name__ + " (invalid, incomplete, or unsupported audit input)"), file=sys.stderr)
        return 2


# Fixed, sanitized validation messages are the only exception text exposed.
SAFE_ERRORS = {
    "all files must be IFC4", "witness digest binding mismatch",
    "missing explicit operator/revision/phase/preset/exporter/independent owner evidence description",
    "run lacks exact witnessed source, binary, flags, environment or output provenance",
    "operator must explicitly witness same revision, phase/scope, native IFC4 base quantities, runs and owner proof",
    "reference room has no typed occurrence GrossVolume",
    "native or emitted GrossVolume does not match independent typed reference",
    "forward IFC graph changed outside exact new quantity leaves",
    "reference bytes duplicate converter output",
    "IFC parser emitted diagnostics",
    "IFC geometry kernel emitted errors",
    "invalid typed held room Height",
    "invalid typed held room NetVolume",
    "held takeoff quantity lacks positive exported typed SI evidence",
    "held takeoff quantity disagrees with typed IFC or independent source",
    "candidate GrossVolume leaf is not canonical stock-writer form",
    "quantity set is not exclusively attached to intended occurrence",
    "diagnostics/colors bytes changed", "input changed during audit",
    "output report must be a new file in an existing directory", "disk reserve insufficient",
}


if __name__ == "__main__":
    sys.exit(main())

