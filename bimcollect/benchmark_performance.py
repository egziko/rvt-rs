#!/usr/bin/env python3
"""Offline repeatable Linux CLI benchmark; verifies byte-identical artifacts.

Run the baseline and candidate alternately, one fresh process at a time.
Use the same Rust compiler, profile and feature set for both. Inputs and
artifacts stay local; write only timing, size, RSS and digest summaries.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def run(binary, source, folder, takeoff, timings):
    folder.mkdir(parents=True, exist_ok=False)
    ifc = folder / 'model.ifc'
    report = folder / 'takeoff.json'
    diagnostics = folder / 'diagnostics.json'
    command = [str(binary), str(source), '-o', str(ifc), '--mode', 'geometry',
               '--revit-property-sets', '--diagnostics', str(diagnostics)]
    if timings:
        command.append('--profile-timings')
    if takeoff:
        command += ['--takeoff-report', str(report)]
    env = dict(os.environ, SOURCE_DATE_EPOCH='946684800')
    start = time.monotonic()
    with (folder / 'cli.log').open('wb') as log:
        with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        seconds = time.monotonic() - start
    if proc.returncode:
        raise RuntimeError(f'CLI exited {proc.returncode}; inspect {folder / "cli.log"}')
    profile = None
    for line in (folder / 'cli.log').read_text(encoding='utf8', errors='replace').splitlines():
        if line.startswith('rvt-ifc-profile: '):
            profile = json.loads(line.split(': ', 1)[1])
    if timings and profile is None:
        raise RuntimeError('Timing profile missing')
    return {'seconds': seconds, 'cpu_seconds': usage.ru_utime + usage.ru_stime,
            'peak_rss_kib': usage.ru_maxrss, 'ifc_bytes': ifc.stat().st_size,
            'ifc_sha256': digest(ifc), 'diagnostics_sha256': digest(diagnostics), 'takeoff_sha256': digest(report) if takeoff else None,
            'stages_ms': profile}

def main():
    if not hasattr(os, 'wait4') or not sys.platform.startswith('linux'):
        raise SystemExit('Run on Linux (wait4 peak RSS is in KiB)')
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline-bin', type=Path, required=True)
    ap.add_argument('--candidate-bin', type=Path)
    ap.add_argument('--out-dir', type=Path, required=True)
    ap.add_argument('--repeat', type=int, default=3)
    ap.add_argument('--candidate-first', action='store_true', help='Reverse the first A/B order')
    ap.add_argument('--takeoff', action='store_true')
    ap.add_argument('--no-timings', action='store_true')
    ap.add_argument('rvt', type=Path, nargs='+')
    args = ap.parse_args()
    if args.repeat < 1:
        ap.error('--repeat must be positive')
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    base = args.baseline_bin.resolve()
    candidate = args.candidate_bin.resolve() if args.candidate_bin else None
    result = []
    for number, model in enumerate(args.rvt):
        source = model.resolve()
        samples = {'baseline': [], 'candidate': []}
        for i in range(args.repeat):
            choices = [('baseline', base)]
            if candidate:
                choices.append(('candidate', candidate))
                if (i + int(args.candidate_first)) % 2:
                    choices.reverse()
            for label, binary in choices:
                record = run(binary, source, out / str(number) / f'{i}-{label}', args.takeoff, not args.no_timings)
                samples[label].append(record)
                print(f'{source.name} {i+1}/{args.repeat} {label}: {record["seconds"]:.3f} s; {record["peak_rss_kib"]} KiB', flush=True)
        all_samples = samples['baseline'] + samples['candidate']
        assert len({s['ifc_sha256'] for s in all_samples}) == 1, 'IFC artifact changed'
        assert len({s['diagnostics_sha256'] for s in all_samples}) == 1, 'diagnostics changed'
        assert len({s['takeoff_sha256'] for s in all_samples}) == 1, 'takeoff artifact changed'
        medians = {label: {key: statistics.median(r[key] for r in rows)
                           for key in ('seconds','cpu_seconds','peak_rss_kib')}
                   for label, rows in samples.items() if rows}
        for label, rows in samples.items():
            if rows and rows[0]['stages_ms']:
                medians[label]['stages_ms'] = {key: statistics.median(r['stages_ms'][key] for r in rows)
                                               for key in rows[0]['stages_ms']}
        row = {'fixture': source.name, 'rvt_bytes': source.stat().st_size, 'rvt_sha256': digest(source),
               'samples': samples, 'median': medians, 'byte_identical': True}
        if candidate:
            row['speedup_percent'] = 100 * (1 - medians['candidate']['seconds'] / medians['baseline']['seconds'])
            row['rss_reduction_percent'] = 100 * (1 - medians['candidate']['peak_rss_kib'] / medians['baseline']['peak_rss_kib'])
        result.append(row)
        (out / 'summary.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    print(f'Completed {len(result)} fixture(s); summary at {out / "summary.json"}')

if __name__ == '__main__':
    main()
