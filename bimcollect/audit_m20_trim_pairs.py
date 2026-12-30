#!/usr/bin/env python3
"""Check actual M20 native scoped evaluator reciprocal UV pair cap.

Inputs are the exact public local JSONL source probe outputs, not IFC and
not rewritten values. Emit aggregate counts only, never raw source arrays.
The proof is a discrete native sample cap, not solid closure or full mesh
validation. The separate runtime trim scope rechecks the same pair cap.
"""
import argparse,json
import numpy as np
from recover_m19_uv import validate_raw,need,JOIN_MAX_FT,FT_MM

def audit(path):
    with open(path) as f: rows=[json.loads(x) for x in f if x.strip()]
    topo=validate_raw(rows)
    faces={(r['owner'],r['carrier'],r['face']):r for r in rows if r['kind']=='raw_face'}
    pair_count=station_count=0;max_gap=0.;native_null_sides=0
    for k,r in faces.items():
        if k[1] not in (384,417):continue
        for lp in r['loops']:
            for e in lp['edges']:
                if not e['other_in_carrier']:
                    need(e['faces'][1-e['side']] is None,'not exact native null side')
                    native_null_sides+=1;continue
                if e['side'] != 0:continue
                peer=faces[k[:2]+(e['faces'][1],)]
                match=[z for l in peer['loops'] for z in l['edges'] if z['edge']==e['edge']]
                need(len(match)==1 and match[0]['side']==1,'reciprocal source side absent')
                a=np.asarray([z['point'] for z in e['rust_samples']],float)
                b=np.asarray([z['point'] for z in match[0]['rust_samples']],float)
                need(a.shape==b.shape and a.shape==(len(e['uv']),3) and np.isfinite(a).all() and np.isfinite(b).all(),'actual source pair evaluator failed')
                gap=float(np.linalg.norm(a-b,axis=1).max())
                need(gap<=JOIN_MAX_FT,'native paired station gap over runtime cap')
                pair_count+=1;station_count+=len(a);max_gap=max(max_gap,gap)
    return {'source_sha':rows[0]['file_sha'],'exact_raw_source_topology':True,
            'unique_source_faces':topo['unique_native_faces'],'paired_native_edges_in_repaired_carriers':pair_count,
            'paired_native_stations':station_count,'native_null_unpaired_sides':native_null_sides,
            'max_native_pair_gap_mm':max_gap*FT_MM,'explicit_review_cap_mm':JOIN_MAX_FT*FT_MM}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('raw',nargs='+');a=p.parse_args()
    models=[audit(x) for x in a.raw]
    print(json.dumps({'models':models,'actual_compiled_scoped_evaluation':True,
                      'paired_native_edges':sum(m['paired_native_edges_in_repaired_carriers'] for m in models),
                      'paired_native_stations':sum(m['paired_native_stations'] for m in models),
                      'max_native_pair_gap_mm':max(m['max_native_pair_gap_mm'] for m in models),
                      'all_within_explicit_review_cap':True,'solid_closure_certified':False},indent=2,sort_keys=True))
