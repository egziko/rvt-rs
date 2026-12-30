#!/usr/bin/env python3
"""Exact actual IFC A/B gate for signature-pinned M16 cylinder research switch.

Does not create or edit geometry. Requires explicit public source RVT hash,
baseline and exact M16 witness, direct native probe, candidate conversion and
candidate log. All other IFC rows and all three sidecars must remain identical.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
from itertools import zip_longest
import json
from pathlib import Path
import struct
import sys

from audit_m15_degenerate import FACE, POINT, NUMBER, INDEX, triples, micrometers, cross_is_zero, demand
from audit_m16_native_grid import audit as audit_grid
from audit_m16_native_source import BODY, writer_links, ARTIFACTS, digest


def signature(p):
    h=hashlib.sha256(b"M16CYL1\0")
    for k in ("vertices","normals"):
        rows=p[k];h.update(struct.pack("<Q",len(rows)))
        for row in rows:
            for x in row:h.update(bytes.fromhex(x)[::-1])
    t=p["triangles"];h.update(struct.pack("<Q",len(t)))
    for row in t:
        for i in row:h.update(struct.pack("<I",i))
    return h.hexdigest()


def probe_faces(path):
    found={}
    for line in path.read_text().splitlines():
        p=json.loads(line)
        if p.get("kind")!="face":continue
        k=p["source_owner_id"],p["face_object"]
        demand(k not in found,"ambiguous source probe")
        found[k]=p
    demand(found,"no source probe faces")
    return found


def plan(probes,trace):
    aliases={};removed=set();matched=set();owners=set();allowed=set()
    with trace.open() as stream:
        for line in stream:
            if not line.startswith("M16S\t"):continue
            body=json.loads(line[5:])
            for row in body["rows"]:
                k=(row["source_owner_id"] if row["source_owner_id"] is not None else body["element_id"],row["face_object"])
                if k not in probes:continue
                demand(k not in matched,"ambiguous accepted primitive occurrence")
                matched.add(k);owners.add(body["entity_index"])
                p=probes[k];r=p["replay"];n,m=len(r["u"]),len(r["v"]);xyz=p["vertices"];ori=r["u_origins_regular_trim"]
                pairs=[]
                for i in range(1,n-2):
                    if sorted((ori[i],ori[i+1]))!=[[False,True],[True,False]]:continue
                    if not all(xyz[j*n+i]==xyz[j*n+i+1] for j in range(m)):continue
                    pairs.append((i,i if ori[i]==[True,False] else i+1,i+1 if ori[i]==[True,False] else i))
                demand(len(pairs)==1,"ambiguous review pair")
                stripe,regular,anchor=pairs[0]
                zero={row["triangle_start"]+2*(j*(n-1)+stripe)+v for j in range(m-1) for v in (0,1)}
                demand(zero=={q["triangle"] for q in row["suspects"]} and not (zero&removed),
                       "unexpected source ordinal deletion")
                removed.update(zero)
                for j in range(m):
                    a=row["vertex_start"]+j*n+regular+1
                    b=row["vertex_start"]+j*n+anchor+1
                    demand(a not in aliases,"aliased source vertex already planned")
                    aliases[a]=b
                allowed.add((p["face_object"],signature(p),row["triangle_count"],row["triangle_count"]-len(zero),len(zero)))
    demand(matched==probes.keys() and len(owners)==1,"not one uniquely selected emitted body")
    return owners.pop(),removed,aliases,allowed


def compare_logs(log,allowed):
    events=Counter()
    with log.open() as f:
        for line in f:
            if not line.startswith("M16GRID\t"):continue
            parts=line.rstrip("\r\n").split("\t")
            demand(len(parts)==6,"unexpected research event")
            _,fi,sha,before,after,removed=parts
            event=(int(fi),sha,int(before),int(after),int(removed))
            demand(event in allowed,"unexpected source face lab invocation")
            events[event]+=1
    demand(events.keys()==allowed,"missing source signature lab event")
    return {"signature_event_types":len(events),"actual_source_decode_invocations":sum(events.values()),
            "all_allowed_signatures_seen":True}


def compare_rows(before,after,rep,removed,aliases):
    fid=None;point_row=None;old_mesh=None;new_mesh=None;differences=0
    prev=b""
    with before.open("rb") as a,after.open("rb") as b:
        for old,new in zip_longest(a,b):
            demand(old is not None and new is not None,"IFC line count changed")
            r=BODY.fullmatch(old)
            if r and int(r.group(1))==rep:
                demand(fid is None,"ambiguous body representation")
                fid=int(r.group(2))
            if old!=new:
                differences+=1
                demand(differences==1,"multiple IFC text rows changed")
                om,nm=FACE.fullmatch(old),FACE.fullmatch(new)
                demand(om and nm and om.groups()[:3]==nm.groups()[:3],
                       "change outside supported exact face-set indices")
                p=POINT.fullmatch(prev)
                demand(p and p.group(1)==om.group(2),"point list mismatch")
                point_row=bytes(prev);old_mesh=om;new_mesh=nm
            prev=old
    demand(differences==1 and old_mesh and new_mesh and fid==int(old_mesh.group(1)),
           "changed tessellation not the selected direct Body")
    p=POINT.fullmatch(point_row)
    points=triples(p.group(2),NUMBER,micrometers)
    old_faces=triples(old_mesh.group(4),INDEX,int)
    new_faces=triples(new_mesh.group(4),INDEX,int)
    demand(all(0<=i<len(old_faces) for i in removed),"source deletion ordinal out of range")
    demand(all(1<=i<=len(points) for t in old_faces for i in t),"baseline index range")
    demand(all(1<=i<=len(points) for t in new_faces for i in t),"candidate index range")
    demand(all(cross_is_zero(*(points[v-1] for v in old_faces[i])) for i in removed),
           "removed face was nonzero in actual serialized IFC")
    expected=tuple(tuple(aliases.get(v,v) for v in t) for i,t in enumerate(old_faces) if i not in removed)
    demand(expected==new_faces,"candidate index sequence differs from exact source-plan prediction")
    demand(tuple(tuple(points[v-1] for v in t) for i,t in enumerate(old_faces) if i not in removed)==
           tuple(tuple(points[v-1] for v in t) for t in new_faces),
           "ordered surviving actual IFC coordinates changed")
    oz=sum(cross_is_zero(*(points[v-1] for v in t)) for t in old_faces)
    nz=sum(cross_is_zero(*(points[v-1] for v in t)) for t in new_faces)
    demand(oz-nz==len(removed),"unexpected serialized degenerate count change")
    return fid,{"changed_ifc_lines":differences,"selected_before_triangles":len(old_faces),
                "selected_after_triangles":len(new_faces),"selected_before_exact_zero":oz,
                "selected_after_exact_zero":nz,"removed_zero_triangles":len(removed),
                "exact_predicted_redirected_index_sequence":True,"every_other_ifc_line_byte_exact":True}


def verify_owner(candidate,fid,rep):
    import ifcopenshell
    model=ifcopenshell.open(str(candidate))
    mesh=model.by_id(fid)
    inv=[x for x in model.get_inverse(mesh)]
    shapes=[x for x in inv if x.is_a("IfcShapeRepresentation")]
    styles=[x for x in inv if x.is_a("IfcStyledItem")]
    demand(len(shapes)==1 and len(inv)==len(shapes)+len(styles)
           and shapes[0].id()==rep and shapes[0].RepresentationIdentifier=="Body",
           "unsupported face-set inverse or nonunique Body")
    reps=list(model.get_inverse(shapes[0]))
    demand(len(reps)==1 and reps[0].is_a("IfcProductDefinitionShape"),"not unique direct product shape")
    owners=list(model.get_inverse(reps[0]))
    demand(len(owners)==1 and owners[0].is_a("IfcRailing"),"not uniquely owned direct railing")
    material=[x for x in model.get_inverse(owners[0]) if x.is_a("IfcRelAssociatesMaterial")]
    return {"unique_direct_ifc_railing_body":True,"styled_item_count":len(styles),
            "material_association_count":len(material),"ifcopenshell_version":ifcopenshell.version}


def audit(source,source_sha,baseline,witness,probe,candidate,candidate_log):
    demand(digest(source)==source_sha,"public source RVT pin mismatch")
    bh={n:digest(baseline/n) for n in ARTIFACTS}
    demand(all(digest(witness/n)==h for n,h in bh.items()),"baseline/witness artifact mismatch")
    sidecars={n:digest(candidate/n) for n in ARTIFACTS if n!="model.ifc"}
    demand(all(bh[n]==h for n,h in sidecars.items()),"candidate quantity/diagnostic/color artifact drift")
    reviewed=audit_grid(probe,witness/"witness.log")
    probes=probe_faces(probe)
    owner,removed,aliases,allowed=plan(probes,witness/"witness.log")
    demand(len(removed)==reviewed["review_removed_zero_triangles"],"source audit removal count mismatch")
    events=compare_logs(candidate_log,allowed)
    emitters,failures,failed_owners=writer_links(witness/"witness.log")
    reps=[r for r,(e,role) in emitters.items() if e==owner and role=="direct"]
    demand(len(reps)==1 and owner not in failed_owners,"missing unique actual emitter")
    fid,summary=compare_rows(baseline/"model.ifc",candidate/"model.ifc",reps[0],removed,aliases)
    ownership=verify_owner(candidate/"model.ifc",fid,reps[0])
    return {"status":"exact pinned actual IFC laboratory output gate","public_source_rvt_sha256":source_sha,
            "baseline_artifact_sha256":bh,"candidate_ifc_sha256":digest(candidate/"model.ifc"),
            "candidate_sidecar_sha256":sidecars,"all_three_sidecar_artifacts_byte_exact":True,
            "native_signature_events":events,**summary,**ownership,
            "production_default_changed":False,"native_geometry_accuracy_certified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("source_sha")
    p.add_argument("baseline",type=Path);p.add_argument("witness",type=Path);p.add_argument("probe",type=Path)
    p.add_argument("candidate",type=Path);p.add_argument("candidate_log",type=Path)
    a=p.parse_args()
    try:print(json.dumps(audit(a.source,a.source_sha,a.baseline,a.witness,a.probe,a.candidate,a.candidate_log),indent=2,sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError) as exc:sys.exit(f"M16 actual IFC lab refused: {exc}")


if __name__=="__main__":main()
