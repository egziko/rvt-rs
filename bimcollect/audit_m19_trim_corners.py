#!/usr/bin/env python3
"""M19 raw reciprocal topology and bounded source-sample reconciliation.

Certifies discrete stored samples and uniquely ordered topological corners only.
No continuous surface fidelity, closed mesh, or quantity claim. Local plan
contains native coordinates of pinned public data: never publish that plan.
"""
import argparse
from collections import defaultdict,Counter
import itertools
import json
import math
from pathlib import Path

CAP=1e-4
REVIEW=False
EPS=1e-7
PINS={
"747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":{1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816},
"b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":{1496176,1550897,1566651,1715502,1961431,1974894,1975382},
}
def require(b,reason):
    if not b: raise ValueError(reason)
def distance(a,b): return math.dist(a,b)
def value(row):
    p=row.get("point")
    if p is None: p=row.get("clamped_point")
    require(isinstance(p,list) and len(p)==3 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in p),"missing/nonfinite source sample evaluation")
    return p
def points(e):
    require(len(e["uv"])==len(e["rust_samples"])>=2,"sample cardinality disagreement")
    require(all(len(x)==2 and all(math.isfinite(t) for t in x) for x in e["uv"]),"nonfinite UV sample")
    return [value(x) for x in e["rust_samples"]]
def order_options(loop):
    # Every native edge order is fixed by the verified successor chain, and
    # each reversal is possible only if the saved model-space endpoint is
    # within CAP of the preceding endpoint. At most one complete chain admitted.
    es=loop["edges"]
    require(len(es)>=2,"insufficient trim edge count")
    pp=[points(e) for e in es]
    def end(i,rev): return pp[i][0 if rev else -1]
    def start(i,rev): return pp[i][-1 if rev else 0]
    valid=[]
    for r0 in (False,True):
        paths=[(r0,)]
        for i in range(1,len(es)):
            paths=[(*path,r) for path in paths for r in (False,True)
                   if distance(end(i-1,path[-1]),start(i,r))<CAP]
            require(len(paths)<=128,"ambiguous trim orientation budget")
            if not paths: break
        valid.extend(p for p in paths if distance(end(len(es)-1,p[-1]),start(0,r0))<CAP)
    # A two-edge loop has two direction choices which can encode exactly
    # the same unordered corner links. This is not a topology ambiguity:
    # admit only ONE distinct link set and choose its deterministic
    # traversal. Winding is independently set by the face orientation.
    def links(path):
        pairs=[]
        for i,e in enumerate(es):
            j=(i+1)%len(es)
            pair=sorted(((e["edge"],0 if path[i] else 1),(es[j]["edge"],1 if path[j] else 0)))
            pairs.append(tuple(pair))
        return tuple(sorted(pairs))
    require(valid and len({links(p) for p in valid})==1,"no unique bounded native endpoint link set")
    return min(valid)

class Union:
    def __init__(self): self.parents={}
    def find(self,k):
        self.parents.setdefault(k,k)
        if self.parents[k]!=k:self.parents[k]=self.find(self.parents[k])
        return self.parents[k]
    def merge(self,a,b):
        a,b=self.find(a),self.find(b)
        if a!=b:self.parents[max(a,b)]=min(a,b)

def medoid(items):
    # Use a held native evaluated sample, not an invented mean. Strict
    # pairwise diameter test prevents chains of small joins drifting.
    require(bool(items),"empty topological node")
    diameter=max(distance(a[1],b[1]) for a,b in itertools.combinations(items,2)) if len(items)>1 else 0
    chosen=min(items,key=lambda a:(max(distance(a[1],b[1]) for b in items),a[0]))
    radius=max(distance(chosen[1],b[1]) for b in items)
    require(radius<CAP and (REVIEW or diameter<CAP),"source node exceeds bounded representative displacement")
    return chosen[1],diameter,radius
