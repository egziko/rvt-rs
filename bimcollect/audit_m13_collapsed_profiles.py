#!/usr/bin/env python3
"""Read-only native Point/Arc selected-body witness and matched same-save score.

Local research only: cannot certify volume/production, or infer reference where
none exists. No files changed. Candidate is already-decoded native primitives,
NOT a change to the converter's collapsed category admission.
"""
import argparse, collections, hashlib, json, pathlib, sys
import numpy as np
import ifcopenshell, ifcopenshell.geom
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools/re"))
import audit_m11_faceted_surfaces as old
from ifc_common import site_frame, lost_items
from mesh_bodies_vs_ifc import surface_distance, volume
import fine_mesh
old.np=np;old.ifcopenshell=ifcopenshell;old.site_frame=site_frame
old.lost_items=lost_items;old.surface_distance=surface_distance;old.volume=volume
REASON="collapsed ruled profile outside the measured duct fittings"
MM=304.8

def require(ok, message):
    if not ok: raise ValueError(message)

def props(e):
    out={}
    for rel in e.IsDefinedBy:
        if rel.is_a("IfcRelDefinesByProperties"):
            for p in getattr(rel.RelatingPropertyDefinition, "HasProperties", ()) or ():
                if p.is_a("IfcPropertySingleValue") and p.NominalValue is not None and p.Name in ("BodySource","SavedMeshRefusal"):
                    require(p.Name not in out,"duplicate provenance")
                    out[p.Name]=p.NominalValue.wrappedValue
    return out

def scan(base, ref):
    native=collections.defaultdict(list)
    for e in ref.by_type("IfcElement"):
        if e.Tag: native[e.Tag].append(e)
    hits=[]
    for e in base.by_type("IfcElement"):
        p=props(e)
        if p.get("SavedMeshRefusal")!=REASON: continue
        candidates=native[e.Tag]
        hit={"tag":e.Tag,"guid":e.GlobalId,"class":e.is_a(),"source":p.get("BodySource"),
             "native_tag_matches":len(candidates)}
        if len(candidates)==1:
            n=candidates[0]
            hit.update(native_guid=n.GlobalId,native_class=n.is_a(),native_representation=bool(n.Representation),
                       same_guid=e.GlobalId==n.GlobalId)
        hits.append(hit)
    return hits

def read_rows(path):
    byroot=collections.defaultdict(list); releases=[]
    for line in open(path):
        x=json.loads(line)
        if x["kind"]=="release": releases.append(x)
        else: byroot[x["root"]].append(x)
    require(len(releases)==1 and byroot,"missing release/root rows")
    return releases[0],byroot

def point_set_delta(a,b):
    # all exact analytic grid nodes, not an arbitrarily sampled grid subset.
    # p^2 bounded per face; use block distances if unusually dense.
    require(len(a) and len(b),"empty point sets")
    out=0.
    for i in range(0,len(a),128):
        d=np.linalg.norm(a[i:i+128,None,:]-b[None,:,:],axis=2).min(axis=1)
        out=max(out,float(d.max()))
    return out*MM

def key(r):
    return r["source_owner"],r["carrier_index"],r["face_tag"]

def strip_coverage(report, mesh, transform=None):
    # Strong source-only proof for a one-cell generator strip: each adjacent
    # angular knot pair contributes exactly its apex+2 arc endpoints, no
    # unexpected facet. This never asserts closure/volume of the complete body.
    u,v=report["u"],report["v"]
    if v!=[0.,1.]: return {"verified":False,"reason":"multiple/nonunit v strips"}
    nodes=np.asarray([n["xyz"] for n in report["independent_nodes"]],dtype=float).reshape(len(u),len(v),3)
    pole=0 if report["null_side"]==1 else 1; arc=1-pole
    ps=nodes[0,pole]
    if np.linalg.norm(nodes[:,pole]-ps,axis=1).max()>1e-8:
        return {"verified":False,"reason":"pole nodes not coincident"}
    expected=np.stack([np.stack([ps,nodes[i,arc],nodes[i+1,arc]]) for i in range(len(u)-1)])
    if transform is not None:
        expected=expected@transform[:3,:3].T+transform[:3,3]
    actual=old.arr_triangles(mesh,False)
    if len(actual)!=len(expected): return {"verified":False,"reason":"triangle count differs","expected_triangles":len(expected),"actual_triangles":len(actual)}
    # Exact-set comparison to nearest node within 1e-8 ft (3e-6 mm); quantized
    # hashing alone would risk bucket-edge instability. Also reject degenerate.
    unique=np.concatenate([expected[0,0][None,:],expected[:,1],expected[-1,2][None,:]],axis=0)
    assigned=[]
    for t in actual:
        keys=[]
        for p in t:
            distances=np.linalg.norm(unique-p,axis=1)
            candidates=np.flatnonzero(distances<=1e-8)
            if len(candidates)!=1:return {"verified":False,"reason":"ambiguous/missing independent node assignment"}
            keys.append(int(candidates[0]))
        if len(set(keys))!=3:return {"verified":False,"reason":"degenerate triangle"}
        assigned.append(tuple(sorted(keys)))
    want=[(0,i+1,i+2) for i in range(len(u)-1)]
    verified=sorted(assigned)==want
    return {"verified":verified,"reason":None if verified else "strip facet sets differ",
            "expected_triangles":len(expected),"actual_triangles":len(actual)}

