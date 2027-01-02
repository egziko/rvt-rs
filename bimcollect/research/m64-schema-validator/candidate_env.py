"""Research-only independent dependency copy; do not use for production/distribution."""
import argparse, hashlib, os, shutil, subprocess
from pathlib import Path
if not __debug__:raise SystemExit("Do not run verification with Python optimization")
p=argparse.ArgumentParser()
p.add_argument('--base',required=True,type=Path,help='pinned locally verified M63 venv')
p.add_argument('--wheel',required=True,type=Path,help='exact installed upstream wheel archive')
p.add_argument('--out',required=True,type=Path,help='fresh local research-only venv')
a=p.parse_args()
base=a.base.resolve();out=a.out.resolve()
assert not out.exists() and not out.is_relative_to(base)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
rel=Path('lib/python3.12/site-packages/ifcopenshell/validate.py')
original=base/rel
original_pin='9b05409415c849308d0c244a1fa5b36791f67ec7eb72e1a3dd10089e6755a19d'
wheel_pin='39fb69217fca787264ada575e10b46b2c038c96f85810bc5275b6b505fa91f7e'
candidate_pin='02fa90d919da7ebd2b39cddb9b86f9aa971a50be1292b3f1f060a3635cfac139'
assert sha(original)==original_pin and sha(a.wheel)==wheel_pin
candidate=Path(__file__).with_name('validate_candidate.py')
assert sha(candidate)==candidate_pin
# Full independent regular-file copies, no hardlinked mutable package files
# or bytecode caches; isolated fixture includes only the prior pinned venv.
shutil.copytree(base,out,symlinks=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
tmp=out/rel.with_name('validate.py.research-new')
shutil.copyfile(candidate,tmp)
os.replace(tmp,out/rel)
assert sha(original)==original_pin and sha(a.wheel)==wheel_pin
assert os.stat(original).st_ino!=os.stat(out/rel).st_ino
assert sha(out/rel)==candidate_pin
code='import ifcopenshell,ifcopenshell.validate as v; from pathlib import Path; import sys; assert sys.prefix==sys.argv[1]; assert Path(v.__file__).resolve()==Path(sys.argv[2]); assert ifcopenshell.version=="0.9.0.post1"; assert hasattr(v,"_compile_positive_check")'
subprocess.run([str(out/'bin/python'),'-I','-B','-c',code,str(out),str(out/rel)],check=True)
print("Research-only isolated module SHA",sha(out/rel))
