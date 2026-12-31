#!/usr/bin/env python3
"""Bounded reproduction of the one M21 ordinary public HVAC baseline.
No remote access, no output publication, no native review mode.
"""
import argparse, hashlib, json, os, resource, signal, subprocess, time
from pathlib import Path

PIN_RVT = '7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba'
PIN_BIN = '0976be67ce3009a6a776f114096aaa801b5ea0bf86c5f27b1a60e5075a0bf323'
MEMORY_CAP = int(5.5 * 1024**3)
FILE_CAP = 1024**3
TIMEOUT = 180

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()

def limits():
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_CAP, MEMORY_CAP))
    resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_CAP, FILE_CAP))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rvt', type=Path); parser.add_argument('binary', type=Path)
    parser.add_argument('fresh_output_dir', type=Path)
    a = parser.parse_args()
    src, binary = a.rvt.resolve(strict=True), a.binary.resolve(strict=True)
    assert sha(src) == PIN_RVT and sha(binary) == PIN_BIN
    output = a.fresh_output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    argv = [str(binary), str(src), '-o', 'model.ifc', '--mode', 'geometry',
            '--revit-property-sets', '--diagnostics', 'diagnostics.json',
            '--takeoff-report', 'takeoff.json', '--color-report', 'colors.json',
            '--element-provenance', '--export-decisions', '--recover-quantities']
    env = {k:v for k,v in os.environ.items() if not k.startswith('RVT_')}
    env['SOURCE_DATE_EPOCH'] = '946684800'
    start=time.monotonic();before=resource.getrusage(resource.RUSAGE_CHILDREN)
    with (output/'run.log').open('wb') as out,(output/'run.err').open('wb') as err:
        p=subprocess.Popen(argv,stdout=out,stderr=err,cwd=output,env=env,
                           preexec_fn=limits,start_new_session=True)
        try: status=p.wait(timeout=TIMEOUT);timed=False
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL); status=p.wait();timed=True
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    report={'exit_code':status,'wall_seconds_shared':time.monotonic()-start,
            'user_seconds':after.ru_utime-before.ru_utime,
            'system_seconds':after.ru_stime-before.ru_stime,
            'peak_rss_kib':after.ru_maxrss,'timeout_seconds':TIMEOUT,
            'timed_out':timed,'limit_address_bytes':MEMORY_CAP,
            'limit_file_bytes':FILE_CAP,'source_date_epoch':946684800}
    (output/'run-meta.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
    return 0 if status==0 else 2

if __name__=='__main__': raise SystemExit(main())
