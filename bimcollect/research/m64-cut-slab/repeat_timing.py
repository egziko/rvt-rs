"""Repeat four measured quiet AB/BA pairs for the modern non-target source."""
import argparse,json,statistics
from pathlib import Path
from overhead import run,check,sha,PINS

def main():
 p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('candidate',type=Path);p.add_argument('out',type=Path);p.add_argument('fixture',type=Path);a=p.parse_args();base,cand,out,src=map(Path.resolve,(a.base,a.candidate,a.out,a.fixture));assert sha(base)=='4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59' and src.stem=='VillaSavoye' and sha(src)==PINS[src.stem];out.mkdir();pairs=[]
 for i,order in enumerate(['AB','BA','AB','BA','AB']):
  records={k:run({'A':base,'B':cand}[k],src,out/str(i)/k) for k in order};check(records['A'],records['B'],False);pairs.append({'order':order,'warmup':i==0,**records});print(i,records['A']['wall_s'],records['B']['wall_s'],flush=True)
 med={}
 for k in ['wall_s','cpu_s','peak_rss_kib']:
  x=statistics.median(p['A'][k] for p in pairs[1:]);y=statistics.median(p['B'][k] for p in pairs[1:]);med[k]={'baseline':x,'candidate':y,'relative_change':y/x-1}
 med['takeoff_stage_ms']={k:statistics.median(p[k]['stages_ms']['build_takeoff_report'] for p in pairs[1:]) for k in ['A','B']};result={'source_sha':sha(src),'pairs':pairs,'measured_medians':med};(out/'RESULTS.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(med,indent=2))
if __name__=='__main__':main()
