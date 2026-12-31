#!/usr/bin/env python3
"""Read-only census of pinned public IFC references + M24 tray length witness.
No converter output or quantity is written; only aggregate evidence.
"""
import argparse, hashlib, json, math, pathlib, re
from collections import Counter
import ifcopenshell
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.unit import calculate_unit_scale

SETS = {'IfcCableCarrierSegment':'Qto_CableCarrierSegmentBaseQuantities', 'IfcFooting':'Qto_FootingBaseQuantities'}

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def ref_census(path):
    # STEP entity declaration count, not a substring match to TYPE or PSET name.
    # All selected pinned references use one entity declaration per line.
    counts=Counter(); pattern=re.compile(rb'^\s*#\d+\s*=\s*(IFCCABLECARRIERSEGMENT|IFCFOOTING|IFCELEMENTQUANTITY)\s*\(', re.I)
    with path.open('rb') as f:
        for row in f:
            match=pattern.match(row)
            if match: counts[match[1].decode().upper()] += 1
    out={ 'sha256':sha(path), 'bytes':path.stat().st_size,'step_entities':{k:counts[k] for k in ['IFCCABLECARRIERSEGMENT','IFCFOOTING','IFCELEMENTQUANTITY']}, 'exact_typed_occurrence_qto_counts':{} }
    if counts['IFCCABLECARRIERSEGMENT'] or counts['IFCFOOTING']:
        m=ifcopenshell.open(str(path))
        for klass,set_name in SETS.items():
            elements=m.by_type(klass)
            assert len(elements)==counts[klass.upper()]
            found=Counter()
            for e in elements:
                for rel in e.IsDefinedBy:
                    if not rel.is_a('IfcRelDefinesByProperties'): continue
                    q=rel.RelatingPropertyDefinition
                    if not q.is_a('IfcElementQuantity'): continue
                    if q.Name not in (set_name,'BaseQuantities'): continue
                    for v in q.Quantities:
                        found[f'{q.Name}.{v.Name}.{v.is_a()}']+=1
            out['exact_typed_occurrence_qto_counts'][klass]=dict(found)
    return out

def dimension(e, scale, name):
    matches=[]
    for rel in e.IsDefinedBy:
        if not rel.is_a('IfcRelDefinesByProperties'): continue
        pset=rel.RelatingPropertyDefinition
        if not pset.is_a('IfcPropertySet') or pset.Name!='Dimensions': continue
        for p in pset.HasProperties:
            if p.Name==name:
                assert p.is_a('IfcPropertySingleValue') and p.NominalValue.is_a('IfcLengthMeasure') and p.Unit is None
                matches.append(float(p.NominalValue.wrappedValue)*scale)
    assert len(matches)==1 and math.isfinite(matches[0]) and matches[0]>0
    return matches[0]

def ports(e, scale):
    points=[]
    for rel in e.IsNestedBy:
        assert rel.is_a('IfcRelNests')
        for p in rel.RelatedObjects:
            if p.is_a('IfcDistributionPort'):
                assert p.ObjectPlacement is not None
                matrix=get_local_placement(p.ObjectPlacement)
                points.append(tuple(float(v)*scale for v in matrix[:3,3]))
    assert len(points)==2 and len(set(points))==2
    assert all(math.isfinite(v) for point in points for v in point)
    return points

