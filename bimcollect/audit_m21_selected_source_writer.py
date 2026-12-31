#!/usr/bin/env python3
"""Actual M21 selected native source and IFC writer/semantic gates, kernel separate.

Reuses the prior frozen M20 actual source and writer criteria. The independent
kernel winding readback is deliberately excluded and must run separately.
"""
import argparse
import gc
import json
from pathlib import Path
import tempfile
import numpy as np
import audit_m20_native_review as a


def verify_candidate_without_kernel(args, meshes, witness, tags, metrics):
    ref=a.gate.ref;sem=a.gate.sem
    roots=set(meshes)
    a.require(all(metrics[t]["accepted_for_visual_review_only"] for t in roots),
              "native source mesh failed independent native leaf score")
    tagged={tags[t]:t for t in roots}
    cm=ref.wc.ifc.open(str(args.candidate/"model.ifc"));cf=ref.site_frame(cm)
    written=[];mappings=[]
    for t,groups in meshes.items():
        p=ref.product(cm,t,tags[t])
        d,fact=a.candidate_body(cm,p,cf,tagged,witness)
        src=np.concatenate(list(groups.values()))
        correspond=ref.oriented_subset(d,src,ref.wc.WRITER_CORNER_MM)
        a.require(correspond["left_unmatched"]==correspond["right_unmatched"]==0,
                  f"actual mapped/direct serialization differs from source at selected tag {t}")
        written.append({"root":t,"writer_oriented_bijection":correspond,
                        "mapped_body_witness":fact})
        mappings.append(fact)
        print("actual writer triangle bijection",t,correspond["matched"],file=__import__("sys").stderr,flush=True)
    del cm;gc.collect()
    old_inspect=sem.inspect_body;old_review=sem.REVIEW;old_policy=sem.POLICY
    def mapped_aware_inspect(model,scope_tags,before):
        if before:return old_inspect(model,scope_tags,before)
        a.require(scope_tags=={t:tags[t] for t in roots},"unexpected semantic candidate Body scope")
        frame=ref.site_frame(model)
        counts={}
        for t,guid in scope_tags.items():
            _,f=a.candidate_body(model,ref.product(model,t,guid),frame,tagged,witness)
            counts[t]=f["serialized_triangles"]
        return counts
    sem.REVIEW=args.review_marker;sem.POLICY=args.review_policy
    sem.inspect_body=mapped_aware_inspect
    try:
        with tempfile.TemporaryDirectory() as tmp:
            nd=Path(tmp)/"native-witness.json"
            nd.write_text(json.dumps(witness))
            result={"semantic_gate":sem.audit(args.model,args.rvt,args.reference,args.baseline,args.candidate,roots,nd)}
    finally:
        sem.inspect_body=old_inspect;sem.REVIEW=old_review;sem.POLICY=old_policy
    result.update(writer_gate=written,ifc_candidate_compared=True,
                  kernel_independently_verified_by_this_audit=False,
                  actual_mapped_occurrences=sum(r["mapped"] for r in mappings),
                  actual_direct_occurrences=sum(not r["mapped"] for r in mappings),
                  all_actual_map_users_same_native_symbol_selected_scope=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--model",choices=a.PINS,required=True)
    for k in ("rvt","reference","prior-baseline","baseline","scope","source","native-control","ruled-chord-proof","candidate","candidate-binary","probe-binary","source-report","bvh"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--review-marker",default=a.REVIEW)
    p.add_argument("--review-policy",default=a.POLICY)
    args=p.parse_args()
    a.verify_candidate_native=verify_candidate_without_kernel
    result=a.run(args)
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))


if __name__=="__main__":main()
