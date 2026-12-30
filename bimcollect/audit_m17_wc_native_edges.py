#!/usr/bin/env python3
"""M17 read-only public WC native loop/edge sample and tessellation seam audit.

Exact shared native source owner/edge identities are from the independent raw
pointer-span probe. Pair comparisons evaluate each saved UV sample in both
declared native surfaces and measure the nearest vertex of that *same face*.
Tolerance counts are observations only, never weld/repair/volume claims.
"""
import argparse
import collections
import hashlib
import json
import pathlib
import numpy as np

OWNER = 1414247
OWNER_SHA = "88f52aef1f9859363a30e796828984f016aefeaf6a0d8ba54f729f90ede2f6c6"
ANALYTIC_OWNER={1414271:(1414255,"ca6af8ab66fd41c7582280e48750fb048f8e867a45ca5243081a2adc8af3b4ed"),
                2607843:(1415139,"0e21af07aea9263aada8c854ab17b8972957b7c9e12ccb2816d1e3faaa357e91")}
ROOT_SHA = {1414271:"1214d52876a09b6900908b4096c9103186c51c6dac393821de869d6e0aeee7bd",
            2607843:"ed1c9e50adac369c542a4b44bafa1c9a0550706e0d5d07760cfea947292beaca"}
RVT_SHA="747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906"
MM_PER_FT=304.8

def need(ok, why):
    if not ok:
        raise ValueError(why)

