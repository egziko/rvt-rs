import os,json,subprocess,pathlib,resource,time,hashlib,sys
root=pathlib.Path.cwd()
out=root/('m26-parallel-binaries/probe-controls'+os.environ.get('M26_RUN_SUFFIX',''))
out.mkdir(exist_ok=True)
probe=root/'m26-parallel-binaries/probe-m26-controls'
manifest=json.loads((root/'m25-performance-plan/M25-ABBA-CASES.json').read_text())
cases={c['case']:c for c in manifest['cases']}
def pin(p):
 with p.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def limits():
 resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
 resource.setrlimit(resource.RLIMIT_CPU,(180,180))
 resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024**2,)*2)
envbase={k:v for k,v in os.environ.items() if not k.startswith(('RVT_','M26_PROBE_'))}
names={
 'mep':root/cases['mep27-on']['source'],
 'office':root/cases['office']['source'],
 'housing':root/cases['housing']['source'],
}
checks=[
 ('mep-102-graphs-projected','mep','102','graphs','projected','-',{}),
 ('mep-102-extract-projected','mep','102','extract','projected','-',{}),
 ('mep-103-graphs-full','mep','103','graphs','full','-',{}),
 ('mep-102-graphs-full','mep','102','graphs','full','-',{}),
 ('mep-102-cancel3','mep','102','graphs','projected','3',{}),
 ('mep-103-cancel7','mep','103','graphs','full','7',{}),
 ('mep-102-lowgraph','mep','102','graphs','projected','-',{'M26_PROBE_GRAPH_LIMIT':'50'}),
 ('mep-103-lowgroup','mep','103','graphs','full','-',{'M26_PROBE_GROUP_LIMIT':'1024'}),
 ('mep-102-extras','mep','102','graphs','projected','-',{'M26_PROBE_EXTRAS':'1'}),
 ('mep-103-rawbody','mep','103','graphs','projected','-',{'M26_PROBE_KEEP_BODY':'1'}),
 ('office-102-graphs-projected','office','102','graphs','projected','-',{}),
 ('office-103-graphs-projected','office','103','graphs','projected','-',{}),
 ('housing-102-graphs-projected','housing','102','graphs','projected','-',{}),
 ('housing-103-graphs-projected','housing','103','graphs','projected','-',{}),
]
selected=sys.argv[1:]
if selected: checks=[c for c in checks if c[0] in selected]
assert checks
summary={'probe_sha256':pin(probe),'rows':[],'status':'running'}
def save(): (out/'results.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
try:
 for tag,model,channel,mode,projection,cancel,extra in checks:
  src=names[model]
  srcsha=pin(src)
  assert srcsha==cases['mep27-on' if model=='mep' else model]['source_sha256']
  print(tag,flush=True)
  rows=[]
  for i in (1,2,4):
   e={**envbase,**extra,'RVT_PERF_NATIVE_WORKERS':str(i)}
   log=out/f'{tag}-{i}.stderr'
   t=time.monotonic()
   with log.open('wb') as err:
    p=subprocess.run([str(probe),str(src),channel,mode,projection,cancel],env=e,stdout=subprocess.PIPE,stderr=err,timeout=210,preexec_fn=limits,check=True)
   row=json.loads(p.stdout)
   if 'status' in row:
    row['status_hash']=hashlib.sha256(row['status'].encode()).hexdigest()
    row['completed']=row.pop('status')=='completed'
   row['elapsed_observational_seconds']=round(time.monotonic()-t,3)
   rows.append(row)
   print('  ',i,row['emitted_records'],row['parallel_batches'],row['completed'],flush=True)
  fields=('emitted_records','ordered_record_sha256','summary_sha256','status_hash','completed')
  exact=all(all(r[k]==rows[0][k] for k in fields) for r in rows[1:])
  assert rows[0]['parallel_batches']==0 and pin(src)==srcsha
  summary['rows'].append({'case':tag,'source_sha256':srcsha,'controls':extra,'exact':exact,'rows':rows})
  save()
  if not exact: raise RuntimeError(tag+' digest mismatch')
 summary['status']='complete'
except BaseException as ex:
 summary['status']='failed';summary['error_type']=type(ex).__name__;raise
finally:save()
