"""Research-only selected native graph audit: pinned public 2026 house.
Proves the observed contradiction without reading a reference IFC.
The output is aggregate; retained graph JSON is a local input, not deliverable.
"""
import argparse,collections,hashlib,json,math
from pathlib import Path
from audit_serialized import inspect,sha
import ifcopenshell, ifcopenshell.geom, ifcopenshell.util.placement
FT=0.3048
EPS=1e-7 # feet, existing M63 source-proof tolerance

def close(a,b):return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=EPS
def match(a,b):return len(a)==len(b) and all(close(x,y) for x,y in zip(a,b))
def edge_eq(a,b):return (match(a[0],b[0]) and match(a[1],b[1])) or (match(a[0],b[1]) and match(a[1],b[0]))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def norm(a):return math.sqrt(dot(a,a))
def mid(a,b):return tuple((x+y)/2 for x,y in zip(a,b))
def line(f):
 p=f['m_origin'];d=f['m_dirVec'];t=f['m_endParams'];assert len(p)==len(d)==3 and len(t)==2 and all(math.isfinite(x) and abs(x)<100000 for x in p+d+t) and close(norm(d),1) and t[1]-t[0]>1e-3
 return tuple(tuple(p[k]+x*d[k] for k in range(3)) for x in t)
def ident(f):return f['m_id']['m_id64']
def ptr(f):return f['pointer_token']
def null(f):return ptr(f)==0 and f['class_tag'] is None
def same_edges(a,b):return len(a)==len(b) and all(sum(edge_eq(x,y) for y in b)==1 for x in a) and all(sum(edge_eq(x,y) for y in a)==1 for x in b)
def measure_ring(edges):
 assert len(edges)==4 and all(match(edges[i][1],edges[(i+1)%4][0]) for i in range(4));p=[a for a,b in edges];v=[sub(b,a) for a,b in edges]
 assert all(close(x[2],0) for x in v) and all(close(dot(v[i],v[(i+1)%4]),0) for i in range(4)) and match(v[0],[-x for x in v[2]]) and match(v[1],[-x for x in v[3]])
 return p,norm(v[0])*norm(v[1])
def unordered_ring(edges):
 for flip in (False,True):
  seg=[edges[0][::-1] if flip else edges[0]];remain=list(edges[1:]);ok=True
  while remain:
   hits=[(i,e if match(seg[-1][1],e[0]) else e[::-1]) for i,e in enumerate(remain) if match(seg[-1][1],e[0]) or match(seg[-1][1],e[1])]
   if len(hits)!=1:ok=False;break
   i,e=hits[0];remain.pop(i);seg.append(e)
  if ok and match(seg[-1][1],seg[0][0]):return seg
 raise AssertionError('unordered loop cannot be connected')
def eq_edges_z(a,b,z):return same_edges([tuple((p[0],p[1],z) for p in e) for e in a],b)
class Graph:
 def __init__(self,j):
  assert j['status']=='complete_bounded_graph';self.row=j;self.o=j['objects'];self.e=j['edges'];self.tokens={};
  for i,o in enumerate(self.o):
   t=o['token'];
   if t not in (0,1,4294967295): assert t not in self.tokens;self.tokens[t]=i
 def fields(self,i):return self.o[i]['fields']
 def link(self,i,p,c):
  e=[e for e in self.e if e['source_object_index']==i and e['pointer_offset']==p['offset']];assert len(e)==1,(i,p,c);e=e[0];j=e['target_object_index'];o=self.o[j]
  assert e['pointer_token']==ptr(p)==o['token'] and e['target_class_tag']==p['class_tag']==o['class_tag'] and o['class']==c
  return j
 def links(self,i,k,types):
  p=self.fields(i)[k];assert len(p)==len(types),(k,len(p),len(types));v=[self.link(i,x,c) for x,c in zip(p,types)];assert len(set(v))==len(v);return v
 def owner(self,c):
  f=self.fields(0);assert self.o[0]['class']==c and ident(f['m_id'])==self.row['id'];assert not f['m_dummy'] and not f['m_moribund'] and not f['m_locked'] and f['m_constrInfo']==[] and ptr(f['m_docAccess']['m_pDoc'])==1
  assert all(ident(f[k])==-1 for k in ('m_ownerDBViewId','m_unplacedOwnerId','m_demolishedPhaseId')) and ident(f['m_designOptionId'])==(-4 if c=='VarSketch' else -1);return f
 def root_graphics(self,c,types):
  f=self.fields(0);assert self.o[0]['class']=='GElement' and f['m_elementId']==self.row['id']==f['m_GInfo']['m_tag'] and f['m_gElemType']==3 and f['m_flags']==0 and ident(f['m_GInfo']['m_categoryId'])==c;return self.links(0,'m_subNodes',types)

