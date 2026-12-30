#!/usr/bin/env python3
"""Check a native MEP report without an IFC reference or coordinate inference.

This validates identity, source provenance, and exactly reproducible graph
classification from the emitted raw native observations. The Rust report's
--crosscheck re-reads the RVT using existing independent native readers.
"""
import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path

SYSTEMS = {'RbsHvacSystem','RbsPipingSystem','RbsElectricalSystem'}
TYPES = {'RbsHvacSystemType','RbsPipingSystemType'}
MANAGERS = {'FamilyInstanceConnectorManager','RbsCurveConnectorManager','RbsSystemConnectorManager'}


def require(test, why):
    if not test:
        raise ValueError(why)


def identifier(value):
    if not isinstance(value, str) or not value.isdecimal() or str(int(value)) != value or int(value) <= 0:
        return None
    return int(value)


def endpoint(value):
    owner = identifier(value.get('element_id'))
    index = value.get('connector_index')
    require(owner is not None and type(index) is int and 0 <= index < 2**32, 'invalid exact endpoint')
    return owner,index


def raw_target(ref):
    owner=identifier(ref.get('target_element_id_raw'))
    index=ref.get('target_connector_index')
    if owner is None or type(index) is not int or not 0<=index<2**32:
        return None
    return owner,index


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def audit(source, data):
    require(data['schema_version']==1 and data['source_sha256']==digest(source),'source pin mismatch')
    require(data['saved_release']==data['layout_release'] and 2023<=data['saved_release']<=2027,'unapproved source layout')
    sem=data['semantics']
    require(sem['source_only'] and not sem['geometry_proximity_used'] and not sem['network_complete_claim'],'inaccurate scope claim')
    owners={}
    ports={}
    for owner in data['owners']:
        s=owner['source'];oid=identifier(s['element_id'])
        require(oid is not None and oid not in owners and s['channel']==102 and s['native_record_status']=='complete_bounded_graph','ambiguous/inexact current owner')
        require(type(s['indexed_routed_partition']) is int and s['indexed_routed_partition']==s['actual_source_partition'],'outside exact indexed owner route')
        require(s['source_class']==owner['native_class'] and s['unique_id'] and len(s['body_sha256'])==64 and all(c in '0123456789abcdef' for c in s['body_sha256']),'missing owning record provenance')
        owners[oid]=owner
        for port in owner['ports']:
            k=endpoint(port['endpoint']); p=port['source']; edge=p['manager_edge']
            require(k[0]==oid and k[1]==p['m_nIndex'] and k not in ports,'duplicate/foreign connector ID')
            require(edge is not None and edge['source_class'] in MANAGERS and edge['pointer_token']==p['object_token'] and edge['source_object_index']!=p['object_index'],'exact manager pointer missing')
            require(type(edge['pointer_offset']) is int and edge['pointer_offset']>=0 and p['object_start']<=p['object_fields_end'],'bad owner pointer offsets')
            refs=port['native_references']
            require([r['ordinal'] for r in refs]==list(range(len(refs))) and all(r['source_field']=='Connector.m_arrRefs' for r in refs),'source reference array identity changed')
            require(port['references_read'] or not refs,'unread ref array contains values')
            calc=port['calculation']
            if calc is not None:
                require(port['calculation_status']=='exact_unique_connector_token' and calc['link_field']=='m_pConnector' and calc['connector_token']==p['object_token'],'calculation token not exact')
            ports[k]=port
    require(len(owners)==data['counts']['accepted_owner_records'] and len(ports)==data['counts']['connectors'],'coverage count mismatch')
    physical={k:p for k,p in ports.items() if owners[k[0]]['native_class'] not in SYSTEMS|TYPES}
    directed=defaultdict(list)
    for a,p in physical.items():
        for r in p['native_references']:
            if r['native_connection_type']!=1:
                continue
            b=raw_target(r)
            if b and b in physical and a[0]!=b[0]:
                directed[a,b].append(r['ordinal'])
    expected_reciprocal={};expected_one_sided={}
    for a,b in sorted({tuple(sorted(x)) for x in directed}):
        ab=directed.get((a,b),[]);ba=directed.get((b,a),[])
        if len(ab)==len(ba)==1:
            expected_reciprocal[a,b]=(ab,ba)
        elif len(ab)<=1 and len(ba)<=1:
            expected_one_sided[a,b]=(ab,ba)
    def claims(field):
        found={}
        for x in data[field]:
            keys=tuple(map(endpoint,x['endpoints']))
            require(len(keys)==2 and keys==tuple(sorted(keys)) and keys not in found and x['native_connection_type']==1,'duplicate/nonphysical connection claim')
            found[keys]=(x['a_to_b_reference_ordinals'],x['b_to_a_reference_ordinals'])
        require(len(found)==data['counts'][field],f'{field} count mismatch')
        return found
    require(claims('reciprocal_connections')==expected_reciprocal,'reciprocal graph differs from raw native witness')
    require(claims('one_sided_connections')==expected_one_sided,'one-sided graph differs from raw native witness')
    expected_members={}
    for k,p in physical.items():
        calc=p['calculation']; refs=p['native_references']
        if calc is None or not p['references_read'] or any(r['native_connection_type'] is None for r in refs):continue
        system=identifier(calc['native_system_id_raw'])
        if system not in owners or owners[system]['native_class'] not in {'RbsHvacSystem','RbsPipingSystem'} or owners[system]['native_system'] is None:continue
        if calc['source_class'].endswith('Hvac') and owners[system]['native_class']!='RbsHvacSystem':continue
        if calc['source_class'].endswith('Piping') and owners[system]['native_class']!='RbsPipingSystem':continue
        type4=[r for r in refs if r['native_connection_type']==4 and owners.get(identifier(r['target_element_id_raw']),{}).get('native_class')!='RbsElectricalSystem']
        if any(identifier(r['target_element_id_raw'])!=system for r in type4):continue
        expected_members[k]=(system,calc,type4)
    members={}
    for x in data['exact_flow_memberships']:
        k=endpoint(x['endpoint']);s=identifier(x['native_system_id'])
        require(k not in members,'duplicate system membership claim')
        members[k]=(s,x['calculation'],x['type4_reference_observations'])
    require(members==expected_members and len(members)==data['counts']['exact_flow_memberships'],'flow membership differs from stored calculation and type4 evidence')
    # Electrical system membership is independently reconstructed from two
    # raw native references with distinct semantics; never a physical join.
    circuit={k:p for k,p in ports.items() if owners[k[0]]['native_class']=='RbsElectricalSystem' and owners[k[0]]['native_system'] is not None}
    outgoing=defaultdict(list);incoming=defaultdict(list)
    for sys,p in circuit.items():
        for r in p['native_references']:
            target=raw_target(r)
            if r['native_connection_type'] in (1,4) and target in physical and sys[0]!=target[0]:outgoing[sys,target].append(r)
    for member,p in physical.items():
        for r in p['native_references']:
            target=raw_target(r)
            if r['native_connection_type']==4 and target in circuit and member[0]!=target[0]:incoming[target,member].append(r)
    exact_circuit={}
    for pair in sorted(outgoing.keys()|incoming.keys()):
        sys,member=pair;a=outgoing[pair];b=incoming[pair]
        if len(a)==len(b)==1 and all(ports[k]['references_read'] and all(r['native_connection_type'] is not None for r in ports[k]['native_references']) for k in pair):exact_circuit[pair]=(a[0],b[0])
    claims={}
    for x in data['exact_circuit_memberships']:
        pair=(endpoint(x['system_connector']),endpoint(x['member_connector']))
        require(pair not in claims and x['membership_semantics']=='exact_reciprocal_native_circuit_membership_not_physical_join','ambiguous circuit membership')
        claims[pair]=(x['system_native_reference'],x['member_native_reference'])
    require(claims==exact_circuit and len(claims)==data['counts']['exact_circuit_memberships'],'circuit membership differs from reciprocal native witnesses')
    # Independently recompute the element adjacency projection; component
    # connectivity is not internal flow/routing through elements.
    adjacent=defaultdict(set)
    for (a,b) in expected_reciprocal:
        adjacent[a[0]].add(b[0]);adjacent[b[0]].add(a[0])
    components=[];seen=set()
    for start in sorted(adjacent):
        if start in seen:continue
        stack=[start];component=set()
        while stack:
            n=stack.pop()
            if n in seen:continue
            seen.add(n);component.add(n);stack.extend(adjacent[n])
        components.append([str(n) for n in sorted(component)])
    require(components==data['element_adjacency_components'],'element adjacency components differ')
    return {'source_digest_verified':True,'exact_owners':len(owners),'exact_connectors':len(ports),
            'reciprocal_connections_verified':len(expected_reciprocal),'one_sided_connections_verified':len(expected_one_sided),
            'flow_memberships_verified':len(expected_members),'exact_circuit_memberships_verified':len(exact_circuit),'adjacency_components_verified':len(components),
            'unresolved_connections':len(data['unresolved_connection_observations']),
            'unresolved_memberships':len(data['unresolved_membership_observations'])}


