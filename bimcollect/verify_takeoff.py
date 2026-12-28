#!/usr/bin/env python3
"""Compare a takeoff sidecar against a native Revit IFC and unchanged baseline.

Run with IfcOpenShell 0.9.0.post1. An alternative matching the reference is
reported as a candidate hit, not promoted to an authoritative quantity.
"""
import argparse
import collections
import json
import math
import ifcopenshell
from ifcopenshell.util.element import get_psets
from ifcopenshell.util.unit import calculate_unit_scale


def elements(model):
    # Roof/slab decomposition may differ even with the same Revit Tag.
    return {x.GlobalId: x for x in model.by_type('IfcElement') if not x.is_a('IfcOpeningElement')}


def quantities(element, scales):
    values = {}
    for pset, props in get_psets(element, qtos_only=True).items():
        for field, value in props.items():
            if field == 'id' or not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            dim = ('AREAUNIT' if 'Area' in field else 'VOLUMEUNIT' if 'Volume' in field else
                   'LENGTHUNIT' if field in ('Width','Height','Length','Depth','Thickness','Perimeter') else None)
            if dim:
                values[pset, field] = value * scales[dim]
    return values


def by_field(q):
    return {key[1]: val for key,val in q.items()}


def close(a, b):
    return math.isclose(a, b, rel_tol=0.01, abs_tol=1e-5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline')
    parser.add_argument('candidate')
    parser.add_argument('reference')
    parser.add_argument('sidecar')
    args = parser.parse_args()
    models = [ifcopenshell.open(x) for x in (args.baseline,args.candidate,args.reference)]
    base, cand, ref = [elements(x) for x in models]
    scales = [{n:calculate_unit_scale(f,n) for n in ('LENGTHUNIT','AREAUNIT','VOLUMEUNIT')} for f in models]
    assert set(base) == set(cand), 'Element identity regression'
    for guid in base:
        assert base[guid].is_a() == cand[guid].is_a(), f'Class change {guid}'
        left, right = quantities(base[guid],scales[0]), quantities(cand[guid],scales[1])
        assert left.keys() == right.keys(), f'Unexpected IFC quantity coverage change {guid}'
        assert all(math.isclose(left[k],right[k],rel_tol=1e-7,abs_tol=1e-7) for k in left), f'Unexpected IFC Qto value change {guid}'
    report = json.load(open(args.sidecar,encoding='utf8'))
    assert report['schema_version'] == 1
    summaries = collections.defaultdict(collections.Counter)
    for row in report['elements']:
        guid = row['ifc_global_id']
        if guid is None:
            continue
        assert guid in cand, f'Report includes non-exported GUID {guid}'
        candidate_values = by_field(quantities(cand[guid],scales[1]))
        for name,data in row['quantities'].items():
            if name in candidate_values:
                assert close(data['value'],candidate_values[name]), f'Report quantity mismatch {guid}:{name}'
        for alt in row['review_alternatives']:
            assert alt['review_required'], 'Unreviewed alternative'
            assert alt['candidate_for'] in row['missing_fields'], 'Alternative overrides existing quantity'
            assert alt['quantity']['value'] > 0 and math.isfinite(alt['quantity']['value'])
            if guid not in ref:
                continue
            reference_values = by_field(quantities(ref[guid],scales[2]))
            target = alt['candidate_for']
            if target not in reference_values:
                continue
            group = summaries[(row['ifc_class'],alt['name'])]
            group['comparable'] += 1
            group['within_1pct'] += close(alt['quantity']['value'],reference_values[target])
    print(json.dumps({'elements_unchanged':len(base),'coverage_by_class':report['coverage_by_class'], 'review_alternatives_vs_reference':[{'class':k[0],'alternative':k[1],**v} for k,v in sorted(summaries.items())]},indent=2))

if __name__ == '__main__':
    main()
