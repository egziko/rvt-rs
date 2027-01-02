"""Repeat the actual pinned HVAC gate screen using a locally generated candidate."""
if not __debug__:raise SystemExit("Do not run verification with Python optimization")
from pathlib import Path
import argparse, hashlib, json, os, signal, statistics, subprocess, sys, time

ME=Path(__file__).resolve().parent
PINS={
'input.rvt':'7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba',
'model.ifc':'8e16327d6867f923f0495a654495b5d6be8aa69762d620d0d0f31a446daa208d',
'diagnostics.json':'a7615df6fdeed41915682859398192c8fde136d1c29c33cea2b2b40feb392a41',
'takeoff.json':'fbd39424139d591fe8bb307eed4e1934112c3446458bfbd3777a2130016f70a3',
'colors.json':'a5eb1d206b5e642996aba3595c6c18909e6358b9453794f83f4fcc30307cc5e9',
}
PIN='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59'
POL='71ecba6df1d72944e5739a1af6602ed7d50c9dc5e58c51017dd0704986f4f926'
GATE='eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604'
QUALITY='a36a14beff0790c1350ceabd5603763268dd92332b5941742ff68f988bd2bc5a'
ARTS={'ifc':'model.ifc','diagnostics':'diagnostics.json','takeoff':'takeoff.json','colors':'colors.json'}

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(cmd, work, label, timeout=220):
    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC',
         'HOME':str(work),'TMPDIR':str(work),'SOURCE_DATE_EPOCH':'946684800'}
    begin=time.monotonic()
    with (work/f'{label}.log').open('xb') as log:
        proc=subprocess.Popen([str(x) for x in cmd],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        def alarm(*_):raise TimeoutError('research benchmark budget')
        old=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,timeout)
        try:
            _,status,usage=os.wait4(proc.pid,0)
            proc.returncode=os.waitstatus_to_exitcode(status)
        except TimeoutError:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            _,status,usage=os.wait4(proc.pid,0)
            proc.returncode=os.waitstatus_to_exitcode(status)
            raise
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
    return {'exit':proc.returncode,'wall_s':time.monotonic()-begin,'cpu_s':usage.ru_utime+usage.ru_stime,'peak_rss_kib':usage.ru_maxrss}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--artifacts',required=True,type=Path,help='directory containing exact normal M63 source and four outputs')
    p.add_argument('--converter',required=True,type=Path)
    p.add_argument('--gate',required=True,type=Path)
    p.add_argument('--policy',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    art=a.artifacts.resolve(); work=a.out.resolve(); gate=a.gate.resolve();policy=a.policy.resolve()
    assert sha(a.converter)==PIN and sha(gate)==GATE and sha(policy)==POL
    assert sha(gate.parent.parent/'rvt_ifc_quality.py')==QUALITY
    assert json.loads(policy.read_text())['qualified_sources']=={}
    assert all(sha(art/f)==h for f,h in PINS.items())
    work.mkdir(parents=True,exist_ok=False)
    expected=None; rows=[]
    for i,order in enumerate(['AB','BA']):
        for lane in order:
            label=f'run-{i}-{lane}';report=work/f'{label}.json'
            row=run([sys.executable,'-I',ME/'gate_entry.py',lane,gate,*[s for n,f in ARTS.items() for s in ('--'+n,art/f)],'--input',art/'input.rvt','--policy',policy,'--report',report,'--converter-sha256',PIN],work,label)
            obj=json.loads(report.read_text())
            assert row['exit']==2 and obj['admitted'] is False
            assert obj['bindings']['artifact_sha256']=={n:PINS[f] for n,f in ARTS.items()}
            assert all(sha(art/f)==h for f,h in PINS.items())
            if expected is None:expected=report.read_bytes()
            assert report.read_bytes()==expected
            row.update({'lane':lane,'pair':i,'order':order,'report_sha256':sha(report),'reasons':obj['reasons']})
            rows.append(row);print(json.dumps(row),flush=True)
            (work/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
    print({k:100*(statistics.median([x[k] for x in rows if x['lane']=='B'])/statistics.median([x[k] for x in rows if x['lane']=='A'])-1) for k in ['wall_s','cpu_s','peak_rss_kib']})
if __name__=='__main__':main()
