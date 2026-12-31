#!/usr/bin/env python3
"""Compact public aggregate of strict holdout scores and independent diagnostic
witnesses; never copies source/reference vertices or local raw payloads."""
import argparse,pathlib,json,hashlib

def read(path):return json.loads(path.read_text())

def check(x,s):
    if not x:raise ValueError(s)

def group_score(path,expected,provenance):
    g=read(path);rows=g["source_complete_occurrence_scores"]
    check(len(rows)==expected and g["source_complete_occurrence_count"]==expected and
        g["strict_review_1mm_gate_pass_count"]==sum(bool(x["strict_review_1mm_gate_pass"]) for x in rows)
        and not g["reference_used_to_generate_geometry"],"score scope mismatch")
    mx=lambda section,key:max(x[section][key] for x in rows)
    mn=lambda section,key:min(x[section][key] for x in rows)
    return {"group":g["group"],"family":g["family"],"score_provenance":provenance,
      "source_complete_and_scored":expected,"strict_1mm_gate_pass_count":g["strict_review_1mm_gate_pass_count"],
      "source_triangles_total":sum(x["source_triangles"] for x in rows),
      "all_improved_over_record_box_both_directions":all(x["source"]["source_to_reference_mm"]<x["baseline"]["source_to_reference_mm"] and
        x["source"]["reference_to_source_mm"]<x["baseline"]["reference_to_source_mm"] for x in rows),
      "finite_source_to_reference_mm_range":[mn("source","source_to_reference_mm"),mx("source","source_to_reference_mm")],
      "finite_reference_to_source_mm_range":[mn("source","reference_to_source_mm"),mx("source","reference_to_source_mm")],
      "max_actual_reference_vertex_error_mm":mx("source","reference_vertex_to_source_mm"),
      "max_world_aabb_delta_mm":mx("source","world_aabb_delta_mm"),
      "baseline_forward_max_mm":mx("baseline","source_to_reference_mm"),
      "baseline_reverse_max_mm":mx("baseline","reference_to_source_mm")}

def outlier(path):
    g=read(path);check(not g["strict_1mm_gate_pass"],"unexpected release claim")
    v=g["results"]["reference_vertices"]
    check(v["over_1mm"]==v["outlier_actual_used_raw_STEP_vertex_count"]+v["outlier_not_used_raw_STEP_vertex_count"],"vertex count mismatch")
    return {"group":g["group"],"public_root":g["public_root"],"source_triangles":g["source_triangles"],
      "reference_triangles":g["reference_triangles"],
      "forward_sample_outliers_over_1mm":g["results"]["forward"]["over_1mm"],
      "reverse_sample_outliers_over_1mm":g["results"]["reverse"]["over_1mm"],
      "used_raw_step_reference_vertex_outliers_over_1mm":v["outlier_actual_used_raw_STEP_vertex_count"],
      "kernel_only_reference_vertex_outliers_over_1mm":v["outlier_not_used_raw_STEP_vertex_count"],
      "max_reference_vertex_error_mm":v["maximum_mm"],
      "forward_worst_mm":g["results"]["forward"]["maximum_mm"],
      "reverse_worst_mm":g["results"]["reverse"]["maximum_mm"],
      "forward_worst_source_face_class":g["results"]["forward"]["maximum_source_face"]["class"],
      "forward_worst_source_face_tag":g["results"]["forward"]["maximum_source_face"]["tag"],
      "reverse_worst_source_face_class":g["results"]["reverse"]["maximum_source_face"]["class"],
      "reverse_worst_source_face_tag":g["results"]["reverse"]["maximum_source_face"]["tag"]}

