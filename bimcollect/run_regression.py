#!/usr/bin/env python3
"""Run a local, single-pair regression; never uploads models or reports."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidate-bin', type=Path, required=True)
    ap.add_argument('--baseline-bin', type=Path)
    ap.add_argument('--baseline-ifc', type=Path)
    ap.add_argument('--rvt', type=Path, required=True)
    ap.add_argument('--reference-ifc', type=Path, required=True)
    ap.add_argument('--out-dir', type=Path, required=True)
    args = ap.parse_args()
    if bool(args.baseline_bin) == bool(args.baseline_ifc):
        ap.error('Choose exactly one baseline executable or existing baseline IFC')
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    flags = ['--revit-property-sets', '--mode', 'geometry']
    def convert(binary, target, extra):
        started = time.monotonic()
        with (out / (target.stem + '.log')).open('w', encoding='utf8') as log:
            subprocess.run([str(binary.resolve()), str(args.rvt.resolve()), '-o', str(target), *flags, *extra],
                           check=True, stdout=log, stderr=subprocess.STDOUT)
        return time.monotonic() - started
    baseline = args.baseline_ifc
    timing = {}
    if args.baseline_bin:
        baseline = out / 'baseline.ifc'
        timing['baseline_seconds'] = convert(args.baseline_bin, baseline, [])
    candidate, report = out / 'candidate.ifc', out / 'takeoff.json'
    timing['candidate_seconds'] = convert(args.candidate_bin, candidate, ['--takeoff-report', str(report)])
    verifier = Path(__file__).with_name('verify_takeoff.py')
    result = subprocess.run([sys.executable, str(verifier), str(baseline.resolve()), str(candidate),
                             str(args.reference_ifc.resolve()), str(report)], check=True,
                            stdout=subprocess.PIPE, text=True)
    summary = json.loads(result.stdout)
    summary['timing'] = timing
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf8')
    print(json.dumps(summary, indent=2))

if __name__ == '__main__':
    main()
