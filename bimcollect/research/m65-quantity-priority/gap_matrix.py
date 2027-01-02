#!/usr/bin/env python3
"""Aggregate public fixture Qto priority, no model content or per-owner IDs emitted.
Run without -O with the previously pinned IfcOpenShell 0.9.0.post1 environment.
Only the exact three tiny public references are opened; wider results use retained
public reports, not a fresh conversion and not production qualification.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import pathlib
import sys

P = argparse.ArgumentParser(__doc__)
P.add_argument('root', type=pathlib.Path, help='scratch root of previously measured public artifacts')
args = P.parse_args()
r = args.root.resolve()
sys.path[:0] = [str(r/'m64-cut-slab/source/bimcollect'), str(r/'m57-corpus')]
import ifcopenshell
from qto_census import qto_comparison
assert ifcopenshell.version == '0.9.0.post1'


def read(p):
    return json.loads(p.read_text())


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

reg_file = r/'m64-cut-slab/public/bimcollect/research/m64-cut-slab/NORMAL-REGRESSION.json'
reg = read(reg_file)
assert reg['candidate_sha'] == '7616a57f16dd2b2f6b777fa48ca9b1420cc60441e5827e248637b73439f67ce9'
rev_file = r/'m54-reference/M54-ARCHITECTURE-REVISION-RESULTS.json'
rev = read(rev_file)
pre_file = r/'m59-reference-handoff/public/bimcollect/research/m59-reference-preflight/RESULTS.json'
pre = read(pre_file)
assert rev['exact_saved_revision_count'] == 3
exact_names = ('01_Walls','11_RoofByExtrusion','18_WallJoins')
assert {k for k,v in rev['pairs'].items() if v['matching_saved_revision']} == set(exact_names)
exact = {}
for name in exact_names:
    candidate = r/'m59-roof/regression'/f'{name}-on'/'new'
    native = r/'m54-reference/models'/f'{name}.ifc'
    row = reg['cases'][f'{name}-on']
    assert row['exact_artifacts'] and row['source_sha256'] == rev['pairs'][name]['rvt_sha256']
    for artifact,digest in row['new_artifact_sha256'].items():
        assert sha(candidate/artifact) == digest
    assert sha(native) == rev['pairs'][name]['ifc_sha256']
    preflight = pre['public_controls'][name]
    assert preflight['native_release'] == 2025 and preflight['matching_saved_revision_witness'] and not preflight['production_qualified']
    compared = qto_comparison(ifcopenshell.open(str(candidate/'model.ifc')), ifcopenshell.open(str(native)))
    assert not compared['missing_positive_typed_reference_fields']
    for cls,c in compared['classes'].items():
        assert c['expected_matched_fields'] == c['reference_positive_fields'] == c['candidate_positive_fields'] == c['numeric_match_within_1pct_or_1e_minus5_SI']
    assert sum(c['matched_class_guid_tag'] for c in compared['classes'].values()) == compared['candidate_products'] == compared['reference_products']
    exact[name] = dict(**compared, source_sha256_from_verified_public_record=row['source_sha256'], reference_ifc_sha256=sha(native), current_regression_artifact_sha256=row['new_artifact_sha256'], native_release=2025, exact_revision_witness=True, operator_record_verified=False)


def build_gate_group(rows):
    cases = {}
    totals = defaultdict(Counter)
    fields = defaultdict(Counter)
    unprofiled = Counter()
    for label,relative,case_name,kind,report in rows:
        folder = r/relative
        g = read(folder/report)
        assert not g['admitted']
        t = read(folder/'takeoff.json')
        assert sha(folder/'takeoff.json') == g['bindings']['artifact_sha256']['takeoff']
        if case_name:
            current = reg['cases'][case_name]
            assert current['source_sha256'] == g['bindings']['input_sha256']
            assert current['new_artifact_sha256']['takeoff.json'] == g['bindings']['artifact_sha256']['takeoff']
            if kind == 'M64_actual_worker':
                assert g['bindings']['converter_sha256'] == reg['candidate_sha']
            elif kind == 'M63_gate_M64_takeoff_byte_parity':
                assert g['bindings']['converter_sha256'] == reg['baseline_sha']
            else:
                raise AssertionError('unrecognized case lane')
        else:
            assert kind == 'M61_performance_fixture'
            assert g['bindings']['converter_sha256'] == '5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0'
        cov = g['quantity_coverage']
        per_case = defaultdict(Counter)
        for e in t['elements']:
            per_case[e['ifc_class']].update(e['missing_fields'])
        for cls,v in cov['by_class'].items():
            assert v['expected'] - v['positive'] == sum(per_case[cls].values()), (label, cls)
            totals[cls].update(expected=v['expected'], positive=v['positive'])
            fields[cls].update(per_case[cls])
        unprofiled.update(cov['physical_scope']['unprofiled_nonopening_occurrences_by_class'])
        cases[label] = dict(lane=kind,source_release=g['revit_version'], expected=cov['expected'],positive=cov['positive'],source_sha256_from_gate_record=g['bindings']['input_sha256'],converter_sha256=g['bindings']['converter_sha256'],gate_report_sha256=sha(folder/report),takeoff_sha256=sha(folder/'takeoff.json'))
    by_class = {}
    for cls,v in sorted(totals.items(), key=lambda item:(item[1]['positive']-item[1]['expected'], item[0])):
        by_class[cls] = dict(expected=v['expected'],positive=v['positive'],missing=v['expected']-v['positive'],missing_by_field=dict(sorted(fields[cls].items())))
    return dict(cases=cases,by_class=by_class,total_expected=sum(v['expected'] for v in totals.values()),total_positive=sum(v['positive'] for v in totals.values()),unprofiled_nonopening_occurrences=dict(sorted(unprofiled.items())),reference_qualification=False)

arch = build_gate_group([
    ('Rooms doors windows 2025','m63-worker-validation/direct-rooms','12_Rooms_Door_Windows-on','M63_gate_M64_takeoff_byte_parity','gate.json'),
    ('Office 2024','m63-worker-validation/direct-slab','rvt-holdout-office-2024-on','M63_gate_M64_takeoff_byte_parity','gate.json'),
    ('Villa 2026','m63-worker-validation/direct-villa','VillaSavoye-on','M63_gate_M64_takeoff_byte_parity','gate.json'),
    ('House 2026','m64-cut-slab/worker-actual/new','rvt-holdout-2026-on','M64_actual_worker','gate.json'),
])
mep = build_gate_group([('Nordic HVAC 2024','m62-gate/hvac',None,'M61_performance_fixture','run1-a.json')])
# Historical cross-save comparison: do not use these as reference-positive recovery evidence.
wide_r_file = r/'m57-corpus/REVISION-RESULTS.json'
wide_q_file = r/'m57-corpus/QTO-RESULTS.json'
wide_r,wide_q = read(wide_r_file),read(wide_q_file)
assert wide_r['pair_count'] == 12 and wide_r['exact_revision_count'] == 0
assert all(not v['matching_saved_revision'] for v in wide_r['pairs'].values())
historical = defaultdict(Counter)
missing_old = defaultdict(Counter)
count = 0
for name,row in wide_q['cases'].items():
    if 'typed_quantity_census' not in row:
        continue
    assert name in wide_r['pairs']
    count += 1
    census = row['typed_quantity_census']
    for cls,c in census['classes'].items():
        historical[cls].update(c)
    for cls,c in census['missing_positive_typed_reference_fields'].items():
        missing_old[cls].update(c)
assert count == 6
wide = {cls:dict(positive_native_reference_candidate_missing=c['typed_reference_positive_candidate_missing'],missing_by_field=dict(sorted(missing_old[cls].items())),both_positive=c['both_positive_fields'],both_positive_outside_numeric_threshold=c['both_positive_fields']-c['numeric_match_within_1pct_or_1e_minus5_SI']) for cls,c in sorted(historical.items()) if c['typed_reference_positive_candidate_missing'] or c['both_positive_fields'] != c['numeric_match_within_1pct_or_1e_minus5_SI']}
print(json.dumps(dict(scope='public fixture prioritization, not source or production qualification',exact_three=exact,exact_distinct_models=3,exact_current_artifact_hashes_checked=12,revision_reference_report_sha256=sha(rev_file),regression_report_sha256=sha(reg_file),preflight_report_sha256=sha(pre_file),public_architecture_structural_gaps=arch,public_mep_older_performance_fixture_gaps=mep,cross_save_historical_screen=dict(exact_pairs=0,total_pairs=12,actual_comparison_pairs=count,by_class=wide,revision_report_sha256=sha(wide_r_file),quantity_report_sha256=sha(wide_q_file),reference_qualification=False)),indent=2,sort_keys=True))
