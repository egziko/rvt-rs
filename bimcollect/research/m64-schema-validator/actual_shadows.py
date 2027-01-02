"""Use the real local unmodified M63 host wrapper and acceptance gate with a copied research dependency."""
import hashlib, json, pathlib, shutil, subprocess, os, sys
if not __debug__:raise SystemExit("Do not run verification with Python optimization")
P=pathlib.Path
ME=P(__file__).resolve().parent;ROOT=ME.parent
CTX=ROOT/'m63-worker/context'
BIN=CTX/'bin/rvt-ifc';GATE=CTX/'bimcollect/production/acceptance_gate.py';WRAP=CTX/'bimcollect/production/host_convert.py';POL=ROOT/'m63-worker/policy.shadow.json';PY=ME/'candidate-venv/bin/python'
PIN='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59'
GATE_PIN='eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604'
POL_PIN='71ecba6df1d72944e5739a1af6602ed7d50c9dc5e58c51017dd0704986f4f926'
FIXTURES={"roof":"m54-reference/models/11_RoofByExtrusion.rvt","rooms":"m52-qto-holdout/reference/models/12_Rooms_Door_Windows.rvt","slab":"m57-corpus/pins/rvt-holdout-office-2024.rvt","villa":"m52-qto/references/VillaSavoye.rvt","walljoins":"m54-reference/models/18_WallJoins.rvt","office":"m39-toposolid-office/ARK_NordicLCA_Office_Terrain_Concrete_BuildingPermit.rvt"}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(BIN)==PIN and sha(GATE)==GATE_PIN and sha(POL)==POL_PIN
assert sha(CTX/'bimcollect/rvt_ifc_quality.py')=='a36a14beff0790c1350ceabd5603763268dd92332b5941742ff68f988bd2bc5a'
manifest=json.loads((CTX/'RELEASE-MANIFEST.json').read_text())
assert sha(CTX/'RELEASE-MANIFEST.json')=='046e1ccdd7ed97d8fd36de8a1d683e3daaa10a107e057732abf3927fa8eda663'
assert sha(WRAP)==manifest['files']['bimcollect/production/host_convert.py']
summary_path=ROOT/'m63-worker-validation/SUMMARY.json'
assert sha(summary_path)=='c6a52823ae80ab16c8a3bc1cb589d835647137cb82eaa629a666ce82bbbdbb9e'
prior=json.loads(summary_path.read_text())['wrappers']
out=ME/'actual-shadows';out.mkdir(exist_ok=False)
rows={}
for name,rel in FIXTURES.items():
    fixture=ROOT/rel; pin=prior[name]['source_sha256'];assert sha(fixture)==pin
    job=out/name;job.mkdir();copy=job/'input.rvt';shutil.copyfile(fixture,copy)
    assert sha(copy)==pin
    cp=subprocess.run([PY,'-I','-B',WRAP,'--input',copy,'--output',job/'output.ifc','--converter',BIN,'--converter-sha256',PIN,'--gate',GATE,'--gate-sha256',GATE_PIN,'--policy',POL,'--policy-sha256',POL_PIN,'--max-input-bytes','67108864','--max-artifact-bytes','536870912','--converter-timeout-seconds','60','--gate-timeout-seconds','60','--job-timeout-seconds','150'],cwd=job,stdin=subprocess.DEVNULL,capture_output=True,timeout=170)
    assert cp.returncode==2,(name,cp.returncode,cp.stdout,cp.stderr)
    ev=[json.loads(x) for x in cp.stdout.splitlines()]
    events={e['event']:e for e in ev}
    if not events:
        ev=[json.loads(x) for x in cp.stderr.splitlines()]
        events={e['event']:e for e in ev}
    assert events['started']['shadow'] is True
    assert events['converter_finished']['exit_code']==0 and events['gate_finished']['exit_code']==2 and events['not_admitted']['code']==2
    assert events['gate_refusal']['reason_codes']==prior[name]['reasons']
    assert list(job.iterdir())==[copy] and sha(copy)==pin and sha(fixture)==pin
    rows[name]={'source_sha256':pin,'converter_exit':0,'gate_exit':2,'wrapper_exit':cp.returncode,'reasons':events['gate_refusal']['reason_codes'],'input_unchanged_no_output':True,'converter_ms':events['converter_finished']['duration_ms'],'gate_ms':events['gate_finished']['duration_ms']}
    print(name,json.dumps(rows[name]),flush=True)
    (out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
