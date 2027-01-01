"""Actual public native extraction output parity, including full Summary and extras.
All selected sources are previously public pinned fixtures; only digests retained.
"""
import argparse,json,hashlib,subprocess,os,signal
from pathlib import Path
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
p=argparse.ArgumentParser();p.add_argument('--baseline-probe',type=Path,required=True);p.add_argument('--candidate-probe',type=Path,required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--fixtures',type=Path,nargs='+',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
prior=json.loads(a.prior.read_text())['cases'];out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k not in ('LD_PRELOAD','LD_LIBRARY_PATH')};env['SOURCE_DATE_EPOCH']='946684800'
result={'baseline_sha':sha(a.baseline_probe),'candidate_sha':sha(a.candidate_probe),'scope':'actual public native_document::extract JSON records + full Summary, normal/extras/filter/resource bounds','cases':{}}
for fixture in a.fixtures:
 fixture=fixture.resolve();pin=prior[fixture.stem+'-off']['source_sha256'];assert sha(fixture)==pin
 for mode in ('full','extras','empty-filter','bounded'):
  rows={}
  for lane,bin in [('A',a.baseline_probe),('B',a.candidate_probe)]:
   stdout=out/f'{fixture.stem}-{mode}-{lane}.jsonl';stderr=out/f'{fixture.stem}-{mode}-{lane}.log'
   with stdout.open('xb') as f,stderr.open('xb') as g:
    proc=subprocess.Popen([str(bin.resolve()),str(fixture),mode],env=env,stdout=f,stderr=g,start_new_session=True)
    try:code=proc.wait(timeout=120)
    except subprocess.TimeoutExpired:
     os.killpg(proc.pid,signal.SIGKILL);proc.wait();raise
   assert stdout.stat().st_size>0
   rows[lane]={'exit':code,'stdout_bytes':stdout.stat().st_size,'stdout_sha':sha(stdout),'stderr_sha':sha(stderr)}
   stdout.unlink();stderr.unlink()
  assert rows['A']==rows['B'],(fixture.stem,mode,rows)
  if mode in ('full','extras','empty-filter'):assert rows['A']['exit']==0
  key=f'{fixture.stem}-{mode}';result['cases'][key]={'source_sha':pin,'actual':rows}
  print(key,rows['A'],flush=True)
  (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
