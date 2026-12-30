#!/usr/bin/env python3
"""Aggregate independently raw-proved source scope across native detail levels."""
import argparse
import json
from pathlib import Path
from audit_m19_complete_body import read,scope_rows,require
from audit_m18_hermite_reference import PINS,digest

def audit(root):
    out={}
    for model,pin in PINS.items():
        runs=[]
        for d in (1,2,3):
            path=root/f"{model}-d{d}.jsonl"
            h,s,c=scope_rows(read(path),pin)
            require(h["detail"]==d,"incorrect source detail")
            runs.append((s,c))
        require(runs[0]==runs[1]==runs[2],"visible source scope changes by detail")
        s,c=runs[0]
        out[model]={"source_rvt_sha256":pin["rvt"],"selected_roots":len(s),
                    "selected_carrier_occurrences":sum(map(len,c.values())),
                    "distinct_owner_carriers":len({k for cs in c.values() for k in cs}),
                    "source_face_occurrences":sum(r["face_count"] for cs in c.values() for r in cs.values()),
                    "physically_empty_carrier_occurrences":sum(r["exact_empty_vectors"] is True for cs in c.values() for r in cs.values()),
                    "detail_1_2_3_exact_same_visible_source_scope":True,
                    "source_scope_probe_output_sha256":{str(d):digest(root/f"{model}-d{d}.jsonl") for d in (1,2,3)}}
    return {"schema_version":1,"two_public_models":out,"raw_pointer_scope_and_empty_vectors_proved":True,
            "complete_source_body_mesh_certified":False,"geometry_or_quantity_changes":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source_scope_directory",type=Path)
    print(json.dumps(audit(p.parse_args().source_scope_directory),indent=2,sort_keys=True))
if __name__=="__main__":main()
