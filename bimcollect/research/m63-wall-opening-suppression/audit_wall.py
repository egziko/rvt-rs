#!/usr/bin/env python3
"""Independent aggregate native shape measurements and actual IFC delta audit.
Public inputs only. All output aggregate: no element/root GUIDs/coordinates.
Requires exact IFC4 unit assignment and exclusive direct instance Qto leaves.
"""
import argparse, collections, hashlib, json, math, sys
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
import ifcopenshell, ifcopenshell.geom, numpy as np
from quantity_oracle import dimensional_qtos,project_units
from verify_recovery_geometry import signatures
def require(condition,message):
    if not condition:raise ValueError(message)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def qto_map(f):
    results={}
    for r in f.by_type('IfcRelDefinesByProperties'):
        q=r.RelatingPropertyDefinition
        if not q.is_a('IfcElementQuantity'):continue
        require(len(r.RelatedObjects)==1,'shared Qto occurrence relation')
        obj=r.RelatedObjects[0]
        # Every quantity's explicit unit is included. The actual fork
        # exports typed quantities with project SI defaults.
        for leaf in q.Quantities:
            key=(obj.GlobalId,obj.is_a(),getattr(obj,'Tag',None),q.Name,leaf.Name)
            require(key not in results,'duplicate Qto leaf')
            require(leaf.Unit is None,'expected explicit project units')
            results[key]=(r.GlobalId,q.GlobalId,leaf.is_a(),tuple(leaf))
    return results
def full_graph(model):
    active=set()
    @lru_cache(maxsize=None)
    def fp(eid):
        require(eid not in active,"unexpected IFC forward graph cycle");active.add(eid)
        try:
            e=model.by_id(eid)
            return hashlib.sha256(json.dumps([e.is_a(),[value(v) for v in e]],
                separators=(",",":"),allow_nan=False).encode()).hexdigest()
        finally:active.remove(eid)
    def value(v):
        if isinstance(v,ifcopenshell.entity_instance):
            return ["entity",fp(v.id())] if v.id() else ["typed",v.is_a(),value(v.wrappedValue)]
        if isinstance(v,(tuple,list)):return [value(x) for x in v]
        return v
    return collections.Counter(fp(e.id()) for e in model)
def native_measure(meta,graphics):
    """Independent rational arithmetic on actual native GLine and side loop.
    Coordinates are exact binary64 file values interpreted as rationals;
    endpoint continuity is checked at the existing 1e-7 ft source bound.
    No candidate/revit-reference quantity is used to derive source quantities.
    """
    root=meta['objects'][0]['fields']; assert meta['status']=='complete_bounded_graph' and graphics['status']=='complete_bounded_graph'
    line=next(o['fields'] for o in meta['objects'] if o['class']=='GLine'); a=next(o['fields'] for o in meta['objects'] if o['class']=='VWallDriver')
    require(a['m_noJoinAtEnd']==[True,True] and not any(a[k] for k in ['m_controlJoinsSet','m_sideAlignments','m_sideJoins','m_midParams']),'unjoined wall source')
    origin=tuple(map(Fraction,line['m_origin'])); u=tuple(map(Fraction,line['m_dirVec'])); v=(-u[1],u[0],0); L=Fraction(line['m_endParams'][1])-Fraction(line['m_endParams'][0]);
    planes=[o['fields'] for o in meta['objects'] if o['class']=='Plane']; offsets=sorted(sum((Fraction(p['m_origin'][i])-origin[i])*v[i] for i in range(3)) for p in planes); width=offsets[-1]-offsets[0]; heights={Fraction(p['m_Envelope']['m_corners'][1][1]) for p in planes};require(len(heights)==1 and len(planes)==4 and width>0,'four source planes');H=heights.pop()
    g={o['token']:o for o in graphics['objects']};owner=graphics['objects'][0]; geom=[g[p['pointer_token']] for p in owner['fields']['m_subNodes'] if g[p['pointer_token']]['class']=='Geometry'];require(len(geom)==1,'one direct main carrier'); poly=[]
    for p in geom[0]['fields']['m_pFaces']:
        face=p['pointer_token'];f=g[face]['fields'];tag=f['m_GInfo']['m_tag'];
        if tag not in (5,6):continue
        loop=f['m_pFirstLoop']['pointer_token']; l=g[loop]['fields']; t=l['m_next']['pointer_token'];points=[];ends=[]
        while t!=loop:
            e=g[t]['fields'];side=[q['pointer_token'] for q in e['m_pFace']].index(face); require(e['m_interiorEdgePnts']==[],'straight native edges');v0,v1=(tuple(map(Fraction,x['uv'][side])) for x in e['m_firstAndLastEdgePnts']);ends.append((v0,v1));t=e['m_next'][side]['pointer_token']
        require(len(ends)==8,'eight-edge source side notch')
        close=lambda a,b:max(abs(float(a[i]-b[i])) for i in range(2))<1e-7
        for init in [False,True]:
            ring=[ends[0][int(init)]]; last=ends[0][int(not init)];ok=True
            for a,b in ends[1:]:
                if close(last,a)==close(last,b):ok=False;break
                ring.append(last);last=b if close(last,a) else a
            if ok and close(last,ring[0]):points.append(ring)
        require(len(points)==1,'unique source side orientation'); ring=points[0]
        area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1]))/2);poly.append(area)
    require(len(poly)==2 and abs(float(poly[0]-poly[1]))<1e-7,'both independently measured sides');net=(poly[0]+poly[1])/2;gross=L*H;require(gross>net>0,'positive door removal');ft=Fraction(381,1250)
    return dict(gross_m2=float(gross*ft**2),net_m2=float(net*ft**2),gross_m3=float(gross*width*ft**3),net_m3=float(net*width*ft**3),cut_m2=float((gross-net)*ft**2),cut_m3=float((gross-net)*width*ft**3))
