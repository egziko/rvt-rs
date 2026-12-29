#!/usr/bin/env python3
"""Independently compare versioned native catalog to legacy rvt-views output.

Native catalog equality is a regression test, not general Revit API proof.
Any optional targeted repair must satisfy the independently named invariant.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
import math
from pathlib import Path

NATIVE=('views','sheets','viewports')

def read(path):
    def reject(value):raise ValueError('non-finite JSON: '+value)
    return json.loads(Path(path).read_text(),parse_constant=reject)

def finite(x):return type(x) in (float,int) and math.isfinite(x)
def vector(x,n):return isinstance(x,list) and len(x)==n and all(finite(v) for v in x)
def by_id(rows,label):
    assert isinstance(rows,list),label
    ids=[r['id'] for r in rows]
    assert all(type(i)==int and i>0 for i in ids),f'{label} invalid native ID'
    assert ids==sorted(set(ids)),f'{label} unordered or duplicate ID'
    return dict(zip(ids,rows))
def native(doc):return {k:doc[k] for k in NATIVE}

def measure(doc):
    v=by_id(doc['views'],'views');s=by_id(doc['sheets'],'sheets');p=by_id(doc['viewports'],'viewports')
    c=Counter(views=len(v),sheets=len(s),viewports=len(p))
    kinds=Counter()
    issues=Counter()
    for row in v.values():
        assert isinstance(row['name'],str)
        kinds[row['kind']]+=1
        viewer=row.get('viewer') or {}
        if viewer.get('frame'):c['viewer_frames']+=1
        if viewer.get('crop'):c['view_crops']+=1
        if viewer.get('camera'):c['cameras']+=1
        if row.get('view_range'):c['view_ranges']+=1
        if row.get('scale') is not None:assert finite(row['scale'])
        if row.get('template_id') is not None and row['template_id'] not in v:issues['dangling_template']+=1
    for id,row in s.items():
        assert id in v and v[id]['kind']=='sheet' and v[id]['sheet_number']==row['number'],f'sheet/view mismatch {id}'
        assert v[id]['name']==row['name'],f'sheet/view name mismatch {id}'
        ids=row['viewport_ids']; assert all(type(i)==int and i>0 for i in ids)
        issues['duplicate_sheet_viewport_ids']+=len(ids)-len(set(ids))
        for i in set(ids):
            if i not in p:issues['listed_viewport_missing']+=1
            elif p[i].get('sheet_id')!=id:issues['listed_viewport_owner_mismatch']+=1
    centers=[]
    for id,row in p.items():
        owner=row.get('sheet_id');view=row.get('view_id')
        if owner is not None:
            c['placed_viewports']+=1
            if owner not in s:issues['viewport_sheet_missing']+=1
            elif id not in s[owner]['viewport_ids']:issues['owner_viewport_unlisted']+=1
        if view is None:issues['viewport_view_id_missing']+=1
        elif view not in v:issues['viewport_view_missing']+=1
        center=row.get('center')
        if center is not None:
            assert vector(center,2),f'nonfinite center {id}'
            assert owner is not None,f'internal viewport has center {id}'
            c['viewport_centers']+=1
            crop=row.get('crop'); offset=row.get('offset'); scale=row.get('scale')
            if row.get('orientation')==0 and crop is not None and vector(offset,3) and finite(scale):
                expected=[offset[0]+scale*(crop['x_min']+crop['x_max'])/2,offset[1]+scale*(crop['y_min']+crop['y_max'])/2]
                assert all(math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-10) for a,b in zip(center,expected)),f'wrong unrotated center {id}'
                c['unrotated_center_formula_verified']+=1
            else: c['other_centers']+=1
            centers.append(id)
    return {'counts':dict(c),'view_kinds':dict(kinds),'relationship_diagnostics':{k:n for k,n in issues.items() if n},'center_count':len(centers)}

def compare(prior,current,*,allow_membership=False,allow_turned=False):
    changes=Counter()
    for k in NATIVE:
        p=by_id(prior[k],k);c=by_id(current[k],k)
        assert p.keys()==c.keys(),f'{k} native identities changed'
        for i,before in p.items():
            after=c[i]
            if before==after:continue
            bd,ad=dict(before),dict(after)
            if k=='sheets' and allow_membership:
                old=bd.pop('viewport_ids');new=ad.pop('viewport_ids')
                owners={v['id'] for v in current['viewports'] if v.get('sheet_id')==i}
                assert old==new or set(new)==set(old)|owners,f'unproven sheet member repair {i}'
                assert len(new)==len(set(new)), f'duplicate sheet members {i}'
                if old!=new:changes['sheet_membership_changes']+=1
            if k=='viewports' and allow_turned:
                old=bd.pop('center');new=ad.pop('center')
                if old!=new:
                    assert old is None and vector(new,2) and after.get('orientation') in (1,2,3), f'unproven center change {i}'
                    changes['turned_center_changes']+=1
            assert bd==ad,f'unsupported {k} raw field change {i}: {set(x for x in bd.keys()|ad.keys() if bd.get(x)!=ad.get(x))}'
    return dict(changes)

def projected_rectangle(row,views,sheets):
    """Independently derive conservative crop rectangle from raw native values."""
    owner=row.get('sheet_id'); target=row.get('view_id')
    if owner is None:return 'internal_or_unplaced',None
    if owner not in sheets or owner not in views or views[owner]['kind']!='sheet':return 'owner_sheet_not_resolved',None
    if target not in views:return 'target_view_not_resolved',None
    view=views[target]
    if view['kind'] not in ('plan','section') or view.get('is_template') is True:return 'unsupported_target_view_kind_or_template',None
    crop=row.get('crop')
    if crop is None:return 'missing_or_inactive_crop',None
    if (view.get('viewer') or {}).get('crop')!=crop:return 'view_viewport_crop_not_corroborated',None
    if not all(crop['active'].get(k) is True for k in ('x_min','x_max','y_min','y_max')):return 'inactive_or_unknown_xy_crop',None
    xmin,xmax,ymin,ymax=(crop[k] for k in ('x_min','x_max','y_min','y_max'))
    if not all(finite(n) for n in (xmin,xmax,ymin,ymax)) or not(xmin<xmax and ymin<ymax):return 'invalid_xy_crop',None
    orient=row.get('orientation')
    if orient is None:return 'missing_orientation',None
    if orient not in (0,1,2):return 'unsupported_orientation',None
    scale=row.get('scale');offset=row.get('offset')
    if not finite(scale) or scale<=0 or not vector(offset,3):return 'invalid_transform',None
    def point(x,y):
        x,y=scale*x,scale*y
        if orient==1:x,y=y,-x
        elif orient==2:x,y=-y,x
        return offset[0]+x,offset[1]+y
    corners=[point(x,y) for x in (xmin,xmax) for y in (ymin,ymax)]
    center=point((xmin+xmax)/2,(ymin+ymax)/2)
    if not all(finite(z) for q in [*corners,center] for z in q):return 'invalid_transform',None
    lo=[min(x[i] for x in corners) for i in range(2)];hi=[max(x[i] for x in corners) for i in range(2)]
    if not all(lo[i]<hi[i] for i in range(2)):return 'degenerate_projection',None
    return 'projected_crop_not_printed_box',{'center':list(center),'bounds_xyxy':lo+hi,'orientation':orient}

def closevec(actual,expected):
    return vector(actual,len(expected)) and all(math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-10) for a,b in zip(actual,expected))

def verify(prior,current,versioned,*,allow_membership=False,allow_turned=False):
    # The stable report normalizes a copy; legacy raw must not change.
    compare(prior,current)
    assert versioned['schema_version']==1, 'unknown version'
    assert type(versioned['source_release']) is int and 2015<=versioned['source_release']<=2027
    assert type(versioned['layout_release']) is int and 2015<=versioned['layout_release']<=2027
    assert versioned['source_units']=={'model_length':'ft','sheet_length':'ft','drawing_scale':'reciprocal_denominator','direction_vectors':'dimensionless','element_id':'u64_json_integer'}
    assert versioned.get('limitations') and any('no_exact_printed_sheet' in x for x in versioned['limitations'])
    assert any('no_view_specific_visibility' in x for x in versioned['limitations'])
    v=by_id(current['views'],'views');s=by_id(current['sheets'],'sheets');p=by_id(current['viewports'],'viewports')
    vv=by_id(versioned['views'],'versioned views');ss=by_id(versioned['sheets'],'versioned sheets');pp=by_id(versioned['viewports'],'versioned viewports')
    assert v==vv and s.keys()==ss.keys() and p.keys()==pp.keys(),'unexpected native identities or view field drift'
    lay=versioned['sheet_layout']; diag=versioned['diagnostics']
    assert lay['placed_membership_source']=='Viewport.m_ownerDBViewId'
    assert lay['native_sheet_viewport_ids']=={str(i):row['viewport_ids'] for i,row in s.items()}
    for i,before in s.items():
        old=dict(before);after=dict(ss[i]);old.pop('viewport_ids');members=after.pop('viewport_ids')
        assert old==after, f'sheet data drift {i}'
        assert members==sorted(j for j,row in p.items() if row.get('sheet_id')==i),f'owner-derived membership mismatch {i}'
    states=lay['layout_status_by_viewport']; rects=lay['crop_rectangles_by_viewport']; reasons=Counter(); withheld=0; turned=0
    assert set(states)==set(map(str,p))
    for i,before in p.items():
        old=dict(before);after=dict(pp[i]);old_center=old.pop('center');new_center=after.pop('center')
        assert old==after,f'versioned viewport native data drift {i}'
        status,rect=projected_rectangle(before,v,s);reasons[status]+=1
        assert states[str(i)]==status,f'layout status mismatch {i}: {states[str(i)]}, {status}'
        if rect is None:
            assert new_center is None and str(i) not in rects,f'unsupported projected center {i}'
            withheld+=int(old_center is not None)
        else:
            actual=rects[str(i)]
            assert closevec(new_center,rect['center']) and closevec(actual['center'],rect['center']) and closevec(actual['bounds_xyxy'],rect['bounds_xyxy'])
            assert actual['orientation']==rect['orientation'] and actual['units']=='ft_on_sheet' and actual['not_printed_viewport_extent'] is True
            turned+=int(rect['orientation']!=0)
    assert len(rects)==reasons['projected_crop_not_printed_box']
    assert lay['legacy_centers_withheld']==diag['legacy_centers_withheld']==withheld
    annotation=lay['annotation_crop_by_view']
    assert set(annotation)=={str(i) for i,row in v.items() if row.get('viewer') is not None}
    for i,row in annotation.items():
        assert row['active'] is None or type(row['active']) is bool
        margins=row.get('margins')
        if margins is not None:
            assert row['active'] is True and all(finite(margins[k]) and margins[k]>=0 for k in ('left','right','top','bottom'))
    gen=versioned['plan_generated_level_ids']
    assert all(int(i) in v and v[int(i)]['kind']=='plan' and type(j)==int and j>0 for i,j in gen.items())
    placed=[(i,r) for i,r in p.items() if r.get('sheet_id') is not None]
    assert (diag['view_count'],diag['sheet_count'],diag['viewport_count'],diag['placed_viewport_count'])==(len(v),len(s),len(p),len(placed))
    assert diag['placed_viewports_without_catalog_view']==[i for i,r in placed if r.get('view_id') not in v]
    assert diag['placed_viewports_without_catalog_sheet']==[i for i,r in placed if r.get('sheet_id') not in s]
    for key in ('selected_records_emitted','complete_graph_records','unsupported_graph_records','current_records_outside_route'):
        assert type(diag[key])==int and diag[key]>=0
    for key in ('refused_graph_ids','unread_partitions','routed_to_unread_partitions','selected_ids_without_records'):
        assert diag[key]==sorted(set(diag[key]))
    result=measure(current);result.update({'versioned_relationships_verified':True,'projected_crop_rectangles':len(rects),'turned_crop_rectangles':turned,
        'legacy_centers_withheld':withheld,'layout_status_counts':dict(reasons),'annotation_crop_margins_read':sum(r.get('margins') is not None for r in annotation.values()),
        'plan_generated_level_ids_read':len(gen),'schema_version':1,'source_release':versioned['source_release'],'raw_catalog_exact':True})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('prior',type=Path);p.add_argument('current',type=Path);p.add_argument('versioned',type=Path)
    p.add_argument('--allow-membership',action='store_true');p.add_argument('--allow-turned',action='store_true');a=p.parse_args()
    print(json.dumps(verify(read(a.prior),read(a.current),read(a.versioned),allow_membership=a.allow_membership,allow_turned=a.allow_turned),indent=2))
if __name__=='__main__':main()
