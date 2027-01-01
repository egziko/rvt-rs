"""Link exact standalone feature native metadata probe to explicit completed Cargo artifacts."""
import argparse,json,pathlib,subprocess
p=argparse.ArgumentParser();p.add_argument('--target',type=pathlib.Path,required=True);p.add_argument('--manifest',type=pathlib.Path);p.add_argument('--source',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--rustc',type=pathlib.Path,required=True);a=p.parse_args()
target=a.target.resolve();base=target/'ci'/'build'
names=('rvt','anyhow','serde_json')
paths={}
if a.manifest:
 for line in a.manifest.read_text().splitlines():
  try:x=json.loads(line)
  except json.JSONDecodeError:continue
  name=x.get('target',{}).get('name')
  if x.get('reason')!='compiler-artifact' or name not in names:continue
  if 'lib' not in x['target'].get('kind',[]):continue
  files=[pathlib.Path(f).resolve() for f in x.get('filenames',[]) if f.endswith('.rlib')]
  if not files:continue
  assert len(files)==1,(name,files)
  if name=='rvt':assert 'unstable-research' in x.get('features',[])
  assert name not in paths or paths[name]==files[0]
  paths[name]=files[0]
else:
 for name in names:
  files=list((base/name).rglob(f'lib{name}-*.rlib'));assert len(files)==1,(name,files)
  paths[name]=files[0].resolve()
assert set(paths)==set(names)
args=[str(a.rustc.resolve()),'--edition=2024','-C','opt-level=1']
for name in names:
 f=paths[name];assert f.is_relative_to(target) and f.is_file();args.extend(['--extern',f'{name}={f}'])
for d in base.rglob('out'):
 if d.is_dir():args.extend(['-L',f'dependency={d}'])
subprocess.run([*args,str(a.source.resolve()),'-o',str(a.out.resolve())],check=True)
print('linked exact feature rlib and dependency artifacts')
