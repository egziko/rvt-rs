"""Actual IFC output A/B gate for the M24 opt-in MEP native property patch."""
import argparse,collections,hashlib,json,pathlib
import ifcopenshell
from ifcopenshell.util.unit import calculate_unit_scale
from audit_m24_native_properties import instance_properties,digest

def freeze(v, root=False, memo=None, stack=None):
    if memo is None: memo={}
    if stack is None: stack=set()
    if isinstance(v,ifcopenshell.entity_instance):
        if not v.id():return (v.is_a(),freeze(v.wrappedValue,memo=memo,stack=stack))
        if not root and v.is_a("IfcRoot"):return (v.is_a(),v.GlobalId)
        key=(v.id(),root)
        if key in memo:return memo[key]
        if key in stack:raise ValueError("cyclic forward graph")
        stack.add(key)
        value=(v.is_a(),tuple(freeze(x,memo=memo,stack=stack) for x in v))
        stack.remove(key);memo[key]=value
        return value
    if isinstance(v,(tuple,list)):return tuple(freeze(x,memo=memo,stack=stack) for x in v)
    return v

def tray_ports(m):
    owners={}
    for rel in m.by_type("IfcRelNests"):
        o=rel.RelatingObject
        if not o.is_a("IfcCableCarrierSegment"):continue
        children=tuple(rel.RelatedObjects)
        assert len(children)==2 and all(x.is_a("IfcDistributionPort") for x in children)
        for child in children:
            assert child.GlobalId not in owners
            owners[child.GlobalId]=o.GlobalId
    assert len(owners)==42 and len(set(owners.values()))==21
    return owners

def normalize_ports(old,new):
    po=tray_ports(old);pn=tray_ports(new)
    assert po==pn
    changed={g for g in po if freeze(old.by_guid(g).ObjectPlacement)!=freeze(new.by_guid(g).ObjectPlacement)}
    assert changed==set(po),"all and only the expected native tray port placements must change"
    return changed

def top_root_signature(m,ignore_port_placement=frozenset()):
    roots=[e for e in m.by_type("IfcRoot") if not e.is_a("IfcPropertySet") and not e.is_a("IfcRelDefinesByProperties")]
    d={}
    for r in roots:
        if r.GlobalId in d:raise ValueError("duplicate root GlobalId")
        if r.GlobalId in ignore_port_placement:
            assert r.is_a("IfcDistributionPort")
            sig=tuple(freeze(x) for i,x in enumerate(r) if r.attribute_name(i)!="ObjectPlacement")
            d[r.GlobalId]=(r.is_a(),sig)
        elif r.is_a("IfcTypeObject"):
            # Type property sets are validated by separate exact graph below.
            sig=tuple(freeze(x) for i,x in enumerate(r) if r.attribute_name(i)!="HasPropertySets")
            d[r.GlobalId]=(r.is_a(),sig)
        else:d[r.GlobalId]=freeze(r,True)
    return d

def per_owner_property_values(model):
    d={}
    for e in model.by_type("IfcObject"):
        for key,p in instance_properties(e).items():d[(e.GlobalId,)+key]=freeze(p)
        for r in e.IsDefinedBy:
            if r.is_a("IfcRelDefinesByProperties") and r.RelatingPropertyDefinition.is_a("IfcElementQuantity"):
                q=r.RelatingPropertyDefinition
                key=(e.GlobalId,q.Name,"<Qto>")
                if key in d:raise ValueError("ambiguous Qto")
                d[key]=freeze(q,True)
    for e in model.by_type("IfcTypeObject"):
        for p in e.HasPropertySets or ():
            if not p.is_a("IfcPropertySet"):continue
            for prop in p.HasProperties:
                key=(e.GlobalId,p.Name,prop.Name)
                if key in d:raise ValueError("ambiguous type property")
                d[key]=freeze(prop)
    return d

def existing_property_roots(m):
    return {e.GlobalId:freeze(e,True) for cls in ("IfcPropertySet","IfcRelDefinesByProperties") for e in m.by_type(cls)}

def compare_off(old_dir,new_dir):
    a,b=[ifcopenshell.open(str(d/"model.ifc")) for d in (old_dir,new_dir)]
    ports=normalize_ports(a,b)
    assert top_root_signature(a,ports)==top_root_signature(b,ports)
    assert per_owner_property_values(a)==per_owner_property_values(b)
    assert existing_property_roots(a)==existing_property_roots(b)
    assert len(a.by_type("IfcElementQuantity"))==len(b.by_type("IfcElementQuantity"))==44
    sc={f:digest(old_dir/f)==digest(new_dir/f) for f in ("takeoff.json","colors.json","diagnostics.json")}
    assert sc["takeoff.json"] and sc["colors.json"]
    return {"normalized_tray_port_placements":len(ports),"no_additional_occurrence_properties":True,"prior_non_port_root_graph_exact":True,"sidecars_exact":sc,"old_ifc_sha256":digest(old_dir/"model.ifc"),"new_ifc_sha256":digest(new_dir/"model.ifc")}

