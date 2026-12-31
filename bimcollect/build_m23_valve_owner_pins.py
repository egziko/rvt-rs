#!/usr/bin/env python3
"""Compact public root SHA / ordered native owner/placement SHA review pins.
No coordinates or IFC vendor identity. Input is local pinned raw probe and scope.
"""
import argparse,collections,hashlib,json,struct
from pathlib import Path
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("census",type=Path);ap.add_argument("scope",type=Path);ap.add_argument("output",type=Path);a=ap.parse_args()
    rs=[json.loads(l) for l in a.census.open()];scope=json.load(a.scope.open())
    if rs[0]["file_sha"]!="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba":raise ValueError("source pin")
    by=collections.defaultdict(list)
    for r in rs:
        if r["kind"]=="placement":
            if r["hidden"] or r["filtered"] or r["class"]!="Geometry":raise ValueError("unqualified native selection")
            by[r["root"]].append({"native_owner_id":r["owner"],"native_owner_body_sha256":r["body_sha"],"carrier_index":r["carrier"],"rigid_transform_binary64_le_sha256":sha(b"".join(struct.pack("<d",x) for row in r["transform"] for x in row))})
    nodes=[]
    for r in rs:
        if r["kind"]!="root":continue
        i=r["root"];ps=by[i];typ=scope[str(i)]["class"];qualified=typ=="valve_box" and "area mismatch" in scope[str(i)]["reason"]
        if r["diagnostics"]:raise ValueError("selection diagnostics")
        target=[j for j,x in enumerate(ps) if x["native_owner_id"] in (5918188,5982769) and x["carrier_index"]==93]
        if len(target)!=int(qualified):raise ValueError("repair placement identity")
        h=hashlib.sha256();h.update(b"M23-selected-v1\0");h.update(struct.pack("<I",len(ps)))
        for x in ps:
            h.update(struct.pack("<Q",x["native_owner_id"]));h.update(bytes.fromhex(x["native_owner_body_sha256"]));h.update(struct.pack("<Q",x["carrier_index"]));h.update(bytes.fromhex(x["rigid_transform_binary64_le_sha256"]))
        q={"root_public_native_id":i,"root_graph_body_sha256":r["body_sha"],"qualified_source_review_candidate":qualified,"category":"IFCVALVE","group":("annular_candidate" if qualified else "disconnected_hold" if typ=="valve_box" else "ordinary_saved_control"),"target_placement_indices":target,"selected_placements":len(ps),"selected_placement_sequence_sha256":h.hexdigest()}
        if qualified:q["target"]=ps[target[0]]
        nodes.append(q)
    if len(nodes)!=102 or sum(q["qualified_source_review_candidate"] for q in nodes)!=71:raise ValueError("root scope")
    doc={"schema_version":1,"source_sha256":rs[0]["file_sha"],"source_schema_sha256":rs[0]["schema_sha"],"root_count":len(nodes),"source_review_qualified_candidate_count":sum(x["qualified_source_review_candidate"] for x in nodes),"notes":'Exact public root/source and ordered placement digest list; source prototype only, no IFC or production qualification. Sequence digest = SHA256(b"M23-selected-v1\\0"+u32_le(count)+repeated(u64_le(owner id),32-byte owner body SHA,u64_le(carrier),32-byte transform SHA)). Transform digest is SHA256 of row-major binary64 little-endian. Refuse hidden/filtered, unknown/duplicate owner records, incomplete source, unrecognized native graph. All coordinates are kept local.',"roots":nodes}
    a.output.write_text(json.dumps(doc,indent=2,sort_keys=True))
if __name__=="__main__":main()
