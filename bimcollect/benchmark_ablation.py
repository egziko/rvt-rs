#!/usr/bin/env python3
"""Linux-only ablation of the research build, with identical artifacts required.

Build one binary: cargo build --locked --profile ci --features unstable-research --bin rvt-ifc.
Masks: 0 prior baseline, 1 vectorized gzip markers, 2 slice DEFLATE,
4 dense tags, 8 deferred/guard/worker improvements, 16 indexed native selection
and route caching, 32 scoped definition retention, 64 adjacent shared-symbol cache.
128 eliminates redundant parameter definition cloning. Sum bits to test combinations.
Default research mask is 15.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def run(binary, input_path, mask, out, properties=True, provenance=False, placement=False, overweight=False, workers=1):
    out.mkdir(parents=True, exist_ok=False)
    ifc = out / 'model.ifc'
    diag = out / 'diagnostics.json'
    takeoff = out / 'takeoff.json'
    cmd = [str(binary), str(input_path), '-o', str(ifc), '--mode','geometry',
           '--diagnostics',str(diag),'--takeoff-report',str(takeoff),'--profile-timings','--profile-native-passes']
    if properties: cmd.append('--revit-property-sets')
    if placement: cmd.append('--revit-set-placement')
    if provenance: cmd.append('--element-provenance')
    env = dict(os.environ, SOURCE_DATE_EPOCH='946684800', RVT_PERF_ABLATION=str(mask),
               RVT_PERF_OVERWEIGHT_BATCHES='1' if overweight else '0',
               RVT_PERF_NATIVE_WORKERS=str(workers), RVT_IFC_SHARE_ENTITIES='0')
    start=time.monotonic()
    with (out/'cli.log').open('wb') as log:
        with subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env) as p:
            _,status,usage=os.wait4(p.pid,0)
            p.returncode=os.waitstatus_to_exitcode(status)
        seconds=time.monotonic()-start
    if p.returncode: raise RuntimeError(f'CLI exited {p.returncode}: {out/"cli.log"}')
    timings=None
    passes=[]
    for line in (out/'cli.log').read_text(encoding='utf8',errors='replace').splitlines():
        if line.startswith('rvt-ifc-profile: '): timings=json.loads(line.split(': ',1)[1])
        if line.startswith('rvt-native-pass: '): passes.append(json.loads(line.split(': ',1)[1]))
    if not timings or not passes: raise RuntimeError('Missing timing/pass ledger')
    walks=[x for x in passes if x['kind'] in ('extract','extract_graphs','definitions made')]
    by_source=collections.defaultdict(lambda: {'ms':0.,'walks':0,'inflated_bytes':0})
    for walk in walks:
        k=walk['source'] or walk['caller']
        x=by_source[k]; x['ms']+=walk['ms'];x['walks']+=1;x['inflated_bytes']+=walk['inflated_bytes']
    repeated=collections.defaultdict(list)
    for walk in walks:
        if walk['kind']!='definitions made': repeated[walk['selection']].append(walk)
    return {'mask':mask,'native_workers_requested':workers,'seconds':seconds,'cpu_seconds':usage.ru_utime+usage.ru_stime,'peak_rss_kib':usage.ru_maxrss,
            'sha256':{x.name:digest(x) for x in (ifc,diag,takeoff)},'stages_ms':timings,
            'native_events':dict(collections.Counter(x['kind'] for x in passes)),
            'native_walks':len(walks),'native_walk_ms':sum(x['ms'] for x in walks),
            'native_inflated_bytes':sum(x['inflated_bytes'] for x in walks),
            'native_top_sources': sorted(({'source':k,**v} for k,v in by_source.items()),key=lambda x:x['ms'],reverse=True),
            'repeated_selections': [{'selection':k,'walks':len(v),'ms':sum(x['ms'] for x in v),'callers':[x['caller'] for x in v]}
                                    for k,v in repeated.items() if len(v)>1]}

def main():
    if not sys.platform.startswith('linux'): raise SystemExit('Linux wait4 RSS units required')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary',type=Path,required=True)
    ap.add_argument('--out-dir',type=Path,required=True)
    ap.add_argument('--masks',type=int,nargs='+',required=True)
    ap.add_argument('--workers',type=int,nargs='+',default=None,
                    help='Explicit ordered worker counts; with one mask, run one sample per worker count.')
    ap.add_argument('--historical-baseline',type=Path,
                    help='Prior PERF-ABLATION-RESULTS.json, matched by exact RVT hash and filename.')
    ap.add_argument('--no-properties', action='store_true')
    ap.add_argument('--provenance', action='store_true')
    ap.add_argument('--revit-set-placement', action='store_true')
    ap.add_argument('--overweight-batches', action='store_true')
    ap.add_argument('rvt',type=Path)
    args=ap.parse_args()
    if any(not 0<=m<=255 for m in args.masks): ap.error('Masks must be 0..255')
    if args.workers is not None and (len(args.masks)!=1 or any(w not in (1,2,4,8) for w in args.workers)):
        ap.error('--workers requires exactly one mask and counts in {1,2,4,8}')
    out=args.out_dir.resolve()
    out.mkdir(parents=True,exist_ok=False)
    source=args.rvt.resolve(); binary=args.binary.resolve()
    samples=[]
    expected=None
    source_digest=digest(source)
    history=None
    if args.historical_baseline:
        if args.no_properties or args.provenance or args.revit_set_placement:
            ap.error('Historical baseline only supports standard options')
        fixtures=json.loads(args.historical_baseline.read_text())['fixtures']
        matches=[v for v in fixtures.values()
                 if v['fixture']==source.name and v['rvt_sha256']==source_digest]
        if len(matches)!=1: ap.error('No unique historical source match')
        history=next(s['sha256'] for s in matches[0]['samples'] if s['mask']==0)
    sequence=[(args.masks[0],w) for w in args.workers] if args.workers else [(m,1) for m in args.masks]
    for i,(mask,workers) in enumerate(sequence):
        row=run(binary,source,mask,out/(f'{i:02}-{mask}-w{workers}' if args.workers is not None else f'{i:02}-{mask}'), not args.no_properties,args.provenance,args.revit_set_placement,args.overweight_batches,workers)
        if expected is None: expected=row['sha256']
        row['byte_identical']=row['sha256']==expected
        row['historical_byte_identical']=None if history is None else row['sha256']==history
        samples.append(row)
        (out/'summary.json').write_text(json.dumps({'fixture':source.name,'rvt_bytes':source.stat().st_size,
            'rvt_sha256':source_digest,'available_affinity_cpus':len(os.sched_getaffinity(0)),'options':{'properties':not args.no_properties,
                'provenance':args.provenance,'placement':args.revit_set_placement,'overweight_batches':args.overweight_batches},'samples':samples},indent=2)+'\n',encoding='utf8')
        print(f'{source.name}: mask {mask}, workers {workers}: {row["seconds"]:.3f}s, {row["native_walks"]} native walks, exact={row["byte_identical"]}',flush=True)
        if not row['byte_identical'] or row['historical_byte_identical'] is False: raise RuntimeError('Artifact mismatch')
if __name__=='__main__': main()
