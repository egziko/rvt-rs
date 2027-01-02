"""Measure only direct slab tessellations on the pinned public 2026 house.
This is a geometry/quantity discrepancy screen, not native authoring proof.
"""
from pathlib import Path
from collections import Counter
import argparse, hashlib, json, math
import ifcopenshell, ifcopenshell.geom, ifcopenshell.util.unit

def sha(p):
 with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def cross(a,b): return tuple(a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3))
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def volume_area(tris):
 edges=Counter((u,v) for a,b,c in tris for u,v in ((a,b),(b,c),(c,a)))
 assert all(a!=b and n==1 and edges[b,a]==1 for (a,b),n in edges.items())
 assert len({tuple(sorted(tri)) for tri in tris})==len(tris)
 z_values=sorted({p[2] for t in tris for p in t}); assert len(z_values)==2
 caps=[0.,0.];side=vol=0.
 for a,b,c in tris:
  normal=cross(sub(b,a),sub(c,a));ar=math.sqrt(dot(normal,normal))/2;assert ar>0
  if a[2]==b[2]==c[2]: caps[z_values.index(a[2])]+=ar
  else: assert math.isclose(normal[2],0.,abs_tol=1e-12);side+=ar
  vol+=dot(a,cross(b,c))/6
 assert math.isclose(caps[0],caps[1],abs_tol=1e-10)
 assert math.isclose(abs(vol),caps[0]*(z_values[1]-z_values[0]),abs_tol=1e-8)
 return {'unique_vertices':len({p for t in tris for p in t}),'triangles':len(tris),'oriented_closed':True,'cap_areas_m2':caps,'depth_m':z_values[1]-z_values[0],'side_area_m2':side,'volume_m3':abs(vol)}
def inspect(path):
 f=ifcopenshell.open(str(path)); assert f.schema=='IFC4'; assert ifcopenshell.util.unit.calculate_unit_scale(f)==1.0
 settings=ifcopenshell.geom.settings(); rows=[]
 for e in f.by_type('IfcSlab'):
  assert len(e.Representation.Representations)==1
  rep=e.Representation.Representations[0]; assert rep.RepresentationIdentifier=='Body' and len(rep.Items)==1
  item=rep.Items[0]; assert item.is_a('IfcTriangulatedFaceSet') and not item.PnIndex
  p=item.Coordinates.CoordList; tris=[tuple(tuple(p[i-1]) for i in t) for t in item.CoordIndex]; source=volume_area(tris)
  shape=ifcopenshell.geom.create_shape(settings,e).geometry;vs=list(zip(*[iter(shape.verts)]*3));ts=list(zip(*[iter(shape.faces)]*3)); ktris=[tuple(tuple(round(x,9) for x in vs[i]) for i in t) for t in ts]; kernel=volume_area(ktris)
  for key in ['depth_m','volume_m3','side_area_m2']: assert math.isclose(source[key],kernel[key],abs_tol=1e-8)
  qsets=[rel.RelatingPropertyDefinition for rel in e.IsDefinedBy if rel.is_a('IfcRelDefinesByProperties') and rel.RelatingPropertyDefinition.is_a('IfcElementQuantity') and rel.RelatingPropertyDefinition.Name=='Qto_SlabBaseQuantities'];assert len(qsets)==1
  values={q.Name: q[3] for q in qsets[0].Quantities}; assert len(values)==len(qsets[0].Quantities);assert all(q.Unit is None for q in qsets[0].Quantities)
  assert not e.HasOpenings
  assert e.Tag is not None
  bbox=((max(v[k] for v in p)-min(v[k] for v in p)) for k in range(3)); a,b,z=bbox
  rows.append({'serialized':source,'kernel':kernel,'typed':values,'bbox_volume_m3':a*b*z,'net_overstatement_m3':values.get('NetVolume',0)-source['volume_m3']})
 return {'artifact_sha256':sha(path),'schema':f.schema,'slabs':sorted(rows,key=lambda r:r['serialized']['triangles'])}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('ifc',type=Path);a=p.parse_args();print(json.dumps(inspect(a.ifc),indent=2))
