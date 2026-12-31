#!/usr/bin/env python3
"""Pinned public MagiCAD/Revit 2024 discipline baseline, not native Qto truth.

Exact unique GlobalId/class only, no tag/name matching or fitted registration.
Geometry is bounded deterministic sampled world AABB sanity, not surface proof.
Outputs only counts, bounded statistics and hashes; no source/IFC model records.
"""
import argparse, collections, hashlib, json, math, time
from pathlib import Path
import ifcopenshell as ifc
import ifcopenshell.geom
import ifcopenshell.util.unit
import numpy as np
from quantity_oracle import PROFILES, dimensional_qtos, project_units
from rvt_ifc_quality import body_source, BOX_SOURCES
C = collections.Counter
PIN_RVT = '7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba'
PIN_IFC = '25f3f21240fbe3c4ed7b2cc90d5072fd81d0535f1bbed911ca653d7d92d88c46'
PIN_BIN = '0976be67ce3009a6a776f114096aaa801b5ea0bf86c5f27b1a60e5075a0bf323'
ARTIFACTS = ('model.ifc','diagnostics.json','takeoff.json','colors.json')
def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def read(p): return json.loads(Path(p).read_text())
def write(p,d): Path(p).write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+'\n')
def cl(e): return e.is_a().upper()
def products(m): return [e for e in m.by_type('IfcElement') if not e.is_a('IfcOpeningElement')]+list(m.by_type('IfcSpace'))
def census(xs):
    grouped=collections.defaultdict(list)
    for e in xs:
        g=getattr(e,'GlobalId',None)
        if isinstance(g,str) and len(g)==22: grouped[g].append(e)
    unique={g:v[0] for g,v in grouped.items() if len(v)==1}
    return unique,dict(total=len(xs),unique_guid_rows=len(unique),
        duplicate_guid_values=sum(len(v)>1 for v in grouped.values()),
        rows_with_duplicate_guid=sum(len(v) for v in grouped.values() if len(v)>1),
        missing_or_invalid_guid_rows=len(xs)-sum(len(v) for v in grouped.values()))
def body(e): return any(getattr(r,'RepresentationIdentifier',None)=='Body' and bool(r.Items) for r in (getattr(getattr(e,'Representation',None),'Representations',()) or ()))
def by_class(xs): return dict(C(cl(e) for e in xs))
def shape(settings,e):
    try:
        s=ifc.geom.create_shape(settings,e)
        p=np.asarray(s.geometry.verts,dtype=float).reshape(-1,3)
        triangles=len(s.geometry.faces)//3
        if len(p) and triangles and np.isfinite(p).all(): return np.stack([p.min(0),p.max(0)]),triangles,'finite_mesh'
        return None,0,'empty_or_nonfinite'
    except Exception: return None,0,'kernel_error'
def select(matched,cm,max_n):
    """Round-robin by class, sorted by digest of unique GlobalId, not by geometry."""
    g=collections.defaultdict(list)
    for guid in matched: g[cl(cm[guid])].append(guid)
    for k in g: g[k].sort(key=lambda x:hashlib.sha256(x.encode()).digest())
    order=sorted(g)
    out=[]
    while len(out)<max_n and any(g.values()):
        for k in order:
            if g[k] and len(out)<max_n: out.append(g[k].pop(0))
    return out
