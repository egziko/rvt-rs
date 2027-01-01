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
def exact_profile(g):
    """Independent exact rational shoelace from source-owned axis lines."""
    root=g['objects'][0]['fields']
    ident=root['m_id']['m_id']['m_id64']
    require(g['class']=='Floor' and g['channel']==102 and g['status']=='complete_bounded_graph','source graph scope')
    pts=[]
    helper=[o for o in g['objects'] if o['class']=='FloorExtrusionHelper']
    require(len(helper)==1 and helper[0]['fields']['m_complete'] is True,'helper')
    loop=[o for o in g['objects'] if o['class']=='CurveLoop']
    require(len(loop)==1 and loop[0]['fields']['m_open'] is False and len(loop[0]['fields']['m_curves'])==6,'one closed six-edge loop')
    bytoken={o['token']:o for o in g['objects'] if o['class']=='GLine'}
    require(len(bytoken)==6,'six exact native curves')
    for ref in loop[0]['fields']['m_curves']:
        o=bytoken[ref['pointer_token']]['fields']
        p=tuple(map(Fraction,o['m_origin']));d=tuple(map(Fraction,o['m_dirVec']))
        lo,hi=map(Fraction,o['m_endParams'])
        require(d in ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0)) and hi>lo,'bounded axis directions')
        pts.append(tuple(tuple(a+t*b for a,b in zip(p,d)) for t in (lo,hi)))
    require(all(pts[i][1]==pts[(i+1)%len(pts)][0] for i in range(len(pts))),'exact rational endpoint closure')
    a=abs(sum(x[0]*y[1]-x[1]*y[0] for x,y in pts)/2)
    dx=max(x[0] for x,y in pts)-min(x[0] for x,y in pts)
    dy=max(x[1] for x,y in pts)-min(x[1] for x,y in pts)
    depth=Fraction(root['m_top'])-Fraction(root['m_bottom'])
    p=sum(abs(x[0]-y[0])+abs(x[1]-y[1]) for x,y in pts)
    require(a>0 and dx*dy>a and depth>0,'native shape positive')
    # exact feet-to-metre factor
    ft=Fraction(381,1250)
    return ident,{'area_m2':float(a*ft*ft),'envelope_area_m2':float(dx*dy*ft*ft),
                  'volume_m3':float(a*depth*ft**3),'envelope_volume_m3':float(dx*dy*depth*ft**3),
                  'depth_m':float(depth*ft),'perimeter_m':float(p*ft)}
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
def kernel_measurement(e):
    settings=ifcopenshell.geom.settings()
    settings.set('use-world-coords',True)
    settings.set('disable-opening-subtractions',True)
    shape=ifcopenshell.geom.create_shape(settings,e);sh=shape.geometry
    xyz=np.asarray(sh.verts,dtype=float).reshape(-1,3);tri=np.asarray(sh.faces,dtype=np.int64).reshape(-1,3)
    # exact position weld; no precision or near-point repair
    points,inv=np.unique(xyz,axis=0,return_inverse=True)
    tri=inv[tri]
    require(len(points)==12 and len(tri)==20,'L prism exact kernel mesh counts')
    edges=collections.Counter()
    for x,y,z in tri.tolist():edges.update(((x,y),(y,z),(z,x)))
    require(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()),'oriented exact closed edge pairing')
    x,y,z=points[tri[:,0]],points[tri[:,1]],points[tri[:,2]]
    top=points[:,2].max();bottom=points[:,2].min()
    normals=np.cross(y-x,z-x)
    areas=np.linalg.norm(normals,axis=1)/2
    require(np.all(areas>0),'nondegenerate mesh')
    mask=(x[:,2]==top)&(y[:,2]==top)&(z[:,2]==top)
    require(mask.sum()==4 and np.all(normals[mask,2]>0),'four outward top cap facets')
    volume=float(np.sum(np.einsum('ij,ij->i',x-points[0],np.cross(y-points[0],z-points[0])))/6)
    return {'area_m2':float(areas[mask].sum()),'volume_m3':volume,'depth_m':float(top-bottom),'unique_vertices':len(points),'triangles':len(tri)}
