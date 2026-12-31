"""Isolated M26 exact-output worker timing screen. No execution without explicit quiet confirmation."""
from pathlib import Path
import argparse,json,os,sys
root=Path.cwd()
sys.path.insert(0,str(root/'m25-performance-plan'))
import benchmark_abba as bench
p=argparse.ArgumentParser();p.add_argument('--case',required=True);p.add_argument('--workers',choices=['2','4'],required=True);p.add_argument('--pairs',type=int,choices=[2,4],default=2);p.add_argument('--confirm-quiet',action='store_true');a=p.parse_args()
if not a.confirm_quiet: print(json.dumps({'status':'skipped','reason':'quiet confirmation required'}));sys.exit(0)
r=root/'m26-parallel-binaries'
bin=r/'m26-feature';pin=bench.digest(bin)
q=json.loads((r/'cli-controls-large/results.json').read_text())
bench.require(q['status']=='complete' and q['candidate_binary_sha256']==pin,'large exact CLI gate incomplete')
eligible=[x for x in q['rows'] if x['case']==a.case and x['worker_request'] in ('1',a.workers)]
bench.require(len(eligible)==2 and all(x['exact'] for x in eligible),'case worker comparison not qualified')
manifest=json.loads((root/'m25-performance-plan/M25-ABBA-CASES.json').read_text())
cases={x['case']:x for x in manifest['cases']}
for rr in json.loads((root/'m26-baseline-profile/M26-BASELINE-PROFILE-PUBLIC-RESULTS.json').read_text())['combined']['rows']:
 c=rr['case'];d=dict(cases[c.split('-')[0]]);d.update(case=c,placement=True,expected_hashes=rr['artifact_hashes']);cases[c]=d
c=cases[a.case];source=root/c['source'];expected=c['expected_hashes'];sp=bench.digest(source);bench.require(sp==c['source_sha256'],'source drift')
out=r/f'abba-{a.case}-w{a.workers}-{a.pairs}';out.mkdir(exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('RVT_')};env['SOURCE_DATE_EPOCH']='946684800'
result={'scope':'warm-cache local one-job screen, same binary/source/flags; not production p95','binary_sha256':pin,'source_sha256':sp,'case':a.case,'workers_candidate':a.workers,'pairs_requested':a.pairs,'warmups':{},'pairs':[],'status':'running','errors':[],'observed_load_before':os.getloadavg(),'affinity_cpus':len(os.sched_getaffinity(0))}
def save(): (out/'results.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
def run(label,name):
 worker='1' if label=='A' else a.workers
 d=out/name
 bench.require(bench.digest(bin)==pin and bench.digest(source)==sp,'inputs drift')
 v=bench.child(bench.cmd(bin,source,c),d,{**env,'RVT_PERF_NATIVE_WORKERS':worker})
 bench.require(v['artifact_hashes']==expected,'exact output mismatch, retain')
 bench.safe_delete(d)
 print(name,worker,round(v['wall_seconds'],3),round(v['cpu_seconds'],3),v['peak_rss_kib'],flush=True)
 return v
save()
try:
 for lab in ('A','B'):result['warmups'][lab]=run(lab,'warmup-'+lab);save()
 for i in range(a.pairs):
  order=('A','B') if i%2==0 else ('B','A')
  pair={}
  for lab in order:pair[lab]=run(lab,f'pair{i+1}-{lab}')
  result['pairs'].append(pair);save()
 result['aggregate']=bench.summary(result['pairs'])
 result['status']='complete'
except BaseException as e:
 result['status']='failed';result['errors'].append(type(e).__name__);raise
finally:
 result['observed_load_after']=os.getloadavg();save()
