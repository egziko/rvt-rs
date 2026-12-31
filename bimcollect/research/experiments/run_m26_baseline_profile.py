from pathlib import Path
import json,os,sys,shutil
sys.path.insert(0,str(Path('m25-performance-plan').resolve()))
import benchmark_abba as bench
root=Path.cwd()
out=root/'m26-baseline-profile'
binary=root/'m24-binaries/m24-production'
pin='25e2a833f7386fa014a0bcb258fed32299dbb9fe1bb1cd4dc7cf1f89921aa7c2'
bench.require(bench.digest(binary)==pin,'binary drift')
normal_report=root/'m24-release-parity/work/results.json'
normal=json.loads(normal_report.read_text())
bench.require(normal['complete'] and not normal['errors'] and normal['production_binary_sha256']==pin and normal['matched_positive_cases']==29 and normal['exact_artifact_total']==116,'normal release unchecked')
manifest=json.loads((root/'m25-performance-plan/M25-ABBA-CASES.json').read_text())
cases={x['case']:x for x in manifest['cases']}
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_')}
env['SOURCE_DATE_EPOCH']='946684800'
summary=dict(schema_version=1,scope='M24 production baseline stage profiles, single observational sequential run per public case; no speedup or production p95 claim',status='running',production_binary_sha256=pin,normal_result_sha256=bench.digest(normal_report),cpu_affinity_count=len(os.sched_getaffinity(0)),source_date_epoch=946684800,rows=[],errors=[])
def save():
 p=out/'progress.json.tmp'
 p.write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
 p.replace(out/'progress.json')
save()
try:
 for name in ['office','housing','hvac-ordinary']:
  case=cases[name]
  source=(root/case['source']).resolve()
  bench.require(bench.digest(source)==case['source_sha256'],name+' source drift')
  bench.require(bench.digest(binary)==pin,name+' binary drift')
  expected=case['expected_hashes']
  row_normal=next(r for r in normal['runs'] if r.get('model')==name)
  bench.require(expected==row_normal['production_artifact_sha256'],name+' parity hashes drift')
  folder=out/name
  before=shutil.disk_usage(out).free
  load_before=os.getloadavg()
  value=bench.child(bench.cmd(binary,source,case),folder,env)
  bench.require(value['artifact_hashes']==expected,name+' artifact mismatch')
  bench.require(bench.digest(binary)==pin and bench.digest(source)==case['source_sha256'],name+' input drift after export')
  row=dict(case=name,source_sha256=case['source_sha256'],flags={k:case[k] for k in ('properties','recovery','placement')},before_free_bytes=before,load_before=load_before,load_after=os.getloadavg(),exact_known_output=True,**value)
  summary['rows'].append(row)
  save()
  bench.safe_delete(folder)
  print(name,value['wall_seconds'],value['stages_ms'],flush=True)
 summary['status']='complete'
except BaseException as e:
 summary['status']='failed';summary['errors'].append(type(e).__name__+': '+str(e))
 raise
finally: save()
