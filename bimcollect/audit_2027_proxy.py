#!/usr/bin/env python3
"""Validate Revit 2027 proxy holdouts using independent emitted-shell topology.

Usage: audit_2027_proxy.py ORACLE_DIR BASELINE.ifc CANDIDATE.ifc REFERENCE.ifc TAKEOFF.json
"""
import sys, json, math
from collections import defaultdict, Counter
sys.path.insert(0,sys.argv[1])
import ifcopenshell
import ifcopenshell.geom, ifcopenshell.util.shape, ifcopenshell.util.element
from proxy_surface_oracle import reference_proxy_closed_surface_area
from quantity_oracle import dimensional_qtos, project_units

baseline,candidate,reference=map(ifcopenshell.open,sys.argv[2:5])
assert reference.schema=='IFC4'
assert reference.header.file_name.originating_system=='Autodesk - Revit 27.3.0.28 (ENU) - 27.3.0.28'
rows=json.load(open(sys.argv[5])).get('recovered_quantities',[])
QTO='Qto_BuildingElementProxyQuantities'
AREA=(QTO,'NetSurfaceArea'); VOL=(QTO,'NetVolume')
METHODS={'single':'native_proxy_closed_planar_surface_with_held_volume','disjoint':'native_proxy_disjoint_closed_planar_surfaces_with_held_volume'}
def by_guid(model):
    values=model.by_type('IfcBuildingElementProxy')
    out={v.GlobalId:v for v in values}
    assert len(values)==len(out), 'duplicate IFC proxy GUID'
    return out
b,c,r=map(by_guid,(baseline,candidate,reference))
assert set(b)==set(c)==set(r), (len(b),len(c),len(r))
tags=[x.Tag for x in c.values()]
assert len(tags)==len(set(tags)) and all(t and str(t).isdigit() for t in tags)
units=list(map(project_units,(baseline,candidate,reference)))
expected={'single':10,'disjoint':20,'ambiguous':10} if 'office-2027' in sys.argv[4] else {'single':12,'disjoint':24,'ambiguous':12}
assert len(c)==sum(expected.values()), len(c)
settings=ifcopenshell.geom.settings()

def classify(element):
    owner=ifcopenshell.geom.create_shape(settings,element)
    geometry=owner.geometry
    raw=list(geometry.verts)
    pts=[tuple(raw[i:i+3]) for i in range(0,len(raw),3)]
    indices=list(geometry.faces)
    faces=[tuple(indices[i:i+3]) for i in range(0,len(indices),3)]
    # independently recover complete edge-connected shells. Geometry uses m.
    # IFC tessellation is welded by default; weld exact-compatible coordinates
    # at 1e-8m, tighter than converter's 1e-6ft, to ignore repeated vertices.
    keys=[tuple(round(v/1e-8) for v in p) for p in pts]
    xyz={}
    for key,p in zip(keys,pts):
        xyz.setdefault(key,p)
    tris=[tuple(keys[i] for i in f) for f in faces]
    if any(len(set(t))!=3 for t in tris):return ('ambiguous',0.,0.)
    edges=defaultdict(list)
    for i,(a,b_,c_) in enumerate(tris):
        for u,v in ((a,b_),(b_,c_),(c_,a)):
            edges[tuple(sorted((u,v)))].append((i,u,v))
    if any(len(es)!=2 or es[0][1:]!=es[1][1:][::-1] for es in edges.values()):
        return ('ambiguous',0.,0.)
    adj=defaultdict(set)
    for es in edges.values():
        i,j=es[0][0],es[1][0]
        adj[i].add(j);adj[j].add(i)
    unseen=set(range(len(tris)));comps=[]
    while unseen:
        todo=[unseen.pop()];component=[]
        while todo:
            i=todo.pop();component.append(i)
            for j in adj[i]&unseen:
                unseen.remove(j);todo.append(j)
        comps.append(component)
    areas=[];volumes=[];boxes=[]
    for comp in comps:
        ids={key for i in comp for key in tris[i]}
        xyzs=[xyz[k] for k in ids]
        mn=tuple(min(p[j] for p in xyzs) for j in range(3))
        mx=tuple(max(p[j] for p in xyzs) for j in range(3))
        boxes.append((mn,mx))
        o=xyzs[0]
        aa=[]; vv=[]
        for i in comp:
            (x,y,z)=[xyz[v] for v in tris[i]]
            u=tuple(a-b for a,b in zip(y,x));v=tuple(a-b for a,b in zip(z,x))
            n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            aa.append(math.hypot(*n)/2)
            vv.append(math.fsum((a-b)*c for a,b,c in zip(x,o,n))/6)
        areas.append(math.fsum(aa));volumes.append(math.fsum(vv))
    if any(not math.isfinite(x) or x<=0 for x in areas) or any(abs(v)<=1e-12 for v in volumes):
        return ('ambiguous',0.,0.)
    if len(comps)==1:
        cls='single'
    elif len(set(v>0 for v in volumes))==1 and all(any(a[1][d]+3.048e-7<b_[0][d] or b_[1][d]+3.048e-7<a[0][d] for d in range(3)) for i,a in enumerate(boxes) for b_ in boxes[i+1:]):
        cls='disjoint'
    else: cls='ambiguous'
    return (cls,math.fsum(areas),abs(math.fsum(volumes)))

