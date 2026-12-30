#!/usr/bin/env python3
"""M12 public reference-only component overlap diagnostic, no Boolean volume."""
import argparse
import collections
import json
from pathlib import Path
import sys
import numpy as np
import ifcopenshell
import audit_m12_carrier_shells as carrier

require=carrier.require
samples=carrier.samples
tri_census=carrier.tri_census
MM=carrier.MM
def interior_samples(a,b,threshold=1e-5):
    """Diagnostic only: sampled boundary points of A strictly inside oriented B.

    For an independently edge-closed, consistently oriented tessellation B,
    nonzero integer winding at an A surface sample separated from B's surface
    is evidence that some A boundary enters B. Absence is NOT an intersection
    or disjointness proof; no Boolean union or original analytic-solid claim.
    """
    from mesh_bodies_vs_ifc import distances,triangle_terms
    require(tri_census(b)[0]["single_connected_edge_closed"],"target not edge-closed")
    pts=samples(a)
    lo,hi=b.reshape(-1,3).min(axis=0),b.reshape(-1,3).max(axis=0)
    pts=pts[np.all((pts>=lo)&(pts<=hi),axis=1)]
    n,depth,ambiguous=0,0.,0
    terms=triangle_terms(b)
    for start in range(0,len(pts),32):
        p=pts[start:start+32]
        x,y,z=(b[None,:,i,:]-p[:,None,:] for i in range(3))
        lx,ly,lz=(np.linalg.norm(v,axis=2) for v in (x,y,z))
        dot=lambda u,v: np.einsum("...k,...k->...",u,v)
        numerator=dot(x,np.cross(y,z))
        denominator=lx*ly*lz+dot(x,y)*lz+dot(y,z)*lx+dot(z,x)*ly
        with np.errstate(divide="ignore",invalid="ignore"):
            winding=np.arctan2(numerator,denominator).sum(axis=1)/(2*np.pi)
            d=distances(p[:,None,:],terms).min(axis=1)
        finite=np.isfinite(winding)&np.isfinite(d)
        eligible=finite&(d>threshold)
        inside=eligible&(np.abs(np.abs(winding)-1)<=1e-6)
        unclear=eligible&(np.abs(winding)>1e-6)&~inside
        n+=int(inside.sum()); ambiguous+=int(unclear.sum())
        if inside.any():
            depth=max(depth,float(d[inside].max()))
    return {"a_surface_samples_in_b_bbox":len(pts),"strict_interior_samples":n,
            "max_interior_distance_mm":depth*MM,"ambiguous_nonzero_winding_samples":ambiguous,
            "threshold_mm":threshold*MM}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind",choices=tuple(carrier.PINS),required=True)
    for n in ("repo","rvt","reference","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    sys.path.insert(0,str(a.repo/"tools/re"))
    from ifc_common import site_frame,lost_items
    carrier.site_frame=site_frame;carrier.lost_items=lost_items
    rvt_pin,ref_pin,_=carrier.PINS[a.kind]
    require(carrier.sha(a.rvt)==rvt_pin and carrier.sha(a.reference)==ref_pin,
            "public RVT/reference pin mismatch")
    model=ifcopenshell.open(str(a.reference))
    totals=collections.Counter()
    results=[]
    max_depth=0.0
    for root in sorted(carrier.ROOTS):
        guid,t,parts=carrier.ifc_product(model,root,True)
        counts={k:tri_census(mesh)[0] for k,mesh in parts.items()}
        require(all(x["single_connected_edge_closed"] and x["signed_orientation"]=="positive"
                    for x in counts.values()),"reference item topology refusal")
        totals["individually_closed_connected_items"]+=len(parts)
        rows=carrier.pairs(parts)
        for row in rows:
            totals[row["status"]]+=1
            if row["status"]!="unresolved":continue
            i,j=row["carriers"]
            aa=interior_samples(parts[i],parts[j]);bb=interior_samples(parts[j],parts[i])
            row["interior_sample_evidence"]={"a_into_b":aa,"b_into_a":bb}
            if aa["strict_interior_samples"] or bb["strict_interior_samples"]:
                totals["sampled_interior_penetration_pairs"]+=1
                max_depth=max(max_depth,aa["max_interior_distance_mm"],bb["max_interior_distance_mm"])
            totals["ambiguous_winding_samples"]+=aa["ambiguous_nonzero_winding_samples"]+bb["ambiguous_nonzero_winding_samples"]
        results.append({"root":root,"guid":guid,"reference_items":counts,
                        "combined":tri_census(t)[0],"reference_component_pairs":rows})
    out={"kind":a.kind,"rvt_sha256":rvt_pin,"reference_sha256":ref_pin,
         "roots":len(results),"counts":dict(totals),"max_sample_penetration_mm":max_depth,
         "interior_distance_threshold_mm":1e-5*MM,"review_only":True,
         "not_boolean_or_volume_proof":True,"results":results}
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False);f.write("\n")
    print(json.dumps({k:v for k,v in out.items() if k!="results"},sort_keys=True))
if __name__=="__main__":
    main()