def negative_controls(source,data):
    """Mutate only in-memory copies of actual local reports, never the RVT."""
    cases=[]
    m=deepcopy(data);m['source_sha256']='0'*64;cases.append(('wrong_source_hash',m))
    if data['owners']:
        m=deepcopy(data);m['owners'][0]['source']['actual_source_partition']+=1;cases.append(('wrong_owner_route',m))
        m=deepcopy(data);m['owners'].append(deepcopy(m['owners'][0]));cases.append(('duplicate_owner',m))
    for i,owner in enumerate(data['owners']):
        if owner['ports']:
            m=deepcopy(data);m['owners'][i]['ports'][0]['source']['manager_edge']['pointer_token']+=1;cases.append(('wrong_connector_manager_token',m))
            m=deepcopy(data);m['owners'][i]['ports'].append(deepcopy(m['owners'][i]['ports'][0]));cases.append(('duplicate_port',m));break
    if data['reciprocal_connections']:
        m=deepcopy(data);m['reciprocal_connections'][0]['a_to_b_reference_ordinals']=[999999];cases.append(('forged_reciprocity',m))
    if data['exact_flow_memberships']:
        m=deepcopy(data);m['exact_flow_memberships'][0]['native_system_id']='99999999';cases.append(('forged_flow_system',m))
    if data['exact_circuit_memberships']:
        m=deepcopy(data);m['exact_circuit_memberships'][0]['member_native_reference']['target_connector_index']+=1;cases.append(('forged_circuit_return',m))
    for name,case in cases:
        try:audit(source,case)
        except ValueError:continue
        raise ValueError(f'negative control unexpectedly passed: {name}')
    return [name for name,_ in cases]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('report',type=Path);p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();data=json.loads(a.report.read_text());result=audit(a.source,data)
    if a.negative_controls:result['negative_controls_refused']=negative_controls(a.source,data)
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':main()