proxyrows={row['ifc_global_id']:row for row in rows if row['method'] in METHODS.values()}
assert len(proxyrows)==sum(row['method'] in METHODS.values() for row in rows)
class_counts=Counter(); method_counts=Counter(); ref_errors=[]; qa_errors=[]; candidate_errors=[]; vol_errors=[]; vol_abs_errors=[]; eligible=set(); refused=[]
for guid,be in b.items():
    ce,re=c[guid],r[guid]
    assert be.is_a()==ce.is_a()==re.is_a()=='IfcBuildingElementProxy'
    assert str(be.Tag)==str(ce.Tag)==str(re.Tag),(guid,be.Tag,ce.Tag,re.Tag)
    for entity in (be,ce):
        psets=ifcopenshell.util.element.get_psets(entity,psets_only=True,should_inherit=False)
        assert [p['BodySource'] for p in psets.values() if 'BodySource' in p]==['saved_graphics_mesh']
    assert reference_proxy_closed_surface_area(re) is not None
    qb,ub,xb=dimensional_qtos(be,units[0]);qc,uc,xc=dimensional_qtos(ce,units[1]);qr,ur,xr=dimensional_qtos(re,units[2],reference=True)
    assert AREA not in qb and AREA not in xb and AREA in qr and AREA not in xr
    assert VOL in qb and VOL in qc and VOL in qr and VOL not in xb and VOL not in xc and VOL not in xr
    assert qb[VOL]==qc[VOL] and ub[VOL]==uc[VOL]==ur[VOL]=='m3'
    cls,area,volume=classify(be);class_counts[cls]+=1
    if cls=='ambiguous':
        assert guid not in proxyrows and AREA not in qc and AREA not in xc
        refused.append(str(be.Tag));continue
    eligible.add(guid)
    assert AREA in qc and AREA not in xc and uc[AREA]==ur[AREA]=='m2'
    row=proxyrows[guid]
    assert row['method']==METHODS[cls] and row['ifc_class']=='IFCBUILDINGELEMENTPROXY' and row['qto_set']==QTO and row['field']=='NetSurfaceArea' and row['unit']=='m2' and str(row['element_id'])==str(ce.Tag)
    assert math.isclose(row['value'],qc[AREA],rel_tol=1e-12,abs_tol=5.1e-7)
    owner=ifcopenshell.geom.create_shape(settings,re)
    actual=ifcopenshell.util.shape.get_area(owner.geometry)
    assert actual>0 and math.isfinite(actual)
    ref_errors.append(abs(row['value']-qr[AREA])/qr[AREA]);qa_errors.append(abs(row['value']-actual)/actual);candidate_errors.append(abs(row['value']-area)/area);vol_errors.append(abs(volume-qb[VOL])/qb[VOL]);vol_abs_errors.append(abs(volume-qb[VOL]));method_counts[row['method']]+=1
    assert abs(volume-qb[VOL]) <= 5.1e-7, 'six-decimal held volume discrepancy'
    assert math.isclose(row['value'],qr[AREA],rel_tol=1e-4,abs_tol=5.1e-7)
    assert math.isclose(row['value'],actual,rel_tol=1e-4,abs_tol=5.1e-7)
    assert math.isclose(row['value'],area,rel_tol=1e-4,abs_tol=5.1e-7)
assert set(proxyrows)==eligible
assert class_counts==expected,class_counts
print(json.dumps({'proxy_count':len(c),'native_geometry_class':class_counts,'method_counts':method_counts,'withheld_count':len(refused),'all_proxy_identity_and_prior_volume_exact':True,'max_explicit_qto_rel_error':max(ref_errors),'max_reference_geometry_rel_error':max(qa_errors),'max_candidate_geometry_rel_error':max(candidate_errors),'max_prior_volume_rel_error':max(vol_errors),'max_prior_volume_abs_error_m3':max(vol_abs_errors)},indent=2))