def kernel(e,disable):
 settings=ifcopenshell.geom.settings();settings.set('use-world-coords',True);settings.set('disable-opening-subtractions',disable);created=ifcopenshell.geom.create_shape(settings,e);sh=created.geometry
 vertices=np.asarray(sh.verts,dtype=float).reshape(-1,3);tris=np.asarray(sh.faces,dtype=np.int64).reshape(-1,3);points,inv=np.unique(vertices,axis=0,return_inverse=True);tris=inv[tris]
 edges=collections.Counter();
 for a,b,c in tris.tolist():edges.update(((a,b),(b,c),(c,a)))
 require(len(points)>0 and all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()),'closed exact position welded directed edges')
 x,y,z=points[tris[:,0]],points[tris[:,1]],points[tris[:,2]]; norms=np.cross(y-x,z-x);require(np.all(np.linalg.norm(norms,axis=1)>0),'nondegenerate kernel triangles');vol=float(np.sum(np.einsum('ij,ij->i',x-points[0],np.cross(y-points[0],z-points[0])))/6);require(vol>0,'positive closed volume')
 # Oriented triangles in common world frame; explicit comparison independent of STEP numbering.
 def canonical(t):
  v=tuple(tuple(p) for p in points[t]);return min(v[i:]+v[:i] for i in range(3))
 triples=collections.Counter(canonical(t) for t in tris)
 return vol,triples,len(points),len(tris)
