from pathlib import Path
import json,os,sys,shutil,subprocess,time
root=Path.cwd()
sys.path.insert(0,str(root/'m25-performance-plan'))
import benchmark_abba as bench
out=root/('m26-parallel-binaries/cli-controls'+os.environ.get('M26_RUN_SUFFIX',''))
out.mkdir(exist_ok=True)
candidate=root/'m26-parallel-binaries/m26-feature'
bp=bench.digest(candidate)
manifest=json.loads((root/'m25-performance-plan/M25-ABBA-CASES.json').read_text())
cases={x['case']:x for x in manifest['cases']}
for r in json.loads((root/'m26-baseline-profile/M26-BASELINE-PROFILE-PUBLIC-RESULTS.json').read_text())['combined']['rows']:
 c=r['case']; d=dict(cases[c.split('-')[0]])
 d.update(case=c,placement=True,expected_hashes=r['artifact_hashes'])
 cases[c]=d
baseline=root/'m24-binaries/m24-feature-v2'
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_')};env['SOURCE_DATE_EPOCH']='946684800'
summary={'candidate_binary_sha256':bp,'baseline_binary_sha256':bench.digest(baseline),'scope':'same-option public exact artifact qualification, untimed','status':'running','rows':[]}
def save(): (out/'results.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
try:
 for name in sys.argv[1:]:
  c=cases[name];src=root/c['source'];expected=c['expected_hashes'];sp=bench.digest(src)
  bench.require(expected and sp==c['source_sha256'],'case not pinned')
  for workers in tuple(os.environ.get('M26_CLI_WORKERS','unset,1,2,4').split(',')):
   assert workers in ('unset','1','2','4')
   d=out/f'{name}-{workers}'
   childenv=env if workers=='unset' else {**env,'RVT_PERF_NATIVE_WORKERS':workers}
   r=bench.child(bench.cmd(candidate,src,c),d,childenv)
   same=r['artifact_hashes']==expected
   summary['rows'].append({'case':name,'worker_request':workers,'exact':same,'source_sha256':sp,'hashes':r['artifact_hashes'],'expected_hashes':expected,'observational_wall_seconds':r['wall_seconds'],'observational_cpu_seconds':r['cpu_seconds'],'peak_rss_kib':r['peak_rss_kib'],'stages_ms':r['stages_ms']})
   save()
   bench.require(bench.digest(candidate)==bp and bench.digest(src)==sp,'input drift')
   print(name,workers,'exact='+str(same),flush=True)
   if not same: raise RuntimeError('artifact mismatch; retain')
   bench.safe_delete(d)
 summary['status']='complete'
except BaseException as e:
 summary['status']='failed';summary['error']=type(e).__name__;raise
finally: save()
