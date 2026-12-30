#!/usr/bin/env python3
"""Read-only magnitude and edge support of six-decimal zero-area mesh faces.

Uses exact dyadic coordinates from the prewriter witness (not raw RVT normals
or authored face identity) and exact integer micrometres from IFC STEP. No
IFC rewriting, topology repair, mapping expansion, or quantity promotion.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

from audit_m15_degenerate import (
    POINT, FACE, NUMBER, INDEX, triples, micrometers, witness_records,
    demand, point_micrometers_from_feet, cross_is_zero,
)
from audit_m15_precision import ARTIFACTS, digest
from rvt_ifc_quality import body_source

FT = Fraction(381, 1250) # exact international foot in metres
AREA_CUTS = (1e-24, 1e-21, 1e-18, 1e-15, 1e-12, 1e-9, 1e-6, 1e-3, 1.0)
LENGTH_CUTS = (1e-15, 1e-12, 1e-9, 1e-6, 1e-3, 1.0, 10.0)


def dyadic_grid(points):
    """All source components on the same exact power-of-two denominator."""
    ratios = [tuple(v.as_integer_ratio() for v in p) for p in points]
    den = max(d for row in ratios for _, d in row)
    return [tuple(n * (den // d) for n,d in row) for row in ratios], den


def cross(a,b,c):
    x,y,z = (b[i]-a[i] for i in range(3))
    u,v,w = (c[i]-a[i] for i in range(3))
    return (y*w-z*v, z*u-x*w, x*v-y*u)


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def norm_scaled(coord, den, factor=1.0):
    return math.hypot(*(v/den for v in coord))*factor


def length(a,b,den,scale=1.0):
    return norm_scaled(tuple(x-y for x,y in zip(a,b)),den,scale)


def histogram(values, cuts):
    out = Counter()
    for v in values:
        if not v:
            out["exact_zero_or_float_underflow"] += 1
            continue
        # Magnitudes are approximate Euclidean norms of exact integer crosses;
        # bucket edges themselves are floating-point, never a repair criterion.
        for i,c in enumerate(cuts):
            if v < c:
                out[f"lt_{c:g}" if i==0 else f"ge_{cuts[i-1]:g}_lt_{c:g}"] += 1
                break
        else:
            out[f"ge_{cuts[-1]:g}"] += 1
    return dict(sorted(out.items()))


def numeric(values, cuts=None):
    return {"count":len(values), "min":min(values) if values else None,
            "max":max(values) if values else None, "sum":math.fsum(values),
            **({"histogram":histogram(values,cuts)} if cuts else {})}


def edgekeys(p):
    """Canonical edge and winding, with exact coordinate loops omitted."""
    return [((min(a,b),max(a,b)), 1 if a<b else -1)
            for a,b in zip(p,p[1:]+p[:1]) if a!=b]


def normal_relation(src, metric):
    d=dot(src,metric)
    if d>0:
        return "acute"
    if d<0:
        return "obtuse"
    return "orthogonal"


def rational(v):
    return {"exact_fraction":str(v), "approximate":float(v)}


def mesh_stats(source, exact, faces):
    demand(source and faces and len(source)==len(exact), "invalid witness sizes")
    demand([point_micrometers_from_feet(p) for p in source]==list(exact),
           "witness fails exact six-decimal coordinate roundtrip")
    demand(all(len(f)==3 and all(type(i) is int and 1<=i<=len(source) for i in f)
               for f in faces), "out-of-range face")
    src,sd=dyadic_grid(source)
    # Binary multiplication is part of the actual converter writer.
    met,md=dyadic_grid([tuple(v*0.3048 for v in p) for p in source])
    sd2,md2=sd*sd,md*md
    scale=float(FT)
    sa,ma,da=[],[],[]
    lost_sa,lost_ma,lost_h,lost_l,lost_short=[],[],[],[],[]
    lost_abs_diff=[]
    counts=Counter()
    sl1=ml1=stetra=mtetra=0
    lost=[]
    # Candidate edge sets allow bounded survivor matching without a full
    # per-set edge graph of every surviving face.
    candidate_keys=[set(),set(),set()] # index, source dyadic, STEP grid
    survivors=[defaultdict(Counter),defaultdict(Counter),defaultdict(Counter)]
    all_src_nonzero=[]
    for face in faces:
        index=tuple(i-1 for i in face)
        a,b,c = tuple(src[i] for i in index)
        m=tuple(met[i] for i in index)
        q=tuple(exact[i] for i in index)
        sr=cross(a,b,c)
        mr=cross(*m)
        qr=cross(*q)
        sz,mz,qz=not any(sr),not any(mr),not any(qr)
        all_src_nonzero.append((not sz,not qz))
        sva=norm_scaled(sr,sd2,scale**2/2)
        mva=norm_scaled(mr,md2,0.5)
        qva=norm_scaled(qr,10**12,0.5)
        sa.append(sva); ma.append(mva); da.append(qva)
        counts["faces"]+=1
        if not qz:
            if sz:
                counts["source_zero_serialized_nonzero"]+=1
            continue
        counts["exact_step_zero"]+=1
        if len(set(q))<3:
            counts["step_coordinate_collapse"]+=1
        else:
            counts["step_distinct_collinear"]+=1
        if sz:
            counts["prewriter_exact_zero"]+=1
        elif mz:
            counts["metric_multiplication_collapse"]+=1
        else:
            counts["serialization_collapse"]+=1
            counts["metric_normal_"+normal_relation(sr,mr)] += 1
        if sz:
            continue
        lost_sa.append(sva); lost_ma.append(mva); lost_abs_diff.append(abs(sva-mva))
        edges=[length(x,y,sd,scale) for x,y in ((a,b),(b,c),(c,a))]
        largest=max(edges)
        demand(largest>0,"nonzero face with unrepresentable edge")
        lost_l.append(largest); lost_short.append(min(edges))
        lost_h.append(2*sva/largest)
        # Exact upper bound sqrt(x²+y²+z²) <= |x|+|y|+|z|.
        sl1+=sum(abs(x) for x in sr)
        ml1+=sum(abs(x) for x in mr)
        # For one local fixed origin per set, only algebraic triangle tetra
        # terms; not a closed-solid or physical volume measurement.
        stetra+=abs(dot(tuple(x-y for x,y in zip(a,src[0])),sr))
        mtetra+=abs(dot(tuple(x-y for x,y in zip(m[0],met[0])),mr))
        edges_by_kind=[edgekeys(index),edgekeys((a,b,c)),edgekeys(q)]
        lost.append(edges_by_kind)
        for keys,es in zip(candidate_keys,edges_by_kind):
            keys.update(k for k,_ in es)
    demand(counts["exact_step_zero"]>0, "unexpected witness for nondegenerate mesh")
    if lost:
        for face,(source_nonzero,serialized_nonzero) in zip(faces,all_src_nonzero):
            if not (source_nonzero and serialized_nonzero):
                continue
            idx=tuple(i-1 for i in face)
            for keys,edge_map,coords in zip(candidate_keys,survivors,
                                              (idx,tuple(src[i] for i in idx),tuple(exact[i] for i in idx))):
                for key,sign in edgekeys(coords):
                    if key in keys:
                        edge_map[key][sign]+=1
        for edges_by_kind in lost:
            for prefix,edges,edge_map in zip(("index","dyadic_position","step_position"),edges_by_kind,survivors):
                support=[bool(edge_map.get(k)) for k,_ in edges]
                opposite=[edge_map.get(k,{}).get(-sign,0)>0 for k,sign in edges]
                counts[prefix+"_edge_occurrences"]+=len(edges)
                counts[prefix+"_survivor_supported_edge_occurrences"]+=sum(support)
                counts[prefix+"_opposite_winding_supported_edge_occurrences"]+=sum(opposite)
                counts[prefix+"_faces_any_surviving_support"]+=any(support)
                counts[prefix+"_faces_all_surviving_support"]+=bool(edges) and all(support)
                counts[prefix+"_faces_any_opposite_winding_support"]+=any(opposite)
    source_total=math.fsum(sa); metric_total=math.fsum(ma); step_total=math.fsum(da)
    measures={
        "source_nonzero_step_zero_area_m2":numeric(lost_sa,AREA_CUTS),
        "binary_metric_corresponding_area_m2":numeric(lost_ma,AREA_CUTS),
        "source_metric_absolute_area_difference_m2":numeric(lost_abs_diff,AREA_CUTS),
        "longest_edge_m":numeric(lost_l,LENGTH_CUTS),
        "shortest_edge_m":numeric(lost_short,LENGTH_CUTS),
        "altitude_to_longest_edge_m":numeric(lost_h,LENGTH_CUTS),
        "all_witness_source_facet_area_m2":source_total,
        "all_witness_binary_metric_facet_area_m2":metric_total,
        "all_witness_step_facet_area_m2":step_total,
    }
    bounds={
        "lost_source_facet_area_l1_upper_m2":Fraction(sl1,2*sd2)*FT**2,
        "lost_binary_metric_facet_area_l1_upper_m2":Fraction(ml1,2*md2),
        "sum_abs_lost_source_local_tetra_terms_m3":Fraction(stetra,6*sd**3)*FT**3,
        "sum_abs_lost_binary_metric_local_tetra_terms_m3":Fraction(mtetra,6*md**3),
    }
    return counts,measures,bounds


def body_routes(rep, active=None, mapped=False):
    active=set() if active is None else active
    if rep is None or rep.id() in active:
        return
    active.add(rep.id())
    try:
        for item in rep.Items or ():
            if item.is_a("IfcTriangulatedFaceSet"):
                yield item.id(), "mapped" if mapped else "direct"
            elif item.is_a("IfcMappedItem"):
                yield from body_routes(getattr(getattr(item,"MappingSource",None),"MappedRepresentation",None),
                                       active, True)
    finally:
        active.remove(rep.id())


def owners(model):
    results=defaultdict(lambda:defaultdict(set))
    labels={}
    for product in model.by_type("IfcProduct"):
        for rep in getattr(getattr(product,"Representation",None),"Representations",()) or ():
            if getattr(rep,"RepresentationIdentifier",None)!="Body":
                continue
            for mid,route in body_routes(rep):
                results[mid][product.id()].add(route)
                labels[product.id()]=(product.is_a(),body_source(product) or "unknown")
    return results,labels


def owner_group(mid, ownership, labels):
    routes=ownership.get(mid,{})
    if not routes:
        return "no_direct_or_mapped_body_owner", "none", "unknown"
    route_set={r for rs in routes.values() for r in rs}
    route="+".join(sorted(route_set))
    if len(routes)!=1:
        return "multiple_product_owners", route, "multiple_product_owners"
    kind,source=labels[next(iter(routes))]
    return kind,route,source


class Accumulator:
    def __init__(self):
        self.counts=Counter()
        self.measure_parts=defaultdict(list)
        self.bounds=defaultdict(Fraction)

    def add(self,stats,measures,bounds):
        self.counts.update(stats)
        self.counts["witnessed_face_sets"]+=1
        for name,value in measures.items():
            self.measure_parts[name].append(value)
        for name,value in bounds.items():
            self.bounds[name]+=value

    def summary(self):
        merged={}
        for name,parts in self.measure_parts.items():
            if isinstance(parts[0],dict):
                h=Counter()
                for x in parts:
                    h.update(x.get("histogram",{}))
                merged[name]={"count":sum(x["count"] for x in parts),
                    "min":min((x["min"] for x in parts if x["min"] is not None), default=None),
                    "max":max((x["max"] for x in parts if x["max"] is not None), default=None),
                    "sum":math.fsum(x["sum"] for x in parts),
                    "histogram":dict(sorted(h.items()))}
            else:
                merged[name]=math.fsum(parts)
        total=merged.get("all_witness_source_facet_area_m2",0)
        lost=merged.get("source_nonzero_step_zero_area_m2",{}).get("sum",0)
        merged["lost_area_fraction_of_witness_source_facet_sum"]=lost/total if total else None
        return {"counts":dict(sorted(self.counts.items())), "measures":merged,
                "bounds":{k:rational(v) for k,v in sorted(self.bounds.items())}}


def audit(base_dir,witness_dir):
    import ifcopenshell
    artifacts={name:digest(base_dir/name) for name in ARTIFACTS}
    demand(all(digest(witness_dir/name)==h for name,h in artifacts.items()),
           "instrumented artifacts differ")
    ifc=witness_dir/"model.ifc"
    model=ifcopenshell.open(str(ifc))
    owner_map,labels=owners(model)
    expected_ids={m.id() for m in model.by_type("IfcTriangulatedFaceSet")}
    records=iter(witness_records(witness_dir/"witness.log"))
    pending=next(records,None)
    seen=set(); face_sets=triangles=0; totals=Accumulator()
    by_class=defaultdict(Accumulator); by_route=defaultdict(Accumulator); by_source=defaultdict(Accumulator)
    previous=b""
    with ifc.open("rb") as file:
        for line in file:
            if line.startswith(b"#") and b"=IFCTRIANGULATEDFACESET(" in line:
                mesh=FACE.fullmatch(line)
                demand(mesh is not None,"unsupported direct indexed face encoding")
                mid,lid=int(mesh.group(1)),int(mesh.group(2))
                demand(mid not in seen,"duplicate face set ID")
                seen.add(mid)
                coords=POINT.fullmatch(previous)
                demand(coords and int(coords.group(1))==lid and mid==lid+1,"point-list identity mismatch")
                exact=triples(coords.group(2),NUMBER,micrometers)
                faces=triples(mesh.group(4),INDEX,int)
                demand(exact and faces and all(all(1<=i<=len(exact) for i in f) for f in faces),
                       "invalid point or triangle record")
                face_sets+=1; triangles+=len(faces)
                if pending and pending[0]==mid:
                    demand(pending[1]==lid and pending[3]==faces,"witness face sequence mismatch")
                    source=pending[2]
                    stats,measures,bounds=mesh_stats(source,exact,faces)
                    kind,route,body=owner_group(mid,owner_map,labels)
                    for acc in (totals,by_class[kind],by_route[route],by_source[body]):
                        acc.add(stats,measures,bounds)
                    pending=next(records,None)
                else:
                    demand(not any(cross_is_zero(*(exact[i-1] for i in f)) for f in faces),
                           "missing witness for exact STEP zero")
            previous=line
    demand(pending is None,"unmatched or duplicate witness record")
    demand(seen==expected_ids,"unsupported or missing IFC mesh records")
    return {"status":"read_only_research","complete_sparse_witness_coverage":True,
            "artifact_sha256":artifacts,"all_face_sets":face_sets,"all_triangles":triangles,
            "totals":totals.summary(),
            "by_unique_direct_or_mapped_owner_class":{k:v.summary() for k,v in sorted(by_class.items())},
            "by_ownership_route":{k:v.summary() for k,v in sorted(by_route.items())},
            "by_body_source":{k:v.summary() for k,v in sorted(by_source.items())},
            "limitations":["Final prewriter converter feet, not raw RVT or authored normal.",
                "Areas are unsigned triangle occurrence sums within witnessed representations, not physical surface area.",
                "Mapped/shared representation counted once, no placement/scale/instance expansion.",
                "Exact upper bound pertains only to source facet area lost by zero classification.",
                "Absolute tetra terms use per-set arbitrary local origin; no enclosed volume bound or standard quantity claim.",
                "Survivor support only exact same index/source/STEP edge with nonzero source and serialized area; no T-junction inference.",
                "Euclidean magnitudes and histogram bins are float approximations of exact crosses.",
                "Neither triangle deletion nor geometry/quantity changes are performed."]}



def merge_summaries(rows):
    acc=Accumulator()
    for row in rows:
        acc.counts.update(row["counts"])
        for name,value in row["measures"].items():
            if name!="lost_area_fraction_of_witness_source_facet_sum":
                acc.measure_parts[name].append(value)
        for name,value in row["bounds"].items():
            acc.bounds[name]+=Fraction(value["exact_fraction"])
    return acc.summary()


def combine(model_dirs):
    """Read all per-model JSON reports and verify public M15 fixture pins."""
    here=Path(__file__).resolve().parent
    m15=json.loads((here/"benchmark-results/M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json").read_text())
    expected={r["model"]:r for r in m15["models"]}
    found={}
    for path in model_dirs:
        name=path.stem
        demand(name in expected and name not in found,"unexpected or repeated model name")
        r=json.loads(path.read_text())
        demand(r["complete_sparse_witness_coverage"] and
               r["artifact_sha256"]==expected[name]["baseline_and_instrumented_artifact_sha256"],
               "artifact pin mismatch")
        ec=expected[name]["counts"]; c=r["totals"]["counts"]
        demand(r["all_face_sets"]==ec["face_sets"] and r["all_triangles"]==ec["triangles"] and
               c.get("exact_step_zero",0)==ec["exact_decimal_zero"] and
               c.get("witnessed_face_sets",0)==ec["witnessed_degenerate_face_sets"] and
               c.get("serialization_collapse",0)==ec["six_decimal_serialization_created_exact_zero"],
               "source denominator mismatch")
        found[name]=r
    demand(found.keys()==expected.keys(),"public fixture set incomplete")
    out={"status":"read_only_research","baseline_commit":"783e4b4d002d282509d4ace37a58a2a214fc1dcd",
         "audit_sha256":digest(Path(__file__)), "all_28_artifacts_match_m15":True,
         "model_count":len(found),"all_face_sets":sum(r["all_face_sets"] for r in found.values()),
         "all_triangles":sum(r["all_triangles"] for r in found.values()),
         "totals":merge_summaries([r["totals"] for r in found.values()]),
         "public_models":{}}
    for group in ("by_unique_direct_or_mapped_owner_class","by_ownership_route","by_body_source"):
        rows=defaultdict(list)
        for r in found.values():
            for key,summary in r[group].items():
                rows[key].append(summary)
        out[group]={key:merge_summaries(rs) for key,rs in sorted(rows.items())}
    for name,r in sorted(found.items()):
        # Public fixture-level magnitude distributions and pin; class/route
        # distributions are combined above, not repeated in full for each file.
        out["public_models"][name]={"public_source_rvt":expected[name]["source_public_rvt"],
            "artifact_sha256":r["artifact_sha256"],"all_face_sets":r["all_face_sets"],
            "all_triangles":r["all_triangles"],"totals":r["totals"],
            "step_zero_by_owner_class":{k:v["counts"].get("exact_step_zero",0)
                                         for k,v in r["by_unique_direct_or_mapped_owner_class"].items()}}
    out["limitations"]=next(iter(found.values()))["limitations"]
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dir",type=Path,nargs="?")
    p.add_argument("witness_dir",type=Path,nargs="?")
    p.add_argument("--combine",type=Path,nargs="+",help="Combine pinned seven per-model JSON reports")
    args=p.parse_args()
    if args.combine:
        demand(args.baseline_dir is None and args.witness_dir is None,"combine takes only per-model report paths")
        report=combine(args.combine)
    else:
        demand(args.baseline_dir and args.witness_dir,"baseline and witness directories required")
        report=audit(args.baseline_dir,args.witness_dir)
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError) as exc:
        sys.exit(f"M16 sliver audit refused: {exc}")
