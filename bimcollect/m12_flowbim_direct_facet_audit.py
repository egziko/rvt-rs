#!/usr/bin/env python3
"""Direct facet correspondence source probe vs author's IFC4X3 reference.
Pinned FlowBIM local evaluation, counts only. Reference faces read from exact
IfcFaceBasedSurfaceModel / triangle IfcPolyLoop; no inferred geometry.
"""
import collections,itertools,hashlib,json,sys,pathlib,math
import numpy as np
import ifcopenshell, ifcopenshell.util.placement as placement, ifcopenshell.util.unit as unit
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1] / "tools/re"))
from ifc_common import site_frame

TOL=1e-5 # ft, 0.003048 mm; explicit matching vertex bound
PERMS=np.asarray(list(itertools.permutations(range(3))),dtype=int)
PINS=("eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654","c9e2986c0f349b3aee0973a15d598c9fc82955e0b4d75b4e8ff99808be767342")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def tf(t,m):
    m=np.asarray(m,dtype=float)
    require(m.shape==(4,4) and np.isfinite(m).all() and np.array_equal(m[3],[0,0,0,1]),"invalid affine")
    det=np.linalg.det(m[:3,:3]);require(abs(det)>1e-12,"singular")
    out=t@m[:3,:3].T+m[:3,3]
    if det<0:out=out[:,[0,2,1]]
    return out
def direct_ref(e,model):
    require(e.Representation and not getattr(e,"IsDecomposedBy",()),"not single body")
    body=[r for r in e.Representation.Representations if r.RepresentationIdentifier=="Body"]
    require(len(body)==1,"expected one Body")
    out=[]
    def walk(item,m,path):
        require(item.id() not in path,"cyclic map")
        if item.is_a("IfcMappedItem"):
            mm=m@placement.get_mappeditem_transformation(item)
            for i in item.MappingSource.MappedRepresentation.Items:walk(i,mm,(*path,item.id()))
        elif item.is_a("IfcFaceBasedSurfaceModel"):
            for shell in item.FbsmFaces:
                rows=[]
                require(shell.is_a("IfcConnectedFaceSet"),"not source face set")
                for face in shell.CfsFaces:
                    require(face.is_a("IfcFace") and len(face.Bounds)==1,"ambiguous face")
                    bound=face.Bounds[0]
                    require(bound.is_a("IfcFaceOuterBound") and bound.Bound.is_a("IfcPolyLoop"),"nonpolygon face")
                    loop=bound.Bound.Polygon
                    require(len(loop)==3,"native reference nontriangle")
                    a=[tuple(p.Coordinates) for p in loop]
                    require(all(len(p)==3 for p in a),"not XYZ")
                    rows.append(a if bound.Orientation else [a[0],a[2],a[1]])
                a=tf(np.asarray(rows,dtype=float),m)*unit.calculate_unit_scale(model)
                a=site_frame(model)(a.reshape(-1,3)).reshape(-1,3,3)
                out.append((shell.id(),a))
        else:raise ValueError("unsupported native body item "+item.is_a())
    m=placement.get_local_placement(e.ObjectPlacement)
    for i in body[0].Items:walk(i,m,())
    return out
def bound_rows(a,b):
    """Best vertex bound of each same-index triangle under any corner permutation."""
    best=np.full(len(a),np.inf)
    for perm in PERMS:
        best=np.minimum(best,np.linalg.norm(a-b[:,perm],axis=2).max(axis=1))
    return best
def pair_exact(a,b,eps=TOL):
    # First exploit source triangle order. The returned maximum establishes a
    # true bound over all triangle points by barycentric correspondence.
    if len(a)!=len(b):return None
    direct=bound_rows(a,b)
    if direct.max(initial=0)<=eps:return float(direct.max(initial=0)),"same_index"
    # Conservative spatial centroid buckets, robust against coordinate rounding.
    # Every match uses unique reference triangle and checks all six permutations.
    ca=a.mean(axis=1);cb=b.mean(axis=1)
    keys=np.floor(cb/eps).astype(np.int64); buckets=collections.defaultdict(list)
    for i,t in enumerate(keys.tolist()):buckets[tuple(t)].append(i)
    used=np.zeros(len(b),dtype=bool);worst=0.
    for x,k,c in zip(a,np.floor(ca/eps).astype(np.int64).tolist(),ca):
        opts=[]
        for di,dj,dk in itertools.product((-1,0,1),repeat=3):
            opts.extend(i for i in buckets.get((k[0]+di,k[1]+dj,k[2]+dk),()) if not used[i])
        if not opts:return None
        v=b[np.asarray(opts)]
        best=bound_rows(np.broadcast_to(x,v.shape),v);j=int(best.argmin());d=float(best[j])
        if d>eps:return None
        used[opts[j]]=True;worst=max(worst,d)
    require(used.all(),"incomplete match")
    return worst,"centroid_bijective"
