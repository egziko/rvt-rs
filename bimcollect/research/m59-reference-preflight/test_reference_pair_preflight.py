#!/usr/bin/env python3
"""Exercise actual CLI on pinned public inputs and adversarial local mutations.

No synthetic operator record is an authentic assertion about a real export.
The test writes only into a throwaway local directory; results are aggregates.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

import ifcopenshell
import olefile

from reference_pair_preflight import SETTINGS

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "reference_pair_preflight.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(rvt, ifc, rh, ih, record=None):
    cmd = [sys.executable, str(SCRIPT), "--rvt", str(rvt), "--reference-ifc", str(ifc),
           "--rvt-sha256",rh,"--ifc-sha256",ih]
    if record is not None:
        cmd += ["--operator-record",str(record)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert not p.stderr, "unexpected stderr"
    report = json.loads(p.stdout)
    # No names/paths, metadata GUIDs, hashes or raw identifiers in the result.
    for private in (str(rvt), str(ifc), rvt.name, ifc.name, rh, ih):
        assert private not in p.stdout, "nonaggregate output"
    assert report["production_qualified"] is False
    return p.returncode, report


def pinned_pairs(primary, supplementary):
    entries = json.loads((HERE / "PUBLIC-PINS.json").read_text())["pairs"]
    for p in entries:
        rvt = primary / p["rvt"]
        ifc = (primary if p["archive"] == "primary" else supplementary) / p["ifc"]
        for k, file in (("rvt",rvt),("ifc",ifc)):
            assert file.stat().st_size == p[k+"_bytes"] and sha(file) == p[k+"_sha256"], "public pin mismatch"
        yield p,rvt,ifc


def mutations(rvt, ifc, root):
    rh,ih = sha(rvt),sha(ifc)
    text = ifc.read_bytes()
    header,body = text.split(b"ENDSEC;",1)
    suffix = b"ENDSEC;" + body
    changed = root / "mutation.ifc"
    changed_rvt = root / "mutation.rvt"
    record = root / "fabricated-test-record.json"
    results={}
    def run(name, r=rvt,i=ifc,expected=2, reason=None, rh_override=None,ih_override=None,rec=None):
        a,b = sha(r),sha(i)
        code, report = invoke(r,i,rh_override or a,ih_override or b,rec)
        assert code == expected, (name,code,report.get("reason"))
        if reason:
            assert report["reason"] == reason, (name,report.get("reason"))
        assert (a,b)==(sha(r),sha(i)), "input modified"
        results[name] = {"exit":code, "status":report["status"]}
        if "reason" in report:
            results[name]["reason"]=report["reason"]
        else:
            assert report["geometry_accuracy_verified"] is False
            assert report["quantity_accuracy_verified"] is False
            results[name]["operator_record_consistent_not_authenticated"]=report["operator_record_consistent_not_authenticated"]

    def ifc_bytes(name,data,reason=None):
        changed.write_bytes(data)
        run(name,i=changed,reason=reason)

    fake = b"00000000-0000-0000-0000-000000000001"
    wrong,n = re.subn(rb"VersionGUID: [0-9a-fA-F-]+",b"VersionGUID: "+fake,header)
    assert n==1; ifc_bytes("wrong_version_same_saves",wrong+suffix,"saved_revision_mismatch")
    wrong,n = re.subn(rb"NumberOfSaves: \d+",b"NumberOfSaves: 999",header)
    assert n==1; ifc_bytes("wrong_saves_same_version",wrong+suffix,"saved_revision_mismatch")
    wrong = header.replace(b"RevitIdentifiers [", b"RevitIdentifiers [ContentGUID: "+fake+b", ",1)
    ifc_bytes("wrong_content_guid",wrong+suffix,"native_history_or_raw_revision_unproven")
    ident = re.search(rb"RevitIdentifiers \[[^\]]+\]",header).group()
    wrong=header.replace(b"'"+ident+b"'",b"'"+ident+b"','"+ident+b"'",1)
    ifc_bytes("duplicate_identical_header_revision",wrong+suffix,"missing_or_duplicate_ifc_revision")
    # Actual description lacks the revision, but ambient comment has it.
    wrong=header.replace(b"'"+ident+b"'",b"'not-a-revision'",1)
    wrong=wrong.replace(b"HEADER;",b"HEADER;\n/*'"+ident+b"'*/",1)
    ifc_bytes("comment_spoofed_revision",wrong+suffix,"missing_or_duplicate_ifc_revision")
    wrong=header.replace(b"ReferenceView_V1.2",b"DesignTransferView_V1.0",1)
    ifc_bytes("wrong_view",wrong+suffix,"not_ifc4_reference_view")
    wrong=header.replace(b"Autodesk Revit 25.0.2.419 (ENU)",b"Autodesk Revit 24.0.2.419 (ENU)",1)
    ifc_bytes("wrong_export_release",wrong+suffix,"exporter_release_mismatch")
    wrong=header.replace(b"Autodesk Revit 25.0.2.419 (ENU)", b"Other producer",1)
    ifc_bytes("wrong_producer",wrong+suffix,"unsupported_native_producer_header")
    wrong=header.replace(b"FILE_SCHEMA(('IFC4'));",b"FILE_SCHEMA(());",1)
    ifc_bytes("malformed_step_schema",wrong+suffix)
    ifc_bytes("truncated_step", text[:len(text)//2])
    data=body.replace(b"DATA;", b"DATA;\n#1=IFCPERSON($,$,$,$,$,$,$,$);",1)
    ifc_bytes("duplicate_step_id",header+b"ENDSEC;"+data)
    run("wrong_source_pin",rh_override="0"*64,reason="file_digest_or_stability_mismatch")
    run("wrong_reference_pin",ih_override="0"*64,reason="file_digest_or_stability_mismatch")
    alias=root/"alias.rvt"; alias.symlink_to(rvt.resolve())
    run("symlink_source",r=alias,reason="not_regular_nonempty_bounded_file")

    # Create same-sized CFB stream mutations using public control only.
    shutil.copyfile(rvt,changed_rvt)
    with olefile.OleFileIO(changed_rvt,write_mode=True) as f:
        b=f.openstream("BasicFileInfo").read()
        tail="ClientAppName: RevitApplication".encode("utf-16-le")
        assert b.count(tail)==1
        fill="Format: 2025\r\nX: "
        replacement=(fill+" "*(len(tail)//2-len(fill))).encode("utf-16-le")
        f.write_stream("BasicFileInfo",b.replace(tail,replacement,1))
    run("duplicate_native_field",r=changed_rvt,reason="missing_or_duplicate_native_field")
    shutil.copyfile(rvt,changed_rvt)
    with olefile.OleFileIO(changed_rvt,write_mode=True) as f:
        s=["Global","History"]; b=bytearray(f.openstream(s).read())
        z=zlib.decompressobj(31)
        z.decompress(b[8:])
        assert z.eof
        end=len(b)-len(z.unused_data)
        b[end-8]^=1 # gzip CRC
        f.write_stream(s,bytes(b))
    run("history_crc_corruption",r=changed_rvt,reason="native_history_or_raw_revision_unproven")

    def edit(name, mutator, reason):
        model=ifcopenshell.open(str(ifc))
        mutator(model); model.write(str(changed))
        run(name,i=changed,reason=reason)

    def no_standard_set(m):
        for qset in m.by_type("IfcElementQuantity"): qset.Name="NotAStandardProfileSet"
    edit("declarations_without_profile_quantities",no_standard_set,"no_positive_dimensional_profile_quantities")
    def all_zero(m):
        for leaf in m.by_type("IfcPhysicalSimpleQuantity"):
            if leaf.is_a() in ("IfcQuantityArea","IfcQuantityLength","IfcQuantityVolume"): leaf[3]=0.
    edit("only_zero_quantities",all_zero,"no_positive_dimensional_profile_quantities")
    def first_length(m):
        return next((qset,leaf) for qset in m.by_type("IfcElementQuantity")
                    if qset.Name=="Qto_WallBaseQuantities"
                    for leaf in qset.Quantities if leaf.Name=="Length")
    def wrong_type(m):
        q,l=first_length(m); bad=m.create_entity("IfcQuantityArea",Name=l.Name,AreaValue=1.)
        q.Quantities=[bad if x==l else x for x in q.Quantities]
    edit("wrong_quantity_type",wrong_type,"ambiguous_or_invalid_profile_quantities")
    def duplicate_other_type(m):
        q,l=first_length(m); duplicate=m.create_entity("IfcQuantityCount",Name=l.Name,CountValue=1.)
        q.Quantities=list(q.Quantities)+[duplicate]
    edit("duplicate_profile_name_wrong_type",duplicate_other_type,"ambiguous_or_invalid_profile_quantities")
    def duplicate_same_type(m):
        q,l=first_length(m); d=m.create_entity("IfcQuantityLength",Name=l.Name,LengthValue=l.LengthValue)
        q.Quantities=list(q.Quantities)+[d]
    edit("duplicate_profile_name_same_value",duplicate_same_type,"ambiguous_or_invalid_profile_quantities")
    def wrong_unit(m):
        _,l=first_length(m); l.Unit=next(u for u in m.by_type("IfcSIUnit") if u.UnitType=="AREAUNIT")
    edit("wrong_quantity_dimension_unit",wrong_unit,"ambiguous_or_invalid_profile_quantities")
    def negative(m):
        _,l=first_length(m); l.LengthValue=-1.
    edit("negative_quantity",negative,"ambiguous_or_invalid_profile_quantities")
    def duplicate_root(m):
        a,b=m.by_type("IfcWall")[:2]; b.GlobalId=a.GlobalId
    edit("duplicate_global_id",duplicate_root,"invalid_or_duplicate_root_identity")

    op={"schema_version":1,"rvt_sha256":rh,"ifc_sha256":ih, "revit_build":"25.0.2.419",
        "reference_phase_id":1,"candidate_phase_id":1,"settings":SETTINGS,
        "reopened_unmodified_saved_snapshot":True,"matching_scope_and_coordinate_settings_reviewed":True,
        "pre_export_and_post_export_rvt_digest_identical":True}
    def rec(name, changed_record, expected=2, reason=None):
        record.write_text(json.dumps(changed_record))
        run(name,rec=record,expected=expected,reason=reason)
    rec("synthetic_consistent_record_only",op,expected=0)
    for name,key,value,reason in (
        ("wrong_record_binding","rvt_sha256","0"*64,"operator_record_binding_mismatch"),
        ("wrong_record_exporter_build","revit_build","25.9","operator_record_binding_mismatch"),
        ("wrong_record_phase","candidate_phase_id",2,"operator_record_phase_mismatch"),
        ("bool_record_phase","reference_phase_id",True,"operator_record_phase_mismatch"),
        ("unreviewed_scope","matching_scope_and_coordinate_settings_reviewed",False,"operator_record_missing_attestations"),
        ("modified_snapshot","reopened_unmodified_saved_snapshot",False,"operator_record_missing_attestations"),
        ("changed_saved_digest","pre_export_and_post_export_rvt_digest_identical",False,"operator_record_missing_attestations"),
    ):
        q=copy.deepcopy(op); q[key]=value; rec(name,q,reason=reason)
    for k,v in SETTINGS.items():
        q=copy.deepcopy(op); q["settings"][k]=not v
        rec("wrong_setting_"+k,q,reason="operator_record_settings_mismatch")
    q=copy.deepcopy(op);q["settings"]["custom_extra"]=True
    rec("unknown_record_setting",q,reason="operator_record_settings_mismatch")
    record.write_text(json.dumps(op)[:-1]+',"schema_version":1}')
    run("duplicate_operator_record_key",rec=record)
    return results


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--primary",type=Path,required=True)
    p.add_argument("--supplementary",type=Path,required=True)
    a=p.parse_args()
    public={}
    for pair,rvt,ifc in pinned_pairs(a.primary,a.supplementary):
        code,report=invoke(rvt,ifc,pair["rvt_sha256"],pair["ifc_sha256"])
        expected=3 if pair["matching_saved_revision"] else 2
        assert code==expected,(pair["name"],code,report.get("reason"))
        assert sha(rvt)==pair["rvt_sha256"] and sha(ifc)==pair["ifc_sha256"]
        public[pair["name"]]={"exit":code,**report}
    with tempfile.TemporaryDirectory(prefix="reference-preflight-test-") as directory:
        root=Path(directory)
        tests=mutations(a.primary/"18_WallJoins.rvt",a.primary/"18_WallJoins.ifc",root)
    print(json.dumps({"public_controls":public,"adversarial_controls":tests,
         "public_machine_passes":sum(x["exit"]==3 for x in public.values()),
         "public_revision_refusals":sum(x["exit"]==2 for x in public.values()),
         "synthetic_record_shape_passes_only":sum(x["exit"]==0 for x in tests.values()),
         "adversarial_refusals":sum(x["exit"]==2 for x in tests.values()),
         "private_or_user_model_files_read":0,"geometry_quantity_accuracy_or_production_admission_claims":0},indent=2))


if __name__=="__main__":
    main()
