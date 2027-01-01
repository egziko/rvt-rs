#!/usr/bin/env python3
"""Actual fixed host command, direct gate and non-publishing shadow wrapper.
Uses only a pinned public source, empty qualification policy.
"""
import argparse,hashlib,json,os,pathlib,shutil,subprocess,sys
P=pathlib.Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(args,cwd,log,expected,env=None):
    with log.open('xb') as f:r=subprocess.run([str(x) for x in args],cwd=cwd,stdout=f,stderr=subprocess.STDOUT,env=env,timeout=120)
    assert r.returncode==expected,(r.returncode,expected,log)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('repo','baseline','candidate','model','out'):p.add_argument(x,type=P)
    a=p.parse_args();repo,old,new,src,out=(x.resolve() for x in (a.repo,a.baseline,a.candidate,a.model,a.out));out.mkdir()
    assert sha(old)=='80df2244065d43fd0df6ec22f929cffca3b8fa32d3e0a420348ba0a439f8e489'
    pin=sha(src);assert pin=='2b803582b82940ca51afc2f2a0321451a2b058c520bcfa4d9b3cb12cf927b334'
    base=repo/'bimcollect/production';gate=base/'acceptance_gate.py';wrapper=base/'host_convert.py';gate_pin=sha(gate)
    env={**{k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k!='LD_PRELOAD'},'SOURCE_DATE_EPOCH':'946684800'}
    record={}
    for label,bin in [('old',old),('new',new)]:
        d=out/label;d.mkdir();shutil.copyfile(src,d/'input.rvt')
        call([bin,'input.rvt','-o','model.ifc','--mode','geometry','--revit-property-sets','--diagnostics','diagnostics.json','--takeoff-report','takeoff.json','--recover-quantities','--color-report','colors.json','--element-provenance','--export-decisions'],d,d/'direct.log',0,env)
        policy=json.loads((base/'policy.shadow.example.json').read_text());assert policy['qualified_sources']=={}
        policy['converter_sha256']=sha(bin);policyfile=out/f'{label}-policy.json';policyfile.write_text(json.dumps(policy,sort_keys=True,indent=2)+'\n')
        call([sys.executable,gate,'--input',d/'input.rvt','--ifc',d/'model.ifc','--diagnostics',d/'diagnostics.json','--takeoff',d/'takeoff.json','--colors',d/'colors.json','--policy',policyfile,'--converter-sha256',sha(bin),'--report',d/'gate.json'],d,d/'gate.log',2)
        g=json.loads((d/'gate.json').read_text());assert not g['admitted'] and g['status']=='fallback' and 'source_not_qualified' in g['reasons'] and g['audit']['status']=='pass' and g['bindings']['input_sha256']==pin and g['bindings']['converter_sha256']==sha(bin)
        assert sha(d/'input.rvt')==pin and g['bindings']['policy_sha256']==sha(policyfile)
        for k,v in {'ifc':'model.ifc','diagnostics':'diagnostics.json','takeoff':'takeoff.json','colors':'colors.json'}.items():assert g['bindings']['artifact_sha256'][k]==sha(d/v)
        record[label]={'gate_reasons':g['reasons'],'audit':g['audit'],'quantity_coverage':g.get('quantity_coverage',g.get('qto_coverage')), 'artifact_hashes_exact_gate_binding':True}
        if label=='new':
            job=out/'shadow';job.mkdir();shutil.copyfile(src,job/'input.rvt')
            call([sys.executable,wrapper,'--input',job/'input.rvt','--output',job/'model.ifc','--converter',bin,'--converter-sha256',sha(bin),'--gate',gate,'--gate-sha256',gate_pin,'--policy',policyfile,'--policy-sha256',sha(policyfile)],job,out/'shadow.log',2)
            assert [x.name for x in job.iterdir()]==['input.rvt'] and sha(job/'input.rvt')==pin
            events=[json.loads(l) for l in (out/'shadow.log').read_text().splitlines()]
            assert [x['exit_code'] for x in events if x['event']=='converter_finished']==[0]
            assert [x['exit_code'] for x in events if x['event']=='gate_finished']==[2]
            assert [x['code'] for x in events if x['event']=='not_admitted']==[2]
            record['shadow']={'converter_exit':0,'gate_exit':2,'wrapper_exit':2,'unchanged_source_no_output_or_stage':True}
    print(json.dumps(record,indent=2));(out/'summary.json').write_text(json.dumps(record,indent=2)+'\n')
if __name__=='__main__':main()
