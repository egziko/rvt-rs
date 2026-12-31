"""Exact-source audit of selected 2027 native instance metadata (not Qto)."""
import argparse,collections,hashlib,json,math,pathlib
import ifcopenshell
from ifcopenshell.util.unit import calculate_unit_scale

def digest(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def instance_properties(e):
    out={}
    for r in e.IsDefinedBy:
        if not r.is_a("IfcRelDefinesByProperties"):continue
        s=r.RelatingPropertyDefinition
        if not s.is_a("IfcPropertySet"):continue
        for p in s.HasProperties:
            if not p.is_a("IfcPropertySingleValue"):continue
            key=(s.Name,p.Name)
            if key in out: raise ValueError("ambiguous property")
            out[key]=p
    return out
def main():
    ap=argparse.ArgumentParser()
    for key in ["source","reference","baseline","probe","native_guid","candidate_properties","output"]:ap.add_argument(key,type=pathlib.Path)
    a=ap.parse_args()
    src=digest(a.source);ref=digest(a.reference)
    assert src=="5aaa07ae145a2edb6be275b10e1512f04088e144828925b34c21902d74d0d25c"
    assert ref=="6da32b21e7d70c7d0cb742aba2cb2e45c9b487502b0b57ceccfb1cecc70c7b36"
    rows=[json.loads(l) for l in a.probe.open()]
    own=[x for x in rows if x["kind"]=="owner"]
    par={x["id"]:x["params"] for x in rows if x["kind"]=="element_params"}
    assert len(own)==len(par)==65 and len({x["id"] for x in own})==65
    assert all(x["status"]=="complete_bounded_graph" and x["channel"]==102 and x["metadata_diagnostic"] is None for x in own)
    summary=next(x["summary"] for x in rows if x["kind"]=="summary")
    assert summary["unsupported_graph_records"]==summary["unsupported_metadata_records"]==summary["current_records_outside_route"]==0
    assert summary["selected_ids_without_records"]==summary["unread_partitions"]==[]
    assert sum(len(p) for p in par.values())==790
    native_rows=[json.loads(l) for l in a.native_guid.open()]
    native={x["id"]:x["default"] for x in native_rows if x.get("kind")=="owner" and x["id"] in par and x["status"]=="complete_bounded_graph"}
    assert set(native)==set(par)
    model=ifcopenshell.open(str(a.reference))
    baseline=ifcopenshell.open(str(a.baseline))
    scale=calculate_unit_scale(model,"LENGTHUNIT")
    assert scale==0.001 and calculate_unit_scale(baseline,"LENGTHUNIT")==1.0
    assert not model.by_type("IfcElementQuantity")
    props=json.loads(a.candidate_properties.read_text())
    assert set(map(int,props))==set(native)
    names=collections.Counter();class_counts=collections.Counter();max_error=0.0
    max_serialized_error=0.0;dim_census=collections.defaultdict(collections.Counter)
    for id_,groups in props.items():
        guid=native[int(id_)];e=model.by_guid(guid);base=baseline.by_guid(guid)
        assert e.Tag==base.Tag==id_ and e.is_a()==base.is_a()
        assert e.is_a() in ("IfcPipeSegment","IfcDuctSegment","IfcCableCarrierSegment")
        refps=instance_properties(e);baseps=instance_properties(base)
        class_counts[e.is_a()]+=1
        for s,ps in groups.items():
            for p in ps:
                name=p["name"];kind=p["value"]["kind"];v=p["value"]["value"];key=(s,name)
                assert key not in baseps,"new property already emitted"
                rp=refps[key];assert rp.Unit is None
                rv=rp.NominalValue.wrappedValue
                if kind=="Text":
                    assert rp.NominalValue.is_a()=="IfcText" and rv==v
                else:
                    assert kind=="LengthFeet" and rp.NominalValue.is_a()=="IfcLengthMeasure"
                    expected_m=rv*scale;observed_m=v*0.3048
                    error=abs(expected_m-observed_m)
                    assert error < 1e-8
                    max_error=max(error,max_error)
                    max_serialized_error=max(max_serialized_error,abs(round(observed_m,6)-expected_m))
                    if name!="Length":dim_census[e.is_a()+"/"+name][str(round(observed_m*1000,6))]+=1
                names[(e.is_a(),s,name,kind)]+=1
    assert sum(names.values())==358
    out={"scope":"Pinned Revit 2027 public same-save owner-native metadata; independent reference property values; no typed Qto or geometry qualification",
         "source_sha256":src,"reference_sha256":ref,"baseline_sha256":digest(a.baseline),"source_probe_sha256":digest(a.probe),
         "root_counts":class_counts,"raw_parameter_entries":790,"complete_graphs":65,"metadata_projected":65,
         "native_reference_document_identity_matches":65,"positive_property_count":358,"text_exact_matches":130,
         "length_measure_exact_matches_within_10nm":228,"source_to_reference_max_length_difference_m":max_error,
         "six_decimal_SI_writer_expected_max_error_m":max_serialized_error,"all_properties_absent_from_baseline":True,
         "reference_length_unit_scale_m":scale,"reference_qto_count":0,"baseline_qto_count":len(baseline.by_type("IfcElementQuantity")),
         "property_count_by_class":[{"ifc_class":c,"set":s,"name":n,"kind":k,"count":x} for (c,s,n,k),x in sorted(names.items())],
         "dimension_census_mm":dim_census}
    assert max_serialized_error<5e-7
    with a.output.open("x") as f:json.dump(out,f,sort_keys=True,indent=2)
if __name__=="__main__":main()
