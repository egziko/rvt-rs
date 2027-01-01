#!/usr/bin/env python3
"""Public, pinned Villa Savoye first-test holdout aggregate. No model contents emitted.
Exact unique GlobalId + class matching only (no Tag fallback, no registration).
Geometry is world-space AABB sanity, not surface/solid proof. Original artifacts
remain local; reference native Revit export is a useful oracle but not a proof
of correctly modelled engineering geometry."""
import argparse, collections, hashlib, json, math, sys
from pathlib import Path
import ifcopenshell
import ifcopenshell.geom
import numpy as np
from quantity_oracle import V3_PROFILES as PROFILES, dimensional_qtos, project_units, quantity_relation
from member_section_oracle import SECTION_KEY, reference_member_profile_area
from tessellated_member_oracle import reference_member_polygon_area
C=collections.Counter
PIN_RVT='a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078'
PIN_IFC='09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5'
PIN_BIN='eca8794c4003ca7422f9b9fd6ae88bc565d0c6054ee3ad964191ad878b18fedd'
PIN_PRODUCTION_BIN='0976be67ce3009a6a776f114096aaa801b5ea0bf86c5f27b1a60e5075a0bf323'
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def close(a,b): return math.isclose(a,b,rel_tol=.01,abs_tol=1e-5)
def unique_rows(m):
    xs=[e for e in m.by_type('IfcElement') if not e.is_a('IfcOpeningElement')]+list(m.by_type('IfcSpace'))
    out={e.GlobalId:e for e in xs};assert len(out)==len(xs)
    return out

def classify(x): return x.is_a().upper()
def profilekeys(klass):
    q,fields=PROFILES.get(klass,('',()))
    return {(q,k) for k in fields}

def q_dict(e,model,ref=False): return dimensional_qtos(e,project_units(model),ref)
def positive(v): return v is not None and v>0

def qfiltered(q,keys): return tuple({k:v for k,v in d.items() if k in keys} for d in q)

def declared_body(e):
    return any(getattr(x,'RepresentationIdentifier',None)=='Body' and bool(x.Items) for x in (getattr(getattr(e,'Representation',None),'Representations',()) or ()))

def bounds(settings,e):
    try:
        s=ifcopenshell.geom.create_shape(settings,e)
        p=np.asarray(s.geometry.verts,dtype=float).reshape((-1,3)); faces=len(s.geometry.faces)//3
        if len(p) and faces and np.isfinite(p).all(): return np.stack([p.min(0),p.max(0)]),faces
    except Exception: pass
    return None

