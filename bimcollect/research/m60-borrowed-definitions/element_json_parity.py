"""Actual native parameter/element JSON parity, including parameters not exported to IFC."""
import argparse,hashlib,json,os,subprocess,signal
from pathlib import Path
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
PINS={
'Nordic_HVAC_2024':'7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba',
'Nordic_Office_2024':'12477111d81ffca78d87a22a64d5e1f69ff1f8d027148c749e7c2d570087ecad',
'Nordic_Housing_2024':'23675d6cb61dc917798ad346841fe897f7c66a8154c0397625aef86e8d48fe05',
'Modern_Office_2027':'c1266621e6044daf1d1d6ff49b395c398287f26fca4374350db13bf74eaa3b4a',
}
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--model',action='append',required=True,help='Pinned model name=/path/to/file.rvt');a=p.parse_args()
out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k not in ('LD_PRELOAD','LD_LIBRARY_PATH')};env['SOURCE_DATE_EPOCH']='946684800'
summary={'baseline_sha':sha(a.baseline),'candidate_sha':sha(a.candidate),'scope':'rvt-elements --no-typed actual full native parameter array output; only digests retained','cases':{}}
models={}
for pair in a.model:
 name,path=pair.split('=',1);assert name in PINS and name not in models;models[name]=Path(path).resolve()
for name,model in models.items():
 pin=PINS[name];assert sha(model)==pin
 vals={}
 for label,binary in [('A',a.baseline),('B',a.candidate)]:
  output=out/f'{name}-{label}.json';log=out/f'{name}-{label}.log'
  with output.open('xb') as stdout,log.open('xb') as stderr:
   proc=subprocess.Popen([str(binary.resolve()),str(model),'--no-typed'],env=env,stdout=stdout,stderr=stderr,start_new_session=True)
   try: code=proc.wait(timeout=120)
   except subprocess.TimeoutExpired:
    os.killpg(proc.pid,signal.SIGKILL);proc.wait();raise
  assert code==0,(name,label,code)
  vals[label]={'bytes':output.stat().st_size,'sha256':sha(output),'stderr_sha256':sha(log)}
  output.unlink();log.unlink()
 assert vals['A']==vals['B'],(name,vals)
 summary['cases'][name]={'source_sha':pin,'exact_json_and_stderr':vals}
 print(name,vals['A'],flush=True)
 (out/'results.json').write_text(json.dumps(summary,indent=2)+'\n')
