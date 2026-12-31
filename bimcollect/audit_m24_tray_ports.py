#!/usr/bin/env python3
"""Exact source/IFC proof for the public 2027 tray-port holdout.
Optional candidate must be the isolated port patch under the baseline flags.
No raw records, coordinates, element or IFC GUID lists in the aggregate.
"""
import argparse, collections, hashlib, json, math
from pathlib import Path
import ifcopenshell as I
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.unit import calculate_unit_scale
import numpy as np

RVT_SHA = "5aaa07ae145a2edb6be275b10e1512f04088e144828925b34c21902d74d0d25c"
REF_SHA = "6da32b21e7d70c7d0cb742aba2cb2e45c9b487502b0b57ceccfb1cecc70c7b36"
BASE_BINARY_SHA = "5ffd2176e1497ab125cb0e44edf52235ef3ca65fa1267b4dce086a2b329441d8"
CANDIDATE_BINARY_SHA = "599f6d2e634657267bea53e19da61239e936bb9ad5f80428feba343efaec3b12"
BASE = {
    "model.ifc": "8d1baccfe075e5f945076e73c79d3ef3f8d6d42d1814abc84bd25d98d2b60895",
    "diagnostics.json": "517c0a42690caa2cd54c12dcc0ce5b8bad2d1adc2e2a74bea4f0b4bbd9168582",
    "takeoff.json": "dae3f2561cc458526a9776e836cda71e7d1daf6a79194b3cdd4695efd6e5e64d",
    "colors.json": "ec1f2be99b7c3ae462af9055bafc82a0ff9f21f9dd0ee4be78ba191e39851b60",
}

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def rows(p):
    return [json.loads(line) for line in Path(p).read_text().splitlines()]

def native_points(record):
    g = record["graph"]; objects = g["objects"]; root = objects[0]; f = root["fields"]
    owner = record["identity"]["element_id"]
    assert record["channel"] == 102 and record["status"] == "complete_bounded_graph"
    assert root["class_name"] == record["class_name"] == "CableTray"
    assert f["m_id"]["m_id"]["m_id64"] == owner and not f["m_moribund"]
    assert f["m_eHorOffset"] == f["m_eVertOffset"] == 0
    assert g["consumed_bytes"] == record["source"]["body_bytes"]
    def linked(src, p, cls=None):
        hits = [e for e in g["edges"] if e["source_object_index"] == src and e["pointer_offset"] == p["offset"]]
        assert len(hits) == 1 and hits[0]["pointer_token"] == p["pointer_token"]
        e = hits[0]; i = e["target_object_index"]; o = objects[i]
        assert o["class_tag"] == e["target_class_tag"] and (cls is None or o["class_name"] == cls)
        if p["class_tag"] is not None: assert o["class_tag"] == p["class_tag"]
        return i,o
    di,driver = linked(0,f["m_pCurveDriver"],"RbsCurveDriver")
    assert not driver["fields"]["m_flip"]
    _,line = linked(di,driver["fields"]["m_pCrv"],"GLine")
    lf = line["fields"]; direction = np.array(lf["m_dirVec"],dtype=float)
    assert abs(np.linalg.norm(direction)-1) <= 1e-6
    t = lf["m_endParams"]; assert len(t)==2 and t[0]<t[1]
    ends = np.array(lf["m_origin"],dtype=float)+np.outer(t,direction)
    assert np.isfinite(ends).all() and np.linalg.norm(ends[0]-ends[1])>1e-8
    mi,manager = linked(0,f["m_pConnectorManager"],"RbsCurveConnectorManager")
    ptrs = manager["fields"]["m_connPtrArray"]; assert len(ptrs)==2
    slots = {}; end_seen = set()
    for ptr in ptrs:
        ci,c = linked(mi,ptr,"Connector"); cf = c["fields"]
        pos = [o for p in cf["m_modifiers"] for _,o in [linked(ci,p)] if o["class_name"]=="SegmentConnectorPosition"]
        assert len(pos)==1 and ptr["pointer_token"]==c["token"]==pos[0]["fields"]["m_pConnector"]["pointer_token"]
        j=cf["m_nIndex"]; t=pos[0]["fields"]["m_paramOnCurve"]
        assert j in (0,1) and j not in slots and t in (0,1) and t not in end_seen
        refs=cf["m_arrRefs"]
        assert len(refs)==1 and refs[0]["m_connType"]==1
        assert refs[0]["m_id"]["m_id"]["m_id64"]==owner and refs[0]["m_nIndex"]==1-j
        slots[j]=ends[int(t)]; end_seen.add(t)
    assert set(slots)=={0,1}
    return np.stack([slots[0],slots[1]])

