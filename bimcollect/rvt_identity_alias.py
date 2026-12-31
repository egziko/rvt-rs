#!/usr/bin/env python3
"""Explicit, separate current-owner/source-GUID alias report. Not a converter.

Requires a trusted, hash-pinned companion probe built from probe_m23_identity_alias.rs.
Never modifies the source, candidate IFC, color sidecar, or existing GlobalIds.
Only reports exact unique current Revit 2024 owner evidence; no nearest/tag-only mapping.
The resulting owner-level report is private model data. Publish aggregates only.
"""
from __future__ import annotations
import argparse, collections, hashlib, json, os, re, subprocess, tempfile
from pathlib import Path
from typing import Any
import ifcopenshell
import ifcopenshell.guid

MAX_SELECTED = 20_000
MAX_PROBE_BYTES = 64 * 1024 * 1024
D = collections.Counter
HEX64 = re.compile(r"^[a-f0-9]{64}$")
def sha(path:Path)->str:
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def unique_tag(v:Any)->int|None:
    if not isinstance(v,str) or not re.fullmatch(r"[1-9][0-9]{0,9}",v):return None
    n=int(v);return n if n<=2**32-1 else None
def valid_guid(s:Any)->bool:
    if not isinstance(s,str) or len(s)!=22:return False
    try:return ifcopenshell.guid.compress(ifcopenshell.guid.expand(s))==s
    except Exception:return False
def generated(doc:str,tag:int)->str:
    d=hashlib.sha256(b"rvt-rs ifc GlobalId v1\0"+doc.encode()+b"\x1felement\x1f"+str(tag).encode()+b"\x1f\x1f0").digest()
    b=bytearray(d[:16]);b[6]=(b[6]&15)|128;b[8]=(b[8]&63)|128
    return ifcopenshell.guid.compress(b.hex())
def derived(raw:str)->str:
    ep,sep,suffix=raw.rpartition("-")
    if not sep or not re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",ep) or not re.fullmatch(r"[0-9a-fA-F]{8,16}",suffix):raise ValueError("invalid saved UniqueId")
    return ifcopenshell.guid.compress(f"{(int(ep.replace('-',''),16)^int(suffix,16)):032x}")
def group(v):
    d=collections.defaultdict(list)
    for k,x in v:d[k].append(x)
    return d
