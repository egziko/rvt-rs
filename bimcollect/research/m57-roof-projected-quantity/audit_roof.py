#!/usr/bin/env python3
"""Actual selected recovery audit; independent forward graph and typed SI Qto.
Only aggregate report emitted; raw fixture files remain local.
"""
import argparse, collections, functools, hashlib, json, pathlib, sys
import ifcopenshell
QTO='Qto_RoofBaseQuantities'; FIELD='ProjectedArea'; KEY=(QTO,FIELD)
METHOD='native_2025_complete_extrusion_roof_projected_top'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def graph(model):
    active=set()
    @functools.lru_cache(maxsize=None)
    def fp(id):
        assert id not in active,'unexpected forward cycle';active.add(id)
        try:
            e=model.by_id(id);return hashlib.sha256(json.dumps([e.is_a(),[val(v) for v in e]],separators=(',',':'),allow_nan=False).encode()).hexdigest()
        finally: active.remove(id)
    def val(v):
        if isinstance(v,ifcopenshell.entity_instance):return ['entity',fp(v.id())] if v.id() else ['typed',v.is_a(),val(v.wrappedValue)]
        if isinstance(v,(tuple,list)):return [val(x) for x in v]
        return v
    return collections.Counter(fp(e.id()) for e in model)
def audit(repo,old,new,ref,repeat,source_aggregate):
    sys.path.insert(0,str(repo/'bimcollect'))
    from quantity_oracle import dimensional_qtos,project_units
    a,b,r,s=[ifcopenshell.open(str(p)) for p in (old/'model.ifc',new/'model.ifc',ref,repeat)]
    aa,bb,rr,ss=[i.by_type('IfcRoof') for i in (a,b,r,s)];assert all(len(v)==1 for v in (aa,bb,rr,ss))
    ea,eb,er,es=[i[0] for i in (aa,bb,rr,ss)];assert len({(e.GlobalId,e.Tag) for e in (ea,eb,er,es)})==1
    guid=ea.GlobalId;tag=ea.Tag
    qa,qb,qr,qs=[dimensional_qtos(e,project_units(f),reference=(i>=2)) for i,(e,f) in enumerate(zip([ea,eb,er,es],[a,b,r,s]))]
    assert not qa[2] and qa[0]=={} and qa[1]=={}
    assert not qb[2] and set(qb[0])=={KEY} and qb[1]=={KEY:'m2'}
    assert qr==qs and not qr[2] and qr[1][KEY]=='m2' and qr[1][(QTO,'NetArea')]=='m2'
    source=json.loads(source_aggregate.read_text());x=source['projected_area_m2'];assert source['selected_default_phase_matches_roof'] and source['phase_presence']==[False,True]
    assert abs(x-qr[0][KEY])<=1e-9 and abs(qb[0][KEY]-qr[0][KEY])<=5.1e-7
    at,bt=[json.loads((p/'takeoff.json').read_text()) for p in (old,new)];prior=at['recovered_quantities'];rows=bt['recovered_quantities'];added=[e for e in rows if e['method']==METHOD];assert len(added)==1 and [e for e in rows if e['method']!=METHOD]==prior
    row=added[0];assert row['element_id']==tag and row['ifc_global_id']==guid and row['ifc_class']=='IFCROOF' and row['qto_set']==QTO and row['field']==FIELD and row['unit']=='m2' and abs(row['value']-x)<=1e-10
    old_rows={e['ifc_global_id']:e for e in at['elements']};new_rows={e['ifc_global_id']:e for e in bt['elements']};assert len(old_rows)==len(at['elements'])==len(new_rows)==len(bt['elements']) and old_rows.keys()==new_rows.keys()
    nr=new_rows[guid];orr=old_rows[guid];assert set(nr['quantities'])=={FIELD} and nr['quantities'].pop(FIELD)['unit']=='m2' and nr['missing_fields']==['NetArea'] and set(orr['missing_fields'])=={'NetArea',FIELD};nr['missing_fields']=orr['missing_fields'];bt['recovered_quantities']=prior
    c=bt['coverage_by_class']['IFCROOF'];assert c['reported_fields']==1 and c['missing_fields']==1;c['reported_fields']-=1;c['missing_fields']+=1;assert bt==at,'unrelated report values changed'
    # A formerly absent Qto set now has one exact occurrence set, assignment
    # and area leaf. Strip only those three and compare all old forward graphs.
    rels=[x for x in eb.IsDefinedBy if x.RelatingPropertyDefinition.is_a('IfcElementQuantity') and x.RelatingPropertyDefinition.Name==QTO];assert len(rels)==1
    rel=rels[0];qset=rel.RelatingPropertyDefinition;assert rel.RelatedObjects==(eb,) and len(qset.Quantities)==1
    leaf=qset.Quantities[0];assert leaf.is_a()=='IfcQuantityArea' and leaf.Name==FIELD
    assert tuple(b.get_inverse(qset))==(rel,) and tuple(b.get_inverse(leaf))==(qset,)
    b.remove(rel);b.remove(qset);b.remove(leaf);ag,bg=graph(a),graph(b);assert ag==bg,'unrelated STEP graph changed'
    assert sha(old/'color.json')==sha(new/'color.json')
    ad,bd=[json.loads((p/'diagnostics.json').read_text()) for p in (old,new)];delta=bd['exported']['total_entities']-ad['exported']['total_entities'];assert delta==1;bd['exported']['total_entities']-=1;assert bd==ad,'unrelated diagnostics changed'
    return {'added_standard_quantities':1,'exact_existing_step_entities':sum(ag.values()),'new_STEP_entities':3,'previous_recovery_entries_preserved':len(prior),'exact_non_target_report_values':True,'exact_color_artifact':True,'only_diagnostics_model_entity_count_delta':delta,'source_reference_area_delta_m2':abs(x-qr[0][KEY]),'serialized_reference_area_delta_m2':abs(qb[0][KEY]-qr[0][KEY]),'exact_repeated_reference_qto_map':True,'target_roof_coverage_before_after_expected':[0,1,2],'source_aggregate':source,'net_area_promoted':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('repo','old','new','ref','repeat','source_aggregate'):p.add_argument(name,type=pathlib.Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))
