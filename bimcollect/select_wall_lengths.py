#!/usr/bin/env python3
"""Select a named native wall-length basis for an estimating *review* only.

This never rewrites IFC or takeoff, does not replace standard Qto Length, and
never substitutes another basis when the caller's preferred evidence is absent.
"""
import argparse
from collections import Counter
import json
import math
import re

BASES = {
    'location': ('wall_location_curve_length', 'decoded_location_curve'),
    'trimmed': ('wall_join_trimmed_length', 'decoded_join_trimmed_curve'),
}
WALL_CLASSES = {'IFCWALL', 'IFCWALLSTANDARDCASE'}
GUID = re.compile(r'^[0-3][0-9A-Za-z_$]{21}$')
TAG = re.compile(r'^[1-9][0-9]*$')


def select(data, basis):
    """Return separate review choices and refusal reasons, with SI provenance."""
    name, source = BASES[basis]
    if type(data.get('schema_version')) is not int or data['schema_version'] not in (3, 4) or not isinstance(data.get('elements'), list):
        raise ValueError('Expected takeoff schema version 3 or 4 with an elements list')
    rows = data['elements']
    tags = Counter(row.get('element_id') for row in rows)
    guids = Counter(row.get('ifc_global_id') for row in rows)
    selected = []
    refused = []
    existing = 0
    for row in rows:
        if row.get('ifc_class') not in WALL_CLASSES:
            continue
        tag, guid = row.get('element_id'), row.get('ifc_global_id')
        if 'Length' in row.get('quantities', {}):
            existing += 1
            continue
        identity = {'element_id': tag, 'ifc_global_id': guid, 'ifc_class': row['ifc_class']}
        if (not isinstance(tag, str) or not TAG.fullmatch(tag)
                or int(tag) > 4294967295 or tags[tag] != 1
                or not isinstance(guid, str) or not GUID.fullmatch(guid) or guids[guid] != 1
                or row.get('ifc_global_id_source') != 'revit_or_revit_derived_guid'):
            refused.append(dict(identity, reason='non_unique_or_unproved_identity'))
            continue
        if 'Length' not in row.get('missing_fields', []):
            refused.append(dict(identity, reason='missing_length_not_declared'))
            continue
        alternatives = [a for a in row.get('review_alternatives', []) if a.get('name') == name]
        if len(alternatives) != 1:
            refused.append(dict(identity, reason='missing_or_duplicate_basis_evidence'))
            continue
        a = alternatives[0]
        q = a.get('quantity', {})
        v = q.get('value')
        if (a.get('candidate_for') != 'Length' or a.get('review_required') is not True
                or q.get('source') != source or q.get('unit') != 'm'
                or type(v) not in (int, float) or not math.isfinite(v) or v <= 0):
            refused.append(dict(identity, reason='invalid_basis_evidence'))
            continue
        selected.append(dict(identity, basis=basis, value_m=v, evidence_name=name,
                             source=source, review_required=True,
                             standard_ifc_qto_length=None))
    return {'schema_version': 1, 'basis': basis, 'purpose': 'selection_for_estimation_review_only',
            'existing_ifc_lengths_untouched': existing,
            'selected_count': len(selected), 'refused_count': len(refused),
            'selected': selected, 'refused': refused}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', help='Original or recovered takeoff v3 sidecar (read only)')
    p.add_argument('--basis', required=True, choices=BASES,
                   help='Explicitly choose whole native location or join-trimmed curve')
    args = p.parse_args()
    with open(args.report, encoding='utf-8') as f:
        data = json.load(f)
    print(json.dumps(select(data, args.basis), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