def chord(path):
    g=read(path);check(not g["strict_1mm_gate_pass"] and not g["continuous_bound_certified"],"unexpected release claim")
    result={"group":g["group"],"public_root":g["public_root"],"native_ref_corner_residual_limit_mm":g["corner_residual_limit_mm"],"source_sample_sag_limit_mm":g["source_sample_sag_limit_mm"]}
    for direction in ("forward","reverse"):
        q=[x for x in g["results"] if x["direction"]==direction]
        n=sum(x["sample_outliers"] for x in q)
        k=sum(x["classifiable_actual_same_face_chord_sample_outliers"] for x in q)
        u=sum(x["unclassified_outliers"] for x in q)
        check(n==k+u,"classification count mismatch")
        result[direction]={"outliers_over_1mm":n,"same_face_actual_chord_witness_outliers":k,"unclassified_outliers":u,
            "max_actual_outlier_mm":max(x["max_actual_outlier_mm"] for x in q),
            "max_unclassified_outlier_mm":max(x["max_unclassified_outlier_mm"] for x in q)}
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--m20",type=pathlib.Path,required=True);p.add_argument("--m21",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
    scores=[group_score(a.m20/"office-0.reference-aggregate.json",10,"M20 actual all-shower occurrence measurements"),
      group_score(a.m20/"housing-4.reference-aggregate.json",11,"M20 actual all-shower occurrence measurements"),
      group_score(a.m21/"office-2.ido-all-reference-aggregate.json",19,"M21 actual all occurrence measurements"),
      group_score(a.m21/"housing-3.toilet-all-reference-aggregate.json",6,"M21 actual all occurrence measurements")]
    outliers=[outlier(a.m21/f) for f in ("shower-outliers-local.json","ido-2576358-outliers-local.json","ido-2607905-outliers-local.json","toilet-outliers-local.json")]
    chords=[chord(a.m21/f) for f in ("shower-chord-1832412.json","ido-chord-2576358.json","ido-chord-2607905.json")]
    for c in chords:
        o=next(v for v in outliers if v["public_root"]==c["public_root"])
        for d in ("forward","reverse"):check(c[d]["outliers_over_1mm"]==o[f"{d}_sample_outliers_over_1mm"],"chord/outlier sample census mismatch")
    v=read(a.m21/"toilet-void-results.json");vr=v["results"];check(v["tested_occurrences"]==len(vr)==6 and all(not x["strict_1mm_gate_pass"] for x in vr),"toilet scope")
    check(sum(x["classified_reference_kernel_void_fill_outliers"] for x in vr)==468,"actual void-fill sample count changed")
    void={"tested_occurrences":len(vr),"all_strict_1mm_gate_fail":True,"all_worst_reverse_outliers_classified_as_reference_kernel_void_fill":True,
      "total_reverse_outliers_over_1mm":sum(x["reverse_outliers_over_1mm"] for x in vr),
      "total_classified_void_fill_outliers":sum(x["classified_reference_kernel_void_fill_outliers"] for x in vr),
      "total_unclassified_reverse_outliers":sum(x["unclassified_reverse_outliers"] for x in vr),
      "maximum_classified_mm":max(x["max_classified_mm"] for x in vr),
      "source_plane_native_inner_ring_count":vr[0]["current_native_source_inner_ring_count"],
      "source_plane_triangles_per_occurrence":vr[0]["source_plane_mesh_triangle_count"],
      "max_source_mesh_outside_native_trim_area_mm2":max(x["source_plane_mesh_outside_trim_area_mm2"] for x in vr),
      "raw_reference_polygon_invalid_reason":vr[0]["raw_polygon_invalid_reason"],
      "min_classified_raw_polygon_boundary_margin_mm":min(x["minimum_classified_raw_ring_boundary_margin_mm"] for x in vr),
      "max_attributed_raw_polygon_kernel_triangle_area_outside_source_trim_mm2":max(x["maximum_attributed_reference_triangle_area_outside_native_source_trim_mm2"] for x in vr)}
    count=sum(x["source_complete_and_scored"] for x in scores)
    check(count==46 and sum(x["strict_1mm_gate_pass_count"] for x in scores)==0,"production gate status changed")
    result={"scope":"Exact public 2024 Nordic same-save RVT/IFC holdouts; source-only M20 mesh arrays",
      "source_complete_and_actual_reference_scored":count,"strict_1mm_gate_pass_count":0,
      "production_default_promoted":False,"reference_used_to_generate_geometry":False,
      "IFC_geometry_or_quantity_change":False,"continuous_error_bound_certified":False,
      "strict_scoring_groups":scores,"representative_outlier_diagnostics":outliers,
      "representative_same_face_chord_diagnostics":chords,"all_toilet_void_fill_diagnostic":void,
      "raw_source_mesh_sha256":{g:hashlib.sha256((a.m20/(g+".measured-mesh-local.jsonl")).read_bytes()).hexdigest() for g in ("office-0","office-2","housing-3","housing-4")}}
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