def summary(p,n):
 s=json.loads(Path(p).read_text());assert s['selected_indexed_elements']==n and s['emitted_records']==s['complete_graph_records']==2*n and s['unsupported_graph_records']==s['current_records_outside_route']==s['graveyard_records']==0 and all(s[k]==[] for k in ('unread_partitions','routed_to_unread_partitions','requested_ids_absent_from_index','selected_ids_without_records','refused_graph_ids'))

def sketch(g,user,z,outer):
 f=g.owner('VarSketch');assert ident(f['m_userId'])==user and ident(f['m_createdPhaseId'])==-1 and f['m_isEdited']==0 and not any(f[k] for k in ('m_isSuspendedNew','m_flipXY','m_flipZ'))
 pl=g.fields(g.link(0,f['m_pPlane'],'Plane'));assert close(pl['m_origin'][2],z) and close(pl['m_xVec'][2],0) and close(pl['m_yVec'][2],0) and close(norm(pl['m_xVec']),1) and close(norm(pl['m_yVec']),1) and close(dot(pl['m_xVec'],pl['m_yVec']),0)
 n=5 if outer else 4;cs=g.links(0,'m_absorbedCurves',['GLine']*n);ds=g.links(0,'m_absorbedCurvesData',['CurveElemData']*n);rs=g.links(0,'m_elemRecs',['VarSketchLineSegObj']*n);mapping=f['m_curveObjIdxMap'];assert len(mapping)==n and len({ident(r['first']) for r in mapping})==n
 edges=[];spans=0
 for i,(c,d,r) in enumerate(zip(cs,ds,rs)):
  v=g.fields(r);m=mapping[i];assert m['second']==i and ident(m['first'])==ident(v['m_objId'])>0 and not v['m_unbounded'] and ptr(v['m_pSketch'])==2
  p=g.fields(d);assert null(p['m_oAssocProp']);e=line(g.fields(c));assert all(close(x[2],z) for x in e)
  if outer:
   if i<4:
    u=g.fields(g.link(d,p['m_oUserData'],'FloorCurveData'));assert all(not u[k] for k in ('m_bDirectionEdge','m_definesHeight','m_definingCurve')) and all(u[k]==0. for k in ('m_offset','m_concreteCantilever','m_steelCantilever'));edges.append(e)
   else:
    u=g.fields(g.link(d,p['m_oUserData'],'JoistSystemDirSpanData'));assert u['m_bDirectionEdge'];spans+=1
  else:assert null(p['m_oUserData']);edges.append(e)
 assert spans==int(outer);measure_ring(edges);return edges

def history(g,i,name,keylen):
 h=g.fields(i)[name];key='m_faceHist' if name=='m_faceHistTable' else 'm_edgeHist';out={x['m_id']:tuple(x[key]['m_keys']) for x in h};assert len(out)==len(h) and len(set(out.values()))==len(out) and all(len(k)==keylen for k in out.values());return out

