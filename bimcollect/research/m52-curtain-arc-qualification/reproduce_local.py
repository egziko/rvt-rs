#!/usr/bin/env python3
"""Aggregate source-only arc certificates and independent IFC comparison.
No IDs, native coords or reference values are written. Cross-save comparison
is not a production standard IFC quantity admission.
"""
import argparse, collections, json, math, pathlib, sys
from arc_certificate import certify,Refusal
p=argparse.ArgumentParser(description=__doc__)
for k in ('repo_bimcollect','reference','baseline','source_jsonl','source_summary'):p.add_argument(k,type=pathlib.Path)
a=p.parse_args();sys.path.insert(0,str(a.repo_bimcollect))
import ifcopenshell
from quantity_oracle import dimensional_qtos,project_units
ref,base=(ifcopenshell.open(str(f)) for f in (a.reference,a.baseline));ru,bu=map(project_units,(ref,base));re={e.GlobalId:e for e in ref.by_type('IfcElement')};be={e.GlobalId:e for e in base.by_type('IfcElement')};assert len(re)==len(ref.by_type('IfcElement')) and len(be)==len(base.by_type('IfcElement'))
rows=[json.loads(x) for x in a.source_jsonl.open()];s=json.loads(a.source_summary.read_text());n=len(rows)
assert n==len({e['id'] for e in rows})==len({e['default_guid'] for e in rows})
assert s['revit_version']==2026 and s['selected_indexed_elements']==s['emitted_records']==s['complete_graph_records']==n and s['unsupported_graph_records']==s['current_records_outside_route']==0
assert not any(s[k] for k in ('unread_partitions','routed_to_unread_partitions','selected_ids_without_records','requested_ids_absent_from_index','refused_graph_ids'))
accepted=[];refusals=collections.Counter();ordinary_arc_deltas=[]
for j in rows:
    g=j['default_guid'];assert g in re and g in be and re[g].Tag==be[g].Tag==str(j['id'])
    try:length=certify(j)
    except Refusal as err:
        refusals[str(err)]+=1
        if j['class']=='ArcWall' and re[g].is_a()=='IfcWall':
            # Negative control only: plain wall's raw location arc is not
            # automatically the same as an exported join-trimmed Length.
            arcs=[o['fields'] for o in j['objects'] if o['class']=='GArc'];assert len(arcs)==1
            a0=arcs[0];l=a0['m_radius']*(a0['m_endParams'][1]-a0['m_endParams'][0])*.3048
            q,units,bad=dimensional_qtos(re[g],ru);key=('Qto_WallBaseQuantities','Length');assert units[key]=='m';ordinary_arc_deltas.append(abs(q[key]-l))
        continue
    key=('Qto_CurtainWallQuantities','Length');assert be[g].is_a()==re[g].is_a()=='IfcCurtainWall'
    q,u,bad=dimensional_qtos(re[g],ru);b,_,invalid=dimensional_qtos(be[g],bu)
    assert key not in b and key not in invalid and key not in bad and u[key]=='m'
    raw=[leaf for rel in re[g].IsDefinedBy if rel.is_a('IfcRelDefinesByProperties') and rel.RelatingPropertyDefinition.is_a('IfcElementQuantity') and rel.RelatingPropertyDefinition.Name==key[0] for leaf in rel.RelatingPropertyDefinition.Quantities if leaf.Name==key[1]]
    assert len(raw)==1 and raw[0].is_a()=='IfcQuantityLength'
    accepted.append(abs(q[key]-length))
assert len(accepted)==2 and sum(refusals.values())==13 and len(ordinary_arc_deltas)==8
print(json.dumps({'native_current_owner_records':n,'source_certificates':len(accepted),'source_class_or_curtain_context_refusals':sum(refusals.values()),'cross_save_typed_reference_comparisons':len(accepted),'max_source_reference_delta_m':max(accepted),'basic_arc_negative_control_count':len(ordinary_arc_deltas),'basic_arc_length_mismatches_over_1e_6m':sum(x>1e-6 for x in ordinary_arc_deltas),'basic_arc_max_reference_delta_m':max(ordinary_arc_deltas)},indent=2))
