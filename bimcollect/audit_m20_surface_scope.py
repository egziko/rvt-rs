#!/usr/bin/env python3
"""Actual M20 native surface scope vs M19 independent source witness.

Consumes local native source witness only, publishes scalar counters. Verify
the actual source-reviewed continuation point against independent Hermite
polynomial evaluation from source fields; unchanged curve samples must agree
with the earlier M18-scoped/native M19 evaluator, whose raw profiles were
independently verified. No reference IFC input, no new quantity.
"""
import argparse, json, math, pathlib
from audit_m19_ruled_continuation import PINS, evaluate

def need(x,m):
    if not x: raise ValueError(m)

def read(path):
    rows=[json.loads(line) for line in pathlib.Path(path).read_text().splitlines()]
    headers=[r for r in rows if r["kind"]=="header"]
    need(len(headers)==1 and headers[0]["file_sha"] in PINS,"unknown source pin")
    sha=headers[0]["file_sha"]
    owners={r["owner"]:r["owner_body_sha"] for r in rows if r["kind"]=="carrier" and r["carrier"]==384}
    need(owners==PINS[sha],"exact source owner digest census mismatch")
    faces={}
    for r in rows:
        if r["kind"]=="raw_face":
            k=(r["owner"],r["carrier"],r["face"])
            need(k not in faces,"duplicate source face")
            faces[k]=r
    need(not any(r["kind"]=="raw_face_refusal" for r in rows),"raw source witness refused")
    return sha,faces

def check(old,new,log):
    sha,a=read(old); sha2,b=read(new)
    need(sha==sha2 and a.keys()==b.keys(),"source face census changed")
    same=nurbs=continuation=continued_outside=0
    max_same=max_nurbs=max_poly=max_original_pair=max_review_pair=0.
    for key,f in a.items():
        g=b[key]
        # Independent raw source exact native fields and loops; allow mesh and
        # numeric eval observations to differ, never source identities.
        for field in ("kind","owner","carrier","face","tag","surface","class","surface_fields","profiles","face_flags","face_regions","spans_reread"):
            need(f[field]==g[field],"source field changed: "+field)
        need(len(f["loops"])==len(g["loops"]),"source loop count changed")
        is_target=(f["carrier"],f["face"],f["tag"],f["surface"])==(384,660,64,1232)
        has_nurbs=any(p["class"]=="GNurbSpline" for p in f["profiles"])
        for lp,lq in zip(f["loops"],g["loops"]):
            need(lp["loop"]==lq["loop"] and len(lp["edges"])==len(lq["edges"]),"source edge count changed")
            for p,q in zip(lp["edges"],lq["edges"]):
                for field in ("edge","faces","side","next","other_in_carrier","uv"):
                    need(p[field]==q[field],"source edge field changed: "+field)
                for uv,x,y in zip(p["uv"],p["rust_samples"],q["rust_samples"],strict=True):
                    before=x["point"];after=y["point"]
                    if before is None or after is None:
                        need(before is None and after is None,"native evaluation availability changed")
                        continue
                    if is_target:
                        actual=evaluate(f,uv,True)
                        max_poly=max(max_poly,math.dist(actual,after)*304.8);continuation+=1
                        if not 0<=uv[0]<=1:
                            need(p["edge"] in (749,753),"unmeasured continuation")
                            continued_outside+=1
                    else:
                        d=math.dist(before,after)*304.8
                        max_same=max(max_same,d);same+=1
                        if has_nurbs:nurbs+=1;max_nurbs=max(max_nurbs,d)
        if is_target:
            # Raw reciprocal native stored edges both independently evaluated.
            other=a[(f["owner"],384,next(x["face"] for x in a.values() if x["owner"]==f["owner"] and x["carrier"]==384 and x["tag"]==66))]
            other2=b[(other["owner"],384,other["face"])]
            for edge in (749,753):
                def n_edge(face):
                    return next(e for lp in face["loops"] for e in lp["edges"] if e["edge"]==edge)
                aa,ab,ba,bb=n_edge(f),n_edge(other),n_edge(g),n_edge(other2)
                for p,q,r,s in zip(aa["rust_samples"],ab["rust_samples"],ba["rust_samples"],bb["rust_samples"],strict=True):
                    max_original_pair=max(max_original_pair,math.dist(p["point"],q["point"])*304.8)
                    max_review_pair=max(max_review_pair,math.dist(r["point"],s["point"])*304.8)
    need(max_same<1e-8 and max_poly<1e-8 and max_review_pair<0.03048,"native source evaluation changed or continued edge gap refused")
    expected={(k[0],k[1]) for k in a}
    expected.update((owner,7) for owner in PINS[sha])
    scope_ok=set()
    for line in pathlib.Path(log).read_text().splitlines():
        if line.startswith("M20 review scope checks passed "):
            kv=dict(x.split("=",1) for x in line.split()[5:])
            scope_ok.add((int(kv["owner"]),int(kv["carrier"])))
    need(scope_ok==expected,"scope negative/restore controls missing")
    return {
        "source_sha":sha,"source_faces":len(a),"distinct_review_scopes_passed":len(scope_ok),
        "unchanged_native_samples":same,"unchanged_nurbs_surface_samples":nurbs,
        "max_unchanged_native_sample_mm":max_same,"max_unchanged_nurbs_surface_sample_mm":max_nurbs,
        "continued_native_samples":continuation,"outside_nominal_u_samples":continued_outside,
        "max_actual_continuation_vs_independent_native_polynomial_mm":max_poly,
        "max_previous_paired_sample_gap_mm":max_original_pair,
        "max_actual_m20_paired_sample_gap_mm":max_review_pair,
        "unknown_owner_refused_and_nurbs_scope_restored":True,
        "source_only_not_geometry_or_quantity_claim":True,
    }
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--office",nargs=3);p.add_argument("--housing",nargs=3)
    a=p.parse_args()
    out={model:check(*paths) for model,paths in (("office",a.office),("housing",a.housing)) if paths}
    print(json.dumps(out,indent=2,allow_nan=False))
if __name__=="__main__":main()