def carrier(rows, expected_faces):
    require(len(rows)==len(expected_faces) and {x["face"] for x in rows}==set(expected_faces),"not complete exact selected face census")
    by_face={x["face"]:x for x in rows}
    edges=defaultdict(dict); loop_rows=[]
    stats=Counter()
    for f in rows:
        seen=set()
        for lp in f["loops"]:
            es=lp["edges"]
            require(bool(es) and all(e["next"]==(es[i+1]["edge"] if i<len(es)-1 else lp["loop"]) for i,e in enumerate(es)),"raw loop successor mismatch")
            for e in es:
                require(e["edge"] not in seen and e["side"] in (0,1),"repeated edge on one native face")
                seen.add(e["edge"]); require(e["faces"][e["side"]]==f["face"],"edge wrong face side")
                require(e["side"] not in edges[e["edge"]],"duplicate edge side")
                edges[e["edge"]][e["side"]]=e
            try:
                orient=order_options(lp)
                loop_rows.append({"face":f["face"],"tag":f["tag"],"loop":lp["loop"],"edge_ids":[e["edge"] for e in es],"reverse":list(orient)})
                stats["uniquely_ordered_loops"]+=1
            except ValueError:
                stats["unqualified_loops"]+=1
                loop_rows.append({"face":f["face"],"tag":f["tag"],"loop":lp["loop"],"edge_ids":[e["edge"] for e in es],"reverse":None})
            stats["loops"]+=1
    uf=Union(); bad_keys=set(); positions={}; canonical_edges={}; edge_refusals=Counter();max_pair_gap=0.
    for ei,sides in edges.items():
        # Review mode may retain an explicitly null source boundary as
        # an OPEN edge, never describe the carrier as closed.
        if REVIEW and len(sides)==1:
            side,e=next(iter(sides.items()))
            if e["faces"][1-side] is None and not e["other_in_carrier"]:
                pa=points(e)
                for end,i in ((0,0),(1,len(pa)-1)):
                    k=(ei,end);uf.find(k);positions[k]=[((ei,end,side),pa[i])]
                canonical_edges[ei]={"edge":ei,"interior":pa[1:-1],"samples":len(pa)}
                stats["retained_explicit_native_open_edges"]+=1
                continue
        try:
            require(set(sides)=={0,1},"missing reciprocal native edge sides")
            a,b=sides[0],sides[1]
            require(a["faces"]==b["faces"] and len(set(a["faces"]))==2 and set(a["faces"])<=by_face.keys() and a["other_in_carrier"] and b["other_in_carrier"],"cross-carrier or inconsistent native pair")
            pa,pb=points(a),points(b)
            require(len(pa)==len(pb),"paired source sample count mismatch")
        except ValueError as e:
            edge_refusals[str(e)]+=1
            bad_keys.update([(ei,0),(ei,1)])
            continue
        stats["paired_edges"]+=1
        max_pair_gap=max(max_pair_gap,max(distance(p,q) for p,q in zip(pa,pb)))
        for end,i in ((0,0),(1,len(pa)-1)):
            k=(ei,end);uf.find(k)
            positions[k]=[((ei,end,0),pa[i]),((ei,end,1),pb[i])]
        interior=[]
        qualified=True
        if distance(pa[0],pb[0])>=CAP or distance(pa[-1],pb[-1])>=CAP:
            qualified=False
            edge_refusals["paired endpoint residual above cap"]+=1
        for i,(p,q) in enumerate(zip(pa[1:-1],pb[1:-1]),1):
            stats["reciprocal_interior_samples"]+=1
            if distance(p,q)>=CAP:
                qualified=False
                stats["interior_samples_above_cap"]+=1
                continue
            xyz,diam,radius=medoid([((ei,i,0),p),((ei,i,1),q)])
            interior.append(xyz)
        if qualified:
            canonical_edges[ei]={"edge":ei,"interior":interior,"samples":len(pa)}
        else:
            stats["unqualified_sample_edges"]+=1
    # Join at exact raw loop adjacency and exact raw endpoint identity, never
    # proximity across unrelated edges. Ambiguous cycles taint all their ends.
    for lp in loop_rows:
        ids=lp["edge_ids"]; rev=lp["reverse"]
        if rev is None:
            bad_keys.update((ei,k) for ei in ids for k in (0,1))
            continue
        for i,ei in enumerate(ids):
            j=(i+1)%len(ids); a=(ei,0 if rev[i] else 1); b=(ids[j],1 if rev[j] else 0)
            uf.merge(a,b)
    groups=defaultdict(list)
    for k in uf.parents:groups[uf.find(k)].append(k)
    corner_map={}; max_diameter=0.; max_radius=0.; corner_refusals=Counter()
    for _,keys in groups.items():
        try:
            require(not set(keys)&bad_keys and all(k in positions for k in keys),"uncorroborated native corner membership")
            require(len(keys)>=2,"corner has fewer than two distinct native edge ends")
            items=[item for k in keys for item in positions[k]]
            xyz,d,radius=medoid(items)
            max_diameter=max(max_diameter,d);max_radius=max(max_radius,radius)
            stats["qualified_corners"]+=1
            for k in keys:corner_map[k]=xyz
        except ValueError as e:corner_refusals[str(e)]+=1
    local=[]
    for ei,e in sorted(canonical_edges.items()):
        if (ei,0) not in corner_map or (ei,1) not in corner_map:
            stats["unqualified_endpoints_edges"]+=1
            continue
        local.append({"edge":ei,"xyz":[corner_map[(ei,0)],*e["interior"],corner_map[(ei,1)]]})
    per_face=[]
    usable={e["edge"] for e in local}
    for f in rows:
        ls=[r for r in loop_rows if r["face"]==f["face"]]
        es={i for r in ls for i in r["edge_ids"]}
        ok=bool(es) and es<=usable and all(r["reverse"] is not None for r in ls)
        if ok:stats["faces_all_boundaries_qualified"]+=1
        per_face.append({"face":f["face"],"tag":f["tag"],"class":f["class"],"all_edges_qualified":ok,
                         "original_error":f.get("default_parametric_error"),
                         "unqualified_edges":sorted(es-usable)})
    stats["faces"]=len(rows);stats["edges"]=len(edges);stats["fully_qualified_edges"]=len(local)
    return ({"counts":dict(stats),"max_qualified_topological_corner_diameter_mm":max_diameter*304.8,"max_qualified_topological_corner_radius_mm":max_radius*304.8,"max_all_reciprocal_raw_sample_gap_mm":max_pair_gap*304.8,
            "edge_refusals":dict(edge_refusals),"corner_refusals":dict(corner_refusals)},
            {"loops":loop_rows,"edges":local,"face_status":per_face})

