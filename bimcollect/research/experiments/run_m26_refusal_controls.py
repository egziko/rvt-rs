import json,os,sys,subprocess,resource,hashlib,pathlib,time,shutil,signal
r=pathlib.Path.cwd()
out=r/'m26-parallel-binaries/refusals'
out.mkdir(exist_ok=False)
bin=r/'m26-parallel-binaries/m26-feature'
manifest=json.load(open('m25-performance-plan/M25-ABBA-CASES.json'))
hvac=next(c for c in manifest['cases'] if c['case']=='hvac-ordinary')
src=r/hvac['source']
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert digest(src)==hvac['source_sha256']
pins=json.load(open('m23-valves/M23-VALVE-OWNER-PINS-COMPACT.json'))
assert pins['source_sha256']==hvac['source_sha256']
ids=sorted(z['root_public_native_id'] for z in pins['roots'] if z['qualified_source_review_candidate'])
assert len(ids)==len(set(ids))==71
flags=[str(bin),str(src),'-o','model.ifc','--mode','geometry','--revit-property-sets','--diagnostics','diagnostics.json','--takeoff-report','takeoff.json','--color-report','colors.json','--element-provenance','--export-decisions']
review=[f for i in ids for f in ('--review-faceted-id',str(i))]
envbase={k:v for k,v in os.environ.items() if not k.startswith('RVT_')};envbase['SOURCE_DATE_EPOCH']='946684800'
def limits():
 resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
 resource.setrlimit(resource.RLIMIT_CPU,(300,300))
 resource.setrlimit(resource.RLIMIT_FSIZE,(512*1024**2,)*2)
 resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def invocation(case,argv,worker,expected=None):
 d=out/case;d.mkdir(mode=0o700)
 env=envbase if worker=='unset' else {**envbase,'RVT_PERF_NATIVE_WORKERS':str(worker)}
 with (d/'cli.log').open('wb') as log:
  p=subprocess.Popen(argv,cwd=d,env=env,stdout=log,stderr=subprocess.STDOUT,preexec_fn=limits,start_new_session=True)
  try: status=p.wait(timeout=300)
  except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);status=p.wait()
 names=('model.ifc','diagnostics.json','takeoff.json','colors.json')
 a={n:digest(d/n) for n in names if (d/n).is_file()}
 if expected is None:
  assert status in (1,2) and not a,case
 else:
  assert status==0 and a==expected,case
  for n in names:(d/n).unlink()
 print(case,status,len(a),flush=True)
 return {'case':case,'worker_request':worker,'exit_code':status,'exact_expected_artifacts' :a==expected if expected is not None else None,'no_artifacts':not a,'artifact_hashes':a}
result=[]
for n in ('duplicate-fat-sector','truncated','wrong-fat-count'):
 f=r/f'm22-upstream-verify/fixtures/difat-real-project/{n}/synthetic.rvt'
 args=flags.copy();args[1]=str(f)
 for w in (1,2,4):
  res=invocation(f'{n}-{w}',args,str(w));res['source_sha256']=digest(f);result.append(res)
for w in (1,2,4):
 result.append(invocation(f'review-ambient-{w}',flags+review,str(w)))
assert shutil.disk_usage(out).free>=int(1.25*1024**3)+115*1024**2,'insufficient reserve for review'
b=json.load(open('m23-valve-integration/actual-ab/candidate/meta.json'))['artifacts']
result.append(invocation('review-unset-control',flags+review,'unset',b))
(out/'results.json').write_text(json.dumps({'candidate_binary_sha256':digest(bin),'rows':result,'complete':True},indent=2)+'\n')
