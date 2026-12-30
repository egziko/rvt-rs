#!/usr/bin/env python3
"""Read-only join of individual exact diagonal pairs to emitted native source runs.

No triangle changes, combined-plan claims, native area certification or quantity
promotion. The M16 native trace captures intrinsic/world bits only for suspect
triangles; the nonzero mate triangle's intrinsic coordinates are not recorded.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from audit_m15_degenerate import demand, inverse_gate
from audit_m16_diagonal_flip import investigate_set
from audit_m16_local_precision import matched_sets_with_id
from audit_m16_native_source import (
    ARTIFACTS, BODY, digest, writer_links, scan_ifc, audit_body,
    classify_source,
)


def exact_emitter_links(ifc, emitters):
    links = {}
    with ifc.open("rb") as f:
        for line in f:
            m = BODY.fullmatch(line)
            if m:
                rid, fid = map(int, m.groups())
                if rid in emitters:
                    demand(fid not in links, "duplicate emitter face-set link")
                    links[fid] = emitters[rid]
    return links


def source_bodies(log, expected, failed):
    """Same fail-closed source mesh and suspect digest gate, retain validated rows."""
    seen, accepted = set(), {}
    with log.open("rb") as f:
        for line in f:
            if not line.startswith(b"M16S\t"):
                continue
            body = json.loads(line.split(b"\t",1)[1])
            owner = body["entity_index"]
            if owner not in expected or owner in failed:
                continue
            if owner in seen:
                accepted.pop(owner, None)
                continue
            seen.add(owner)
            if any(body.get(k) != expected[owner][k]
                   for k in ("mesh_sha256", "vertex_count", "triangle_count")):
                continue
            audit_body(body, expected[owner])
            accepted[owner] = body
    return accepted


def source_gate(body, i, j):
    """Both ordinals in one trace-proven primitive extent, suspect row present."""
    rows = [r for r in body["rows"] if
            r["triangle_start"] <= i < r["triangle_start"] + r["triangle_count"] and
            any(s["triangle"] == i for s in r["suspects"])]
    demand(len(rows) == 1, "suspect run absent or ambiguous despite complete audit")
    r = rows[0]
    if not (r["triangle_start"] <= j < r["triangle_start"] + r["triangle_count"]):
        return "mate_outside_suspect_primitive", r
    if classify_source(r) != "Geometry:Plane":
        return "same_primitive_not_plane", r
    if not r["constant_world_normals"]:
        return "plane_not_constant_world_normals", r
    if body["split_regions"]:
        return "plane_split_region_policy_withheld", r
    return "plane_same_primitive_constant_normals", r


def audit(base, trace):
    hashes = {name: digest(base/name) for name in ARTIFACTS}
    demand(all(digest(trace/name) == h for name,h in hashes.items()),
           "instrumented artifacts differ")
    log, ifc = trace/"witness.log", trace/"model.ifc"
    emitters, _, failed = writer_links(log)
    expected, mesh_totals = scan_ifc(ifc, log, emitters)
    links = exact_emitter_links(ifc, emitters)
    bodies = source_bodies(log, expected, failed)
    totals = Counter()
    groups = Counter()
    prelim = {}
    for fid, closure, points, faces in matched_sets_with_id(ifc, log):
        pairs = []
        stats = investigate_set(points, faces, proposal_sink=pairs)
        demand(len(pairs) == stats["preliminary_planar_pair_witnesses"], "candidate extraction mismatch")
        if pairs:
            prelim[fid] = (closure, pairs)
        totals["preliminary_pair_witnesses"] += len(pairs)
    # No direct-shape interpretation from the emitted role alone. Require
    # independent parsed IFC and raw inverse consumer gate.
    plans = {fid: len(pairs) for fid,(closure,pairs) in prelim.items() if
             closure == b"$" and links.get(fid, (None,None))[1] == "direct"}
    direct, blocked = inverse_gate(ifc, plans, hashes["model.ifc"])
    for fid,(closure,pairs) in prelim.items():
        owner,role = links.get(fid, (None,"none"))
        for i,j,*_ in pairs:
            if closure != b"$":
                totals["explicit_closed_or_open_role"] += 1
                continue
            if role != "direct":
                totals["non_direct_or_mapped_role"] += 1
                continue
            if fid not in direct:
                totals["direct_inverse_gate_refused"] += 1
                continue
            totals["unique_direct_shape_pair"] += 1
            body = bodies.get(owner)
            if body is None:
                totals["no_complete_native_trace_for_owner"] += 1
                continue
            verdict,row = source_gate(body,i,j)
            groups[(body["ifc_type"], classify_source(row), verdict)] += 1
            totals[verdict] += 1
            if verdict == "plane_same_primitive_constant_normals":
                totals["plane_source_class_and_run_shape_witness"] += 1
                totals["plane_native_render_style_nonnegative"] += int(row["render_style_id"] >= 0)
                totals["plane_native_material_id_present"] += int(row["material_id"] is not None)
                totals["plane_material_run_present"] += int(row["part_run"] is not None)
                totals["plane_material_run_resolved_index"] += int(
                    row["part_run"] is not None and row["part_run"].get("material_index") is not None)
                suspect = next(s for s in row["suspects"] if s["triangle"] == i)
                totals["plane_suspect_intrinsic_present"] += int(suspect["intrinsic"] is not None)
                totals["plane_suspect_normals_present"] += int(suspect["normals"] is not None)
                # Mate has nonzero serialized cross by diagonal census, hence
                # M16's sparse per-suspect trace cannot supply its raw bits.
                demand(not any(s["triangle"] == j for s in row["suspects"]),
                       "mate unexpectedly present in sparse zero list")
                totals["plane_mate_intrinsic_not_recorded"] += 1
    totals["pairs_admitted_for_edit"] = 0
    return {
        "status": "read_only_research",
        "artifact_sha256": hashes,
        "exact_zero_triangles": mesh_totals["exact_zero"],
        "counts": dict(sorted(totals.items())),
        "source_groups": [{"ifc_type": a, "native_source_class": b, "verdict": c, "pairs": n}
                          for (a,b,c),n in sorted(groups.items())],
        "direct_owner_gate_blocker_sets_by_kind": dict(Counter(reason for reasons in blocked.values()
                                                              for reason in reasons)),
        "limitations": [
            "Individual preliminary exact planar pairs from full sparse witness coverage; may overlap.",
            "Emitter link identifies actual emitted body only; mapped and non-unique owners refused.",
            "Native source role, primitive extent and material run are converter trace, not authored native oracle.",
            "Nonzero mate intrinsic/world bits are not in M16 sparse trace; same primitive does not prove the missing intrinsic triangle geometry.",
            "No face edit, count/order change or quantity promotion performed.",
        ],
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dir",type=Path)
    p.add_argument("witness_dir",type=Path)
    a=p.parse_args()
    print(json.dumps(audit(a.baseline_dir,a.witness_dir),indent=2,sort_keys=True))


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError) as e:
        sys.exit(f"M16 diagonal source audit refused: {e}")
