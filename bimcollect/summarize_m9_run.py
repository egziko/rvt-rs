#!/usr/bin/env python3
"""Aggregate-only benchmark report from complete M9 tests."""
from pathlib import Path
import argparse,hashlib,json
from collections import Counter

def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def sumcounts(rows,key):
    output=Counter()
    for r in rows:output.update(r['census'].get(key,{}))
    return dict(output)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('fixture_root',type=Path);p.add_argument('output',type=Path);p.add_argument('--historical-results',type=Path,required=True);p.add_argument('--m8-commit',required=True);p.add_argument('--api-result',type=Path);args=p.parse_args()
    root=args.fixture_root;history=args.historical_results
    m8=load(history/'M8-RECOVERY-RESULTS.json');holdout=load(history/'M8-HOLDOUTS-RESULTS.json')
    old={**m8['fixtures'],**m8['extra_r2025_stair_room_fixture_regressions'],**holdout['pairs']};assert len(old)==25
    converted={}
    for mode in ('prior-off','prior-on','candidate-off','candidate-on'):
        report=load(root/f'convert-{mode}.json');assert not report['errors'] and set(report['results'])==set(old)
        converted[mode]=report['results']
        for name,row in report['results'].items():
            key='on' if mode.endswith('-on') else 'off';assert row['artifact_sha256']==old[name]['artifact_sha256'][key]
    baseline=load(root/'audit-prior-on.json');candidate=load(root/'audit-candidate-on.json')
    assert not baseline['errors'] and candidate['all_passed'] and not candidate['errors'] and set(candidate['results'])==set(old)
    assert all(row['new_recoveries']==0 and row['historical_default_identical'] for row in candidate['results'].values())
    core=candidate['scope']['core']['conventional_qto_counts']; assert core['within_1pct']==m8['core_conventional_within']
    prior_views=load(root/'prior-views-results.json');candidate_views=load(root/'candidate-views-results.json')
    assert prior_views['all_passed'] and candidate_views['all_passed'] and set(candidate_views['results'])==set(prior_views['results'])
    catalog_success=[r for r in candidate_views['results'].values() if r['returncode']==0]
    catalog_refused=[n for n,r in candidate_views['results'].items() if r['returncode']!=0]
    assert all(r['census']['raw_catalog_exact'] and r['census']['versioned_relationships_verified'] for r in catalog_success)
    report={'base_stable_commit':args.m8_commit,'quantity_baseline_binary_sha256':sha(root/'m8-rvt-ifc'),
       'quantity_candidate_binary_sha256':(root/'candidate-off/office/binary.sha256').read_text().strip(),'catalog_baseline_binary_sha256':prior_views['binary_sha256'],'catalog_candidate_binary_sha256':candidate_views['binary_sha256'],
       'model_pairs':len(old),'all_default_artifact_hashes_exact':True,'all_opt_in_artifact_hashes_exact':True,
       'all_prior_quantities_recovery_review_and_non_qto_graphs_preserved':True,'core_conventional_denominator':m8['core_conventional_denominator'],
       'core_conventional_within':core['within_1pct'],'new_quantity_additions':0,'catalog_inputs':len(candidate_views['results']),
       'catalog_successful':len(catalog_success),'catalog_refused':catalog_refused,'all_legacy_raw_catalogs_exact':True,
       'all_versioned_relationship_oracles_passed':True,'catalog_counts':sumcounts(catalog_success,'counts'),
       'catalog_view_kinds':sumcounts(catalog_success,'view_kinds'),'layout_status_counts':sumcounts(catalog_success,'layout_status_counts'),
       'catalog_versioned_counts':{k:sum(row['census'][k] for row in catalog_success) for k in ('projected_crop_rectangles','turned_crop_rectangles','legacy_centers_withheld','annotation_crop_margins_read','plan_generated_level_ids_read')},
       'catalog_by_fixture':candidate_views['results'],'quantity_artifacts':{n:{'fixture_pin':old[n]['fixture_pin'],'artifact_sha256':old[n]['artifact_sha256']} for n in old}}
    preview_path=root/'preview-candidate/preview-results.json'
    if preview_path.is_file():
        preview=load(preview_path);assert preview['all_passed'];report['selected_plan_preview']=preview
        rows=list(preview['previews'].values());report['selected_plan_preview_totals']={
          'preview_count':len(rows),'drawn_element_instances':sum(r['native_element_ids_verified'] for r in rows),
          'actual_guid_instances_verified':sum(r['actual_guids_verified'] for r in rows),
          'section_segments':sum(r['drawn_segments'] for r in rows),
          'bidirectional_sample_points':sum(r['sample_points_checked']+r['reverse_sample_points_checked'] for r in rows),
          'max_sample_residual_ft':max(max(r['max_cut_distance_ft'],r['max_reverse_cut_distance_ft']) for r in rows)}
    if args.api_result:
        api=load(args.api_result);report['independent_revit_api_reference']=api
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('model_pairs','catalog_inputs','catalog_successful','catalog_refused','catalog_counts','catalog_view_kinds','layout_status_counts')},indent=2))
if __name__=='__main__':main()
