#!/usr/bin/env python3
"""Independent IFC geometry check for missing slab NetVolume (local files only).

IfcOpenShell tessellation can measure an imperfect surface as well as a closed
one; agreement here does not establish Rust's closed-mesh acceptance criteria.
"""
import argparse
import collections
import json
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.util.element import get_psets
from ifcopenshell.util.shape import get_volume
from ifcopenshell.util.unit import calculate_unit_scale

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('candidate', type=Path)
    ap.add_argument('reference', type=Path)
    ap.add_argument('takeoff', type=Path)
    args = ap.parse_args()
    candidate = ifcopenshell.open(str(args.candidate))
    reference = ifcopenshell.open(str(args.reference))
    scale = calculate_unit_scale(reference, 'VOLUMEUNIT')
    slabs = {e.GlobalId: e for e in reference.by_type('IfcSlab')}
    settings = ifcopenshell.geom.settings()
    counts = collections.defaultdict(collections.Counter)
    for row in json.loads(args.takeoff.read_text(encoding='utf8'))['elements']:
        if row['ifc_class'] != 'IFCSLAB' or 'NetVolume' not in row['missing_fields']:
            continue
        group = counts[row['geometry_source'] or 'unknown']
        group['missing'] += 1
        guid = row['ifc_global_id']
        ref = slabs.get(guid)
        if ref is None:
            continue
        value = get_psets(ref, qtos_only=True).get('Qto_SlabBaseQuantities', {}).get('NetVolume')
        if value is None:
            continue
        group['reference_exists'] += 1
        try:
            shape = ifcopenshell.geom.create_shape(settings, candidate.by_guid(guid))
            volume = abs(get_volume(shape.geometry))
            if not math.isfinite(volume) or volume <= 0:
                raise ValueError('Invalid volume')
        except (RuntimeError, ValueError, TypeError):
            group['measurement_failure'] += 1
            continue
        group['measurable'] += 1
        group['within_1pct'] += math.isclose(volume, value * scale, rel_tol=0.01, abs_tol=1e-5)
    print(json.dumps(dict(counts), indent=2, sort_keys=True))

if __name__ == '__main__':
    main()