def validate_floor(g,cut):
 r=g.owner('Floor');assert ident(r['m_createdPhaseId'])>0 and ident(r['m_assocLevelId'])>0 and all(null(r[k]) for k in ('m_hostObjMiscData','m_oGeomToElemMap','m_oDefiningFaceRefs','m_oUserData'));bottom,top=r['m_bottom'],r['m_top'];assert top>bottom
 st=g.link(0,r['m_geomSteps'],'GeomStepList');s=g.fields(st);assert ptr(s['m_pElem'])==2 and all(s[k]==[] for k in ('m_bRepCutOutGList','m_bRepPostCutOutGList','m_bRepTweakGList'));assert all(null(s[k]) for k in ('m_bRepAdjustSnapshot','m_bRepCutOutSnapshot','m_bRepPostCutOutSnapshot'))
 ref,=g.links(st,'m_nonBRepGList',['FloorRefPlanesGStep']);ex,edit=g.links(st,'m_bRepFormGList',['ExtrusionGStep','SlabShapeEditGStep']);adj=g.links(st,'m_bRepAdjustGList',['CutoutSketchGStep'] if cut else []);steps=[ref,ex,edit,*adj]; assert {i for i,o in enumerate(g.o) if o['class'].endswith('GStep')}==set(steps)
 for i in steps:assert ptr(g.fields(i)['m_pElem'])==2 and null(g.fields(i)['m_oExtraDatas'])
 ed=g.fields(edit);assert ed['m_dormant'] and all(ed[k]==[] for k in ('m_cornerVertices','m_interiorVertices','m_edgeVertices','m_explicitCreases','m_gPoints','m_faceHistTable','m_edgeHistTable'));assert not ed['m_mirrored']
 baseh=history(g,ex,'m_faceHistTable',3);basee=history(g,ex,'m_edgeHistTable',4);assert set(baseh.values())=={(1,-1,-1),(2,-1,-1),*((3,i,-1) for i in range(4))} and len(basee)==12
 helper,_,_,_,pattern=g.links(g.link(0,r['m_cellList'],'CellList'),'m_cells',['FloorExtrusionHelper','AnalyticalElementParametersCell','AnalyticalSpaceBoundingCell','LineSystemCell','CeilingAndFloorPatternHelper']);h=g.fields(helper);assert h['m_complete'] and all(g.fields(pattern)[k]==[] for k in ('m_PatternPositionMap','m_substituteFaceMap'))
 loop,=g.links(helper,'m_pCurveLoops',['CurveLoop']);assert not g.fields(loop)['m_open'];outer=[line(g.fields(x)) for x in g.links(loop,'m_curves',['GLine']*4)];assert all(close(p[2],top) for e in outer for p in e);measure_ring(outer)
 out={'outer':outer,'base_faces':baseh,'base_edges':basee,'top':top,'bottom':bottom,'type':ident(r['m_floorAttributesId']),'sketch':ident(h['m_sketchId']),'phase':ident(r['m_createdPhaseId'])}
 if not cut:assert null(s['m_bRepFormSnapshot']);return out
 c=adj[0];f=g.fields(c);assert f['m_isProjectOpening'] and f['m_isTrueBoolean'];out.update({'opening':ident(f['m_userId']),'cut_sketch':ident(f['m_sketchId']),'cut_faces':history(g,c,'m_faceHistTable',3),'cut_edges':history(g,c,'m_edgeHistTable',4)})
 cf=out['cut_faces'];assert len(cf)==12 and {v for v in cf.values() if v[0]!=5}==set(baseh.values()) and len([v for v in cf.values() if v[0]==5])==6
 assert len(out['cut_edges'])==32 and set(out['cut_edges']).isdisjoint(basee)
 snap=g.link(st,s['m_bRepFormSnapshot'],'SnapshotData');a=g.fields(snap);assert a['m_valid'] and not a['m_parseForGeometry'] and a['m_type']==0
 j,=g.links(snap,'m_geomTops',['GeometryTopology']);t=g.fields(j);assert t['m_complete'] and t['m_edgeBackupMgr']['m_edgeBackup']==t['m_faceBackupMgr']['m_faceBackup']==[] and t['m_geom']['m_pFaces']==t['m_geom']['m_pEdges']==[]
 face_rows=t['m_faces'];assert len(face_rows)==6 and {x['m_id'] for x in face_rows}==set(baseh);uses=collections.defaultdict(list)
 for face in face_rows:
  n,*es=face['m_edges'];assert n==len(es)==len(set(map(abs,es)))==4
  for edge in es:uses[abs(edge)-1].append(edge)
 assert set(uses)==set(basee) and all(len(v)==2 and v[0]==-v[1] for v in uses.values());return out

