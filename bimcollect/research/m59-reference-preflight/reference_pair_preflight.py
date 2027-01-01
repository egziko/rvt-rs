#!/usr/bin/env python3
"""Read-only, local preflight for a native IFC4 reference comparison, never admission.

Reuses the pinned M57 exact-revision witness, STEP envelope validator and
schema-4 quantity reader. Operator evidence remains a separate trust boundary.
"""
from __future__ import annotations

import argparse
from collections import Counter
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid

HERE = Path(__file__).resolve().parent
BIMCOLLECT = HERE.parents[1]
sys.path.insert(0, str(BIMCOLLECT))
sys.path.insert(0, str(HERE.parent / "m57-modern-reference-census"))

MAX_MODEL_BYTES = 512 * 1024**2
MAX_RECORD_BYTES = 64 * 1024
SHA = re.compile(r"[0-9a-f]{64}")
GUID_TEXT = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"
SOURCE_PRODUCER = re.compile(r"Autodesk(?: -)? Revit ([0-9]+(?:\.[0-9]+){1,5})(?: \([^()\r\n]+\))? - (?:IFC )?[0-9]+(?:\.[0-9]+){1,5}")
IDENTIFIER = re.compile(r"RevitIdentifiers \[(?:ContentGUID: (" + GUID_TEXT
                        + r"), )?VersionGUID: (" + GUID_TEXT
                        + r"), NumberOfSaves: ([0-9]{1,10})\]")
SETTINGS = {
    "ifc4_reference_view": True, "export_base_quantities": True,
    "export_only_visible_in_view": False, "split_by_level": False,
    "include_linked_models": False, "store_ifc_guids": False,
}
OPERATOR_KEYS = {
    "schema_version", "rvt_sha256", "ifc_sha256", "revit_build",
    "reference_phase_id", "candidate_phase_id", "settings",
    "reopened_unmodified_saved_snapshot", "matching_scope_and_coordinate_settings_reviewed",
    "pre_export_and_post_export_rvt_digest_identical",
}


