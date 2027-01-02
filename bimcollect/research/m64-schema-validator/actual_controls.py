"""Actual unmodified gate CLI controls using original and local research venv."""
import hashlib, json, pathlib, re, shutil, subprocess, sys, os, time
if not __debug__:raise SystemExit("Do not run verification with Python optimization")
P=pathlib.Path
ME=P(__file__).resolve().parent; ROOT=ME.parent
GATE=ROOT/'m62-quantity/source/bimcollect/production/acceptance_gate.py'
POL=ROOT/'m63-worker/policy.shadow.json'
PY={'A':ROOT/'m63-worker-validation/venv/bin/python','B':ME/'candidate-venv/bin/python'}
PIN='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59'
ARTS={'ifc':'model.ifc','diagnostics':'diagnostics.json','takeoff':'takeoff.json','colors':'colors.json'}
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(GATE)=='eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604'
assert sha(GATE.parent.parent/'rvt_ifc_quality.py')=='a36a14beff0790c1350ceabd5603763268dd92332b5941742ff68f988bd2bc5a'
assert sha(POL)=='71ecba6df1d72944e5739a1af6602ed7d50c9dc5e58c51017dd0704986f4f926'
def gate(name, work, src, expected=None):
    work.mkdir(parents=True,exist_ok=False)
    pins={n:sha(src/f) for n,f in ARTS.items()}
    pins['input']=sha(src/'input.rvt')
    rows=[]; prev=None
    for lane in 'AB':
        report=work/f'gate-{lane}.json'
        args=[PY[lane],'-I','-B',GATE,*[x for n,f in ARTS.items() for x in ('--'+n,src/f)],'--input',src/'input.rvt','--policy',POL,'--report',report,'--converter-sha256',PIN]
        t=time.monotonic()
        cp=subprocess.run(args,cwd=work,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
        wall=time.monotonic()-t
        assert cp.returncode in (1,2) and report.exists(),(name,lane,cp.returncode)
        data=json.loads(report.read_text()); assert data['admitted'] is False
        exact=(cp.returncode,report.read_bytes())
        if prev is None:prev=exact
        assert prev==exact,(name,lane)
        if expected is not None:
            assert report.read_bytes()==expected
            assert data['bindings']['artifact_sha256']=={n:pins[n] for n in ARTS}
        assert all(sha(src/f)==pins[n] for n,f in ARTS.items()) and sha(src/'input.rvt')==pins['input']
        row={'name':name,'lane':lane,'status':data['status'],'exit':cp.returncode,'wall_s':wall,'report_sha256':sha(report),'reasons':data['reasons'],'schema_errors':data.get('audit',{}).get('findings',{}).get('error',{}).get('ifcopenshell_schema_attribute_finding',0)}
        if 'step_preflight_error' in data:row['step_preflight_error']=data['step_preflight_error']
        rows.append(row);print(json.dumps(row),flush=True)
    return rows
out=ME/'actual-controls';out.mkdir(exist_ok=False)
rows=[]
for name in ['roof','rooms','slab','villa','walljoins']:
    src=ROOT/'m63-worker-validation'/('direct-'+name)
    rows+=gate(name,out/name,src,(src/'gate.json').read_bytes())
roof=ROOT/'m63-worker-validation/direct-roof'
base=(roof/'model.ifc').read_bytes()
ids=[int(x) for x in re.findall(rb'(?m)^#(\d+)=',base)]
assert ids
new=max(ids)+1
footer=b'ENDSEC;\nEND-ISO-10303-21;'
assert base.count(footer)==1
def append(*entities):
    return base.replace(footer,b'\n'.join(entities)+b'\n'+footer)
def ent(i,body):return b'#'+str(i).encode()+b'='+body+b';'
# Use one actual existing valid model plus controlled additional entities
# or broken STEP envelope. Existing sidecars remain unchanged.
mutants={
'trailing_after_step':base+b'\n#999999=IFCCARTESIANPOINT((1.,2.,3.));\n',
'truncated_footer':base[:-20],
'duplicate_step_id':append(ent(ids[0],b'IFCCARTESIANPOINT((1.,2.,3.))')),
'malformed_numeric_token':append(ent(new,b'IFCCARTESIANPOINT((1e+,2.,3.))')),
'bad_mandatory_point':append(ent(new,b'IFCCARTESIANPOINT($)')),
'bad_four_coordinate_point':append(ent(new,b'IFCCARTESIANPOINT((1.,2.,3.,4.))')),
'bad_inverse_cardinality':append(ent(new,b'IFCCARTESIANPOINT((1.,2.,3.))'),ent(new+1,b'IFCSTYLEDITEM(#'+str(new).encode()+b',(),$)'),ent(new+2,b'IFCSTYLEDITEM(#'+str(new).encode()+b',(),$)')),
'bad_select_type':append(ent(new,b'IFCCARTESIANPOINT((1.,2.,3.))'),ent(new+1,b"IFCPROPERTYSINGLEVALUE('test',$,#"+str(new).encode()+b',$)')),
}
for name,blob in mutants.items():
    src=out/('input-'+name);src.mkdir()
    # Never mutate existing artifacts. Copy only the tiny public control.
    (src/'model.ifc').write_bytes(blob)
    for f in ['input.rvt','diagnostics.json','takeoff.json','colors.json']:shutil.copyfile(roof/f,src/f)
    rr=gate(name,out/name,src)
    if name.startswith('bad_'):
        assert all(x['status']=='fallback' and x['schema_errors']>0 for x in rr),rr
    else: assert all(x['status']=='input_error' for x in rr),rr
    rows+=rr
(out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