def main():
    ap=argparse.ArgumentParser();ap.add_argument('rvt',type=Path);ap.add_argument('reference',type=Path);ap.add_argument('candidate_dir',type=Path);ap.add_argument('binary',type=Path);ap.add_argument('output',type=Path);ap.add_argument('--production-bin',type=Path);ap.add_argument('--production-dir',type=Path);ap.add_argument('--wall-cut-results',type=Path,help='independent output of audit_villa_wall_cut.py');a=ap.parse_args()
    assert sha(a.rvt)==PIN_RVT and sha(a.reference)==PIN_IFC and sha(a.binary)==PIN_BIN
    cand=a.candidate_dir; artifacts={n:sha(cand/n) for n in ('model.ifc','diagnostics.json','takeoff.json','colors.json')}
    cm=ifcopenshell.open(str(cand/'model.ifc'));rm=ifcopenshell.open(str(a.reference)); c,r=map(unique_rows,(cm,rm)); common=set(c)&set(r); matched={g for g in common if classify(c[g])==classify(r[g])}
    cp={g:q_dict(e,cm) for g,e in c.items()};rp={g:q_dict(e,rm,True) for g,e in r.items()}
    matched_tags=C(); class_mismatch=C((classify(r[g])+' -> '+classify(c[g])) for g in common-matched)
    for g in matched:
        ct,rt=getattr(c[g],'Tag',None),getattr(r[g],'Tag',None)
        matched_tags['same_nonempty' if ct and rt and ct==rt else 'both_absent' if not ct and not rt else 'different_or_one_absent']+=1
    authority=collections.defaultdict(C);core=collections.defaultdict(C)
    for g,e in r.items():
        k=classify(e); ref=rp[g]; rf=qfiltered(ref,profilekeys(k));
        if g not in matched:
            reason='class_mismatch' if g in common else 'unmatched'
            for d,q in ((authority[k],ref),(core[k],rf)):
                d[reason+'_reference_values']+=len(q[0]);d[reason+'_reference_unresolved']+=len(q[2])
            continue
        authority[k].update(quantity_relation(cp[g],ref,close));core[k].update(quantity_relation(qfiltered(cp[g],profilekeys(k)),rf,close))
    for g in set(c)-matched:
        k=classify(c[g]);reason='class_mismatch' if g in common else 'unmatched'
        authority[k][reason+'_candidate_values']+=len(cp[g][0]);authority[k][reason+'_candidate_unresolved']+=len(cp[g][2]);core[k][reason+'_candidate_values']+=len(qfiltered(cp[g],profilekeys(k))[0]);core[k][reason+'_candidate_unresolved']+=len(qfiltered(cp[g],profilekeys(k))[2])
    report=json.loads((cand/'takeoff.json').read_text()); diag=json.loads((cand/'diagnostics.json').read_text()); side=report['elements'];ids={row['ifc_global_id'] for row in side};assert None not in ids and len(ids)==len(side) and ids<=set(c)
    coverage=C();sidechecks=C();box_classes=C()
    for row in side:
        g=row['ifc_global_id'];k=row['ifc_class'];assert classify(c[g])==k
        ks=profilekeys(k);cov=coverage;cov['expected']+=len(ks)
        cov['present_positive']+=sum(positive(cp[g][0].get(key)) for key in ks);cov['present_zero']+=sum(cp[g][0].get(key)==0 for key in ks);cov['unresolved']+=sum(key in cp[g][2] for key in ks)
        for field,item in row['quantities'].items():
            key=(PROFILES[k][0],field)
            if key in cp[g][0] and item['unit']==cp[g][1][key] and math.isclose(item['value'],cp[g][0][key],rel_tol=1e-7,abs_tol=5.1e-7): sidechecks['ifc_values_exact_unit_value']+=1
            else: sidechecks['ifc_value_or_unit_mismatch']+=1
        if row.get('bounding_box_approximation'):box_classes[k]+=1
    cov['missing']=coverage['expected']-coverage['present_positive']-coverage['present_zero']-coverage['unresolved'];cov['sidecar_reported']=sum(v['reported_fields'] for v in report['coverage_by_class'].values());cov['sidecar_missing']=sum(v['missing_fields'] for v in report['coverage_by_class'].values());cov['missing_with_review_alternative']=sum(v['missing_fields_with_review_alternative'] for v in report['coverage_by_class'].values())
    recover=collections.defaultdict(C); member_geometry=C(); member_ratios=[]; member_errors=[]
    for row in report.get('recovered_quantities',[]):
        g=row['ifc_global_id']; key=row['qto_set'],row['field']; m=recover[row['method']];m['rows']+=1
        if g not in matched or key not in rp[g][0]:m['no_same_identity_reference']+=1
        elif rp[g][1][key]!=row['unit']:m['reference_unit_mismatch']+=1
        else:m['within_1pct' if close(row['value'],rp[g][0][key]) else 'outside_1pct']+=1
        # Separate independent native reference geometry predicate. Do not
        # rewrite the raw Autodesk Qto denominator or infer that every
        # occurrence of this newer exporter has the same defect.
        if (g in matched and key==SECTION_KEY and row['method']=='native_saved_mesh_projected_end_planes'
                and r[g].is_a()=='IfcMember' and getattr(r[g],'PredefinedType',None)=='MULLION'):
            member_geometry['strict_geometry_oracle_candidates']+=1
            area=reference_member_profile_area(r[g],project_units(rm));kind='profile'
            if area is None: area=reference_member_polygon_area(r[g],project_units(rm));kind='polygon'
            if area is None: member_geometry['geometry_unavailable']+=1
            elif close(row['value'],area):
                member_geometry[kind+'_within_1pct']+=1;member_errors.append(abs(row['value']-area))
                if key in rp[g][0] and rp[g][1][key]=='m2':
                    member_ratios.append(rp[g][0][key]/area)
                    if not close(rp[g][0][key],area):member_geometry['raw_reference_qto_disagrees_with_own_profile']+=1
            else: member_geometry[kind+'_outside_1pct']+=1
    settings=ifcopenshell.geom.settings();settings.set('use-world-coords',True)
    geo=collections.defaultdict(C);maxerr=0.
    for g in sorted(matched):
        l,rr=bounds(settings,c[g]),bounds(settings,r[g]);stats=geo[classify(r[g])];stats['exact_class_matched']+=1
        if not l and not rr:stats['neither_body_kernel']+=1
        elif not l:
            stats['candidate_body_kernel_missing']+=1
            stats['candidate_body_declared_but_kernel_missing' if declared_body(c[g]) else 'candidate_no_declared_body']+=1
        elif not rr:stats['reference_body_kernel_missing']+=1
        else:
            stats['both_body_kernel']+=1;delta=float(np.max(np.abs(l[0]-rr[0])));maxerr=max(maxerr,delta)
            stats['both_aabb_max_delta_le_1mm']+=int(delta<=.001);stats['both_aabb_max_delta_le_10mm']+=int(delta<=.01);stats['both_aabb_max_delta_gt_10mm']+=int(delta>.01)
            stats['candidate_triangles']+=l[1];stats['reference_triangles']+=rr[1]
    sumc=lambda d:dict(sum(d.values(),C()))
    result={'schema_version':1,'fixture':'Strategie-Digitali Villa Savoye Revit 2026 public first test','reference_commit':'19adc62833a8a27da763004dbc3db0db5bb3c624','rvt_sha256':PIN_RVT,'reference_ifc_sha256':PIN_IFC,'candidate_binary_sha256':PIN_BIN,'artifact_hashes':artifacts,'source_date_epoch':946684800,'source_metadata':{'saved_release':2026,'build':'20260731_1210(x64)','unique_document_increments':5,'reference_producing_application':'Autodesk Revit 26.5.0.55','reference_export_mvd':'DesignTransferView_V1.0','reference_number_of_saves':5,'same_save_evidence':'publisher final-run pair, release and count of saves; exact VersionGUID not independently matched'},'candidate_profile':{'schema':cm.schema,'reference_schema':rm.schema,'identity':{'candidate_nonopenings_and_spaces':len(c),'reference_nonopenings_and_spaces':len(r),'exact_guid':len(common),'exact_guid_and_class':len(matched),'reference_only':len(set(r)-common),'candidate_only':len(set(c)-common),'class_mismatch':dict(class_mismatch),'exact_class_tag_audit':dict(matched_tags),'reference_openings_separate':len(rm.by_type('IfcOpeningElement')),'candidate_openings_separate':len(cm.by_type('IfcOpeningElement')),'exact_opening_guids_separate':len({e.GlobalId for e in rm.by_type('IfcOpeningElement')}&{e.GlobalId for e in cm.by_type('IfcOpeningElement')})},'quantity':{'all_explicit_reference':sum(len(q[0]) for q in rp.values()),'all_explicit_candidate':sum(len(q[0]) for q in cp.values()),'authority':sumc(authority),'authority_by_class':{k:dict(v) for k,v in authority.items()},'reference_profile':sumc(core),'reference_profile_by_class':{k:dict(v) for k,v in core.items()},'candidate_report_profile_counts':dict(coverage),'candidate_report_sidecar_consistency':dict(sidechecks),'recovered':{k:dict(v) for k,v in recover.items()},'supplemental_review_only_rows':len(report.get('supplemental_review_quantities',[])),'separate_member_geometry_oracle':{'counts':dict(member_geometry),'max_candidate_area_error_m2':max(member_errors,default=None),'range_raw_reference_qto_over_reference_profile_area':[min(member_ratios,default=None),max(member_ratios,default=None)],'note':'New narrow holdout evidence only; no blanket Qto exception. The conventional raw IFC counts are unchanged.'}},'geometry':{'world_aabb_aggregate':sumc(geo),'world_aabb_by_class':{k:dict(v) for k,v in geo.items()},'maximum_aabb_delta_m':maxerr,'diagnostic_exported':{k:diag['exported'][k] for k in ('building_elements','building_elements_with_geometry','building_elements_carried_by_parts','bounding_box_bodies','bounding_box_spaces','body_sources','wall_cut_openings_left_out','saved_mesh_refusals')},'sidecar_box_by_class':dict(box_classes)},'limits':'Exact GlobalId+class match; duplicate tags not keys. Explicit instance SI Qto only, no known-defect exceptions for this new holdout; 1%/1e-5 SI abs. AABB world-space sanity only, not precise surfaces/volume/closed-solid proof; kernel failures distinguished from no body where possible. Pair shows same release and count-of-saves 5 but exact VersionGUID not independently matched; no production qualification.'}}
    if bool(a.production_bin)!=bool(a.production_dir): ap.error('provide both production parity inputs or neither')
    if a.production_bin:
        assert sha(a.production_bin)==PIN_PRODUCTION_BIN
        p_art={name:sha(a.production_dir/name) for name in artifacts}; assert p_art==artifacts
        result['production_binary_parity']={'binary_sha256':PIN_PRODUCTION_BIN,'artifact_hashes':p_art,'all_four_byte_exact':True,'same_ordinary_flags_epoch_required':True}
    if a.wall_cut_results:
        cut=json.loads(a.wall_cut_results.read_text());assert cut['schema_version']==1 and cut['candidate_sha256']==artifacts['model.ifc'] and cut['reference_sha256']==PIN_IFC
        result['separate_wall_cut_audit']={'aggregate_sha256':sha(a.wall_cut_results),'result':cut}
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n');print(json.dumps({'identity':result['candidate_profile']['identity'],'qty':{'all':result['candidate_profile']['quantity']['authority'],'core':result['candidate_profile']['quantity']['reference_profile'],'coverage':dict(coverage),'recover':{k:dict(v) for k,v in recover.items()}},'geometry':result['candidate_profile']['geometry']['world_aabb_aggregate'],'maximum_aabb_delta_m':maxerr},indent=2))
if __name__=='__main__': main()