def port_graph(model):
    """Structural graph self-consistency, never native topology accuracy."""
    ports=model.by_type('IfcDistributionPort'); pids={p.id() for p in ports}
    owners=collections.defaultdict(set); owner_types={}
    for rel in model.by_type('IfcRelNests'):
        host=getattr(rel,'RelatingObject',None)
        if host is None:continue
        for obj in rel.RelatedObjects or ():
            if obj.id() in pids:
                owners[obj.id()].add(host.id());owner_types[host.id()]=cl(host)
    degrees=C();pairs=C(); invalid=0;selfloops=0;sameowner=0;unowned_endpoint=0
    joins=model.by_type('IfcRelConnectsPorts')
    for rel in joins:
        a=getattr(rel,'RelatingPort',None);b=getattr(rel,'RelatedPort',None)
        if a is None or b is None or a.id() not in pids or b.id() not in pids:
            invalid+=1;continue
        x,y=a.id(),b.id();degrees.update((x,y));pairs[tuple(sorted((x,y)))]+=1
        selfloops+=x==y;sameowner+=bool(owners[x]&owners[y]);unowned_endpoint+=not owners[x] or not owners[y]
    unconnected_classes=C(owner_types[next(iter(owners[p]))] if len(owners[p])==1 else 'not_unique_owner' for p in pids if degrees[p]==0)
    return {'candidate_distribution_ports':len(ports),'candidate_rel_connects_ports':len(joins),
        'unique_port_guids':len(set(p.GlobalId for p in ports)),'ports_with_exactly_one_nested_owner':sum(len(owners[p])==1 for p in pids),
        'ports_with_no_nested_owner':sum(not owners[p] for p in pids),'ports_with_multiple_nested_owners':sum(len(owners[p])>1 for p in pids),
        'port_connection_degree_counts':dict(C(degrees[p] for p in pids)),
        'duplicate_endpoint_pairs':sum(v>1 for v in pairs.values()),'invalid_endpoint_relationships':invalid,
        'self_loop_relationships':selfloops,'same_owner_connection_relationships':sameowner,'unowned_endpoint_relationships':unowned_endpoint,
        'degree_zero_ports_by_nested_owner_class':dict(unconnected_classes),
        'native_connectivity_accuracy_claim':False,'note':'Candidate IFC internal graph only; vendor reference has zero port relations; degree zero may be intentional.'}
def refusal_class_counts(diag):
    """Exported reason detail bucket, never emit model IDs or raw detail strings."""
    classes=C();refusal=collections.defaultdict(C)
    for row in diag.get('export_decisions',{}).get('entries',[]):
        klass=row.get('class','unknown')
        if row.get('reason')=='body_is_record_box':classes[klass]+=1
        if row.get('reason')=='saved_mesh_not_used':
            text=row.get('detail','')
            if text.startswith('partial: triangulated area mismatch:'):category='partial_triangulated_area_mismatch'
            elif text=='partial: disconnected UV boundary':category='partial_disconnected_uv_boundary'
            elif text=='collapsed ruled profile outside the measured duct fittings':category='collapsed_ruled_outside_measured_duct_fittings'
            else:category='other_or_unqualified_detail'
            refusal[klass][category]+=1
    return {'record_box_decision_counts_by_class':dict(classes),
        'saved_mesh_not_used_sanitized_reason_by_class':{k:dict(v) for k,v in refusal.items()},
        'saved_mesh_not_used_decisions':sum(sum(v.values()) for v in refusal.values())}
