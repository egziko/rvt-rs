#!/usr/bin/env python3
"""Private-only RVT output coverage and numerical consistency audit.

Expects a local directory containing model.ifc, takeoff.json, diagnostics.json
and optional colors.json. Without an independent same-save IFC this verifies
only the internal parity/provenance and tracked coverage, NOT native accuracy.
No project paths, IDs, element values, names, or material names are printed.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

from quantity_oracle import DIMENSIONS, dimensional_qtos, finite_number, project_units, scale, profiles_for_takeoff
from run_m10_regression import coverage, require
from verify_takeoff import elements

def close_step(actual, reported):
    # STEP serialization formats SI measures to six decimals.
    return finite_number(actual) and finite_number(reported) and math.isclose(
        actual, reported, rel_tol=1e-12, abs_tol=5.1e-7)

def audit(directory):
    import ifcopenshell
    d = Path(directory)
    model = ifcopenshell.open(str(d / "model.ifc"))
    require(model.schema.upper().startswith("IFC4"), "Expected IFC4 output")
    root_guids = [e.GlobalId for e in model.by_type("IfcRoot")]
    require(all(isinstance(g, str) and g for g in root_guids) and len(root_guids) == len(set(root_guids)),
            "Duplicate or missing IFC root GUID")
    units = project_units(model)
    unit_scales = {v[1]: scale(units.get(v[0]), v) for v in DIMENSIONS.values()}
    require(all(v == 1 for v in unit_scales.values()), "Expected unchanged SI units")

    report = json.loads((d / "takeoff.json").read_text())
    require(type(report.get("schema_version")) is int and report["schema_version"] in (3, 4), "Unexpected takeoff schema")
    profiles = profiles_for_takeoff(report["schema_version"])
    diagnostics = json.loads((d / "diagnostics.json").read_text())
    exported = diagnostics["exported"]
    candidates = elements(model)
    by_guid = {r["ifc_global_id"]: r for r in report["elements"]}
    require(len(by_guid) == len(report["elements"]) and None not in by_guid, "Duplicate takeoff GUID")
    expected_guids = {g for g,e in candidates.items() if e.is_a().upper() in profiles}
    require(by_guid.keys() == expected_guids, "Takeoff profile identity mismatch")
    require(coverage(report["elements"], profiles) == report["coverage_by_class"], "Takeoff coverage mismatch")
    missing, alternatives, missing_by_class, missing_with_alt_by_class = Counter(), Counter(), Counter(), Counter()
    checked = 0
    max_abs_diff = 0.0
    cq = {}
    for guid, row in by_guid.items():
        e = candidates[guid]
        klass = e.is_a().upper()
        require(klass == row["ifc_class"], "Takeoff class mismatch")
        qto, _ = profiles[klass]
        q, u, bad = dimensional_qtos(e, units)
        cq[guid] = (q,u,bad)
        listed = row["quantities"]
        actual = {f:v for (s,f),v in q.items() if s == qto}
        require(not any(s == qto for s,_ in bad), "Unresolved candidate takeoff Qto")
        require(listed.keys() == actual.keys(), "Takeoff quantity key mismatch")
        for field, data in listed.items():
            require(data["source"] == "exported_ifc_qto" and data["unit"] == u[qto,field],
                    "Takeoff quantity unit/source mismatch")
            require(close_step(actual[field], data["value"]), "Takeoff-to-IFC numerical mismatch")
            max_abs_diff = max(max_abs_diff, abs(actual[field]-data["value"]))
            checked += 1
        targets = {a["candidate_for"] for a in row["review_alternatives"]}
        for a in row["review_alternatives"]:
            require(a["review_required"] and finite_number(a["quantity"]["value"]) and a["quantity"]["value"]>0,
                    "Invalid unverified alternative")
        for field in row["missing_fields"]:
            missing[klass,field] += 1
            missing_by_class[klass] += 1
            if field in targets:
                alternatives[klass,field] += 1
                missing_with_alt_by_class[klass] += 1
    recs = report.get("recovered_quantities",[])
    supp = report.get("supplemental_review_quantities",[])
    seen = set()
    for row, is_recovery in [(r,True) for r in recs]+[(r,False) for r in supp]:
        guid = row["ifc_global_id"]; k = row["qto_set"],row["field"]
        require((guid,k) not in seen and guid in by_guid, "Duplicate or unmatched quantity evidence")
        seen.add((guid,k))
        candidate = candidates[guid]
        require(candidate.is_a().upper() == row["ifc_class"], "Quantity evidence class mismatch")
        tag = getattr(candidate,"Tag",None) or by_guid[guid]["element_id"]
        require(str(tag) == row["element_id"], "Quantity evidence source identity mismatch")
        q,u,bad = cq[guid]
        require(finite_number(row["value"]) and row["value"]>0, "Invalid evidence quantity")
        if is_recovery:
            require(k in q and k not in bad and u[k] == row["unit"] and close_step(q[k],row["value"]),
                    "Recovered quantity does not match exported IFC")
        else:
            require(k not in q and k not in bad and row["method"].endswith("_review"),
                    "Supplemental evidence not separate from measured Qto")

    cov = Counter()
    for c in report["coverage_by_class"].values():
        cov.update(c)
    result = {
        "quantity_accuracy_status":"no_same_save_reference",
        "ifc_parse_and_internal_qto_parity":"passed",
        "ifc_schema":model.schema,
        "ifc_root_unique_count":len(root_guids),
        "ifc_nonopening_elements_and_spaces":len(candidates),
        "ifc_unit_scales_to_si":unit_scales,
        "tracked_coverage":dict(cov),
        "tracked_reported_pct":100*cov["reported_fields"]/cov["expected_fields"] if cov["expected_fields"] else None,
        "takeoff_values_checked_including_nonprofile":checked,
        "max_abs_step_rounding_diff":max_abs_diff,
        "recovery_rows":len(recs),
        "supplemental_review_rows":len(supp),
        "missing_by_class":[{"class":k,"missing":v,"with_review":missing_with_alt_by_class[k]}
                            for k,v in missing_by_class.most_common()],
        "missing_by_class_field":[{"class":k[0],"field":k[1],"missing":v,"with_review":alternatives[k]}
                                  for k,v in missing.most_common()],
        "diagnostics":{k:exported[k] for k in ("building_elements","building_elements_with_geometry",
            "building_elements_carried_by_parts","bounding_box_bodies","bounding_box_spaces",
            "storey_count","body_sources") if k in exported},
    }
    if (d / "colors.json").is_file():
        colors = json.loads((d / "colors.json").read_text())
        rows = colors["elements"]
        gids = [r["ifc_global_id"] for r in rows]
        require(len(gids) == len(set(gids)) and set(gids) <= candidates.keys(),
                "Color evidence identity mismatch")
        require(all(candidates[r["ifc_global_id"]].is_a().upper() == r["ifc_class"] for r in rows),
                "Color evidence class mismatch")
        require(colors["coverage"]["elements"] == len(rows), "Color evidence count mismatch")
        result["color_evidence_coverage"] = colors["coverage"]
    return result

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--baseline-summary",type=Path,help="Optional prior summary produced by this tool; coverage comparison only")
    args=p.parse_args(argv)
    try:
        result=audit(args.directory)
        if args.baseline_summary:
            old=json.loads(args.baseline_summary.read_text())
            require(old.get("quantity_accuracy_status")=="no_same_save_reference", "Invalid baseline summary")
            result["coverage_delta"]={k:result["tracked_coverage"][k]-old["tracked_coverage"][k]
                                      for k in result["tracked_coverage"]}
        print(json.dumps(result,indent=2))
    except (ValueError, AssertionError, RuntimeError, OSError, KeyError, TypeError) as exc:
        # No local path or project identifying values in output; fixed messages only.
        print(json.dumps({"ifc_parse_and_internal_qto_parity":"failed","error_class":type(exc).__name__}))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
