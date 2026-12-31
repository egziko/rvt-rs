#!/usr/bin/env python3
"""Untimed exact public holdout verification, with fixed M24 source/flags/epoch."""
import argparse, hashlib, importlib.util, json, os
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument('--candidate-sha256',required=True)
ap.add_argument('--out',type=Path,required=True)
ap.add_argument('--case',action='append',required=True)
a=ap.parse_args()
root=Path(__file__).resolve().parent.parent
p=root/'m25-performance-plan'/'benchmark_abba.py'
spec=importlib.util.spec_from_file_location('abba',p)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
manifest=m.read(root/'m25-performance-plan'/'M25-ABBA-CASES.json')
cases={e['case']:e for e in manifest['cases']}
binary=root/'m25-perf-binaries'/'m25-b-feature'
m.require(m.digest(binary)==a.candidate_sha256,'candidate binary drift')
out=a.out.resolve()
out.mkdir(mode=0o700,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_')}
env['SOURCE_DATE_EPOCH']=str(manifest['epoch'])
results=[]
for name in a.case:
    case=cases[name]
    source=root/case['source']
    m.require(m.digest(source)==case['source_sha256'],'pinned source drift')
    d=out/name
    res=m.child(m.cmd(binary,source,case),d,env)
    m.require(m.digest(source)==case['source_sha256'] and m.digest(binary)==a.candidate_sha256,'input drift')
    exact=res['artifact_hashes']==case['expected_hashes']
    summary={'case':name,'source_sha256':case['source_sha256'],'flags':{k:case[k] for k in ('properties','recovery','placement')},'expected_hashes':case['expected_hashes'],'actual_hashes':res['artifact_hashes'],'all_artifacts_exact':exact}
    results.append(summary)
    report={'schema':1,'status':'complete' if len(results)==len(a.case) and all(r['all_artifacts_exact'] for r in results) else 'failed' if not exact else 'in-progress','candidate_binary_sha256':a.candidate_sha256,'baseline_binary_sha256':manifest['baseline_feature_binary_sha256'],'fixture_manifest_sha256':m.digest(root/'m25-performance-plan'/'M25-ABBA-CASES.json'),'epoch':manifest['epoch'],'exact_artifact_total':4*sum(r['all_artifacts_exact'] for r in results),'timing_claim':'not benchmarked; discarded timings','cases':results}
    (out/'controls.json').write_text(json.dumps(report,indent=2)+'\n')
    print(name,exact,flush=True)
    m.require(exact,'artifact mismatch; preserve outputs')
    m.safe_delete(d)
