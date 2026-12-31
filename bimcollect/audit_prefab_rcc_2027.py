#!/usr/bin/env python3
"""Audit actual M23 public holdout exports against native-derived source IDs.

MEP version/save corroborated; structure is same-content/different-version,
so its mesh observations are diagnostic only. No standardized Qto oracle.
This bounded audit covers every MEP body/port, and ten structural shaft hosts.
"""
import argparse,collections,hashlib,json,math,pathlib
import numpy as np
import ifcopenshell as I
import ifcopenshell.geom as G
from ifcopenshell.util.placement import get_local_placement,get_axis2placement
from ifcopenshell.util.unit import calculate_unit_scale
from ifcopenshell.util.element import get_psets
from ifcopenshell.util.shape import get_vertices,get_faces,get_volume
from verify_prefab_rcc_2027 import file_hashes,pair
from run_prefab_rcc_2027 import FEATURE

def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(x,msg):
 if not x:raise ValueError(msg)
def products(f):
 es=[e for e in f.by_type("IfcElement") if not e.is_a("IfcOpeningElement")]
 tags={e.Tag:e for e in es}; guids={e.GlobalId:e for e in es}
 require(len(tags)==len(guids)==len(es) and all(k and k.isdigit() for k in tags),"nonunique source keys")
 return guids,tags
def identity(f,g,raw):
 r,rt=products(f);c,ct=products(g)
 rows=[json.loads(x) for x in raw.read_text().splitlines()]
 owners=[p for p in rows if p["kind"]=="owner"]
 sm,=[p for p in rows if p["kind"]=="summary"]
 ids={str(p["id"]):p for p in owners}
 require(len(ids)==len(owners)==len(rt) and set(ids)==set(rt),"raw owner census mismatch")
 require(sm["summary"]["complete_graph_records"]==len(ids) and sm["summary"]["emitted_records"]==len(ids)
         and not sm["unread_stream_count"] and not sm["summary"]["unread_partitions"]
         and not sm["summary"]["unsupported_graph_records"],"incomplete source graphs")
 require(all(ids[t]["status"]=="complete_bounded_graph" and ids[t]["default"]==e.GlobalId for t,e in rt.items()),"raw default source GUID mismatch")
 require(set(r)==set(c) and all(r[k].Tag==c[k].Tag for k in r),"candidate identity mismatch")
 classes=collections.Counter((ids[e.Tag]["class"],e.is_a(),c[k].is_a()) for k,e in r.items())
 result={"reference_product_count":len(r),"candidate_product_count":len(c),
         "native_current_owner_guid_matches":len(ids),"candidate_exact_guid_and_tag_matches":len(c),
         "raw_owner_complete_graphs":sm["summary"]["complete_graph_records"],
         "raw_unread_partitions":0,"raw_unsupported_graphs":0,"native_witness_sha256":sha(raw),
         "class_pairs":[{"native_class":a,"reference":b,"candidate":c,"count":n} for (a,b,c),n in sorted(classes.items())]}
 return r,c,result
def coord_identity(f):
 require(len(f.by_type("IfcSite"))==1,"ambiguous site")
 require(np.allclose(get_local_placement(f.by_type("IfcSite")[0].ObjectPlacement),np.eye(4),atol=1e-12),"nonidentity site")
 contexts=[x for x in f.by_type("IfcGeometricRepresentationContext",include_subtypes=False) if x.ContextType=="Model"]
 require(len(contexts)==1 and np.allclose(get_axis2placement(contexts[0].WorldCoordinateSystem),np.eye(4),atol=1e-12),"nonidentity world context")
 return calculate_unit_scale(f)
def mesh(s,e):
 sh=G.create_shape(s,e)
 v=get_vertices(sh.geometry).copy(); t=get_faces(sh.geometry).copy()
 require(len(v)>0 and len(t)>0 and np.isfinite(v).all(),"kernel mesh invalid")
 return v,t,float(get_volume(sh.geometry))
def bounds(v):return np.stack([v.min(0),v.max(0)])
def endpoint_delta(a,b):
 return min(np.max(np.linalg.norm(a-b,axis=1)),np.max(np.linalg.norm(a-b[::-1],axis=1)))*1000
