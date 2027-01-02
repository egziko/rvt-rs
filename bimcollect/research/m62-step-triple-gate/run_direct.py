#!/usr/bin/env python3
"""Run isolated actual M61 converter/gate on a pinned public model; no admission."""
import argparse, hashlib, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
PIN='5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0'
GATE='eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604'
POL='855a1e777b495e80b18dbc7eeda07896292db849529d975a3d5910901f8dd30c'
SRC=ROOT/'m59-perf/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt'
SRC_SHA='7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba'
BIN=ROOT/'m61-worker/context/bin/rvt-ifc'
BASE=ROOT/'m61-worker/context/bimcollect/production/acceptance_gate.py'
POLICY=ROOT/'m61-worker/policy.shadow.json'
PY=ROOT/'m61-worker-validation/venv/bin/python'
ARTS={'ifc':'model.ifc','diagnostics':'diagnostics.json','takeoff':'takeoff.json','colors':'colors.json'}
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def run(cmd, work, label, timeout):
    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC','HOME':str(work),'TMPDIR':str(work),'SOURCE_DATE_EPOCH':'946684800'}
    t=time.monotonic()
    with (work/f'{label}.log').open('xb') as log:
        proc=subprocess.Popen([str(s) for s in cmd],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        expired=False
        def alarm(*_):raise TimeoutError('bounded child run')
        h=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,timeout)
        try:
            _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
        except TimeoutError:
            expired=True
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,h)
    return {'exit':124 if expired else proc.returncode,'wall_s':time.monotonic()-t,'cpu_s':usage.ru_utime+usage.ru_stime,'peak_rss_kib':usage.ru_maxrss}

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','base','profile','candidate','candidate-profile']);p.add_argument('--out',type=Path,required=True);p.add_argument('--label');a=p.parse_args()
    work=a.out.resolve()
    for path,h in [(SRC,SRC_SHA),(BIN,PIN),(BASE,GATE),(POLICY,POL)]:assert sha(path)==h
    assert json.loads(POLICY.read_text())['qualified_sources']=={}
    if a.stage=='prepare':
        assert shutil.disk_usage(ROOT).free>2*1024**3
        work.mkdir(parents=True,exist_ok=False);shutil.copyfile(SRC,work/'input.rvt');shutil.copyfile(POLICY,work/'policy.json')
        result=run([BIN,'input.rvt','-o','model.ifc','--mode','geometry','--revit-property-sets','--diagnostics','diagnostics.json','--takeoff-report','takeoff.json','--recover-quantities','--color-report','colors.json','--element-provenance','--export-decisions'],work,'converter',600)
        assert result['exit']==0
        result['artifacts']={n:{'size':(work/f).stat().st_size,'sha256':sha(work/f)} for n,f in ARTS.items()}
        (work/'converter-summary.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result));return
    assert sha(work/'input.rvt')==SRC_SHA and sha(work/'policy.json')==POL
    pins=json.loads((work/'converter-summary.json').read_text())['artifacts'];assert all(sha(work/f)==pins[n]['sha256'] for n,f in ARTS.items())
    entry=ROOT/'m62-gate/candidate/bimcollect/production/acceptance_gate.py' if a.stage.startswith('candidate') else BASE
    assert sha(entry)==GATE
    argv=[PY,'-I'];argv+= [ROOT/'m62-gate/profile_gate.py',entry] if a.stage.endswith('profile') else [entry]
    label=a.label or a.stage
    assert label.replace('-','').isalnum()
    report=label+'.json'
    argv += [s for n,f in ARTS.items() for s in ('--'+n,f)] + ['--input','input.rvt','--policy','policy.json','--report',report,'--converter-sha256',PIN]
    result=run(argv,work,label,180)
    if (work/report).exists():
        obj=json.loads((work/report).read_text());assert obj['admitted'] is False
        result['report_sha256']=sha(work/report);result['status']=obj['status'];result['reason_count']=len(obj['reasons']);result['reasons']=obj['reasons'];result['bindings_verified']=obj.get('bindings',{}).get('artifact_sha256')=={n:v['sha256'] for n,v in pins.items()}
    assert all(sha(work/f)==pins[n]['sha256'] for n,f in ARTS.items())
    (work/f'{label}-summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
