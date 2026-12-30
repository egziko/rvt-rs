#!/usr/bin/env python3
"""M17 independent public same-save WC: raw source vs direct IFC vs tessellator.

A complete face bijection proves a continuous correspondence bound for the
compared triangle surfaces, not a closed solid or native analytic fidelity.
No geometry is edited, no registration is fitted, and no quantities are inferred.
The two Nordic WC placements are a single family witness, not two families.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque, defaultdict
import gc
import hashlib
import itertools
import json
from pathlib import Path
import audit_m17_polygon_support as polygon_support
import sys

import numpy as np

FT_TO_MM = 304.8
# A small writer/placement roundoff allowance, never a shape-admission tolerance.
WRITER_CORNER_MM = 0.003048
# IfcOpenShell may weld nearby vertices independently of raw STEP writer.
# This diagnostic subset comparison does NOT relax the direct-source gate.
KERNEL_DIAGNOSTIC_CORNER_MM = 0.01
LEAF_CORNER_MM = 0.0001
ANALYTIC_OWNER = {1414271:(1414255,"ca6af8ab66fd41c7582280e48750fb048f8e867a45ca5243081a2adc8af3b4ed"),
                  2607843:(1415139,"0e21af07aea9263aada8c854ab17b8972957b7c9e12ccb2816d1e3faaa357e91")}
PERM_ORIENTED = ((0, 1, 2), (1, 2, 0), (2, 0, 1))
PERM_ALL = tuple(itertools.permutations(range(3)))
MAX_TRIANGLES = 10_000
PAIR_BUDGET = 30_000_000

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def checked_triangles(t):
    a = np.asarray(t)
    require(a.dtype.kind in "iuf" and a.ndim == 3 and a.shape[1:] == (3, 3)
            and 0 < len(a) <= MAX_TRIANGLES and np.isfinite(a).all(), "invalid triangle array")
    return a.astype(float, copy=False)

def face_bijection(left, right, limit_mm, oriented=True):
    """Maximum cardinality one-to-one facet match under explicit corner bound.

    Cyclic permutation preserves orientation; reversal is separate diagnostic.
    A complete matching (unique or not) gives a continuous set-of-surfaces
    bound via barycentric interpolation. Ambiguity forbids source-face identity
    claims, though not the geometric existence bound.
    """
    a, b = checked_triangles(left), checked_triangles(right)
    require(np.isfinite(limit_mm) and limit_mm >= 0 and len(a)*len(b) <= PAIR_BUDGET,
            "invalid match tolerance or work budget")
    tol = limit_mm / FT_TO_MM
    permutations = PERM_ORIENTED if oriented else PERM_ALL
    bcenter = b.mean(axis=1)
    edges = []
    # The centroid filter is permitted a small extra roundoff slack; the actual
    # corner gate below is not relaxed. Triangle count is bounded above.
    for row in a:
        near = np.flatnonzero(np.linalg.norm(bcenter-row.mean(axis=0),axis=1) <= tol+1e-12)
        if not len(near):
            edges.append([])
            continue
        other = b[near]
        es = np.min([np.linalg.norm(other[:,list(perm),:]-row,axis=2).max(axis=1)
                     for perm in permutations],axis=0)
        edges.append(sorted(((int(k),float(err)) for k,err in zip(near,es) if err <= tol),
                            key=lambda x:(x[1],x[0])))
    lmatch, rmatch = {}, {}
    # Iterative augmenting paths; no recursion-depth failures or greedy
    # one-face reuse in ambiguous duplicate geometry.
    for start in sorted(range(len(a)),key=lambda i:(len(edges[i]),i)):
        q = deque([start]); left_seen={start}; right_parent={}; free=None
        while q and free is None:
            i=q.popleft()
            for j,err in edges[i]:
                if j in right_parent: continue
                right_parent[j]=(i,err)
                if j not in rmatch:
                    free=j; break
                nxt=rmatch[j]
                if nxt not in left_seen:
                    left_seen.add(nxt); q.append(nxt)
        while free is not None:
            i,err=right_parent[free]
            prev=lmatch.get(i)
            lmatch[i]=(free,err);rmatch[free]=i
            free=None if prev is None else prev[0]
    complete = len(lmatch)==len(a)==len(b)
    max_mm=max((err*FT_TO_MM for _,err in lmatch.values()),default=None)
    return dict(left_triangles=len(a),right_triangles=len(b),matched=len(lmatch),
                left_unmatched=len(a)-len(lmatch),right_unmatched=len(b)-len(rmatch),
                left_ambiguous_candidates=sum(len(v)>1 for v in edges),
                matched_corner_max_mm=max_mm,complete_correspondence=complete,
                continuous_surface_correspondence_upper_mm=max_mm if complete else None,
                orientation_preserved=bool(oriented and complete)),lmatch

def exact_zero(tri):
    """Cross products in the exact dyadic arithmetic of the stored f64 rows."""
    # Evaluate every face exactly; a floating cross can round a nonzero
    # area to zero or introduce apparent area into a collinear face.
    ratios=[[float(x).as_integer_ratio() for x in p] for p in tri]
    den=max(d for point in ratios for _,d in point)
    p=[[n*(den//d) for n,d in point] for point in ratios]
    u=[p[1][k]-p[0][k] for k in range(3)]
    v=[p[2][k]-p[0][k] for k in range(3)]
    return all(u[i]*v[j]==u[j]*v[i] for i,j in ((0,1),(1,2),(2,0)))

def exact_position_topology(tri):
    """Exact binary64 position aliases are diagnostic, not native index identity."""
    tri=checked_triangles(tri)
    edges={}; facets=set(); duplicate=zero=loops=0
    for row in tri:
        keys=[tuple(map(float,p)) for p in row]
        facet=tuple(sorted(keys))
        duplicate+=facet in facets; facets.add(facet)
        zero+=exact_zero(row)
        for a,b in zip(keys,keys[1:]+keys[:1]):
            if a==b:
                loops+=1; continue
            k=min(a,b),max(a,b)
            n,s=edges.get(k,(0,0));edges[k]=(n+1,s+(1 if a<b else -1))
    return dict(triangles=len(tri),duplicate_position_facets=duplicate,
                exact_dyadic_zero_area_triangles=zero,identical_position_edge_occurrences=loops,
                boundary_edges=sum(n==1 for n,s in edges.values()),
                nonmanifold_edges=sum(n>2 for n,s in edges.values()),
                same_winding_two_use_edges=sum(n==2 and s!=0 for n,s in edges.values()),
                exact_position_bad_oriented_edges=sum(n!=2 or s!=0 for n,s in edges.values()),
                closed_solid_certified=False)

def setup(repo):
    global ifc, geom, placement, unit, m11, lab, common, volume, surface_distance
    sys.path.insert(0,str(repo/"tools/re"))
    sys.path.insert(0,str(repo/"bimcollect"))
    import ifcopenshell as ifc
    import ifcopenshell.geom as geom
    import ifcopenshell.util.placement as placement
    import ifcopenshell.util.unit as unit
    import audit_m11_faceted_surfaces as m11
    import audit_m12_faceted_lab as lab
    import ifc_common as common
    from mesh_bodies_vs_ifc import volume, surface_distance
    m11.np=np;m11.ifcopenshell=ifc
    m11.site_frame=common.site_frame;m11.lost_items=common.lost_items
    m11.volume=volume;m11.surface_distance=surface_distance
    lab.review=m11;lab.site_frame=common.site_frame;lab.lost_items=common.lost_items

def frame(model):
    sites=model.by_type("IfcSite")
    require(len(sites)==1 and sites[0].ObjectPlacement is not None,"expected one explicit IFC site placement")
    mat=np.asarray(placement.get_local_placement(sites[0].ObjectPlacement),dtype=float)
    scale=float(unit.calculate_unit_scale(model))
    require(mat.shape==(4,4) and np.isfinite(mat).all() and np.isfinite(scale) and scale>0,
            "invalid site frame")
    r=mat[:3,:3]
    require(np.allclose(r.T@r,np.eye(3),atol=1e-9,rtol=0) and np.linalg.det(r)>0
            and np.allclose(r[2],[0,0,1],atol=1e-9,rtol=0)
            and np.allclose(r[:,2],[0,0,1],atol=1e-9,rtol=0),"unsupported site rotation")
    return dict(unit_scale_to_metre=scale,origin_m=(mat[:3,3]*scale).tolist(),
                rotation=mat[:3,:3].tolist(),registration_fitted=False)

def body_leaf_items(e):
    reps=[r for r in (e.Representation.Representations if e.Representation else ())
          if r.RepresentationIdentifier=="Body"]
    require(len(reps)==1 and not getattr(e,"IsDecomposedBy",()) and not getattr(e,"IsNestedBy",()),
            "one nonassembled Body required")
    leaves=[]
    def walk(item, chain):
        require(item.id() not in chain,"cyclic map")
        if item.is_a("IfcMappedItem"):
            for inner in item.MappingSource.MappedRepresentation.Items:
                walk(inner,(*chain,item.id()))
        else:leaves.append(item.id())
    for i in reps[0].Items:walk(i,())
    require(leaves and len(set(leaves))==len(leaves),"ambiguous or repeated Body leaf")
    return reps[0],leaves

def product(model,root):
    guid=m11.WITNESSES[root]
    e=model.by_guid(guid)
    require(e.is_a("IfcSanitaryTerminal") and str(e.Tag)==str(root),"class/Tag/GUID mismatch")
    require(sum(x.GlobalId==guid for x in model.by_type("IfcElement"))==1,"nonunique GlobalId")
    require(sum(str(x.Tag)==str(root) for x in model.by_type("IfcSanitaryTerminal"))==1,
            "nonunique class Tag")
    return e

def target_properties(e,root,candidate=False,reference=False):
    q=[];geo=[]
    for rel in getattr(e,"IsDefinedBy",()) or ():
        if not rel.is_a("IfcRelDefinesByProperties"):continue
        d=rel.RelatingPropertyDefinition
        if d.is_a("IfcElementQuantity"):q.append((d.Name,len(d.Quantities)))
        if d.is_a("IfcPropertySet") and d.Name=="RvtElementRecordGeometry":
            geo.append(d)
    if reference:
        require(not q,"pinned WC reference unexpectedly has quantity relations")
        return {"element_quantity_sets":0}
    require(len(geo)==1,"missing or ambiguous record geometry pset")
    props={}
    for x in geo[0].HasProperties:
        require(x.Name not in props,"duplicate record geometry property")
        if x.is_a("IfcPropertySingleValue") and x.NominalValue is not None:
            props[x.Name]=x.NominalValue.wrappedValue
    if candidate:
        require(props.get("BodySource")==lab.REVIEW and props.get("GeometryReviewRequired") is True
                and props.get("ProfileResolved") is False
                and props.get("GeometryReviewPolicy")=="M17 pinned mixed native sanitary surface review only; not proven closed; no new quantities",
                "actual candidate does not carry the exact M17 review policy")
        aid,asha=ANALYTIC_OWNER[root]
        expected={f"{root}:{m11.ROOT_SOURCE_SHA[root]}",f"1414247:{m11.FACET_OWNER_SHA}",f"{aid}:{asha}"}
        actual=str(props.get("GeometryReviewNativeSourceOwners","")).split(";")
        require(len(actual)==len(expected) and set(actual)==expected and
                props.get("GeometryReviewNativeCarrierCount")==1,
                "actual candidate source owner/carrier marker mismatch")
        return {"element_quantity_sets":len(q),"exact_source_owner_hashes":True,
                "native_authored_carriers":1,"explicit_review_only":True}
    require(props.get("BodySource") in lab.BOX and
            props.get("SavedMeshRefusal")=="partial: unsupported faceted topology",
            "baseline not the pinned unsupported faceted-box case")
    return {"element_quantity_sets":len(q),"body_source":props["BodySource"],
            "recorded_mesh_refusal":props["SavedMeshRefusal"]}

def product_mesh(model,root,reference=False):
    e=product(model,root)
    rep,leaves=body_leaf_items(e)
    st=geom.settings();st.set("use-world-coords",True)
    shape=geom.create_shape(st,e,rep)
    v=np.asarray(shape.geometry.verts,dtype=float).reshape(-1,3)
    faces=np.asarray(shape.geometry.faces)
    require(faces.dtype.kind in "iu" and faces.size and faces.size%3==0 and np.isfinite(v).all(),
            "invalid kernel body arrays")
    faces=faces.reshape(-1,3)
    require(faces.min()>=0 and faces.max()<len(v),"invalid kernel face indices")
    tri=checked_triangles(common.site_frame(model)(v)[faces])
    ids=np.asarray(shape.geometry.item_ids)
    require(ids.shape==(len(tri),) and ids.dtype.kind in "iu" and set(ids.tolist())==set(leaves),
            "meshing omitted or mixed Body leaves")
    by_item={int(i):tri[ids==i] for i in np.unique(ids)}
    if reference:
        f,a=m11.REFERENCE_ITEMS[root]
        require(set(by_item)=={f,a} and len(by_item[f])==390 and len(by_item[a])==140
                and all(model.by_id(i).is_a("IfcPolygonalFaceSet") for i in by_item),
                "pinned native body item identity/triangle count mismatch")
    return tri,by_item

def serialized_mesh_triangles(path,leaf_ids):
    """Exact writer six-decimal metres parsed as integer micrometres.

    Scope only the candidate's actual selected Body leaves; compare
    ordered direct-index triangles to independent kernel matching.
    """
    from audit_m15_degenerate import FACE,POINT,NUMBER,INDEX,triples,micrometers
    wanted=set(leaf_ids);result={};prior=b""
    with Path(path).open("rb") as f:
        for line in f:
            if line.startswith(b"#") and b"=IFCTRIANGULATEDFACESET(" in line:
                prefix=line.split(b"=",1)[0]
                fid=int(prefix[1:])
                if fid in wanted:
                    face=FACE.fullmatch(line);pt=POINT.fullmatch(prior)
                    require(face is not None and pt is not None and
                            pt.group(1)==face.group(2) and fid not in result,
                            "selected raw IFC point/face identity mismatch")
                    coords=triples(pt.group(2),NUMBER,micrometers)
                    idx=triples(face.group(4),INDEX,int)
                    require(idx and all(1<=i<=len(coords) for t in idx for i in t),
                            "selected raw IFC triangle index bounds")
                    result[fid]=[tuple(coords[i-1] for i in t) for t in idx]
            prior=line
    require(set(result)==wanted,"missing selected raw IFC triangles")
    return result

def serialized_omissions(triangles,lost):
    from audit_m15_degenerate import cross_is_zero
    canonical=[tuple(sorted(t)) for t in triangles]
    counts=Counter(canonical)
    z=[cross_is_zero(*t) for t in triangles]
    require(all(0<=i<len(z) for i in lost),"unmeshed facet ordinal outside raw IFC")
    return {"all_direct_ifc_serialized_zero_area_triangles":sum(z),
            "all_direct_ifc_duplicate_position_group_members":sum(counts[k]>1 for k in canonical),
            "unmeshed_ifc_serialized_exact_zero_triangles":sum(z[i] for i in lost),
            "unmeshed_ifc_duplicate_position_group_members":sum(counts[canonical[i]]>1 for i in lost),
            "unmeshed_ifc_nonzero_not_duplicate_group_members":sum(not z[i] and counts[canonical[i]]==1 for i in lost)}

def reference_leaf_polygons(model,root):
    e=product(model,root)
    rep,_=body_leaf_items(e)
    leaf_id=m11.REFERENCE_ITEMS[root][0]
    paths=[]
    def walk(item,m,chain):
        require(item.id() not in chain,"cyclic reference polygon mapping")
        if item.is_a("IfcMappedItem"):
            mm=m@placement.get_mappeditem_transformation(item)
            for inner in item.MappingSource.MappedRepresentation.Items:walk(inner,mm,(*chain,item.id()))
        elif item.id()==leaf_id:paths.append((item,m))
    m=placement.get_local_placement(e.ObjectPlacement)
    for item in rep.Items:walk(item,m,())
    require(len(paths)==1,"ambiguous reference polygon leaf")
    item,m=paths[0]
    require(item.is_a("IfcPolygonalFaceSet") and not item.PnIndex and
            np.asarray(m).shape==(4,4) and np.isfinite(m).all(),"invalid native polygon item transform")
    xyz=np.asarray(item.Coordinates.CoordList,dtype=float)
    require(xyz.shape==(255,3) and np.isfinite(xyz).all(),"pinned native polygon vertex inventory mismatch")
    world=(xyz@m[:3,:3].T+m[:3,3])*unit.calculate_unit_scale(model)
    coord=common.site_frame(model)(world)
    polygons=[]
    for f in item.Faces:
        require(f.is_a()=="IfcIndexedPolygonalFace","unsupported polygon hole/face")
        poly=[int(x)-1 for x in f.CoordIndex]
        require(all(0<=x<len(xyz) for x in poly),"polygon index bounds")
        if np.linalg.det(m[:3,:3])<0:poly.reverse()
        polygons.append(poly)
    require(len(polygons)==166,"pinned native polygon count mismatch")
    return coord,polygons

def source_geometry(probe):
    grouped=defaultdict(list)
    with probe.open() as f:
        for line in f:
            row=json.loads(line)
            if row.get("kind") != "release":grouped[row["root"]].append(row)
    out={}
    for root,release,selection,topology,carrier,raw,ordinary,faceted,proposed in m11.read_probe(probe):
        aid,asha=ANALYTIC_OWNER[root]
        rows=grouped[root]
        owners=[r for r in rows if r["kind"]=="carrier" and r["source_owner"]==aid and r["object_index"]==114]
        require(len(owners)==1 and owners[0]["class"]=="Geometry" and
                owners[0]["source"]["body_sha256"]==asha and
                owners[0]["owner_status"]=="complete_bounded_graph" and
                owners[0]["owner_identity"]["element_id"]==aid and
                not owners[0]["filtered"] and not owners[0]["hidden"],
                "exact analytic carrier owner/visibility/source mismatch")
        prim=[r for r in rows if r["kind"]=="ordinary_mesh"]
        require(len(prim)==12 and len({r["face_tag"] for r in prim})==12 and
                all(r["source_owner"]==aid and r["carrier_index"]==114 for r in prim) and
                sum(len(r["triangles"]) for r in prim)==586,
                "exact ordinary source carrier/face inventory mismatch")
        out[root]=(ordinary,faceted,proposed)
    require(set(out)==set(m11.WITNESSES),"source probe scope")
    return out

def visual_score(left,right):
    result=m11.score(left,right)
    for side in ("candidate","reference"):
        # Even a mathematically closed approximate box is not a valid
        # quantity witness. Do not publish a volume computed from it.
        result[side].pop("volume_cuft",None)
    result["solid_volume_certified"]=False
    return result

def diagnostics_delta(a,b):
    """Report key paths only; no raw model-property or diagnostic text."""
    changes=[]
    def walk(x,y,p):
        if type(x)!=type(y):
            changes.append(p);return
        if isinstance(x,dict):
            for k in sorted(x.keys()|y.keys()):
                if k not in x or k not in y:changes.append(p+"/"+k)
                else:walk(x[k],y[k],p+"/"+k)
        elif isinstance(x,list):
            if len(x)!=len(y):changes.append(p+"/#length")
            for i,(v,w) in enumerate(zip(x,y)):walk(v,w,p+"/"+str(i))
        elif x!=y:changes.append(p)
    walk(a,b,"")
    return changes

def run(args):
    setup(args.repo)
    require(digest(args.rvt)==m11.PIN_RVT and digest(args.reference)==m11.PIN_REF,
            "pinned public same-save source/reference mismatch")
    base=args.baseline
    can=args.candidate
    baseifc=base/"model.ifc"
    require(baseifc.is_file(),"baseline model.ifc missing")
    if args.require_m15_baseline:
        require(digest(baseifc)==m11.PIN_BASELINE,"expected exact M15 recovery baseline")
    targets=set(m11.WITNESSES)
    source=source_geometry(args.probe) if args.probe else {}
    if can:
        require(source,"actual review candidate requires exact native probe")
    rows={i:{"tag":i,"guid":m11.WITNESSES[i]} for i in targets}
    models=[("baseline",baseifc,False),("reference",args.reference,True)]
    if can: models.append(("candidate",can/"model.ifc",False))
    frames={};meshes={};direct={};parts={};polygons={};leaf_order={};serialized={}
    for name,path,ref in models:
        model=ifc.open(str(path));frames[name]=frame(model)
        for root in sorted(targets):
            rows[root][name+"_source_marker"]=target_properties(product(model,root),root,
                candidate=(name=="candidate"),reference=ref)
            t,by_item=product_mesh(model,root,reference=ref)
            meshes[name,root]=t;parts[name,root]=by_item
            if ref:polygons[root]=reference_leaf_polygons(model,root)
            if name=="candidate":
                e=product(model,root)
                require(all(model.by_id(i).is_a("IfcTriangulatedFaceSet") for i in by_item),
                        "review candidate has non-authored triangle items")
                direct[root]=checked_triangles(lab.direct_candidate(model,e.GlobalId,root,e.is_a()))
                leaf_order[root]=body_leaf_items(e)[1]
        if name=="candidate":
            # Candidate Body leaves cannot be shared by any off-scope product.
            leaf_by_root={root:set(parts[name,root]) for root in targets}
            all_ids=set.union(*leaf_by_root.values())
            others=0
            for e in model.by_type("IfcProduct"):
                if e.GlobalId in set(m11.WITNESSES.values()):continue
                if not e.Representation:continue
                if all_ids.intersection(x.id() for x in common.body_leaves(e)):
                    others+=1
            require(others==0,"candidate triangle leaf shared by off-scope product")
            serialized=serialized_mesh_triangles(path,all_ids)
        del model;gc.collect()
    for root in sorted(targets):
        row=rows[root];r=meshes["reference",root];b=meshes["baseline",root]
        row["baseline"]=visual_score(b,r)
        require(len(b)==12,"pinned WC baseline is not a 12-triangle approximate box")
        row["reference_item_triangles"]={str(i):len(t) for i,t in parts["reference",root].items()}
        row["reference_topology_exact_positions"]=exact_position_topology(r)
        if source:
            ordinary,leaf,whole=source[root]
            ref_leaf,ref_ordinary=m11.REFERENCE_ITEMS[root]
            native_parts=parts["reference",root]
            row["source_raw_whole"]=visual_score(whole,r)
            row["source_ordinary_surface"]=visual_score(ordinary,native_parts[ref_ordinary])
            paired,_=face_bijection(leaf,native_parts[ref_leaf],LEAF_CORNER_MM,oriented=False)
            oriented,_=face_bijection(leaf,native_parts[ref_leaf],LEAF_CORNER_MM,oriented=True)
            # The native reference really contains 166 merged polygons, not
            # the source 390 triangles. Different valid diagonals must not
            # masquerade as missing authored surface.
            row["source_authored_leaf_reference_triangle_bijection"]=paired
            row["source_authored_leaf_reference_triangle_winding"]=oriented
            row["source_authored_leaf_reference_sampled"]=visual_score(leaf,native_parts[ref_leaf])
            require(row["source_authored_leaf_reference_sampled"]["worst_sample_mm"]<=LEAF_CORNER_MM,
                    "authored leaf rich sampled reference witness failed")
            xyz,poly=polygons[root]
            pp=polygon_support.compare(leaf,native_parts[ref_leaf],xyz,poly,LEAF_CORNER_MM/FT_TO_MM)
            for k in ("source_corner_max_ft","kernel_corner_max_ft","max_reference_plane_offset_ft","numerical_continuous_surface_upper_ft"):
                pp[k[:-3]+"_mm"]=None if pp[k] is None else pp[k]*FT_TO_MM
            row["source_authored_leaf_reference_polygon_support"]=pp
        if can:
            d=direct[root];k=meshes["candidate",root]
            ordinary,leaf,whole=source[root]
            rawmatch,rawpairs=face_bijection(d,whole,WRITER_CORNER_MM,oriented=True)
            row["direct_ifc_source_correspondence"]=rawmatch
            require(rawmatch["complete_correspondence"],"actual direct IFC missing, added or reoriented source facets")
            row["direct_ifc_source_topology"]=exact_position_topology(d)
            strict_kernel,_=face_bijection(k,d,WRITER_CORNER_MM,oriented=True)
            kernelmatch,kpairs=face_bijection(k,d,KERNEL_DIAGNOSTIC_CORNER_MM,oriented=True)
            require(kernelmatch["left_unmatched"]==0,"IFC tessellator emitted unmatched/reoriented candidate facets at separate diagnostic bound")
            kernelmatch["strict_writer_corner_bound_mm"]=WRITER_CORNER_MM
            kernelmatch["strict_writer_bound_matched_kernel_triangles"]=strict_kernel["matched"]
            kernelmatch["kernel_only_diagnostic_corner_bound_mm"]=KERNEL_DIAGNOSTIC_CORNER_MM
            kernelmatch["all_kernel_triangles_oriented_subset_matched"]=True
            kernelmatch["kernel_vs_direct_sampled_surface_max_mm"]=visual_score(k,d)["worst_sample_mm"]
            used={j for j,_ in kpairs.values()}
            lost=[i for i in range(len(d)) if i not in used]
            kernelmatch["unmeshed_direct_ifc_triangles"]=len(lost)
            kernelmatch["unmeshed_direct_ifc_exact_dyadic_zeros"]=sum(exact_zero(d[i]) for i in lost)
            rawstep=[t for lid in leaf_order[root] for t in serialized[lid]]
            require(len(rawstep)==len(d),"direct IFC triangle count differs from raw ordered STEP rows")
            kernelmatch.update(serialized_omissions(rawstep,lost))
            if lost:
                n=np.cross(d[lost,1]-d[lost,0],d[lost,2]-d[lost,0])
                kernelmatch["unmeshed_direct_ifc_total_sampled_facet_area_mm2"]=float(np.linalg.norm(n,axis=1).sum()*.5*FT_TO_MM**2)
            else:
                kernelmatch["unmeshed_direct_ifc_total_sampled_facet_area_mm2"]=0.
            row["kernel_vs_direct_correspondence"]=kernelmatch
            row["candidate_kernel_surface"]=visual_score(k,r)
            row["candidate_direct_surface"]=visual_score(d,r)
            # Separate exact authored leaf proof. Use only source matched direct
            # facets, never select the native reference subset by closest fit.
            leaf_start=len(ordinary)
            emitted_leaf=np.asarray([d[i] for i,(j,_) in sorted(rawpairs.items()) if j>=leaf_start])
            leaf_match,_=face_bijection(emitted_leaf,leaf,WRITER_CORNER_MM,oriented=True)
            require(leaf_match["complete_correspondence"],"candidate authored leaf omitted or reordered")
            row["direct_authored_leaf_source_correspondence"]=leaf_match
            bound=pp["numerical_continuous_surface_upper_ft"]
            row["direct_authored_leaf_reference_continuous_upper_mm"]=(
                leaf_match["continuous_surface_correspondence_upper_mm"]+bound*FT_TO_MM
                if bound is not None else None)
            row["native_whole_body_closed_solid_certified"]=False
    result={"scope":"two selected placements of one exact Nordic same-save WC family; visual review only",
            "source_rvt_sha256":m11.PIN_RVT,"reference_ifc_sha256":m11.PIN_REF,
            "baseline_ifc_sha256":digest(baseifc),"frames":frames,
            "candidate_compared":bool(can),"rows":[rows[i] for i in sorted(targets)],
            "native_reference_export_is_tessellation_not_analytic_surface_or_volume_oracle":True,
            "no_geometry_or_quantity_edits_performed_by_audit":True}
    if args.probe: result["source_probe_sha256"]=digest(args.probe)
    if can:
        result["candidate_ifc_sha256"]=digest(can/"model.ifc")
        tags,changed,semantic=lab.semantic(baseifc,can/"model.ifc",targets,set())
        require(changed==set(tags.values()) and semantic["recovered"]==len(targets),"wrong actual review scope")
        for name in ("takeoff.json","colors.json"):
            require(digest(base/name)==digest(can/name),"review sidecar changed: "+name)
        result["semantic_gate"]=semantic
        result["takeoff_byte_identical"]=True;result["colors_byte_identical"]=True
        result["diagnostic_changed_paths"]=diagnostics_delta(
            json.loads((base/"diagnostics.json").read_text()),
            json.loads((can/"diagnostics.json").read_text()))
        result["worst_baseline_sample_mm"]=max(r["baseline"]["worst_sample_mm"] for r in rows.values())
        result["worst_candidate_kernel_sample_mm"]=max(r["candidate_kernel_surface"]["worst_sample_mm"] for r in rows.values())
        result["worst_candidate_direct_sample_mm"]=max(r["candidate_direct_surface"]["worst_sample_mm"] for r in rows.values())
        result["max_writer_continuous_source_correspondence_bound_mm"]=max(r["direct_ifc_source_correspondence"]["continuous_surface_correspondence_upper_mm"] for r in rows.values())
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent)
    for x in ("rvt","reference","baseline"):
        p.add_argument("--"+x,required=True,type=Path)
    p.add_argument("--candidate",type=Path);p.add_argument("--probe",type=Path)
    p.add_argument("--require-m15-baseline",action="store_true",
                   help="Verify prior exact baseline before independent shape scoring (not A/B with different flags)")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.output:require(not a.output.exists(),"refusing output overwrite")
    data=json.dumps(run(a),allow_nan=False,indent=2,sort_keys=True)+"\n"
    if a.output:
        with a.output.open("x",encoding="utf-8") as f:f.write(data)
    else:print(data,end="")
if __name__=="__main__":main()
