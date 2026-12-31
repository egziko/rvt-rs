#!/usr/bin/env python3
"""Opt-in quiet-host paired benchmark for isolated public M25 experiments.

No real conversion without --confirm-quiet, completed M24 feature and normal
gates, explicit validated binary SHA, and selected fixture(s). Never benchmarks
private models, combines optimization switches, nor promotes a candidate.
"""
from pathlib import Path
import argparse, hashlib, json, os, resource, shutil, signal, statistics, subprocess, sys, time
ARTIFACTS=("model.ifc","diagnostics.json","takeoff.json","colors.json")
EPOCH="946684800"; BASE="8e75d77d49ed0734b1266f8931607fa9459d9437194b40d5f1837ed01b2cefaa"
GIB=1024**3
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def read(p): return json.loads(p.read_text())
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def sha(p): return digest(Path(p))
def limits():
    resource.setrlimit(resource.RLIMIT_AS,(4*GIB,)*2)
    resource.setrlimit(resource.RLIMIT_FSIZE,(512*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU,(300,300))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def timeout(*_): raise TimeoutError("child wall timeout")
def child(argv,d,env,wall=300):
    d.mkdir(mode=0o700,exist_ok=False)
    require(shutil.disk_usage(d).free>=int(1.25*GIB),"insufficient free disk")
    with (d/'cli.log').open('xb') as log:
        start=time.monotonic_ns()
        p=subprocess.Popen(argv,cwd=d,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,preexec_fn=limits)
        old=signal.signal(signal.SIGALRM,timeout); signal.setitimer(signal.ITIMER_REAL,wall)
        try:
            _,status,usage=os.wait4(p.pid,0)
            p.returncode=os.waitstatus_to_exitcode(status)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
            if p.returncode is None:
                try: os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                _,status,_=os.wait4(p.pid,0); p.returncode=os.waitstatus_to_exitcode(status)
        elapsed=(time.monotonic_ns()-start)/1e9
    require(p.returncode==0,f"converter exit {p.returncode}; retain local outputs")
    files={n:d/n for n in ARTIFACTS}
    require(all(f.is_file() and f.stat().st_size>0 for f in files.values()),"missing/empty artifact")
    profile=None
    for line in (d/'cli.log').read_text(errors='replace').splitlines():
        if line.startswith("rvt-ifc-profile: "):
            require(profile is None,"duplicate profile")
            profile=json.loads(line.split(": ",1)[1])
    require(profile is not None,"profile missing")
    return dict(wall_seconds=elapsed,user_seconds=usage.ru_utime,system_seconds=usage.ru_stime,
                cpu_seconds=usage.ru_utime+usage.ru_stime,peak_rss_kib=usage.ru_maxrss,
                artifact_sizes={n:f.stat().st_size for n,f in files.items()},
                artifact_hashes={n:digest(f) for n,f in files.items()},stages_ms=profile)
def cmd(bin,source,case):
    argv=[str(bin),str(source),"-o","model.ifc","--mode","geometry"]
    if case['properties']:argv+=["--revit-property-sets"]
    argv+=["--diagnostics","diagnostics.json","--takeoff-report","takeoff.json","--color-report","colors.json","--element-provenance","--export-decisions","--profile-timings"]
    if case["recovery"]:argv+=["--recover-quantities"]
    if case["placement"]:argv+=["--revit-set-placement"]
    return argv
def safe_delete(d):
    # Fresh output folder, exactly named generated successful artifacts only.
    # Logs and aggregates retained; no source, original binaries or failures removed.
    for n in ARTIFACTS:(d/n).unlink()
def med(values):return statistics.median(values)
def summary(pairs):
    result={}
    for metric in ("wall_seconds","cpu_seconds","peak_rss_kib"):
        av=[x['A'][metric] for x in pairs];bv=[x['B'][metric] for x in pairs]
        paired=[100*(b/a-1) for a,b in zip(av,bv)]
        result[metric]=dict(baseline_median=med(av),candidate_median=med(bv),
            pair_change_percent=paired,median_paired_change_percent=med(paired),
            baseline_range=[min(av),max(av)],candidate_range=[min(bv),max(bv)])
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,default=Path('.'));p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--baseline-bin',type=Path,required=True);p.add_argument('--candidate-bin',type=Path,required=True)
    p.add_argument('--candidate-sha256',required=True);p.add_argument('--feature-report',type=Path,required=True);p.add_argument('--normal-report',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--case',action='append',required=True)
    p.add_argument('--pairs',type=int,choices=(2,4,6),default=2)
    p.add_argument('--candidate-first',action='store_true');p.add_argument('--confirm-quiet',action='store_true')
    a=p.parse_args()
    require(sys.platform.startswith('linux'),"Linux per-child wait4 required")
    if not a.confirm_quiet:
        print(json.dumps({"status":"skipped","reason":"quiet host not confirmed; no conversion started"}))
        return 0
    f=read(a.feature_report); n=read(a.normal_report)
    require(f['complete'] and not f['errors'] and f['candidate_binary_sha256']==BASE and f['matched_positive_cases']==26 and f['exact_artifact_total']==104,"M24 final feature gate incomplete")
    require(n['complete'] and not n['errors'] and n['m24_v2_feature_binary_sha256']==BASE and n['matched_positive_cases']==29 and n['exact_artifact_total']==116 and n['m24_v2_feature_regression_sha256']==digest(a.feature_report),"M24 normal gate incomplete")
    manifest=read(a.manifest);require(manifest['baseline_feature_binary_sha256']==BASE and str(manifest['epoch'])==EPOCH,"manifest baseline mismatch")
    cases={x['case']:x for x in manifest['cases']}
    require(len(a.case)==len(set(a.case)) and all(c in cases for c in a.case),"unknown/duplicate case")
    a.out=a.out.resolve();a.out.mkdir(mode=0o700,exist_ok=False)
    bins={}
    for label,path,pin in [('A',a.baseline_bin,BASE),('B',a.candidate_bin,a.candidate_sha256)]:
        path=path.resolve();require(digest(path)==pin,"binary digest mismatch")
        dst=a.out/f'{label}-binary';shutil.copy2(path,dst)
        require(digest(dst)==pin and digest(path)==pin,"binary drift")
        bins[label]=(dst,pin)
    require(BASE!=a.candidate_sha256,"A and B binaries must differ")
    # Keep all supplied native deployment flags fixed, remove ambient RVT research switches.
    env={k:v for k,v in os.environ.items() if not k.startswith('RVT_')}
    env['SOURCE_DATE_EPOCH']=EPOCH
    result=dict(schema=1,status='running',feature_gate_sha256=digest(a.feature_report),normal_gate_sha256=digest(a.normal_report),manifest_sha256=digest(a.manifest),baseline_sha256=BASE,candidate_sha256=a.candidate_sha256,source_date_epoch=int(EPOCH),cpu_affinity_count=len(os.sched_getaffinity(0)),pairs=a.pairs,case_results=[],timing_claim='paired local estimate only; no production p95 or arbitrary model claim')
    def save():
        t=a.out/'summary.tmp';t.write_text(json.dumps(result,indent=2)+'\n');t.replace(a.out/'summary.json')
    save()
    try:
      for name in a.case:
        case=cases[name]; source=(a.workspace/case['source']).resolve()
        require(digest(source)==case['source_sha256'],f"{name} source drift")
        caseout=a.out/name;caseout.mkdir(mode=0o700)
        expected=case['expected_hashes']
        row=dict(case=name,source_sha256=case['source_sha256'],flags={k:case[k] for k in ('properties','recovery','placement')},pairs=[],warmup={},expected_hashes=expected)
        result['case_results'].append(row); save()
        def run(label,suffix):
            binary,pin=bins[label];require(digest(binary)==pin and digest(source)==case['source_sha256'],"input drift")
            folder=caseout/suffix
            value=child(cmd(binary,source,case),folder,env)
            require(digest(binary)==pin and digest(source)==case['source_sha256'],"input changed during run")
            # Do not remove if malformed or differing.
            return value,folder
        # First A warm-up establishes a unique new-option baseline if absent.
        for label in ('A','B'):
            x,d=run(label,'warmup-'+label)
            if expected is None: expected=x['artifact_hashes'];row['expected_hashes']=expected
            row['warmup'][label]=x;save()
            require(x['artifact_hashes']==expected,f"{name} warmup artifact mismatch")
            safe_delete(d)
        for i in range(a.pairs):
            pair={};order=['A','B'] if (i+int(a.candidate_first))%2==0 else ['B','A']
            pair['order']=order;row['pairs'].append(pair)
            for label in order:
                x,d=run(label,f'{i:02}-{label}');pair[label]=x;save()
                require(x['artifact_hashes']==expected,f"{name} measured artifact mismatch")
                safe_delete(d)
            print(name,i+1,order,round(pair['A']['wall_seconds'],3),round(pair['B']['wall_seconds'],3),flush=True)
        row['metrics']=summary(row['pairs']);row['all_artifacts_exact']=True;save()
      result['status']='complete';save()
      return 0
    except BaseException as exc:
      result['status']='failed';result['error_class']=type(exc).__name__;save();raise
if __name__=='__main__':raise SystemExit(main())