def port_endpoints(e,scale):
 nests=e.IsNestedBy
 require(len(nests)==1 and len(nests[0].RelatedObjects)==2 and all(x.is_a("IfcDistributionPort") for x in nests[0].RelatedObjects),"unexpected port map")
 return np.stack([get_local_placement(x.ObjectPlacement)[:3,3]*scale for x in nests[0].RelatedObjects])
def direct_body(e,scale):
 r,=[r for r in e.Representation.Representations if r.RepresentationIdentifier=="Body"]
 it,=r.Items
 require(it.is_a("IfcExtrudedAreaSolid") and it.SweptArea.is_a() in ("IfcCircleProfileDef","IfcRectangleProfileDef"),"nonanalytic candidate sweep")
 place=get_local_placement(e.ObjectPlacement)@get_axis2placement(it.Position)
 # Candidate center is profile origin, verified before use.
 require(np.allclose(get_axis2placement(it.SweptArea.Position),np.eye(4),atol=1e-12),"noncentral profile")
 vec=np.array(it.ExtrudedDirection.DirectionRatios); vec=vec/np.linalg.norm(vec)
 ends=np.stack([place[:3,3],place[:3,3]+place[:3,:3]@vec*it.Depth])*scale
 dims=[it.SweptArea.Radius*2*scale] if it.SweptArea.is_a("IfcCircleProfileDef") else [it.SweptArea.XDim*scale,it.SweptArea.YDim*scale]
 return ends,dims
def direct_dimension_prop(e,k):
 # Avoid inherited values / names without exact dimensional typing.
 values=[]
 for rel in e.IsDefinedBy:
  if not rel.is_a("IfcRelDefinesByProperties"):continue
  ps=rel.RelatingPropertyDefinition
  if ps.is_a("IfcPropertySet") and ps.Name=="Dimensions":
   values.extend(p for p in ps.HasProperties if p.is_a("IfcPropertySingleValue") and p.Name==k)
 require(len(values)==1 and values[0].NominalValue.is_a()=="IfcLengthMeasure" and values[0].Unit is None,"unmeasured dimension type")
 return values[0].NominalValue.wrappedValue
def hit(v,f,xy):
 # Vertical ray: nondegenerate XY projection, inclusive barycentric test.
 t=v[f];a=t[:,0,:2];u=t[:,1,:2]-a;w=t[:,2,:2]-a;r=xy-a
 det=u[:,0]*w[:,1]-u[:,1]*w[:,0];ix=np.abs(det)>1e-12
 i=(r[ix,0]*w[ix,1]-r[ix,1]*w[ix,0])/det[ix];j=(u[ix,0]*r[ix,1]-u[ix,1]*r[ix,0])/det[ix]
 return bool(np.any((i>=-1e-9)&(j>=-1e-9)&(i+j<=1+1e-9)))
