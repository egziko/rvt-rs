#!/usr/bin/env python3
"""Pinned public 12-model actual CLI regression; M21 2022 opt-in delta only.

The M20 historical artifact manifest and additional-version manifest are
strictly verified against existing baseline artifacts and RVT bytes. Runs
are sequential, with old research environment variables stripped. Eleven
ordinary-with-recovery lanes must remain byte-for-byte exact across all
four artifacts. The 2022 house is the only intended difference; separately
verify its actual no-recovery baseline and candidate are byte-for-byte exact
and that its with-recovery graph adds only 15 perimeter values, all matching
the pinned same-save IFC. No raw model content is emitted in aggregate.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, subprocess, sys, time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import audit_m20_default_controls as m20
import ifcopenshell
from quantity_oracle import dimensional_qtos, project_units

ART=m20.ARTIFACTS
METHOD='native_2022_opening_closed_rectangular_cut_perimeter'
M20_BINARY='647a7a342a547f8e3be57e7d3ae73c73515bd5df53d55d8ce78ebd14e87330bd'

def require(x,msg):
    if not x: raise ValueError(msg)

def sha(p): return m20.sha(p)
def read(p): return json.loads(p.read_text())
def write(p,d): p.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+'\n')
def hashes(path): return {n:sha(path/n) for n in ART}
def key(r): return r['ifc_global_id'],r['qto_set'],r['field']
def uniq(rows,k):
    out={k(r):r for r in rows};require(len(out)==len(rows),'duplicate identity');return out

def canonical_graph(model, expected_perimeter_sets=frozenset()):
    """Full forward entity graph multiset, strip only new owned quantity leaves."""
    omitted=set()
    for q in model.by_type('IfcElementQuantity'):
        if q.GlobalId not in expected_perimeter_sets: continue
        p=[f for f in q.Quantities if f.Name=='Perimeter']
        require(len(p)==1 and p[0].is_a('IfcQuantityLength'),'exact one expected quantity leaf')
        require({e.id() for e in model.get_inverse(p[0])}=={q.id()},'new perimeter shared or used outside owner')
        omitted.add(p[0].id())
    require(len(omitted)==len(expected_perimeter_sets),'missing or shared expected leaf')
    active=set()
    @lru_cache(maxsize=None)
    def digest(eid):
        require(eid not in active,'forward graph cycle');active.add(eid)
        try:
            e=model.by_id(eid); attrs=[]
            for i,v in enumerate(e):
                if e.is_a('IfcElementQuantity') and e.GlobalId in expected_perimeter_sets and e.attribute_name(i)=='Quantities':
                    v=tuple(q for q in v if q.id() not in omitted)
                attrs.append(value(v))
            return hashlib.sha256(json.dumps([e.is_a(),attrs],separators=(',',':'),allow_nan=False).encode()).hexdigest()
        finally:active.remove(eid)
    def value(v):
        if isinstance(v,ifcopenshell.entity_instance):
            require(v.id() not in omitted,'unexpected new leaf reference')
            return ('entity',digest(v.id())) if v.id() else ('typed',v.is_a(),value(v.wrappedValue))
        if isinstance(v,(list,tuple)): return tuple(value(x) for x in v)
        return v
    return Counter(digest(e.id()) for e in model if e.id() not in omitted),len(omitted)

def audit_2022(prior,candidate,reference,source):
    from audit_m13_legacy_openings import PINS,check_pin
    release,expected_count,source_pin,ref_pin=PINS['house22'];require(release==2022 and expected_count==15,'pin scope')
    check_pin(source,source_pin);check_pin(reference,ref_pin)
    b,c,r=[ifcopenshell.open(str(p)) for p in [prior/'model.ifc',candidate/'model.ifc',reference]]
    require(b.schema==c.schema==r.schema=='IFC4','schema changed')
    t0,t1=map(read,(prior/'takeoff.json',candidate/'takeoff.json'))
    q0,q1=(uniq(t['recovered_quantities'],key) for t in (t0,t1))
    added=set(q1)-set(q0)
    require(len(added)==15 and set(q0)<=set(q1) and all(q0[k]==q1[k] for k in q0),'wrong recovery delta')
    require(all(k[2]=='Perimeter' and k[1] in ('Qto_DoorBaseQuantities','Qto_WindowBaseQuantities') for k in added),'unexpected recovery field')
    t0e,t1e=(uniq(t['elements'],lambda row:row['ifc_global_id']) for t in (t0,t1))
    require(t0e.keys()==t1e.keys(),'takeoff identity drift')
    units=[project_units(m) for m in (b,c,r)]
    newowners=set(); max_e=0.
    for k in added:
        g,qset,name=k; before,after,ref=[m.by_guid(g) for m in (b,c,r)]
        require(before.is_a()==after.is_a()==ref.is_a() and before.Tag==after.Tag==ref.Tag,'opening identity drift')
        require(before.is_a() in ('IfcDoor','IfcWindow'),'wrong Qto owner')
        pq=(qset,name)
        (q_b,unit_b,bad_b),(q_c,unit_c,bad_c),(q_r,unit_r,bad_r)=[dimensional_qtos(e,u) for e,u in zip((before,after,ref),units)]
        require(pq not in q_b and pq not in bad_b and pq in q_c and pq in q_r and pq not in bad_c and pq not in bad_r,'perimeter missing/invalid')
        require(unit_c[pq]==unit_r[pq]=='m','non-metre perimeter')
        row=q1[k];require(row['method']==METHOD and row['unit']=='m' and row['element_id']==str(after.Tag),'wrong provenance')
        require(math.isfinite(row['value']) and row['value']>0 and abs(row['value']-q_r[pq])<=1e-8,'recovered reference mismatch')
        er=abs(q_c[pq]-q_r[pq]);require(er<=5.1e-7,'serialized perimeter differs from reference');max_e=max(max_e,er)
        rels=[x for x in after.IsDefinedBy if x.is_a('IfcRelDefinesByProperties') and x.RelatingPropertyDefinition.is_a('IfcElementQuantity') and x.RelatingPropertyDefinition.Name==qset]
        require(len(rels)==1 and len(rels[0].RelatedObjects)==1,'unexpected shared Qto set')
        newowners.add(rels[0].RelatingPropertyDefinition.GlobalId)
        old,new=t0e[g],t1e[g];v=new['quantities'][name]
        require(v['source']=='exported_ifc_qto' and v['unit']=='m' and v['value']==row['value'],'takeoff perimeter provenance/value mismatch')
        require(dict(new,quantities={k:v for k,v in new['quantities'].items() if k!=name})==old,'unrelated opening row changed')
    require(len(newowners)==15,'unexpected owner sharing')
    changed={k[0] for k in added}
    require(all(t0e[g]==t1e[g] for g in t0e if g not in changed),'unrelated takeoff element changed')
    require({k:v for k,v in t0.items() if k not in ('elements','recovered_quantities')}=={k:v for k,v in t1.items() if k not in ('elements','recovered_quantities')},'unrelated takeoff report changed')
    cg,removed=canonical_graph(c,newowners);bg,_=canonical_graph(b)
    require(removed==15 and cg==bg,'full IFC graph changed beyond new owned perimeter leaves')
    require(all(sha(prior/n)==sha(candidate/n) for n in ('diagnostics.json','colors.json')),'diagnostics/colors changed')
    return {'reference_values_exact_within_serialization_tolerance':15,'max_serialized_reference_error_m':max_e,'restored_full_graph_entity_count':sum(bg.values()),'only_quantity_leaves_removed_for_comparison':removed,'all_prior_recovery_records_preserved':len(q0),'unchanged_takeoff_rows':len(t0e)-len(changed),'full_ifc_graph_exact_after_removing_expected_leaves':True,'diagnostics_colors_exact':True}

def run(args):
    # Resolve paths before changing CWD for the historical CLI invocation.
    binary=args.candidate.resolve();baseline_binary=args.baseline.resolve()
    time.sleep(2) # Allow a concurrently staged executable copy to finish.
    require(sha(baseline_binary)==M20_BINARY,'M20 baseline binary pin mismatch')
    core_rows=m20.manifest(args.historical);fixtures=m20.resolve_fixtures(args.core_fixtures,core_rows)
    expected20=read(args.extra_manifest)
    require(expected20['candidate_binary_sha256']==M20_BINARY and expected20['exact_models']==5,'M20 additional manifest pin/scope')
    a20=read(args.core_baselines/'results.json')
    require(a20['binary_sha256']['candidate']==M20_BINARY and a20['complete'] and a20['ordinary_runs']==7,'M20 core results pin/scope')
    rows=[]
    for m,source in fixtures.items():
        base=args.core_baselines/f'{m}-1-candidate';exp=core_rows[m]['baseline_and_instrumented_artifact_sha256']
        require(hashes(base)==exp,'historical baseline artifact mismatch: '+m)
        rows.append((m,source,base,exp,core_rows[m]['source_public_rvt']['sha256']))
    version_source={f.stem:f.resolve() for f in args.version_fixtures.rglob('*.rvt')}
    require(set(version_source)==set(expected20['models']),'version fixture scope')
    for model,data in expected20['models'].items():
        pin=data['candidate']['source_sha256'];f=version_source[model];require(sha(f)==pin,'pinned version source mismatch: '+model)
        base=args.version_baselines/model;exp=data['candidate']['artifact_sha256']
        require(hashes(base)==exp,'M20 version historical artifact mismatch: '+model)
        rows.append((model,f,base,exp,pin))
    # Stable initial binary fingerprint; make no performance inference from
    # wall times while concurrent development jobs run.
    binsha=sha(binary);args.output.mkdir(parents=True,exist_ok=False)
    report={'schema_version':1,'complete':False,'baseline_binary_sha256':M20_BINARY,'candidate_binary_sha256':binsha,'source_date_epoch':946684800,'recovered_quantity_lane':True,'runs':[],'exceptions':[],'errors':[]}
    def save():write(args.output/'progress.json',report)
    save()
    # The two large models last, to accommodate other active validators.
    rows.sort(key=lambda r: (r[0] in {'office','housing','autodesk'},r[0]))
    for m,source,base,exp,pin in rows:
        d=args.output/m
        try:
            t=m20.invoke(m20.args_for(binary,source),d,m20.clean_env());require(t['exit_code']==0,'conversion exited nonzero')
            new=hashes(d);diff=[n for n in ART if exp[n]!=new[n]]
            row={'model':m,'source_sha256':pin,'baseline_artifact_sha256':exp,'candidate_artifact_sha256':new,'changed_artifacts':diff,'exact_artifact_count':4-len(diff),'decoded_revit_version':read(d/'diagnostics.json')['input']['revit_version'],'artifact_bytes':{n:(d/n).stat().st_size for n in ART},**t}
            report['runs'].append(row)
            if m=='rvt-holdout-2022':
                require(set(diff)=={'model.ifc','takeoff.json'},'unexpected 2022 artifact delta')
                q=audit_2022(base,d,source.with_suffix('.ifc'),source);row['intentional_perimeter_only']=q;report['exceptions'].append(m)
            else: require(not diff,'unexpected artifact delta: '+','.join(diff))
            row['accepted']=True
            print(m,'PASS',row['exact_artifact_count'],'/4 exact',t['elapsed_seconds'],flush=True)
        except Exception as exc:
            report['errors'].append({'model':m,'error':type(exc).__name__,'reason':str(exc)[:400]});print(m,'FAIL',str(exc)[:300],flush=True)
        save()
    try:
        source=version_source['rvt-holdout-2022'];dest=args.output/'no-recovery-2022'
        timings={}
        for lane,exe in [('baseline',baseline_binary),('candidate',binary)]:
            timings[lane]=m20.invoke(m20.args_for(exe,source,recover=False),dest/lane,m20.clean_env());require(timings[lane]['exit_code']==0,'no-recovery conversion failed')
        old,new=hashes(dest/'baseline'),hashes(dest/'candidate');require(old==new,'2022 no-recovery default changed')
        report['no_recovery_2022_control']={'all_four_artifacts_byte_identical':True,'artifact_sha256':new,'metrics':timings}
    except Exception as exc:report['errors'].append({'model':'2022-no-recovery','error':type(exc).__name__,'reason':str(exc)[:400]})
    try:report['negative_controls']=m20.invalid_cases(binary,fixtures,args.output/'negative-controls')
    except Exception as exc:report['errors'].append({'model':'negative-controls','error':type(exc).__name__,'reason':str(exc)[:400]})
    require(sha(binary)==binsha,'candidate binary changed midrun')
    report['matched_models']=sum(bool(r.get('accepted')) for r in report['runs']);report['byte_exact_models']=sum(r['exact_artifact_count']==4 for r in report['runs']);report['byte_exact_artifacts']=sum(r['exact_artifact_count'] for r in report['runs'])
    report['complete']=len(report['runs'])==12 and report['matched_models']==12 and len(report.get('negative_controls',[]))==5 and not report['errors']
    report['timing_caveat']='Sequential converter runs, competing unrelated development jobs may affect timing. No acceleration claim.'
    save();write(args.output/'results.json',report);return report['complete']

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ['candidate','baseline','historical','extra_manifest','core_baselines','version_baselines','version_fixtures','output']:
        ap.add_argument('--'+n.replace('_','-'),type=Path,required=True)
    ap.add_argument('--core-fixtures',nargs='+',type=Path,required=True)
    a=ap.parse_args();sys.exit(0 if run(a) else 1)
if __name__=='__main__':main()
