#!/usr/bin/env python3
"""Exact source-adjacency cuboid item check, no whole-body or Qto admission."""
import argparse, collections, json, pathlib, sys
import numpy as np, ifcopenshell, ifcopenshell.util.element
here=pathlib.Path(__file__).resolve()
repo=here.parent.parent
if not (repo/'tools'/'re').is_dir():
 repo=repo/'m13-base'
sys.path.insert(0,str(repo/'tools'/'re'))
sys.path.insert(0,str(repo/'bimcollect'))
import audit_m12_carrier_shells as m12
from ifc_common import site_frame,lost_items
from mesh_bodies_vs_ifc import surface_distance
m12.site_frame=site_frame
m12.lost_items=lost_items
m12.surface_distance=surface_distance
from audit_m12_carrier_shells import require,sha,triangles,tri_census,score,bounds,ifc_product,ROOTS,PINS
def main():
 p=argparse.ArgumentParser();p.add_argument('kind',choices=['concrete','timber']);p.add_argument('rvt');p.add_argument('reference');p.add_argument('probe');p.add_argument('baseline',nargs='?');a=p.parse_args()
 require((sha(a.rvt),sha(a.reference))==PINS[a.kind][:2],'unmeasured fixture pins')
 rows=[json.loads(l) for l in open(a.probe)]
 one=lambda k:[r for r in rows if r['kind']==k]
 require(len(one('component_proof'))==len(one('registry'))==len(one('owner'))==1,'source witness count')
 require(one('registry')[0]['schema_sha256']=='0bfb947b3c9a0cec2ea9692873e3b0325f1c9387caaffddbce4cc2509e77cf21','schema pin')
 owner=one('owner')[0];require(owner['identity']['element_id']==1360349 and owner['source']['body_sha256']=='7a2717a9a60a0a2c391a265b5f7bf57dc966833d08b1e7f44054914db496d312','bounded owner digest')
 comp=one('component_proof')[0]
 require(comp['groups']==[list(range(398,404)),list(range(404,410))] and comp['native_face_tags']==[[250,255,260,263,265,267],[268,273,278,281,283,285]],'component source identity')
 require(comp['carrier']==73 and comp['edges']==24 and comp['faces']==12,'source topology count')
 ptr=collections.Counter(r['proof'] for r in one('pointer_witness'))
 require(ptr=={'schema_external_same_owner_unique_token':168,'schema_owning_exact_graph_edge':24,'null':12},'pointer evidence count')
 require(len(one('face_edge_source'))==48,'face/edge incidence count')
 selec=collections.defaultdict(list);face=collections.defaultdict(list)
 for r in one('carrier_selection'): selec[r['root']].append(r)
 for r in one('source_cuboid_face'): face[r['root']].append(r)
 require(set(selec)==set(face)==ROOTS,'root set')
 m=ifcopenshell.open(a.reference); b=ifcopenshell.open(a.baseline) if a.baseline else None
 out=[]
 for root in sorted(ROOTS):
  require(len(selec[root])==1 and len(face[root])==12,'root component count')
  s=selec[root][0]; require(s['source_owner_digest']==owner['source']['body_sha256'] and s['carrier']==73 and s['root_source']['body_sha256'],'selected current source')
  tf=np.array(s['transform'],dtype=float);require(tf.shape==(4,4) and np.isfinite(tf).all() and np.linalg.det(tf[:3,:3])>0,'transform reflection or singularity')
  exact={}
  for i,g in enumerate(comp['groups']):
   f=[r for r in face[root] if r['component']==i]
   require(sorted(r['face_index'] for r in f)==g and sorted(r['face_tag'] for r in f)==comp['native_face_tags'][i],'wrong source face membership')
   require(all(r['carrier']==73 and r['source_owner']==1360349 for r in f),'source primitive owner')
   exact[i]=np.concatenate([triangles(r) for r in f])
  guid,_,parts=ifc_product(m,root,True)
  if b:require(ifc_product(b,root)[0]==guid,'baseline/native GUID mismatch')
  choices={i:[k for k,t in parts.items() if np.max(np.abs(bounds(x)-bounds(t)))<=m12.BOX_TOL] for i,x in exact.items()}
  require(all(len(v)==1 for v in choices.values()) and choices[0]!=choices[1],'ambiguous distinct native IFC item association')
  results=[]
  for i,t in exact.items():
   ref_id=choices[i][0]; tr=parts[ref_id]
   xc,rc=tri_census(t)[0],tri_census(tr)[0]
   require(xc['single_connected_edge_closed'] and rc['single_connected_edge_closed'],'component not separately closed')
   require(xc['signed_orientation']==rc['signed_orientation']=='positive','component orientation')
   r=score(t,tr)
   require(r['worst_sample_mm']<=m12.STRICT,'reference sample deviation exceeds established strict gate')
   results.append(dict(component=i,source_faces=comp['groups'][i],source_tags=comp['native_face_tags'][i],reference_item=int(ref_id),candidate=xc,reference=rc,surface=r))
  out.append(dict(root=root,guid=guid,components=results))
 print(json.dumps(dict(kind=a.kind,source_digest=owner['source']['body_sha256'],pointer_proofs=dict(ptr),reference_pin=sha(a.reference),
  roots=len(out),exact_closed_component_matches=sum(len(x['components']) for x in out),strict_gate_mm=m12.STRICT,worst_sample_mm=max(c['surface']['worst_sample_mm'] for x in out for c in x['components']),results=out,body_union_admission=False,quantity_admission=False),indent=2))
if __name__=='__main__':main()
