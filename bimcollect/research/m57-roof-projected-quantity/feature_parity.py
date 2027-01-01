#!/usr/bin/env python3
"""Re-run exact ordinary CLI flags on feature build and compare proven normal hashes."""
import argparse,json,pathlib,sys
from regress_roof import run,sha

def main():
    p=argparse.ArgumentParser();p.add_argument('feature',type=pathlib.Path);p.add_argument('normal_results',type=pathlib.Path);p.add_argument('out',type=pathlib.Path);p.add_argument('cases',nargs='+',help='one source-path=off|on per case');a=p.parse_args();out=a.out.resolve();data=json.loads(a.normal_results.read_text());result={}
    for case in a.cases:
        name,mode=case.rsplit('=',1);s=pathlib.Path(name).resolve();key=f'{s.stem}-{mode}';assert mode in ('off','on');expect=data['cases'][key];assert sha(s)==expect['source_sha256'];actual=run(a.feature.resolve(),s,out/key,[] if mode=='off' else ['--recover-quantities']);assert actual==expect['new_artifact_sha256'],key;result[key]={'source_sha256':sha(s),'four_artifact_sha256':actual};print(key,'exact')
    print(json.dumps({'feature_binary_sha256':sha(a.feature),'normal_binary_sha256':data['candidate_sha256'],'actual_feature_cases':len(result),'exact_artifact_matches':4*len(result),'cases':result},indent=2));(out/'results.json').write_text(json.dumps({'feature_binary_sha256':sha(a.feature),'normal_binary_sha256':data['candidate_sha256'],'actual_feature_cases':len(result),'exact_artifact_matches':4*len(result),'cases':result},indent=2)+'\n')
if __name__=='__main__':main()
