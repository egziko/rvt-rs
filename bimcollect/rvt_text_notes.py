#!/usr/bin/env python3
"""Extract selected saved TextNote strings and origins without plotting text."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from rvt_plans import arg_id, binary, finite, require, sha_file, stat_key, valid_id, write_json_exclusive

LIMITATIONS = [
    "Selected current native TextNote root records only, linked by exact ElementId, UniqueId and owner_view_id from a same-file sheet owner-inventory manifest.",
    "Native ordered text fragments and exact root-linked raw RTF bytes (hex), never rendered rich text, glyph positions, leaders, text boxes, dimensions, or exact printed annotations.",
    "A plain RTF projection accepts only the measured simple ASCII RichEdit grammar; other RTF stays raw. No general RTF rendering or execution.",
    "Native origin and basis vectors are preserved as stored; no cross-version coordinate-frame or printed bounding-box inference.",
    "single_simple_fragment_text is present only for a single native fragment with zero effects/mask/numbering and exact UTF-16 length agreement. It is not a rich-text reconstruction.",
    "Unread/unsupported/rejected records remain explicit. Source and text report may be confidential; keep outputs local.",
]


# Exact plain ASCII RichEdit grammar measured on the 11 independent notes.
# This is deliberately not an RTF parser: unknown controls, codepage-encoded
# escapes, unicode control sequences, extra groups and rich styling fail closed.
_SIMPLE_RTF = re.compile(
    rb"\{\\rtf1\\ansi\\ansicpg[0-9]+\\deff0\\nouicompat\\deflang[0-9]+(?:\\deflangfe[0-9]+)?"
    rb"\{\\fonttbl\{\\f0\\fnil\\fcharset0 [A-Za-z0-9 ._-]+;\}\}\r\n"
    rb"\{\\colortbl ;\\red0\\green0\\blue0;\}\r\n"
    rb"\{\\\*\\generator Riched20 [0-9.]+\}\\viewkind4\\uc1 \r\n"
    rb"\\pard\\cf1\\fs[0-9]+ ([\s\S]*)\\par\r\n\}\r\n\x00"
)


def simple_rtf(raw):
    match = _SIMPLE_RTF.fullmatch(raw)
    if not match:
        return None
    para = match.group(1).split(b"\\par\r\n")
    if any(not re.fullmatch(rb"[ -~]*", line) or any(c in line for c in (b"\\",b"{",b"}"))
           for line in para):
        return None
    # The exact terminal RichEdit paragraph was consumed by the pattern;
    # retain all explicit earlier paragraph breaks. No formatting is rendered.
    return "\n".join(line.decode("ascii") for line in para)

def strict_load(fp):
    def invalid(value):
        raise ValueError(f"invalid JSON number {value!r}")
    return json.load(fp, parse_constant=invalid)


def requests(manifest, requested_owners):
    require(manifest.get("kind") == "native-sheet-layout-preview" and
            type(manifest.get("schema_version")) is int and manifest["schema_version"] == 1,
            "unsupported native sheet manifest")
    inventory = manifest.get("owner_inventory")
    require(isinstance(inventory, dict) and inventory.get("not_view_membership_or_printed_annotation") is True
            and inventory.get("source") == "rvt-elements --all native owner_view_id",
            "sheet manifest must contain --owner-inventory")
    owners = {}
    for sheet in manifest["sheets"]:
        sid = sheet["sheet_id"]
        require(valid_id(sid) and sid not in owners, "invalid/duplicate sheet identity")
        owners[sid] = "sheet"
        for v in sheet["viewports"]:
            vid = v["view_id"]
            if valid_id(vid):
                kind = v.get("view_kind")
                require(vid not in owners or owners[vid] == kind, "ambiguous owner view kind")
                owners[vid] = kind
    native = inventory["owner_views"]
    require(isinstance(native, dict) and set(native) == {str(i) for i in owners},
            "native owner catalog differs from selected sheet/view identities")
    if requested_owners:
        require(len(requested_owners) == len(set(requested_owners))
                and set(requested_owners) <= set(owners), "duplicate or unknown requested owner ID")
        owners = {i: owners[i] for i in requested_owners}
    seen, rows = set(), []
    for owner, kind in sorted(owners.items()):
        for row in native[str(owner)]["records"]:
            require(valid_id(row.get("id")) and row.get("owner_view_id") == owner
                    and row["id"] not in seen, "owner inventory record identity mismatch")
            seen.add(row["id"])
            if row.get("class_name") != "TextNote":
                continue
            require(isinstance(row.get("unique_id"),str) and row["unique_id"],
                    "native TextNote UniqueId missing")
            rows.append({"id": row["id"],"owner_view_id": owner,"unique_id":row["unique_id"],
                         "owner_kind": kind})
    return sorted(rows,key=lambda r:r["id"])


def verify_result(result, selected, manifest):
    require(type(result.get("schema_version")) is int and result["schema_version"]==1
            and result.get("source_release")==manifest["source_release"]
            and result.get("layout_release")==manifest["layout_release"]
            and result.get("requested")==len(selected), "probe schema/release/count mismatch")
    identity = {r["id"]:r for r in selected}
    seen = set()
    output = []
    for row in result["rows"]:
        eid = row.get("id")
        require(valid_id(eid) and eid in identity and eid not in seen, "probe identity absent or duplicated")
        seen.add(eid)
        expected = identity[eid]
        require(row.get("owner_view_id")==expected["owner_view_id"] and row.get("unique_id")==expected["unique_id"],
                "probe owner/UniqueId mismatch")
        status = row.get("status")
        if status in ("observed_native_fragments","observed_native_rtf"):
            source = row["source"]
            require(source.get("channel")==102 and source.get("class")=="TextNote"
                    and source.get("status")=="complete_bounded_graph"
                    and isinstance(source.get("body_sha256"),str)
                    and re.fullmatch("[0-9a-f]{64}", source["body_sha256"])
                    and row.get("native_fragment_field")=="TextNote.m_arrTextFragments"
                    and row.get("not_rendered_printed_annotation") is True,
                    "incomplete native TextNote proof")
            fragments = row["native_fragments"]
            require(fragments is None or isinstance(fragments,list), "invalid native fragment array")
            require(status == "observed_native_fragments" if fragments else status == "observed_native_rtf",
                    "native fragment status mismatch")
            simple = None
            for f in fragments or []:
                fields = ("m_nLengthInRichEditCtrl","m_dwEffects","m_dwMask","m_paragraphNumberingStyle")
                text = f.get("m_text")
                require(isinstance(text,str) and all(type(f.get(k)) is int for k in fields)
                        and f["m_nLengthInRichEditCtrl"]>=0,
                        "native fragment missing exact text/length/format fields")
                same_length = len(text.encode("utf-16-le"))//2 == f["m_nLengthInRichEditCtrl"]
                require(f["utf16_length_matches_declared"] is same_length, "native fragment length assertion mismatch")
                if len(fragments)==1 and same_length and all(f[k]==0 for k in fields[1:]):
                    simple=text
            require(row["single_simple_fragment_text"]==simple,
                    "unproven rich-text flattening")
            raw_rtf = row["native_rtf"]
            projection = None
            if raw_rtf is not None:
                hex_text = raw_rtf.get("hex")
                require(raw_rtf.get("source_field")=="TextNote.m_oSavedRtfData -> RtfData.m_arrRtfStream"
                        and all(type(raw_rtf.get(k)) is int and raw_rtf[k] > 0 for k in
                                ("pointer_offset","pointer_token","target_class_tag","target_object_index","byte_count"))
                        and raw_rtf["byte_count"]<=1_048_576 and isinstance(hex_text,str)
                        and len(hex_text)==2*raw_rtf["byte_count"] and re.fullmatch("[0-9a-f]+",hex_text),
                        "invalid native RTF pointer or bytes")
                raw = bytes.fromhex(hex_text)
                require(raw.startswith(b"{\\rtf"),"native RTF signature missing")
                projection = simple_rtf(raw)
            require(bool(fragments) or raw_rtf is not None,"text representation not observed")
            row["simple_ascii_rtf_text_projection"] = projection
            row["rtf_projection_agrees_simple_fragment"] = (
                projection==simple if projection is not None and simple is not None else None)
            for key in ("native_origin_as_stored","native_base_vector_as_stored","native_up_vector_as_stored"):
                vector = row[key]
                require(vector is None or (isinstance(vector,list) and len(vector)==3
                                           and all(finite(x) for x in vector)), "invalid native vector")
        else:
            require(status in ("refused_unproven_textnote_graph_or_identity","refused_current_record_not_emitted")
                    and set(row)=={"id","owner_view_id","unique_id","status"},
                    "unproven TextNote fields emitted by refusal")
        output.append({**row,"owner_kind":expected["owner_kind"]})
    require(seen == set(identity), "probe omitted requested IDs")
    return sorted(output,key=lambda r:r["id"])


def execute(args):
    source = args.input.resolve(strict=True)
    require(source.is_file() and source.suffix.lower()==".rvt", "expected existing .rvt source")
    before = stat_key(source)
    digest = sha_file(source)
    manifest_bytes = args.sheet_manifest.read_bytes()
    manifest = strict_load(io.StringIO(manifest_bytes.decode("utf-8")))
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    require(manifest.get("source_sha256")==digest and manifest.get("source_bytes")==before[0],
            "sheet manifest does not identify this exact saved RVT")
    selected = requests(manifest,args.owner_id)
    require(len(selected)<=args.max_notes, "too many selected TextNotes; use --owner-id or increase --max-notes")
    if selected:
        probe = binary("probe_m12_text_notes",args.probe_dir)
        with tempfile.TemporaryDirectory(prefix="rvt-textnote-") as tmp:
            req=Path(tmp)/"requests.json"
            with req.open("x",encoding="utf-8") as fp:
                json.dump(selected,fp,allow_nan=False)
            command=[probe,str(source),str(req)]
            if args.large_model:
                command.append("--large-model")
            # Only selected whitelisted output fields are emitted by dedicated probe.
            result=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",
                                  errors="strict",timeout=args.timeout,check=False)
            require(result.returncode==0, "native TextNote reader failed")
            data=strict_load(io.StringIO(result.stdout))
        rows=verify_result(data,selected,manifest)
        diagnostics=data["native_reader_diagnostics"]
    else:
        rows=[];diagnostics=None
    require(before==stat_key(source) and digest==sha_file(source),"source changed during native TextNote read")
    output = {
        "schema_version":1,"source_file": source.name,"source_sha256":digest,"source_bytes":before[0],
        "source_release":manifest["source_release"],"layout_release":manifest["layout_release"],
        "sheet_manifest_sha256": manifest_sha,
        "requested_textnotes":len(selected),"owner_inventory_native_reader_messages":
            manifest["owner_inventory"].get("native_reader_messages"),
        "native_reader_diagnostics":diagnostics,
        "status_counts":dict(Counter(r["status"] for r in rows)),
        "limitations":LIMITATIONS,"rows":rows,
    }
    if args.output:
        write_json_exclusive(args.output.absolute(),output)
        print(f"wrote {args.output}: {output['status_counts']}",file=sys.stderr)
    else:
        print(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False))
    return 1 if any(r["status"].startswith("refused_") for r in rows) else 0


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("sheet_manifest",type=Path,help="same-source rvt_sheets.py --owner-inventory manifest")
    p.add_argument("--probe-dir",type=Path,help="directory with compiled probe_m12_text_notes")
    p.add_argument("--owner-id",action="append",type=arg_id,help="select exact owner view ID; repeat")
    p.add_argument("--max-notes",type=int,default=10000)
    p.add_argument("--large-model",action="store_true")
    p.add_argument("--timeout",type=float,default=None)
    p.add_argument("-o","--output",type=Path,help="new JSON report, default stdout")
    a=p.parse_args(argv)
    if not 1<=a.max_notes<=100000 or (a.timeout is not None and (not finite(a.timeout) or a.timeout<=0)):
        p.error("--max-notes 1..100000, timeout finite and positive")
    try:
        return execute(a)
    except (KeyError,ValueError,OSError,TypeError,subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}",file=sys.stderr);return 2


if __name__=="__main__":
    raise SystemExit(main())