def graphics(g,proof,inner):
 cut=inner is not None;geo,=g.root_graphics(17871,['Geometry']);f=g.fields(geo);nf=12 if cut else 6;ne=32 if cut else 12
 assert f['m_flags']==7 and f['m_geometryTag']==-1 and f['m_sharedSurfInfo']==[];fs=g.links(geo,'m_pFaces',['Face']*nf);es=set(g.links(geo,'m_pEdges',['Edge']*ne));expected=set(proof['base_faces']);hist=set(proof['base_edges']);ghost=set()
 if cut:
  hist|=set(proof['cut_edges']);ghost={i for i,h in proof['cut_faces'].items() if h[0]==5 and h[1] in {t for t,h2 in proof['cut_faces'].items() if h2[0] in (1,2)}};active={i for i,h in proof['cut_faces'].items() if h[0]==5}-ghost;assert len(ghost)==2 and len(active)==4;expected|=active
 actual={};seen_loops=set();uses=collections.defaultdict(list);caps=[];walls=[];max_err=0.;plane_count=0
 for fi in fs:
  x=g.fields(fi);tag=x['m_GInfo']['m_tag'];assert tag not in actual and x['m_faceRegions']==[] and null(x['m_oBackgroundFilling']) and x['m_cutType']==0;actual[tag]=fi
  p=g.fields(g.link(fi,x['m_pSurf'],'Plane'));u=p['m_xVec'];v=p['m_yVec'];o=p['m_origin'];assert p['m_orientFlag'] and close(norm(u),1) and close(norm(v),1) and close(dot(u,v),0);plane_count+=1
  if tag in ghost:assert null(x['m_pFirstLoop']) and null(x['m_pGFilling']) and x['m_GInfo']['m_flags']==33284 and x['m_faceFlags_v9']==6;continue
  assert tag in expected and x['m_GInfo']['m_flags']==557572 and x['m_faceFlags_v9'] in (4,6);g.link(fi,x['m_pGFilling'],'GFilling');li=g.link(fi,x['m_pFirstLoop'],'EdgeLoop');face_loops=[]
  while True:
   assert li not in seen_loops;seen_loops.add(li);l=g.fields(li);token=g.o[li]['token'];assert not l['m_open'] and ptr(l['m_pFace'])==g.o[fi]['token'];prev=token;t=ptr(l['m_next']);seen=set();segments=[]
   while t!=token:
    i=g.tokens[t];assert i in es and i not in seen and len(seen)<4;seen.add(i);e=g.fields(i);assert e['m_GInfo']['m_tag'] in hist and e['m_interiorEdgePnts']==[];faces=[ptr(z) for z in e['m_pFace']];assert len(set(faces))==2 and g.o[fi]['token'] in faces;side=faces.index(g.o[fi]['token']);assert ptr(e['m_prev'][side])==prev
    seg=tuple(tuple(o[k]+u[k]*q['uv'][side][0]+v[k]*q['uv'][side][1] for k in range(3)) for q in e['m_firstAndLastEdgePnts']);assert len(seg)==2 and norm(sub(*seg))>1e-3;segments.append(seg);uses[i].append((fi,seg));prev=t;t=ptr(e['m_next'][side])
   assert prev==ptr(l['m_prev']) and len(segments)==4;face_loops.append(unordered_ring(segments))
   if null(l['m_nextLoop']):break
   li=g.link(li,l['m_nextLoop'],'EdgeLoop')
  if tag in (0,1):
   z=proof['bottom'] if tag==0 else proof['top'];assert len(face_loops)==(2 if cut else 1) and eq_edges_z(proof['outer'],face_loops[0],z)
   if cut:assert eq_edges_z(inner,face_loops[1],z)
   caps.append(tag)
  else:assert len(face_loops)==1;walls.append(face_loops[0])
 assert set(actual)==expected|ghost and set(caps)=={0,1} and len(walls)==(8 if cut else 4) and len(seen_loops)==(12 if cut else 6) and len(uses)==(24 if cut else 12)
 for i,v in uses.items():
  assert len(v)==2 and v[0][0]!=v[1][0] and edge_eq(v[0][1],v[1][1]);a,b=v[0][1],v[1][1];max_err=max(max_err,min(max(norm(sub(x,y)) for x,y in zip(a,b)),max(norm(sub(x,y)) for x,y in zip(a,b[::-1]))))
 dormant=es-set(uses);assert len(dormant)==(8 if cut else 0)
 for i in dormant:
  e=g.fields(i);assert e['m_GInfo']['m_tag'] in hist and all(ptr(x)==0 for x in e['m_next']+e['m_prev']) and e['m_interiorEdgePnts']==[];assert all(ptr(x) in {g.o[actual[t]]['token'] for t in expected|ghost} for x in e['m_pFace']);assert all(math.isfinite(v) for a in e['m_firstAndLastEdgePnts'] for p in a['uv'] for v in p)
 assert len({g.fields(i)['m_GInfo']['m_tag'] for i in es})==ne
 # Every independent outer/inner wall extrusion has one exact physical side loop.
 z0=proof['bottom'];z1=proof['top'];expected_walls=[]
 for e in proof['outer']+(inner or []):
  a,b=e;c=(a[0],a[1],z0);d=(b[0],b[1],z0);e=(a[0],a[1],z1);f=(b[0],b[1],z1);expected_walls.append([(c,d),(d,f),(f,e),(e,c)])
 assert all(sum(same_edges(a,b) for b in walls)==1 for a in expected_walls) and all(sum(same_edges(a,b) for a in expected_walls)==1 for b in walls)
 return {'active_faces':len(expected),'ghost_faces':len(ghost),'active_edges':len(uses),'dormant_edges':len(dormant),'complete_loops':len(seen_loops),'max_reciprocal_endpoint_error_feet':max_err,'all_sides_match_authored_profile':True}