def main():
    p=argparse.ArgumentParser()
    for x in ["baseline_dir","candidate_dir","reference_ifc","native_guid","exact_expected","output"]:p.add_argument(x,type=pathlib.Path)
    p.add_argument("--old-off",type=pathlib.Path);p.add_argument("--new-off",type=pathlib.Path)
    a=p.parse_args()
    old,new,ref=[ifcopenshell.open(str(x)) for x in [a.baseline_dir/"model.ifc",a.candidate_dir/"model.ifc",a.reference_ifc]]
    assert calculate_unit_scale(old,"LENGTHUNIT")==calculate_unit_scale(new,"LENGTHUNIT")==1.0
    assert calculate_unit_scale(ref,"LENGTHUNIT")==.001
    normalized=normalize_ports(old,new)
    assert top_root_signature(old,normalized)==top_root_signature(new,normalized),"unrelated IFC root graph changed"
    old_property_roots=existing_property_roots(old);new_property_roots=existing_property_roots(new)
    assert set(old_property_roots)<=set(new_property_roots) and all(new_property_roots[k]==v for k,v in old_property_roots.items()),"prior property root or association GUID/content changed"
    before=per_owner_property_values(old);after=per_owner_property_values(new)
    assert set(before)<=set(after) and all(after[k]==v for k,v in before.items()),"prior properties/quantities changed"
    expected=json.loads(a.exact_expected.read_text())
    native_rows=[json.loads(l) for l in a.native_guid.open()]
    ng={str(x["id"]):x["default"] for x in native_rows if x.get("kind")=="owner" and str(x["id"]) in expected and x.get("status")=="complete_bounded_graph"}
    assert set(ng)==set(expected)
    additions=set();max_error=0.0;counts=collections.Counter()
    for tag,groups in expected.items():
        guid=ng[tag];p=instance_properties(new.by_guid(guid));rp=instance_properties(ref.by_guid(guid))
        for s,props in groups.items():
            for prop in props:
                name=prop["name"];key=s,name
                n=p[key];r=rp[key];assert n.Unit is None and r.Unit is None
                kind=prop["value"]["kind"]
                if kind=="Text":
                    assert n.NominalValue.is_a()==r.NominalValue.is_a()=="IfcText"
                    assert n.NominalValue.wrappedValue==r.NominalValue.wrappedValue==prop["value"]["value"]
                elif kind=="LengthFeet":
                    assert n.NominalValue.is_a()==r.NominalValue.is_a()=="IfcLengthMeasure"
                    delta=abs(n.NominalValue.wrappedValue-r.NominalValue.wrappedValue*.001)
                    assert delta<=5e-7
                    max_error=max(max_error,delta)
                else:raise ValueError("unexpected property")
                additions.add((guid,s,name));counts[kind]+=1
    assert len(additions)==358 and set(after)-set(before)==additions,"unexpected extra IFC property changes"
    assert len(old.by_type("IfcElementQuantity"))==len(new.by_type("IfcElementQuantity"))==44
    sidecars={f:digest(a.candidate_dir/f)==digest(a.baseline_dir/f) for f in ("takeoff.json","colors.json","diagnostics.json")}
    assert sidecars["takeoff.json"] and sidecars["colors.json"],"takeoff/colors differ"
    old_diag=json.loads((a.baseline_dir/"diagnostics.json").read_text())
    new_diag=json.loads((a.candidate_dir/"diagnostics.json").read_text())
    prior_entities=old_diag["exported"]["total_entities"];new_entities=new_diag["exported"]["total_entities"]
    assert new_entities-prior_entities==130
    old_diag["exported"]["total_entities"]=new_entities
    assert old_diag==new_diag,"unexpected diagnostic drift"
    result={"actual_writer_passed":True,"diagnostics_exact_only_delta":{"exported.total_entities":[prior_entities,new_entities]},"prior_non_property_root_graph_exact_except_tray_ports":True,"normalized_tray_port_placements":len(normalized),"prior_property_root_and_association_guids_exact":True,"prior_property_and_typed_qto_values_exact":True,
            "new_property_counts":counts,"new_property_count":len(additions),"max_length_vs_reference_error_m":max_error,
            "sidecar_exact":sidecars,"baseline_ifc_sha256":digest(a.baseline_dir/"model.ifc"),"candidate_ifc_sha256":digest(a.candidate_dir/"model.ifc"),
            "reference_ifc_sha256":digest(a.reference_ifc),"unchanged_qto_sets":44,
            "new_owner_property_sets":len({(g,s) for g,s,n in additions}),
            "new_property_set_root_count":len(new.by_type("IfcPropertySet"))-len(old.by_type("IfcPropertySet")),
            "new_property_relation_root_count":len(new.by_type("IfcRelDefinesByProperties"))-len(old.by_type("IfcRelDefinesByProperties"))} 
    assert (a.old_off is None)==(a.new_off is None)
    if a.old_off is not None:
        result["property_disabled_control"]=compare_off(a.old_off,a.new_off)
        assert result["property_disabled_control"]["sidecars_exact"]["diagnostics.json"]
        result["actual_disabled_runs"]={k:json.loads((d/"run.json").read_text()) for k,d in (("M23",a.old_off),("M24",a.new_off))}
    result["actual_enabled_candidate_run"]=json.loads((a.candidate_dir/"run.json").read_text())
    with a.output.open("x") as f:json.dump(result,f,indent=2,sort_keys=True)
if __name__=="__main__":main()
