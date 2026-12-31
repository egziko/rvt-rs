#!/usr/bin/env python3
"""Prove exact structural A/B delta limited to 10 unsupported net volumes.
Pinned public Autodesk IFC is a same-document, cross-version diagnostic,
not a same-save quantity oracle. Raw source owners remain local.
"""
import argparse,collections,copy,functools,hashlib,json,pathlib
import ifcopenshell as I
import ifcopenshell.geom as G
import numpy as np
from ifcopenshell.util.shape import get_vertices,get_faces,get_volume
SOURCE="dbffd4f58536a3fa1617529e195a162979ed7bd6ba78ec2426195933a63c6d4f"
REF="7356bad46853edaeb34f165d17b5cced5e6dfbec009bf56c6f84f9f36c90f62f"
M23="5ffd2176e1497ab125cb0e44edf52235ef3ca65fa1267b4dce086a2b329441d8"
ARTS={"model.ifc","diagnostics.json","takeoff.json","colors.json"}
M23_OFF={"model.ifc":"3c1aa9b01698e5406e85fc361e5356c0cd81e0f443870e0789f19e06917e6e1d","diagnostics.json":"fda5fbba3a76f7cbf9c444de3c772fe094c7d194d299237255ff0630e834cdd3","takeoff.json":"a5aa25732636dc7281071b52ddd07dfd78c4e51d6859ce72ba57e49e8100e6ad","colors.json":"cfa7257a5bef2f14bc619251a9632b1b7174f24e10c013be62b7644300644427"}
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(x,msg):
 if not x:raise ValueError(msg)
def load(p):return json.loads(p.read_text())
def roots(f):
 es=list(f.by_type('IfcRoot')); r={e.GlobalId:e for e in es}
 require(len(r)==len(es),'nonunique root GUID')
 return r
def products(f):
 return {k:e for k,e in roots(f).items() if e.is_a('IfcElement')}
def quantity_sets(f):
 result={}
 for r in f.by_type("IfcRelDefinesByProperties"):
  p=r.RelatingPropertyDefinition
  if not p.is_a("IfcElementQuantity"):continue
  for e in r.RelatedObjects:
   k=(e.GlobalId,p.Name)
   require(k not in result,"nonunique Qto set")
   q={a.Name:a for a in p.Quantities};require(len(q)==len(p.Quantities),"duplicate Qto name")
   result[k]=(p,q)
 return result
def canonical_graph(model, omit):
 """Compare every forward entity fingerprint modulo only identified NetVolume leaves."""
 active=set();skipped=set(omit.values())
 @functools.lru_cache(None)
 def rec(eid):
  require(eid not in active,"cycle in forward graph")
  active.add(eid)
  try:
   e=model.by_id(eid);values=[]
   for i,v in enumerate(e):
    if eid in omit and e.attribute_name(i)=="Quantities":
     require(len(v)==4 and sum(p.id()==omit[eid] for p in v)==1,"scope quantity mismatch")
     v=tuple(p for p in v if p.id()!=omit[eid])
    values.append(value(v))
   return hashlib.sha256(json.dumps([e.is_a(),values],separators=(",",":"),allow_nan=False).encode()).hexdigest()
  finally:active.remove(eid)
 def value(v):
  if isinstance(v,I.entity_instance):
   require(v.id() not in skipped,"removed Qto referenced outside intended set")
   return ("entity",rec(v.id())) if v.id() else ("typed",v.is_a(),value(v.wrappedValue))
  if isinstance(v,(list,tuple)):return tuple(value(x) for x in v)
  return v
 return collections.Counter(rec(e.id()) for e in model if e.id() not in skipped)
def hit(v,f,xy):
 t=v[f];a=t[:,0,:2];u=t[:,1,:2]-a;w=t[:,2,:2]-a;r=xy-a
 det=u[:,0]*w[:,1]-u[:,1]*w[:,0];ix=np.abs(det)>1e-12
 i=(r[ix,0]*w[ix,1]-r[ix,1]*w[ix,0])/det[ix];j=(u[ix,0]*r[ix,1]-u[ix,1]*r[ix,0])/det[ix]
 return bool(np.any((i>=-1e-9)&(j>=-1e-9)&(i+j<=1+1e-9)))
def mesh(settings,e):
 s=G.create_shape(settings,e)
 v=get_vertices(s.geometry).copy(); t=get_faces(s.geometry).copy(); vol=float(get_volume(s.geometry))
 require(len(v)>0 and len(t)>0 and np.isfinite(v).all() and np.isfinite(vol),"invalid shape")
 return v,t,vol
def oriented_triples(v,t):
 # Cyclic permutations represent the same directed triangle; reverse does not.
 return collections.Counter(min(tuple(triple[i:]+triple[:i]) for i in range(3)) for triple in [[tuple(p) for p in v[x]] for x in t])
def value(q):
 require(q.Unit is None,"unexpected explicit quantity unit")
 return (q.is_a(),q[3])
