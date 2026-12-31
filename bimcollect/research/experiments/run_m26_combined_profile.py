from pathlib import Path
import json,os,sys,shutil
sys.path.insert(0,str(Path('m25-performance-plan').resolve()))
import benchmark_abba as bench
root=Path.cwd();out=root/'m26-baseline-profile'
summary=json.loads((out/'progress.json').read_text())
bench.require(summary['status']=='complete' and len(summary['rows'])==3 and all(r['exact_known_output'] for r in summary['rows']),'three exact baseline cases required')
binary=root/'m24-binaries/m24-production'
pin=summary['production_binary_sha256'];bench.require(bench.digest(binary)==pin,'binary drift')
manifest=json.loads((root/'m25-performance-plan/M25-ABBA-CASES.json').read_text())
cases={x['case']:x for x in manifest['cases']}
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_')}; env['SOURCE_DATE_EPOCH']='946684800'
summary['combined']={'status':'running','rows':[],'skipped':[],'scope':'new option combination baseline only; not compared to qualified different-option bytes; raw generated outputs retained locally for future exact comparison'}
def save():
 p=out/'progress.json.tmp';p.write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n');p.replace(out/'progress.json')
save()
try:
 for name in ['housing','office']:
  case=dict(cases[name]);case['placement']=True
  source=(root/case['source']).resolve()
  bench.require(bench.digest(source)==case['source_sha256'] and bench.digest(binary)==pin,'input changed')
  old=next(r for r in summary['rows'] if r['case']==name)
  before=shutil.disk_usage(out).free
  if before< int(1.25*1024**3)+sum(old['artifact_sizes'].values())+64*1024**2:
   summary['combined']['skipped'].append({'case':name,'reason':'disk reserve plus anticipated artifacts and 64MiB margin'});save();continue
  folder=out/(name+'-combined-placement')
  load_before=os.getloadavg()
  value=bench.child(bench.cmd(binary,source,case),folder,env)
  bench.require(bench.digest(binary)==pin and bench.digest(source)==case['source_sha256'],name+' input drift after export')
  summary['combined']['rows'].append(dict(case=name+'-combined-placement',source_sha256=case['source_sha256'],flags={k:case[k] for k in ('properties','recovery','placement')},before_free_bytes=before,load_before=load_before,load_after=os.getloadavg(),after_free_bytes=shutil.disk_usage(out).free,exact_known_output=False,**value))
  save()
  print(name+'-combined-placement',value['wall_seconds'],value['stages_ms'],flush=True)
 summary['combined']['status']='complete'
except BaseException as e:
 summary['combined']['status']='failed';summary['combined']['error']=type(e).__name__
 raise
finally: save()
