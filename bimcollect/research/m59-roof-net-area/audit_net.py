#!/usr/bin/env python3
"""M59 isolated added roof NetArea and independent typed IFC audit.
No raw fixture geometry or identities emitted; inputs remain local.
"""
import argparse, collections, functools, hashlib, json, pathlib, sys
import ifcopenshell, ifcopenshell.geom
import numpy as np
QTO='Qto_RoofBaseQuantities'; FIELD='NetArea'; KEY=(QTO,FIELD)
PROJECTED=(QTO,'ProjectedArea')
METHOD='native_2025_complete_extrusion_roof_outer_skin'
REF_SHA=('26af7b65e351a08dccd850f57ae1fdd02b595b355c8101f51f1984bdade02cae','efc85e2b943ed84d4cc22dcd84712023710a182cb01b5d17b1fec5d57dc9031e')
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
def geometry(e):
    st=ifcopenshell.geom.settings();st.set('use-world-coords',True)
    sh=ifcopenshell.geom.create_shape(st,e);v=np.array(sh.geometry.verts).reshape(-1,3);t=np.array(sh.geometry.faces).reshape(-1,3)
    a=v[t];n=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0]);l=np.linalg.norm(n,axis=1)
    assert np.all(np.isfinite(l)) and np.all(l>0)
    out={}
    for label,sel in [('top',n[:,2]>l*1e-10),('bottom',n[:,2]< -l*1e-10),('vertical',abs(n[:,2])<=l*1e-10)]:
        out[label]={'triangles':int(sel.sum()),'area_m2':float(l[sel].sum()*0.5),'projected_m2':float(n[sel,2].sum()*0.5)}
    return out
def dims_area(e,units):
    a=[p for r in e.IsDefinedBy if r.is_a('IfcRelDefinesByProperties') and r.RelatingPropertyDefinition.is_a('IfcPropertySet') and r.RelatingPropertyDefinition.Name=='Dimensions' for p in r.RelatingPropertyDefinition.HasProperties if p.Name=='Area']
    assert len(a)==1 and a[0].is_a('IfcPropertySingleValue') and a[0].NominalValue.is_a('IfcAreaMeasure') and a[0].Unit is None
    return a[0].NominalValue.wrappedValue