def products(m):
    out = {}
    for e in m.by_type("IfcCableCarrierSegment"):
        assert e.Tag and e.Tag.isdigit() and int(e.Tag) not in out
        out[int(e.Tag)]=e
    return out

def nested_ports(m):
    result={}
    for e in m.by_type("IfcElement"):
        for rel in e.IsNestedBy:
            for p in rel.RelatedObjects:
                if p.is_a("IfcDistributionPort"):
                    k=(e.GlobalId,p.Name)
                    assert k not in result
                    result[k]=(e,p)
    return result

def position(p, scale):
    assert p.ObjectPlacement is not None
    m=get_local_placement(p.ObjectPlacement)
    return m[:3,3]*scale*1000,m[:3,2]

def root_snapshot(m, excluded_guids):
    # Numeric STEP labels can shift. Referenced roots are represented by stable
    # GUID, independently checking their own complete forward attributes.
    def value(v, top=False):
        if isinstance(v,I.entity_instance):
            if not top and v.is_a("IfcRoot"):
                return ("ROOT",v.is_a(),v.GlobalId)
            attrs=[]
            for j,a in enumerate(v):
                n=v.attribute_name(j)
                if top and v.GlobalId in excluded_guids and n=="ObjectPlacement":
                    a=None
                attrs.append((n,value(a)))
            return (v.is_a(),tuple(attrs))
        if isinstance(v,(list,tuple)): return tuple(value(a) for a in v)
        return v
    roots=m.by_type("IfcRoot")
    assert len({e.GlobalId for e in roots})==len(roots)
    return {e.GlobalId:value(e,True) for e in roots}


