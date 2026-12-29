#!/usr/bin/env python3
"""Pinned native view catalog CLI runner; no native RVT contents are published."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
import run_m9_regression as fixtures
from verify_m9_views import read,measure,verify


def execute(binary,source,destination,args=()):
    destination.parent.mkdir(parents=True,exist_ok=True)
    logfile=destination.with_suffix('.log')
    with destination.open('w') as out,logfile.open('w') as err:
        result=subprocess.run([str(binary),str(source),*map(str,args)],stdout=out,stderr=err,env={**os.environ,'SOURCE_DATE_EPOCH':'946684800'})
    return {'returncode':result.returncode,'stdout_sha256':fixtures.digest(destination),'stderr_bytes':logfile.stat().st_size}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['prior','candidate'])
    p.add_argument('--fixture-root',type=Path,required=True);p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--historical-results',type=Path,required=True);p.add_argument('--stable-oracle',type=Path,required=True)
    p.add_argument('--binary',type=Path,required=True);p.add_argument('--jobs',type=int,default=2);p.add_argument('--names',nargs='+')
    p.add_argument('--extra-api-fixture',action='store_true');p.add_argument('--allow-membership',action='store_true');p.add_argument('--allow-turned',action='store_true')
    args=p.parse_args();args.python=None;args.allow_baseline_feature_build=True
    fixtures.configure(args)
    assert 1<=args.jobs<=2
    sources={n:fixtures.verify_pin(n)[0] for n in args.names or fixtures.HISTORIC}
    if args.extra_api_fixture:
        source=args.fixture_root.resolve()/'views-2020/model.rvt'; assert source.is_file(); sources={'views-2020-api':source,**sources}
    priority=[n for n in ('views-2020-api','office','housing','timber') if n in sources]
    sources={n:sources[n] for n in [*priority,*[n for n in sources if n not in priority]]}
    base=args.fixture_root.resolve();binary=args.binary.resolve();destination=base/(args.mode+'-views');destination.mkdir(exist_ok=True)
    statuses={};errors={}
    def process(name,source):
        d=destination; raw=d/f'{name}.json'; obs=execute(binary,source,raw)
        if args.mode=='prior':
            if obs['returncode']==0:obs['census']=measure(read(raw))
            return obs
        prior=base/'prior-views'/f'{name}.json'
        old=json.loads((base/'prior-views-results.json').read_text())['results'][name]
        assert (old['returncode']==0)==(obs['returncode']==0),f'Raw catalog outcome drift on {name}'
        assert old['stdout_sha256']==obs['stdout_sha256'], f'Raw CLI bytes changed on {name}'
        versioned=d/f'{name}.versioned.json'
        ver=execute(binary,source,versioned,['--versioned'])
        assert (ver['returncode']==0)==(obs['returncode']==0),'Versioned catalog outcome drift'
        obs['versioned']=ver
        if obs['returncode']==0:
            compare=verify(read(prior),read(raw),read(versioned),allow_membership=args.allow_membership,allow_turned=args.allow_turned)
            # File-path behavior on the sheet-rich office and synthetic API
            # control exercises the same stable path without re-decoding every
            # large RVT twice; all fixtures still exercise both raw and versioned.
            if name in ('office','views-2020-api'):
                sidecar=d/f'{name}.sidecar.json';sidecar.unlink(missing_ok=True)
                file_obs=execute(binary,source,d/f'{name}.sidecar.stdout',['--output',sidecar])
                assert file_obs['returncode']==0 and (d/f'{name}.sidecar.stdout').stat().st_size==0 and sidecar.is_file()
                assert read(sidecar)==read(versioned), 'Direct sidecar differs from versioned stdout'
                obs['file_sidecar_native_equal']=True
                sidecar_hash=fixtures.digest(sidecar);rejected=execute(binary,source,d/f'{name}.refusal.stdout',['--output',sidecar])
                assert rejected['returncode']!=0 and fixtures.digest(sidecar)==sidecar_hash,'Existing output not protected'
                obs['existing_sidecar_protected']=True
                if name=='views-2020-api':
                    # Use a throwaway public RVT, never risk a pinned input.
                    protected=d/'output-collision-test.rvt';shutil.copyfile(source,protected)
                    original_sha=fixtures.digest(protected)
                    for name2,kind in [('self','self'),('hardlink','hardlink'),('symlink','symlink')]:
                        target=protected if kind=='self' else d/f'collision-{name2}.json'
                        if kind=='hardlink':target.unlink(missing_ok=True);target.hardlink_to(protected)
                        if kind=='symlink':target.unlink(missing_ok=True);target.symlink_to(protected)
                        refusal=execute(binary,protected,d/f'collision-{name2}.stdout',['--output',target])
                        assert refusal['returncode']!=0 and fixtures.digest(protected)==original_sha,'RVT output alias not protected'
                        if kind!='self':target.unlink()
                    protected.unlink()
                    obs['input_and_aliases_protected']=True

            schema_path=args.repo.resolve()/'docs/schemas/view-catalog-v1.schema.json'
            if schema_path.is_file():
                # System Python supplies jsonschema independently of the IFC virtualenv.
                command=['python','-c','import json,sys; from jsonschema import Draft202012Validator as V; s=json.load(open(sys.argv[1])); V.check_schema(s); V(s).validate(json.load(open(sys.argv[2])))',str(schema_path),str(versioned)]
                subprocess.run(command,capture_output=True,text=True,check=True)
                obs['draft2020_schema_verified']=True
            audit_script=args.repo.resolve()/'bimcollect/sheet_relationships.py'
            if audit_script.is_file():
                checked=subprocess.run([sys.executable,str(audit_script),str(versioned)],capture_output=True,text=True,check=True)
                audit=json.loads(checked.stdout)
                (d/f'{name}.relationship-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
                obs['independent_sheet_audit_passed']=True
            obs['census']=compare
        else:
            sidecar=d/f'{name}.sidecar.json';sidecar.unlink(missing_ok=True)
            file_obs=execute(binary,source,d/f'{name}.sidecar.stdout',['--output',sidecar])
            assert file_obs['returncode']!=0 and not sidecar.exists(),'Failed catalog created an output file'
            obs['failed_read_no_sidecar']=True
        return obs
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={pool.submit(process,n,s):n for n,s in sources.items()}
        for f in as_completed(futures):
            n=futures[f]
            try:statuses[n]=f.result(); print('PASS',args.mode,n,'exit',statuses[n]['returncode'],flush=True)
            except Exception as exc:errors[n]=str(exc);print('FAIL',args.mode,n,exc,flush=True)
    # Explicitly refuse the writer-generated tracked synthetic corpus file,
    # which has no readable native view stream. A read failure is not an empty
    # successful catalog, and direct output must not be left behind.
    unsupported=args.repo.resolve()/'corpus/tier1/architectural-2024/architectural-2024.rvt'
    unsupported_raw=execute(binary,unsupported,destination/'unsupported.stdout')
    try:
        assert unsupported_raw['returncode']!=0 and (destination/'unsupported.stdout').stat().st_size==0
        if args.mode=='candidate':
            out=destination/'unsupported.sidecar.json';out.unlink(missing_ok=True)
            result=execute(binary,unsupported,destination/'unsupported-file.stdout',['--output',out]);assert result['returncode']!=0 and not out.exists()
    except Exception as exc:errors['unsupported_source']=str(exc)
    report={'binary_sha256':fixtures.digest(binary),'all_passed':not errors,'results':statuses,'errors':errors,'unsupported_source_refused':unsupported_raw['returncode']!=0}
    (base/f'{args.mode}-views-results.json').write_text(json.dumps(report,indent=2)+'\n')
    return bool(errors)
if __name__=='__main__':sys.exit(main())
