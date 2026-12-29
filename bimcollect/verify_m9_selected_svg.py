#!/usr/bin/env python3
"""Independent check of native-plan SVG crop, identity and cut geometry.

Reference geometry is the actual exported IFC, tessellated independently by
IfcOpenShell; this tests the preview's cut/clip and identity, not Revit-specific
visibility, annotations or printed drawing fidelity.
"""
from __future__ import annotations
import argparse,json,math,re
from pathlib import Path
import xml.etree.ElementTree as ET

FT=.3048
SVG='{http://www.w3.org/2000/svg}'
NUMBER=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
SEGMENT=re.compile(rf'M({NUMBER})\s+({NUMBER})L({NUMBER})\s+({NUMBER})(?:\s+|$)')

def close(a,b,tol=1e-7):return math.isclose(a,b,abs_tol=tol,rel_tol=1e-10)
def path_segments(d):
    result=[];at=0
    while at<len(d):
        match=SEGMENT.match(d,at)
        assert match,f'unsupported SVG path at {at}'
        x,y,u,v=map(float,match.groups());assert all(math.isfinite(q) for q in (x,y,u,v))
        a=(x,-y);b=(u,-v);assert math.dist(a,b)>1e-9,'collapsed preview segment';result.append((a,b));at=match.end()
    return result

def parse_svg(path,catalog,view_id):
    root=ET.parse(path).getroot();assert root.tag==SVG+'svg'
    assert root.get('data-preview-kind')=='native-plan-cut-geometry-preview' and root.get('data-schema-version')=='1'
    assert root.get('data-model-unit')=='ft' and int(root.get('data-view-id'))==view_id
    assert root.get('data-visibility')=='not_evaluated' and root.get('data-annotations')=='not_rendered' and root.get('data-sheet-layout')=='not_rendered'
    assert root.find(SVG+'desc') is not None and 'not exact Revit view membership' in (root.find(SVG+'desc').text or '')
    view=next(r for r in catalog['views'] if r['id']==view_id);assert view['kind']=='plan' and view['is_template'] is False
    frame=view['viewer']['frame'];crop=view['viewer']['crop'];assert all(crop['active'][k] for k in ('x_min','x_max','y_min','y_max'))
    bounds=tuple(crop[k] for k in ('x_min','x_max','y_min','y_max'))
    xmin,xmax,ymin,ymax=bounds
    actual=tuple(float(root.get('data-crop-'+k.replace('_','-')+'-ft')) for k in ('x_min','x_max','y_min','y_max'))
    assert all(close(x,y) for x,y in zip(bounds,actual))
    assert all(close(x,y) for x,y in zip(map(float,root.get('viewBox').split()),(xmin,-ymax,xmax-xmin,ymax-ymin)))
    level=int(root.get('data-level-id'));assert catalog['plan_generated_level_ids'][str(view_id)]==level
    level_z=float(root.get('data-level-elevation-ft'));cut_offset=float(root.get('data-cut-offset-ft'));cut=float(root.get('data-cut-elevation-ft'))
    assert close(level_z,view['view_range']['bottom'],tol=1e-5) and close(cut,view['view_range']['cut_plane']) and close(cut_offset,cut-level_z)
    groups={};total=0
    for elem in root.iter():
        assert elem.tag in {SVG+k for k in ('svg','title','desc','rect','g','path')},f'unsupported SVG element {elem.tag}'
        assert not any((k.lower().startswith('on') or 'href' in k) for k in elem.attrib),'external reference/event in SVG'
    for group in root.findall(SVG+'g'):
        id=group.get('data-element-id');assert id and id.isdigit() and int(id)>0 and id not in groups
        guid=group.get('data-ifc-guid');assert guid is None or re.fullmatch('[0-9A-Za-z_$]{22}',guid)
        assert group.get('data-geometry-source') and group.get('data-ifc-type')
        paths=group.findall(SVG+'path');assert len(paths)==1
        segs=path_segments(paths[0].get('d'));assert segs
        for segment in segs:
            for x,y in segment:assert xmin-1e-7<=x<=xmax+1e-7 and ymin-1e-7<=y<=ymax+1e-7,'segment outside native crop'
        groups[id]={'guid':guid,'ifc_type':group.get('data-ifc-type'),'geometry_source':group.get('data-geometry-source'),'segments':segs};total+=len(segs)
    assert len(groups)==int(root.get('data-drawn-elements')) and total==int(root.get('data-drawn-segments'))
    assert groups,'empty geometry preview'
    return groups,frame,cut,bounds

def distance_segment(p,segment):
    a,b=segment;d=(b[0]-a[0],b[1]-a[1]);den=d[0]**2+d[1]**2
    if den==0:return math.dist(p,a)
    t=max(0,min(1,((p[0]-a[0])*d[0]+(p[1]-a[1])*d[1])/den))
    return math.dist(p,(a[0]+t*d[0],a[1]+t*d[1]))

