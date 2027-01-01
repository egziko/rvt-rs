#!/usr/bin/env python3
"""Strict actual selected writer audit; emits only aggregate results."""
import argparse,collections,functools,hashlib,json,math,pathlib,sys
import ifcopenshell
FT=.3048
KEY=('Qto_WallBaseQuantities','GrossFootprintArea')
METHOD='native_2025_one_layer_mitre_plan_full_qto_consensus'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def audit(bimcollect,old,new,reference,source_rows,supplementary=None):
    sys.path.insert(0,str(bimcollect))
    from quantity_oracle import dimensional_qtos,project_units
    a,b,r=map(lambda p:ifcopenshell.open(str(p)),(old/'model.ifc',new/'model.ifc',reference))
    qmaps=[project_units(x) for x in (a,b,r)]
    domains=[[(e.GlobalId,e.Tag) for e in x.by_type("IfcWall")] for x in (a,b,r)]
    assert all(len(d)==len(set(d))==9 for d in domains) and set(domains[0])==set(domains[1])==set(domains[2])
    repeated=0
    if supplementary is not None:
        s=ifcopenshell.open(str(supplementary));su=project_units(s)
        assert {(e.GlobalId,e.Tag) for e in s.by_type("IfcWall")}==set(domains[2])
        for g,_ in domains[2]:
            assert dimensional_qtos(r.by_guid(g),qmaps[2],reference=True)==dimensional_qtos(s.by_guid(g),su,reference=True)
            repeated+=1
    at,bt=[json.loads((x/'takeoff.json').read_text()) for x in (old,new)]
    prior=[x for x in at.get('recovered_quantities',[])]
    after=[x for x in bt.get('recovered_quantities',[])]
    added=[x for x in after if x['method']==METHOD]
    assert len(added)==2 and [x for x in after if x['method']!=METHOD]==prior
    native={}
    for line in source_rows.read_text().splitlines():
        id,area,length,width,height=line.split()
        assert id not in native
        native[id]=[float(area)*FT**2,float(length)*FT,float(width)*FT,float(height)*FT]
    assert {x['element_id'] for x in added}==set(native)
    old_rows={e['ifc_global_id']:e for e in at['elements']};new_rows={e['ifc_global_id']:e for e in bt['elements']}
    assert len(old_rows)==len(at['elements'])==len(new_rows)==len(bt['elements'])
    assert old_rows.keys()==new_rows.keys()
    targets={x['ifc_global_id']:x for x in added}; assert len(targets)==2
    max_source_ref=max_writer_ref=0.0
    for guid,row in targets.items():
        id=row['element_id']; native_area,length,width,height=native[id]
        assert row['qto_set']==KEY[0] and row['field']==KEY[1] and row['unit']=='m2'
        assert row['ifc_class']=='IFCWALL' and abs(row['value']-native_area)<1e-9
        ap,bp,rp=[f.by_guid(guid) for f in (a,b,r)]
        assert all(x.is_a()=='IfcWall' and x.Tag==id for x in (ap,bp,rp))
        av,bv,rv=[dimensional_qtos(e,u,reference=(j==2)) for j,(e,u) in enumerate(zip((ap,bp,rp),qmaps))]
        assert KEY not in av[0] and KEY in bv[0] and KEY in rv[0]
        assert bv[1][KEY]==rv[1][KEY]=='m2'
        max_source_ref=max(max_source_ref,abs(native_area-rv[0][KEY]))
        max_writer_ref=max(max_writer_ref,abs(bv[0][KEY]-rv[0][KEY]))
        assert max_source_ref<=1e-9 and max_writer_ref<=5.1e-7
        assert all(abs(rv[0][(KEY[0],name)]-value)<1e-9 for name,value in [('Length',length),('Width',width),('Height',height),('NetVolume',native_area*height)])
        assert {k:v for k,v in bv[0].items() if k!=KEY}==av[0] and {k:v for k,v in bv[1].items() if k!=KEY}==av[1] and bv[2]==av[2]
        # Remove exactly the added dimensional leaf from the new graph, not
        # any other relation, metadata, placement, representation or quantity.
        qsets=[rel.RelatingPropertyDefinition for rel in bp.IsDefinedBy if rel.RelatingPropertyDefinition.is_a('IfcElementQuantity') and rel.RelatingPropertyDefinition.Name==KEY[0]]
        assert len(qsets)==1
        qset=qsets[0];leaf=[x for x in qset.Quantities if x.Name==KEY[1]]
        assert len(leaf)==1 and leaf[0].is_a()=='IfcQuantityArea'
        qset.Quantities=tuple(x for x in qset.Quantities if x!=leaf[0])
        b.remove(leaf[0])
        # Remove intended row-only changes before full report comparison.
        nr=new_rows[guid]; assert nr['quantities'].pop(KEY[1])['unit']=='m2'
        assert nr['missing_fields']==[]
        assert old_rows[guid]['missing_fields']==[KEY[1]]
        nr['missing_fields']=old_rows[guid]['missing_fields']
    bt['recovered_quantities']=prior
    assert bt['coverage_by_class']['IFCWALL']['reported_fields']==at['coverage_by_class']['IFCWALL']['reported_fields']+2
    assert bt['coverage_by_class']['IFCWALL']['missing_fields']==at['coverage_by_class']['IFCWALL']['missing_fields']-2
    bt['coverage_by_class']['IFCWALL']['reported_fields']-=2
    bt['coverage_by_class']['IFCWALL']['missing_fields']+=2
    assert bt==at, 'unintended report changes'
    # Full graph multiset equality, including all existing quantity sets,
    # type/placement/material relations, and geometric leaves. STEP ids
    # can move when a new leaf is serialized, so fingerprint all forwards.
    def graph(model):
        active=set()
        @functools.lru_cache(maxsize=None)
        def fp(id):
            assert id not in active,'unexpected forward cycle'
            active.add(id)
            try:
                e=model.by_id(id)
                return hashlib.sha256(json.dumps([e.is_a(),[val(v) for v in e]],separators=(',',':'),allow_nan=False).encode()).hexdigest()
            finally:active.remove(id)
        def val(v):
            if isinstance(v,ifcopenshell.entity_instance):return ['entity',fp(v.id())] if v.id() else ['typed',v.is_a(),val(v.wrappedValue)]
            if isinstance(v,(tuple,list)):return [val(x) for x in v]
            return v
        return collections.Counter(fp(e.id()) for e in model)
    ag=graph(a);bg=graph(b);assert ag==bg, 'unrelated semantic/geometry graph change'
    assert sha(old/'color.json')==sha(new/'color.json')
    da,db=[json.loads((x/'diagnostics.json').read_text()) for x in (old,new)]
    assert da==db, 'diagnostics changed'
    return {'added_standard_quantities':len(added),'prior_recovered_entries_exact':len(prior),'exact_existing_step_entities':sum(ag.values()),'exact_report_other_values':True,'exact_colors':True,'exact_diagnostics':True,'source_reference_max_abs_delta_m2':max_source_ref,'serialized_reference_max_abs_delta_m2':max_writer_ref,'native_same_revision_matches':2,'matched_full_wall_occurrence_domain':9,'exact_repeated_reference_wall_qto_maps':repeated,'all_other_step_graph_exact_after_removing_two_new_leaves':True}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('bimcollect','old','new','reference','source_rows'):p.add_argument(name,type=pathlib.Path)
    p.add_argument("--supplementary",type=pathlib.Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))
