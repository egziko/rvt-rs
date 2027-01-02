#!/usr/bin/env python3
"""Actual pinned M63 vs selected M64 suppression, no private fixtures."""
import argparse,hashlib,json,os,signal,subprocess
from pathlib import Path
FILES=('model.ifc','diagnostics.json','takeoff.json','color.json')
M63='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59'
TARGET='rvt-holdout-2026'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(binary,source,out,flags,epoch='0',expect_success=True,keep=False):
 out.mkdir(parents=True,exist_ok=False);env={k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k not in ('LD_PRELOAD','LD_LIBRARY_PATH')};env['SOURCE_DATE_EPOCH']=epoch
 cmd=[str(binary),str(source),'-o',FILES[0],'--mode','geometry','--diagnostics',FILES[1],'--element-provenance','--export-decisions','--takeoff-report',FILES[2],'--color-report',FILES[3],*flags]
 with (out/'cli.log').open('wb') as log:
  p=subprocess.Popen(cmd,cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  try:code=p.wait(timeout=180)
  except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait();raise
 files={f:sha(out/f) for f in FILES if (out/f).is_file()}
 if expect_success:assert code==0 and set(files)==set(FILES),(source.name,flags,code)
 else:assert code!=0 and all(f=='diagnostics.json' for f in files),(source.name,flags,code,files)
 if not keep:
  for f in files:(out/f).unlink()
 return {'exit':code,'hashes':files}
def target_mark(out):
 j=json.loads((out/'takeoff.json').read_text());m,=j['suppressed_quantities'];assert m['element_id']=='1240492' and m['field']=='NetVolume' and m['ifc_class']=='IFCSLAB' and m['qto_set']=='Qto_SlabBaseQuantities' and m['unit']=='m3'
def main():
 p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--fixtures',type=Path,nargs='+',required=True);a=p.parse_args();base=a.baseline.resolve();cand=a.candidate.resolve();prior=json.loads(a.prior.read_text());assert sha(base)==M63 and prior['candidate_sha']==M63
 out=a.out.resolve();out.mkdir();paths={f.stem:f.resolve() for f in a.fixtures};pins=prior['cases'];assert len(paths)==len(a.fixtures)==28 and {key+mode for key in paths for mode in ('-on','-off')}==set(pins)
 cases={};result={'baseline_sha':sha(base),'candidate_sha':sha(cand),'cases':cases,'refusals':{}}
 # Existing M63 actual regression already pins all four baseline artifacts;
 # rerun target exact baseline and all 56 candidate cases. No reliance on
 # expected quantities from a different saved revision.
 for name,path in sorted(paths.items(),key=lambda r:(r[0]!=TARGET,r[0])):
  for mode,flags in [('off',[]),('on',['--recover-quantities'])]:
   key=name+'-'+mode;pin=pins[key];assert sha(path)==pin['source_sha256'];d=out/key;keep=name==TARGET and mode=='on';y=run(cand,path,d/'new',flags,keep=keep);x=pin['new_artifact_sha256']
   if keep:
    old=run(base,path,d/'old',flags,keep=True);assert old['hashes']==x and x!=y['hashes'] and x['color.json']==y['hashes']['color.json'] and x['diagnostics.json']==y['hashes']['diagnostics.json'];target_mark(d/'new')
   else:assert x==y['hashes'],key
   cases[key]={'source_sha256':sha(path),'exact_artifacts':x==y['hashes'],'old_artifact_sha256':x,'new_artifact_sha256':y['hashes']};print(key,'exact' if x==y['hashes'] else 'target suppression',flush=True);(out/'partial.json').write_text(json.dumps(result,indent=2)+'\n')
 repeat=run(cand,paths[TARGET],out/'repeat',['--recover-quantities'],keep=True);assert repeat['hashes']==cases[TARGET+'-on']['new_artifact_sha256'];target_mark(out/'repeat');result['repeat_hashes']=4
 roof=paths['11_RoofByExtrusion'];controls=[('earlier-phase',['--recover-quantities','--phase','Existing']),('stream-limit',['--revit-property-sets','--recover-quantities','--max-stream-bytes','1024']),('inflate-limit',['--revit-property-sets','--recover-quantities','--max-inflate-bytes','1024'])]
 for label,flags in controls:
  x=run(base,roof,out/'refusals'/label/'old',flags,expect_success=False);y=run(cand,roof,out/'refusals'/label/'new',flags,expect_success=False);assert x==y,label;result['refusals'][label]=x
 bad=out/'truncated.rvt';bad.write_bytes(roof.read_bytes()[:512]);flags=['--revit-property-sets','--recover-quantities'];x=run(base,bad,out/'refusals'/'truncated'/'old',flags,expect_success=False);y=run(cand,bad,out/'refusals'/'truncated'/'new',flags,expect_success=False);assert x==y;result['refusals']['truncated']=x;bad.unlink()
 for label,flags,success in [('no-base',['--recover-quantities','--no-base-quantities'],False),('explicit-phase',['--recover-quantities','--phase','118390'],True)]:
  x=run(base,paths[TARGET],out/'other-controls'/label/'old',flags,keep=True,expect_success=success);y=run(cand,paths[TARGET],out/'other-controls'/label/'new',flags,keep=True,expect_success=success);assert x==y,label
  if success:assert 'suppressed_quantities' not in json.loads((out/'other-controls'/label/'new'/'takeoff.json').read_text())
  result.setdefault('other_controls',{})[label]=x
 result.update(successful_candidate_cli_invocations=len(cases)+2,actual_cases=len(cases),exact_unaffected_cases=sum(c['exact_artifacts'] for c in cases.values()),exact_unaffected_artifact_hashes=4*sum(c['exact_artifacts'] for c in cases.values()));(out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='cases'}));
if __name__=='__main__':main()