def evaluate_pair(ref, baseline_dir, candidate_dir, expected_keys, allow_native_psets, properties_enabled, candidate_binary_sha):
    base=I.open(str(baseline_dir/"model.ifc")); cand=I.open(str(candidate_dir/"model.ifc"))
    ru=calculate_unit_scale(ref); bu=calculate_unit_scale(base); cu=calculate_unit_scale(cand)
    assert ru==0.001 and bu==cu==1.0
    rp=nested_ports(ref); bp=nested_ports(base); cp=nested_ports(cand)
    assert set(rp)==set(bp)==set(cp) and len(cp)==130
    assert len(base.by_type("IfcRelNests"))==len(cand.by_type("IfcRelNests"))==65
    assert len(base.by_type("IfcRelConnectsPorts"))==len(cand.by_type("IfcRelConnectsPorts"))==0
    changed=set(); posmax=axmax=0.0; port_guids=set(); placement_ids=set()
    for k,(owner,p) in cp.items():
        bo,b=bp[k]
        assert owner.GlobalId==bo.GlobalId and p.GlobalId==b.GlobalId
        if k in expected_keys:
            assert b.ObjectPlacement is None
            op=p.ObjectPlacement
            assert op is not None and op.PlacementRelTo==owner.ObjectPlacement
            axis=op.RelativePlacement
            plist=(op,axis,axis.Location,axis.Axis,axis.RefDirection)
            assert all(v is not None for v in plist)
            assert len({v.id() for v in plist})==5
            assert not (placement_ids & {v.id() for v in plist})
            placement_ids.update(v.id() for v in plist)
            pp,pa=position(p,cu); rp_,ra=position(rp[k][1],ru)
            posmax=max(posmax,float(np.linalg.norm(pp-rp_)))
            axmax=max(axmax,float(np.linalg.norm(pa-ra)))
            changed.add(k);port_guids.add(p.GlobalId)
        else:
            assert b.ObjectPlacement is not None and p.ObjectPlacement is not None
            for v,z in zip(position(p,cu),position(b,bu)): assert np.array_equal(v,z)
    assert changed==expected_keys and len(placement_ids)==210 and posmax<=0.002 and axmax<=2e-6
    old_snapshot=root_snapshot(base,port_guids); new_snapshot=root_snapshot(cand,port_guids)
    # Scope-isolate product, geometry, port, quantity and nesting checks
    # including every physical product's complete direct forward graph.
    def keys(m):
        return {e.GlobalId for e in m.by_type("IfcProduct")} | {
            e.GlobalId for e in m.by_type("IfcElementQuantity")} | {
            e.GlobalId for e in m.by_type("IfcRelDefinesByProperties")
            if hasattr(e.RelatingPropertyDefinition,"is_a") and
            e.RelatingPropertyDefinition.is_a("IfcElementQuantity")} | {
            e.GlobalId for e in m.by_type("IfcRelNests")} | {
            e.GlobalId for e in m.by_type("IfcRelDefinesByType")} | {
            e.GlobalId for e in m.by_type("IfcRelConnectsPorts")}
    old_keys=keys(base); new_keys=keys(cand); assert old_keys==new_keys
    assert {g:old_snapshot[g] for g in old_keys}=={g:new_snapshot[g] for g in new_keys}
    old_ct=collections.Counter(e.is_a() for e in base); new_ct=collections.Counter(e.is_a() for e in cand)
    delta={k:new_ct[k]-old_ct[k] for k in old_ct.keys()|new_ct.keys() if new_ct[k]!=old_ct[k]}
    expected_delta={"IfcCartesianPoint":42,"IfcDirection":84,"IfcAxis2Placement3D":42,"IfcLocalPlacement":42}
    for k,v in expected_delta.items(): assert delta[k]==v,(k,delta)
    baseline_sha={n:sha(baseline_dir/n) for n in BASE}
    candidate_sha={n:sha(candidate_dir/n) for n in BASE}
    # Hash-bind the independently executed CLI runner's provenance to the
    # actual outputs read by this auditor. The original M23 ON baseline is
    # pinned above (corpus run metadata lives in its parent directory).
    cm=json.loads((candidate_dir/"run.json").read_text())
    assert cm["binary_sha256"]==candidate_binary_sha and cm["source_sha256"]==RVT_SHA
    assert cm["exit_code"]==0 and cm["properties_enabled"]==properties_enabled
    assert cm["artifacts"]==candidate_sha
    bm=baseline_dir/"run.json"
    if bm.exists():
        b=json.loads(bm.read_text())
        assert b["binary_sha256"]==BASE_BINARY_SHA and b["source_sha256"]==RVT_SHA
        assert b["exit_code"]==0 and b["properties_enabled"]==properties_enabled
        assert b["artifacts"]==baseline_sha
    else:
        assert properties_enabled and baseline_sha==BASE
    exact_sidecars={n:baseline_sha[n]==candidate_sha[n] for n in ("diagnostics.json","takeoff.json","colors.json")}
    assert exact_sidecars["colors.json"]
    if not allow_native_psets:
        assert old_snapshot==new_snapshot
        assert delta==expected_delta,delta
        assert all(exact_sidecars.values()),exact_sidecars
    return {"actual_ports_repaired":42,"actual_nontray_ports_exact":88,
        "actual_reference_max_position_error_mm":posmax,"actual_reference_max_z_axis_delta":axmax,
        "stable_port_guids":130,"stable_nested_relations":65,"interelement_port_connections":0,
        "unique_added_port_placement_entities":210,
        "all_products_forward_graph_exact_except_target_port_placement":True,
        "all_typed_quantities_and_quantity_associations_exact":True,
        "all_type_assignments_and_nested_port_relations_exact":True,
        "scoped_root_graph_exact_count":len(old_keys),
        "normalized_all_other_root_graph_exact":old_snapshot==new_snapshot,
        "entity_count_delta":delta,"sidecar_byte_exact":exact_sidecars,
        "baseline_artifacts":baseline_sha,"candidate_artifacts":candidate_sha,
        "baseline_binary_sha256":BASE_BINARY_SHA,"candidate_binary_sha256":candidate_binary_sha,
        "other_intentional_native_property_set_delta_verified_separately":allow_native_psets}

