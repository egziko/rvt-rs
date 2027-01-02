#!/usr/bin/env python3
"""Actual unchanged M61 baseline vs bounded native wall gross suppression.
Only caller-supplied pinned public fixtures; hashes/aggregate counts only.
"""
import argparse,hashlib,json,os,signal,subprocess
from pathlib import Path
FILES=('model.ifc','diagnostics.json','takeoff.json','color.json')
M61='5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0'
FIELDS={'GrossSideArea','GrossVolume'}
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
def target_marks(out):
 j=json.loads((out/'takeoff.json').read_text());marks=j['suppressed_quantities'];pairs={(x['element_id'],x['field']) for x in marks};assert len(marks)==len(pairs)==12 and len({x[0] for x in pairs})==6 and {x[1] for x in pairs}==FIELDS and all(x['ifc_class']=='IFCWALL' and x['qto_set']=='Qto_WallBaseQuantities' for x in marks)
def main():
 p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--fixtures',type=Path,nargs='+',required=True);a=p.parse_args();base=a.baseline.resolve();cand=a.candidate.resolve();prior=json.loads(a.prior.read_text());assert sha(base)==M61 and prior['candidate_sha']==M61
 out=a.out.resolve();out.mkdir();paths={f.stem:f.resolve() for f in a.fixtures};pins=prior['history_exact'];assert len(paths)==len(a.fixtures)==28 and {key+mode for key in paths for mode in ('-on','-off')}==set(pins)
 cases={};target='VillaSavoye'; result={'baseline_sha':sha(base),'candidate_sha':sha(cand),'cases':cases,'refusals':{}}
 for name,path in sorted(paths.items(),key=lambda r:(r[0]!=target,r[0])):
  for mode,flags in [('off',[]),('on',['--recover-quantities'])]:
   key=name+'-'+mode;pin=pins[key];assert sha(path)==pin['source_sha'];d=out/key;keep=name==target and mode=='on'; x=run(base,path,d/'old',flags,keep=keep);y=run(cand,path,d/'new',flags,keep=keep);assert x['hashes']==pin['four_artifacts'],key
   if keep:assert x!=y and x['hashes']['color.json']==y['hashes']['color.json'] and x['hashes']['diagnostics.json']==y['hashes']['diagnostics.json'];target_marks(d/'new')
   else:assert x==y,key
   cases[key]={'source_sha256':sha(path),'exact_artifacts':x==y,'old_artifact_sha256':x['hashes'],'new_artifact_sha256':y['hashes']};print(key,'exact' if x==y else 'target suppression',flush=True);(out/'partial.json').write_text(json.dumps(result,indent=2)+'\n')
 repeat=run(cand,paths[target],out/'repeat',['--recover-quantities'],keep=True);assert repeat['hashes']==cases[target+'-on']['new_artifact_sha256'];target_marks(out/'repeat');result['repeat_hashes']=4
 roof=paths['11_RoofByExtrusion'];controls=[('earlier-phase',['--recover-quantities','--phase','Existing']),('stream-limit',['--revit-property-sets','--recover-quantities','--max-stream-bytes','1024']),('inflate-limit',['--revit-property-sets','--recover-quantities','--max-inflate-bytes','1024'])]
 for label,flags in controls:
  x=run(base,roof,out/'refusals'/label/'old',flags,expect_success=False);y=run(cand,roof,out/'refusals'/label/'new',flags,expect_success=False);assert x==y,label;result['refusals'][label]=x
 bad=out/'truncated.rvt';bad.write_bytes(roof.read_bytes()[:512]);flags=['--revit-property-sets','--recover-quantities'];x=run(base,bad,out/'refusals'/'truncated'/'old',flags,expect_success=False);y=run(cand,bad,out/'refusals'/'truncated'/'new',flags,expect_success=False);assert x==y;result['refusals']['truncated']=x;bad.unlink()
 result.update(successful_cli_invocations=len(cases)*2+1,actual_pairs=len(cases),exact_unaffected_pairs=sum(c['exact_artifacts'] for c in cases.values()),exact_unaffected_artifact_hashes=4*sum(c['exact_artifacts'] for c in cases.values()));(out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='cases'}));
if __name__=='__main__':main()
