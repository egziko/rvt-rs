"""Process-isolated cold partition screen; all input bytes and row identities compared."""
import json, hashlib, pathlib, subprocess, statistics, argparse, os
p=argparse.ArgumentParser();p.add_argument('--probe',required=True,type=pathlib.Path);p.add_argument('--model',required=True,type=pathlib.Path);p.add_argument('--out',required=True,type=pathlib.Path);p.add_argument('--order',nargs='+',required=True);a=p.parse_args()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(a.model)=='7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba'
rows=[]; expected=None
for mode in a.order:
 assert mode in ('baseline','fresh','reset','zero','reserve64','reserve512','reserve','reserve8','parallel2','parallel4','parallel4reserve512')
 r=subprocess.run([str(a.probe.resolve()),str(a.model.resolve()),mode],capture_output=True,text=True,timeout=45,check=True)
 assert not r.stderr, r.stderr
 vals=r.stdout.strip().split();assert len(vals)==13,vals
 fields=['mode','wall_s','user_ticks','system_ticks','minor_faults','major_faults','rss_kib','inflated_bytes','members','over_limit','aggregate_stopped','bytes_sha256','members_sha256']
 row=dict(zip(fields,vals));assert row['mode']==mode
 for k in fields[2:10]:row[k]=int(row[k])
 row['wall_s']=float(row['wall_s']); row['aggregate_stopped']=row['aggregate_stopped']=='true'
 assert row['inflated_bytes']==522527543 and row['members']==5996 and not row['over_limit'] and not row['aggregate_stopped']
 inv={k:row[k] for k in fields[7:]}
 if expected is None:expected=inv
 assert inv==expected,(mode,inv)
 rows.append(row);print(mode,row['wall_s'],row['user_ticks'],row['system_ticks'],row['rss_kib'],flush=True)
 a.out.write_text(json.dumps({'source_sha256':sha(a.model),'probe_sha256':sha(a.probe),'cpu_tick_hz':os.sysconf('SC_CLK_TCK'),'scope':'cold isolated main partition inflate plus preparation; exact inflated bytes/members and shortfalls; not actual CLI speed','runs':rows},indent=2)+'\n')