def strict_load_json(path:Path):
    def reject(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError("duplicate key")
            out[k]=v
        return out
    with path.open("r",encoding="utf-8") as f:return json.load(f,object_pairs_hook=reject)
def parse_probe(path:Path, selected:set[int]):
    if path.stat().st_size>MAX_PROBE_BYTES:raise ValueError("probe output budget")
    rows={};summary=None
    with path.open("r",encoding="utf-8") as f:
        for line in f:
            row=json.loads(line)
            if row.get("kind")=="summary":
                if summary is not None:raise ValueError("duplicate source summary")
                summary=row
            elif row.get("kind")=="owner":
                i=row.get("id")
                if type(i) is not int or i in rows or i not in selected:raise ValueError("unexpected/duplicate requested owner")
                rows[i]=row
            else:raise ValueError("unexpected source probe record")
    if set(rows)!=selected or summary is None or summary.get("schema_version")!=1 or summary.get("release")!=2024 or summary.get("requested")!=len(selected) or summary.get("unread_stream_count")!=0:raise ValueError("incomplete/unmeasured source probe")
    if not isinstance(summary.get("document_guid"),str) or not re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",summary["document_guid"]):raise ValueError("invalid document seed")
    return summary,rows
def source_aliases(rows,summary):
    valid={};refused=D()
    for i,r in rows.items():
        if r.get("declared") is not True or r.get("current_records")!=1:refused["current_owner_absent_ambiguous"]+=1;continue
        w=r.get("current_owner")
        if not isinstance(w,dict) or w.get("base_owner_verified") is not True or w.get("source_record_status")!="element_base" or not isinstance(w.get("native_class"),str):refused["native_owner_unproved"]+=1;continue
        try: native=derived(w["native_unique_id"])
        except (KeyError,TypeError,ValueError):refused["native_default_unproved"]+=1;continue
        if not valid_guid(native) or w.get("native_default_ifc_guid")!=native:refused["independent_default_derivation_conflict"]+=1;continue
        legacy=r.get("legacy_default_ifc_guid")
        if legacy is not None and legacy!=native:refused["legacy_schema_default_conflict"]+=1;continue
        stored=r.get("stored_own_ifc_guid")
        if stored is not None and (not summary.get("stored_scanner_ok") or r.get("stored_scan_present") is not True or r.get("stored_owner_records")!=1 or not valid_guid(stored)):raise ValueError("inconsistent stored source witness")
        valid[i]={"native_default_ifc_guid":native,"native_stored_own_ifc_guid":stored,"native_class":w["native_class"],"current_partition":w["current_partition"],"stored_scan_present":r.get("stored_scan_present") is True}
    by_default=group((v["native_default_ifc_guid"],i) for i,v in valid.items())
    by_stored=group((v["native_stored_own_ifc_guid"],i) for i,v in valid.items() if v["native_stored_own_ifc_guid"] is not None)
    # Reject a default alias if another reported source owns the same GUID;
    # a stored alias colliding with any other current default is withheld.
    for i,v in list(valid.items()):
        g=v["native_default_ifc_guid"]; s=v["native_stored_own_ifc_guid"]
        if len(by_default[g])!=1 or any(x!=i for x in by_stored.get(g,[])):
            refused["default_alias_collision"]+=1;del valid[i];continue
        if s is not None and (len(by_stored[s])!=1 or any(x!=i for x in by_default.get(s,[]))):
            v["native_stored_own_ifc_guid"]=None;refused["stored_alias_collision"]+=1
        # Explicitly an alias preference within this witnessed report, not a
        # guarantee of Autodesk exporter selection or any migration decision.
        if v["native_stored_own_ifc_guid"] is not None:
            v["preferred_source_alias"]=v["native_stored_own_ifc_guid"];v["source_alias_precedence"]="unique_current_stored_own"
        elif summary.get("stored_scanner_ok") and not v["stored_scan_present"]:
            v["preferred_source_alias"]=g;v["source_alias_precedence"]="native_default_no_stored_scan_value"
        else:
            v["preferred_source_alias"]=None;v["source_alias_precedence"]="stored_precedence_unresolved"
    return valid,refused
def link_candidate(tag:int,guid:str,source:str,doc:str,alias:dict)->str|None:
    # The emitted GlobalId itself must agree with an independently proven
    # source/native or writer-generated mechanism. Numeric Tag alone never passes.
    if source=="exporter_generated" and guid==generated(doc,tag):return "verified_document_seeded_writer_fallback"
    if source=="revit" and guid==alias["native_default_ifc_guid"]:return "verified_native_default"
    if source=="revit" and alias["native_stored_own_ifc_guid"] is not None and guid==alias["native_stored_own_ifc_guid"]:return "verified_current_stored_own"
    return None
def write_new(path:Path,data:dict):
    # Never overwrite, restrict owner-only mode. Output contains private
    # source-owner and emitted-GUID link data. Parent directory must exist.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf8")as f:json.dump(data,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    except BaseException:
        path.unlink(missing_ok=True);raise

def main():
    ap=argparse.ArgumentParser(__doc__)
    for name in ("source","candidate_ifc","colors","probe","output"):ap.add_argument(name,type=Path)
    ap.add_argument("--probe-sha256",required=True)
    ap.add_argument("--aggregate",type=Path)
    a=ap.parse_args()
    if not HEX64.fullmatch(a.probe_sha256) or sha(a.probe)!=a.probe_sha256:raise ValueError("wrong trusted identity probe hash")
    paths=[a.source,a.candidate_ifc,a.colors,a.probe]
    before=[sha(p) for p in paths]
    m=ifcopenshell.open(str(a.candidate_ifc))
    all_roots=[x.GlobalId for x in m.by_type("IfcRoot")]
    if any(not valid_guid(g) for g in all_roots) or len(set(all_roots))!=len(all_roots):raise ValueError("invalid/duplicate emitted root GlobalId")
    products=[x for x in m.by_type("IfcElement") if not x.is_a("IfcOpeningElement")]+list(m.by_type("IfcSpace"))
    tags=group((unique_tag(getattr(e,"Tag",None)),e) for e in products)
    selected={i:vs[0] for i,vs in tags.items() if i is not None and len(vs)==1}
    if not selected or len(selected)>MAX_SELECTED:raise ValueError("no eligible/bounded unique numeric tags")
    colors=strict_load_json(a.colors)
    if colors.get("schema_version")!=1 or not isinstance(colors.get("elements"),list):raise ValueError("unsupported color identity sidecar")
    by_color=group((r.get("ifc_global_id"),r) for r in colors["elements"])
    if any(len(v)!=1 for v in by_color.values()):raise ValueError("duplicate color sidecar GUID")
    with tempfile.TemporaryDirectory(prefix="rvt-identity-") as d:
        req=Path(d)/"ids.json";src=Path(d)/"source.jsonl"
        req.write_text(json.dumps(sorted(selected)),encoding="utf8")
        with src.open("xb") as f:
            subprocess.run([str(a.probe.resolve()),str(a.source.resolve()),str(req)],stdout=f,timeout=180,check=True)
        summary,rows=parse_probe(src,set(selected))
    aliases,refused=source_aliases(rows,summary)
    refused["missing_invalid_or_duplicate_numeric_candidate_tag"]=len(products)-len(selected)
    out=[];methods=D()
    for i,e in selected.items():
        alias=aliases.get(i)
        if alias is None:continue
        rr=by_color.get(e.GlobalId,[])
        if len(rr)!=1 or rr[0].get("element_id")!=str(i) or rr[0].get("ifc_class")!=e.is_a().upper():
            refused["emitted_sidecar_identity_conflict"]+=1;continue
        method=link_candidate(i,e.GlobalId,rr[0].get("ifc_global_id_source"),summary["document_guid"],alias)
        if method is None:refused["candidate_guid_provenance_unproved"]+=1;continue
        methods[method]+=1
        out.append({"element_id":i,"ifc_global_id":e.GlobalId,"ifc_class":e.is_a(),"candidate_identity_proof":method,**alias})
    if [sha(p) for p in paths]!=before:raise ValueError("input changed while reading")
    aggregate={"schema_version":1,"scope":"explicit Revit 2024 ordinary output owner alias evidence, identity only","source_sha256":before[0],"candidate_ifc_sha256":before[1],"colors_sha256":before[2],"probe_sha256":before[3],"candidate_eligible_products":len(products),"candidate_unique_numeric_tags":len(selected),"linked_current_owners":len(out),"stored_own_alias_verified":sum(x["native_stored_own_ifc_guid"]is not None for x in out),"candidate_identity_proofs":dict(methods),"withheld_reasons":dict(refused),"preferred_source_alias_status":dict(D(x["source_alias_precedence"] for x in out)),"legacy_schema_resolution":{k:summary[k] for k in ("release","requested","declared_count","legacy_map_count","legacy_reader_ok","stored_scanner_ok","stored_full_declared_count","stored_selected_count","stored_full_declared_duplicate_values","unread_stream_count")},"limits":["Explicit sidecar only; no modification of IFC GlobalIds or source data.", "Current selected product-domain uniqueness; not global authoring-ID migration approval or proof of saved version equality with another IFC.", "Native stored own source alias priority within validated selected domain only; exporter-specific reserved IDs/type-split selection policy not replaced."]}
    write_new(a.output,{"summary":aggregate,"elements":sorted(out,key=lambda r:r["element_id"])})
    if a.aggregate:write_new(a.aggregate,aggregate)
    print(json.dumps(aggregate,indent=2,sort_keys=True))
if __name__=="__main__":main()
