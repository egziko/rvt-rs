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
    rows = [x for x in model.by_type('IfcElement') if not x.is_a('IfcOpeningElement')]
    result = {x.GlobalId: x for x in rows}
    assert len(result) == len(rows), 'Duplicate IFC GlobalId'
    return result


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
    assert report['schema_version'] in (1, 2)
    summaries = collections.defaultdict(collections.Counter)
    union = collections.defaultdict(collections.Counter)
    observed_coverage = collections.defaultdict(collections.Counter)
    seen = set()
    warnings = collections.Counter()
    expected_units = {'Length':'m','Width':'m','Height':'m','Depth':'m',
                      'Thickness':'m','Perimeter':'m'}
    def unit_for(name):
        if 'Area' in name: return 'm2'
        if 'Volume' in name: return 'm3'
        return expected_units.get(name)

    for row in report['elements']:
        guid = row['ifc_global_id']
        klass = row['ifc_class']
        missing = set(row['missing_fields'])
        alternatives = row['review_alternatives']
        targets = {a['candidate_for'] for a in alternatives}
        counts = observed_coverage[klass]
        counts['elements'] += 1
        counts['missing_fields'] += len(missing)
        counts['missing_fields_with_review_alternative'] += len(missing & targets)
        for d in row.get('diagnostics', {}).values():
            assert d['value'] > 0 and math.isfinite(d['value'])
        warnings['diagnostic_observations'] += len(row.get('diagnostics', {}))
        if report['schema_version'] == 2:
            assert not any(a['name'] in row['diagnostics'] for a in alternatives)
            conflicts = set()
            for field in targets:
                v = [a['quantity']['value'] for a in alternatives if a['candidate_for'] == field]
                if max(v)-min(v) > max(0.01*max(v),1e-5): conflicts.add(field)
            assert conflicts == set(row['conflicting_fields'])
            warnings['conflicting_fields'] += len(conflicts)
        if guid is None:
            warnings['missing_report_guid'] += 1
            continue
        assert guid not in seen, f'Duplicate report GUID {guid}'
        seen.add(guid)
        assert guid in cand, f'Report includes non-exported GUID {guid}'
        candidate_values = by_field(quantities(cand[guid],scales[1]))
        for name,data in row['quantities'].items():
            if name in candidate_values:
                assert close(data['value'],candidate_values[name]), f'Report quantity mismatch {guid}:{name}'
        assert cand[guid].is_a().upper() == klass, f'Report IFC class mismatch {guid}'
        hits = collections.defaultdict(list)
        reference_values = {}
        if guid in ref and ref[guid].is_a().upper() == klass:
            reference_values = by_field(quantities(ref[guid],scales[2]))
        elif guid in ref:
            warnings['reference_class_mismatch'] += 1
        for alt in alternatives:
            assert alt['review_required'], 'Unreviewed alternative'
            assert alt['candidate_for'] in row['missing_fields'], 'Alternative overrides existing quantity'
            assert alt['quantity']['value'] > 0 and math.isfinite(alt['quantity']['value'])
            assert alt['quantity']['unit'] == unit_for(alt['candidate_for'])
            target = alt['candidate_for']
            if target not in reference_values:
                continue
            group = summaries[(row['ifc_class'],alt['name'])]
            group['comparable'] += 1
            hit = close(alt['quantity']['value'],reference_values[target])
            group['within_1pct'] += hit
            hits[target].append(hit)
        for field, matches in hits.items():
            stats = union[klass, field]
            stats['comparable_elements'] += 1
            stats['at_least_one_within_1pct'] += any(matches)
            stats['all_within_1pct'] += all(matches)
    for klass, counts in observed_coverage.items():
        for field in ('elements','missing_fields','missing_fields_with_review_alternative'):
            assert counts[field] == report['coverage_by_class'][klass][field], f'Coverage mismatch {klass}:{field}'
    print(json.dumps({'elements_unchanged':len(base),'coverage_by_class':report['coverage_by_class'],
        'review_alternatives_vs_reference':[{'class':k[0],'alternative':k[1],**v} for k,v in sorted(summaries.items())],
        'review_coverage_vs_reference':[{'class':k[0],'field':k[1],**v} for k,v in sorted(union.items())],
        'report_checks':dict(warnings)},indent=2))

if __name__ == '__main__':
    main()
