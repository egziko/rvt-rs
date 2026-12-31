#!/usr/bin/env python3
"""Identify candidate walls erased by openings; exact GUID+class, no registration.
Publish aggregate-only AABB containment and triangle census; do not assert solid
intersection merely from bounds. Independent kernel on/off subtraction proof."""
import argparse,collections,hashlib,json
from pathlib import Path
import ifcopenshell,ifcopenshell.geom,numpy as np
PIN_REF='09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5'
PIN_CAND='f8a8d522d7711c479ce5e1f7c4a09c6eaa7f110a84414b1d9157bcdbc3d1593c'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def mesh(s,e):
 try:
  g=ifcopenshell.geom.create_shape(s,e);f=len(g.geometry.faces)//3
  if not f:return None,0
  v=np.asarray(g.geometry.verts,dtype=float).reshape((-1,3));assert len(v)>0 and np.isfinite(v).all()
  return np.stack([v.min(0),v.max(0)]),f
 except (RuntimeError,ValueError):return None,None

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('candidate',type=Path);p.add_argument('reference',type=Path);p.add_argument('output',type=Path);a=p.parse_args();assert sha(a.candidate)==PIN_CAND and sha(a.reference)==PIN_REF
 fs=[ifcopenshell.open(str(p)) for p in [a.candidate,a.reference]];c,r=({e.GlobalId:e for e in f.by_type('IfcWall')} for f in fs);assert all(len(d)==len(m.by_type('IfcWall')) for d,m in zip((c,r),fs))
 s=ifcopenshell.geom.settings();s.set('use-world-coords',True);t=ifcopenshell.geom.settings();t.set('use-world-coords',True);t.set('disable-opening-subtractions',True)
 stats=collections.Counter(); observations=[]
 for g in c.keys()&r.keys():
  x,y=c[g],r[g];_,f=mesh(s,x);_,rf=mesh(s,y);stats['exact_guid_wall_count']+=1
  if f!=0 or not rf:continue
  stats['candidate_zero_triangles_reference_nonzero']+=1
  l,lf=mesh(t,x);q,qf=mesh(t,y)
  if l is None or q is None or np.max(np.abs(l-q))>1e-6:continue
  stats['gross_wall_bounds_equal_after_disable_openings']+=1
  if len(x.HasOpenings)!=1 or len(y.HasOpenings)!=1:continue
  o=x.HasOpenings[0].RelatedOpeningElement;z=y.HasOpenings[0].RelatedOpeningElement
  if not o.Tag or o.Tag!=z.Tag:continue
  # This is a uniquely anchored same-Tag pair under exact GUID host,
  # not an unrestricted global Tag match. Verify no other same tag per file.
  if any(sum(1 for e in m.by_type('IfcOpeningElement') if e.Tag==o.Tag)!=1 for m in fs):continue
  ob,of=mesh(t,o);rb,rbf=mesh(t,z)
  if ob is None or rb is None:continue
  inside=lambda box,outer: bool(np.all(box[0]>=outer[0]-1e-6) and np.all(box[1]<=outer[1]+1e-6))
  stats['one_unique_same_tag_opening_in_each_exact_host']+=1;stats['candidate_opening_aabb_encompasses_wall_aabb']+=int(inside(l,ob));stats['reference_opening_aabb_encompasses_wall_aabb']+=int(inside(q,rb));
  observations.append({'wall_triangles_with_subtraction_candidate':f,'wall_triangles_with_subtraction_reference':rf,'gross_without_subtraction_candidate':lf,'gross_without_subtraction_reference':qf,'max_gross_wall_aabb_delta_m':float(np.max(np.abs(l-q))),'candidate_opening_aabb_span_minus_host_extent_m':list(map(float,(ob[1]-ob[0])-(l[1]-l[0]))),'reference_opening_aabb_span_minus_host_extent_m':list(map(float,(rb[1]-rb[0])-(q[1]-q[0])))})
 result={'schema_version':1,'candidate_sha256':PIN_CAND,'reference_sha256':PIN_REF,'counts':dict(stats),'observations':observations,'limits':'Kernel subtraction on/off proves zero vs positive mesh; AABB containment supports diagnosis, not exact Boolean/solid proof. No source-native cut derivation asserted. Exact GUID host and unique same-Tag opening under both hosts. No raw model coordinates or IDs.'}
 a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
