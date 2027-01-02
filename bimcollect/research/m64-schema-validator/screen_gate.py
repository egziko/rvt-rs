if not __debug__:raise SystemExit("Do not run verification with Python optimization")
from pathlib import Path
import hashlib, importlib.util, json, os, sys, statistics
ROOT=Path(__file__).resolve().parent.parent
ME=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('runner',ROOT/'m62-gate/run_direct.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
PIN='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59'
GATE=ROOT/'m62-quantity/source/bimcollect/production/acceptance_gate.py'
PY=ROOT/'m63-worker-validation/venv/bin/python'
POL=ROOT/'m63-worker/policy.shadow.json'
PINNED_ARTS={'ifc':'model.ifc','diagnostics':'diagnostics.json','takeoff':'takeoff.json','colors':'colors.json'}
source=ROOT/'m62-gate/hvac'
work=ME/'hvac';work.mkdir(exist_ok=True)
for f in [*PINNED_ARTS.values(),'input.rvt']:
    if not (work/f).exists():os.link(source/f,work/f)
assert r.sha(ROOT/'m62-quantity/target-normal/ci/rvt-ifc')==PIN
assert r.sha(work/'input.rvt')==r.SRC_SHA
assert r.sha(POL)=='71ecba6df1d72944e5739a1af6602ed7d50c9dc5e58c51017dd0704986f4f926'
assert r.sha(GATE)==r.GATE
assert r.sha(GATE.parent.parent/'rvt_ifc_quality.py')=='a36a14beff0790c1350ceabd5603763268dd92332b5941742ff68f988bd2bc5a'
assert json.loads(POL.read_text())['qualified_sources']=={}
m63=json.loads((ROOT/'m62-perf/fast-alloc/screen/results.json').read_text())['models']['Nordic_HVAC_2024']['pairs'][0]['A']['artifacts']
assert all(r.sha(work/name)==m63[name]['sha256'] for name in PINNED_ARTS.values())
pins={k:m63[f]['sha256'] for k,f in PINNED_ARTS.items()}
results=[]
expected=None
orders=sys.argv[1:] or ['AB','BA']
for i,order in enumerate(orders):
    for lane in order:
        label=f'run-{i}-{lane}';report=work/f'{label}.json'
        row=r.run([PY,'-I',ME/'gate_entry.py',lane,GATE,*[s for n,f in PINNED_ARTS.items() for s in ('--'+n,f)],'--input','input.rvt','--policy',POL,'--report',report,'--converter-sha256',PIN],work,label,220)
        if report.exists():
            obj=json.loads(report.read_text())
            row.update({'report_sha256':r.sha(report),'admitted':obj['admitted'],'reasons':obj['reasons'],'bindings_verified':obj.get('bindings',{}).get('artifact_sha256')==pins})
        assert row['exit']==2 and row['admitted'] is False and row['bindings_verified'] is True,row
        if expected is None:expected=report.read_bytes()
        assert report.read_bytes()==expected
        assert all(r.sha(work/name)==m63[name]['sha256'] for name in PINNED_ARTS.values())
        row.update({'lane':lane,'pair':i,'order':order})
        results.append(row)
        print(json.dumps(row),flush=True)
        (work/'results.json').write_text(json.dumps(results,indent=2)+'\n')
print({k:100*(statistics.median([x[k] for x in results if x['lane']=='B'])/statistics.median([x[k] for x in results if x['lane']=='A'])-1) for k in ['wall_s','cpu_s','peak_rss_kib']})