def main():
 p=argparse.ArgumentParser();p.add_argument('source_graph',type=Path);p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);a=p.parse_args()
 data={(r['id'],r['channel']):r for r in map(json.loads,a.source_graph.read_text().splitlines())};ids={k[0] for k in data};require(len(ids)==6 and all((i,ch) in data for i in ids for ch in (102,103)),'exact six source graph pins');phys={i:native_measure(data[i,102],data[i,103]) for i in ids}
 left=ifcopenshell.open(str(a.baseline/'model.ifc'));right=ifcopenshell.open(str(a.candidate/'model.ifc'));require(left.schema==right.schema=='IFC4' and project_units(left)==project_units(right),'schema/units');lm,rm=qto_map(left),qto_map(right);removed=set(lm)-set(rm);added=set(rm)-set(lm);fields={'GrossSideArea','GrossVolume'}
 require(not added and len(removed)==12 and {k[4] for k in removed}==fields and {int(k[2]) for k in removed}==ids and all(k[1]=='IfcWall' and k[3]=='Qto_WallBaseQuantities' for k in removed),'exact gross-only removals');require(all(lm[k]==rm[k] for k in rm),'all shared typed leaves unchanged')
 pre_sign,post_sign=signatures(left),signatures(right);require(pre_sign==post_sign,'all non-Qto graph signatures exact');results=[]
 for i in sorted(ids):
  owner=next(k[:4] for k in removed if int(k[2])==i);guid,cls,tag,qset=owner;x=left.by_guid(guid);y=right.by_guid(guid);p=phys[i];oldv,ot,ob=dimensional_qtos(x,project_units(left));newv,nt,nb=dimensional_qtos(y,project_units(right));
  close=lambda a,b:math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-7)
  require(close(oldv[qset,'GrossSideArea'],p['net_m2']) and close(oldv[qset,'GrossVolume'],p['net_m3']) and close(newv[qset,'NetSideArea'],p['net_m2']) and close(newv[qset,'NetVolume'],p['net_m3']),'old gross held net, preserved exact net')
  require(len(x.HasOpenings)==len(y.HasOpenings)==1 and len(x.HasOpenings[0].RelatedOpeningElement.HasFillings)==len(y.HasOpenings[0].RelatedOpeningElement.HasFillings)==1,'one actual filled void retained')
  for disable,target in [(True,p['gross_m3']),(False,p['net_m3'])]:
   u=kernel(x,disable);v=kernel(y,disable);require(u==v and close(u[0],target),'actual kernel pre/post exact and source-consistent')
  rel=[r for r in x.IsDefinedBy if r.RelatingPropertyDefinition.is_a('IfcElementQuantity') and r.RelatingPropertyDefinition.Name==qset];require(len(rel)==1 and rel[0].RelatedObjects==(x,),'exclusive owning Qto relation');group=rel[0].RelatingPropertyDefinition;leaves=[q for q in group.Quantities if q.Name in fields];require(len(leaves)==2 and tuple(left.get_inverse(group))==(rel[0],) and all(tuple(left.get_inverse(q))==(group,) for q in leaves),'exclusive gross leaf ownership');group.Quantities=tuple(q for q in group.Quantities if q not in leaves)
  for leaf in leaves:left.remove(leaf)
  results.append(p)
 agraph,bgraph=full_graph(left),full_graph(right);require(agraph==bgraph,'all remaining STEP entity graph fingerprints unchanged')
 pre=json.loads((a.baseline/'takeoff.json').read_text());post=json.loads((a.candidate/'takeoff.json').read_text());marks=post.pop('suppressed_quantities');require(len(marks)==12 and {int(m['element_id']) for m in marks}==ids and {m['field'] for m in marks}==fields,'12 explicit suppression provenance marks')
 for m in marks:
  require(m['method']=='native_2026_unjoined_single_door_notch_disproves_gross_equals_net' and close(m['prior_value'],phys[int(m['element_id'])]['net_m2' if m['field']=='GrossSideArea' else 'net_m3']),'explicit prior held value')
 cov0,cov1=pre.pop('coverage_by_class'),post.pop('coverage_by_class');r0,r1=pre.pop('elements'),post.pop('elements');require(pre==post and len(r0)==len(r1),'all unrelated report sections unchanged')
 for x,y in zip(r0,r1):
  if x['ifc_class']=='IFCWALL' and int(x['element_id']) in ids:
   require(set(y['missing_fields'])-set(x['missing_fields'])==fields and set(x['quantities'])-set(y['quantities'])==fields,'gross missing not replaced or zero-filled');x['quantities']={k:v for k,v in x['quantities'].items() if k not in fields};x['missing_fields']=y['missing_fields']
  require(x==y,'other element fields unchanged')
 require({k:v for k,v in cov0.items() if k!='IFCWALL'}=={k:v for k,v in cov1.items() if k!='IFCWALL'},'unrelated coverage unchanged')
 colors='color.json' if (a.baseline/'color.json').is_file() else 'colors.json';require(sha(a.baseline/colors)==sha(a.candidate/colors) and sha(a.baseline/'diagnostics.json')==sha(a.candidate/'diagnostics.json'),'color and diagnostics exact')
 print(json.dumps({'suppressed_fields':12,'source_positive_walls':6,'gross_area_sum_m2':sum(p['gross_m2'] for p in results),'held_gross_equals_net_area_sum_m2':sum(p['net_m2'] for p in results),'gross_volume_sum_m3':sum(p['gross_m3'] for p in results),'held_gross_equals_net_volume_sum_m3':sum(p['net_m3'] for p in results),'source_cut_volume_sum_m3':sum(p['cut_m3'] for p in results),'max_relative_gross_understatement':max(p['cut_m3']/p['gross_m3'] for p in results),'whole_existing_graph_exact_entities':sum(agraph.values()),'other_quantity_leaves_exact':len(rm),'actual_filled_voids_exact':6,'kernel_before_after_exact_source':12,'color_and_diagnostics_exact':True,'wall_coverage_before':cov0['IFCWALL'],'wall_coverage_after':cov1['IFCWALL']},indent=2))
if __name__=='__main__':main()
