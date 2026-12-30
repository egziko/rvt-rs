#!/usr/bin/env python3
"""Independent exact-reference gate for the 2019 single-mitre quantity lane.

No candidate geometry enters the reference cap/solid measurement. Original
2019 same-save RVT/IFC files stay local. Identity + declared quantity types,
unit chains, explicit native IFC values and direct simple extruded reference
geometry must agree. Existing IFC graph and all historical report evidence
are preserved against an actual prior opt-in conversion. No blanket approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from member_section_oracle import _polygon_area
from quantity_oracle import DIMENSIONS, dimensional_qtos, finite_number, project_units, scale
from room_prism_oracle import _horizontal_context, _horizontal_placement, _horizontal_product, _vertical
from run_m10_regression import approval_key, report_extension
from verify_recovery_geometry import signatures
from verify_takeoff import elements

METHOD = "legacy_wall_native_closed_single_mitre_plan_confirmed"
QTO = "Qto_WallBaseQuantities"
# Public exact same-save fixture identities independently measured before the
# candidate run. No private model identities or approved-value trace here.
APPROVED = {
    "walls-2019-function": {
        "2464": "0m8bGBKLXE9gBvUixzwHmg", "2466": "0m8bGBKLXE9gBvUixzwHme",
    },
    "walls-2019-parameters": {
        "2469": "2dl$OLqZX62Bxmq0KpreIJ", "2471": "2dl$OLqZX62Bxmq0KpreIH",
    },
}
REFERENCE_SHA = {
    "walls-2019-function": "fd40123991a8620c571667f886a412387632fe223147aadbc66b737130fe5124",
    "walls-2019-parameters": "cf868f09917ff90c9d7ed0599d8d112e7560b01ca6857b3d2c1271280c23c645",
}
FIELDS = {"GrossFootprintArea": "m2", "GrossVolume": "m3"}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reference_prism(element, units):
    """Measure direct unvoided horizontal IFC arbitrary profile and sweep."""
    try:
        if not element.is_a("IfcWall") or not _horizontal_product(element) or element.HasOpenings:
            return None
        body = [r for r in element.Representation.Representations if r.RepresentationIdentifier == "Body"]
        if len(body) != 1 or len(body[0].Items) != 1 or not _horizontal_context(body[0]):
            return None
        solid = body[0].Items[0]
        if (solid.is_a() != "IfcExtrudedAreaSolid" or not _horizontal_placement(solid.Position)
                or not _vertical(solid.ExtrudedDirection) or not finite_number(solid.Depth) or solid.Depth <= 0):
            return None
        profile = solid.SweptArea
        if profile.is_a() != "IfcArbitraryClosedProfileDef" or profile.ProfileType != "AREA":
            return None
        area = _polygon_area(profile.OuterCurve)
        factor = scale(units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if area is None or factor is None or not finite_number(area) or area <= 0:
            return None
        return {"GrossFootprintArea": area * factor**2, "GrossVolume": area * solid.Depth * factor**3}
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return None


def audit(fixture, prior_dir, candidate_dir, reference_path, allow_subset=False):
    import ifcopenshell

    prior_dir, candidate_dir, reference_path = map(Path,(prior_dir,candidate_dir,reference_path))
    require(fixture in APPROVED and digest(reference_path) == REFERENCE_SHA[fixture], "reference fixture pin mismatch")
    require(digest(prior_dir / "diagnostics.json") == digest(candidate_dir / "diagnostics.json"), "changed diagnostics")
    for extra in ("colors.json",):
        old, new = prior_dir / extra, candidate_dir / extra
        require(old.is_file() == new.is_file(), f"missing {extra}")
        if old.is_file():
            require(digest(old) == digest(new), f"changed {extra}")
    prior = json.loads((prior_dir / "takeoff.json").read_text())
    current = json.loads((candidate_dir / "takeoff.json").read_text())
    approved = {(guid, tag, QTO, field, METHOD) for tag, guid in APPROVED[fixture].items() for field in FIELDS}
    ext = report_extension(prior,current,approved,allow_subset)
    b,c,r = (ifcopenshell.open(str(p)) for p in (prior_dir/"model.ifc",candidate_dir/"model.ifc",reference_path))
    require(signatures(b) == signatures(c), "non-Qto IFC graph changed")
    be,ce,re = map(elements,(b,c,r))
    require(be.keys() == ce.keys(), "identity changed")
    bu,cu,ru = map(project_units,(b,c,r))
    old_rows = {(row["ifc_global_id"],row["qto_set"],row["field"]) for row in prior.get("recovered_quantities",[])}
    new_rows = {(row["ifc_global_id"],row["qto_set"],row["field"]):row for row in current.get("recovered_quantities",[]) if (row["ifc_global_id"],row["qto_set"],row["field"]) not in old_rows}
    actual = set()
    errors = []
    reference_verified = []
    for guid, old in be.items():
        candidate = ce[guid]
        require(old.is_a() == candidate.is_a(), "class changed")
        p, pu, pb = dimensional_qtos(old, bu)
        n, nu, nb = dimensional_qtos(candidate, cu)
        require(p.keys() <= n.keys() and pb == nb, "old Qto coverage or unresolved changed")
        for key,value in p.items():
            require(value == n[key] and pu[key] == nu[key], "old Qto value or unit changed")
        for q in n.keys()-p.keys():
            k = guid,*q
            actual.add(k)
            row = new_rows.get(k)
            require(row is not None and approval_key(row) in approved and q not in pb, "unapproved addition")
            require(guid in re and candidate.is_a() == re[guid].is_a() == "IfcWall" and
                    old.Tag == candidate.Tag == re[guid].Tag == row["element_id"], "reference identity mismatch")
            ref, ref_units, ref_bad = dimensional_qtos(re[guid],ru,reference=True)
            geo = reference_prism(re[guid],ru)
            field = q[1]
            require(q in ref and q not in ref_bad and geo is not None and FIELDS[field] == nu[q] == ref_units[q] == row["unit"],
                    "reference geometry/Qto type or unit missing")
            require(math.isclose(ref[q],geo[field],rel_tol=1e-9,abs_tol=1e-9), "reference explicit Qto disagrees with actual sweep")
            require(math.isclose(row["value"],n[q],rel_tol=1e-12,abs_tol=5.1e-7), "writer or report mismatch")
            err = abs(row["value"]/ref[q]-1)
            require(err <= 0.0001, "reference quantity mismatch")
            errors.append(err)
            reference_verified.append({"element_id":row["element_id"],"field":field,"source_value_si":row["value"],"reference_geometry_si":geo[field],"reference_qto_si":ref[q],"unit":nu[q]})
    require(actual == set(new_rows) and len(actual) == ext["added"], "unexpected IFC/provenance delta")
    return dict(ext,reference_verified=len(reference_verified),worst_reference_relative_error=max(errors,default=0.0),rows=sorted(reference_verified,key=lambda r:(r["element_id"],r["field"])))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture",choices=APPROVED)
    p.add_argument("prior",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("reference",type=Path)
    p.add_argument("--allow-subset",action="store_true",help="research only: report missing approved rows rather than fail")
    a=p.parse_args()
    print(json.dumps(audit(a.fixture,a.prior,a.candidate,a.reference,a.allow_subset),indent=2,sort_keys=True))

if __name__ == "__main__":
    main()
