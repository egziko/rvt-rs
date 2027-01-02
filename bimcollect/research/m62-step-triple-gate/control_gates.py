#!/usr/bin/env python3
"""Replay exact previously verified public M61 worker gate controls."""
import json, os, sys
from pathlib import Path
from run_direct import ROOT,PIN,GATE,POLICY,POL,ARTS,PY,BASE,sha,run
CAND=ROOT/'m62-gate/candidate/bimcollect/production/acceptance_gate.py'
NAMES=('walljoins','rooms','roof','slab')

def main():
    assert sha(CAND)==sha(BASE)==GATE and sha(POLICY)==POL
    out=ROOT/'m62-gate/controls';out.mkdir(exist_ok=False)
    result={}
    for name in NAMES:
        src=ROOT/f'm61-worker-validation/direct-{name}';work=out/name;work.mkdir()
        expected=json.loads((src/'gate.json').read_text());bindings=expected['bindings']
        assert bindings['converter_sha256']==PIN and bindings['policy_sha256']==POL
        assert sha(src/'input.rvt')==bindings['input_sha256']
        for n,f in ARTS.items():assert sha(src/f)==bindings['artifact_sha256'][n]
        for f in ['input.rvt',*ARTS.values()]:os.link(src/f,work/f)
        os.link(POLICY,work/'policy.json');rows=[]
        for order in ('AB','BA'):
            row={'order':order}
            for lane in order:
                entry=BASE if lane=='A' else CAND;label='run'+str(len(rows))+'-'+lane; report=work/(label+'.json')
                argv=[PY,'-I',entry]+[s for n,f in ARTS.items() for s in ('--'+n,f)]+['--input','input.rvt','--policy','policy.json','--report',report.name,'--converter-sha256',PIN]
                row[lane]=run(argv,work,label,180)
                assert row[lane]['exit']==2 and report.read_bytes()==(src/'gate.json').read_bytes()
                row[lane]['report_sha256']=sha(report)
            rows.append(row)
        assert all(sha(src/f)==bindings['artifact_sha256'][n] for n,f in ARTS.items())
        result[name]={'positive/expected':str(expected['quantity_coverage']['positive'])+'/'+str(expected['quantity_coverage']['expected']),'same_reports':4,'pairs':rows}
        print(name,json.dumps(result[name]),flush=True)
        (out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