def section_from_triangles(vertices,faces,cut,frame):
    def project(p):
        d=[p[i]-frame['origin'][i] for i in range(3)]
        return tuple(sum(d[i]*axis[i] for i in range(3)) for axis in (frame['right'],frame['up']))
    result=[];eps=1e-7
    for ids in faces:
        tri=[vertices[i] for i in ids];dist=[p[2]-cut for p in tri]
        # Preview refuses coplanar triangles and only draws real transverse/edge sections.
        if all(abs(v)<=eps for v in dist):continue
        if min(dist)>eps or max(dist)<-eps:continue
        points=[]
        for i in range(3):
            j=(i+1)%3;a,b=tri[i],tri[j];u,v=dist[i],dist[j]
            if abs(u)<=eps:points.append(a)
            if u*v<0 and abs(u)>eps and abs(v)>eps:
                t=u/(u-v);points.append(tuple(a[k]+t*(b[k]-a[k]) for k in range(3)))
        unique=[]
        for p in points:
            if all(math.dist(p,q)>eps for q in unique):unique.append(p)
        if len(unique)==2:
            a,b=map(project,unique)
            if math.dist(a,b)>eps:result.append((a,b))
    return result

def clip_rectangle(segment,bounds):
    """Independent parametric slab clipping, preserving reference geometry."""
    a,b=segment;xmin,xmax,ymin,ymax=bounds;delta=(b[0]-a[0],b[1]-a[1]);lo=0.;hi=1.
    for i,(minimum,maximum) in enumerate(((xmin,xmax),(ymin,ymax))):
        if abs(delta[i])<1e-12:
            if not minimum-1e-8<=a[i]<=maximum+1e-8:return None
        else:
            enter,leave=sorted(((minimum-a[i])/delta[i],(maximum-a[i])/delta[i]))
            lo=max(lo,enter);hi=min(hi,leave)
    if hi<=lo:return None
    u=tuple(a[i]+lo*delta[i] for i in range(2));v=tuple(a[i]+hi*delta[i] for i in range(2))
    return (u,v) if math.dist(u,v)>1e-7 else None

def audit_ifc(groups,frame,cut,ifc_path,bounds=None):
    import ifcopenshell,ifcopenshell.geom
    model=ifcopenshell.open(str(ifc_path));elements={}
    for e in model.by_type('IfcElement'):
        t=getattr(e,'Tag',None)
        if t:elements.setdefault(str(t),[]).append(e)
    settings=ifcopenshell.geom.settings();settings.set('use-world-coords',True)
    matched=0;max_error=0.;reverse_max=0.;shape_errors=[];samples=0;reverse_samples=0
    for id,g in groups.items():
        entries=elements.get(id,[]);assert len(entries)==1,f'element ID not uniquely matched in actual IFC {id}'
        e=entries[0];assert e.is_a().upper()==g['ifc_type'],f'class mismatch {id}'
        if g['guid'] is not None:assert e.GlobalId==g['guid'],f'GUID mismatch {id}'
        matched+=int(g['guid'] is not None)
        try:
            owner=ifcopenshell.geom.create_shape(settings,e);geom=owner.geometry
            vertices=[tuple(q/FT for q in geom.verts[i:i+3]) for i in range(0,len(geom.verts),3)]
            faces=[geom.faces[i:i+3] for i in range(0,len(geom.faces),3)]
            reference=section_from_triangles(vertices,faces,cut,frame)
            assert reference,'IFC has no cut-plane transverse section'
            worst=0.
            for a,b in g['segments']:
                for t in (0.,.125,.25,.5,.75,.875,1.):
                    point=tuple(a[i]+t*(b[i]-a[i]) for i in range(2));error=min(distance_segment(point,s) for s in reference)
                    worst=max(worst,error);samples+=1
            assert worst<=1e-4,f'cut line not on independent actual IFC section ({worst:.9g} ft)'
            max_error=max(max_error,worst)
            if bounds is not None:
                # Also check the clipped reference cut is covered, not merely
                # that each drawn line matches *some* reference segment.
                for seg in reference:
                    clipped=clip_rectangle(seg,bounds)
                    if clipped is None:continue
                    a,b=clipped
                    for t in (0.,.125,.25,.5,.75,.875,1.):
                        point=tuple(a[i]+t*(b[i]-a[i]) for i in range(2));error=min(distance_segment(point,s) for s in g['segments']);reverse_samples+=1
                        reverse_max=max(reverse_max,error)
                        assert error<=1e-4,f'independent actual IFC cut not covered ({error:.9g} ft)'

        except Exception as exc:shape_errors.append({'element_id':id,'error':str(exc)})
    return {'native_element_ids_verified':len(groups),'actual_guids_verified':matched,'ifc_cut_geometry_groups_verified':len(groups)-len(shape_errors),
            'sample_points_checked':samples,'max_cut_distance_ft':max_error,'reverse_sample_points_checked':reverse_samples,'max_reverse_cut_distance_ft':reverse_max,'geometry_errors':shape_errors}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('svg',type=Path);p.add_argument('catalog',type=Path);p.add_argument('ifc',type=Path);p.add_argument('view_id',type=int);a=p.parse_args()
    catalog=json.loads(a.catalog.read_text());groups,frame,cut,bounds=parse_svg(a.svg,catalog,a.view_id);report=audit_ifc(groups,frame,cut,a.ifc,bounds)
    report.update(view_id=a.view_id,cut_elevation_ft=cut,native_crop_ft=bounds,drawn_segments=sum(len(g['segments']) for g in groups.values()),all_crop_and_metadata_verified=True)
    print(json.dumps(report,indent=2));return bool(report['geometry_errors'])
if __name__=='__main__':raise SystemExit(main())