class Refusal(ValueError):
    """Only fixed, non-sensitive codes are carried."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(condition, code):
    if not condition:
        raise Refusal(code)


def regular(path, cap):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= cap,
            "not_regular_nonempty_bounded_file")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def pin(path, expected, cap):
    require(SHA.fullmatch(expected) is not None, "invalid_expected_digest")
    before = regular(path, cap)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        size = 0
        while block := f.read(1024 * 1024):
            size += len(block)
            require(size <= cap and size <= before[2], "file_grew")
            digest.update(block)
    require(size == before[2] and regular(path, cap) == before
            and digest.hexdigest() == expected, "file_digest_or_stability_mismatch")
    return before


def native_field_uniqueness_and_revision(rvt, ifc, model):
    """Use M57 History+save witness, then strengthen field/header binding."""
    import olefile
    from revision_census import FIELDS, MAX_META, metadata

    # Historical M57 treated duplicate identical lines as one value. Here
    # even repeated identical facts are ambiguous; no exact-release pass.
    with olefile.OleFileIO(rvt, raise_defects=olefile.DEFECT_INCORRECT) as native:
        require(0 < native.get_size("BasicFileInfo") < MAX_META,
                "bad_native_metadata_size")
        raw = native.openstream("BasicFileInfo").read()
    fields = {}
    for key in FIELDS:
        matches = []
        for alignment in (0, 1):
            matches.extend(re.findall(r"(?:^|[\r\n])" + re.escape(key) + r":([^\r\n]*)",
                           raw[alignment:].decode("utf-16-le", errors="replace")))
        require(len(matches) == 1, "missing_or_duplicate_native_field")
        require(re.fullmatch(r" [ -~]+", matches[0]) is not None,
                "malformed_native_metadata_field")
        fields[key] = matches[0][1:]
    native_version = fields[FIELDS[1]]
    require(re.fullmatch(GUID_TEXT, native_version) is not None
            and uuid.UUID(native_version).int != 0, "invalid_native_version_guid")
    require(re.fullmatch(r"[0-9]{1,10}", fields[FIELDS[2]]) is not None
            and re.fullmatch(r"[0-9]{1,10}", fields[FIELDS[3]]) is not None,
            "invalid_native_save_counter")
    require(re.fullmatch(r"202[3-7]", fields[FIELDS[0]]) is not None,
            "unsupported_native_release")

    # Actual parsed FILE_DESCRIPTION, not text occurrences in comments,
    # author fields, property sets, or a fictitious matching DATA string.
    descriptions = model.header.file_description.description
    require(type(descriptions) in (tuple, list), "unreadable_ifc_description")
    views = [x for x in descriptions if x.startswith("ViewDefinition")]
    require(views == ["ViewDefinition [ReferenceView_V1.2]"],
            "not_ifc4_reference_view")
    revisions = [x for x in descriptions if x.startswith("RevitIdentifiers")]
    require(len(revisions) == 1, "missing_or_duplicate_ifc_revision")
    found = IDENTIFIER.fullmatch(revisions[0])
    require(found is not None, "unsupported_ifc_revision_format")
    content, version, count = found.groups()
    require(uuid.UUID(version).int != 0
            and (content is None or uuid.UUID(content).int != 0),
            "invalid_ifc_revision_guid")
    require(model.schema == "IFC4"
            and tuple(model.header.file_schema.schema_identifiers) == ("IFC4",),
            "not_exact_ifc4_schema")
    producer = SOURCE_PRODUCER.fullmatch(model.header.file_name.originating_system)
    require(producer is not None, "unsupported_native_producer_header")
    build = producer.group(1)
    release = int(fields[FIELDS[0]])
    require(int(build.split(".")[0]) in (release - 2000, release), "exporter_release_mismatch")
    # M57 still requires its one raw identifier and matching save counters
    # plus the validated first History witness. Require the parsed tuple to
    # be the same actual raw literal inside M57's bounded header.
    with ifc.open("rb") as f:
        data = f.read(8192)
    require(b"ENDSEC;" in data, "header_outside_revision_budget")
    data = data.split(b"ENDSEC;", 1)[0]
    literal = b"'" + revisions[0].encode("ascii") + b"'"
    require(data.count(literal) == 1, "parsed_raw_revision_literal_mismatch")
    require(uuid.UUID(native_version) == uuid.UUID(version)
            and int(count) > 0
            and int(fields[FIELDS[2]]) == int(fields[FIELDS[3]]) == int(count),
            "saved_revision_mismatch")
    try:
        witness = metadata(rvt, ifc)
    except Exception:
        raise Refusal("native_history_or_raw_revision_unproven") from None
    require(witness["matching_saved_revision"]
            and witness["native_version_in_validated_history"]
            and witness["ifc_version_in_validated_history"]
            and witness["history_gzip_member_validated"]
            and witness["ifc4_reference_view_v1_2"]
            and witness["ifc_revit_build"] == build,
            "native_history_or_raw_revision_unproven")
    return release, build


def quantity_inventory(model):
    """Count positive unambiguous schema-4 dimensional *occurrence* fields."""
    import rvt_ifc_quality as quality
    from quantity_oracle import DIMENSIONS, PROFILES, dimensional_qtos, project_units, scale
    from production.acceptance_gate import PROFILE_DIMENSIONS

    roots = model.by_type("IfcRoot")
    seen = set()
    for r in roots:
        guid = r.GlobalId
        require(isinstance(guid, str) and quality.GUID.fullmatch(guid) is not None
                and guid not in seen, "invalid_or_duplicate_root_identity")
        seen.add(guid)
    require(len(model.by_type("IfcProject")) == 1, "not_one_ifc_project")
    units = project_units(model)
    require(all(scale(units.get(dim[0]), dim) is not None for dim in DIMENSIONS.values()),
            "missing_or_ambiguous_project_units")
    elements = list(model.by_type("IfcElement")) + list(model.by_type("IfcSpace"))
    totals = Counter()
    classes = {}
    for element in elements:
        klass = element.is_a().upper()
        if klass not in PROFILES:
            continue
        row = classes.setdefault(klass, Counter())
        row["occurrences"] += 1
        qset, fields = PROFILES[klass]
        raw_counts = Counter()
        for definition in quality.direct_psets(element):
            if definition.is_a("IfcElementQuantity"):
                for leaf in definition.Quantities or ():
                    raw_counts[(definition.Name,leaf.Name)] += 1
        values, measures, unresolved = dimensional_qtos(element, units)
        for field in fields:
            key = (qset,field)
            row["expected_fields"] += 1
            raw_count = raw_counts[key]
            if raw_count == 0:
                row["missing_fields"] += 1
            elif (raw_count != 1 or key in unresolved or key not in values
                    or measures[key] != PROFILE_DIMENSIONS[field]):
                row["unusable_fields"] += 1
            elif values[key] == 0:
                row["zero_fields"] += 1
            elif values[key] > 0:
                row["positive_fields"] += 1
            else:
                row["unusable_fields"] += 1
    for row in classes.values():
        totals.update(row)
    counts = ("occurrences", "expected_fields", "missing_fields", "zero_fields",
              "unusable_fields", "positive_fields")
    aggregate = {name: totals[name] for name in counts}
    aggregate["classes"] = {key: {name: row[name] for name in counts}
                            for key,row in sorted(classes.items())}
    aggregate["reference_element_quantity_sets"] = len(model.by_type("IfcElementQuantity"))
    return aggregate


def operator_record(path, rvt_digest, ifc_digest, build):
    import rvt_ifc_quality as quality
    before = regular(path, MAX_RECORD_BYTES)
    record = quality.read_strict_json(path)
    require(regular(path, MAX_RECORD_BYTES) == before, "operator_record_changed")
    require(type(record) is dict and set(record) == OPERATOR_KEYS,
            "invalid_operator_record_shape")
    require(type(record["schema_version"]) is int and record["schema_version"] == 1
            and record["rvt_sha256"] == rvt_digest and record["ifc_sha256"] == ifc_digest
            and record["revit_build"] == build, "operator_record_binding_mismatch")
    r, c = record["reference_phase_id"], record["candidate_phase_id"]
    require(type(r) is int and type(c) is int and 0 < r <= 2**63-1 and r == c,
            "operator_record_phase_mismatch")
    settings = record["settings"]
    require(type(settings) is dict and set(settings) == set(SETTINGS)
            and all(settings[k] is v for k,v in SETTINGS.items()),
            "operator_record_settings_mismatch")
    require(all(record[k] is True for k in (
        "reopened_unmodified_saved_snapshot", "matching_scope_and_coordinate_settings_reviewed",
        "pre_export_and_post_export_rvt_digest_identical")),
        "operator_record_missing_attestations")


def check(rvt, ifc, rvt_digest, ifc_digest, operator_path=None):
    import ifcopenshell
    import rvt_ifc_quality as quality
    import olefile

    require(ifcopenshell.version == "0.9.0.post1" and olefile.__version__ == "0.47",
            "unqualified_dependency_version")
    require(rvt.suffix.lower() == ".rvt" and ifc.suffix.lower() == ".ifc",
            "unsupported_input_extensions")
    r0 = pin(rvt, rvt_digest, MAX_MODEL_BYTES)
    i0 = pin(ifc, ifc_digest, MAX_MODEL_BYTES)
    require(r0[:2] != i0[:2], "input_alias")
    step = quality.step_preflight(ifc, MAX_MODEL_BYTES)
    require(step is not None, "step_budget_exceeded")
    model = ifcopenshell.open(str(ifc))
    require(step[0] == {e.id() for e in model}, "step_parse_identity_mismatch")
    release, build = native_field_uniqueness_and_revision(rvt, ifc, model)
    report = quantity_inventory(model)
    require(report["positive_fields"] > 0, "no_positive_dimensional_profile_quantities")
    require(report["unusable_fields"] == 0, "ambiguous_or_invalid_profile_quantities")
    if operator_path is not None:
        operator_record(operator_path, rvt_digest, ifc_digest, build)
    require(pin(rvt, rvt_digest, MAX_MODEL_BYTES) == r0
            and pin(ifc, ifc_digest, MAX_MODEL_BYTES) == i0, "input_changed_during_preflight")
    return {
        "schema_version": 1, "matching_saved_revision_witness": True,
        "native_release": release, "native_ifc4_reference_view": True,
        "bounded_step_identity_checked": True, "input_digests_verified": True,
        "typed_occurrence_profile": report,
        "operator_record_consistent_not_authenticated": operator_path is not None,
        "geometry_accuracy_verified": False, "quantity_accuracy_verified": False,
        "production_qualified": False,
        "status": ("ready_for_privately_reviewed_reference_comparison"
                   if operator_path is not None else "needs_operator_export_record"),
    }


@contextlib.contextmanager
def quiet_native():
    # Native libraries can print arbitrary object/filename text. Keep the
    # aggregate CLI channel free of native exception/log/model data.
    old = []
    try:
        with open(os.devnull, "wb") as sink:
            for fd in (1, 2):
                old.append((fd, os.dup(fd)))
                os.dup2(sink.fileno(), fd)
            yield
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        for fd, copy in reversed(old):
            os.dup2(copy, fd)
            os.close(copy)


class QuietParser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal("invalid_arguments")


def main():
    parser = QuietParser(description=__doc__)
    for name in ("rvt", "reference-ifc"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("rvt-sha256", "ifc-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--operator-record", type=Path)
    try:
        a = parser.parse_args()
        with quiet_native():
            result = check(a.rvt, a.reference_ifc, a.rvt_sha256, a.ifc_sha256, a.operator_record)
    except Refusal as exc:
        result = {"schema_version": 1, "status": "refused", "reason": exc.code,
                  "production_qualified": False}
    except Exception:
        # Includes parser/metadata IO exceptions with model names or GUIDs.
        result = {"schema_version": 1, "status": "refused",
                  "reason": "unreadable_or_unqualified_pair", "production_qualified": False}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return {"ready_for_privately_reviewed_reference_comparison": 0,
            "needs_operator_export_record": 3}.get(result["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
