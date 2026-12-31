#!/usr/bin/env python3
"""Independently verify public pinned RCC examples, not a quantity oracle.

Dependencies: olefile==0.47, ifcopenshell==0.9.0.post1.
No source or IFC data is overwritten. Output contains no element IDs,
document GUIDs, path/username metadata, or model geometry arrays.
"""
import argparse, collections, hashlib, json, pathlib, re, uuid, zlib
import olefile
import ifcopenshell
import ifcopenshell.util.unit as U
from fetch_prefab_rcc_2027 import COMMIT, PINS

RVTS = {
 "Prefab_RCC_10storey.rvt": "dbffd4f58536a3fa1617529e195a162979ed7bd6ba78ec2426195933a63c6d4f",
 "Prefab_RCC_10storey_MEP.rvt": "5aaa07ae145a2edb6be275b10e1512f04088e144828925b34c21902d74d0d25c",
}
def file_hashes(p):
 n, git_sha, sha256 = PINS[p.name]
 expected = RVTS.get(p.name, sha256)
 git = hashlib.sha1(f"blob {n}\0".encode())
 h = hashlib.sha256()
 count = 0
 with p.open("rb") as f:
  while b := f.read(65536):
   count += len(b)
   if count > n:
    raise ValueError("oversized input")
   git.update(b)
   h.update(b)
 if (count, git.hexdigest(), h.hexdigest()) != (n, git_sha, expected):
  raise ValueError("pinned bytes mismatch")
 return {"bytes": n, "git_blob_sha1": git_sha, "sha256": expected}

def metadata(path):
 with olefile.OleFileIO(path) as f:
  data = f.openstream("BasicFileInfo").read()
  if not 0 < len(data) < 4 * 1024 * 1024:
   raise ValueError("metadata size")
  keys = ("Format", "Build", "Unique Document GUID", "Unique Document Increments",
          "Central model's version number corresponding to the last reload latest")
  # Native stream has interleaved binary bytes. The fields can begin on
  # either alignment; require a single distinct value for each exact key.
  fields = {}
  for key in keys:
   vals = set()
   for offset in (0, 1):
    s = data[offset:].decode("utf-16-le", errors="replace")
    vals.update(re.findall(r"(?:^|[\r\n])"+re.escape(key)+r": ([ -~]+)", s, re.M))
   if len(vals) != 1:
    raise ValueError("ambiguous or absent field "+key)
   fields[key] = vals.pop()
  raw = f.openstream(["Global","History"]).read()
  # First member is a bounded complete native gzip envelope, not the entire
  # trailing stream. Require validated CRC/end marker.
  if raw[8:10] != b"\x1f\x8b":
   raise ValueError("unexpected History envelope")
  z = zlib.decompressobj(31)
  history = z.decompress(raw[8:], 4 * 1024 * 1024)
  if not z.eof:
   raise ValueError("incomplete History gzip member")
  return fields, history, hashlib.sha256(data).hexdigest(), hashlib.sha256(history).hexdigest()

def pair(root, kind, stem):
 rvt, ifc = root/(stem+".rvt"), root/(stem+".ifc")
 pins = {p.suffix: file_hashes(p) for p in (rvt, ifc)}
 props, hist, bfih, hist_h = metadata(rvt)
 f = ifcopenshell.open(str(ifc))
 header = f.header.file_description.description
 matches = [re.fullmatch(r"RevitIdentifiers \[ContentGUID: ([0-9a-f-]+), VersionGUID: ([0-9a-f-]+), NumberOfSaves: (\d+)\]",x,re.I) for x in header]
 match, = [m for m in matches if m]
 content, version = map(uuid.UUID,match.group(1,2))
 native_version = uuid.UUID(props["Unique Document GUID"])
 saves = int(match.group(3))
 native_saves = int(props["Unique Document Increments"])
 bfi_current = int(props["Central model's version number corresponding to the last reload latest"])
 content_hit = hist[22:38] == content.bytes_le
 src_match = native_version == version
 elements = f.by_type("IfcElement")
 counts = collections.Counter(e.is_a() for e in f.by_type("IfcProduct"))
 tag_counts = collections.Counter(e.Tag for e in elements if e.Tag)
 result = {
  "scope": kind, "files": pins, "basicfileinfo_sha256":bfih,
  "history_first_gzip_member_sha256":hist_h,
  "revit_release": int(props["Format"]), "revit_build": props["Build"],
  "native_document_increments": native_saves, "native_central_version_count": bfi_current,
  "reference_header_saves": saves, "save_count_match": native_saves == saves == bfi_current,
  "reference_content_guid_matches_native_history_offset22": content_hit,
  "reference_version_guid_matches_native_basicfileinfo": src_match,
  "reference_version_guid_found_in_native_history_member": version.bytes_le in hist,
  "native_basicfileinfo_guid_found_in_history_member": native_version.bytes_le in hist,
  "report_scope": "same-document version/save-count corroborated" if content_hit and src_match and native_saves == saves == bfi_current else "same-content-document; version GUID differs; do not call same-save",
  "ifc": {
    "schema": f.schema, "header_view_definition": header[0],
    "exporter": f.header.file_name.originating_system, "timestamp": f.header.file_name.time_stamp,
    "length_unit_scale_to_meters": U.calculate_unit_scale(f), "product_class_counts": dict(sorted(counts.items())),
    "element_count": len(elements), "element_globalids_unique": len({e.GlobalId for e in elements}) == len(elements),
    "nonempty_tag_elements": sum(bool(e.Tag) for e in elements),
    "distinct_nonempty_tags": len(tag_counts), "duplicate_tag_values": sum(v>1 for v in tag_counts.values()),
    "quantity_sets": len(f.by_type("IfcElementQuantity")), "property_sets": len(f.by_type("IfcPropertySet")),
    "distribution_ports": len(f.by_type("IfcDistributionPort")), "port_connections": len(f.by_type("IfcRelConnectsPorts")),
    "nests": len(f.by_type("IfcRelNests")), "void_relations": len(f.by_type("IfcRelVoidsElement")),
  },
  "quantity_oracle": False,
 }
 if not content_hit or not result["save_count_match"] or result["revit_release"] != 2027 or result["ifc"]["schema"] != "IFC4":
  raise ValueError("public provenance unexpected")
 if result["ifc"]["quantity_sets"] != 0:
  raise ValueError("expected reference has no quantity sets")
 return result

def main():
 p = argparse.ArgumentParser(description=__doc__)
 p.add_argument("fixtures",type=pathlib.Path); p.add_argument("output",type=pathlib.Path)
 a=p.parse_args()
 result={"repository_commit":COMMIT,"dependencies":{"olefile":olefile.__version__,"ifcopenshell":ifcopenshell.version},
         "pairs":[pair(a.fixtures,"mep","Prefab_RCC_10storey_MEP"),pair(a.fixtures,"structure","Prefab_RCC_10storey")]}
 with a.output.open("x") as f: json.dump(result,f,indent=2,sort_keys=True); f.write("\n")
if __name__=="__main__": main()
