#!/usr/bin/env python3
"""Verify actual native-selected M20 IFC review reports and artifact hashes."""
import argparse,json
from collections import defaultdict
from pathlib import Path
from audit_m20_native_review import PINS, digest, require

def check(model,path,cli_sha,probe_sha):
    pin=PINS[model];n=len(pin["targets"])
    x=json.loads((path/"review-validation.json").read_text())
    require(x["visible_source_roots"]==x["accepted_for_visual_review_only"]==n
            and x["source_owner_face_census_complete"] and x["native_reference_body_leaf_complete"]
            and x["ifc_candidate_compared"] is True
            and x["quantity_changes"] is False and x["closed_solid_certified"] is False
            and x["native_analytic_accuracy_certified"] is False,"not a full validated actual native IFC review")
    require(x["candidate_cli_binary_sha256"]==cli_sha and x["native_probe_binary_sha256"]==probe_sha,
            "actual candidate/source-probe binary provenance mismatch")
    require(x["exact_retained_source_faces"]==27*n,"exact pre-existing native carrier face count mismatch")
    w=x["writer_gate"];rows=x["rows"];s=x["semantic_gate"]
    require(len(w)==len(rows)==n and s["recovered_bodies"]==n and s["asserted_closed_body_count"]==0,
            "native source/writer/semantic root count mismatch")
    require(digest(path/"model.ifc")==s["candidate_ifc_sha256"] and s["pinned_source_sha256"]==pin["rvt"]
            and s["pinned_reference_sha256"]==pin["reference"],"actual output/pins mismatch")
    require(all(digest(path/name)==value for name,value in s["byte_exact_sidecars"].items()),
            "actual review sidecar changed")
    require(set(s["byte_exact_sidecars"])=={"takeoff.json","colors.json"},"missing exact sidecars")
    d=[r["writer_oriented_bijection"] for r in w]
    k=[r["kernel_direct_diagnostic"] for r in w]
    require(all(r["left_unmatched"]==r["right_unmatched"]==0 for r in d)
            and sum(r["matched"] for r in d)==x["source_mesh_triangle_count"]==s["total_candidate_serialized_triangles"],
            "incomplete actual serialized oriented triangle census")
    # Aggregate actual direct/semantic success independently of any viewer
    # kernel reversal. Do not promote a failed kernel check into a pass.
    kernel_surface_ok=all(r["max_kernel_to_serialized_vertex_distance_mm"]<=.000001
                and r["kernel_direct_sampled_surface_score"]["worst_sample_mm"]<=.05
                and r["kernel_direct_sampled_surface_score"]["world_bounds_max_delta_mm"]<=.003048 for r in k)
    kernel_full_ok=all(r["passed"] and r["meaningful_exact_reversed_triples"]==0 for r in k)
    require(x["all_kernel_exact_winding_and_surface_checks_pass"]==kernel_full_ok and
            all(r["passed"]==(r["meaningful_exact_reversed_triples"]==0
                and r["kernel_direct_sampled_surface_score"]["worst_sample_mm"]<=.05
                and r["kernel_direct_sampled_surface_score"]["world_bounds_max_delta_mm"]<=.003048)
                for r in k),"actual kernel report status mismatch")
    groups=defaultdict(list)
    for row in rows:
        require(row["strict_improvement"] and row["accepted_for_visual_review_only"],"native source criterion failed")
        for g in row["calibrated_complete_group_scores"]:
            require(g["passed"],"native carrier criterion failed")
            groups[g["source_carrier"]].append(g)
    history={str(c):{"occurrences":len(gs),"source_triangles":sum(g["source_triangles"] for g in gs),
        "max_source_to_reference_sample_mm":max(g["source_samples_to_native_mm"] for g in gs),
        "max_reference_to_source_sample_mm":max(g["native_samples_to_source_mm"] for g in gs),
        "max_reference_vertex_to_source_mm":max(g["native_vertices_to_source_mm"] for g in gs),
        "calibration":gs[0]["calibration_mode"]} for c,gs in groups.items()}
    require(history["148"]["occurrences"]==history["149"]["occurrences"]==history["384"]["occurrences"]==n
            and history["417"]["occurrences"]==(n-1 if model=="office" else n),"actual group census mismatch")
    return {"actual_ifc_sha256":s["candidate_ifc_sha256"],"actual_piece_count":n,
            "actual_complete_oriented_source_triangles":sum(r["matched"] for r in d),
            "max_serialized_source_corner_mm":max(r["matched_corner_max_mm"] for r in d),
            "max_actual_source_reference_sample_mm":max(r["source"]["worst_sample_mm"] for r in rows),
            "max_actual_baseline_reference_sample_mm":max(r["baseline"]["worst_sample_mm"] for r in rows),
            "max_actual_world_extent_delta_mm":max(r["source"]["world_bounds_max_delta_mm"] for r in rows),
            "kernel_triangles":sum(r["kernel_triangles"] for r in k),
            "kernel_exact_oriented_position_triples":sum(r["exact_same_position_triple_oriented_matches"] for r in k),
            "kernel_exact_reversed_position_triples":sum(r["exact_same_position_triple_reversed_matches"] for r in k),
            "kernel_meaningful_exact_reversed_position_triples":sum(r["meaningful_exact_reversed_triples"] for r in k),
            "kernel_different_position_triples":sum(r["different_kernel_position_triples"] for r in k),
            "kernel_max_exact_reversed_altitude_mm":max(r["max_exact_reversed_altitude_mm"] for r in k),
            "kernel_max_exact_reversed_area_mm2":max(r["max_exact_reversed_area_mm2"] for r in k),
            "kernel_max_exact_reversed_edge_mm":max(r["max_exact_reversed_edge_mm"] for r in k),
            "kernel_surface_vertex_checks_pass":kernel_surface_ok,"all_kernel_exact_winding_and_surface_checks_pass":kernel_full_ok,
            "actual_mapped_occurrences":x["actual_mapped_occurrences"],"actual_direct_occurrences":x["actual_direct_occurrences"],
            "max_kernel_to_serialized_sample_mm":max(r["kernel_direct_sampled_surface_score"]["worst_sample_mm"] for r in k),
            "max_kernel_to_serialized_vertex_mm":max(r["max_kernel_to_serialized_vertex_distance_mm"] for r in k),
            "all_kernel_vertex_subsets_exact":all(r["exact_kernel_vertex_subset"] for r in k),
            "exact_retained_source_faces":x["exact_retained_source_faces"],
            "native_probe_output_sha256":x["native_probe_output_sha256"],
            "independent_scope_witness_sha256":x["independent_scope_witness_sha256"],
            "prior_native_control_witness_sha256":x["prior_native_control_witness_sha256"],
            "carrier_specific_native_reference":history,"specific_reference_chord_proof":x["specific_ruled_chord_calibration_proof"],
            "semantic_gate":s}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("office","housing","candidate-binary","probe-binary"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();cli_sha=digest(a.candidate_binary);probe_sha=digest(a.probe_binary)
    models={m:check(m,getattr(a,m),cli_sha,probe_sha) for m in ("office","housing")}
    result={"schema_version":1,"scope":"actual M20 native Rust selected public sanitary surface review; no Python geometry postprocessor",
            "candidate_cli_binary_sha256":cli_sha,"native_source_probe_binary_sha256":probe_sha,
            "actual_native_review_bodies":sum(v["actual_piece_count"] for v in models.values()),
            "actual_complete_oriented_source_triangles":sum(v["actual_complete_oriented_source_triangles"] for v in models.values()),
            "all_typed_qto_associations_exact":sum(v["semantic_gate"]["quantity_associations_exact"] for v in models.values()),
            "all_product_metadata_and_placements_exact":sum(v["semantic_gate"]["products"] for v in models.values()),
            "all_actual_direct_and_semantic_reviews_pass":True,
            "all_kernel_exact_winding_and_surface_checks_pass":all(v["all_kernel_exact_winding_and_surface_checks_pass"] for v in models.values()),
            "default_converter_promotion_claimed":False,"closed_solid_certified":False,
            "continuous_reference_error_bound_certified":False,"native_analytic_accuracy_certified":False,
            "models":models}
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