def audit(repo,old,new,ref,repeat,source_aggregate):
    assert (sha(ref),sha(repeat))==REF_SHA
    sys.path.insert(0,str(repo/'bimcollect'))
    from quantity_oracle import dimensional_qtos,project_units
    a,b,r,s=[ifcopenshell.open(str(p)) for p in (old/'model.ifc',new/'model.ifc',ref,repeat)]
    aa,bb,rr,ss=[i.by_type('IfcRoof') for i in (a,b,r,s)];assert all(len(v)==1 for v in (aa,bb,rr,ss))
    ea,eb,er,es=[i[0] for i in (aa,bb,rr,ss)];assert len({(e.GlobalId,e.Tag) for e in (ea,eb,er,es)})==1
    assert all(not e.HasOpenings and not e.IsDecomposedBy for e in (ea,eb,er,es))
    guid=ea.GlobalId;tag=ea.Tag
    qa,qb,qr,qs=[dimensional_qtos(e,project_units(f),reference=(i>=2)) for i,(e,f) in enumerate(zip([ea,eb,er,es],[a,b,r,s]))]
    assert not qa[2] and set(qa[0])=={PROJECTED} and qa[1]=={PROJECTED:'m2'}
    assert not qb[2] and set(qb[0])=={KEY,PROJECTED} and qb[1]=={KEY:'m2',PROJECTED:'m2'} and qb[0][PROJECTED]==qa[0][PROJECTED]
    assert qr==qs and not qr[2] and qr[1][KEY]=='m2' and qr[1][PROJECTED]=='m2'
    assert all(x.is_a('IfcSIUnit') and x.Name=='SQUARE_METRE' and x.Prefix is None for f in (r,s) for x in f.by_type('IfcProject')[0].UnitsInContext.Units if x.UnitType=='AREAUNIT')
    ref_area=qr[0][KEY];assert dims_area(es,project_units(s))==ref_area
    source=json.loads(source_aggregate.read_text());lo,hi=source['native_source_bounds_m2'];x=(lo+hi)/2
    assert abs(x-ref_area)<=ref_area*1e-2 and abs(qb[0][KEY]-x)<=5.1e-7
    geo=[geometry(e) for e in (ea,eb,er,es)];assert geo[0]==geo[1] and geo[2]==geo[3]
    assert all(e.Representation.Representations[0].RepresentationType=='Tessellation' and len(e.Representation.Representations[0].Items)==1 and e.Representation.Representations[0].Items[0].is_a('IfcPolygonalFaceSet') for e in (er,es))
    assert abs(geo[1]['top']['area_m2']-x)<2e-4*x and abs(geo[2]['top']['area_m2']-ref_area)<2e-4*ref_area
    at,bt=[json.loads((p/'takeoff.json').read_text()) for p in (old,new)];prior=at['recovered_quantities'];rows=bt['recovered_quantities'];added=[e for e in rows if e['method']==METHOD];assert len(added)==1 and [e for e in rows if e['method']!=METHOD]==prior
    row=added[0];assert row['element_id']==tag and row['ifc_global_id']==guid and row['ifc_class']=='IFCROOF' and row['qto_set']==QTO and row['field']==FIELD and row['unit']=='m2' and abs(row['value']-x)<=1e-9
    old_rows={e['ifc_global_id']:e for e in at['elements']};new_rows={e['ifc_global_id']:e for e in bt['elements']};assert len(old_rows)==len(at['elements'])==len(new_rows)==len(bt['elements']) and old_rows.keys()==new_rows.keys()
    nr=new_rows[guid];orr=old_rows[guid];assert set(nr['quantities'])=={FIELD,'ProjectedArea'} and nr['quantities'].pop(FIELD)['unit']=='m2' and nr['missing_fields']==[] and orr['missing_fields']==[FIELD];nr['missing_fields']=orr['missing_fields'];bt['recovered_quantities']=prior
    c=bt['coverage_by_class']['IFCROOF'];assert c['reported_fields']==2 and c['missing_fields']==0;c['reported_fields']-=1;c['missing_fields']+=1;assert bt==at,'unrelated report values changed'
    # Add only one typed quantity leaf to the existing unique occurrence set.
    rels=[x for x in eb.IsDefinedBy if x.RelatingPropertyDefinition.is_a('IfcElementQuantity') and x.RelatingPropertyDefinition.Name==QTO];assert len(rels)==1
    rel=rels[0];qset=rel.RelatingPropertyDefinition;assert rel.RelatedObjects==(eb,) and len(qset.Quantities)==2
    leaf,=[x for x in qset.Quantities if x.Name==FIELD];assert leaf.is_a()=='IfcQuantityArea' and tuple(b.get_inverse(leaf))==(qset,) and tuple(b.get_inverse(qset))==(rel,)
    qset.Quantities=tuple(x for x in qset.Quantities if x!=leaf);b.remove(leaf);ag,bg=graph(a),graph(b);assert ag==bg,'unrelated STEP graph changed'
    color='color.json' if (old/'color.json').is_file() else 'colors.json';assert sha(old/color)==sha(new/color)
    ad,bd=[json.loads((p/'diagnostics.json').read_text()) for p in (old,new)];assert bd==ad,'unrelated diagnostics changed'
    return {'new_standard_quantities':1,'exact_existing_step_entities':sum(ag.values()),'new_STEP_entities':1,'previous_recovery_entries_preserved':len(prior),'all_unrelated_reports_and_color_exact':True,'target_roof_coverage_before_after_expected':[1,2,2],'reference_net_area_m2':ref_area,'reference_dimensions_area_exact':True,'source_midpoint_m2':x,'serialized_net_area_m2':qb[0][KEY],'source_reference_delta_m2':abs(x-ref_area),'reference_relative_error_percent':abs(x-ref_area)/ref_area*100,'source_serialized_delta_m2':abs(x-qb[0][KEY]),'native_reference_mesh':geo[2],'candidate_mesh':geo[1],'geometry_before_after_exact':True,'reference_geometry_repeat_exact':True,'source_aggregate':source}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('repo','old','new','ref','repeat','source_aggregate'):p.add_argument(name,type=pathlib.Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))