def run_pin(actual,args,expected_recovery,expected_binary):
 d=load(actual/'run.json')
 require(d["source_sha256"]==SOURCE and d["exit_code"]==0 and d["recover_quantities"]==expected_recovery,"binary input or mode mismatch")
 require(d["binary_sha256"] == expected_binary,"unexpected binary digest")
 require(set(d['artifacts'])==ARTS and all(sha(actual/k)==v for k,v in d['artifacts'].items()),"artifact pin mismatch")
 return d
def audit_pair(before,after,ref,hosts,args,recover):
 f,g=I.open(str(before/'model.ifc')),I.open(str(after/'model.ifc'))
 require(f.schema==g.schema=='IFC4',"unexpected schema")
 a,b=roots(f),roots(g)
 require(set(a)==set(b) and all(a[x].is_a()==b[x].is_a() for x in a),"root identity/class mismatch")
 ap,bp=products(f),products(g)
 require(len(ap)==len(bp)==681 and set(ap)==set(bp) and all(ap[x].Tag==bp[x].Tag for x in ap),"source Tag change")
 require(len(f.by_type("IfcRelVoidsElement"))==len(g.by_type("IfcRelVoidsElement"))==0,"unexpected void relationships")
 q1,q2=quantity_sets(f),quantity_sets(g)
 require(set(q1)==set(q2),"Qto set mismatch")
 changed={}
 for k,(p,qq) in q1.items():
  p2,r=q2[k]
  if k[0] in hosts and k[1]=="Qto_SlabBaseQuantities":
   require(set(qq)=={"GrossArea","Depth","GrossVolume","NetVolume"} and set(r)==set(qq)-{"NetVolume"},"target exact removal failed")
   require(value(qq["NetVolume"])==("IfcQuantityVolume",45.0),"unexpected before NetVolume")
   for name,want in (("GrossArea",("IfcQuantityArea",300.0)),("Depth",("IfcQuantityLength",0.15)),("GrossVolume",("IfcQuantityVolume",45.0))):
    require(value(qq[name])==value(r[name])==want,"other host Qto changed")
   changed[p.id()]=qq["NetVolume"].id()
  else:
   require(set(qq)==set(r),"unexpected Qto names")
   require(all(value(v)==value(r[k]) for k,v in qq.items()),"unrelated typed quantity drift")
 require(len(changed)==10,"expected ten exact withheld values")
 canon1,canon2=canonical_graph(f,changed),canonical_graph(g,{})
 require(canon1==canon2,"forward graph delta beyond exact NetVolume withholding")
 require(sha(before/'colors.json')==sha(after/'colors.json'),"colors drift")
 d1,d2=load(before/'diagnostics.json'),load(after/'diagnostics.json')
 require(d1==d2 and sha(before/'diagnostics.json')==sha(after/'diagnostics.json'),"diagnostics changed")
 t1,t2=load(before/'takeoff.json'),load(after/'takeoff.json')
 rows1={x['ifc_global_id']:x for x in t1['elements']};rows2={x['ifc_global_id']:x for x in t2['elements']}
 review_volumes={}
 require(set(rows1)==set(rows2) and len(rows1)==len(t1['elements'])==len(t2['elements']),"takeoff identity")
 for k,x in rows1.items():
  y=rows2[k]
  if k in hosts:
   expect=copy.deepcopy(x);nv=expect['quantities'].pop('NetVolume')
   require(abs(nv['value']-45)<1e-8 and nv['unit']=='m3' and nv['source']=='exported_ifc_qto',"takeoff baseline net")
   require('NetVolume' not in expect['missing_fields'],"already missing net")
   expect['missing_fields'].append('NetVolume')
   expect['missing_fields'].sort()
   # The prior existing takeoff helper may now expose a mesh-based *review*
   # alternative for the newly missing field. Never count it as exported Qto.
   require(not expect['review_alternatives'],"unexpected prior target alternatives")
   alts=y['review_alternatives']
   require(len(alts)==1,"exact single new review-only mesh alternative required")
   alt=alts[0];q=alt.get('quantity',{});v=q.get('value')
   require(alt=={'name':'closed_saved_mesh_net_body_volume','candidate_for':'NetVolume','quantity':{'value':v,'unit':'m3','source':'closed_oriented_saved_mesh'},'review_required':True} and isinstance(v,(float,int)) and np.isfinite(v) and abs(v-44.55)<1e-8,"nonreview or wrong mesh alternative")
   review_volumes[k]=v
   expect['review_alternatives']=copy.deepcopy(alts)
   actual=copy.deepcopy(y);actual['missing_fields'].sort()
   require(actual==expect,"unexpected target takeoff change")
  else:require(x==y,"unrelated takeoff drift")
 cov=copy.deepcopy(t1['coverage_by_class']);s=cov['IFCSLAB'];s['reported_fields']-=10;s['missing_fields']+=10;s['missing_fields_with_review_alternative']+=10
 require(cov==t2['coverage_by_class'],"takeoff profile coverage drift beyond ten fields")
 require({k:v for k,v in t1.items() if k not in ('elements','coverage_by_class')}=={k:v for k,v in t2.items() if k not in ('elements','coverage_by_class')},"takeoff summary drift")
 settings=G.settings();settings.set("use-world-coords",True)
 counts=collections.Counter();vols=[];review_errors=[]
 for rel in ref.by_type('IfcRelVoidsElement'):
  guid=rel.RelatingBuildingElement.GlobalId
  x,y=ap[guid],bp[guid]
  vb,tb,volb=mesh(settings,x);va,ta,vola=mesh(settings,y)
  require(oriented_triples(vb,tb)==oriented_triples(va,ta),"directed world triangle drift")
  counts['exact_oriented_triangles']+=len(tb)
  require(abs(volb-44.55)<1e-8 and abs(vola-volb)<1e-10,"saved cut body volume mismatch")
  vols.append(vola)
  require(guid in review_volumes and abs(review_volumes[guid]-vola)<1e-8,'review-only mesh volume mismatch against kernel')
  review_errors.append(abs(review_volumes[guid]-vola))
  vv,_,_=mesh(settings,rel.RelatedOpeningElement);bb=np.stack([vv.min(0),vv.max(0)])
  for i in (.2,.5,.8):
   for j in (.2,.5,.8):
    xy=bb[0,:2]+(bb[1]-bb[0])[:2]*[i,j]
    require(not hit(vb,tb,xy) and not hit(va,ta,xy),"prior cut geometry regression")
    counts['empty_shaft_rays_both']+=1
  for i,j in ((.13,.17),(.81,.23),(.24,.82),(.71,.76)):
   xy=vb.min(0)[:2]+np.ptp(vb,axis=0)[:2]*[i,j]
   require(hit(vb,tb,xy) and hit(va,ta,xy),"material positive ray regression")
   counts['material_positive_rays_both']+=1
 return dict(recover_quantities=recover,withheld_net_volume_count=len(changed),baseline_false_net_volume_m3=45.0,saved_cut_kernel_volume_m3_min=min(vols),saved_cut_kernel_volume_m3_max=max(vols),preserved_all_other_typed_quantities=True,exact_forward_fingerprints=sum(canon1.values()),root_guids_classes_exact=len(a),product_guids_tags_exact=len(ap),candidate_void_relations=0,takeoff_only_targets_changed=10,new_review_only_mesh_alternatives=10,new_review_only_mesh_alternatives_max_abs_delta_kernel_m3=max(review_errors),takeoff_ifcslab_coverage_before=t1['coverage_by_class']['IFCSLAB'],takeoff_ifcslab_coverage_after=t2['coverage_by_class']['IFCSLAB'],diagnostics_and_colors_byte_exact=all(sha(before/k)==sha(after/k) for k in ('colors.json','diagnostics.json')),**counts,artifacts_before={k:sha(before/k) for k in ARTS},artifacts_after={k:sha(after/k) for k in ARTS})
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('source','reference','native_owners','before','after','before_recovery','after_recovery','output'):p.add_argument(k,type=pathlib.Path)
 p.add_argument('--candidate-sha256',required=True)
 a=p.parse_args()
 require(sha(a.source)==SOURCE and sha(a.reference)==REF,"source pin mismatched")
 ref=I.open(str(a.reference));rels=ref.by_type("IfcRelVoidsElement")
 hosts={r.RelatingBuildingElement.GlobalId:r.RelatingBuildingElement for r in rels}
 require(len(rels)==len(hosts)==10 and all(x.is_a("IfcSlab") for x in hosts.values()),"reference diagnostic cohort")
 raw=[json.loads(l) for l in a.native_owners.read_text().splitlines()]
 owner={str(x['id']):x for x in raw if x['kind']=='owner'}
 require(len([r for r in raw if r['kind']=='summary'])==1 and all(owner[e.Tag]['default']==guid and owner[e.Tag]['class']=='Floor' and owner[e.Tag]['status']=='complete_bounded_graph' for guid,e in hosts.items()),"native host identities not qualified")
 require(not ref.by_type("IfcElementQuantity"),"reference has unexpected Qto")
 require(all(sha(a.before/k)==v for k,v in M23_OFF.items()),"M23 ordinary artifacts not pinned")
 run_pin(a.after,a,False,a.candidate_sha256);run_pin(a.before_recovery,a,True,M23);run_pin(a.after_recovery,a,True,a.candidate_sha256)
 rows=[audit_pair(a.before,a.after,ref,hosts,a,False),audit_pair(a.before_recovery,a.after_recovery,ref,hosts,a,True)]
 result=dict(scope="M24 structure exact A/B; reference same-content different-version diagnostic only, no matching same-save claim",source_sha256=SOURCE,reference_sha256=REF,comparison_reference_has_no_standard_qto=True,source_native_current_floor_owner_matches=10,native_owner_witness_sha256=sha(a.native_owners),baseline_binary_sha256=M23,candidate_binary_sha256=a.candidate_sha256,all_passed=True,cases=rows)
 with a.output.open('x') as f:f.write(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
if __name__=='__main__':main()
