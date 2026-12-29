#!/usr/bin/env python3
"""Linux-only ablation of the research build, with identical artifacts required.

Build one binary: cargo build --locked --profile ci --features unstable-research --bin rvt-ifc.
Masks: 0 prior baseline, 1 vectorized gzip markers, 2 slice DEFLATE,
4 dense tags, 8 deferred/guard/worker improvements, 16 indexed native selection
and route caching. Sum bits to test combinations. Default research mask is 15.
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

def run(binary, input_path, mask, out):
    out.mkdir(parents=True, exist_ok=False)
    ifc = out / 'model.ifc'
    diag = out / 'diagnostics.json'
    takeoff = out / 'takeoff.json'
    cmd = [str(binary), str(input_path), '-o', str(ifc), '--mode','geometry','--revit-property-sets',
           '--diagnostics',str(diag),'--takeoff-report',str(takeoff),'--profile-timings','--profile-native-passes']
    env = dict(os.environ, SOURCE_DATE_EPOCH='946684800', RVT_PERF_ABLATION=str(mask))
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
    return {'mask':mask,'seconds':seconds,'cpu_seconds':usage.ru_utime+usage.ru_stime,'peak_rss_kib':usage.ru_maxrss,
            'sha256':{x.name:digest(x) for x in (ifc,diag,takeoff)},'stages_ms':timings,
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
    ap.add_argument('rvt',type=Path)
    args=ap.parse_args()
    if any(not 0<=m<=31 for m in args.masks): ap.error('Masks must be 0..31')
    out=args.out_dir.resolve()
    out.mkdir(parents=True,exist_ok=False)
    source=args.rvt.resolve(); binary=args.binary.resolve()
    samples=[]
    expected=None
    for i,mask in enumerate(args.masks):
        row=run(binary,source,mask,out/f'{i:02}-{mask}')
        if expected is None: expected=row['sha256']
        row['byte_identical']=row['sha256']==expected
        samples.append(row)
        (out/'summary.json').write_text(json.dumps({'fixture':source.name,'rvt_bytes':source.stat().st_size,
            'rvt_sha256':digest(source),'samples':samples},indent=2)+'\n',encoding='utf8')
        print(f'{source.name}: mask {mask}: {row["seconds"]:.3f}s, {row["native_walks"]} native walks, exact={row["byte_identical"]}',flush=True)
        if not row['byte_identical']: raise RuntimeError('Artifact mismatch')
if __name__=='__main__': main()
