#!/usr/bin/env python3
"""Independently verify M24 current rectangular shaft owner/route proof.
Consume only local source-probe JSONL. Emit aggregate, not native IDs or coordinates.
"""
import argparse,collections,hashlib,json,math,pathlib
SOURCE="dbffd4f58536a3fa1617529e195a162979ed7bd6ba78ec2426195933a63c6d4f"
EPS=1e-6
def require(x,msg):
 if not x:raise ValueError(msg)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rectangle(bounds,lines):
 if len(lines)!=4 or len(bounds)!=6 or not all(map(math.isfinite,bounds)) or any(bounds[j+3]-bounds[j]<=2*EPS for j in range(3)):return False
 def corner(p):
  if len(p)!=3 or not all(map(math.isfinite,p)) or abs(p[2]-bounds[2])>EPS:return None
  c=0
  for j in range(2):
   lo=abs(p[j]-bounds[j])<=EPS;hi=abs(p[j]-bounds[j+3])<=EPS
   if lo==hi:return None
   if hi:c|=1<<j
  return c
 edges=[]
 for a,b in lines:
  i,j=corner(a),corner(b)
  if i is None or j is None:return False
  edges.append(tuple(sorted((i,j))))
 return len(set(edges))==4 and set(edges)=={(0,1),(0,2),(1,3),(2,3)}
def covers(shaft,floor):
 return all(map(math.isfinite,shaft+floor)) and all(shaft[i+3]>shaft[i] and floor[i+3]>floor[i] for i in range(3)) and all(floor[i]+EPS<shaft[i] and shaft[i+3]+EPS<floor[i+3] for i in range(2)) and floor[2]>=shaft[2]-EPS and floor[5]<=shaft[5]+EPS
def audit(source,probe):
 require(sha(source)==SOURCE,"wrong pinned public RVT")
 rows=[json.loads(l) for l in probe.read_text().splitlines()]
 by=collections.defaultdict(list)
 for r in rows:by[r['stage']].append(r)
 def single(s):
  require(len(by[s])==1,"ambiguous source stage "+s)
  return by[s][0]
 table=single('table');require(table['ids']==table['records']==9069 and table['widths']==[40],"table evidence")
 sh=single('shaft');shaft,=sh['ids'];require(sh['records']==1,"ambiguous shaft frame")
 sk=single('sketch');sketch,=sk['ids'];require(sk['count']==1,"ambiguous shaft sketch")
 selection=single('selection');children=set(selection['curves']);hosts=set(selection['hosts'])
 require(len(children)==len(selection['curves'])==15 and len(hosts)==len(selection['hosts'])==10,"owner counts")
 expected={shaft,sketch}|children|hosts
 require(len(expected)==27,"overlapping source owner cohort")
 graph={r['id']:r for r in by['graph']};require(set(graph)==expected and len(graph)==len(by['graph']),"graph owner census")
 require(all(r['channel']==102 and r['status']=='complete_bounded_graph' and r['stream']=='Partitions/1' for r in graph.values()),"incomplete current graph")
 summary=single('summary')['summary'];require(summary['complete_graph_records']==27 and summary['current_records_outside_route']==0 and not summary['unread_partitions'] and not summary['routed_to_unread_partitions'],"current-route proof incomplete")
 require(single('end')['unread']==0,"unread source streams")
 frames={r['id']:r for r in by['frame']}
 require(len(frames)==len(by['frame']),"duplicate current frames")
 curves={i for i,r in frames.items() if i in children and r['category']==-2000045}
 require(len(curves)==4 and set(frames)=={shaft}|curves|hosts,"exact source boundary frame census")
 require(graph[shaft]['class']=='ShaftOpening' and graph[shaft]['owner']==-1 and graph[sketch]['class']=='VarSketch' and graph[sketch]['owner']==shaft,"source shaft owner")
 require(all(graph[i]['owner']==sketch and graph[i]['class']=='CurveElem' for i in curves),"source curve owner")
 require(all(graph[i]['owner']==sketch and graph[i]['class'] in ('SketchPlane','LinearDimString') for i in children-curves),"ambiguous noncurve child")
 require(all(graph[i]['owner']==-1 and graph[i]['class']=='Floor' for i in hosts),"source Floor owners")
 copies=single('lists')['copies'];require(list(copies)==[str(shaft)] and copies[str(shaft)]==[[sketch,1,sorted(curves)]],"strict sketch list")
 lines={r['id']:r for r in by['line'] if r['id'] in curves};require(set(lines)==curves,"missing boundary line")
 for i,r in frames.items():
  require(r['exported'] and r['design_option'] is None,"frame placement flags")
 sb=frames[shaft]['bbox']
 require(frames[shaft]['has_volume'] and frames[shaft]['refs_has_sketch'],"shaft bbox/reference")
 edges=[]
 for i,r in lines.items():
  a,b=r['start'],r['end'];f=frames[i]
  require(f['owner_reference']==shaft and f['refs_has_sketch'],"curve frame owner/refs")
  require(all(abs(f['bbox'][j]-min(a[j],b[j]))<=EPS and abs(f['bbox'][j+3]-max(a[j],b[j]))<=EPS for j in range(3)),"curve frame bounds")
  edges.append([a,b])
 require(rectangle(sb,edges),"strict rectangular boundary")
 for i in hosts:
  f=frames[i]
  require(f['refs_has_shaft'] and f['refs_has_sketch'] and covers(sb,f['bbox']),"source host frame/containment")
 return {"scope":"current exact public 2027 source only; no new geometry/quantity/void relationship claim","source_sha256":SOURCE,"source_probe_sha256":sha(probe),"current_declared_records":table['records'],"native_shaft_count":1,"native_varsketch_count":1,"native_boundary_curves":4,"native_noncurve_child_classes":dict(collections.Counter(graph[i]['class'] for i in children-curves)),"native_current_owner_graph_count":len(graph),"native_current_owner_route_exact":True,"native_current_owner_graph_classes":dict(collections.Counter(r['class'] for r in graph.values())),"strict_source_rectangular_boundary":True,"strict_native_floor_host_refs_and_containment_count":len(hosts),"unread_source_streams":0}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('source','probe','output'):p.add_argument(k,type=pathlib.Path)
 a=p.parse_args()
 with a.output.open('x') as f:f.write(json.dumps(audit(a.source,a.probe),indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
