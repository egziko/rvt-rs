#!/usr/bin/env python3
"""Paired actual M55/M57 regression on explicitly provided licensed fixtures.
Uses pinned prior public aggregate digest for every old hash; emits no raw IDs.
"""
import argparse,hashlib,json,os,pathlib,subprocess
BASE='ebbcdd8b68f2e88d247514c56597c5a376d88a452da679e13da5fad474d4d1cb'
PREVIOUS='d3e27eaec9e0f365208bdeb62e28e9d156f950ee2475c6c458c24425995df556'
NAMES=['model.ifc','diagnostics.json','takeoff.json','color.json']
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def hashes(out):return {x:sha(out/x) for x in NAMES}
def environment():return {**{k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k!='LD_PRELOAD'},'SOURCE_DATE_EPOCH':'0'}
def run(binary,source,dest,opts):
    dest.mkdir(parents=True,exist_ok=False)
    args=[str(binary),str(source),'-o','model.ifc','--mode','geometry','--diagnostics','diagnostics.json','--element-provenance','--export-decisions','--takeoff-report','takeoff.json','--color-report','color.json']+opts
    with (dest/'cli.log').open('wb') as log:r=subprocess.run(args,cwd=dest,env=environment(),stdout=log,stderr=subprocess.STDOUT,timeout=120)
    assert r.returncode==0,(source.name,opts,r.returncode)
    return hashes(dest)
def main():
    a=argparse.ArgumentParser();a.add_argument('baseline',type=pathlib.Path);a.add_argument('candidate',type=pathlib.Path);a.add_argument('previous',type=pathlib.Path);a.add_argument('out',type=pathlib.Path);a.add_argument('fixtures',type=pathlib.Path,nargs='+');a.add_argument('--earlier-phase',default='Existing');args=a.parse_args()
    old,new,prior,out=[x.resolve() for x in (args.baseline,args.candidate,args.previous,args.out)];assert sha(old)==BASE and sha(prior)==PREVIOUS
    cases=json.loads(prior.read_text())['cases'];fixtures=[x.resolve() for x in args.fixtures];assert len(fixtures)==len(set(x.stem for x in fixtures))==24
    assert {f'{x.stem}-{mode}' for x in fixtures for mode in ('off','on')}==set(cases)
    data={};roof=None
    # Run intended delta first to detect refusal before the broader parity run.
    fixtures.sort(key=lambda p:(p.stem!='11_RoofByExtrusion',p.stem))
    for source in fixtures:
        for mode,opt in [('off',[]),('on',['--recover-quantities'])]:
            key=f'{source.stem}-{mode}';p=out/key;assert sha(source)==cases[key]['source_sha256']
            a,b=run(old,source,p/'old',opt),run(new,source,p/'new',opt);assert a==cases[key]['new_artifact_sha256'],f'prior baseline changed: {key}'
            exact=a==b
            if key=='11_RoofByExtrusion-on':assert not exact and a['color.json']==b['color.json'];roof=source
            else:assert exact,key
            data[key]={'source_sha256':sha(source),'exact_artifacts':exact,'old_artifact_sha256':a,'new_artifact_sha256':b}
            print(key,'exact' if exact else 'intentional candidate delta',flush=True)
            (out/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    assert roof is not None
    repeat=run(new,roof,out/'roof-repeat',['--recover-quantities']);assert repeat==data['11_RoofByExtrusion-on']['new_artifact_sha256']
    earlier=['--recover-quantities','--phase',args.earlier_phase]
    def phase_refusal(binary,dest):
        dest.mkdir(parents=True,exist_ok=False)
        cmd=[str(binary),str(roof),'-o','model.ifc','--mode','geometry','--diagnostics','diagnostics.json','--element-provenance','--export-decisions','--takeoff-report','takeoff.json','--color-report','color.json']+earlier
        with (dest/'cli.log').open('wb') as log:ret=subprocess.run(cmd,cwd=dest,env=environment(),stdout=log,stderr=subprocess.STDOUT,timeout=120)
        assert ret.returncode==1 and not any((dest/x).exists() for x in NAMES if x!='diagnostics.json')
        diag=json.loads((dest/'diagnostics.json').read_text());assert diag['exported']['building_elements']==0 and 'no validated typed IFC elements were exported' in (dest/'cli.log').read_text()
        return sha(dest/'diagnostics.json')
    a,b=phase_refusal(old,out/'earlier-phase-old'),phase_refusal(new,out/'earlier-phase-new');assert a==b
    invalid=0
    for label,opts in [('recovery-no-report',['--recover-quantities']),('recovery-no-base',['--recover-quantities','--no-base-quantities','--takeoff-report','takeoff.json'])]:
        for kind,bin in [('old',old),('new',new)]:
            d=out/label/kind;d.mkdir(parents=True,exist_ok=False)
            result=subprocess.run([str(bin),str(roof),'-o','model.ifc',*opts],cwd=d,env=environment(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120);assert result.returncode!=0 and not any((d/n).exists() for n in NAMES)
        invalid+=1
    result={'baseline_sha256':sha(old),'candidate_sha256':sha(new),'actual_pairs':len(data),'actual_successful_cli_invocations':2*len(data)+1,'exact_unaffected_pairs':sum(x['exact_artifacts'] for x in data.values()),'exact_unaffected_artifact_comparisons':4*sum(x['exact_artifacts'] for x in data.values()),'exact_repeat_artifacts':4,'earlier_phase_empty_geometry_both_refused_exact_diagnostics':1,'invalid_option_pairs_refused_without_output':invalid,'cases':data};(out/'public-results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
if __name__=='__main__':main()
