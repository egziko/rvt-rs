#!/usr/bin/env python3
"""Synthetic negatives and exact positive public M54 control, no raw IDs written."""
import argparse, hashlib, json, re, tempfile, uuid
from pathlib import Path
from revision_census import metadata,pin
from qto_census import wall_diagnostics,qto_comparison
from edge_oracle import generate, guid

def tests(wall_rvt, wall_ifc):
    base=metadata(wall_rvt,wall_ifc)
    assert base["matching_saved_revision"]
    data=wall_ifc.read_bytes()
    header,body=data.split(b"ENDSEC;",1)
    fake=uuid.UUID(int=42).hex.encode("ascii")
    fake=b"-".join((fake[:8],fake[8:12],fake[12:16],fake[16:20],fake[20:]))
    changed_version,n=re.subn(rb"VersionGUID: [0-9a-fA-F-]+",b"VersionGUID: "+fake,header)
    assert n==1
    changed_count,n=re.subn(rb"NumberOfSaves: \d+",b"NumberOfSaves: "+str(base["ifc_save_count"]+1).encode(),header)
    assert n==1 and changed_count!=header
    changed_content,n=re.subn(rb"RevitIdentifiers \[",b"RevitIdentifiers [ContentGUID: "+fake+b", ",header)
    assert n==1
    duplicate_version,n=re.subn(rb"VersionGUID: ",b"VersionGUID: "+fake+b", VersionGUID: ",header)
    assert n==1
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/"mutated.ifc"
        for candidate in (changed_version,changed_count,changed_content):
            p.write_bytes(candidate+b"ENDSEC;"+body)
            assert not metadata(wall_rvt,p)["matching_saved_revision"]
        p.write_bytes(duplicate_version+b"ENDSEC;"+body)
        try:metadata(wall_rvt,p)
        except ValueError:pass
        else:raise AssertionError("duplicate version did not refuse")
        wanted=hashlib.sha256(data).hexdigest()
        try:pin(p,len(data),wanted)
        except ValueError:pass
        else:raise AssertionError("changed pin did not refuse")
    for unit in ("m","mm"):
        for variant in ("clean","poisoned"):
            f,_=generate(variant,unit)
            result=wall_diagnostics(f); counts=result["counts"]
            assert counts["both_kernel_closed_volumes_measured"]==2
            assert counts["kernel_subtraction_positive"]==2
            assert counts["authored_net_matches_kernel_1pct_or_1e_minus5_SI"]==2
            assert counts.get("review_gross_not_distinct_despite_kernel_cut",0)==(variant=="poisoned")
    # Wrong physical quantity type under gross volume's standard name cannot
    # become a typed reference-positive missing standard quantity.
    c,_=generate("clean","m")
    r,_=generate("clean","m")
    cset=c.by_guid(guid("base-qto"))
    cset.Quantities=[q for q in cset.Quantities if q.Name!="GrossVolume"]
    rset=r.by_guid(guid("base-qto"))
    rset.Quantities=[q for q in rset.Quantities if q.Name!="GrossVolume"]+[r.create_entity("IfcQuantityArea",Name="GrossVolume",AreaValue=3.)]
    a=qto_comparison(c,r)
    assert a["classes"]["IFCWALL"]["ambiguous_or_unsupported_fields"]==1
    assert a["missing_positive_typed_reference_fields"]=={}
    # Same typed missing standard field is reportable, not qualified.
    clean,_=generate("clean","m")
    a=qto_comparison(c,clean)
    assert a["missing_positive_typed_reference_fields"]=={"IFCWALL":{"GrossVolume":1}}
    return {"exact_prior_m54_positive_revision":True,"wrong_version_count_content_refusals":3,
            "duplicate_header_version_refusal":1,"pin_mutation_refusal":1,
            "synthetic_clean_poison_unit_cases":4,"typed_missing_negative_positive_controls":2}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("wall_rvt",type=Path)
    p.add_argument("wall_ifc",type=Path)
    a=p.parse_args()
    print(json.dumps(tests(a.wall_rvt,a.wall_ifc),indent=2))
