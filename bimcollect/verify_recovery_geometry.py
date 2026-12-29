"""Compare all IFC product/placement/representation graphs and non-Qto relationships.

This deliberately ignores STEP entity numbering and file headers, never any
product representations, material/type/placement, or existing Qto values.
The companion verify_takeoff.py checks Qto separately.
"""
from collections import Counter
from functools import lru_cache
import argparse
import hashlib
import json
import ifcopenshell

CLASSES = (
    'IfcProduct', 'IfcTypeProduct', 'IfcRelAssociatesMaterial',
    'IfcRelDefinesByType', 'IfcRelContainedInSpatialStructure',
    'IfcRelAggregates', 'IfcRelVoidsElement', 'IfcRelFillsElement',
    'IfcRelDefinesByProperties',
)

def signatures(model):
    active = set()
    @lru_cache(maxsize=None)
    def fingerprint(eid):
        assert eid not in active, f'Unexpected forward IFC cycle, entity {eid}'
        active.add(eid)
        try:
            e = model.by_id(eid)
            parts = [e.is_a(), [value(v) for v in e]]
            return hashlib.sha256(json.dumps(parts,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        finally:
            active.remove(eid)
    def value(v):
        if isinstance(v, ifcopenshell.entity_instance):
            return ['entity',fingerprint(v.id())] if v.id() else ['typed',v.is_a(),value(v.wrappedValue)]
        if isinstance(v, (tuple,list)):
            return [value(a) for a in v]
        return v
    result = {}
    for cls in CLASSES:
        rows = []
        for e in model.by_type(cls):
            if e.is_a('IfcRelDefinesByProperties') and e.RelatingPropertyDefinition.is_a('IfcElementQuantity'):
                continue
            rows.append(fingerprint(e.id()))
        result[cls] = Counter(rows)
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('baseline');ap.add_argument('candidate')
    args=ap.parse_args()
    a,b=map(lambda x:signatures(ifcopenshell.open(x)),(args.baseline,args.candidate))
    for k in CLASSES:
        assert a[k]==b[k], f'Changed non-Qto graph {k}: {sum((a[k]-b[k]).values())} baseline-only, {sum((b[k]-a[k]).values())} candidate-only'
    print(json.dumps({k:sum(x.values()) for k,x in a.items()},indent=2))

if __name__=='__main__':
    main()