def raw_groups(path):
    rows=collections.defaultdict(list);release=[]
    for line in open(path):
        x=json.loads(line)
        if x["kind"]=="release":release.append(x)
        else:rows[x["root"]].append(x)
    require(release==[{"kind":"release","layout":2026,"saved":2026}],"release")
    for root,rs in rows.items():
        sel=[r for r in rs if r["kind"]=="selection"]
        require(len(sel)==1,"selection")
        s=sel[0]
        require(s["status"]=="complete_bounded_graph" and not s["diagnostic"]
          and s["identity"]["element_id"]==root and s["ordinary_unbounded"]==0 and s["ordinary_primitives"]==0,
          "incomplete source")
        groups=[]
        for j,r in enumerate(rs):
            if r["kind"]!="topology":continue
            prev,nxt=rs[j-1],rs[j+1]
            require(prev["kind"]=="carrier" and nxt["kind"]=="mesh" and
               prev["object_index"]==r["carrier_index"]==nxt["carrier_index"] and
               prev["source_owner"]==r["source_owner"]==nxt["source_owner"] and
               nxt["topology_index"]==r["topology_index"] and prev["world_transform"]==nxt["world_transform"] and
               prev["owner_status"]=="complete_bounded_graph" and not prev["hidden"] and not prev["filtered"],
               "ambiguous selected mesh linkage")
            require(r["class"]=="FacetedTopology8" and r["binding"]==2 and r["winding_rule"] and
              r["points"]==r["used_points"]==len(nxt["vertices"]) and r["normals"]==r["facets"]==len(nxt["triangles"]),"not authored binding2 exact")
            v=np.asarray(nxt["vertices"],dtype=float);t=np.asarray(nxt["triangles"])
            require(t.dtype.kind in "iu" and t.min()>=0 and t.max()<len(v) and np.isfinite(v).all(),"invalid raw geometry")
            tri=tf(v[t],nxt["world_transform"])
            groups.append((r,tri))
        refusal=[x for x in s["ordinary_diagnostics"] if x.endswith("unsupported faceted topology")]
        require(len(refusal)==len(groups) and len(s["ordinary_diagnostics"])==len(groups)+1 and
          any(x.endswith("nested detail-family filter requires view semantics") for x in s["ordinary_diagnostics"]),
          "unexpected source refusals")
        yield root,groups
def main():
    rvt,ref,probe=map(pathlib.Path,sys.argv[1:4])
    require(sha(rvt)==PINS[0] and sha(ref)==PINS[1],"pin mismatch")
    m=ifcopenshell.open(str(ref));ids={}
    for e in m.by_type("IfcElement"):
        if e.is_a() not in {"IfcSanitaryTerminal","IfcFurniture"}:continue
        if str(e.Tag).isdigit():ids[int(e.Tag)]=e
    out=[]
    for root,gg in raw_groups(probe):
        e=ids[root];ref_parts=direct_ref(e,m)
        require(len(ref_parts)==len(gg),"reference item count differs")
        rparts=list(ref_parts);matched=[];failed=[]
        for native,a in gg:
            found=None
            for k,(item,b) in enumerate(rparts):
                if len(a)!=len(b):continue
                if np.abs(a.reshape(-1,3).min(axis=0)-b.reshape(-1,3).min(axis=0)).max()>TOL or                    np.abs(a.reshape(-1,3).max(axis=0)-b.reshape(-1,3).max(axis=0)).max()>TOL:continue
                result=pair_exact(a,b)
                if result is not None:
                    found=(k,item,result);break
            if found is None:failed.append({"facets":len(a),"raw_bad_edges":native["raw_index_bad_edges"]});continue
            k,item,(bound,method)=found
            rparts.pop(k);matched.append({"facets":len(a),"bound_mm":bound*304.8,"method":method,
                 "raw_bad_edges":native["raw_index_bad_edges"]})
        row={"tag":root,"class":e.is_a(),"leaf_count":len(gg),"reference_leaf_count":len(ref_parts),
             "matched_count":len(matched),"matched_facets":sum(x["facets"] for x in matched),
             "worst_bound_mm":max((x["bound_mm"] for x in matched),default=None),
             "matched":matched,"refused":failed}
        out.append(row)
    print(json.dumps({"roots":len(out),"matched_roots":sum(x["leaf_count"]==x["matched_count"] for x in out),
        "matched_leaves":sum(x["matched_count"] for x in out),"source_leaves":sum(x["leaf_count"] for x in out),
        "matched_facets":sum(x["matched_facets"] for x in out),"worst_bound_mm":max(x["worst_bound_mm"] or 0 for x in out),
        "geometry_use":"source-authored surface, review-only; no quantity assertion"},sort_keys=True))
if __name__=="__main__":main()