def tray_length_witness(reference,candidate):
    r=ifcopenshell.open(str(reference)); c=ifcopenshell.open(str(candidate))
    # Match by GUID and tag, no nearest-neighbour or cross-class fallback.
    guid_map=lambda m:{e.GlobalId:e for e in m.by_type('IfcCableCarrierSegment')}
    R,C=guid_map(r),guid_map(c)
    assert len(R)==len(C)==21 and R.keys()==C.keys()
    sr,sc=calculate_unit_scale(r),calculate_unit_scale(c)
    maxima=Counter(); total=0.; cases=Counter();
    for guid,e in R.items():
        b=C[guid]
        assert e.Tag==b.Tag
        d={name:dimension(e,sr,name) for name in ('Length','Width','Height')}
        n={name:dimension(b,sc,name) for name in ('Length','Width','Height')}
        rp,cp=ports(e,sr),ports(b,sc)
        metrics={f'native_{k.lower()}_delta_m':abs(d[k]-n[k]) for k in d}
        metrics['reference_port_span_delta_m']=abs(d['Length']-math.dist(*rp))
        metrics['candidate_port_span_delta_m']=abs(n['Length']-math.dist(*cp))
        metrics['matched_port_span_delta_m']=abs(math.dist(*cp)-math.dist(*rp))
        metrics['ordered_port_position_delta_m']=max(math.dist(*pair) for pair in zip(rp,cp))
        for k,v in metrics.items(): maxima[k]=max(maxima[k],v)
        total+=d['Length']; cases['native_length_and_both_port_spans_agree_within_1e-8m']+=int(max(metrics.values())<1e-8)
    assert cases['native_length_and_both_port_spans_agree_within_1e-8m']==21
    return {'reference_sha256':sha(reference), 'candidate_sha256':sha(candidate), 'same_guid_tag_class_occurrences':21,'positive_length_witnesses':dict(cases),'max_absolute_deltas_m':dict(maxima),'total_native_reference_length_m':total,'reference_length_unit_scale':sr,'candidate_length_unit_scale':sc,'reference_typed_element_quantities':len(r.by_type('IfcElementQuantity')),'candidate_tray_standard_qto_count':sum(1 for e in C.values() for rel in e.IsDefinedBy if rel.is_a('IfcRelDefinesByProperties') and rel.RelatingPropertyDefinition.is_a('IfcElementQuantity')),'standard_quantity_promoted':False }

def footing_witness(reference,candidate,owners):
    r=ifcopenshell.open(str(reference)); c=ifcopenshell.open(str(candidate))
    rows=[json.loads(s) for s in owners.open() if s.strip()]
    native={x['default']:x for x in rows if x.get('kind')=='owner'}
    classes=Counter(); psets=Counter(); native_classes=Counter(); typed=Counter(); count=0
    for e in c.by_type('IfcFooting'):
        assert e.GlobalId in native
        own=native[e.GlobalId]; assert own['id']==int(e.Tag) and own['status']=='complete_bounded_graph' and own['default']==e.GlobalId
        peer=r.by_guid(e.GlobalId); assert peer.Tag==e.Tag
        classes[peer.is_a()]+=1; native_classes[own['class']]+=1; count+=1
        for member in (e,peer):
            role='candidate' if member==e else 'reference'
            for rel in member.IsDefinedBy:
                if rel.is_a('IfcRelDefinesByProperties') and rel.RelatingPropertyDefinition.is_a('IfcElementQuantity'):
                    typed[role]+=1
    assert count==70 and classes=={'IfcSlab':70} and native_classes=={'DirectShape':70} and not typed
    return {'reference_sha256':sha(reference),'candidate_sha256':sha(candidate),'native_owner_probe_sha256':sha(owners),'candidate_footing_count':count,'matched_reference_classes':dict(classes),'native_current_owner_classes':dict(native_classes),'candidate_and_reference_occurrence_qto_counts':{'candidate':typed['candidate'],'reference':typed['reference']},'classification_qualified':False,'same_save_version_qualified':False,'standard_quantity_promoted':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--refs',nargs='+',type=pathlib.Path,required=True);p.add_argument('--mep-reference',type=pathlib.Path,required=True);p.add_argument('--mep-candidate',type=pathlib.Path,required=True);p.add_argument('--structure-reference',type=pathlib.Path,required=True);p.add_argument('--structure-candidate',type=pathlib.Path,required=True);p.add_argument('--structure-owners',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
    out={'reference_census':{r.name:ref_census(r) for r in a.refs}, 'tray_length_witness':tray_length_witness(a.mep_reference,a.mep_candidate), 'footing_witness':footing_witness(a.structure_reference,a.structure_candidate,a.structure_owners)}
    a.out.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
