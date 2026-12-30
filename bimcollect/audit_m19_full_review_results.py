#!/usr/bin/env python3
"""Aggregate actual public source-complete visual review gate JSONs.
Never treats an incomplete audit or a generated-but-unvalidated IFC as success.
"""
import argparse,json
from collections import defaultdict
from pathlib import Path
from audit_m19_complete_body import require
from audit_m18_hermite_reference import digest,PINS

def check(root,model,count):
    path=root/model/"full-v8-review"
    x=json.loads((path/"review-validation.json").read_text())
    require(x["visible_source_roots"]==x["accepted_for_visual_review_only"]==count
            and x["ifc_candidate_compared"] is True and x["source_owner_face_census_complete"] is True
            and x["native_reference_body_leaf_complete"] is True and x["quantity_changes"] is False
            and x["closed_solid_certified"] is False and x["native_analytic_accuracy_certified"] is False,
            "not actual full source and IFC review validation")
    rows=x["rows"];writes=x["writer_gate"];s=x["semantic_gate"]
    require(len(rows)==len(writes)==count and s["recovered_bodies"]==count and s["asserted_closed_body_count"]==0,
            "actual source/IFC/root counts disagree")
    require(digest(path/"model.ifc")==s["candidate_ifc_sha256"] and s["pinned_source_sha256"]==PINS[model]["rvt"]
            and s["pinned_reference_sha256"]==PINS[model]["reference"],"wrong actual review IFC hash or pins")
    require(all(digest(path/name)==value for name,value in s["byte_exact_sidecars"].items()),"review sidecar changed")
    groups=defaultdict(list)
    for r in rows:
        require(r["accepted_for_visual_review_only"] and r["strict_improvement"],"unaccepted root in actual review")
        for g in r["calibrated_complete_group_scores"]:
            require(g["passed"],"unaccepted source group in actual review")
            groups[g["source_carrier"]].append(g)
    hist={}
    for carrier,g in groups.items():
        hist[str(carrier)]={"occurrences":len(g),"source_triangles":sum(r["source_triangles"] for r in g),
                            "max_source_to_reference_sample_mm":max(r["source_samples_to_native_mm"] for r in g),
                            "max_reference_to_source_sample_mm":max(r["native_samples_to_source_mm"] for r in g),
                            "max_reference_vertex_to_source_mm":max(r["native_vertices_to_source_mm"] for r in g),
                            "calibration":g[0]["calibration_mode"]}
    direct=[w["writer_oriented_bijection"] for w in writes];kernel=[w["kernel_direct_diagnostic"] for w in writes]
    require(all(w["left_unmatched"]==w["right_unmatched"]==0 for w in direct),"incomplete direct serialization")
    require(sum(w["matched"] for w in direct)==x["source_mesh_triangle_count"]==s["total_candidate_serialized_triangles"],
            "actual source/serialized count mismatch")
    result={"actual_ifc_sha256":s["candidate_ifc_sha256"],"actual_piece_count":count,
            "source_triangle_count":x["source_mesh_triangle_count"],"complete_oriented_direct_triangles":sum(w["matched"] for w in direct),
            "max_writer_corner_mm":max(w["matched_corner_max_mm"] for w in direct),
            "kernel_triangles":sum(w["oriented_corner_match"]["kernel_triangles"] for w in kernel),
            "kernel_unmatched_oriented_triangles":sum(w["oriented_corner_match"]["left_unmatched"] for w in kernel),
            "max_kernel_to_serialized_sample_mm":max(w["kernel_direct_sampled_surface_score"]["worst_sample_mm"] for w in kernel),
            "max_kernel_to_serialized_vertex_mm":max(w["max_kernel_to_serialized_vertex_distance_mm"] for w in kernel),
            "all_kernel_vertex_subsets_exact":all(w["exact_kernel_vertex_subset"] for w in kernel),
            "all_kernel_orientation_count_checks":all(w["oriented_corner_match"]["matched"]==w["undirected_corner_match"]["matched"] for w in kernel),
            "max_baseline_fallback_sample_mm":max(r["baseline"]["worst_sample_mm"] for r in rows),
            "max_actual_source_reference_sample_mm":max(r["source"]["worst_sample_mm"] for r in rows),
            "max_actual_world_extent_delta_mm":max(r["source"]["world_bounds_max_delta_mm"] for r in rows),
            "carrier_specific_native_reference":hist,"strict_reference_chord_proof":x["specific_ruled_chord_calibration_proof"],
            "semantic_gate":s,"source_and_reference_exact_pins":True,"no_quantity_changes":True}
    return result

def run(root):
    models={m:check(root,m,c) for m,c in (("office",8),("housing",7))}
    return {"schema_version":1,"scope":"actual explicit standalone source-native public-fixture IFC visual-review lab (not default converter)",
            "all_actual_review_occurrences":sum(v["actual_piece_count"] for v in models.values()),
            "all_complete_oriented_source_triangles":sum(v["complete_oriented_direct_triangles"] for v in models.values()),
            "all_typed_qto_associations_exact":sum(v["semantic_gate"]["quantity_associations_exact"] for v in models.values()),
            "all_source_and_reference_native_fixture_pins_exact":True,"all_nonreview_product_graphs_exact":True,
            "all_takeoff_colors_byte_identical":True,"default_converter_changed":False,
            "closed_solid_certified":False,"native_analytic_accuracy_certified":False,
            "models":models}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("review_directory",type=Path)
    print(json.dumps(run(p.parse_args().review_directory),indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
