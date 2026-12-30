#!/usr/bin/env python3
"""M14 source-only bridge to the bounded Rust generator-conformance audit.

Consume actual local NDJSON from the pinned M13 native probe. No IFC input,
output, native adjacency claim, solid qualification, or Qto admission.
Only aggregate findings are printed: never model/owner IDs or coordinates.
"""
from __future__ import annotations
import argparse
import collections
import itertools
import json
import math
from pathlib import Path
import struct
import subprocess
import numpy as np

EPS = 1e-8  # ft; exact source node/placed witness budget, not a model tolerance
MAX_ROOTS = 64
MAX_ROWS = 250_000
MAX_BYTES = 512 * 1024 * 1024
MAX_CARRIER_TRIANGLES = 100_000
MAX_GRID_KNOTS = 512
PERMUTATIONS = tuple(itertools.permutations(range(3)))

def vector(value, n):
    a = np.asarray(value, dtype=float)
    if a.shape != (n,) or not np.isfinite(a).all():
        raise ValueError("bad vector")
    return a

def mesh(row):
    vs = np.asarray(row["vertices"], dtype=float)
    raw = row["triangles"]
    if (vs.ndim != 2 or vs.shape[1:] != (3,) or not len(vs) or
            not np.isfinite(vs).all() or not isinstance(raw, list) or
            not 1 <= len(raw) <= MAX_CARRIER_TRIANGLES or
            any(not isinstance(t,list) or len(t)!=3 or
                any(type(i) is not int or i<0 or i>=len(vs) for i in t) for t in raw)):
        raise ValueError("bad mesh")
    return vs[np.asarray(raw, dtype=np.int64)]

def transform(row):
    a = np.asarray(row["world_transform"], dtype=float)
    if (a.shape != (4,4) or not np.isfinite(a).all() or
            row.get("transform_finite") is not True or
            not np.array_equal(a[3], [0.,0.,0.,1.]) or
            not np.allclose(a[:3,:3].T @ a[:3,:3], np.eye(3), atol=1e-9, rtol=0)):
        raise ValueError("nonrigid transform")
    return a

def placed(tris, tf):
    return tris @ tf[:3,:3].T + tf[:3,3]

def coherent_local(local, actual, tf):
    # Face parts and emitted primitives must be the same source triangle
    # sequence after placement, allowing vertex permutations within each
    # triangle. Do not infer a native face match from arbitrary nearby meshes.
    a = placed(local, tf)
    if a.shape != actual.shape:
        return False
    matches = np.zeros(len(a),dtype=bool)
    for order in PERMUTATIONS:
        delta = np.linalg.norm(a[:,order,:] - actual, axis=2)
        matches |= (delta.max(axis=1) <= EPS)
    return bool(matches.all())

def strict_arc(report):
    expected_sizes = {"center":3,"x":3,"y":3,"angle":2,"radius":1}
    if (report.get("null_side") not in (1,2) or report.get("pointer_hex")!="00000000"
            or not 0 <= float(report["max_formula_disagreement_feet"]) <= EPS):
        raise ValueError("bad raw pointer/point witness")
    point = vector(report["point"],3)
    if tuple(point) != struct.unpack("<ddd", bytes.fromhex(report["point_hex"])):
        raise ValueError("raw point mismatch")
    start, end = report["partner_start"], report["partner_end"]
    if type(start) is not int or type(end) is not int or start>=end:
        raise ValueError("arc extent")
    arc = {}
    # This M14 scope refuses ambiguous encoded arc occurrences even when
    # the earlier native probe reports them clearly as nonunique.
    for name,n in expected_sizes.items():
        f=report["arc_bytes"][name]
        offsets=f["body_offsets"]
        if (len(offsets)!=1 or type(offsets[0]) is not int or
                not start<=offsets[0]<=end-8*n):
            raise ValueError("nonunique/unbounded raw arc field")
        arc[name]=vector(f["values"],n)
    x,y=arc["x"],arc["y"]
    if (abs(np.linalg.norm(x)-1)>1e-9 or abs(np.linalg.norm(y)-1)>1e-9
            or abs(np.dot(x,y))>1e-9 or arc["radius"][0]<=0
            or not 0<arc["angle"][1]-arc["angle"][0]<=2*math.pi+1e-9):
        raise ValueError("bad raw arc")
    return point,arc

