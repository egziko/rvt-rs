#!/usr/bin/env python3
"""Actual feature/default output parity at the exact qualified normal pin."""
import argparse,json
from pathlib import Path
from regress import run,sha

def main():
 p=argparse.ArgumentParser();p.add_argument('normal',type=Path);p.add_argument('feature',type=Path);p.add_argument('result',type=Path);p.add_argument('out',type=Path);p.add_argument('fixtures',type=Path,nargs='+');a=p.parse_args();normal=a.normal.resolve();feature=a.feature.resolve();result=json.loads(a.result.read_text());assert sha(normal)==result['candidate_sha'];out=a.out.resolve();out.mkdir();fixtures={x.stem:x.resolve() for x in a.fixtures};cases={}
 for name,mode in [('11_RoofByExtrusion','off'),('11_RoofByExtrusion','on'),('rvt-holdout-office-2024','off'),('rvt-holdout-office-2024','on'),('12_Rooms_Door_Windows','on'),('ARK_NordicLCA_Office_Terrain_Concrete_BuildingPermit','on'),('ARK_NordicLCA_Housing_Terrain-Concrete_BuildingPermit','on'),('VillaSavoye','off'),('VillaSavoye','on'),('rvt-holdout-2026','on'),('rvt-holdout-office-2027','on')]:
  key=name+'-'+mode;f=fixtures[name];pin=result['cases'][key];assert sha(f)==pin['source_sha256'];r=run(feature,f,out/key,['--recover-quantities'] if mode=='on' else []);assert r['hashes']==pin['new_artifact_sha256'],key;cases[key]=r['hashes'];print(key,'exact',flush=True)
 # Actual production flags, including property extraction, independently
 # exercise feature and normal candidate outputs on the positive source.
 f=fixtures['VillaSavoye'];flags=['--revit-property-sets','--recover-quantities'];x=run(normal,f,out/'worker-flag-normal',flags,epoch='946684800');y=run(feature,f,out/'worker-flag-feature',flags,epoch='946684800');assert x==y;cases['VillaSavoye-worker-flags']=x['hashes'];
 f=fixtures['rvt-holdout-2026'];x=run(normal,f,out/'target-worker-flag-normal',flags,epoch='946684800');y=run(feature,f,out/'target-worker-flag-feature',flags,epoch='946684800');assert x==y;cases['rvt-holdout-2026-worker-flags']=x['hashes'];
 (out/'RESULTS.json').write_text(json.dumps({'normal_sha':sha(normal),'feature_sha':sha(feature),'actual_feature_cases':len(cases),'actual_artifact_hashes':len(cases)*4,'cases':cases},indent=2)+'\n')
if __name__=='__main__':main()
