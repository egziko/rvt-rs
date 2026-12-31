#!/usr/bin/env python3
"""Independent public Villa Savoye scoped ramp classification audit.
Usage: audit_villa_ramp_override.py SOURCE REF IFC_BASELINE IFC_CANDIDATE
No geometry or quantities are inferred from reference. Candidate must preserve
source/baseline physical geometry while correcting only exact authored class
and literal landing predefined type. Existing unrelated IFC element GUIDs,
classes, predefined types and quantity values are invariant.
"""
import argparse, hashlib, json, math
from pathlib import Path
from collections import Counter
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ue
import ifcopenshell.util.unit as u
SOURCE='a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078'
REFERENCE='09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5'
BASELINE='f8a8d522d7711c479ce5e1f7c4a09c6eaa7f110a84414b1d9157bcdbc3d1593c'
RAMP_TAGS={315926,315941,316045,316060}
LANDING_TAGS={315934,316053,316926,316933,316940,316947}
STAIR_LANDINGS={316926,316933,316940,316947}
ORDINARY_FOUNDATION_SLABS={315572,315579,315594,315613}
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require(test,message):
    if not test: raise ValueError(message)
def by_identity(m):
    rows=m.by_type('IfcElement')+m.by_type('IfcSpace')
    d={e.GlobalId:e for e in rows}
    require(len(d)==len(rows),'duplicate element GUID')
    return d
def quantities(e):
    # Exact baseline/candidate output SI units, stored quantity scalar values,
    # no type inheritance and no property-set step ids.
    out={}
    for rel in getattr(e,'IsDefinedBy',()):
        if not rel.is_a('IfcRelDefinesByProperties'): continue
        q=rel.RelatingPropertyDefinition
        if not q.is_a('IfcElementQuantity'): continue
        for v in q.Quantities:
            key=(q.Name,v.Name,v.is_a())
            require(key not in out,'duplicate quantity')
            if len(v)>3:
                def val(x):
                    if isinstance(x,ifcopenshell.entity_instance):
                        return (x.is_a(), tuple(val(x[i]) for i in range(len(x))))
                    if isinstance(x,(list,tuple)): return tuple(val(i) for i in x)
                    return x
                out[key]=tuple(val(v[i]) for i in range(2,len(v)))
    return out
def faces(e,settings):
    try:
        shape=ifcopenshell.geom.create_shape(settings,e)
        sh=shape.geometry
    except RuntimeError:
        return None
    raw=sh.verts; idx=sh.faces
    if not idx:
        return None
    def point(i): return tuple(round(float(x),9) for x in raw[3*i:3*i+3])
    tri=Counter()
    for a in range(0,len(idx),3):
        t=tuple(point(idx[a+j]) for j in range(3))
        tri[min(t,t[1:]+t[:1],t[2:]+t[:2])]+=1
    return tri
