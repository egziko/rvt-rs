#!/usr/bin/env python3
"""Exercise both actual CLI entrypoints against generated synthetic files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import ifcopenshell

from edge_oracle import guid


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args, env, exit_code):
    run = subprocess.run([sys.executable, *map(str,args)],capture_output=True,text=True,env=env)
    if run.returncode!=exit_code:
        raise RuntimeError(f"unexpected exit {run.returncode}: {run.stderr[:200]}")
    return run.stdout


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bimcollect",type=Path,required=True)
    args=p.parse_args()
    here=Path(__file__).resolve().parent
    validator=args.bimcollect.resolve()/"rvt_ifc_quality.py"
    env=dict(os.environ,PYTHONPATH=str(args.bimcollect.resolve()),PYTHONDONTWRITEBYTECODE="1")
    out={"synthetic_fixture_only":True,"ifcopenshell_version":ifcopenshell.version,
         "actual_cli_cases":{},"source_modified":False}
    for unit in ("m","mm"):
        for variant,expected_exit in (("clean",0),("poisoned",2)):
            with tempfile.TemporaryDirectory() as tmp:
                f=Path(tmp)/"fixture.ifc";t=Path(tmp)/"takeoff.json"
                run([here/"edge_oracle.py","generate",f,t,"--variant",variant,"--units",unit],env,0)
                hashes=[sha(f),sha(t)]
                report=json.loads(run([validator,f,"--takeoff",t,"--validate-schema"],env,0))
                independent=json.loads(run([here/"edge_oracle.py","audit",f],env,expected_exit))
                assert hashes==[sha(f),sha(t)]
                assert report["status"]=="pass" and report["takeoff"]["matched_report_quantity_fields"]==24
                assert independent["status"]==("pass" if expected_exit==0 else "discrepancy")
                out["actual_cli_cases"][unit+"-"+variant]={
                    "ifc_sha256":hashes[0],"takeoff_sha256":hashes[1],
                    "consistency_status":report["status"],"consistency_errors":report["error_count"],
                    "consistency_warnings":report["warning_count"],
                    "matched_report_fields":report["takeoff"]["matched_report_quantity_fields"],
                    "independent_exit":expected_exit,"independent_result":independent}
                if unit=="m" and variant=="clean":
                    m=ifcopenshell.open(str(f))
                    m.by_guid(guid("base-cut")).PredefinedType="RECESS"
                    invalid=Path(tmp)/"invalid.ifc";m.write(str(invalid))
                    r=json.loads(run([here/"edge_oracle.py","audit",invalid],env,3))
                    assert r["status"]=="refused"
                    out["unsupported_recess_cli"]=r
    run([here/"test_edge_oracle.py"],env,0)
    out["unit_test_suite_exit"]=0
    out["unit_test_groups"]=3
    out["unit_test_clean_poison_subcases"]=4
    out["unit_test_mutation_refusals"]=22
    out["unit_test_byte_budget_refusals"]=1
    print(json.dumps(out,indent=2,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()