def run(path):
    return run_rows([json.loads(l) for l in Path(path).read_text().splitlines()])

def run_rows(raw):
    headers=[r for r in raw if r["kind"]=="header"]
    require(len(headers)==1 and headers[0]["file_sha"] in PINS,"unexpected pinned source")
    hdr=headers[0];require(set(hdr["roots"])<=PINS[hdr["file_sha"]],"unexpected selected root")
    carriers={};rrows=defaultdict(list)
    for r in raw:
        if r["kind"]=="carrier":
            key=(r["owner"],r["carrier"])
            if key in carriers:require(r["faces"]==carriers[key]["faces"] and r["owner_body_sha"]==carriers[key]["owner_body_sha"],"inconsistent repeated carrier")
            carriers[key]=r
        elif r["kind"]=="raw_face":
            rrows[(r["owner"],r["carrier"])].append(r)
    aggregate={"source_sha":hdr["file_sha"],"root_count":len(hdr["roots"]),"carrier_count":len(carriers),"review_medoid_mode":REVIEW,"cap_mm":CAP*304.8,"carrier_groups":{}}
    plans=[]
    for key,c in sorted(carriers.items()):
        group=aggregate["carrier_groups"].setdefault(str(key[1]),{"owners":0,"counts":Counter(),"edge_refusals":Counter(),"corner_refusals":Counter(),"max_qualified_topological_corner_diameter_mm":0.,"refused_incomplete_carriers":0})
        group["owners"]+=1
        try:
            count,plan=carrier(rrows[key],c["faces"])
        except ValueError as err:
            group["refused_incomplete_carriers"]+=1
            group.setdefault("carrier_errors",Counter())[str(err)]+=1
            continue
        group["counts"].update(count["counts"]);group["edge_refusals"].update(count["edge_refusals"]);group["corner_refusals"].update(count["corner_refusals"])
        group["max_qualified_topological_corner_diameter_mm"]=max(group["max_qualified_topological_corner_diameter_mm"],count["max_qualified_topological_corner_diameter_mm"])
        group["max_qualified_topological_corner_radius_mm"]=max(group.get("max_qualified_topological_corner_radius_mm",0),count["max_qualified_topological_corner_radius_mm"])
        group["max_all_reciprocal_raw_sample_gap_mm"]=max(group.get("max_all_reciprocal_raw_sample_gap_mm",0),count["max_all_reciprocal_raw_sample_gap_mm"])
        plans.append({"owner":key[0],"carrier":key[1],"owner_sha":c["owner_body_sha"],**plan})
    return aggregate,{"source_sha":hdr["file_sha"],"review_medoid_mode":REVIEW,"cap_mm":CAP*304.8,"carriers":plans}

def main():
    global CAP,REVIEW
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--review-medoid-012mm",action="store_true");p.add_argument("raw",type=Path);p.add_argument("--local-plan",type=Path);p.add_argument("--aggregate",type=Path)
    a=p.parse_args()
    if a.review_medoid_012mm:CAP=0.12/304.8;REVIEW=True
    aggregate,plan=run(a.raw)
    if a.local_plan:
        with a.local_plan.open("x") as f:json.dump(plan,f,indent=2,allow_nan=False)
    if a.aggregate:
        with a.aggregate.open("x") as f:json.dump(aggregate,f,indent=2,allow_nan=False)
    else:print(json.dumps(aggregate,indent=2,allow_nan=False))
if __name__=="__main__": main()

