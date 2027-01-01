"""Performance-only candidate regression against exact combined quantity baseline.
Require public pinned source identities from the actual combined baseline report.
History no-pset lanes compare to prior hashes; current pset lanes run both binaries.
Only aggregate hashes retained.
"""
import argparse,hashlib,json,os,signal,subprocess
from pathlib import Path
FILES=('model.ifc','diagnostics.json','takeoff.json','color.json')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(bin,source,out,flags,epoch='0',expect_success=True):
 out.mkdir(parents=True,exist_ok=False)
 env={k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k not in ('LD_PRELOAD','LD_LIBRARY_PATH')};env['SOURCE_DATE_EPOCH']=epoch
 cmd=[str(bin),str(source),'-o',FILES[0],'--mode','geometry','--diagnostics',FILES[1],'--element-provenance','--export-decisions','--takeoff-report',FILES[2],'--color-report',FILES[3],*flags]
 with (out/'cli.log').open('wb') as log:
  p=subprocess.Popen(cmd,cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  try:code=p.wait(timeout=180)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGKILL);p.wait();raise
 files={f:sha(out/f) for f in FILES if (out/f).is_file()}
 if expect_success:assert code==0 and set(files)==set(FILES),(source.name,flags,code)
 else:assert code!=0 and all(f=='diagnostics.json' for f in files),(source.name,flags,code,files)
 for f in files:(out/f).unlink()
 return {'exit':code,'hashes':files}
def main():
 p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--fixtures',type=Path,nargs='+',required=True);p.add_argument('--props',nargs='+',default=[]);a=p.parse_args()
 base=a.baseline.resolve();cand=a.candidate.resolve();prior=json.loads(a.prior.read_text())
 assert sha(base)==prior['candidate_sha256']
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 pins=prior['cases'];paths={f.stem:f.resolve() for f in a.fixtures};assert len(paths)==len(a.fixtures)
 assert {key+mode for key in paths for mode in ('-on','-off')}==set(pins)
 result={'baseline_sha':sha(base),'candidate_sha':sha(cand),'history_exact':{},'fresh_psets_parity':{},'refusal_parity':{}}
 for name,path in paths.items():
  for mode,flags in [('off',[]),('on',['--recover-quantities'])]:
   key=name+'-'+mode;pin=pins[key];assert sha(path)==pin['source_sha256']
   actual=run(cand,path,out/'history'/key,flags)
   assert actual['hashes']==pin['new_artifact_sha256'],key
   result['history_exact'][key]={'source_sha':sha(path),'four_artifacts':actual['hashes']}
   print('history exact',key,flush=True)
   (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
 for name in a.props:
  path=paths[name];flags=['--revit-property-sets','--recover-quantities']
  x=run(base,path,out/'props'/name/'A',flags,epoch='946684800');y=run(cand,path,out/'props'/name/'B',flags,epoch='946684800')
  assert x==y,name
  result['fresh_psets_parity'][name]={'source_sha':sha(path),'four_artifacts':x['hashes']}
  print('psets exact',name,flush=True)
  (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
 source=paths['11_RoofByExtrusion']
 for label,flags in [('earlier-phase',['--recover-quantities','--phase','Existing']),('stream-limit',['--revit-property-sets','--recover-quantities','--max-stream-bytes','1024']),('inflate-limit',['--revit-property-sets','--recover-quantities','--max-inflate-bytes','1024'])]:
  x=run(base,source,out/'refusal'/label/'A',flags,expect_success=False);y=run(cand,source,out/'refusal'/label/'B',flags,expect_success=False)
  assert x==y,label
  result['refusal_parity'][label]=x
  print('refusal exact',label,x['exit'],flush=True)
  (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
 # Synthetic invalid input bytes derived from a previously pinned public source.
 bad=out/'truncated-public-copy.rvt'
 with source.open('rb') as f: bad.write_bytes(f.read(512))
 flags=['--revit-property-sets','--recover-quantities']
 x=run(base,bad,out/'refusal'/'truncated-cfb'/'A',flags,expect_success=False)
 y=run(cand,bad,out/'refusal'/'truncated-cfb'/'B',flags,expect_success=False)
 assert x==y
 result['refusal_parity']['truncated-cfb']=x
 bad.unlink()
 (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
