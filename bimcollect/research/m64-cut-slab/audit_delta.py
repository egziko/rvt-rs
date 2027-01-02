"""Exact full IFC forward-graph and structured takeoff delta for the one
source-proven withheld cut slab field. No private data or raw graph output.
"""
import argparse,collections,hashlib,json,math
from functools import lru_cache
from pathlib import Path
import ifcopenshell
from audit_serialized import inspect,sha

def qto_map(f):
 results={}
 for r in f.by_type('IfcRelDefinesByProperties'):
  q=r.RelatingPropertyDefinition
  if not q.is_a('IfcElementQuantity'):continue
  assert len(r.RelatedObjects)==1
  obj=r.RelatedObjects[0]
  for leaf in q.Quantities:
   key=(obj.GlobalId,obj.is_a(),getattr(obj,'Tag',None),q.Name,leaf.Name)
   assert key not in results and leaf.Unit is None
   results[key]=(r.GlobalId,q.GlobalId,leaf.is_a(),tuple(leaf))
 return results

def full_graph(model):
 active=set()
 @lru_cache(maxsize=None)
 def fp(eid):
  assert eid not in active;active.add(eid)
  try:
   e=model.by_id(eid)
   return hashlib.sha256(json.dumps([e.is_a(),[value(v) for v in e]],separators=(',',':'),allow_nan=False).encode()).hexdigest()
  finally:active.remove(eid)
 def value(v):
  if isinstance(v,ifcopenshell.entity_instance):return ['entity',fp(v.id())] if v.id() else ['typed',v.is_a(),value(v.wrappedValue)]
  if isinstance(v,(tuple,list)):return [value(x) for x in v]
  return v
 return collections.Counter(fp(e.id()) for e in model)

def check(old,new):
 left=ifcopenshell.open(str(old/'model.ifc'));right=ifcopenshell.open(str(new/'model.ifc'));assert left.schema==right.schema=='IFC4'
 lm,rm=qto_map(left),qto_map(right);removed=set(lm)-set(rm);assert len(removed)==1 and not(set(rm)-set(lm));k,=removed;guid,cls,tag,qset,field=k
 assert cls=='IfcSlab' and qset=='Qto_SlabBaseQuantities' and field=='NetVolume' and tag=='1240492' and all(lm[k]==rm[k] for k in rm)
 x=left.by_guid(guid);rel,=[r for r in x.IsDefinedBy if r.RelatingPropertyDefinition.is_a('IfcElementQuantity') and r.RelatingPropertyDefinition.Name==qset];q=rel.RelatingPropertyDefinition;leaf,=[a for a in q.Quantities if a.Name==field];assert leaf.is_a('IfcQuantityVolume') and math.isclose(leaf.VolumeValue,29.2608,abs_tol=1e-9) and tuple(left.get_inverse(leaf))==(q,) and tuple(left.get_inverse(q))==(rel,)
 q.Quantities=tuple(a for a in q.Quantities if a!=leaf);left.remove(leaf);aa,bb=full_graph(left),full_graph(right);assert aa==bb
 a,b=inspect(old/'model.ifc'),inspect(new/'model.ifc');assert a['schema']==b['schema'] and len(a['slabs'])==len(b['slabs'])==2
 for x,y in zip(a['slabs'],b['slabs']):
  assert x['serialized']==y['serialized'] and x['kernel']==y['kernel'] and x['bbox_volume_m3']==y['bbox_volume_m3'];
  if x['serialized']['triangles']==32:
   assert set(x['typed'])-set(y['typed'])=={'NetVolume'} and all(x['typed'][k]==v for k,v in y['typed'].items())
  else:assert x==y
 p0,p1=[json.loads((d/'takeoff.json').read_text()) for d in (old,new)];s,=p1.pop('suppressed_quantities');assert s['element_id']==tag and s['ifc_global_id']==guid and s['ifc_class']=='IFCSLAB' and s['qto_set']==qset and s['field']==field and math.isclose(s['prior_value'],29.2608,abs_tol=1e-9) and s['unit']=='m3' and s['method']=='native_2026_exact_current_project_opening_disproves_net_equals_gross'
 c0,c1=p0.pop('coverage_by_class'),p1.pop('coverage_by_class');e0,e1=p0.pop('elements'),p1.pop('elements');assert p0==p1 and len(e0)==len(e1)
 for a,b in zip(e0,e1):
  if a['element_id']==tag and a['ifc_class']=='IFCSLAB':
   assert set(a['quantities'])-set(b['quantities'])=={'NetVolume'} and set(b['missing_fields'])-set(a['missing_fields'])=={'NetVolume'};a['quantities'].pop('NetVolume');a['missing_fields']=b['missing_fields']
   assert a['review_alternatives']==[]; alt,=b['review_alternatives'];assert alt['name']=='closed_saved_mesh_net_body_volume' and alt['candidate_for']=='NetVolume' and alt['review_required'] is True and alt['quantity']['unit']=='m3' and alt['quantity']['source']=='closed_oriented_saved_mesh' and math.isclose(alt['quantity']['value'],27.255216,abs_tol=1e-9);a['review_alternatives']=b['review_alternatives']
  assert a==b
 assert {k:v for k,v in c0.items() if k!='IFCSLAB'}=={k:v for k,v in c1.items() if k!='IFCSLAB'}
 col='color.json' if (old/'color.json').exists() else 'colors.json';assert sha(old/col)==sha(new/col) and sha(old/'diagnostics.json')==sha(new/'diagnostics.json')
 return {'suppressed_fields':1,'all_remaining_step_entity_graphs_exact':sum(aa.values()),'other_quantity_leaves_exact':len(rm),'both_serialized_and_kernel_slab_geometry_exact':True,'color_diagnostics_exact':True,'review_only_mesh_volume_m3':27.255216,'slab_coverage_before':c0['IFCSLAB'],'slab_coverage_after':c1['IFCSLAB']}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('old',type=Path);p.add_argument('new',type=Path);a=p.parse_args();print(json.dumps(check(a.old,a.new),indent=2))