def mep(f,g,r,c):
 s=G.settings();s.set("use-world-coords",True)
 u,v=coord_identity(f),coord_identity(g);rows=collections.defaultdict(list)
 for k,e in r.items():
  q=c[k];cl=e.is_a();require(q.is_a()==cl,"MEP class mismatch")
  re,ce=port_endpoints(e,u),port_endpoints(q,v)
  pr,qr,tr=mesh(s,e);pc,qc,tc=mesh(s,q)
  pd=endpoint_delta(re,ce)
  rl=np.linalg.norm(re[0]-re[1]);pl=abs(rl-np.linalg.norm(ce[0]-ce[1]))*1000
  dimlen=direct_dimension_prop(e,"Length")*u
  if cl=="IfcCableCarrierSegment":
   # All reference and candidate members are straight orthogonal rectangular
   # solids. Verify both bodies' transverse extent and the exact projected
   # longitudinal endpoint centers; do not assume the candidate ports.
   axis=np.argmax(abs(re[0]-re[1]));require(np.count_nonzero(abs(re[0]-re[1])>1e-8)==1,"nonorthogonal tray")
   transverse=[i for i in range(3) if i!=axis]
   dims=sorted(float(x) for x in np.ptp(pc,axis=0)[transverse]); expected=sorted(direct_dimension_prop(e,k)*u for k in ("Width","Height"))
   cbb=bounds(pc);center=(cbb[0]+cbb[1])/2;body=np.stack([center.copy(),center.copy()]);body[:,axis]=cbb[:,axis]
   require(len(qc)==12 and len(qr)==12,"nonrectangular tray body")
  else:
   body,dims=direct_body(q,v)
   dims=sorted(dims);expected= sorted(direct_dimension_prop(e,k)*u for k in ("Outside Diameter",) if cl=="IfcPipeSegment") if cl=="IfcPipeSegment" else sorted(direct_dimension_prop(e,k)*u for k in ("Width","Height"))
  bodylen=np.linalg.norm(body[0]-body[1])
  rows[cl].append({"port_endpoint_error_mm":pd,"port_length_error_mm":pl,
    "candidate_ports_both_world_origin":bool((ce==0).all()),
    "body_endpoint_error_mm":endpoint_delta(re,body),"body_length_vs_named_ref_mm":abs(bodylen-dimlen)*1000,
    "body_cross_section_size_vs_named_ref_mm":max(abs(x-y) for x,y in zip(dims,expected,strict=True))*1000,
    "world_aabb_delta_mm":float(np.max(abs(bounds(pr)-bounds(pc)))*1000),
    "kernel_volume_delta_relative":abs(tc-tr)/max(abs(tr),1e-15)})
 out={}
 for cl,rr in sorted(rows.items()):
  d={"count":len(rr),"port_endpoints_pass_0_01mm":int(sum(x["port_endpoint_error_mm"]<=.01 for x in rr)),
     "body_endpoints_pass_0_01mm":int(sum(x["body_endpoint_error_mm"]<=.01 for x in rr)),
     "body_length_vs_named_ref_pass_0_01mm":int(sum(x["body_length_vs_named_ref_mm"]<=.01 for x in rr)),
     "body_cross_section_vs_named_ref_pass_0_01mm":int(sum(x["body_cross_section_size_vs_named_ref_mm"]<=.01 for x in rr)),
     "candidate_ports_both_world_origin":int(sum(x["candidate_ports_both_world_origin"] for x in rr)),
     "mesh_aabb_pass_0_5mm":int(sum(x["world_aabb_delta_mm"]<=.5 for x in rr))}
  d.update({"max_"+k:max(float(x[k]) for x in rr) for k in rr[0] if k!="candidate_ports_both_world_origin"})
  out[cl]=d
 return {"class_checks":out,"reference_distribution_ports":len(f.by_type("IfcDistributionPort")),
         "candidate_distribution_ports":len(g.by_type("IfcDistributionPort")),
         "reference_port_connections":len(f.by_type("IfcRelConnectsPorts")),
         "candidate_port_connections":len(g.by_type("IfcRelConnectsPorts")),
         "reference_quantity_sets":len(f.by_type("IfcElementQuantity")), "candidate_quantity_sets":len(g.by_type("IfcElementQuantity")),
         "quantity_oracle":False}
