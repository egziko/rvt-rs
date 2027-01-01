import argparse,sys,json,math,collections,copy,pathlib
parser=argparse.ArgumentParser(description='Reproduce the local source certificate and independent IFC quantity comparison.')
for k in ('repo_bimcollect','reference','candidate','source_jsonl','source_summary','negative_jsonl'):
 parser.add_argument(k,type=pathlib.Path)
args=parser.parse_args()
sys.path.insert(0,str(args.repo_bimcollect))
import ifcopenshell
from quantity_oracle import dimensional_qtos,project_units
from certificate import certify,Refusal
refs=ifcopenshell.open(str(args.reference));cand=ifcopenshell.open(str(args.candidate));ru,cu=map(project_units,(refs,cand));rs={e.GlobalId:e for e in refs.by_type('IfcColumn')};cs={e.GlobalId:e for e in cand.by_type('IfcColumn')}
assert len(rs)==len(refs.by_type('IfcColumn'))==len(cs)==len(cand.by_type('IfcColumn'))==34
rows=[json.loads(x) for x in args.source_jsonl.open()]; res=[];error=collections.defaultdict(list)
summary=json.loads(args.source_summary.read_text());n=len(rows)
assert n==34 and len({r['id'] for r in rows})==len({r['default_guid'] for r in rows})==n
assert summary['revit_version']==2026 and summary['selected_indexed_elements']==summary['emitted_records']==summary['complete_graph_records']==n
assert summary['unsupported_graph_records']==summary['current_records_outside_route']==0
assert not any(summary[k] for k in ('unread_partitions','routed_to_unread_partitions','selected_ids_without_records','requested_ids_absent_from_index','refused_graph_ids'))
for j in rows:
 c=certify(j);g=j['default_guid'];assert g in rs and g in cs and rs[g].is_a()==cs[g].is_a()=='IfcColumn' and rs[g].Tag==cs[g].Tag==str(j['id'])
 rq,r_units,r_invalid=dimensional_qtos(rs[g],ru); cq,c_units,c_invalid=dimensional_qtos(cs[g],cu); key=lambda k:('Qto_ColumnBaseQuantities',k);assert c_units[key('Length')]=='m' and math.isclose(cq[key('Length')],c['length'],rel_tol=1e-7)
 for f,num in [('CrossSectionArea',c['area']),('GrossVolume',c['volume']),('NetVolume',c['volume'])]:
  n=rq[key(f)];assert n>0 and key(f) not in cq and key(f) not in c_invalid and key(f) not in r_invalid and r_units[key(f)]==('m2' if f=='CrossSectionArea' else 'm3')
  error[f].append(abs(n-num)/n)
 res.append(c)
obj=lambda jr,cls:next(x['fields'] for x in jr['objects'] if x['class']==cls)
mutations={
 'wrong_class':lambda r:r.update({'class':'SWall'}),
 'wrong_owner':lambda r:r.update({'id':r['id']+1}),
 'wrong_category':lambda r:obj(r,'DirectShapeDataCell')['m_categoryId']['m_id'].update({'m_id64':-2001000}),
 'nonidentity_position':lambda r:obj(r,'DirectShape')['m_position']['m_or'].__setitem__(0,1.),
 'active_cut':lambda r:obj(r,'GeomStepList')['m_bRepCutOutGList'].append({'pointer_token':1}),
 'missing_geometry_edge':lambda r:obj(r,'Geometry')['m_pEdges'].pop(),
 'wrong_face_history':lambda r:obj(r,'DirectShapeCopyAndTagGStep')['m_faceHistTable'][0].update({'m_id':-1}),
 'wrong_radius':lambda r:obj(r,'CylSurf').update({'m_radius':0.4}),
 'open_cap_loop':lambda r:obj(r,'EdgeLoop').update({'m_open':True}),
 'moved_cap_station':lambda r:obj(r,'Edge')['m_firstAndLastEdgePnts'][0]['uv'][0].__setitem__(0,0.1),
 'altered_seam':lambda r:[x['fields'] for x in r['objects'] if x['class']=='Edge'][-1]['m_firstAndLastEdgePnts'][0]['uv'][0].__setitem__(0,2.0),
 'duplicate_surface':lambda r:r['objects'].append(copy.deepcopy(next(x for x in r['objects'] if x['class']=='Face'))),
}
for name,mut in mutations.items():
 r=copy.deepcopy(rows[0]);mut(r)
 try:certify(r)
 except (Refusal,KeyError,ValueError,TypeError,IndexError):pass
 else:raise AssertionError('mutation accepted '+name)
# actual negative basic arcs, slab, floor and curtain owners from separate probe.
neg=[json.loads(x) for x in args.negative_jsonl.open() if json.loads(x)['class']!='DirectShape'];assert len(neg)==10
for r in neg:
 try:certify(r)
 except Refusal:pass
 else:raise AssertionError('negative owner accepted')
print(json.dumps({'source_count':len(res),'source_station_pairs':sum(c['station_pairs'] for c in res),'maximum_source_station_delta_ft':max(c['max_source_station_delta_ft'] for c in res),'source_mutations_refused':len(mutations),'actual_other_source_class_controls_refused':len(neg),'independent_native_reference_relative_max_errors':{k:max(v) for k,v in error.items()},'reference_quantity_pairs':sum(map(len,error.values()))},indent=2))
