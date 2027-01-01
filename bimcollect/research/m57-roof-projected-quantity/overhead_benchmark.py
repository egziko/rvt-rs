#!/usr/bin/env python3
"""Quiet-host paired opt-in cost measurement; exact expected hashes per build.
This deliberately permits only the already-proved target quantity delta.
"""
import argparse,hashlib,json,os,pathlib,signal,statistics,subprocess,time
from regress_roof import NAMES,sha,hashes,environment

def convert(binary,source,dest,mode):
    dest.mkdir(parents=True,mode=0o700,exist_ok=False)
    cmd=[str(binary),str(source),'-o','model.ifc','--mode','geometry','--diagnostics','diagnostics.json','--element-provenance','--export-decisions','--takeoff-report','takeoff.json','--color-report','color.json','--profile-timings']+(['--recover-quantities'] if mode=='on' else [])
    def timeout(*_): raise TimeoutError('conversion exceeded 120s')
    with (dest/'cli.log').open('xb') as log:
        start=time.monotonic_ns();child=subprocess.Popen(cmd,cwd=dest,env=environment(),stdout=log,stderr=subprocess.STDOUT,start_new_session=True);old=signal.signal(signal.SIGALRM,timeout);signal.setitimer(signal.ITIMER_REAL,120)
        try:
            _,status,usage=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(status)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
            if child.returncode is None:
                try:os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                _,status,_=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(status)
        wall=(time.monotonic_ns()-start)/1e9
    assert child.returncode==0
    profiles=[json.loads(l.split(': ',1)[1]) for l in (dest/'cli.log').read_text().splitlines() if l.startswith('rvt-ifc-profile: ')];assert len(profiles)==1
    return {'wall_s':wall,'cpu_s':usage.ru_utime+usage.ru_stime,'rss_kib':usage.ru_maxrss,'stage_ms':profiles[0],'artifact_sha256':hashes(dest)}
def stats(pairs,fn):
    a=[fn(x['A']) for x in pairs];b=[fn(x['B']) for x in pairs];changes=[100*(y/x-1) for x,y in zip(a,b)];return {'A_median':statistics.median(a),'B_median':statistics.median(b),'paired_median_percent':statistics.median(changes),'paired_changes_percent':changes,'A_range':[min(a),max(a)],'B_range':[min(b),max(b)]}
def main():
    p=argparse.ArgumentParser();p.add_argument('baseline',type=pathlib.Path);p.add_argument('candidate',type=pathlib.Path);p.add_argument('results',type=pathlib.Path);p.add_argument('out',type=pathlib.Path);p.add_argument('cases',nargs='+',help='source=on|off');p.add_argument('--confirm-quiet',action='store_true');p.add_argument('--pairs',type=int,choices=(4,6,8,10),default=6);p.add_argument('--candidate-first',action='store_true');a=p.parse_args()
    if not a.confirm_quiet:print('No execution without quiet-host confirmation');return
    pins=json.loads(a.results.read_text());bins={'A':a.baseline.resolve(),'B':a.candidate.resolve()};assert [sha(bins[k]) for k in ('A','B')]==[pins['baseline_sha256'],pins['candidate_sha256']]
    out=a.out.resolve();out.mkdir();summary={'scope':'quiet paired actual CLI; overhead only; no general performance claim','measured_pairs_per_case':a.pairs,'normal_binary_sha256':{'A':pins['baseline_sha256'],'B':pins['candidate_sha256']},'cases':{}}
    for c in a.cases:
        path,mode=c.rsplit('=',1);s=pathlib.Path(path).resolve();key=f'{s.stem}-{mode}';assert mode in ('on','off') and sha(s)==pins['cases'][key]['source_sha256'];expected=pins['cases'][key]
        pairs=[];warmup=None;orders=['BA' if a.candidate_first else 'AB']+['BA' if (i+int(a.candidate_first))%2 else 'AB' for i in range(a.pairs)]
        for i,order in enumerate(orders):
            pair={}
            for label in order:
                r=convert(bins[label],s,out/key/f'{i:02}-{label}',mode)
                assert r['artifact_sha256']==expected[('old' if label=='A' else 'new')+'_artifact_sha256'],(key,label)
                pair[label]=r
            if i:pairs.append(pair)
            else:warmup=pair
        summary['cases'][key]={'source_sha256':expected['source_sha256'],'warmup':warmup,'pairs':pairs,'metrics':{name:stats(pairs,fn) for name,fn in [('wall_s',lambda x:x['wall_s']),('cpu_s',lambda x:x['cpu_s']),('rss_kib',lambda x:x['rss_kib']),('build_takeoff_report_ms',lambda x:x['stage_ms']['build_takeoff_report'])]}}
        print(key,{k:v['paired_median_percent'] for k,v in summary['cases'][key]['metrics'].items()},flush=True)
        (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
if __name__=='__main__':main()
