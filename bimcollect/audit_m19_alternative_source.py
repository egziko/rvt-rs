#!/usr/bin/env python3
"""Pinned public source-only alternate saved geometry and embedded-family census.
No fitted transformations, IFC references, geometry or quantity writer is used.
Raw source observations and per-element surfaces remain local to the experiment.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

PINS={
 'office':('747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906',
  {1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816}),
 'housing':('b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c',
  {1496176,1550897,1566651,1715502,1961431,1974894,1975382})
}

def need(ok, detail):
    if not ok: raise ValueError(detail)

def digest(p):
    with open(p,'rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()

def read(p):
    with open(p) as f:return [json.loads(s) for s in f]

def unique(rows,key):
    d={}
    for row in rows:
        k=key(row);need(k not in d,'duplicate observation '+repr(k));d[k]=row
    return d

def header(rows,pin,roots):
    kinds=unique([r for r in rows if r['kind']=='header'],lambda r:r['kind'])
    need(set(kinds)=={'header'},'missing header')
    h=kinds['header']
    need(h['model_sha256']==pin and set(h['roots'])==roots and len(h['roots'])==len(roots),'pinned scope mismatch')
    return h

def current(rows,pin,roots):
    h=header(rows,pin,roots)
    need(h['saved']==h['layout']==2024 and h['coordinate_frame']=='world_feet','release/frame')
    need(h['hermite_switch'] and h['nurbs_switch'] and h['details']==[1,2,3],'unexpected trial config')
    owners=unique([r for r in rows if r['kind']=='owner'],lambda r:(r['owner'],r['channel']))
    need(all(r['status']=='complete_bounded_graph' and r['diagnostic'] is None and len(r['owner_sha'])==64 for r in owners.values()),'not all decoded current records complete')
    need(all((i,c) in owners for i in roots for c in (102,103)), 'missing current root channel')
    sels=unique([r for r in rows if r['kind']=='selection'],lambda r:(r['root'],r['detail']))
    need(set(sels)=={(root,detail) for root in roots for detail in (1,2,3)},'incomplete detail selection')
    carriers=unique([r for r in rows if r['kind']=='carrier'],lambda r:(r['root'],r['detail'],r['owner'],r['carrier']))
    extras=Counter(); visible=Counter();diag=Counter(); identical=True
    for root in roots:
        a=None
        for detail in (1,2,3):
            s=sels[root,detail]
            need(s['root_sha']==owners[root,103]['owner_sha'],'root hash')
            cc={k[2:]:v for k,v in carriers.items() if k[:2]==(root,detail)}
            need(len(cc)==s['selected_carriers'] and cc,'carrier coverage')
            for k,c in cc.items():
                need((c['owner'],103) in owners and c['owner_sha']==owners[c['owner'],103]['owner_sha'],'selected owner hash')
                need(not c['hidden'] and not c['filtered'],'hidden/filtered standard output')
                need(len(c['faces'])==c['face_count'],'face census')
                # Exact selected source carrier index and class must be present in the completed owner graph census.
                source=owners[c['owner'],103]['shape_objects']
                seen=[x for x in source if x['index']==c['carrier']]
                need(len(seen)==1 and seen[0]['class']==c['class'],'selected owner carrier index')
            need(s['complete_candidate'] or bool(s['diagnostics'] or s['traversal_diagnostics'] or s['unbounded'] or s['empty_trim']),'refused result lacks explicit evidence')
            sig=(sorted((k,c['class'],c['transform'],c['faces']) for k,c in cc.items()),s['primitives'],s['diagnostics'],s['traversal_diagnostics'])
            if a is None:a=sig
            else: identical &= sig==a
            visible[detail]+=len(cc)
            if detail==3:diag.update(s['diagnostics'])
            ar=unique(s['alternate_routes'],lambda r:r['name'])
            need(set(ar)=={'include_hidden','include_filtered','rendered_assets'},'missing alternate route')
            for name,r in ar.items():
                for v in r['selected']:
                    k=v['owner'],v['carrier']
                    need(v['is_standard_carrier']==(k in cc),'alternate route classification drift')
                    if k not in cc:
                        extras[(detail,name,'hidden' if v['hidden'] else 'filtered' if v['filtered'] else 'visible')]+=1
    partial=[r for r in rows if r['kind']=='complete_carrier_primitive']
    per_carrier=Counter()
    for r in partial:
        k=(r['root'],r['detail'],r['owner'],r['carrier'])
        c=carriers[k];need(r['detail']==3 and not sels[k[:2]]['complete_candidate'],'partial witness must not be treated as body')
        need(r['coordinate_frame']=='world_feet' and r['transform']==c['transform'],'partial witness pose')
        need(any(f['face_index']==r['face_index'] and f['tag']==r['tag'] for f in c['faces']),'partial face identity')
        per_carrier[k]+=len(r['triangles'])
    for k in per_carrier:
        subset=[r for r in partial if (r['root'],r['detail'],r['owner'],r['carrier'])==k]
        need(len(subset)==len({r['face_index'] for r in subset})==carriers[k]['face_count'],'partial complete-carrier census')
    shp=Counter((r['channel'],x['class']) for r in owners.values() for x in r['shape_objects'])
    return {'complete_current_owner_records':len(owners),
      'current_shape_objects':{str(ch)+'/'+cls:n for (ch,cls),n in sorted(shp.items())},
      'selected_detail_occurrences':len(sels),'all_selected_details_identical_per_root':identical,
      'complete_candidate_occurrences':sum(r['complete_candidate'] for r in sels.values()),
      'selected_carriers_by_detail':dict(visible),
      'extra_carrier_occurrences_by_detail_route_visibility':{'/'.join(map(str,k)):v for k,v in sorted(extras.items())},
      'default_detail_refusals':dict(diag),'partial_complete_carrier_diagnostic_count':len(per_carrier),
      'partial_carrier_triangle_count':sum(per_carrier.values())}

def family(rows,pin,roots):
    header(rows,pin,roots)
    links=unique([r for r in rows if r['kind']=='root_links'],lambda r:(r['root'],r['channel']))
    need(set(links)=={(r,c) for r in roots for c in (102,103)},'embedded family link missing')
    syms=set(s for r in links.values() for s in r['symbols'])
    resolved=unique([r for r in rows if r['kind']=='symbol_family'],lambda r:r['symbol'])
    need(set(resolved)==syms and all(len(r['hash'])==64 for r in resolved.values()),'symbol-family link mismatch')
    families=set(r['family'] for r in resolved.values())
    fd=unique([r for r in rows if r['kind']=='family'],lambda r:r['family'])
    need(set(fd)==families and all(r['present'] for r in fd.values()),'embedded saved family not decoded')
    rec=[r for r in rows if r['kind']=='family_record']
    imports=unique([r for r in rec if r['class']=='MasterImportSymbol'],lambda r:(r['family'],r['record']))
    null_data=0;empty_entities=0;empty_subsymbol=0;null_snapshots=0
    for r in imports.values():
        fields=r['field_census']
        root=unique([x for x in fields if x['class']=='MasterImportSymbol'],lambda x:x['class'])['MasterImportSymbol']['fields']
        step=unique([x for x in fields if x['class']=='GeomStepList'],lambda x:x['class'])['GeomStepList']['fields']
        null_data+=root['m_pImportData']['pointer_token']==0
        empty_entities+=root['m_entities']['array_length']==0
        empty_subsymbol+=root['m_subSymbolMap']['array_length']==0
        null_snapshots+=all(step[n]['pointer_token']==0 for n in ('m_bRepFormSnapshot','m_bRepAdjustSnapshot','m_bRepCutOutSnapshot','m_bRepPostCutOutSnapshot'))
        need(step['m_bRepFormGList']['array_length']==1,'different master import source representation')
    source_decodes=unique([r for r in rows if r['kind']=='family_import_decode'],lambda r:(r['family'],r['symbol']))
    need(set(source_decodes)==set(imports),'missing family-local saved import decode')
    # family_records_at selects successfully decoded family records; no claim about
    # other undecoded records, nor surviving another channel/embedded subdocument.
    return {'mapped_source_symbols':len(syms),'embedded_family_documents':len(families),
      'decoded_document_records':sum(r['decoded_records'] for r in fd.values()),
      'embedded_root_class_counts':dict(sum((Counter(r['census']) for r in fd.values()),Counter())),
      'embedded_shape_counts':dict(sum((Counter(r['shape_counts']) for r in fd.values()),Counter())),
      'decoded_master_import_records':len(imports),
      'master_import_null_payloads':null_data,'master_import_empty_entities':empty_entities,
      'master_import_empty_subsymbolmaps':empty_subsymbol,'master_import_all_snapshots_null':null_snapshots,
      'family_local_saved_import_decodes':len(source_decodes),
      'family_local_complete_source_import_carriers':sum(r.get('complete',False) for r in source_decodes.values()),
      'family_local_import_decode_refusals':dict(Counter(x for r in source_decodes.values() for x in r.get('diagnostics',[]))),
      'family_local_import_decode_unmapped_to_actual_placed_body':True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in PINS:p.add_argument('--'+name,nargs=3,required=True,metavar=('RVT','CURRENT_JSONL','FAMILY_JSONL'))
    a=p.parse_args();out={}
    for name,(pin,roots) in PINS.items():
        rv,cr,fr=getattr(a,name);need(digest(rv)==pin,'public file input digest mismatch')
        out[name]={'source_sha256':pin,'current':current(read(cr),pin,roots),'embedded_family':family(read(fr),pin,roots)}
    print(json.dumps({'schema_version':1,'models':out,
      'scope':'source-only exact pinned public current owner and linked embedded-family decoded graph census',
      'limitations':['Not a proof of absence in inaccessible or undecoded family records/subdocuments.',
       'Family-record API omits unsuccessful graph decodes. No raw independent proof of CAD data fields is claimed.',
       'Hidden alternative geometry was not substituted.', 'Family-local import faces have no admitted per-occurrence geometry mapping.',
       'Partial complete-carrier meshes are diagnostics only, never complete sink export.'],
      'reference_geometry_used_as_source':False,'ifc_or_quantities_changed':False},sort_keys=True,indent=2))
if __name__=='__main__':main()
