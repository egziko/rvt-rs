#!/usr/bin/env python3
"""Compare M20's f64 simple-polygon predicate against M19 GEOS endpoint choices.

Emulates only numerical polygon validity for identical M19 source trims,
not the complete Rust surface evaluation or mesh. Inputs are local raw
public fixture witness JSONL; outputs aggregate counts only.
"""
import argparse
import collections
import json
import numpy as np
from shapely.geometry import Polygon as Geo
import recover_m19_uv as m

class FloatPolygon:
    def __init__(self, ring):
        self.r = np.asarray(ring, float)

    @property
    def is_valid(self):
        r = self.r
        n = len(r)
        if n < 3:
            return False
        z = np.roll(r, -1, axis=0)
        area = np.sum(r[:, 0] * z[:, 1] - r[:, 1] * z[:, 0])
        if not np.isfinite(area) or area == 0:
            return False
        i, j = np.triu_indices(n, 2)
        mask = ~((i == 0) & (j == n - 1))
        i, j = i[mask], j[mask]
        a, b, c, d = r[i], z[i], r[j], z[j]
        def cross(p, q, s):
            return (q[:, 0] - p[:, 0]) * (s[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (s[:, 0] - p[:, 0])
        def on(p, q, s, orient):
            return ((orient == 0) & np.all((s >= np.minimum(p, q)) & (s <= np.maximum(p, q)), axis=1))
        o, p, q, s = cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b)
        hit = ((np.sign(o) != np.sign(p)) & (np.sign(q) != np.sign(s)) & (o != 0) & (p != 0) & (q != 0) & (s != 0)) | on(a, b, c, o) | on(a, b, d, p) | on(c, d, a, q) | on(c, d, b, s)
        return not hit.any()


def audit(raw):
    with open(raw) as f:
        rows = [json.loads(x) for x in f if x.strip()]
    topology = m.validate_raw(rows)
    eligible, _ = m.validate_continuations(rows)
    m.refine_measured_plane_intersections(rows)
    m.refine_measured_revolution_intersections(rows)
    counts = collections.Counter()
    for r in rows:
        if r['kind'] != 'raw_face' or r['carrier'] not in (384, 417) or (r['carrier'], r['face']) == (384, 653):
            continue  # exact pole face has its separate native proof
        surf = m.Surface(r, (r['owner'], r['carrier'], r['face']) in eligible)
        for lp in r['loops']:
            try:
                m.Polygon = FloatPolygon
                a, _, _ = m.orient_ring(lp, surf)
            except ValueError:
                counts['float_choice_refused'] += 1
                continue
            finally:
                m.Polygon = Geo
            b, _, _ = m.orient_ring(lp, surf)
            if np.array_equal(a, b):
                counts['exact_choice'] += 1
            elif Geo(a).is_valid:
                counts['different_valid_choice'] += 1
            else:
                counts['different_invalid_choice'] += 1
    return {'source_sha': rows[0]['file_sha'], 'topology_unique_faces': topology['unique_native_faces'],
            'native_loop_comparisons': sum(counts.values()), 'results': dict(counts),
            'scope': 'M19 exact refined UV data; emulation only, not executed Rust'}

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', nargs='+')
    a = p.parse_args()
    results = [audit(r) for r in a.raw]
    assert all(r['results'] == {'exact_choice': r['native_loop_comparisons']} for r in results), 'nonidentical polygon choice'
    print(json.dumps({'models': results, 'native_loop_comparisons': sum(r['native_loop_comparisons'] for r in results),
                      'same_original_endpoint_choices': True, 'actual_rust_verified': False}, indent=2, sort_keys=True))
