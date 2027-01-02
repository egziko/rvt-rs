"""Link a probe to exact completed M61 Cargo artifacts without rebuilding RVT."""
import argparse,pathlib,subprocess
p=argparse.ArgumentParser();p.add_argument('--target',type=pathlib.Path,required=True);p.add_argument('--source',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--rustc',type=pathlib.Path,required=True);a=p.parse_args()
b=a.target.resolve()/'ci'/'build'
args=[str(a.rustc.resolve()),'--edition=2024','-C','opt-level=3']
names=['rvt'] if a.source.name=='profile.rs' else (['rvt','flate2','sha2'] if a.source.name=='cold_screen.rs' else ['rvt','flate2'])
for name in names:
 r=list((b/name).rglob(f'lib{name}-*.rlib'));assert len(r)==1,(name,r);args.extend(['--extern',f'{name}={r[0]}'])
for d in b.rglob('out'):
 if d.is_dir():args.extend(['-L',f'dependency={d}'])
subprocess.run([*args,str(a.source.resolve()),'-o',str(a.out.resolve())],check=True)