def main():
    p=argparse.ArgumentParser(__doc__);p.add_argument('rvt',type=Path);p.add_argument('reference',type=Path);p.add_argument('candidate_dir',type=Path);p.add_argument('binary',type=Path);p.add_argument('output',type=Path);p.add_argument('--max-geometry-pairs',type=int,default=128);p.add_argument('--geometry-wall-seconds',type=int,default=75);a=p.parse_args()
    assert sha(a.rvt)==PIN_RVT and sha(a.reference)==PIN_IFC and sha(a.binary)==PIN_BIN
    assert 0<=a.max_geometry_pairs<=256 and 0<=a.geometry_wall_seconds<=120
    d=a.candidate_dir; run=read(d/'run-meta.json')
    result={'schema_version':1,'scope':'Public Nordic HVAC Housing Concrete Building Permit discipline baseline; no native Autodesk Qto/connectivity ground truth and same native save not established',
        'rvt_sha256':PIN_RVT,'reference_ifc_sha256':PIN_IFC,'candidate_binary_sha256':PIN_BIN,'run':run,
        'candidate_artifact_hashes':{n:sha(d/n) for n in ARTIFACTS if (d/n).is_file()}}
    if run['exit_code']!=0 or not all((d/n).is_file() for n in ARTIFACTS):
        result['status']='conversion_refused_or_incomplete';write(a.output,result);return
    cm,rm=ifc.open(str(d/'model.ifc')),ifc.open(str(a.reference))
    cp,rp=products(cm),products(rm)
    c,ci=census(cp);r,ri=census(rp)
    common=c.keys()&r.keys();matched={g for g in common if cl(c[g])==cl(r[g])}
    mismatch=C(cl(r[g])+' -> '+cl(c[g]) for g in common-matched)
    tags=C()
    for g in matched:
        ct,rt=getattr(c[g],'Tag',None),getattr(r[g],'Tag',None)
        tags['same_nonempty' if ct and rt and ct==rt else 'both_absent' if not ct and not rt else 'different_or_one_absent']+=1
    body_counts=C((body(c[g]),body(r[g])) for g in matched)
    result.update(status='conversion_complete_comparison_in_progress',schemas={'candidate':cm.schema,'reference':rm.schema},
        identity={'candidate':ci,'reference':ri,'unique_exact_guid':len(common),'unique_exact_guid_and_exact_class':len(matched),
        'unique_candidate_only':len(c.keys()-r.keys()),'unique_reference_only':len(r.keys()-c.keys()),
        'guid_class_mismatch':dict(mismatch),'matched_class_counts':by_class(c[g] for g in matched),'matched_tag_observation':dict(tags),
        'candidate_classes':by_class(cp),'reference_classes':by_class(rp),
        'unique_unmatched_candidate_classes':by_class(c[g] for g in c.keys()-r.keys()),
        'unique_unmatched_reference_classes':by_class(r[g] for g in r.keys()-c.keys()),
        'matched_body_presence':{f'candidate_{x}_reference_{y}':n for (x,y),n in body_counts.items()},
        'candidate_openings':len(cm.by_type('IfcOpeningElement')),'reference_openings':len(rm.by_type('IfcOpeningElement'))})
    result['ifc_structure_observations']={k:{typ:len(model.by_type(typ)) for typ in ('IfcProject','IfcBuildingStorey','IfcElementQuantity','IfcDistributionPort','IfcRelConnectsPorts','IfcRelConnectsPortToElement','IfcDistributionSystem')} for k,model in (('candidate',cm),('reference',rm))}
    # Tags are only an unqualified namespace-bridge observation; never an identity key.
    ct,rt=[C(getattr(e,'Tag',None) for e in xs if getattr(e,'Tag',None)) for xs in (cp,rp)]
    result['unqualified_tag_namespace_observation']={
        'candidate_nonempty_rows':sum(ct.values()),'reference_nonempty_rows':sum(rt.values()),
        'candidate_unique_tags':sum(v==1 for v in ct.values()),'reference_unique_tags':sum(v==1 for v in rt.values()),
        'candidate_numeric_tag_rows':sum(v for k,v in ct.items() if k.isdigit()),
        'reference_numeric_tag_rows':sum(v for k,v in rt.items() if k.isdigit()),
        'exact_tag_overlap_only_when_unique_in_both':sum(1 for k in ct.keys()&rt.keys() if ct[k]==rt[k]==1),
        'used_for_geometry_quantity_class_identity_comparison':False,
        'reference_property_names_suggesting_explicit_native_id':sum(1 for x in rm.by_type('IfcPropertySingleValue') if any(y in x.Name.lower() for y in ('guid','revit','unique','element id','elementid','object id','objectid','identifier','identification'))),
        'note':'The vendor IFC numeric Tag and native export Tag namespaces overlap. No independent reference native owner field has been established; this is not used for pairing.'}
    source_counts=collections.defaultdict(C)
    for e in cp: source_counts[cl(e)][body_source(e) or 'no_unique_explicit_body_source']+=1
    result['candidate_explicit_body_source_by_class']={k:dict(v) for k,v in source_counts.items()}
    result['candidate_explicit_box_source_by_class']={k:sum(n for name,n in v.items() if name in BOX_SOURCES) for k,v in source_counts.items() if any(name in BOX_SOURCES for name in v)}
    result['length_unit_scale_to_m']={k:ifc.util.unit.calculate_unit_scale(model) for k,model in (('candidate',cm),('reference',rm))}
    result['ifc_declared_geometry']={k:{'all_elements_or_spaces_with_body':sum(body(e) for e in xs),'with_body_by_exact_class':by_class(e for e in xs if body(e))} for k,xs in (('candidate',cp),('reference',rp))}
    di=read(d/'diagnostics.json');t=read(d/'takeoff.json');col=read(d/'colors.json')
    exp=di['exported']; dec=di['decoded']
    result['diagnostics']={'input':{k:di['input'].get(k) for k in ('revit_version','build','release_support','stream_count')},
        'source_coverage_exporter_observation_only':di.get('source_coverage',{}),'confidence':di.get('confidence',{}),
        'decoded':{k:dec.get(k) for k in ('production_walker_elements','diagnostic_proxy_candidates','production_class_counts','parameter_value_count','mean_element_confidence','elements_below_min_confidence')},
        'exported':{k:exp.get(k) for k in ('total_entities','building_elements','building_elements_with_geometry','building_elements_carried_by_parts','by_ifc_type','body_sources','bounding_box_bodies','bounding_box_spaces','saved_mesh_refusals','port_joins_left_out','storey_count')},
        'skipped':[{'reason':v.get('reason'),'count':v.get('count'),'classes':v.get('classes')} for v in di.get('skipped',[])],
        'unsupported_feature_count':len(di.get('unsupported_features',[])),
        'warning_count':len(di.get('warnings',[])),
        'formats_latest_integrity':di.get('formats_latest_integrity',{}),
        'export_decision_dropped':di.get('export_decisions',{}).get('dropped'),
        'export_decision_reasons':di.get('export_decisions',{}).get('reasons',{})}
    result['candidate_box_refusal_diagnostics']=refusal_class_counts(di)
    result['candidate_color_observations']=col.get('coverage',{})
    result['candidate_port_graph_self_consistency_not_accuracy']=port_graph(cm)
    cov=t.get('coverage_by_class',{}); sidecheck=C(); boxclasses=C(); seen=set(); units=project_units(cm)
    for row in t.get('elements',[]):
        g=row.get('ifc_global_id'); klass=row.get('ifc_class'); sidecheck['rows']+=1
        if g in seen: sidecheck['duplicate_takeoff_guids']+=1
        seen.add(g)
        if row.get('bounding_box_approximation'):boxclasses[klass]+=1
        if g not in c or cl(c[g])!=klass:
            sidecheck['unmatched_or_class_mismatch_rows']+=1; continue
        vals,un,res=dimensional_qtos(c[g],units)
        qset=PROFILES.get(klass,('',()))[0]
        for name,qty in row.get('quantities',{}).items():
            k=(qset,name); sidecheck['reported_values']+=1
            if k in vals and qty.get('unit')==un.get(k) and math.isclose(qty.get('value',float('nan')),vals[k],rel_tol=1e-10,abs_tol=5.1e-7):
                sidecheck['reported_values_match_ifc_with_serialization_tolerance']+=1
            else: sidecheck['reported_value_mismatch_or_unresolved']+=1
    recovered=C((q.get('ifc_class'),q.get('qto_set'),q.get('field')) for q in t.get('recovered_quantities',[]))
    result['candidate_quantity_observations_not_accuracy']={'coverage_by_class':cov,
        'expected_profile_fields':sum(v['expected_fields'] for v in cov.values()),
        'reported_profile_fields':sum(v['reported_fields'] for v in cov.values()),
        'missing_profile_fields':sum(v['missing_fields'] for v in cov.values()),
        'missing_with_review_alternative':sum(v['missing_fields_with_review_alternative'] for v in cov.values()),
        'recovered_count':len(t.get('recovered_quantities',[])),
        'recovered_fields':{'|'.join(k):n for k,n in recovered.items()},
        'supplemental_review_only_count':len(t.get('supplemental_review_quantities',[])),
        'sidecar_consistency':dict(sidecheck),'takeoff_box_by_class':dict(boxclasses),
        'accuracy_claim':False,'reference_quantity_comparison':'not performed (no explicit IFC Qto reference)'}
    result['limits']=['Exact unique GlobalId plus exact class only; no tag/property/name/point proximity identity fallback.',
        'Unmatched GUIDs and class counts are observations, not omissions from same-save reference; different vendor exporter and exact revision not established.',
        'No quantities or symbol connectivity accuracy claimed from this reference.',
        'Bounded deterministic world-space AABB checks without registration, not topology/surface/volume/solid accuracy.']
    result['geometry']={'status':'pending','planned_pairs':min(a.max_geometry_pairs,len(matched))}
    write(a.output,result)
    settings=ifc.geom.settings(); settings.set(settings.USE_WORLD_COORDS,True);settings.set(settings.CONVERT_BACK_UNITS,False)
    sampled=select(matched,c,a.max_geometry_pairs)
    geo=collections.defaultdict(C); maxerr=collections.defaultdict(float)
    start=time.monotonic()
    for g in sampled:
        if time.monotonic()-start>a.geometry_wall_seconds: break
        klass=cl(c[g]);cnt=geo[klass];cnt['selected_attempted']+=1
        cb,ct,cs=shape(settings,c[g]);rb,rt,rs=shape(settings,r[g])
        cnt['candidate_'+cs]+=1;cnt['reference_'+rs]+=1
        if cb is None or rb is None:continue
        cnt['both_finite_meshes']+=1
        err=float(np.abs(cb-rb).max());span=float(np.abs((cb[1]-cb[0])-(rb[1]-rb[0])).max())
        cnt['world_aabb_within_1mm']+=err<=.001;cnt['world_aabb_within_10mm']+=err<=.01
        cnt['aabb_span_within_1mm']+=span<=.001;cnt['aabb_span_within_10mm']+=span<=.01
        maxerr[(klass,'world_aabb_max_delta_m')]=max(maxerr[(klass,'world_aabb_max_delta_m')],err)
        maxerr[(klass,'aabb_span_max_delta_m')]=max(maxerr[(klass,'aabb_span_max_delta_m')],span)
    total=C()
    for v in geo.values():total.update(v)
    result['geometry']={'status':'no_independently_matched_guid_class_pairs' if not matched else 'bounded_complete' if total['selected_attempted']==len(sampled) else 'bounded_time_partial',
        'matching_population':len(matched),'planned_sample_count':len(sampled),'attempted_sample_count':total['selected_attempted'],
        'selection':'deterministic per-class round robin sorted SHA256 of unique GlobalId, at most specified cap; not random representative estimation',
        'limits_pair_count':a.max_geometry_pairs,'limits_wall_seconds_checked_between_pairs':a.geometry_wall_seconds,
        'aggregate':dict(total),'by_class':{k:{**dict(v),**{metric:val for (cl_,metric),val in maxerr.items() if cl_==k}} for k,v in geo.items()},
        'max_world_aabb_delta_m':max((v for (k,metric),v in maxerr.items() if metric=='world_aabb_max_delta_m'),default=None),
        'max_aabb_span_delta_m':max((v for (k,metric),v in maxerr.items() if metric=='aabb_span_max_delta_m'),default=None),
        'elapsed_seconds_shared':time.monotonic()-start}
    # If the two GUID namespaces are disjoint, still smoke the candidate kernel on
    # a separate deterministically bounded sample, explicitly not an IFC comparison.
    if not matched:
        sample=select(set(c),c,a.max_geometry_pairs);rows=collections.defaultdict(C)
        start=time.monotonic()
        for g in sample:
            if time.monotonic()-start>a.geometry_wall_seconds:break
            e=c[g]; klass=cl(e);cnt=rows[klass];cnt['selected_attempted']+=1
            cnt['declared_body']+=body(e);cnt['explicit_box_source']+=body_source(e) in BOX_SOURCES
            b,n,status=shape(settings,e);cnt[status]+=1;cnt['kernel_triangles_total']+=n
        total=C()
        for v in rows.values():total.update(v)
        result['candidate_only_kernel_smoke']={
            'status':'bounded_complete' if total['selected_attempted']==len(sample) else 'bounded_time_partial',
            'attempted':total['selected_attempted'],'planned':len(sample),
            'candidate_population':len(c),'sample_selection':'same deterministic per-class round robin over candidate GUIDs',
            'matched_reference':False,'geometry_accuracy_claim':False,
            'aggregate':dict(total),'by_class':{k:dict(v) for k,v in rows.items()},
            'elapsed_seconds_shared':time.monotonic()-start}
    result['status']='conversion_complete_bounded_observation';write(a.output,result)
if __name__=='__main__':main()