def audit(args,mutate=None):
 source_sha='401eb1c3445f1bbbded0fc305a5751058f688df8d6407507808ff47461fcbfae';assert sha(args.source)==source_sha and sha(args.ifc)=='d1721d3041aefd490479bab0c09534f927a0d2b1597f510255aa3c0d835e858c'
 summary(args.graphs/'floors.local.summary.json',2);summary(args.graphs/'linked.local.summary.json',5);rows=[json.loads(l) for p in ('floors.local.jsonl','linked.local.jsonl') for l in (args.graphs/p).read_text().splitlines()];
 if mutate: mutate(rows)
 d={(x['id'],x['channel']):Graph(x) for x in rows};assert len(d)==len(rows)==14
 m=inspect(args.ifc);model=ifcopenshell.open(str(args.ifc));settings=ifcopenshell.geom.settings();settings.set('use-world-coords',True);by_slabs=[x for x in d.values() if x.row['class']=='Floor' and x.row['channel']==102];assert len(by_slabs)==2
 results=[]
 for g in by_slabs:
  i=g.row['id'];cut=any(x['class']=='CutoutSketchGStep' for x in g.o);f=validate_floor(g,cut);t=d[f['type'],102];tr=t.owner('FloorAttributes');cs=t.fields(t.link(0,tr['m_pCompoundStructure'],'CompoundStructure'));assert null(cs['m_oVertRegStructure']) and cs['m_variableLayerIdx']==-1 and cs['m_openingWrapping']==0 and cs['m_endCap']==3 and len(cs['m_layers'])==1;layer=cs['m_layers'][0];assert ident(layer['m_profileId'])==-1 and close(layer['m_layerWidth'],f['top']-f['bottom']);outer=sketch(d[f['sketch'],102],i,f['top'],True);assert same_edges(outer,f['outer']);_,area=measure_ring(outer);inner=None;hole=0.
  if cut:
   op=d[f['opening'],102];r=op.owner('Opening');assert len(op.o)==1 and ident(r['m_hostId'])==i and ident(r['m_sketchId'])==f['cut_sketch'] and ident(r['m_createdPhaseId'])==f['phase'] and r['m_transparent3d'] and null(r['m_oRectOpeningData']) and null(r['m_geomSteps']);inner=sketch(d[f['cut_sketch'],102],f['opening'],f['bottom'],False);pts,hole=measure_ring(inner);outerpts,_=measure_ring(outer);assert all(min(p[k] for p in outerpts)+EPS<x[k]<max(p[k] for p in outerpts)-EPS for k in (0,1) for x in pts)
   q=d[f['opening'],103];ls=[line(q.fields(j)) for j in q.root_graphics(49575,['GLine']*12)];assert len(q.o)==13;low=[e for e in ls if all(close(p[2],f['bottom']-.02) for p in e)];high=[e for e in ls if all(close(p[2],f['top']+.02) for p in e)];vert=[e for e in ls if close(min(p[2] for p in e),f['bottom']) and close(max(p[2] for p in e),f['top'])];assert eq_edges_z(inner,low,f['bottom']-.02) and eq_edges_z(inner,high,f['top']+.02) and same_edges(vert,[((p[0],p[1],f['bottom']),(p[0],p[1],f['top'])) for p in pts]);
  proof=graphics(d[i,103],f,inner);assert d[i,103].row['default_guid']==g.row['default_guid'];e=model.by_guid(g.row['default_guid']);assert e.is_a('IfcSlab') and e.Tag==str(i)
  pts=[p for edge in outer+(inner or []) for p in edge[:1]];expected={tuple([p[0]*FT,p[1]*FT,z*FT]) for p in pts for z in (f['bottom'],f['top'])};matrix=ifcopenshell.util.placement.get_local_placement(e.ObjectPlacement);item=e.Representation.Representations[0].Items[0];serialized={tuple(float(v) for v in (matrix @ [*p,1])[:3]) for p in item.Coordinates.CoordList};shape=ifcopenshell.geom.create_shape(settings,e).geometry;kernel=set(zip(*[iter(shape.verts)]*3))
  def vertex_error(verts):
   assert len(verts)==len(expected) and all(sum(match(x,y) for y in verts)==1 for x in expected) and all(sum(match(x,y) for x in expected)==1 for y in verts);return max(min(norm(sub(x,y)) for y in verts) for x in expected)
  proof['source_to_serialized_vertex_error_m']=vertex_error(serialized);proof['source_to_kernel_vertex_error_m']=vertex_error(kernel);volume=(area-hole)*(f['top']-f['bottom'])*FT**3;row=m['slabs'][int(cut)];assert math.isclose(row['serialized']['volume_m3'],volume,abs_tol=1e-10);results.append({'cut':cut,'source_outer_area_m2':area*FT**2,'source_void_area_m2':hole*FT**2,'source_depth_m':(f['top']-f['bottom'])*FT,'source_net_volume_m3':volume,'typed_existing_net_m3':row['typed']['NetVolume'],'serialized_geometry_m3':row['serialized']['volume_m3'],'kernel_geometry_m3':row['kernel']['volume_m3'],'topology':proof})
 assert len(results)==2 and sum(x['cut'] for x in results)==1 and sha(args.source)==source_sha
 return {'source_sha256':source_sha,'ifc_sha256':sha(args.ifc),'source_complete_records':len(rows),'slabs':results}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--ifc',required=True,type=Path);p.add_argument('--graphs',required=True,type=Path);print(json.dumps(audit(p.parse_args()),indent=2))