def main():
    ap=argparse.ArgumentParser()
    for n in ("rvt","reference","baseline","source_witness","projected_witness","out"):
        ap.add_argument(n,type=Path)
    ap.add_argument("--candidate",type=Path)
    ap.add_argument("--baseline-off",type=Path)
    ap.add_argument("--candidate-off",type=Path)
    ap.add_argument("--combined-native-psets",action="store_true")
    ap.add_argument("--candidate-binary-sha256",default=CANDIDATE_BINARY_SHA)
    a=ap.parse_args()
    assert sha(a.rvt)==RVT_SHA and sha(a.reference)==REF_SHA
    assert {k:sha(a.baseline/k) for k in BASE}==BASE
    raw=rows(a.source_witness); s=raw.pop()["summary"]
    assert len(raw)==21 and s["complete_graph_records"]==21 and not s["unread_partitions"]
    assert not s["routed_to_unread_partitions"] and s["current_records_outside_route"]==0
    projected=rows(a.projected_witness); assert projected.pop()["summary"]=={"trays":21,"valid":21}
    native={r["identity"]["element_id"]:(native_points(r),r["derived_default_ifc_guid"]) for r in raw}
    proj={r["id"]:np.array(r["ends"]) for r in projected}
    assert len(native)==len(proj)==21 and set(native)==set(proj)
    assert all(np.array_equal(native[i][0],proj[i]) for i in native)
    ref=I.open(str(a.reference)); base=I.open(str(a.baseline/"model.ifc"))
    ru=calculate_unit_scale(ref); bu=calculate_unit_scale(base)
    assert ru==0.001 and bu==1.0
    rprod=products(ref); bprod=products(base)
    assert set(rprod)==set(bprod)==set(native)
    rp=nested_ports(ref); bp=nested_ports(base); assert len(rp)==len(bp)==130
    assert set(rp)==set(bp) and len(ref.by_type("IfcRelConnectsPorts"))==len(base.by_type("IfcRelConnectsPorts"))==0
    expected_keys=set(); src_point=src_axis=0.0
    for i,(ends,guid) in native.items():
        assert rprod[i].GlobalId==bprod[i].GlobalId==guid
        for j in (0,1):
            k=(guid,f"Port_{i}_{j}"); expected_keys.add(k)
            _,port=rp[k]; point,axis=position(port,ru)
            assert bp[k][1].ObjectPlacement is None
            outward=ends[j]-ends[1-j]; outward/=np.linalg.norm(outward)
            src_point=max(src_point,float(np.linalg.norm(ends[j]*304.8-point)))
            src_axis=max(src_axis,float(np.linalg.norm(outward-axis)))
    assert len(expected_keys)==42 and src_point<1e-6 and src_axis<1e-9
    result={"scope":"Revit 2027 pinned public same-save MEP; connector point + outward Z only",
        "source_sha256":RVT_SHA,"reference_sha256":REF_SHA,"baseline_artifacts":BASE,
        "native_current_tray_owners":21,"unique_indexed_end_connectors":42,
        "original_missing_object_placements":42,"native_full_vs_projected_exact":True,
        "source_reference_max_position_error_mm":src_point,"source_reference_max_z_axis_delta":src_axis,
        "tray_source_connector_refs_only_partner_end_of_same_owner":True,
        "quantity_or_body_change_authorized":False,"candidate_actual_writer_checked":False}
    if a.candidate:
        if a.combined_native_psets:
            assert a.baseline_off and a.candidate_off
        result["actual_writer_on"] = evaluate_pair(ref,a.baseline,a.candidate,expected_keys,a.combined_native_psets,True,a.candidate_binary_sha256)
        result["candidate_actual_writer_checked"]=True
    if a.baseline_off or a.candidate_off:
        assert a.baseline_off and a.candidate_off
        result["actual_writer_off"] = evaluate_pair(ref,a.baseline_off,a.candidate_off,expected_keys,False,False,a.candidate_binary_sha256)
    a.out.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__":
    main()
