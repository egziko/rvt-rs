#!/usr/bin/env python3
"""Read-only aggregate exact revision census on pinned public/approved pairs.

Checks pinned bytes and SHA256, two UTF16LE BasicFileInfo alignments, first
validated bounded gzip History member, exact native GUID and both count fields
against the bounded IFC file header. No GUIDs or author metadata are emitted.
"""
from pathlib import Path
import argparse, hashlib, json, re, uuid, zlib
import olefile

MAX_META = 4 * 1024 * 1024
GUID = rb"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"
FIELDS = ("Format", "Unique Document GUID", "Unique Document Increments",
          "Central model's version number corresponding to the last reload latest")

def pin(path, want_bytes, want_sha):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    actual = (path.stat().st_size, h.hexdigest())
    if actual != (int(want_bytes), want_sha):
        raise ValueError("pin mismatch")
    return {"bytes": actual[0], "sha256": actual[1]}

def metadata(rvt, ifc):
    with olefile.OleFileIO(rvt) as f:
        if any(not (0 < f.get_size(stream) < MAX_META) for stream in ("BasicFileInfo", ["Global", "History"])):
            raise ValueError("invalid metadata size")
        b = f.openstream("BasicFileInfo").read()
        raw = f.openstream(["Global", "History"]).read()
    fields = {}
    for key in FIELDS:
        matches = set()
        for alignment in (0, 1):
            matches.update(re.findall(r'(?:^|[\r\n])'+re.escape(key)+r': ([ -~]+)', b[alignment:].decode("utf-16-le", errors="replace")))
        if len(matches) != 1:
            raise ValueError("missing or ambiguous native field")
        fields[key] = matches.pop()
    native = uuid.UUID(fields[FIELDS[1]])
    nc, cc = int(fields[FIELDS[2]]), int(fields[FIELDS[3]])
    if raw[8:10] != b"\x1f\x8b":
        raise ValueError("unrecognized History envelope")
    z = zlib.decompressobj(31)
    decoded = z.decompress(raw[8:], MAX_META)
    if not z.eof or len(decoded) >= MAX_META:
        raise ValueError("unvalidated bounded History gzip")
    with ifc.open("rb") as f:
        block = f.read(8192)
        if b"ENDSEC;" not in block:
            raise ValueError("unbounded IFC header")
        header = block.split(b"ENDSEC;", 1)[0]
    tokens = re.findall(rb"RevitIdentifiers \[([^\]\r\n]+)\]", header)
    if len(tokens) != 1:
        raise ValueError("missing or ambiguous IFC revision string")
    ident=tokens[0]
    version=re.findall(rb"(?:^|, )VersionGUID: ("+GUID+rb")(?=, |$)",ident)
    count=re.findall(rb"(?:^|, )NumberOfSaves: (\d+)(?=, |$)",ident)
    content=re.findall(rb"(?:^|, )ContentGUID: ("+GUID+rb")(?=, |$)",ident)
    if len(version)!=1 or len(count)!=1 or len(content)>1:
        raise ValueError("missing or ambiguous IFC revision fields")
    iv = uuid.UUID(version[0].decode())
    ic = int(count[0])
    content_at_native_offset = None
    if content:
        content_at_native_offset=uuid.UUID(content[0].decode()).bytes_le == decoded[22:38]
    export_build = re.findall(rb"Autodesk(?: -)? Revit ([\d.]+)",header)
    verified=iv==native and nc==cc==ic and iv.bytes_le in decoded and content_at_native_offset is not False
    return {"native_release":int(fields["Format"]), "native_save_count":nc, "native_central_save_count":cc,
            "ifc_save_count":ic, "ifc_content_guid_present":bool(content), "ifc_content_matches_history_at_22":content_at_native_offset,
            "ifc_version_equals_native":iv==native,"ifc_version_in_validated_history":iv.bytes_le in decoded,
            "native_version_in_validated_history":native.bytes_le in decoded,
            "history_gzip_member_validated":True,"ifc4_reference_view_v1_2":b"FILE_SCHEMA(('IFC4'))" in header and b"ReferenceView_V1.2" in header,
            "ifc_revit_build":export_build[0].decode() if len(export_build)==1 else None,
            "matching_saved_revision":verified}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pair",action="append",nargs=7,metavar=("LABEL","RVT","RVT_BYTES","RVT_SHA","IFC","IFC_BYTES","IFC_SHA"),required=True)
    args=p.parse_args()
    out={}
    for name,r,rb,rs,i,ib,ih in args.pair:
        r,i=Path(r),Path(i)
        if name in out:raise ValueError("duplicate label")
        pins={"rvt":pin(r,rb,rs),"ifc":pin(i,ib,ih)}
        out[name]={**pins,**metadata(r,i)}
    print(json.dumps({"pair_count":len(out), "exact_revision_count":sum(x["matching_saved_revision"] for x in out.values()),"pairs":out}, indent=2))
if __name__=="__main__":
    main()
