#!/usr/bin/env python3
"""Review-only A/B surface and non-target body/Qto audit for pinned public Nordic pairs."""
import argparse, hashlib, json, collections, pathlib, sys
import ifcopenshell, ifcopenshell.geom, ifcopenshell.util.element
import numpy as np
here=pathlib.Path(__file__).resolve()
repo=here.parent.parent
if not (repo/'tools'/'re').is_dir():
 repo=repo/'m13-base'
sys.path.insert(0,str(repo/'tools'/'re'))
sys.path.insert(0,str(repo/'bimcollect'))
from ifc_common import site_frame, lost_items
from mesh_bodies_vs_ifc import surface_distance
from audit_m12_carrier_shells import sha,samples,tri_census

PINS={
'terrain-concrete': ('23675d6cb61dc917798ad346841fe897f7c66a8154c0397625aef86e8d48fe05','c3946ee408ae0d598c44581f2b3e3c9d963d9611fb10dd141a411c1138073be6'),
'terrain-timber': ('d185f5bfa332ad07a1e13116b8bcc2a31d8fe134bee607ae2542d39e831bebb0','813a4d2a2aefcf927c47b1ccb09fe206e93982f0652ae398fc0d2a17fa5c6b4e'),
}
def need(ok,msg):
 if not ok: raise ValueError(msg)

def bodies(e):
 return [r for r in e.Representation.Representations if r.RepresentationIdentifier=='Body'] if e.Representation else []

def markers(e):
 p=ifcopenshell.util.element.get_psets(e,should_inherit=False)
 return {k:v for props in p.values() for k,v in props.items() if k in ('BodySource','SavedMeshRefusal','BodyCutSource')}

def qtos(e):
 raw=ifcopenshell.util.element.get_psets(e,qtos_only=True,should_inherit=False)
 return {n:{k:v for k,v in p.items() if k!='id'} for n,p in raw.items()}

def unique(m,cls=None):
 out={}
 for e in m.by_type(cls or 'IfcProduct'):
  k=e.GlobalId
  need(k not in out,'duplicate GlobalId')
  out[k]=e
 return out

def frozen_digester():
 memo={}
 def d(x):
  if isinstance(x,ifcopenshell.entity_instance):
   if x.id() and x.id() in memo:return memo[x.id()]
   h=hashlib.sha256()
   h.update(x.is_a().encode())
   for y in x:
    h.update(d(y))
   ans=h.digest()
   if x.id():memo[x.id()]=ans
   return ans
  if isinstance(x,(tuple,list)):
   h=hashlib.sha256(b'list')
   for y in x: h.update(d(y))
   return h.digest()
  return hashlib.sha256(repr(x).encode()).digest()
 return d

def fingerprint(e,d):
 return d((e.ObjectPlacement,bodies(e))).hex()

def geometry(m,e):
 bs=bodies(e);need(len(bs)==1,'missing/multiple Body')
 st=ifcopenshell.geom.settings();st.set('use-world-coords',True)
 s=ifcopenshell.geom.create_shape(st,e,bs[0])
 lost=lost_items(st,e,s.geometry.item_ids);need(not lost,'Body item lost')
 v=np.array(s.geometry.verts,dtype=float).reshape(-1,3)
 t=np.array(s.geometry.faces,dtype=np.int64).reshape(-1,3)
 need(len(v)>0 and len(t)>0 and np.isfinite(v).all(),'empty or nonfinite')
 need((t>=0).all() and (t<len(v)).all(),'triangle indices')
 world=site_frame(m)(v)
 need(np.isfinite(world).all(),'site frame')
 return world[t]
def score(a,b):
 v1=float(surface_distance(np.unique(a.reshape(-1,3),axis=0),b))*304.8
 v2=float(surface_distance(np.unique(b.reshape(-1,3),axis=0),a))*304.8
 s1=float(surface_distance(samples(a),b))*304.8
 s2=float(surface_distance(samples(b),a))*304.8
 need(np.isfinite([v1,v2,s1,s2]).all(),'nonfinite score')
 return {'candidate_vertices_mm':v1,'ref_vertices_mm':v2,'candidate_samples_mm':s1,'ref_samples_mm':s2,'max_samples_mm':max(s1,s2)}
def main():
 p=argparse.ArgumentParser()
 p.add_argument('label');p.add_argument('rvt');p.add_argument('reference');p.add_argument('baseline');p.add_argument('lab');p.add_argument('--target',default='IfcWasteTerminal')
 p.add_argument('--pin-rvt');p.add_argument('--pin-ifc')
 a=p.parse_args()
 pins=PINS.get(a.label) or (a.pin_rvt,a.pin_ifc)
 need(pins and all(pins) and (sha(a.rvt),sha(a.reference))==pins,'fixture not pinned')
 ref,base,lab=[ifcopenshell.open(f) for f in (a.reference,a.baseline,a.lab)]
 br,bb,bl=unique(ref),unique(base),unique(lab)
 need(set(bb)==set(bl),'product GUID set changed')
 d0,d1=frozen_digester(),frozen_digester()
 target=[]; changed=[]; quantities=[]; changes=collections.Counter()
 for g,b in bb.items():
  l=bl[g]
  need(b.is_a()==l.is_a(),'IFC product class changed')
  q0,q1=qtos(b),qtos(l)
  if q0!=q1:quantities.append(dict(guid=g,tag=getattr(b,'Tag',None),cls=b.is_a(),before=q0,after=q1))
  if fingerprint(b,d0)==fingerprint(l,d1):continue
  c=dict(guid=g,tag=getattr(b,'Tag',None),cls=b.is_a(),before=markers(b),after=markers(l))
  changed.append(c)
  changes[b.is_a()]+=1
  if b.is_a()==a.target and c['before'].get('BodySource')!=c['after'].get('BodySource') and c['after'].get('BodySource')=='saved_graphics_mesh':
   need(g in br,'target missing from native same GUID')
   r=br[g]
   need(r.is_a()==b.is_a() and r.Tag==b.Tag and l.Tag==b.Tag,'target identity mismatch')
   rb,cb,cl=geometry(ref,r),geometry(base,b),geometry(lab,l)
   target.append(dict(**c,baseline_score=score(cb,rb),candidate_score=score(cl,rb),
     reference_mesh=tri_census(rb)[0],baseline_mesh=tri_census(cb)[0],candidate_mesh=tri_census(cl)[0],
     qto_unchanged=q0==q1))
 print(json.dumps(dict(label=a.label,pins=pins,ifcs={'reference':sha(a.reference),'baseline':sha(a.baseline),'lab':sha(a.lab)},
  products=len(bb),changed_body_or_placement_count=len(changed),changes_by_class=changes,
  non_target_changes=[x for x in changed if x['cls']!=a.target],quantity_changes=quantities,positive_targets=target,
  target_other_body_changes=[x for x in changed if x['cls']==a.target and x['guid'] not in {y['guid'] for y in target}]),indent=2))
if __name__=='__main__':main()
