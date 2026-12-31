import argparse,collections as C,hashlib,json
from pathlib import Path
import ifcopenshell as I
RP="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba"
VP="25f3f21240fbe3c4ed7b2cc90d5072fd81d0535f1bbed911ca653d7d92d88c46"
CP="8e16327d6867f923f0495a654495b5d6be8aa69762d620d0d0f31a446daa208d"
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def lines(p):return [json.loads(l) for l in p.open()]
def own(p,owner,name,kind=None):
    vals=[v for v in p.get(owner,[]) if v['source_element_id']==owner and v['name']==name and (kind is None or v['kind']==kind)]
    if len(vals)!=1:return None
    return vals[0]['value']
def count_rows(c,keys):return [dict(zip(keys,k),n=n) for k,n in sorted(c.items(), key=lambda t: str(t[0]))]
def main():
    ap=argparse.ArgumentParser()
    for x in ("source","vendor","candidate","alias","census","parameters","definitions","out"):ap.add_argument(x,type=Path)
    a=ap.parse_args()
    assert [sha(x) for x in (a.source,a.vendor,a.candidate)]==[RP,VP,CP]
    alias=json.loads(a.alias.read_text());assert alias['summary']['source_sha256']==RP and alias['summary']['candidate_ifc_sha256']==CP
    c=lines(a.census); cs=c.pop();assert cs['summary']['unread_partitions']==[] and cs['unread_count']==cs['duplicate_counts']==cs['scan_count']==0
    r={x['id']:x for x in c}
    p=lines(a.parameters);ps=p.pop();assert ps['unread']==0
    p={x['id']:x['params'] for x in p}
    defs=lines(a.definitions);ds=defs.pop();assert ds['emitted_records']==2 and ds['unread']==0
    dg={'IfcExportAs':(1868749,'f53d1285-ae3d-4992-a3f1-2e7978be529a'),'IfcExportType':(1868751,'765c61bc-7588-4846-bfef-befb28681767')}
    definition_proofs=[]
    for row in defs:
        x=row['definition']
        assert (x['parameter_id'],x['shared_guid'])==dg[x['caption']]
        assert row['class']==x['owner_class']=='ParamElemExternal' and row['status']=='complete_bounded_graph' and x['definition_class']=='ParamDefString' and x['storage_type']=='String' and x['group_type_id']=='autodesk.parameter.group:ifc-1.0.0'
        definition_proofs.append({k:x[k] for k in ('caption','shared_guid','parameter_id','owner_class','definition_class','group_type_id','storage_type')})
    assert {x['caption'] for x in definition_proofs}==set(dg)
    for x in p.values():
        for q in x:
            if q['name'] in dg:assert q['parameter_id']==dg[q['name']][0] and q['kind']=='shared'

    vm=I.open(str(a.vendor));cm=I.open(str(a.candidate))
    v={x.GlobalId:x for x in vm.by_type('IfcElement')};d={x.GlobalId:x for x in cm.by_type('IfcElement')}
    pairs=C.Counter();counts=C.Counter();codes=C.defaultdict(set);tax=C.Counter();tk=C.defaultdict(set);fk=C.defaultdict(set);override=C.Counter();ok=C.Counter();defids=C.Counter();owner_values=C.Counter();family_bad=0
    for ident in alias['elements']:
        n=ident['element_id'];s=r[n];assert s['selected'] and s['native_guid']==ident['native_default_ifc_guid']
        ve=v[s['native_guid']];ce=d[ident['ifc_global_id']];assert ve.Tag==ce.Tag==str(n)
        vc,cc=ve.is_a(),ce.is_a();counts['bound']+=1;pairs[vc,cc]+=1
        if s['class']!='FamilyInstance':continue
        counts['family_instances']+=1
        mid=s['m_masterSymbolId'];did=s['drawn_id'];m=r[mid];dr=r[did]
        assert s['root_id']==n and m['class']==dr['class']=='FamilySymbol' and m['root_id']==mid and dr['root_id']==did and m['m_familyId']==dr['m_familyId']
        assert did==mid or dr['m_masterId']==mid
        fam=r[m['m_familyId']];cat=fam.get('m_categoryId')
        if fam['status']!='complete_bounded_graph':
            family_bad+=1
            assert own(p,mid,'IfcExportAs') in (None,'')
            counts['unresolved_category_master_no_nonempty_override']+=1
            continue
        assert fam['root_id']==fam['id'] and fam['class']=='Family'
        for q in p.get(n,[]):
            if q['name'] in ('IfcExportAs','IfcExportType','magiPartTypeId'):
                assert q['source_element_id'] in (n,mid)
                if q['source_element_id']==mid:
                    assert q['value']==own(p,mid,q['name'],q['kind'])
        names=['IfcExportAs','IfcExportType','magiPartTypeId','MC National Classification Code']
        ma,mt,part,code=[own(p,mid,x) for x in names];da,dt,dp,dc=[own(p,did,x) for x in names]
        if ma not in (None,''):
            counts['master_nonempty_override']+=1
            q=next(q for q in p[mid] if q['name']=='IfcExportAs' and q['source_element_id']==mid)
            t=next(q for q in p[mid] if q['name']=='IfcExportType' and q['source_element_id']==mid)
            assert q['kind']==t['kind']=='shared' and q['storage_type']==t['storage_type']=='String' and q['source_class']==t['source_class']=='FamilySymbol' and q['level']==t['level']=='type'
            if (da,dt)!=(ma,mt):counts['drawn_override_disagrees']+=1
            override[cat,ma,mt,vc,cc]+=1;tk[cat,ma,mt,vc,cc].add(mid);fk[cat,ma,mt,vc,cc].add(fam['id'])
            if 'Type'==ma[-4:] and ma[:-4]==vc:ok['vendor_matches_explicit_class']+=1
            if 'Type'==ma[-4:] and ma[:-4]==cc:ok['candidate_matches_explicit_class']+=1
            if getattr(ve,'PredefinedType',None)==mt:ok['vendor_occurrence_enum_matches']+=1
            if getattr(ce,'PredefinedType',None)==mt:ok['candidate_occurrence_enum_matches']+=1
        else: counts['master_no_nonempty_override']+=1
        if part is not None:
            counts['master_part_type_present']+=1
            tax[cat,part,vc,cc]+=1;codes[cat,part].add(vc)
            if dp!=part:counts['drawn_part_type_disagrees']+=1
        for role,owner in [('instance',n),('master',mid),('drawn',did),('family',fam['id'])]:
            for name in names[:2]:
                val=own(p,owner,name)
                owner_values[role,name,'missing' if val is None else 'blank' if val=='' else 'nonempty']+=1
    assert counts['bound']==7211 and counts['family_instances']==3015
    for owner,vs in p.items():
        for q in vs:
            if q['source_element_id']==owner and q['name'] in ('IfcExportAs','IfcExportType'):
                defids[q['name'],q['parameter_id'],q['kind'],q['group_type_id'],q['storage_type']]+=1
    out={"scope":"public pinned native source owners; vendor cross-export only; not Autodesk same-save truth", "hashes":{"rvt":RP,"vendor_ifc":VP,"candidate_ifc":CP,"census":sha(a.census),"parameters":sha(a.parameters),"definitions":sha(a.definitions)},"native":{"selected":sum(x['selected'] for x in c),"classes":dict(C.Counter(x['class'] for x in c if x['selected'])),"builtin_scan_count":cs['scan_count'],"raw_hit_records_by_class":dict(C.Counter(x['class'] for x in c if x.get('raw_hits'))),"graph_slots":sum(len(x.get('slots',[])) for x in c),"family_unresolved_occurrences":family_bad,"all_selected_source_types_exact":True,"exact_shared_definition_proofs":definition_proofs,"parameter_definitions":count_rows(defids,['caption','document_definition_id','kind','group','storage'])},"counts":dict(counts),"class_pairs":count_rows(pairs,['vendor','candidate']),"override_owner_coverage":count_rows(owner_values,['role','caption','status']),"explicit_type_override_pairs":[dict(row,master_types=len(tk[(row['native_category'],row['export_as'],row['predefined'],row['vendor'],row['candidate'])]),families=len(fk[(row['native_category'],row['export_as'],row['predefined'],row['vendor'],row['candidate'])])) for row in count_rows(override,['native_category','export_as','predefined','vendor','candidate'])],"explicit_type_override_comparison":{k:ok[k] for k in ("vendor_matches_explicit_class","candidate_matches_explicit_class","vendor_occurrence_enum_matches","candidate_occurrence_enum_matches")},"source_part_type_cross_export":[dict(row,vendor_classes_for_category_and_part_type=sorted(codes[(row['native_category'],row['part_type'])])) for row in count_rows(tax,['native_category','part_type','vendor','candidate'])]}
    a.out.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