def structure(f,g,r,c):
 s=G.settings();s.set("use-world-coords",True);coord_identity(f);coord_identity(g)
 rows=[];inside=outside=0
 for rel in f.by_type("IfcRelVoidsElement"):
  host=rel.RelatingBuildingElement
  v,t,rv=mesh(s,host);w,j,cv=mesh(s,c[host.GlobalId]);ov,_,_=mesh(s,rel.RelatedOpeningElement);bb=bounds(ov)
  for i in (.2,.5,.8):
   for k in (.2,.5,.8):
    xy=bb[0,:2]+(bb[1]-bb[0])[:2]*[i,k]
    require(not hit(v,t,xy) and not hit(w,j,xy),"opening interior ray struck material");inside+=1
  for i,k in ((.13,.17),(.81,.23),(.24,.82),(.71,.76)):
   xy=v.min(0)[:2]+np.ptp(v,axis=0)[:2]*[i,k]
   require(hit(v,t,xy) and hit(w,j,xy),"material control failed");outside+=1
  rows.append((rv,cv,np.max(abs(bounds(v)-bounds(w)))*1000))
 # Deterministic first/middle/last source-tag ordered sample for each
 # candidate structural class. This detects gross geometry regressions,
 # not an exhaustive shape proof and not a same-save qualification.
 samples={}
 for cl in ("IfcFooting","IfcSlab","IfcBeam","IfcColumn","IfcWall"):
  es=sorted(g.by_type(cl),key=lambda e:int(e.Tag));ix=sorted({0,len(es)//2,len(es)-1})
  raw=[]
  for i in ix:
   e=es[i];q=r[e.GlobalId];v,t,rv=mesh(s,q);w,j,cv=mesh(s,e)
   raw.append((float(np.max(abs(bounds(v)-bounds(w)))*1000),abs(cv-rv)/max(abs(rv),1e-15),len(t),len(j),q.is_a()))
  samples[cl]={"population":len(es),"sample_count":len(raw),
               "world_aabb_max_delta_mm":max(x[0] for x in raw),
               "kernel_volume_max_relative_delta_diagnostic":max(x[1] for x in raw),
               "reference_triangle_counts":sorted({x[2] for x in raw}),
               "candidate_triangle_counts":sorted({x[3] for x in raw}),
               "reference_classes":sorted({x[4] for x in raw})}
 return {"reference_void_relations":len(rows),"candidate_void_relations":len(g.by_type("IfcRelVoidsElement")),
         "shaft_host_mesh_samples":len(rows),"shaft_host_kernel_volume_max_abs_delta_m3":max(abs(a-b) for a,b,_ in rows),
         "shaft_host_kernel_volume_reference_min_m3":min(a for a,_,_ in rows),
         "shaft_host_kernel_volume_candidate_min_m3":min(b for _,b,_ in rows),
         "shaft_host_world_aabb_max_delta_mm":max(c for _,_,c in rows),
         "opening_interior_empty_projected_ray_tests_both":inside,"host_material_positive_ray_tests_both":outside,
         "reference_quantity_sets":len(f.by_type("IfcElementQuantity")),"candidate_quantity_sets":len(g.by_type("IfcElementQuantity")),
         "sampled_class_aabb_volume_diagnostic":samples,
         "quantity_oracle":False,"scope":"same content, different version GUID; diagnostic shaft geometry and 3 per-class samples only"}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ("fixtures","actual","native_owner_dir","output"):p.add_argument(k,type=pathlib.Path)
 a=p.parse_args();runs=json.loads((a.actual/"runs.json").read_text());out={}
 for scope,stem in (("mep","Prefab_RCC_10storey_MEP"),("structure","Prefab_RCC_10storey")):
  pin=pair(a.fixtures,scope,stem);run,=[r for r in runs if r["scope"]==scope]
  require(run["exit_code"]==0 and run["binary_sha256"]==FEATURE and run["source_sha256"]==pin["files"][".rvt"]["sha256"],"wrong candidate source")
  actual=a.actual/scope
  require(all(sha(actual/k)==v for k,v in run["artifacts"].items()) and set(run["artifacts"])=={"model.ifc","diagnostics.json","colors.json","takeoff.json"},"actual artifact mismatch")
  f=I.open(str(a.fixtures/(stem+".ifc")));g=I.open(str(actual/"model.ifc"))
  r,c,ids=identity(f,g,a.native_owner_dir/(scope+"-native-guid-private.jsonl"))
  diag=json.loads((actual/"diagnostics.json").read_text());take=json.loads((actual/"takeoff.json").read_text())
  expected=diag["exported"]
  out[scope]={"artifact_pins":run,"reference_provenance":pin["report_scope"],"identity":ids,
              "candidate_diagnostics":{"building_elements":expected["building_elements"],"elements_with_geometry":expected["building_elements_with_geometry"],
               "body_sources":expected["body_sources"],"bounding_box_bodies":expected["bounding_box_bodies"],
               "warning_count":diag["confidence"]["warning_count"],"skipped_by_reason":{x["reason"]:x["count"] for x in diag["skipped"]}},
              "takeoff_reported_profile_fields_not_verified":take["coverage_by_class"],
              "geometry":mep(f,g,r,c) if scope=="mep" else structure(f,g,r,c)}
 rendered=json.dumps({"scope":"public M24 holdouts exact M23 feature; no production qualification or Qto promotion","probe_binary_sha256":"42a795b2668abdd15c6606cc908cb7afab7010cb0979d2f54fb9b0ee69935141","pairs":out},indent=2,sort_keys=True,allow_nan=False)
 with a.output.open("x") as f:f.write(rendered+"\n")
if __name__=="__main__":main()
