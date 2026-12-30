#!/usr/bin/env python3
"""M12 isolated source-selected faceted-review IFC A/B oracle.

Pinned public fixtures only. Output stays local for FlowBIM, whose models have
no redistribution license. No source, geometry, or quantity is modified.
Strict surface scores are sampled (all vertices/centroids/edge midpoints);
closedness is an oriented edge-incidence test, not proof of solid validity.
"""
import argparse, collections, functools, gc, hashlib, json, math, pathlib, sys
import ifcopenshell, ifcopenshell.geom
import numpy as np

PINS={
 "office":("747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906","b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382",
    {1414271,2607843},set()),
 "flowbim":("eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654","c9e2986c0f349b3aee0973a15d598c9fc82955e0b4d75b4e8ff99808be767342",
    None,None),
}
REVIEW="research_review_native_faceted_surface"
BOX={"partition_element_record_bbox","partition_beam_box_along_axis","partition_family_instance_turned_box","partition_family_instance_oriented_box"}
ALLOWED_CLASSES={"IfcSanitaryTerminal","IfcFurniture"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def digest(obj):
    return hashlib.sha256(json.dumps(obj,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def snapshot(path):
    f=ifcopenshell.open(str(path));visiting=set()
    def val(v,rootref=False):
        if isinstance(v,ifcopenshell.entity_instance):
            if not v.id():return ("typed",v.is_a(),val(v.wrappedValue,rootref))
            if rootref and v.is_a("IfcRoot"):return ("root",v.is_a(),v.GlobalId)
            return ("entity",entity(v.id()))
        if isinstance(v,(tuple,list)):return [val(x,rootref) for x in v]
        return v
    @functools.lru_cache(maxsize=None)
    def entity(i):
        require(i not in visiting,"cyclic forward IFC graph");visiting.add(i)
        try:
            e=f.by_id(i)
            return digest([e.is_a(),[val(x) for x in e]])
        finally:visiting.remove(i)
    products={}
    for e in f.by_type("IfcProduct"):
        require(e.GlobalId not in products,"duplicate product GUID")
        products[e.GlobalId]={"meta":[e.is_a(),getattr(e,"Tag",None),e.Name,e.Description,getattr(e,"ObjectType",None),getattr(e,"PredefinedType",None)],
           "placement":val(e.ObjectPlacement),"repr":val(e.Representation)}
    qs=collections.defaultdict(list);ps=collections.defaultdict(list);relations=collections.Counter();review={}
    for e in f.by_type("IfcRelationship"):
        relations[digest([e.is_a(),[val(x,rootref=True) for x in e]])]+=1
        if not e.is_a("IfcRelDefinesByProperties"):continue
        d=e.RelatingPropertyDefinition
        require(isinstance(d,ifcopenshell.entity_instance),"unsupported pset select")
        for obj in e.RelatedObjects:
            key=(obj.GlobalId,d.is_a(),d.Name)
            (qs if d.is_a("IfcElementQuantity") else ps)[key].append(entity(d.id()))
            if d.is_a("IfcPropertySet") and d.Name=="RvtElementRecordGeometry":
                require(obj.GlobalId not in review,"duplicate record geometry pset")
                props={}
                for p in d.HasProperties:
                    require(p.Name not in props,"duplicate record property")
                    props[p.Name]=val(p.NominalValue) if p.is_a("IfcPropertySingleValue") else val(p)
                review[obj.GlobalId]=props
    for x in f.by_type("IfcTypeObject"):
        for d in x.HasPropertySets or ():
            key=(x.GlobalId,d.is_a(),d.Name)
            (qs if d.is_a("IfcElementQuantity") else ps)[key].append(entity(d.id()))
    allqs=collections.Counter(entity(x.id()) for x in f.by_type("IfcElementQuantity"))
    types={x.GlobalId:entity(x.id()) for x in f.by_type("IfcTypeObject")}
    context=sorted((x.GlobalId,val(x.UnitsInContext),val(x.RepresentationContexts)) for x in f.by_type("IfcProject"))
    entity.cache_clear(); del f;gc.collect()
    return dict(products=products,qs={k:sorted(v) for k,v in qs.items()},ps={k:sorted(v) for k,v in ps.items()},review=review,allqs=allqs,types=types,relations=relations,context=context)
def wrapped(x):
    return x[-1] if isinstance(x,(tuple,list)) and x[0]=="typed" else x
def scope_guid(s,ids):
    out={}
    for g,e in s["products"].items():
        cls,tag=e["meta"][:2]
        if tag is None or not str(tag).isdigit() or int(tag) not in ids or cls not in ALLOWED_CLASSES:continue
        tag=int(tag);require(tag not in out,"duplicate selected class/Tag")
        out[tag]=g
    require(set(out)==ids,"selected identities missing")
    return out
def discover_flowbim_targets(baseline,reference):
    # No fixture-derived identifiers are stored in the source. Derive exact
    # unique same-save class/GUID/Tag matches from downloaded local inputs.
    a=ifcopenshell.open(str(baseline));b=ifcopenshell.open(str(reference))
    selected=set();negative=set()
    for e in a.by_type("IfcElement"):
        if e.is_a() not in ALLOWED_CLASSES or not str(getattr(e,"Tag","")).isdigit():continue
        try: re=b.by_guid(e.GlobalId)
        except RuntimeError: continue
        if re.is_a()!=e.is_a() or str(re.Tag)!=str(e.Tag):continue
        matches=[]
        for rel in e.IsDefinedBy:
            if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.is_a("IfcPropertySet") and rel.RelatingPropertyDefinition.Name=="RvtElementRecordGeometry":
                matches.append(rel.RelatingPropertyDefinition)
        require(len(matches)==1,"ambiguous candidate record pset")
        props={p.Name:p.NominalValue.wrappedValue for p in matches[0].HasProperties
                if p.is_a("IfcPropertySingleValue") and p.NominalValue is not None}
        tag=int(e.Tag)
        if props.get("BodySource") in BOX and props.get("SavedMeshRefusal")=="partial: unsupported faceted topology":
            require(tag not in selected and tag not in negative,"ambiguous Tag")
            selected.add(tag)
        elif props.get("BodySource") in BOX and props.get("SavedMeshRefusal"):
            require(tag not in selected and tag not in negative,"ambiguous negative Tag")
            negative.add(tag)
    require(len(selected)==11 and len(negative)==1,"pinned candidate scope mismatch")
    return selected,negative

def semantic(before,after,targets,negative):
    a=snapshot(before);b=snapshot(after)
    tags=scope_guid(a,targets|negative);target_guid={tags[x] for x in targets};p=a["products"];q=b["products"]
    require(p.keys()==q.keys(),"lost/added products")
    require(all(p[g]["meta"]==q[g]["meta"] for g in p),"metadata changed")
    require(all(p[g]["placement"]==q[g]["placement"] for g in p),"placement changed")
    changed={g for g in p if p[g]["repr"]!=q[g]["repr"]}
    require(changed<=target_guid,"representation changed outside exact permitted source targets")
    require(a["qs"]==b["qs"] and a["allqs"]==b["allqs"],"quantity sets or associations changed")
    require(a["context"]==b["context"],"project context or units changed")
    require(a["relations"]==b["relations"],"relationships changed")
    require(a["types"]==b["types"],"type objects changed")
    changedps={k for k in a["ps"].keys()|b["ps"].keys() if a["ps"].get(k)!=b["ps"].get(k)}
    require(all(g in changed and cls=="IfcPropertySet" and name=="RvtElementRecordGeometry" for g,cls,name in changedps),
        "nonallowed Pset changed")
    approved={"BodySource","ProfileResolved","SavedMeshRefusal","GeometryReviewRequired","GeometryReviewPolicy","GeometryReviewNativeSourceOwners","GeometryReviewNativeCarrierCount"}
    for tag,g in tags.items():
        if g not in changed:continue
        x=a["review"].get(g,{});y=b["review"].get(g,{})
        require(wrapped(x.get("BodySource")) in BOX and wrapped(x.get("SavedMeshRefusal"))=="partial: unsupported faceted topology",
            "baseline not unsupported native faceted box")
        require(wrapped(y.get("BodySource"))==REVIEW and wrapped(y.get("GeometryReviewRequired")) is True and
            "no new quantities" in str(wrapped(y.get("GeometryReviewPolicy"))),"candidate not explicitly marked review-only")
        require(all(x.get(k)==y.get(k) for k in x.keys()|y.keys() if k not in approved),"other target property changed")
    return tags,changed,{"products":len(p),"exact_globalids_and_metadata":len(p),"exact_placements":len(p),
      "exact_representation_outside_recovered":len(p)-len(changed),"recovered":len(changed),
      "quantity_associations_exact":len(a["qs"]),"all_quantity_sets_exact":True,
      "relations_exact":True,"type_objects_exact":True,"units_context_exact":True,
      "only_allowed_target_psets_changed":True,"negative_unchanged":len(negative)}
def same_takeoff(before,after,targets):
    a=json.load(open(before));b=json.load(open(after))
    require({k:v for k,v in a.items() if k!="elements"}=={k:v for k,v in b.items() if k!="elements"},"takeoff metadata/coverage/recovery changed")
    require(len(a["elements"])==len(b["elements"]),"takeoff row count changed")
    for x,y in zip(a["elements"],b["elements"]):
        ignore={"geometry_source","bounding_box_approximation"} if str(x.get("element_id","")).isdigit() and int(x["element_id"]) in targets else set()
        require({k:v for k,v in x.items() if k not in ignore}=={k:v for k,v in y.items() if k not in ignore},"nonallowed takeoff value changed")
def mesh(model,guid,tag,cls):
    e=model.by_guid(guid)
    require(e is not None and e.is_a()==cls and str(e.Tag)==str(tag),"reference identity mismatch")
    require(e.Representation and not getattr(e,"IsDecomposedBy",()) and not getattr(e,"IsNestedBy",()),"not single represented product")
    require(sum(x.RepresentationIdentifier=="Body" for x in e.Representation.Representations)==1,"ambiguous reference body")
    st=ifcopenshell.geom.settings();st.set("use-world-coords",True)
    shape=ifcopenshell.geom.create_shape(st,e)
    require(not lost_items(st,e,shape.geometry.item_ids),"lost body items")
    v=np.asarray(shape.geometry.verts,dtype=float).reshape(-1,3);t=np.asarray(shape.geometry.faces,dtype=np.int64).reshape(-1,3)
    require(len(v) and len(t) and np.isfinite(v).all() and t.min()>=0 and t.max()<len(v),"invalid body")
    tri=site_frame(model)(v)[t]
    ids=np.asarray(shape.geometry.item_ids,dtype=np.int64)
    require(len(ids)==len(tri),"missing native body item identity")
    parts=[review.census_mesh(tri[ids==i]) for i in np.unique(ids)]
    return tri,parts
def exact_triangles(c,r):
    # A unique matching set of quantized facets permits an actual continuous
    # bound by matching corresponding vertices and using barycentric weights.
    # This is an optimization only; when matching fails, full sampled scoring.
    if len(c)!=len(r):return None
    def sorted_faces(t):
        keys=np.rint(t*1e5).astype(np.int64)
        rows=[]
        for k,v in zip(keys,t):
            order=sorted(range(3),key=lambda i:tuple(k[i]))
            key=tuple(tuple(k[i]) for i in order)
            if len(set(key))!=3:return None
            rows.append((key,v[order]))
        rows.sort(key=lambda x:x[0])
        if len(set(x[0] for x in rows))!=len(rows):return None
        return rows
    ca,ra=sorted_faces(c),sorted_faces(r)
    if ca is None or ra is None or any(x[0]!=y[0] for x,y in zip(ca,ra)):return None
    return float(max(np.linalg.norm(x[1]-y[1],axis=1).max() for x,y in zip(ca,ra))*304.8)
def score(c,r):
    a,b=review.census_mesh(c),review.census_mesh(r)
    bound=exact_triangles(c,r)
    if bound is not None:
        return {"candidate":a,"reference":b,"matched_facets_continuous_upper_mm":bound,
                "worst_sample_or_upper_mm":bound,"reference_vertices_or_upper_mm":bound,
                "candidate_vertices_or_upper_mm":bound}
    m=review.score(c,r)
    return {"candidate":a,"reference":b,"worst_sample_or_upper_mm":m["worst_sample_mm"],
            "reference_vertices_or_upper_mm":m["reference_vertices_to_candidate_mm"],
            "candidate_vertices_or_upper_mm":m["candidate_vertices_to_ref_mm"],
            "candidate_to_reference_samples_mm":m["candidate_to_ref_mm"],
            "reference_to_candidate_samples_mm":m["ref_to_candidate_mm"]}
def direct_candidate(model,guid,tag,cls):
    # Review exporter writes indexed triangles, no asserted closedness.
    import ifcopenshell.util.placement as pl
    import ifcopenshell.util.unit as un
    e=model.by_guid(guid);require(e.is_a()==cls and str(e.Tag)==str(tag),"candidate identity mismatch")
    body=[r for r in e.Representation.Representations if r.RepresentationIdentifier=="Body"]
    require(len(body)==1,"one candidate Body required")
    root=pl.get_local_placement(e.ObjectPlacement);out=[]
    def walk(i,m,path):
        require(i.id() not in path,"cyclic mapped candidate")
        if i.is_a("IfcMappedItem"):
            mm=m@pl.get_mappeditem_transformation(i)
            for n in i.MappingSource.MappedRepresentation.Items:walk(n,mm,(*path,i.id()))
        elif i.is_a("IfcTriangulatedFaceSet"):
            require(i.Closed is not True,"candidate asserts solid closedness")
            require(not i.PnIndex,"unsupported candidate point remapping")
            v=np.asarray(i.Coordinates.CoordList,dtype=float);t=np.asarray(i.CoordIndex)
            require(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all()
               and t.ndim==2 and t.shape[1]==3 and t.dtype.kind in "iu"
               and len(t)>0 and t.min()>=1 and t.max()<=len(v),"invalid candidate indexed triangles")
            a=v[t-1]@m[:3,:3].T+m[:3,3]
            if np.linalg.det(m[:3,:3])<0:a=a[:,[0,2,1]]
            a=site_frame(model)((a*un.calculate_unit_scale(model)).reshape(-1,3)).reshape(-1,3,3)
            out.append(a)
        else:raise ValueError("candidate review body not authored triangles")
    for i in body[0].Items:walk(i,root,())
    return np.concatenate(out,axis=0)

def flowbim_direct_scores(a,tags,changed):
    # The native same-save reference consists of explicit FaceBasedSurfaceModel
    # triangles. Compare emitted IFC triangles in source order to exact native
    # raw selected leaves, then pair every raw leaf to every native reference
    # connected face set. The sum of matched corner bounds proves a continuous
    # surface upper bound, avoiding expensive 618k x 618k sampling.
    import m12_flowbim_direct_facet_audit as raw
    bc=ifcopenshell.open(str(a.baseline));cc=ifcopenshell.open(str(a.candidate))
    rf=ifcopenshell.open(str(a.reference))
    rows=[]
    for tag,gg in raw.raw_groups(a.raw_probe):
        guid=tags[tag]
        if guid not in changed:continue
        cl=bc.by_guid(guid).is_a();require(rf.by_guid(guid).is_a()==cl and str(rf.by_guid(guid).Tag)==str(tag),"reference identity")
        refparts=raw.direct_ref(rf.by_guid(guid),rf)
        require(len(refparts)==len(gg),"reference leaf count mismatch")
        can=direct_candidate(cc,guid,tag,cl)
        require(len(can)==sum(len(t) for _,t in gg),"candidate lost source triangles")
        offset=0;rleft=list(refparts);ref_order=[];bounds=[];raw_edges=0
        for meta,src in gg:
            n=len(src);segment=can[offset:offset+n];offset+=n
            emit=raw.pair_exact(segment,src)
            require(emit is not None,"candidate changed authored surface")
            found=None
            for k,(item,ref) in enumerate(rleft):
                if len(ref)!=n:continue
                if np.abs(ref.reshape(-1,3).min(axis=0)-src.reshape(-1,3).min(axis=0)).max()>raw.TOL or                    np.abs(ref.reshape(-1,3).max(axis=0)-src.reshape(-1,3).max(axis=0)).max()>raw.TOL:continue
                match=raw.pair_exact(src,ref)
                if match is not None:found=(k,ref,match);break
            require(found is not None,"raw leaf not corroborated by native reference")
            k,ref,match=found;rleft.pop(k);ref_order.append(ref);bounds.append((emit[0]+match[0])*304.8)
            raw_edges+=meta["raw_index_bad_edges"]
        require(not rleft and offset==len(can),"unmatched reference/source geometry")
        ref=np.concatenate(ref_order);old,ip=mesh(bc,guid,tag,cl)
        old_score=score(old,ref);can_census=review.census_mesh(can);ref_census=review.census_mesh(ref)
        bound=max(bounds)
        rows.append({"tag":tag,"class":cl,"baseline":old_score,
          "candidate":{"candidate":can_census,"reference":ref_census,"matched_facets_continuous_upper_mm":bound,
                       "worst_sample_or_upper_mm":bound,"matched_raw_leaves":len(gg),"raw_index_bad_edges":raw_edges},
          "strict_sampled_surface_and_closed":bound<=0.3048 and can_census["closed_edge_incidence"] and ref_census["closed_edge_incidence"]})
    require(len(rows)==len(changed),"raw source probe scope missing a recovered target")
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",required=True,type=pathlib.Path)
    p.add_argument("--scope",required=True,choices=PINS)
    for x in ("rvt","baseline","candidate","reference"):p.add_argument("--"+x,required=True,type=pathlib.Path)
    p.add_argument("--takeoff-before",type=pathlib.Path);p.add_argument("--takeoff-after",type=pathlib.Path)
    p.add_argument("--raw-probe",type=pathlib.Path,help="FlowBIM exact M11 native faceted probe output, direct source/IFC correspondence fast path")
    p.add_argument("--local-details",action="store_true",help="Local evaluation only. Never publish FlowBIM fixture-derived rows.")
    a=p.parse_args()
    global review,site_frame,lost_items
    sys.path.insert(0,str(a.repo/"tools/re"));sys.path.insert(0,str(a.repo/"bimcollect"))
    import audit_m11_faceted_surfaces as review
    from ifc_common import site_frame,lost_items
    from mesh_bodies_vs_ifc import surface_distance,volume
    review.np=np;review.surface_distance=surface_distance;review.volume=volume
    rv,rf,targets,negative=PINS[a.scope]
    require(sha(a.rvt)==rv and sha(a.reference)==rf,"pinned pair mismatch")
    if a.scope=="flowbim":targets,negative=discover_flowbim_targets(a.baseline,a.reference)
    tags,changed,result=semantic(a.baseline,a.candidate,targets,negative)
    if a.takeoff_before or a.takeoff_after:
        require(a.takeoff_before and a.takeoff_after,"both takeoff reports required")
        same_takeoff(a.takeoff_before,a.takeoff_after,targets);result["takeoff_prior_values_exact"]=True
    if a.scope=="flowbim" and a.raw_probe:
        rows=flowbim_direct_scores(a,tags,changed)
    else:
        # Open geometry one model at a time to bound memory.
        meshes={};classes={};parts={}
        for name,path in (("base",a.baseline),("candidate",a.candidate),("reference",a.reference)):
            model=ifcopenshell.open(str(path))
            for tag,guid in tags.items():
                if guid not in changed:continue
                if name=="base":classes[guid]=model.by_guid(guid).is_a()
                tri,ip=mesh(model,guid,tag,classes[guid]);meshes[name,tag]=tri;parts[name,tag]=ip
            del model;gc.collect()
        rows=[]
        for tag,guid in sorted(tags.items()):
            if guid not in changed:continue
            base,can,ref=[meshes[n,tag] for n in ("base","candidate","reference")]
            old=score(base,ref);new=score(can,ref)
            rows.append({"tag":tag,"class":classes[guid],"baseline":old,"candidate":new,
              "candidate_reference_item_closed":[sum(x["closed_edge_incidence"] for x in parts[n,tag]) for n in ("candidate","reference")],
              "candidate_reference_item_counts":[len(parts[n,tag]) for n in ("candidate","reference")],
              "strict_sampled_surface_and_closed":new["worst_sample_or_upper_mm"]<=0.3048 and
                  new["candidate"]["closed_edge_incidence"] and new["reference"]["closed_edge_incidence"]})
    result.update(scope=a.scope,baseline_sha256=sha(a.baseline),candidate_sha256=sha(a.candidate),pinned_reference_sha256=rf,
      strict_surface_and_closed=sum(x["strict_sampled_surface_and_closed"] for x in rows),
      candidate_triangles=sum(x["candidate"]["candidate"]["triangles"] for x in rows),
      reference_triangles=sum(x["candidate"]["reference"]["triangles"] for x in rows),
      raw_leaves=sum(x["candidate"].get("matched_raw_leaves",0) for x in rows),
      worst_candidate_surface_mm=max((x["candidate"]["worst_sample_or_upper_mm"] for x in rows),default=None),
      worst_baseline_sampled_mm=max((x["baseline"]["worst_sample_or_upper_mm"] for x in rows),default=None),
      candidate_closed_count=sum(x["candidate"]["candidate"]["closed_edge_incidence"] for x in rows),
      reference_closed_count=sum(x["candidate"]["reference"]["closed_edge_incidence"] for x in rows),
      review_only=True,no_new_quantities=True)
    if a.local_details:result["rows"]=rows
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