def sha(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def rows(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]

def one(seq, desc):
    found=list(seq)
    need(len(found)==1,f"missing/ambiguous {desc}")
    return found[0]

def numeric(value,shape=None):
    a=np.asarray(value)
    need(a.dtype.kind in "iuf","nonnumeric coordinates")
    a=a.astype(float)
    need((shape is None or a.shape==shape) and np.isfinite(a).all(),"invalid coordinates")
    return a

def evaluate(surface_class, fields, uv):
    uv=numeric(uv)
    need(uv.ndim==2 and uv.shape[1]==2 and 0<len(uv)<=4098,"invalid native edge sample array")
    u,v=uv[:,0:1],uv[:,1:2]
    x=numeric(fields["m_xVec"],(3,)); y=numeric(fields["m_yVec"],(3,))
    if surface_class=="Plane":
        result=numeric(fields["m_origin"],(3,))+u*x+v*y
    elif surface_class=="CylSurf":
        center=numeric(fields["m_center"],(3,)); z=numeric(fields["m_zVec"],(3,))
        radius=float(numeric(fields["m_radius"],()))
        need(radius>0,"nonpositive cylinder radius")
        result=center+radius*(np.cos(u)*x+np.sin(u)*y)+v*z
    else:
        raise ValueError("unsupported measured surface")
    return numeric(result)

def sample_uv(row):
    side=row["side"]
    need(type(side) is int and side in (0,1),"invalid native edge side")
    ends=row["endpoints"]; inside=row["interior"]
    need(len(ends)==2 and len(inside)<=4096,"native edge sample count/budget")
    pts=[ends[0],*inside,ends[1]]
    return numeric([p["uv"][side] for p in pts],(len(pts),2))

def checked_mesh(mesh):
    v=numeric(mesh["vertices"])
    t=np.asarray(mesh["triangles"])
    need(v.ndim==2 and v.shape[1]==3 and 0<len(v)<=10000,"vertex shape/budget")
    need(t.dtype.kind in "iu" and t.ndim==2 and t.shape[1]==3 and 0<len(t)<=10000 and
         t.min()>=0 and t.max()<len(v),"invalid face indices")
    return v,t.astype(np.int64)

def nearest(points, vertices):
    need(0<len(vertices)<=10000 and 0<len(points)<=4098,"nearest vertex budget")
    return np.concatenate([
        np.linalg.norm(block[:,None,:]-vertices[None,:,:],axis=2).min(axis=1)
        for block in np.array_split(points,(len(points)+63)//64)
    ])

def position_edge_census(meshes):
    incidences=collections.defaultdict(lambda:[0,0])
    degenerate=0
    for mesh in meshes:
        vertices,triangles=checked_mesh(mesh)
        keys=np.rint(vertices*1e6).astype(np.int64)
        for t in keys[triangles]:
            p=list(map(tuple,t.tolist()))
            if len(set(p))!=3: degenerate+=1
            for u,v in zip(p,p[1:]+p[:1]):
                k=(min(u,v),max(u,v))
                incidences[k][0]+=1
                incidences[k][1]+=1 if u<v else -1
    return {"quantized_positions_1e6_ft":True,
            "bad_oriented_edges":sum(n!=2 or d!=0 for n,d in incidences.values()),
            "one_use_edges":sum(n==1 for n,d in incidences.values()),
            "over_two_use_edges":sum(n>2 for n,d in incidences.values()),
            "repeated_position_triangles":degenerate,
            "solid_closure_certified":False}

def source_edges(top, proof, tags):
    inc=collections.defaultdict(list)
    for row in top:
        if row["kind"]!="face_edge_source":continue
        face=row["face_index"]; side=row["side"]; pair=row["adjacent_faces"]
        need(face in tags and row["face_tag"]==tags[face] and row["carrier"]==proof["carrier"],"source face identity mismatch")
        need(len(pair)==2 and type(side) is int and side in (0,1) and pair[side]==face and
             pair[1-side]!=face and row["loop_open"] is False,"ambiguous native edge side")
        inc[row["edge_index"]].append(row)
    need(len(inc)==proof["edges"],"native edge census mismatch")
    out=[]
    boundary=outside=mismatch=0
    for eid, s in inc.items():
        if len(s)==2:
            a,b=sorted(s,key=lambda r:r["side"])
            need(a["side"]==0 and b["side"]==1 and a["adjacent_faces"]==b["adjacent_faces"] and
                 a["face_index"]!=b["face_index"] and a["endpoints"]==b["endpoints"] and
                 a["interior"]==b["interior"],"reciprocal native edge/UV array mismatch")
            out.append((eid,a,b))
        elif len(s)==1:
            r=s[0]; other=r["adjacent_faces"][1-r["side"]]
            if other is None: boundary+=1
            elif other not in tags: outside+=1
            else: mismatch+=1
        else:
            mismatch+=1
    need((len(out),boundary,outside,mismatch)==(proof["reciprocal_two_face_edges"],proof["native_boundary_edges"],
         proof["external_carrier_edges"],proof["mismatched_edges"]),"reciprocal native edge proof disagrees")
    # Every source loop's exact successor sequence independently agrees with the rows.
    loops=[x for x in top if x["kind"]=="loop_source"]
    need(len(loops)==proof["loops"],"native loop census mismatch")
    expected={(x["face_index"],x["loop_index"],x["edge_index"]):x["next_index"]
              for rs in inc.values() for x in rs}
    need(len(expected)==sum(map(len,inc.values())),"duplicate exact loop edge")
    seen=set()
    for loop in loops:
        face,li,edges=loop["face_index"],loop["loop_index"],loop["edges"]
        need(face in tags and loop["face_tag"]==tags[face] and edges and
             len(edges)==len(set(edges)),"invalid source loop identity")
        for i,e in enumerate(edges):
            key=(face,li,e); nxt=edges[i+1] if i+1<len(edges) else li
            need(key not in seen and expected.get(key)==nxt,"loop successor mismatch")
            seen.add(key)
    need(seen==set(expected),"unrepresented native loop edge")
    return out

def source_parts(analytic,proof,tags,rid):
    owner,owner_sha=ANALYTIC_OWNER[rid]
    sel=one((x for x in analytic if x["kind"]=="selection" and x["root"]==rid),"root selection")
    need(sel["source"]["body_sha256"]==ROOT_SHA[rid] and sel["status"]=="complete_bounded_graph","root source digest mismatch")
    carr=one((x for x in analytic if x["kind"]=="carrier" and x["root"]==rid and
              x["source_owner"]==owner and x["object_index"]==proof["carrier"]),"selected analytic carrier")
    need(carr["source"]["body_sha256"]==owner_sha and carr["owner_status"]=="complete_bounded_graph" and
         carr["class"]=="Geometry" and carr["hidden"] is False and carr["filtered"] is False,
         "analytic carrier owner proof mismatch")
    found={}
    for i,tag in tags.items():
        fa=one((x for x in analytic if x["kind"]=="analytic_face" and x["root"]==rid and
                x["face_index"]==i and x["carrier_index"]==proof["carrier"]),"source analytic face")
        loc=one((x for x in analytic if x["kind"]=="local_face" and x["root"]==rid and
                 x["face_index"]==i and x["carrier_index"]==proof["carrier"]),"unsplit local analytic face")
        need(fa["source_owner"]==loc["source_owner"]==owner and fa["face_tag"]==loc["face_tag"]==tag and
             fa["surface_class"] in ("Plane","CylSurf"),"source primitive identity mismatch")
        checked_mesh(loc["mesh"])
        found[i]=(fa["surface_class"],fa["surface_fields"],loc["mesh"])
    return found

def measure_occurrence(top,analytic,rid):
    owner,owner_sha=ANALYTIC_OWNER[rid]
    current=[r for r in top if r.get("root")==rid]
    owner_row=one((r for r in current if r["kind"]=="owner"),"native analytic owner")
    need(owner_row["source"]["body_sha256"]==owner_sha and owner_row["identity"]["element_id"]==owner,
         "wrong analytic native owner")
    proof=one((r for r in current if r["kind"]=="analytic_topology_proof"),"source topology proof")
    tags={int(k):v for k,v in proof["face_tags"].items()}
    need(proof["source_owner"]==owner and proof["carrier"]==114 and len(tags)==proof["faces"]==12 and
         set(tags.values())=={19,29,32,35,38,42,45,48,51,54,58,60} and
         proof["surface_classes"]=={"Plane":3,"CylSurf":9},"not pinned measured native analytic carrier")
    parts=source_parts(analytic,proof,tags,rid)
    pairs=source_edges(current,proof,tags)
    samples_total=0
    eval_max=0.
    vertex_max=0.
    exact_bits=0
    source_agree_1e6=0
    both_vertex_1e6=0
    summaries=[]
    for eid,a,b in pairs:
        ai,bi=a["face_index"],b["face_index"]
        pa,pb=parts[ai],parts[bi]
        need(a["source_owner"]==b["source_owner"]==owner and pa[0]==a["surface_class"] and pb[0]==b["surface_class"],"source owner/surface class mismatch")
        av,bv=evaluate(pa[0],pa[1],sample_uv(a)),evaluate(pb[0],pb[1],sample_uv(b))
        need(av.shape==bv.shape,"paired UV sample dimension mismatch")
        dist=np.linalg.norm(av-bv,axis=1)
        ax=nearest(av,checked_mesh(pa[2])[0]); bx=nearest(bv,checked_mesh(pb[2])[0])
        samples_total+=len(av)
        eval_max=max(eval_max,float(dist.max()))
        vertex_max=max(vertex_max,float(ax.max()),float(bx.max()))
        exact_bits+=int((av.view(np.uint64)==bv.view(np.uint64)).all(axis=1).sum())
        source_agree_1e6+=int((dist<=1e-6).sum())
        both_vertex_1e6+=int(((ax<=1e-6)&(bx<=1e-6)).sum())
        summaries.append(dict(edge=eid,face_tags=[tags[ai],tags[bi]],classes=[pa[0],pb[0]],
            stored_sample_count=len(av),max_side_eval_difference_mm=float(dist.max()*MM_PER_FT),
            max_same_face_nearest_vertex_mm=float(max(ax.max(),bx.max())*MM_PER_FT)))
    need(samples_total>0,"no exact reciprocal edges measured")
    return {"root":rid,"source_owner":owner,"source_owner_sha256":owner_sha,
            "source_graph_reciprocal_closed":proof["native_graph_reciprocal_closed"],
            "native_faces":proof["faces"],"native_loops":proof["loops"],"native_edges":proof["edges"],
            "reciprocal_native_edges":len(pairs),"native_boundary_edges":proof["native_boundary_edges"],
            "external_carrier_edges":proof["external_carrier_edges"],"mismatched_edges":proof["mismatched_edges"],
            "source_component_face_counts":[len(g) for g in proof["groups"]],
            "paired_original_uv_samples":samples_total,"bit_identical_xyz_in_python_evaluation":exact_bits,
            "paired_local_evaluations_within_1e6_ft":source_agree_1e6,
            "both_adjacent_faces_have_vertex_within_1e6_ft":both_vertex_1e6,
            "max_native_side_eval_difference_mm":eval_max*MM_PER_FT,
            "max_same_face_nearest_vertex_mm":vertex_max*MM_PER_FT,
            "analytic_mesh_edge_census":position_edge_census(p[2] for p in parts.values()),
            "edge_measurements":summaries}
def measure(top,analytic):
    owner=one((r for r in top if r["kind"]=="owner" and r.get("source_owner")==OWNER),"shared facet owner")
    need(owner["source"]["body_sha256"]==OWNER_SHA and owner["identity"]["element_id"]==OWNER,"wrong shared facet owner")
    facet=one((r for r in top if r["kind"]=="faceted_pointer"),"authored facet pointer")
    need((facet["source_owner"],facet["carrier"],facet["topology"],facet["points"],facet["facets"],facet["binding"])==(OWNER,63,64,255,390,2),"wrong authored native facet")
    return {"scope":"two placements of one WC family: separate analytic owners, one shared authored facet owner",
            "occurrences":[measure_occurrence(top,analytic,rid) for rid in ROOT_SHA],
            "ifc_or_geometry_modified":False,
            "caveat":"Native graph closure is not mesh closure or solid/quantity proof. Evaluation uses binary64 Python trig; distances and thresholds are diagnostics, not weld or repair rules."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rvt",type=pathlib.Path)
    p.add_argument("native_topology",type=pathlib.Path)
    p.add_argument("analytic",type=pathlib.Path)
    args=p.parse_args()
    need(sha(args.rvt)==RVT_SHA,"wrong public source RVT")
    a=measure(rows(args.native_topology),rows(args.analytic))
    a["input_rvt_sha256"]=RVT_SHA
    a["native_topology_sha256"]=sha(args.native_topology); a["analytic_sha256"]=sha(args.analytic)
    print(json.dumps(a,sort_keys=True,indent=2,allow_nan=False))
if __name__=="__main__":
    main()
