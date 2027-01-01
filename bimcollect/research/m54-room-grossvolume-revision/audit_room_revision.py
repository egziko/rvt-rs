#!/usr/bin/env python3
"""Reproduce review-only Revit 2025 prism quantity proof and exact revision refusal.

Requires the pinned Apache-2.0 author archive, exact extracted room members,
actual M52 baseline/replay sidecars and private local source probe output.
Only aggregate measures, fixture labels and cryptographic artifact hashes leave
this script. No identifier, path, geometry, metadata text or model bytes.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import uuid
import zipfile
import zlib
import olefile
import ifcopenshell
from certificate import cert, require

ARCHIVE_SHA="8673d803fb0b9b6aa20d08448eeed16eb34222566bfaf7a2dc761c064dc30d6a"
ARCHIVE_SIZE=25_563_111
CASES=("12_Rooms_Door_Windows","13_Rooms_Stairs","14_Rooms_Stairs_endwithriserOFF",
       "15_Rooms_Stairs_NoRisers","16_Rooms_Stairs_Monolithic","17_Rooms_Stairs_Spiral")
QTO="Qto_SpaceBaseQuantities"
FIELD="GrossVolume"

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def unique(items,key):
    rows=list(items)
    out={key(x):x for x in rows}
    require(len(out)==len(rows),"duplicate identity")
    return out

def natural_close(a,b,tol=1e-8):
    return (type(a) in (int,float) and type(b) in (int,float) and
            math.isfinite(a) and math.isfinite(b) and a>0 and b>0 and
            math.isclose(a,b,rel_tol=1e-10,abs_tol=tol))

def metadata(rvt,ifc):
    with olefile.OleFileIO(str(rvt)) as f:
        require(0<f.get_size("BasicFileInfo")<4*1024*1024 and
                0<f.get_size(["Global","History"])<4*1024*1024, "metadata size outside scope")
        bfi=f.openstream("BasicFileInfo").read()
        raw=f.openstream(["Global","History"]).read()
    fields={}
    keys=("Format","Build","Unique Document GUID","Unique Document Increments",
          "Central model's version number corresponding to the last reload latest")
    for key in keys:
        vals=set()
        for shift in (0,1):
            s=bfi[shift:].decode("utf-16-le",errors="replace")
            vals.update(re.findall(r"(?:^|[\r\n])"+re.escape(key)+r": ([ -~]+)",s,re.M))
        require(len(vals)==1,"ambiguous native metadata field")
        fields[key]=vals.pop()
    require(raw[8:10]==b"\x1f\x8b","native gzip header mismatch")
    z=zlib.decompressobj(31)
    hist=z.decompress(raw[8:],4*1024*1024)
    require(z.eof,"native history gzip incomplete")
    with ifc.open("rb") as f: header=f.read(8192)
    require(b"ENDSEC;" in header, "reference header incomplete")
    header=header.split(b"ENDSEC;",1)[0]
    matches=re.findall(rb"RevitIdentifiers \[VersionGUID: ([0-9a-fA-F-]+), NumberOfSaves: (\d+)\]",header)
    require(len(matches)==1 and b"ContentGUID:" not in header and
            b"ViewDefinition [ReferenceView_V1.2]" in header and
            b"Autodesk Revit 25.0.2.419 (ENU) - IFC 25.0.2.419" in header,
            "unmeasured IFC header convention")
    version=uuid.UUID(matches[0][0].decode())
    saves=int(matches[0][1])
    current=uuid.UUID(fields["Unique Document GUID"])
    result={"native_release":int(fields["Format"]), "native_build_matches_pinned":fields["Build"]=="20240307_1300(x64)",
            "reference_has_content_guid":False,"reference_version_guid_matches_native":version==current,
            "reference_version_in_checked_history":version.bytes_le in hist,
            "native_version_in_checked_history":current.bytes_le in hist,
            "reference_and_both_native_save_counters_match":
                saves==int(fields["Unique Document Increments"])==int(fields[keys[-1]]),
            "number_of_saves":saves,"native_history_first_member_valid":True}
    require(result["native_release"]==2025 and result["native_build_matches_pinned"] and
            not result["reference_version_guid_matches_native"] and
            not result["reference_version_in_checked_history"] and result["native_version_in_checked_history"] and
            result["reference_and_both_native_save_counters_match"],"metadata cohort drift")
    return result

def audit(args):
    sys.path.insert(0,str(args.bimcollect))
    from quantity_oracle import dimensional_qtos,project_units
    from room_prism_oracle import reference_room_prism_area,reference_room_prism_depth,reference_room_prism_volume
    require(args.archive.stat().st_size==ARCHIVE_SIZE and digest(args.archive)==ARCHIVE_SHA,"author archive pin mismatch")
    output={"standard_promotion":False,"review_only":True,"archive_sha256":ARCHIVE_SHA,"cases":{}}
    seen_guid=set(); seen_solid=set(); max_ref=0; max_review=0; max_body=0; max_net=0; max_prior=0; counts=0
    with zipfile.ZipFile(args.archive) as z:
        for name in CASES:
            rvt=args.models/(name+".rvt");ref=args.models/(name+".ifc")
            for p in (rvt,ref):
                need=z.read(p.name)
                require(hashlib.sha256(need).hexdigest()==digest(p),"extracted member hash mismatch")
            md=metadata(rvt,ref)
            summary=json.loads((args.probe/(name+".summary.local.json")).read_text())
            for key in ("selected_indexed_elements","emitted_records","complete_graph_records"):
                require(summary[key]==2,"native source complete owner count mismatch")
            for key in ("unsupported_graph_records","current_records_outside_route","skipped_historical_records"):
                require(summary[key]==0,"native source scope not strict")
            for key in ("unread_partitions","routed_to_unread_partitions","selected_ids_without_records"):
                require(summary[key]==[],"native source scope refusal")
            proof=unique((json.loads(line) for line in (args.probe/(name+".faces.local.jsonl")).read_text().splitlines()),
                         lambda r:r["guid"])
            require(len(proof)==2,"native proof cohort mismatch")
            prior=args.baselines/(name+"-on");replay=args.replay/name
            artifacts={}
            for f in ("model.ifc","diag.json","takeoff.json","color.json"):
                artifacts[f]=digest(replay/f)
                require(artifacts[f]==digest(prior/f),"baseline/replay artifact mismatch")
            report=json.loads((replay/"takeoff.json").read_text())
            require(report["schema_version"]==4,"wrong takeoff contract")
            rows=unique((r for r in report["elements"] if r["ifc_class"]=="IFCSPACE"),lambda r:r["ifc_global_id"])
            supplements=unique((r for r in report["supplemental_review_quantities"] if r["ifc_class"]=="IFCSPACE"),lambda r:(r["ifc_global_id"],r["qto_set"],r["field"]))
            c=ifcopenshell.open(str(replay/"model.ifc"))
            r=ifcopenshell.open(str(ref))
            require(c.schema==r.schema=="IFC4","unexpected IFC schema")
            entities,reference=map(lambda m:unique(m.by_type("IfcSpace"),lambda s:s.GlobalId),(c,r))
            require(set(entities)==set(reference)==set(proof)==set(rows) and len(entities)==2,
                    "candidate/reference/native GUID domain mismatch")
            require(set(supplements)=={(g,QTO,FIELD) for g in entities},"unexpected supplement set")
            emitted=0; endpoint_pairs=0; max_res=0
            for g,native in proof.items():
                p=cert(native) # independent; no reference input
                row=rows[g]
                require(row["element_id"]==str(native["id"]) and row["missing_fields"]==[FIELD],"sidecar owner/missing mismatch")
                q,qu,bad=dimensional_qtos(entities[g],project_units(c))
                rq,ru,rbad=dimensional_qtos(reference[g],project_units(r),reference=True)
                k=(QTO,FIELD)
                require(k not in q and k not in bad and k not in rbad and ru.get(k)=="m3","missing or ambiguous typed reference gross volume")
                review=supplements[g,QTO,FIELD]
                require(review["method"]=="unvoided_native_room_prism_net_volume_consensus_review" and review["element_id"]==row["element_id"] and review["unit"]=="m3",
                        "unexpected review provenance")
                gross=rq[k]
                require(natural_close(p["volume_m3"],gross) and natural_close(p["volume_m3"],review["value"]),
                        "native review geometry disagrees with reference gross")
                v=reference_room_prism_volume(reference[g],project_units(r))
                a=reference_room_prism_area(reference[g],project_units(r))
                h=reference_room_prism_depth(reference[g],project_units(r))
                require(natural_close(p["volume_m3"],v) and natural_close(p["area_m2"],a) and natural_close(p["height_m"],h),"reference not matching physical prism")
                for field,key,unit in (("Height","height_m","m"),("GrossFloorArea","area_m2","m2"),("NetFloorArea","area_m2","m2"),("NetVolume","volume_m3","m3")):
                    f=(QTO,field)
                    require(f not in bad and qu.get(f)==unit and natural_close(q[f],p[key],tol=5.1e-7),
                            "held standard occurrence measure drift")
                    max_prior=max(max_prior,abs(q[f]-p[key]))
                n=(QTO,"NetVolume")
                require(n not in rbad and ru.get(n)=="m3" and natural_close(rq[n],gross),"unexpected reference net/gross relation")
                max_net=max(max_net,abs(rq[n]-gross))
                max_ref=max(max_ref,abs(gross-p["volume_m3"]))
                max_review=max(max_review,abs(review["value"]-p["volume_m3"]))
                max_body=max(max_body,abs(v-p["volume_m3"]))
                seen_guid.add(g); seen_solid.add(json.dumps(native["solids"],sort_keys=True)); counts+=1
                endpoint_pairs+=p["reciprocal_endpoint_pairs"];max_res=max(max_res,p["maximum_reciprocal_endpoint_error_ft"]);emitted+=1
            output["cases"][name]={"revision":md,"current_source_rooms":emitted,
              "reciprocal_endpoint_pairs":endpoint_pairs,"maximum_reciprocal_endpoint_error_ft":max_res,
              "existing_review_gross_volume_matches":emitted,"reference_gross_volume_matches":emitted,
              "new_ifc_gross_volume_fields":0,"exact_replay_artifact_digests":artifacts}
    require(counts==12 and len(seen_guid)==2 and len(seen_solid)==2,"repeated identity/solid domain drift")
    output["total"]={"fixture_pairs":6,"native_room_uses":counts,"distinct_native_guid_count":len(seen_guid),
                     "distinct_exact_native_solids":len(seen_solid),"existing_review_gross_volume_matches":counts,
                     "reference_gross_volume_matches":counts,"full_prism_reference_body_matches":counts,
                     "exact_replay_artifact_hash_matches":24,"new_ifc_gross_volume_fields":0,
                     "maximum_native_reference_gross_delta_m3":max_ref,
                     "maximum_native_existing_review_delta_m3":max_review,
                     "maximum_native_reference_body_delta_m3":max_body,
                     "maximum_reference_net_gross_delta_m3":max_net,
                     "maximum_held_standard_value_delta_si":max_prior}
    return output

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("archive","models","probe","baselines","replay","bimcollect"):
        p.add_argument("--"+key, type=Path,required=True)
    print(json.dumps(audit(p.parse_args()),indent=2,sort_keys=True))