def main():
    ap=argparse.ArgumentParser()
    for k in ('source','reference','baseline','candidate'): ap.add_argument(k)
    ap.add_argument('--with-wall-cut',action='store_true',help='Allow only the independently tested public wall/opening geometry delta. Run the wall-cut audit separately.')
    a=ap.parse_args()
    require(sha(a.source)==SOURCE,'source pin')
    require(sha(a.reference)==REFERENCE,'reference pin')
    require(sha(a.baseline)==BASELINE,'baseline pin')
    ref,base,cand=map(ifcopenshell.open,[a.reference,a.baseline,a.candidate])
    rs,bs,cs=map(by_identity,[ref,base,cand])
    require(bs.keys()==cs.keys(),'ordinary element/space/opening GUID population changed')
    roots=cand.by_type('IfcRoot')
    require(len({r.GlobalId for r in roots})==len(roots),'candidate root GUID duplicate')
    require(u.calculate_unit_scale(base)==u.calculate_unit_scale(cand),'length units changed')
    target={t:[] for t in RAMP_TAGS|LANDING_TAGS}
    class_deltas=[]; predefined_deltas=[]; qto_deltas=[]
    for gid,b in bs.items():
        c=cs[gid]
        t=getattr(b,'Tag',None)
        tag=int(t) if t and t.isdecimal() else None
        require(getattr(b,'Tag',None)==getattr(c,'Tag',None),'element Tag changed')
        if tag in target: target[tag].append(gid)
        if b.is_a()!=c.is_a(): class_deltas.append(tag)
        if getattr(b,'PredefinedType',None)!=getattr(c,'PredefinedType',None): predefined_deltas.append(tag)
        if quantities(b)!=quantities(c): qto_deltas.append(tag)
    require(all(len(v)==1 for v in target.values()),'ambiguous source tags')
    require(set(class_deltas)==RAMP_TAGS and len(class_deltas)==4,'unexpected class delta')
    require(set(predefined_deltas)==RAMP_TAGS|LANDING_TAGS and len(predefined_deltas)==10,'unexpected predefined delta')
    wall_tags={315659,315758} if a.with_wall_cut else set()
    require(set(qto_deltas)<=wall_tags,'unrelated quantity sets or values changed')
    settings=ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS,True)
    checked=0; unreadable=0
    for gid,b in bs.items():
        tag=getattr(b,'Tag',None)
        if tag and tag.isdecimal() and int(tag) in wall_tags:
            continue
        old,new=faces(b,settings),faces(cs[gid],settings)
        require((old is None)==(new is None),f'kernel readability changed {gid}')
        if old is None: unreadable+=1
        else:
            require(old==new,f'oriented world triangle geometry changed {gid}')
            checked+=1
    type_groups={}
    for tag,gids in target.items():
        gid=gids[0]
        r,c=rs[gid],cs[gid]
        require((r.is_a(),r.PredefinedType)==(c.is_a(),c.PredefinedType),'target reference class/predefined mismatch')
        rt,ct=ue.get_type(r),ue.get_type(c)
        require(rt and ct,'target has no type')
        require((rt.is_a(),rt.Tag,rt.PredefinedType)==(ct.is_a(),ct.Tag,ct.PredefinedType),'type semantic mismatch')
        type_tag='315437' if tag in STAIR_LANDINGS else '315441'
        require(ct.Tag==type_tag,'type source Tag changed')
        require(rt.GlobalId==ct.GlobalId,'type GUID mismatch')
        original=ue.get_type(bs[gid])
        require(original is not None and original.Tag==type_tag,'baseline type identity missing')
        intrinsic=lambda e:{k:{kk:vv for kk,vv in v.items() if kk!='id'} for k,v in ue.get_psets(e,should_inherit=False).items() if not k.startswith(('Pset_','Qto_'))}
        require(intrinsic(bs[gid])==intrinsic(c),'native occurrence property set delta')
        for set_name in ('Other','Identity Data'):
            vals=lambda e:{k:v for k,v in ue.get_psets(e).get(set_name,{}).items() if k!='id'}
            require(vals(original) and vals(original)==vals(ct),'intrinsic type metadata changed')
        type_groups.setdefault(ct.GlobalId,{'entity':ct.is_a(),'predefined':ct.PredefinedType,'tag':ct.Tag,'elements':[]})['elements'].append(tag)
    require(len(type_groups)==3,'expected three separate corrected typed groups')
    for gid,group in type_groups.items():
        o=cand.by_guid(gid)
        members=[int(x.Tag) for r in o.Types for x in r.RelatedObjects]
        require(set(members)==set(group['elements']) and len(members)==len(group['elements']),'type group has unexpected member')
    # Negative: unrelated ordinary Foundation Floor occurrences stay BASESLAB,
    # including the same native type (315437) as four newly resolved landings.
    for tag in ORDINARY_FOUNDATION_SLABS:
        prior=[e for e in bs.values() if getattr(e,'Tag',None)==str(tag)]
        require(len(prior)==1,'ambiguous negative fixture')
        b=prior[0];c=cs[b.GlobalId];r=rs[b.GlobalId]
        require((b.is_a(),b.PredefinedType)==(c.is_a(),c.PredefinedType)==(r.is_a(),r.PredefinedType)==('IfcSlab','BASESLAB'),'ordinary foundation negative changed')
        require(ue.get_type(b).GlobalId==ue.get_type(c).GlobalId==ue.get_type(r).GlobalId,'ordinary type GUID changed')
    print(json.dumps({'schema_version':1,'source_sha256':SOURCE,'reference_sha256':REFERENCE,'baseline_sha256':BASELINE,'candidate_sha256':sha(a.candidate),'source_owned_ramp_flights':4,'source_owned_landing_slabs':6,'all_element_guid_count':len(cs),'all_ifc_root_guids_unique':True,'exact_reference_classes_and_predefined':10,'ordinary_foundation_negative_controls':len(ORDINARY_FOUNDATION_SLABS),'typed_groups_exact_to_reference':type_groups,'intrinsic_type_properties_unchanged':True,'intrinsic_occurrence_properties_unchanged':True,'unchanged_oriented_world_kernel_geometry':checked,'unreadable_both':unreadable,'all_non_wall_cut_occurrence_qtos_unchanged':True,'wall_cut_scope_separately_audited':a.with_wall_cut},indent=2,sort_keys=True))
if __name__=='__main__': main()
