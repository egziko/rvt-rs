#!/usr/bin/env python3
"""M16: read-only native source localization of exact serialized-zero triangles.

This is an isolated converter trace, not an Autodesk native-reference oracle.
Only actual emitted representative bodies with complete exact M15 witness and
accepted M16S mesh/triangle hashes are attributed. No shape modifications.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

from audit_m15_degenerate import (
    FACE, POINT, NUMBER, INDEX, HEX, triples, micrometers, witness_records,
    point_micrometers_from_feet, cross_is_zero, demand, unbits,
)

BODY = re.compile(rb"^#([0-9]+)=IFCSHAPEREPRESENTATION\(#[0-9]+,'Body','Tessellation',\(#([0-9]+)\)\);\r?\n?$")
ARTIFACTS = ("model.ifc","diagnostics.json","takeoff.json","colors.json")
BINS = ((1e-24,"<1e-24"),(1e-18,"1e-24..<1e-18"),(1e-12,"1e-18..<1e-12"),
        (1e-9,"1e-12..<1e-9"),(1e-6,"1e-9..<1e-6"))

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def point_bits(points):
    return tuple(tuple(struct.pack(">d",v).hex() for v in p) for p in points)

def decode_bits(points):
    demand(isinstance(points,list) and len(points)==3 and all(
        isinstance(p,list) and len(p)==3 and all(isinstance(v,str) and HEX.fullmatch(v.encode("ascii"))
                                                for v in p) for p in points), "invalid trace coordinate bits")
    return tuple(tuple(unbits(v.encode("ascii")) for v in p) for p in points)

def mesh_sha(points,faces):
    h=hashlib.sha256()
    h.update(struct.pack("<Q",len(points)))
    for p in points: h.update(struct.pack("<3d",*p))
    h.update(struct.pack("<Q",len(faces)))
    for f in faces: h.update(struct.pack("<3I",*(i-1 for i in f)))
    return h.hexdigest()

def update_suspect(h,ordinal,face,coords):
    h.update(struct.pack("<Q3I",ordinal,*face))
    for p in coords: h.update(struct.pack("<3d",*p))

def exact_area(points):
    """Exact zero test using integer dyadics, approximate physical area in m²
    only for magnitude bins; the decimal classification is computed elsewhere."""
    ratios=[[v.as_integer_ratio() for v in p] for p in points]
    power=max(d.bit_length()-1 for row in ratios for _,d in row)
    den=1<<power
    a,b,c=[tuple(n*(den//d) for n,d in row) for row in ratios]
    u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
    cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
    if not any(cross): return "zero","zero"
    shift=max(0,max(abs(x).bit_length() for x in cross)-500)
    try:
        area=math.ldexp(math.hypot(*(x>>shift for x in cross))*.5*.3048**2,shift-2*power)
    except OverflowError: return "nonzero","overflow"
    if area==0: return "nonzero","underflow_nonzero"
    for bound,label in BINS:
        if area<bound: return "nonzero",label
    return "nonzero",">=1e-6"

def writer_links(log):
    emitters={}
    fails=Counter();failed_owners=set()
    with log.open("rb") as f:
        for row in f:
            if row.startswith(b"M16E\t"):
                parts=row.rstrip(b"\r\n").split(b"\t")
                demand(len(parts)==4 and parts[3] in (b"direct",b"map_representative"),"invalid M16E row")
                owner,rep=int(parts[1]),int(parts[2])
                demand(owner>=0 and rep>0 and rep not in emitters,"duplicate/bad actual emitter rep")
                emitters[rep]=(owner,parts[3].decode())
            elif row.startswith(b"M16_FAIL\t"):
                parts=row.rstrip(b"\r\n").split(b"\t")
                demand(len(parts)==3,"invalid trace-refusal")
                fails[parts[2].decode()]+=1
                failed_owners.add(int(parts[1]))
    return emitters,fails,failed_owners

def scan_ifc(ifc,log,emitters):
    """Independent exact decimal-zero census and full M15 witness-to-IFC join."""
    links={};used_reps=set();seen=set();witnesses=iter(witness_records(log));pending=next(witnesses,None)
    totals=Counter();expected_faces={};prior=b""
    with ifc.open("rb") as f:
        for row in f:
            rep=BODY.fullmatch(row)
            if rep and int(rep.group(1)) in emitters:
                rid,fid=map(int,rep.groups())
                demand(fid not in links,"two actual emitters for one face set")
                links[fid]=emitters[rid];used_reps.add(rid)
            if row.startswith(b"#") and b"=IFCTRIANGULATEDFACESET(" in row:
                mesh=FACE.fullmatch(row)
                demand(mesh is not None,"unsupported indexed writer form")
                fid,lid=int(mesh.group(1)),int(mesh.group(2))
                points=POINT.fullmatch(prior)
                demand(points and int(points.group(1))==lid and lid+1==fid and fid not in seen,
                       "point-list/face-set identity mismatch")
                seen.add(fid)
                exact=triples(points.group(2),NUMBER,micrometers)
                faces=triples(mesh.group(4),INDEX,int)
                demand(exact and faces and all(1<=i<=len(exact) for face in faces for i in face),"face index out of range")
                suspect=[i for i,face in enumerate(faces) if cross_is_zero(*(exact[j-1] for j in face))]
                totals.update(face_sets=1,triangles=len(faces),exact_zero=len(suspect))
                matched=pending is not None and pending[0]==fid
                demand(bool(suspect)==matched,"missing/extra/misordered M15 witness")
                if matched:
                    wf,wl,wp,wfaces=pending
                    demand((wf,wl)==(fid,lid) and wfaces==faces and len(wp)==len(exact),"M15 full ordered face mismatch")
                    demand(tuple(point_micrometers_from_feet(p) for p in wp)==exact,"M15 coordinates mismatch")
                    h=hashlib.sha256()
                    for i in suspect:
                        face=faces[i]
                        update_suspect(h,i,face,[wp[j-1] for j in face])
                    expected_faces[fid]={"mesh_sha256":mesh_sha(wp,wfaces),"zero_sha256":h.hexdigest(),
                        "zero_count":len(suspect),"vertex_count":len(wp),"triangle_count":len(faces)}
                    totals["suspect_sets"]+=1
                    pending=next(witnesses,None)
            prior=row
    demand(pending is None,"unexpected trailing M15 witness")
    demand(set(emitters)==used_reps,"actual emitter not direct single tessellation Body")
    demand(totals["face_sets"]>0,"no indexed face sets")
    expected={}
    for fid,info in expected_faces.items():
        if fid not in links:
            totals["no_actual_emitter_zero"]+=info["zero_count"]
            continue
        owner,role=links[fid]
        demand(owner not in expected,"multiple suspect representative bodies for one owner")
        expected[owner]={**info,"role":role}
    return expected,totals

def classify_source(row):
    obj,cls=row.get("object_class"),row.get("source_class")
    if obj=="Geometry" and cls not in (None,"unknown") and row.get("source_object") is not None and row.get("face_object") is not None:
        return "Geometry:"+str(cls)
    if obj=="GPolyMesh" and cls not in (None,"unknown") and row.get("source_object") is not None:
        return "GPolyMesh:"+str(cls)
    return "unknown"

def audit_body(body,expect):
    """Strict mesh digest and each ordered suspect ordinal/index/coordinate
    digest; no ordinal-only or mesh-length-only attribution."""
    demand(body.get("mesh_sha256")==expect["mesh_sha256"] and
           body.get("vertex_count")==expect["vertex_count"] and
           body.get("triangle_count")==expect["triangle_count"],"accepted body differs from actual emitted mesh")
    h=hashlib.sha256();count=0;prior=-1;last_tri_end=0;last_vert_end=0;last_primitive=-1
    groups=defaultdict(Counter);totals=Counter()
    demand(type(body.get("part_runs_present")) is bool,"invalid body part-run flag")
    for row in body["rows"]:
        start=row["triangle_start"];length=row["triangle_count"]
        vstart=row["vertex_start"];vlength=row["vertex_count"];primitive=row["primitive"]
        demand(last_primitive<primitive<body["primitive_count"]
               and last_tri_end<=start<start+length<=body["triangle_count"]
               and last_vert_end<=vstart<vstart+vlength<=body["vertex_count"],"invalid overlapping primitive runs")
        last_primitive=primitive;last_tri_end=start+length;last_vert_end=vstart+vlength
        demand((row["part_run"] is not None)==body["part_runs_present"] and
               (row["part_run"] is None or row["part_run"]["triangles"]==length),"material-run extent mismatch")
        cls=classify_source(row)
        group=groups[(body["ifc_type"],cls)]
        totals["suspect_primitives"]+=1
        prior_primitive=-1
        for item in row["suspects"]:
            ordinal=item["triangle"];pord=item["primitive_triangle"];face=item["coord_index"]
            demand(prior<ordinal and start<=ordinal<start+length and pord>prior_primitive
                   and len(face)==3 and all(type(i) is int and vstart<i<=vstart+vlength for i in face),
                   "source suspect outside exact emitted primitive run")
            prior=ordinal;prior_primitive=pord
            local=decode_bits(item["local"]);world=decode_bits(item["world"])
            intrinsic=decode_bits(item["intrinsic"]) if item["intrinsic"] is not None else None
            if item["normals"] is not None: decode_bits(item["normals"])
            demand(cross_is_zero(*(point_micrometers_from_feet(p) for p in local)),"trace row is not an exact STEP zero")
            update_suspect(h,ordinal,face,local);count+=1
            ins,ia=exact_area(intrinsic) if intrinsic is not None else ("unknown","unknown")
            ws,wa=exact_area(world);ls,la=exact_area(local)
            for counter in (totals,group):
                counter["triangles"]+=1
                counter[f"stage:{ins}|{ws}|{ls}"]+=1
                counter[f"intrinsic_area_m2:{ia}"]+=1
                counter[f"world_area_m2:{wa}"]+=1
                counter[f"local_area_m2:{la}"]+=1
                counter["constant_world_normals"]+=bool(row["constant_world_normals"])
                counter["part_run_present"]+=row["part_run"] is not None
                counter["native_class_known"]+=cls!="unknown"
                counter["source_owner_id_present"]+=row["source_owner_id"] is not None
    demand(count==expect["zero_count"] and h.hexdigest()==expect["zero_sha256"],"incomplete or differing M16 suspect sequence")
    return totals,groups

def audit(baseline,trace):
    hashes={a:digest(baseline/a) for a in ARTIFACTS}
    demand(all(digest(trace/a)==sha for a,sha in hashes.items()),"instrumented artifact hash mismatch")
    log=trace/"witness.log"
    emitters,failures,failed_owners=writer_links(log)
    expected,totals=scan_ifc(trace/"model.ifc",log,emitters)
    totals["actual_emitter_count"]=len(emitters)
    seen=set();ambiguous=set();accepted={};groups=defaultdict(Counter)
    with log.open("rb") as f:
        for row in f:
            if not row.startswith(b"M16S\t"): continue
            body=json.loads(row.split(b"\t",1)[1])
            owner=body["entity_index"]
            if owner not in expected:
                totals["unconsumed_saved_body_trace"]+=1
                continue
            if owner in failed_owners:
                continue
            if owner in seen:
                ambiguous.add(owner);accepted.pop(owner,None)
                continue
            seen.add(owner)
            # A changed body is a real source coverage miss rather than a
            # source attribution; hold it, even if triangle counts agree.
            if any(body.get(k)!=expected[owner][k] for k in ("mesh_sha256","vertex_count","triangle_count")):
                totals["changed_body_traces_held"]+=1
                continue
            accepted[owner]=audit_body(body,expected[owner])
    observed=Counter()
    for owner,(counts,group) in accepted.items():
        observed.update(counts)
        totals["attributed_sets"]+=1
        totals[f"attributed_{expected[owner]['role']}_triangles"]+=counts["triangles"]
        for key,vals in group.items(): groups[key].update(vals)
    totals["attributed_triangles"]=observed["triangles"]
    totals["held_unattributed_triangles"]=totals["exact_zero"]-observed["triangles"]
    totals["ambiguous_owner_traces_held"]=len(ambiguous)
    totals["expected_owner_failures_held"]=len(failed_owners & expected.keys())
    totals["held_missing_or_changed_saved_body_zero"]=sum(x["zero_count"] for owner,x in expected.items() if owner not in accepted)
    demand(totals["held_unattributed_triangles"]==totals["no_actual_emitter_zero"]+totals["held_missing_or_changed_saved_body_zero"],"zero accounting mismatch")
    return {"status":"research_only","ifc_modified":False,"artifact_sha256":hashes,
        "coverage":dict(sorted(totals.items())),"trace_failures":dict(sorted(failures.items())),
        "attributed_stage_counts":dict(sorted(observed.items())),
        "source_groups":[{"ifc_type":typ,"native_source_class":cls,"counts":dict(sorted(c.items()))} for (typ,cls),c in sorted(groups.items())],
        "limits":"Intrinsic = decoded/tessellated primitive coordinates before native graphics world transform, not raw authored Revit analytic surface; owner denotes actual emitted representative only. Area bins approximate m², zero exact dyadic."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("trace",type=Path)
    args=p.parse_args()
    print(json.dumps(audit(args.baseline,args.trace),indent=2,sort_keys=True))
if __name__=="__main__":
    try: main()
    except (ValueError,OSError,KeyError,TypeError,struct.error,OverflowError) as e:
        sys.exit(f"M16 source trace refused: {e}")
