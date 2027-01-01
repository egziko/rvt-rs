#!/usr/bin/env python3
"""Source-only Revit 2026 native curtain-wall location-arc length certificate.

No IFC input; no output quantities or native IDs. The one mathematical result
is a review measurement, not a writer approval. Run on a complete, exact
channel-102 source owner census; validate the source summary independently.
"""
import math
from collections import defaultdict

FT=0.3048

class Refusal(ValueError): pass

def require(condition,reason):
    if not condition:raise Refusal(reason)

def certify(record):
    require(record['class']=='ArcWall' and record['channel']==102 and record['status']=='complete_bounded_graph','wrong current owner class or route')
    graph=record['objects'];root=graph[0];edges=defaultdict(list)
    for e in record['edges']:edges[e['source_object_index'],e['pointer_offset']].append(e)
    def only(cls):
        candidates=[i for i,o in enumerate(graph) if o['class']==cls]
        require(len(candidates)==1,'ambiguous '+cls);return candidates[0]
    def pointer(src,field,cls):
        p=graph[src]['fields'][field];matches=edges[src,p['offset']]
        require(len(matches)==1,'missing or ambiguous explicit edge')
        e=matches[0];dest=e['target_object_index'];require(0<=dest<len(graph),'out-of-range target')
        require(0<p['pointer_token']<=2**32-1 and p['pointer_token']==e['pointer_token']==graph[dest]['token'],'edge token mismatch')
        require(e['target_class_tag']==graph[dest]['class_tag'] and (p['class_tag'] is None or p['class_tag']==graph[dest]['class_tag']),'edge class tag mismatch')
        require(dest==only(cls),'unexpected or ambiguous class target');return dest
    require(root['class']=='ArcWall' and only('ArcWall')==0 and root['fields']['m_id']['m_id']['m_id64']==record['id'],'root identity mismatch')
    f=root['fields'];type_id=f['m_WallAttributesId']['m_id']['m_id64']
    require(not f['m_moribund'] and f['m_locLineOffset']==0 and f['m_wallKeyRef']==0 and type_id>0 and type_id!=record['id'],'offset/key-ref/type or inactive owner')
    require(not any(o['class']=='HostPanelInfo' for o in graph),'embedded host-panel wall')
    cg=only('ArcWallCGDriver');pointer(cg,'m_pCurtainGrid','CurtainGrid');only('ArcWallAxisGStep')
    driver=pointer(0,'m_pCurveDriver','VWallDriver')
    arc=graph[pointer(driver,'m_pCrv','GArc')]['fields'];require(not arc['m_bFilled'],'filled geometry')
    center,x,y=arc['m_center'],arc['m_xVec'],arc['m_yVec'];start,end=arc['m_endParams'];r=arc['m_radius']
    require(len(center)==len(x)==len(y)==3 and all(math.isfinite(v) for v in [*center,*x,*y,start,end,r]),'non-finite or malformed arc frame')
    require(all(abs(c)<=1e6 for c in center) and 0<r<=1e6,'radius/origin out of bounds')
    dot=lambda a,b:sum(i*j for i,j in zip(a,b))
    require(abs(dot(x,x)-1)<=1e-10 and abs(dot(y,y)-1)<=1e-10 and abs(dot(x,y))<=1e-10 and abs(x[2])<=1e-10 and abs(y[2])<=1e-10,'non-orthonormal or non-horizontal frame')
    sweep=end-start
    require(abs(start)<=math.tau and abs(end)<=math.tau and 1e-9<=sweep<math.tau,'unsupported arc angle encoding')
    length=r*sweep
    require(math.isfinite(length) and length>1e-6,'invalid length')
    return length*FT
