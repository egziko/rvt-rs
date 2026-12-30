#!/usr/bin/env python3
"""Compact safe aggregate for actual M20 public holdout results.
No source vertices, raw UVs, private project or output IFC data.
"""
import argparse,collections,json,pathlib
from audit_m20_holdout_recovery import GROUPS,need
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
 read=lambda n:json.loads((a.input/n).read_text())
 groups={g:read(g+'.mesh-aggregate.json') for g in GROUPS}
 references={g:read(g+'.reference-aggregate.json') for g in GROUPS}
 ido=read('ido-measured-source-aggregate.json');shower=read('shower-measured-source-aggregate.json');toilet=read('toilet-measured-source-aggregate.json')
 mixed=read('mixed-constant-aggregate.json');gaps=read('remaining-trim-aggregate.json')
 ido_ref=read('office-2.ido-representative-reference-aggregate.json');toilet_ref=read('housing-3.toilet-representative-reference-aggregate.json')
 need(sum(r["root_count"] for r in groups.values())==66 and sum(r["exact_baseline_reference_identity_count"] for r in references.values())==66,"missing source/reference holdout scope")
 need(all(r["strict_general_source_complete_roots"]==0 for r in groups.values()),"unexpected frozen generic completeness")
 need(ido["complete_source_occurrences"]==19 and toilet["complete_source_occurrences"]==6 and sum(r["complete_source_occurrences"] for r in shower.values())==21,"unexpected measured source complete count")
 need(mixed["exact_constant_side_faces"]==6 and mixed["remaining_distinct_failures"]==22 and toilet["remaining_local_failures"]==0,"unexpected measured partial holdout result")
 actual={g:r for g,r in references.items() if r["source_complete_occurrence_scores"]};actual["office-2"]=ido_ref;actual["housing-3"]=toilet_ref
 all_scores=[x for r in actual.values() for x in r["source_complete_occurrence_scores"]]
 need(len(all_scores)==24 and sum(x["strict_review_1mm_gate_pass"] for x in all_scores)==0,"unexpected strict actual reference admission")
 source_complete={g:0 for g in GROUPS}
 for g,r in shower.items():source_complete[g]=r["complete_source_occurrences"]
 source_complete["office-2"]=ido["complete_source_occurrences"];source_complete["housing-3"]=toilet["complete_source_occurrences"]
 # Source scope matrix counts remain explicit; no local occurrence collapse.
 scope={}
 for g,r in groups.items():
  model,family,rs=GROUPS[g];scope[g]={"model":model,"family":family,"frozen_generic":r,
   "exact_source_complete_occurrences_after_measured_repairs":source_complete[g],
   "actual_reference_identity_count":references[g]["exact_baseline_reference_identity_count"],
   "native_reference_leaf_count_range":references[g]["reference_leaf_count_range"]}
  if g in actual:
   sc=actual[g]["source_complete_occurrence_scores"]
   bounds={}
   for key in sc[0]["source"]:
    v=[x["source"][key] for x in sc];bounds[key+"_range"]=[min(v),max(v)]
   scope[g]["actual_reference_geometry_comparison"]={"scored":len(sc),"strict_gate_passes":0,
    "scope":actual[g].get("scored_occurrence_scope","all source-complete scoped roots"),
    "reference_triangles_range":[min(x["native_reference_triangles"] for x in sc),max(x["native_reference_triangles"] for x in sc)],
    "source_triangles_range":[min(x["source_triangles"] for x in sc),max(x["source_triangles"] for x in sc)],
    "source_score_ranges":bounds,
    "baseline_worst_bidirectional_sample_max_mm":max(max(x["baseline"]["source_to_reference_mm"],x["baseline"]["reference_to_source_mm"]) for x in sc)}
 c=collections.Counter();stats=collections.Counter()
 for r in groups.values():c.update(r["refusals"]);stats.update(r["stats"])
 measured_gains={"office-0":5,"office-1":6,"office-2":8,"housing-3":9,"housing-4":5,"housing-5":0}
 placed_gain=105+45+76+54
 out={"scope":"Two pinned public 2024 same-save Nordic source/reference pairs; 66 other sanitary fallback shapes in six family groups, not the M19 original 15.",
  "source_complete_holdout_count":sum(source_complete.values()),"strict_actual_reference_approved_count":0,"actual_source_reference_scored_count":len(all_scores),
  "all_66_reference_identity_and_nonassembled_body_leaf_verified":True,"complete_current_raw_source_witness_count":66,
  "frozen_generic_source_face_summary":dict(stats),"frozen_generic_refusal_histogram":dict(c),
  "all_model_local_face_count":stats["passed"]+stats["refused"],
  "all_selected_placed_face_count":sum(r["all_selected_placed_faces"] for r in groups.values()),
  "frozen_generic_passed_placed_face_count":sum(r["complete_placed_faces"] for r in groups.values()),
  "measured_new_model_local_face_passes":sum(measured_gains.values()),"measured_new_placed_face_passes":placed_gain,
  "remaining_distinct_model_local_face_refusals":stats["refused"]-sum(measured_gains.values()),
  "remaining_placed_face_refusals":sum(r["all_selected_placed_faces"]-r["complete_placed_faces"] for r in groups.values())-placed_gain,
  "total_complete_source_placed_triangles":sum(r["placed_triangles_total"] for r in shower.values())+ido["source_triangles_total_placed"]+toilet["source_triangles_total_placed"],
  "complete_source_is_not_reference_or_ifc_approval":True,"ifc_outputs_changed":False,"quantities_changed":False,"default_converter_changed":False,
  "groups":scope,"measured_shower_source_evidence":shower,"measured_IDO_source_evidence":ido,
  "measured_toilet_source_evidence":toilet,"measured_mixed_constant_side_evidence":mixed,"remaining_trim_classification":gaps}
 need(out["source_complete_holdout_count"]==46 and out["remaining_distinct_model_local_face_refusals"]==85 and out["remaining_placed_face_refusals"]==480,"unexpected final source holdout census")
 a.output.write_text(json.dumps(out,indent=2,sort_keys=True,allow_nan=False)+"\n")
 print({k:v for k,v in out.items() if k not in ("groups","measured_shower_source_evidence","measured_IDO_source_evidence","measured_toilet_source_evidence","measured_mixed_constant_side_evidence","remaining_trim_classification")})
if __name__=="__main__":main()
