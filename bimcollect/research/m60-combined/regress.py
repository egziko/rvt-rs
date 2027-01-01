#!/usr/bin/env python3
"""Actual locked M58 versus narrow slab suppression CLI regression.
Inputs are caller-selected, LICENSED public pinned RVTs only. No private models.
Outputs contain aggregate artifact hashes, no source contents/element identities.
"""
import argparse,hashlib,json,os,pathlib,subprocess
BASE='80df2244065d43fd0df6ec22f929cffca3b8fa32d3e0a420348ba0a439f8e489'
TARGET='6f44f60f3997396f2058571fbabda766c8d71c7603c41710ad91f221a9280c7f'
ROOF='11_RoofByExtrusion'
NAMES=['model.ifc','diagnostics.json','takeoff.json','color.json']
def sha(path):
    h=hashlib.sha256()
    with pathlib.Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()
def hashes(out):return {x:sha(out/x) for x in NAMES}
def env():return {**{k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k!='LD_PRELOAD'},'SOURCE_DATE_EPOCH':'0'}
def run(binary,source,dest,opts):
    dest.mkdir(parents=True,exist_ok=False)
    cmd=[str(binary),str(source),'-o','model.ifc','--mode','geometry','--diagnostics','diagnostics.json','--element-provenance','--export-decisions','--takeoff-report','takeoff.json','--color-report','color.json']+opts
    with (dest/'cli.log').open('wb') as log:
        r=subprocess.run(cmd,cwd=dest,env=env(),stdout=log,stderr=subprocess.STDOUT,timeout=180)
    assert r.returncode==0,(source.name,opts,r.returncode)
    return hashes(dest)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('baseline',type=pathlib.Path);ap.add_argument('candidate',type=pathlib.Path);ap.add_argument('previous',type=pathlib.Path);ap.add_argument('output',type=pathlib.Path);ap.add_argument('fixtures',type=pathlib.Path,nargs='+');ap.add_argument('--extra-manifest',type=pathlib.Path,required=True);a=ap.parse_args()
    base,cand,prior,out,manifest=[v.resolve() for v in (a.baseline,a.candidate,a.previous,a.output,a.extra_manifest)]
    assert sha(base)==BASE
    historic=json.loads(prior.read_text())['cases']
    extras=json.loads(manifest.read_text())
    fixtures=[p.resolve() for p in a.fixtures];assert len(fixtures)==len(set(p.stem for p in fixtures))
    cases={};target=None;roof=None
    assert {f'{p.stem}-{mode}' for p in fixtures for mode in ['off','on']}==set(historic)|set(extras)
    fixtures.sort(key=lambda p:(p.stem!=ROOF and sha(p)!=TARGET,p.stem))
    for f in fixtures:
        digest=sha(f)
        for mode,opt in [('off',[]),('on',['--recover-quantities'])]:
            key=f'{f.stem}-{mode}';joined=out/key
            pin=historic.get(key) or extras[key]
            assert digest==pin['source_sha256'],key
            x,y=run(base,f,joined/'old',opt),run(cand,f,joined/'new',opt)
            if key in historic:assert x==pin['new_artifact_sha256'],key
            # Revit 2024 target's M55 published prior is equivalent to M58's
            # non-roof runtime for this case; confirm historical hashes.
            if key in extras and 'artifact_sha256' in pin:assert x==pin['artifact_sha256'],key
            if digest==TARGET and mode=='on':
                assert x!=y and x['color.json']==y['color.json']
                post=json.loads((joined/'new'/'takeoff.json').read_text())
                assert {p['field'] for p in post['suppressed_quantities']}=={'GrossArea','GrossVolume','NetVolume'} and len(post['suppressed_quantities'])==3
                target=f
            elif f.stem==ROOF and mode=='on':
                assert x!=y and x['color.json']==y['color.json']
                pre=json.loads((joined/'old'/'takeoff.json').read_text())
                post=json.loads((joined/'new'/'takeoff.json').read_text())
                added=[q for q in post['recovered_quantities'] if q not in pre['recovered_quantities']]
                assert len(added)==1 and added[0]['field']=='NetArea' and added[0]['ifc_class']=='IFCROOF'
                assert 'suppressed_quantities' not in post
                roof=f
            else:assert x==y,key
            cases[key]={'source_sha256':digest,'exact_artifacts':x==y,'old_artifact_sha256':x,'new_artifact_sha256':y}
            print(key,'exact' if x==y else 'intended suppressed fields',flush=True)
            (out/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
            # Keep only target artifacts for independent diagnosis; compare hashes
            # on every other successful actual CLI pair, then clean outputs.
            if digest!=TARGET and f.stem!=ROOF:
                for mode in ('old','new'):
                    for name in NAMES:(joined/mode/name).unlink()
    assert target and roof
    repeated=run(cand,target,out/'repeat',['--recover-quantities'])
    assert repeated==cases[f'{target.stem}-on']['new_artifact_sha256']
    roof_repeat=run(cand,roof,out/'roof-repeat',['--recover-quantities'])
    assert roof_repeat==cases[f'{roof.stem}-on']['new_artifact_sha256']
    phase_hashes=[]
    for name,bin in [('old',base),('new',cand)]:
        d=out/('earlier-phase-'+name);d.mkdir()
        cmd=[str(bin),str(roof),'-o','model.ifc','--mode','geometry','--diagnostics','diagnostics.json','--element-provenance','--export-decisions','--takeoff-report','takeoff.json','--color-report','color.json','--recover-quantities','--phase','Existing']
        with (d/'cli.log').open('wb') as log:r=subprocess.run(cmd,cwd=d,env=env(),stdout=log,stderr=subprocess.STDOUT,timeout=180)
        assert r.returncode==1 and not any((d/n).exists() for n in NAMES if n!='diagnostics.json')
        assert json.loads((d/'diagnostics.json').read_text())['exported']['building_elements']==0
        phase_hashes.append(sha(d/'diagnostics.json'))
    assert phase_hashes[0]==phase_hashes[1]
    invalid=0
    for label,opts in [('recovery-no-report',['--recover-quantities']),('recovery-no-base',['--recover-quantities','--no-base-quantities','--takeoff-report','takeoff.json'])]:
        for name,bin in [('old',base),('new',cand)]:
            d=out/label/name;d.mkdir(parents=True)
            r=subprocess.run([str(bin),str(roof),'-o','model.ifc',*opts],cwd=d,env=env(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
            assert r.returncode!=0 and not any((d/n).exists() for n in NAMES)
        invalid+=1
    result={'baseline_sha256':sha(base),'candidate_sha256':sha(cand),'actual_pairs':len(cases),'actual_successful_cli_invocations':len(cases)*2+2,
      'exact_unaffected_pairs':sum(x['exact_artifacts'] for x in cases.values()),'exact_unaffected_artifact_comparisons':4*sum(x['exact_artifacts'] for x in cases.values()),'exact_target_repeat_artifacts':8,'earlier_phase_both_refused_exact_diagnostics':1,'invalid_option_pairs_refused_without_output':invalid,'cases':cases}
    (out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
if __name__=='__main__':main()