def main():
    a=argparse.ArgumentParser();a.add_argument('source_graph',type=Path);a.add_argument('baseline',type=Path);a.add_argument('candidate',type=Path);args=a.parse_args()
    gs=[json.loads(line) for line in args.source_graph.read_text().splitlines()]
    native=[g for g in gs if g['channel']==102]
    require(len(native)==1,'one source owner')
    tag,physical=exact_profile(native[0])
    old=ifcopenshell.open(str(args.baseline/'model.ifc'));new=ifcopenshell.open(str(args.candidate/'model.ifc'))
    require(old.schema==new.schema=='IFC4','schema')
    require(project_units(old)==project_units(new),'unchanged units')
    left,right=qto_map(old),qto_map(new)
    removed=set(left)-set(right);added=set(right)-set(left)
    require(not added and all(left[k]==right[k] for k in left.keys()&right.keys()),'unchanged shared Qto graph')
    require(len(removed)==3 and {k[4] for k in removed}=={'GrossArea','GrossVolume','NetVolume'} and len({k[:4] for k in removed})==1,'exact selected three omissions')
    guid,cls,tag2,qset,_=next(iter(removed))
    require(cls=='IfcSlab' and int(tag2)==tag and qset=='Qto_SlabBaseQuantities','selected slab identity')
    old_v,old_t,old_bad=dimensional_qtos(old.by_guid(guid),project_units(old))
    new_v,new_t,new_bad=dimensional_qtos(new.by_guid(guid),project_units(new))
    expected={'GrossArea':physical['envelope_area_m2'],'GrossVolume':physical['envelope_volume_m3'],'NetVolume':physical['envelope_volume_m3']}
    for k,value in expected.items():
        require((qset,k) not in new_v and math.isclose(old_v[qset,k],value,abs_tol=1e-6),'typed prior wrong envelope')
    require(new_v[qset,'Depth']==old_v[qset,'Depth'],'unchanged depth')
    # Every product/relationship graph, including representation, placements,
    # and material/type/host links, must be semantically equal.
    a,b=signatures(old),signatures(new)
    require(a==b,'nonquantity graph changed')
    kernel=kernel_measurement(new.by_guid(guid))
    for k in ('area_m2','volume_m3','depth_m'):
        require(math.isclose(kernel[k],physical[k],rel_tol=1e-6,abs_tol=1e-6),'independent kernel mismatch')
    pre=json.loads((args.baseline/'takeoff.json').read_text())
    post=json.loads((args.candidate/'takeoff.json').read_text())
    marks=post.pop('suppressed_quantities')
    require(len(marks)==3 and {x['field'] for x in marks}==set(expected) and all(x['ifc_global_id']==guid and int(x['element_id'])==tag and x['method']=='native_2024_uncut_floor_disproves_provisional_rectangle' and math.isclose(x['prior_value'],expected[x['field']],abs_tol=1e-6) for x in marks),'suppression records')
    cov0=pre.pop('coverage_by_class');cov1=post.pop('coverage_by_class')
    rows0=pre.pop('elements');rows1=post.pop('elements')
    require(pre==post,'all other takeoff and recovery provenance unchanged')
    require(len(rows0)==len(rows1),'same takeoff identities')
    for x,y in zip(rows0,rows1):
        if x['ifc_global_id']==guid:
            for k in expected:require(k in x['quantities'] and k not in y['quantities'] and k in y['missing_fields'],'missing rather than zero/replaced')
            x['quantities']={k:v for k,v in x['quantities'].items() if k not in expected}
            x['missing_fields']=y['missing_fields']
            # Existing report-only physical witness becomes visible now that
            # the disproved standard NetVolume is absent. Never count it as
            # standard coverage or treat it as replacement.
            require(not x['review_alternatives'] and len(y['review_alternatives'])==1,'one expected newly visible review value')
            alt=y['review_alternatives'][0]
            require(alt['name']=='closed_saved_mesh_net_body_volume' and alt['candidate_for']=='NetVolume'
                and alt['review_required'] is True and alt['quantity']['source']=='closed_oriented_saved_mesh'
                and alt['quantity']['unit']=='m3' and math.isclose(alt['quantity']['value'],physical['volume_m3'],abs_tol=1e-8),
                'physical NetVolume remains explicitly review-only')
            x['review_alternatives']=y['review_alternatives']
        require(x==y,'unrelated takeoff element changed')
    require({k:v for k,v in cov0.items() if k!='IFCSLAB'}=={k:v for k,v in cov1.items() if k!='IFCSLAB'},'unrelated takeoff coverage changed')
    # Remove exactly the three exclusively owned old leaves in the comparison
    # model only. The complete remaining IFC forward graph must be identical
    # including every reachable and unattached entity; never modify disk IFC.
    relations=[r for r in old.by_guid(guid).IsDefinedBy if r.RelatingPropertyDefinition.is_a("IfcElementQuantity") and r.RelatingPropertyDefinition.Name==qset]
    require(len(relations)==1 and relations[0].RelatedObjects==(old.by_guid(guid),),"exclusive old occurrence Qto relation")
    group=relations[0].RelatingPropertyDefinition
    leaves=[q for q in group.Quantities if q.Name in expected]
    require(len(leaves)==3 and tuple(old.get_inverse(group))==(relations[0],) and all(tuple(old.get_inverse(q))==(group,) for q in leaves),"exclusive old Qto leaf ownership")
    group.Quantities=tuple(q for q in group.Quantities if q not in leaves)
    for leaf in leaves:old.remove(leaf)
    old_graph,new_graph=full_graph(old),full_graph(new)
    require(old_graph==new_graph,"unrelated STEP graph changed")
    color='color.json' if (args.baseline/'color.json').is_file() else 'colors.json'
    require(sha(args.baseline/color)==sha(args.candidate/color),'color artifact changed')
    print(json.dumps({'source_exact_rational':physical,'independent_ifc_kernel':kernel,'prior_standard_envelope_values':expected,
      'removed_fields':sorted(expected),'other_qto_fields_unchanged':len(right),'nonquantity_graph_count':sum(sum(x.values()) for x in a.values()),'all_remaining_step_entities_exact':sum(old_graph.values()),
      'color_artifact_exact':True,'review_only_closed_body_volume_m3':physical['volume_m3'],'slab_coverage_before':cov0['IFCSLAB'],'slab_coverage_after':cov1['IFCSLAB']},indent=2))
if __name__=='__main__':main()