def independent_strip(report):
    point,arc = strict_arc(report)
    u,v=report["u"],report["v"]
    if (v!=[0.,1.] or not 2<=len(u)<=MAX_GRID_KNOTS or u[0]!=0. or u[-1]!=1.
            or not all(math.isfinite(t) for t in u)
            or any(b<=a for a,b in zip(u,u[1:]))):
        raise ValueError("not one rectangular generator span")
    nodes=[]
    for k in u:
        angle=arc["angle"][0]+k*(arc["angle"][1]-arc["angle"][0])
        ap=arc["center"]+arc["radius"][0]*(math.cos(angle)*arc["x"]+math.sin(angle)*arc["y"])
        nodes.extend([point,ap] if report["null_side"]==1 else [ap,point])
    native=report["independent_nodes"]
    if len(native)!=len(nodes):
        raise ValueError("incomplete independent nodes")
    for i,(row,p) in enumerate(zip(native,nodes)):
        if row["uv"] != [u[i//2],v[i%2]] or np.linalg.norm(vector(row["xyz"],3)-p)>EPS:
            raise ValueError("independent native node mismatch")
    # Return unique intended vertices (one apex and the angular knots);
    # every actual facet must assign uniquely to these fixed source nodes.
    pole=0 if report["null_side"]==1 else 1
    return np.array([point, *nodes[1-pole::2]], dtype=float)

def strip_coverage(nodes, tris):
    if len(tris)!=len(nodes)-2:
        return False
    assigned=[]
    for t in tris:
        keys=[]
        for p in t:
            hits=np.flatnonzero(np.linalg.norm(nodes-p,axis=1)<=EPS)
            if len(hits)!=1:
                return False
            keys.append(int(hits[0]))
        if len(set(keys))!=3:
            return False
        assigned.append(tuple(sorted(keys)))
    return sorted(assigned)==[(0,k,k+1) for k in range(1,len(nodes)-1)]

def exact_owner(row,root):
    return (row.get("class")=="Geometry" and row.get("owner_status")=="complete_bounded_graph"
            and row.get("owner_identity",{}).get("element_id")==row.get("source_owner")
            and row.get("root")==root and row.get("hidden") is False and row.get("filtered") is False)

def noncollapsed_analytic(a):
    if a.get("surface_class")!="RuledSurf":
        return False
    tokens=[a.get("surface_fields",{}).get("m_pProfileCurve"+str(k),{}).get("pointer_token")
            for k in (1,2)]
    return all(type(t) is int and 0<t<=0xffffffff for t in tokens)

def read_probe(path):
    if path.stat().st_size>MAX_BYTES:
        raise ValueError("probe exceeds byte budget")
    roots=collections.defaultdict(list);release=None
    with path.open(encoding="utf8") as f:
        for i,line in enumerate(f):
            if i>=MAX_ROWS: raise ValueError("probe exceeds row budget")
            r=json.loads(line)
            if r.get("kind")=="release":
                if release is not None: raise ValueError("duplicate release")
                release=r
            else:
                root=r.get("root")
                if type(root) is not int or root<=0: raise ValueError("invalid root")
                roots[root].append(r)
                if len(roots)>MAX_ROOTS: raise ValueError("root budget")
    if release is None or not roots:
        raise ValueError("missing native probe records")
    return roots

def inputs(rows,root,stats=None):
    if stats is None:
        stats=collections.Counter()
    selected=[r for r in rows if r["kind"]=="selection"]
    if (len(selected)!=1 or selected[0].get("status")!="complete_bounded_graph"
            or selected[0].get("diagnostic") or selected[0].get("traversal_diagnostics")
            or selected[0].get("identity",{}).get("element_id")!=root):
        raise ValueError("incomplete current native root")
    carriers=collections.defaultdict(list); meshes=collections.defaultdict(list)
    analytic=collections.defaultdict(list);local=collections.defaultdict(list)
    collapsed=collections.defaultdict(list)
    for r in rows:
        kind=r["kind"]
        if kind=="carrier":carriers[(r["source_owner"],r["object_index"])].append(r)
        elif kind in ("ordinary_mesh","analytic_face","local_face","collapsed_profile"):
            k=(r["source_owner"],r["carrier_index"],r["face_tag"])
            {"ordinary_mesh":meshes,"analytic_face":analytic,"local_face":local,
             "collapsed_profile":collapsed}[kind][k].append(r)
    grouped=collections.defaultdict(list)
    for k,v in meshes.items():
        grouped[k[:2]].append((k,v))
    for k,parts in grouped.items():
        stats["observed_carriers"]+=1
        occurrences=carriers[k]
        if len(occurrences)!=1 or not exact_owner(occurrences[0],root):
            stats["refused_occurrence"]+=1
            continue
        try:
            tf=transform(occurrences[0])
        except (KeyError,ValueError,TypeError):
            stats["refused_transform"]+=1
            continue
        stats["rigid_current_carriers"]+=1
        result=[];total=0;roles=collections.Counter()
        for face,(fk,rs) in enumerate(parts):
            # A face with multiple ordinary or analytic/local parts is never
            # eligible for seam proof, but all its triangles are still included
            # as Other to measure carrier topology and reject competing edges.
            tris=np.concatenate([mesh(r) for r in rs])
            total+=len(tris)
            if total>MAX_CARRIER_TRIANGLES:
                raise ValueError("carrier triangle budget")
            role="o";aa,ll,cc=analytic[fk],local[fk],collapsed[fk]
            if cc: stats["observed_collapsed_source_faces"]+=1
            if len(rs)==len(aa)==len(ll)==1:
                a,l=aa[0],ll[0]
                try:
                    native=mesh(l["mesh"])
                    same_source=(a["face_index"]==l["face_index"] and
                                 coherent_local(native,tris,tf))
                    if same_source and len(cc)==1 and cc[0].get("report") is not None and not cc[0].get("refusal"):
                        if cc[0]["face_index"]==a["face_index"] and a["surface_class"]=="RuledSurf":
                            nodes=independent_strip(cc[0]["report"])
                            if (strip_coverage(nodes,native) and
                                    strip_coverage(nodes@tf[:3,:3].T+tf[:3,3],tris)):
                                role="c"
                    elif same_source and not cc and noncollapsed_analytic(a):
                        role="n"
                except (KeyError,ValueError,TypeError,OverflowError,struct.error):
                    role="o"
            if cc and role!="c":stats["refused_collapsed_source_faces"]+=1
            if role=="c":stats["verified_collapsed_source_faces"]+=1
            if role=="n":stats["verified_neighbor_source_faces"]+=1
            roles[role]+=len(tris)
            result.append((role,face,tris))
        stats["carriers_with_verified_collapsed"]+=bool(roles["c"])
        stats["carriers_with_verified_neighbor"]+=bool(roles["n"])
        if roles["c"] and roles["n"]:
            stats["carriers_with_both_roles"]+=1
            yield result

def protocol(parts):
    rows=["m14-generator-conformance-v1 units=ft"]
    for role,face,tris in parts:
        for t in tris:
            # Exact round-trip decimal representation, no coordinate rounding.
            rows.append(f"{role} {face} "+" ".join(format(float(x),".17g") for x in t.reshape(9)))
    return "\n".join(rows)+"\n"

def run(path,binary):
    roots=read_probe(path)
    attempted=accepted=unchanged=seams=segments=0
    totals=collections.Counter();refused=collections.Counter();source=collections.Counter()
    max_perp=max_area=0.
    for root,rows in roots.items():
        for parts in inputs(rows,root,source):
            attempted+=1
            result=subprocess.run([str(binary.resolve())],input=protocol(parts),text=True,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=True)
            r=json.loads(result.stdout)
            if r["status"]=="refused":
                refused[r["reason"]]+=1;continue
            if r["status"] not in ("accepted_research_only","unchanged"): raise ValueError("unknown Rust result")
            if r["status"]=="unchanged":
                unchanged+=1;continue
            accepted+=1;seams+=r["seams"];segments+=r["segments"]
            if r["new_bad_edges"]!=0:raise ValueError("unexpected new bad edge")
            for key in ("triangles_before","triangles_after","bad_before","bad_after","duplicates_before","duplicates_after"):
                totals[key]+=r[key]
            max_perp=max(max_perp,r["max_perp_ft"]*304.8)
            max_area=max(max_area,r["max_area_relative_error"])
    print(json.dumps({"roots":len(roots),"attempted_carriers":attempted,"changed_carriers":accepted,
        "unchanged_carriers":unchanged,"refusals":dict(refused),"source_eligibility":dict(source),"conformed_generator_edges":seams,
        "subsegments":segments,"changed_carrier_totals":dict(totals),
        "max_collinearity_error_mm":max_perp,"max_relative_split_area_error":max_area,
        "claim":"source-only geometric chain; no native adjacency, complete solid, or quantities"}, sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("probe",type=Path);p.add_argument("kernel",type=Path)
    a=p.parse_args();run(a.probe,a.kernel)

