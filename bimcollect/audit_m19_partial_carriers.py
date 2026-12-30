#!/usr/bin/env python3
"""Measure complete individual current source carriers against native IFC leaves.
Partial evidence only. Never returns a whole-body admission result.
"""
import argparse,json
from collections import defaultdict
from pathlib import Path
import numpy as np
import audit_m19_complete_body as a
import audit_m18_hermite_reference as ref

def collect(h,s,cs,rows):
    rows=list(rows);header=rows[0]
    a.require(header["kind"]=="header" and header["model_sha256"]==h["file_sha"]
              and header["coordinate_frame"]=="world_feet" and set(header["roots"])==set(s),
              "bad source pin/route evidence")
    out=defaultdict(dict);seen={}
    for r in rows[1:]:
        if r.get("detail")!=h["detail"]:continue
        t=r["root"]
        key=(r.get("owner"),r.get("carrier"))
        if r["kind"]=="carrier":
            c=cs[t][key]
            a.require(key not in seen.setdefault(t,{}) and r["owner_sha"]==c["owner_sha"]
                      and r["transform"]==c["transform"] and not r["hidden"] and not r["filtered"]
                      and r["face_count"]==c["face_count"]
                      and {(f["face_index"],f["tag"]) for f in r["faces"]}=={(f["face_index"],f["tag"]) for f in c["faces"]}
                      and len(r["faces"])==c["face_count"],"partial carrier source scope mismatch")
            seen[t][key]=c
        elif r["kind"]=="complete_carrier_primitive":
            a.require(key in seen[t],"unwitnessed carrier")
            c=seen[t][key]
            fk=(r["face_index"],r["tag"])
            a.require(fk in {(f["face_index"],f["tag"]) for f in c["faces"]},"wrong source Face")
            m=out[t].setdefault(key,{})
            a.require(fk not in m,"duplicate source face")
            m[fk]=a.checked_mesh(r,c,"world_feet")
    for t,groups in out.items():
        for key,faces in groups.items():
            a.require(set(faces)=={(f["face_index"],f["tag"]) for f in cs[t][key]["faces"]},
                      "incomplete source carrier Face census")
            groups[key]=np.concatenate(list(faces.values()))
    return out

def run(x):
    ref.wc.setup(x.repo);ref.wc.MAX_TRIANGLES=a.MAX_TRIANGLES
    pin=ref.PINS[x.model]
    a.require(ref.digest(x.rvt)==pin["rvt"] and ref.digest(x.reference)==pin["reference"],"wrong source/reference")
    h,s,cs=a.scope_rows(a.read(x.scope),pin)
    data=collect(h,s,cs,a.read(x.source))
    model=ref.wc.ifc.open(str(x.reference));frame=ref.site_frame(model)
    output=[]
    for t,groups in data.items():
        es=[e for e in model.by_type("IfcSanitaryTerminal") if str(e.Tag)==str(t)]
        a.require(len(es)==1 and es[0].Name==f'{pin["family"]}:{pin["type"]}:{t}',"bad native reference identity")
        e=es[0];parts=a.native_parts(model,e,frame);whole=np.concatenate([p for _,p in parts.values()])
        for key,mesh in groups.items():
            samples=ref.wc.m11.samples(mesh)
            full=ref.wc.surface_distance(samples,whole)*304.8
            d=[]
            for leaf,(cls,m) in parts.items():
                p=ref.wc.surface_distance(samples,m)*304.8
                q=ref.wc.surface_distance(ref.wc.m11.samples(m),mesh)*304.8
                d.append({"class":cls,"leaf_triangles":len(m),"source_to_leaf_mm":float(p),"leaf_to_source_mm":float(q)})
            d.sort(key=lambda row:max(row["source_to_leaf_mm"],row["leaf_to_source_mm"]))
            output.append({"source_carrier":key[1],"source_triangles":len(mesh),"source_face_count":cs[t][key]["face_count"],
                           "source_samples":len(samples),"source_to_reference_whole_max_sample_mm":float(full),"best_leaf":d[0]})
    return {"scope":x.model,"exact_native_reference_pin":True,"partial_source_roots":len(data),
            "complete_carriers_compared":len(output),"full_body_validated":False,"no_reference_copy_or_registration":True,
            "quantity_changes":False,"comparisons":output}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--model",choices=ref.PINS,required=True)
    for k in ("rvt","reference","scope","source"):p.add_argument("--"+k,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
