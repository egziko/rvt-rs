#!/usr/bin/env python3
"""Strict schema-3 -> schema-4 takeoff correction audit.

The old and new conversions must use identical source, flags, fixed timestamp,
and converter content other than the schema/profile correction. This tool is
not an acceptance gate and never modifies a report or IFC. Only aggregate
counts and digests are emitted.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
from collections import Counter, defaultdict
import math

from quantity_oracle import dimensional_qtos, project_units, profiles_for_takeoff
from rvt_ifc_quality import read_strict_json

ARTIFACT_FILES = {
    "ifc": ("model.ifc",),
    "diagnostics": ("diag.json", "diagnostics.json"),
    "colors": ("color.json", "colors.json"),
    "takeoff": ("takeoff.json",),
}
SPACE = "IFCSPACE"
FLOOR_FIELDS = ("GrossFloorArea", "NetFloorArea")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def artifact(folder, role):
    files = [folder/name for name in ARTIFACT_FILES[role] if (folder/name).is_file()]
    require(len(files)==1, "missing or ambiguous artifact")
    return files[0]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def profile_counts(report):
    profiles=profiles_for_takeoff(report["schema_version"])
    coverage=defaultdict(Counter)
    for row in report["elements"]:
        klass=row["ifc_class"]
        expected=profiles[klass][1]
        missing=row["missing_fields"]
        require(missing==[field for field in expected if field not in row["quantities"]],
                "unexpected profile checklist")
        alternatives={alt["candidate_for"] for alt in row["review_alternatives"]}
        require(alternatives<=set(missing),"unexpected review target")
        counts=coverage[klass]
        counts["elements"]+=1
        counts["expected_fields"]+=len(expected)
        counts["reported_fields"]+=len(expected)-len(missing)
        counts["missing_fields"]+=len(missing)
        counts["missing_fields_with_review_alternative"]+=len(alternatives)
    return {k:dict(v) for k,v in coverage.items()}


def compare_reports(old,new):
    require(old["schema_version"]==3 and new["schema_version"]==4,"expected v3 -> v4")
    for report in (old,new):
        require(profile_counts(report)==report["coverage_by_class"], "incorrect profile counts")
    expected=copy.deepcopy(old)
    expected["schema_version"]=4
    fields=profiles_for_takeoff(4)[SPACE][1]
    spaces=0
    present=0
    missing=0
    for row in expected["elements"]:
        if row["ifc_class"]!=SPACE:
            continue
        spaces+=1
        row["missing_fields"]=[field for field in fields if field not in row["quantities"]]
        present+=sum(field in row["quantities"] for field in FLOOR_FIELDS)
        missing+=sum(field not in row["quantities"] for field in FLOOR_FIELDS)
    expected["coverage_by_class"]=profile_counts(expected)
    require(expected==new,"unexpected takeoff delta beyond profile correction")
    return {
        "all_other_report_values_exact":True,
        "report_rows":len(old["elements"]),
        "spaces":spaces,
        "standard_floor_fields_reported":present,
        "standard_floor_fields_missing":missing,
        "space_profile_before":old["coverage_by_class"].get(SPACE),
        "space_profile_after":new["coverage_by_class"].get(SPACE),
    }


def reference_floor_check(candidate,reference,report):
    import ifcopenshell
    cf,rf=(ifcopenshell.open(str(p)) for p in (candidate,reference))
    def spaces(f):
        rows=f.by_type("IfcSpace")
        index={e.GlobalId:e for e in rows}
        require(len(index)==len(rows),"duplicate IFC space GlobalId")
        return index
    cand,ref=spaces(cf),spaces(rf)
    cu,ru=project_units(cf),project_units(rf)
    actual=max_error=0
    reference_omitted=0
    reference_present_withheld=0
    report_spaces=[row["ifc_global_id"] for row in report["elements"] if row["ifc_class"]==SPACE]
    require(len(set(report_spaces))==len(report_spaces) and set(report_spaces)==set(cand)==set(ref),
            "space identity scope differs from reference")
    for row in report["elements"]:
        if row["ifc_class"]!=SPACE:
            continue
        guid=row["ifc_global_id"]
        require(guid in cand,"report space missing in IFC")
        cv,cs,cbad=dimensional_qtos(cand[guid],cu)
        rv,rs,rbad=dimensional_qtos(ref[guid],ru)
        for field in FLOOR_FIELDS:
            key=("Qto_SpaceBaseQuantities",field)
            require(key not in cbad and key not in rbad,"candidate or reference floor quantity malformed")
            if field in row["quantities"]:
                held=row["quantities"][field]
                require(key in cv and cs[key]=="m2" and held["unit"]=="m2"
                        and held["source"]=="exported_ifc_qto"
                        and math.isclose(held["value"],cv[key],rel_tol=1e-12,abs_tol=5.1e-7),
                        "candidate sidecar/IFC area mismatch")
                require(guid in ref and key not in rbad and key in rv and rs[key]=="m2"
                        and cv[key]>0 and rv[key]>0,
                        "reference floor quantity absent or malformed")
                err=abs(cv[key]-rv[key])
                require(err<=max(1e-6,1e-8*rv[key]),"reference floor quantity outside stated tolerance")
                max_error=max(max_error,err)
                actual+=1
            else:
                require(key not in cv,"unreported emitted floor quantity")
                if key not in rv:
                    reference_omitted+=1
                else:
                    require(rs[key]=="m2" and rv[key]>0,"reference floor quantity not positive SI area")
                    reference_present_withheld+=1
    return {"matched_reference_floor_fields":actual,
            "reference_omitted_floor_fields":reference_omitted,
            "reference_positive_floor_fields_withheld":reference_present_withheld,
            "max_serialized_area_discrepancy_m2":max_error}


def audit_case(before,after,reference):
    before,after,reference=map(Path,(before,after,reference))
    hashes={}
    for role in ("ifc","diagnostics","colors"):
        prior=digest(artifact(before,role));candidate=digest(artifact(after,role))
        require(prior==candidate,role+" changed")
        hashes[role]=prior
    old=read_strict_json(artifact(before,"takeoff"))
    new=read_strict_json(artifact(after,"takeoff"))
    report=compare_reports(old,new)
    report["exact_unchanged_artifact_digests"]=hashes
    report["old_takeoff_sha256"]=digest(artifact(before,"takeoff"))
    report["new_takeoff_sha256"]=digest(artifact(after,"takeoff"))
    report.update(reference_floor_check(artifact(after,"ifc"),reference,new))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", nargs=4, required=True,
                        metavar=("LABEL","OLD_DIR","NEW_DIR","REFERENCE_IFC"))
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    cases={}
    for label,before,after,reference in args.case:
        require(label not in cases,"duplicate case label")
        cases[label]=audit_case(before,after,reference)
    counts=Counter()
    for case in cases.values():
        counts.update({k:case[k] for k in ("report_rows","spaces","standard_floor_fields_reported",
                                           "standard_floor_fields_missing","matched_reference_floor_fields",
                                           "reference_omitted_floor_fields","reference_positive_floor_fields_withheld")})
    output={"schema_version":1,"scope":"takeoff checklist only; no new IFC quantity",
            "case_count":len(cases),"exact_non_takeoff_artifacts":3*len(cases),
            "totals":dict(counts),"cases":cases}
    args.out.write_text(json.dumps(output,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    main()
