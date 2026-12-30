#!/usr/bin/env python3
"""M19 actual selected source-only Rust planar and pole trial regression."""
import argparse, hashlib,json
from collections import Counter
from pathlib import Path

PINS={
 "office":("747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906",5,4),
 "housing":("b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c",2,2),
}
PLANE={845:(6,[12,10]),863:(66,[42,42]),867:(70,[19,17])}
def need(b,msg):
    if not b:raise ValueError(msg)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):
    rows=[json.loads(l) for l in Path(path).read_text().splitlines()]
    h=[x for x in rows if x["kind"]=="header"]
    need(len(h)==1,"one exact source header required")
    f=[x for x in rows if x["kind"]=="raw_face"]
    keys={(x["owner"],x["carrier"],x["face"]):x for x in f}
    need(len(keys)==len(f),"duplicate exact face identity")
    rest=[x for x in rows if x["kind"]!="raw_face"]
    need(not any(x["kind"]=="raw_face_refusal" for x in rows),"raw witness refusal")
    carriers={(x["owner"],x["carrier"]) for x in rows if x["kind"]=="carrier"}
    return h[0],keys,rest,carriers
def audit(model,original,control,trial):
    need(Path(original).read_bytes()==Path(control).read_bytes(),"feature switch-off raw output differs from original")
    h,a,ra,ca=read(control);g,b,rb,cb=read(trial)
    pin,n_poles,n_plane_owners=PINS[model]
    pole_mesh=[r for r in rb if r["kind"]=="m19_pole_mesh"]
    rb=[r for r in rb if r["kind"]!="m19_pole_mesh"]
    need(h==g and h["file_sha"]==pin and ca==cb and ra==rb and set(a)==set(b),"source identity or unrelated nonface raw output changed")
    powners={o for o,c in ca if c==384};sowners={o for o,c in ca if c==417}
    need(len(powners)==n_poles and len(sowners)==n_plane_owners,"owner census mismatch")
    need(len(pole_mesh)==n_poles and {(r["owner"],r["carrier"],r["face"]) for r in pole_mesh}=={(o,384,653) for o in powners},"extra pole mesh scope mismatch")
    expect={(o,384,653) for o in powners}|{(o,417,f) for o in sowners for f in PLANE}
    need(expect<=a.keys(),"selected face absent")
    counts=Counter();new_vertices=Counter();new_tris=Counter()
    for k,x in a.items():
        y=b[k]
        if k not in expect:
            need(x==y,"out-of-scope raw face changes")
            continue
        need({i for i in x if x[i]!=y.get(i)}=={"default_parametric_error","mesh_counts"} and set(x)==set(y),"selected raw source fields or topology changed")
        need(x["default_parametric_error"] is not None and x["mesh_counts"] is None and y["default_parametric_error"] is None,"not actual refused-to-decoded positive trial")
        if k[1]==417:
            tag,counts_expected=PLANE[k[2]]
            need(x["tag"]==tag and x["class"]=="Plane" and y["mesh_counts"]==counts_expected,"unexpected scoped plane mesh census")
            name="plane"
        else:
            need(x["tag"]==14 and x["class"]=="HermiteSurf" and y["mesh_counts"]==[406,719],"unexpected scoped pole mesh census")
            name="pole"
        counts[name]+=1;new_vertices[name]+=y["mesh_counts"][0];new_tris[name]+=y["mesh_counts"][1]
    return {"source_sha":pin,"raw_faces_compared":len(a),"switch_off_exact":True,
            "original_sha":sha(original),"control_sha":sha(control),"trial_sha":sha(trial),
            "newly_decoded_distinct_source_faces":dict(counts),"new_vertices":dict(new_vertices),"new_triangles":dict(new_tris),
            "offscope_raw_faces_unchanged":len(a)-len(expect),"lost_preexisting_face_passes":0,
            "whole_body_or_ifc_quantity_promotion":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--office",nargs=3,required=True);p.add_argument("--housing",nargs=3,required=True)
    a=p.parse_args()
    print(json.dumps({k:audit(k,*getattr(a,k)) for k in PINS},indent=2))
if __name__=="__main__":main()

