#!/usr/bin/env python3
"""Quiet AB/BA overhead of source-proof quarantine (not universal speed claims).
Caller supplies pinned public source(s). Outputs aggregate timings/hashes only.
"""
import argparse,hashlib,json,os,subprocess,statistics,tempfile,signal,time
from pathlib import Path
ART=['model.ifc','diagnostics.json','takeoff.json','color.json']
PINS={'VillaSavoye': 'a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078', 'rvt-holdout-2026': '401eb1c3445f1bbbded0fc305a5751058f688df8d6407507808ff47461fcbfae', 'ARK_NordicLCA_Office_Terrain_Concrete_BuildingPermit': '12477111d81ffca78d87a22a64d5e1f69ff1f8d027148c749e7c2d570087ecad'}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(bin,src,out):
 out.mkdir(parents=True);env={k:v for k,v in os.environ.items() if not k.startswith('RVT_') and k not in ['LD_PRELOAD','LD_LIBRARY_PATH']};env['SOURCE_DATE_EPOCH']='946684800';cmd=[str(bin),str(src),'-o',ART[0],'--mode','geometry','--revit-property-sets','--diagnostics',ART[1],'--element-provenance','--export-decisions','--takeoff-report',ART[2],'--color-report',ART[3],'--recover-quantities','--profile-timings']
 with (out/'cli.log').open('wb') as log:
  t=time.monotonic_ns();proc=subprocess.Popen(cmd,cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  def alarm(*args):raise TimeoutError('180s conversion budget')
  prev=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,180)
  try:_,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
  finally:
   signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,prev)
   if proc.returncode is None:
    try:os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    _,status,_=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
  w=(time.monotonic_ns()-t)/1e9
 assert proc.returncode==0;u,s,rss=usage.ru_utime,usage.ru_stime,usage.ru_maxrss;h={n:sha(out/n) for n in ART};marks=json.loads((out/ART[2]).read_text()).get('suppressed_quantities',[])
 for n in ART:(out/n).unlink()
 prefix='rvt-ifc-profile: ';lines=[json.loads(x[len(prefix):]) for x in (out/'cli.log').read_text().splitlines() if x.startswith(prefix)];assert len(lines)==1
 return dict(wall_s=w,cpu_s=u+s,peak_rss_kib=int(rss),artifacts=h,suppressed=len(marks),stages_ms=lines[0])
def check(a,b,target):
 if target:assert a['suppressed']==0 and b['suppressed']==1 and a['artifacts']['color.json']==b['artifacts']['color.json'] and a['artifacts']['diagnostics.json']==b['artifacts']['diagnostics.json']
 else:assert a['artifacts']==b['artifacts']
def main():
 p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('candidate',type=Path);p.add_argument('out',type=Path);p.add_argument('fixtures',type=Path,nargs='+');a=p.parse_args();base=a.base.resolve();cand=a.candidate.resolve();assert sha(base)=='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59';out=a.out.resolve();out.mkdir();result={}
 for src in map(Path.resolve,a.fixtures):
  assert src.stem in PINS and sha(src)==PINS[src.stem];target=src.stem=='rvt-holdout-2026';pairs=[];bins={'A':base,'B':cand};records={}
  for i,order in enumerate(['AB','BA','AB','BA','AB'] if target else ['AB','BA','AB']):
   records={k:run(bins[k],src,out/src.stem/str(i)/k) for k in order};check(records['A'],records['B'],target);pairs.append({'order':order,'warmup':i==0,**records});print(src.stem,i,records['A']['wall_s'],records['B']['wall_s'],flush=True)
  med={}
  for k in ['wall_s','cpu_s','peak_rss_kib']:
   x=statistics.median(p['A'][k] for p in pairs[1:]);y=statistics.median(p['B'][k] for p in pairs[1:]);med[k]={'baseline':x,'candidate':y,'relative_change':(y/x-1)}
  med['takeoff_stage_ms']={k:statistics.median(p[k]['stages_ms']['build_takeoff_report'] for p in pairs[1:]) for k in ['A','B']}
  result[src.stem]={'source_sha':sha(src),'pairs':pairs,'measured_medians':med};(out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