def profile_report(rows,root):
    prim=collections.defaultdict(list); parts=collections.defaultdict(list); transforms=collections.defaultdict(list)
    for r in rows:
        if r["kind"]=="ordinary_mesh": prim[key(r)].append(r)
        elif r["kind"]=="local_face": parts[key(r)].append(r)
        elif r["kind"]=="carrier": transforms[(r["source_owner"],r["object_index"])].append(r)
    results=[]
    for r in rows:
        if r["kind"]!="collapsed_profile": continue
        report=r["report"]
        if report is None:
            results.append({"key":key(r),"refusal":r["refusal"]});continue
        k=key(r); c=transforms[k[:2]]
        require(len(c)==1,"ambiguous selected occurrence")
        tf=np.asarray(c[0]["world_transform"],dtype=float)
        require(c[0]["owner_status"]=="complete_bounded_graph" and not c[0]["hidden"] and not c[0]["filtered"],"unqualified source carrier")
        require(tf.shape==(4,4) and np.isfinite(tf).all() and np.allclose(tf[:3,:3].T@tf[:3,:3],np.eye(3),atol=1e-9,rtol=0),"nonrigid transform")
        require(len(parts[k])==1 and len(prim[k])==1,"ambiguous local/production face")
        m=parts[k][0]["mesh"]; q=prim[k][0]
        source=np.asarray(m["vertices"],dtype=float)
        prod=np.asarray(q["vertices"],dtype=float)
        nodes=np.asarray([n["xyz"] for n in report["independent_nodes"]],dtype=float)
        world=nodes@tf[:3,:3].T+tf[:3,3]
        source_world=source@tf[:3,:3].T+tf[:3,3]
        results.append({"key":k,"max_formula_disagreement_mm":report["max_formula_disagreement_feet"]*MM,
            "chord_sag_bound_mm":report["model_feet_sag_bound"]*MM,
            "source_mesh_vertices_to_nodes_mm":point_set_delta(source,nodes),
            "nodes_to_source_mesh_vertices_mm":point_set_delta(nodes,source),
            "production_vertices_to_independent_nodes_mm":point_set_delta(prod,world),
            "independent_nodes_to_production_vertices_mm":point_set_delta(world,prod),
            "placed_source_vertices_to_production_mm":point_set_delta(source_world,prod),
            "source_strip_coverage":strip_coverage(report,m),
            "production_strip_coverage":strip_coverage(report,q,tf),
            "arc_bytes_unique_by_field": {n:len(v["body_offsets"])==1 for n,v in report["arc_bytes"].items()},
            "adjacent_surface_classes":collections.Counter(f["surface_class"] for e in report["adjacent_edges"] for f in e["faces"] if f["face_index"]!=r["face_index"])})
    return results,prim

def mesh_ref(ref,e,fine):
    require(e.Representation and not getattr(e,"IsDecomposedBy",()) and not getattr(e,"IsNestedBy",()),"reference not one represented element")
    require(len([r for r in e.Representation.Representations if r.RepresentationIdentifier=="Body"])==1,"ambiguous reference Body")
    st=fine_mesh.settings() if fine else ifcopenshell.geom.settings()
    st.set("use-world-coords",True)
    s=ifcopenshell.geom.create_shape(st,e)
    require(not lost_items(st,e,s.geometry.item_ids),"lost native body items")
    v=np.asarray(s.geometry.verts,dtype=float).reshape(-1,3)
    t=np.asarray(s.geometry.faces,dtype=np.int64).reshape(-1,3)
    require(len(v) and len(t) and np.isfinite(v).all() and (t>=0).all() and (t<len(v)).all(),"malformed native mesh")
    return site_frame(ref)(v)[t]

def run(args):
    require(args.source_only and args.probe or args.base and args.ref,"need --source-only --probe or --base --ref")
    if not args.source_only:
        ref=ifcopenshell.open(args.ref)
        base=ifcopenshell.open(args.base)
        hits=scan(base,ref)
        print(json.dumps({"kind":"candidate_scan","base":str(args.base),"native_ref":str(args.ref),"ref_sha256":old.sha(pathlib.Path(args.ref)),
                         "collapsed":len(hits),"candidates":hits}),flush=True)
    if not args.probe: return
    release,byroot=read_rows(args.probe)
    for root,rows in byroot.items():
        sel=[r for r in rows if r["kind"]=="selection"]
        require(len(sel)==1 and sel[0]["status"]=="complete_bounded_graph" and not sel[0]["diagnostic"] and sel[0]["identity"]["element_id"]==root,"incomplete root")
        profile,prims=profile_report(rows,root)
        require(profile,"no actual selected collapsed profiles")
        print(json.dumps({"kind":"source_profile","root":root,"release":release,"selection":sel[0],"profiles":profile}),flush=True)
        tri=np.concatenate([old.arr_triangles(r,False) for rs in prims.values() for r in rs])
        print(json.dumps({"kind":"candidate_census","root":root,"census":old.census_mesh(tri)}),flush=True)
        if args.source_only: continue
        hit=[h for h in hits if h["tag"]==str(root)]
        require(len(hit)==1 and hit[0]["same_guid"] and hit[0]["native_tag_matches"]==1,"missing unique same-GUID/Tag collapsed reference")
        h=hit[0]
        elem=ref.by_guid(h["guid"])
        require(elem.is_a("IfcDistributionElement"),"reference not native distribution element")
        for fine in [False,True]:
            native=mesh_ref(ref,elem,fine)
            # This is explicitly a sampled comparison, distinct from the
            # mathematical Point/Arc chord sag of one native face.
            scored=old.score(tri,native)
            print(json.dumps({"kind":"sampled_reference_score","root":root,"fine":fine,"score":scored,
                              "strict_0p3048mm_sample_gate":scored["worst_sample_mm"]<=0.3048}),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--base");p.add_argument("--ref");p.add_argument("--probe");p.add_argument("--source-only",action="store_true")
    run(p.parse_args())
