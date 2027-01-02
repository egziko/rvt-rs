#!/usr/bin/env python3
"""Actual small wrapper tests with candidate quality module and empty policy."""
import json
from pathlib import Path
from run_direct import ROOT,PIN,GATE,POL,POLICY,PY,BIN,sha,run
CAND=ROOT/'m62-gate/candidate/bimcollect/production/acceptance_gate.py'
HOST=ROOT/'m60-perf/source/bimcollect/production/host_convert.py'

def main():
    assert sha(CAND)==GATE and sha(POLICY)==POL and sha(BIN)==PIN
    out=ROOT/'m62-gate/shadows';out.mkdir(exist_ok=False);result={}
    for name in ('roof','slab'):
        src=ROOT/f'm61-worker-validation/direct-{name}/input.rvt';before=sha(src);work=out/name;work.mkdir()
        argv=[PY,'-I',HOST,'--input',src,'--output',work/'output.ifc','--converter',BIN,'--converter-sha256',PIN,'--gate',CAND,'--gate-sha256',GATE,'--policy',POLICY,'--policy-sha256',POL]
        r=run(argv,work,'wrapper',180);assert r['exit']==2 and sha(src)==before
        assert not (work/'output.ifc').exists() and not list(work.glob('.rvt-rs-*'))
        events=[json.loads(line) for line in (work/'wrapper.log').read_text().splitlines()]
        old=[json.loads(line) for line in (ROOT/f'm61-worker-validation/wrapper-{name}.jsonl').read_text().splitlines()]
        def scrub(e):return {k:v for k,v in e.items() if k!='duration_ms'}
        assert [scrub(e) for e in events]==[scrub(e) for e in old]
        result[name]={'exit':r['exit'],'same_events_except_timing':True,'source_hash_unchanged':True,'no_output_or_stage':True,'events':events}
    (out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
