"""Quiet A/B and B/A actual converter benchmark on pinned public RVTs, preserving all 4 artifact hashes."""
import argparse, hashlib, json, os, resource, signal, statistics, subprocess, time
from pathlib import Path
P=Path(__file__).resolve().parent
A=B=None
PINS={
 'Nordic_HVAC_2024':'7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba',
 'Nordic_Office_2024':'12477111d81ffca78d87a22a64d5e1f69ff1f8d027148c749e7c2d570087ecad',
 'Nordic_Housing_2024':'23675d6cb61dc917798ad346841fe897f7c66a8154c0397625aef86e8d48fe05',
 'Modern_Office_2027':'c1266621e6044daf1d1d6ff49b395c398287f26fca4374350db13bf74eaa3b4a',
}
A_SHA='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59'
B_SHA=None
FILES=['model.ifc','diagnostics.json','takeoff.json','colors.json']
FLAGS=['--mode','geometry','--revit-property-sets','--diagnostics',FILES[1],'--element-provenance','--export-decisions','--takeoff-report',FILES[2],'--color-report',FILES[3],'--recover-quantities','--profile-timings']
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def parse(log,prefix):
    lines=[json.loads(x[len(prefix):]) for x in log.splitlines() if x.startswith(prefix)]
    assert len(lines)==1,(prefix,len(lines))
    return lines[0]
def run(binary,model,out):
    out.mkdir(parents=True,exist_ok=False)
    env={k:v for k,v in os.environ.items() if not k.startswith(('RVT_','MIMALLOC_')) and k not in ('LD_PRELOAD','LD_LIBRARY_PATH','SOURCE_DATE_EPOCH')}
    env['SOURCE_DATE_EPOCH']='946684800'
    with (out/'cli.log').open('wb') as log:
        t=time.monotonic_ns()
        proc=subprocess.Popen([str(binary),str(model),'-o',FILES[0],*FLAGS],cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        def alarm(*args):raise TimeoutError('120s conversion budget')
        h=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,120)
        try:
            _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,h)
            if proc.returncode is None:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                _,status,_=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
        wall=(time.monotonic_ns()-t)/1e9
    assert proc.returncode==0,(binary.name,proc.returncode)
    log=(out/'cli.log').read_text()
    result={'wall_s':wall,'cpu_s':usage.ru_utime+usage.ru_stime,'rss_kib':usage.ru_maxrss,
            'stages_ms':parse(log,'rvt-ifc-profile: '),'artifacts':{f:{'bytes':(out/f).stat().st_size,'sha256':sha(out/f)} for f in FILES}}
    # No retained generated models or sidecars.
    for f in FILES:(out/f).unlink()
    return result
def main():
    global A,B,B_SHA
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--candidate-sha256',required=True)
    p.add_argument('--model',action='append',required=True,help='Pinned model name=/path/to/file.rvt')
    p.add_argument('--orders',nargs='+',default=['AB','BA','AB','BA'])
    p.add_argument('--warmup',action='store_true')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    A=args.baseline.resolve(); B=args.candidate.resolve(); B_SHA=args.candidate_sha256
    assert sha(A)==A_SHA and sha(B)==B_SHA
    binaries={'A':A,'B':B}
    models={}
    for pair in args.model:
        name,path=pair.split('=',1)
        assert name in PINS and name not in models
        models[name]=(Path(path).resolve(),PINS[name])
    result={'scope':'Actual exact wall candidate normal GNU default allocator vs existing fast-alloc feature, exact four artifacts','baseline_sha':A_SHA,'candidate_sha':B_SHA,'flags':FLAGS,'source_date_epoch':946684800,'models':{}}
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    for name,(model,digest) in models.items():
        assert sha(model)==digest
        case={'source_sha':digest,'source_bytes':model.stat().st_size,'pairs':[]};result['models'][name]=case
        expected=None
        orders=([("AB",True)] if args.warmup else [])+[(order,False) for order in args.orders]
        for i,(order,warmup) in enumerate(orders):
            assert order in ('AB','BA')
            pair={'order':order,'warmup':warmup}
            for lane in order:
                r=run(binaries[lane],model,out/name/f'{i}-{lane}')
                pair[lane]=r
                if expected is None:expected=r['artifacts']
                assert r['artifacts']==expected,(name,i,lane,'artifacts mismatch')
                print(name,i,lane,'wall',round(r['wall_s'],3),'cpu',round(r['cpu_s'],3),'rss',r['rss_kib'],flush=True)
            case['pairs'].append(pair)
            (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
        rows=[p for p in case['pairs'] if not p['warmup']]
        case['median_pct_delta']={m:100*(statistics.median([p['B'][m] for p in rows])/statistics.median([p['A'][m] for p in rows])-1) for m in ('wall_s','cpu_s','rss_kib')}
        (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
        print(name,case['median_pct_delta'],flush=True)
if __name__=='__main__':main()
