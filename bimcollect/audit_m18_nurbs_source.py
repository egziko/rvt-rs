#!/usr/bin/env python3
"""M18 isolated source-profile evaluator. Aggregate only; never publish raw profiles."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.interpolate import BSpline

def need(ok,message):
    if not ok:
        raise ValueError(message)

def read(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def profile_index(rows):
    owners={}
    expected={}
    for r in rows:
        if r["kind"]=="carrier":
            key=r["owner"]
            need(key not in owners or owners[key]==r["sha"],"inconsistent source owner")
            owners[key]=r["sha"]
    for r in rows:
        if r["kind"]!="face":
            continue
        for p in r["profiles"]:
            if p.get("class")!="GNurbSpline":
                continue
            key=(r["owner"],p["index"])
            v={k:x for k,x in p.items() if k!="field"}
            need(key not in expected or expected[key]==v,"inconsistent selected native curve")
            expected[key]=v
    need(all(k[0] in owners for k in expected),"unresolved source owner")
    return expected,owners

def compare_witness(row, profile):
    w=row["witness"]
    d=w["degree"]; k=np.asarray(w["knots"],dtype=np.float64); h=np.asarray(w["homogeneous_control"],dtype=np.float64)
    rng=np.asarray(w["range"],dtype=np.float64)
    need(d==profile["degree"] and len(k)==profile["knot_count"] and len(h)==profile["control_count"],"witness profile shape drift")
    need(h.shape==(len(h),4) and k.ndim==1 and rng.shape==(2,),"malformed source arrays")
    need(np.all(np.isfinite(h)) and np.all(np.isfinite(k)) and np.all(np.isfinite(rng)),"nonfinite source arrays")
    need(len(k)==len(h)+d+1 and np.all(np.diff(k)>=0) and np.all(h[:,3]>0) and k[d]<=rng[0]<rng[1]<=k[len(h)],"inadmissible source knot/range/weight")
    raw_fields=all(name in w for name in ("raw_knots","raw_control_rows","raw_range","raw_degree"))
    if raw_fields:
        rcontrols=w["raw_control_rows"]
        positions=np.asarray([v["m_Point"] for v in rcontrols],dtype=np.float64)
        weights=np.asarray([v["m_w"] for v in rcontrols],dtype=np.float64)
        need(positions.shape==(len(h),3) and weights.shape==(len(h),),"malformed raw control witness")
        h2=np.column_stack((positions*weights[:,None],weights))
        need(w["raw_degree"]==d and np.array_equal(np.asarray(w["raw_knots"]),k)
             and np.array_equal(np.asarray(w["raw_range"]),rng)
             and np.array_equal(h2,h),"raw stored control conversion drift")
    if raw_fields:
        # Independent reconstruction, not simply the Rust-computed homogeneous array.
        h=h2
    required=[float(rng[0]),float(rng[1])]
    for a,b in zip(k[:-1],k[1:]):
        lo=max(float(a),float(rng[0])); hi=min(float(b),float(rng[1]))
        if hi>lo:
            required.extend((lo,hi,lo+(hi-lo)*1e-6,lo+(hi-lo)*0.5,hi-(hi-lo)*1e-6))
    required=np.asarray(sorted(set(required)),dtype=np.float64)
    t=np.asarray([s["t"] for s in w["samples"]],dtype=np.float64)
    need(t.shape==required.shape and np.array_equal(t,required),"incomplete or altered knot-span sample set")
    expected_points=np.asarray([s["point"] for s in w["samples"]],dtype=np.float64)
    expected_derivatives=np.asarray([s["derivative"] for s in w["samples"]],dtype=np.float64)
    need(expected_points.shape==expected_derivatives.shape==(len(t),3),"malformed numeric witness")
    need(np.all(np.isfinite(expected_points)) and np.all(np.isfinite(expected_derivatives)),"nonfinite source samples")
    spl=BSpline(k,h,d,extrapolate=False)
    val=spl(t); deriv=spl(t,nu=1)
    need(np.all(np.isfinite(val)) and np.all(np.isfinite(deriv)) and np.all(val[:,3]>0),"independent evaluator invalid")
    p=val[:,:3]/val[:,3,None]
    v=(deriv[:,:3]-deriv[:,3,None]*p)/val[:,3,None]
    ep=np.linalg.norm(p-expected_points,axis=1)
    ed=np.linalg.norm(v-expected_derivatives,axis=1)
    rel=ed/np.maximum(1.0,np.linalg.norm(v,axis=1))
    # Strict numerical checks are separate from native surface and trim fidelity.
    # Profile derivative units are feet per native parameter (not millimetres).
    ok=bool(np.all(ep<=1e-9) and np.all(rel<=1e-8))
    return {"samples":len(t),"raw_control_reconstruction":raw_fields,
            "max_point_error_mm":float(ep.max(initial=0))*304.8,
            "max_derivative_error_ft_per_parameter":float(ed.max(initial=0)),
            "max_scaled_derivative_error":float(rel.max(initial=0)),"passed":ok}

def pair(base_control, patched_control, trial):
    need(Path(base_control).read_bytes()==Path(patched_control).read_bytes(),"switch-off source control changed")
    prev=read(base_control); rows=read(trial)
    expected,oldowners=profile_index(prev)
    actual,owners=profile_index(rows)
    need(expected==actual and owners==oldowners,"source owner/profile selection drift")
    ws={}
    for r in rows:
        if r["kind"]=="nurbs_witness":
            k=(r["owner"],r["curve_index"])
            need(k not in ws and k in expected and owners[k[0]]==r["owner_sha"],"wrong or duplicate source witness")
            ws[k]=r
    need(set(ws)==set(expected),"missing source profile witness")
    refusals=Counter(); passes=0; raw_count=0; samples=0
    maxima={"max_point_error_mm":0.,"max_derivative_error_ft_per_parameter":0.,"max_scaled_derivative_error":0.}
    for k,r in ws.items():
        if r["witness"] is None:
            need(isinstance(r["error"],str) and r["error"],"missing refusal reason")
            refusals[r["error"]]+=1
            continue
        need(r["error"] is None,"source witness and error coexist")
        out=compare_witness(r,expected[k])
        passes+=out["passed"];raw_count+=out["raw_control_reconstruction"];samples+=out["samples"]
        for name in maxima:
            maxima[name]=max(maxima[name],out[name])
        if not out["passed"]:
            refusals["numeric cross-check threshold"]+=1
    def faces(rs):
        return {(r["root"],r["owner"],r["carrier"],r["face_index"],r["tag"],r["surface"]):r
                for r in rs if r["kind"]=="face"}
    a,b=faces(prev),faces(rows)
    need(a.keys()==b.keys(),"source face selection drift")
    for k in a:
        need(a[k]["profiles"]==b[k]["profiles"],"source face profile pointer drift")
    transitions=Counter()
    for k,f in a.items():
        if any(p.get("class")=="GNurbSpline" for p in f["profiles"]):
            x,y=f["refusal"] is None,b[k]["refusal"] is None
            transitions["nurbs_profile_faces"]+=1
            transitions["nurbs_new_pass"]+=not x and y
            transitions["nurbs_lost_pass"]+=x and not y
            transitions["nurbs_pass_trial"]+=y
        else:
            x,y=f["refusal"] is None,b[k]["refusal"] is None
            transitions["other_new_pass"]+=not x and y
            transitions["other_lost_pass"]+=x and not y
    selections=[r for r in rows if r["kind"]=="selection"]
    return {
        "switch_off_control_sha256":sha(base_control),
        "unique_selected_native_profiles":len(expected),
        "numeric_pass_profiles":passes,"raw_control_reconstruction_profiles":raw_count,
        "evaluated_samples":samples,**maxima,
        "refusals":dict(refusals),"direct_face_transitions":dict(transitions),
        "direct_trial_face_refusals":dict(Counter(f["refusal"] for f in b.values() if f["refusal"] is not None)),
        "source_roots":len(selections),"roots_with_diagnostics":sum(bool(r["diagnostics"]) for r in selections),
        "partial_graphics_primitives":sum(len(r["primitives"]) for r in selections),
        "partial_graphics_triangles":sum(p["triangles"] for r in selections for p in r["primitives"]),
        "actual_ifc_body_replacements":0,
    }

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--office",nargs=3,required=True,metavar=("BASE_ON","PATCHED_CONTROL","LAB_ON"))
    parser.add_argument("--housing",nargs=3,required=True,metavar=("BASE_ON","PATCHED_CONTROL","LAB_ON"))
    args=parser.parse_args()
    print(json.dumps({m:pair(*paths) for m,paths in (("office",args.office),("housing",args.housing))},
                     indent=2,sort_keys=True))

