#!/usr/bin/env python3
"""Explicit public-fixture review export from a source-complete M19 native mesh.

This standalone lab uses reference IFC only to independently validate the
source-generated candidate. It never obtains geometry or transforms from
the reference for writing. No RVT/IFC source, output, or raw mesh is published.
No production feature, geometry-derived quantities, or closed-solid claim.
"""
import argparse, copy, gc, json, shutil
from pathlib import Path
import numpy as np
import ifcopenshell as ifc
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.unit import calculate_unit_scale
import audit_m19_complete_body as gate
import audit_m18_hermite_semantics as sem

REVIEW="research_review_native_hermite_surface"
POLICY="M19 complete selected native sanitary surface review only; not proven closed; no new quantities"
need=gate.require

def write_diagnostics(before,targets):
    x=copy.deepcopy(before)
    n=len(targets);d=x["export_decisions"]
    names={"body_is_record_box":sem.BOX,"saved_mesh_not_used":sem.REFUSAL}
    selected=[row for row in d["entries"] if row.get("element_id") in targets and row.get("reason") in names]
    need(len(selected)==2*n,"missing selected baseline decisions")
    d["entries"]=[row for row in d["entries"] if row not in selected]
    for reason in names:
        rec=d["reasons"][reason]
        rec["recorded"]-=n;rec["total"]-=n
        if rec["recorded"]==0: del d["reasons"][reason]
    p=x["decoded"]["element_provenance"]
    for t in targets: del p["elements"][str(t)]["value_sources"]
    p["value_source_counts"]["selected_frame"]["elements"]-=n
    if p["value_source_counts"]["selected_frame"]["elements"]==0:del p["value_source_counts"]["selected_frame"]
    ex=x["exported"];ex["bounding_box_bodies"]-=n;ex["body_sources"][sem.BOX]-=n
    if ex["body_sources"][sem.BOX]==0: del ex["body_sources"][sem.BOX]
    ex["body_sources"][REVIEW]=n
    ex["saved_mesh_refusals"][sem.REFUSAL]-=n
    if ex["saved_mesh_refusals"][sem.REFUSAL]==0:del ex["saved_mesh_refusals"][sem.REFUSAL]
    previous=sem.REVIEW
    try:
        sem.REVIEW=REVIEW
        sem.positive_diagnostics(before,x,targets)
    finally:sem.REVIEW=previous
    return x

def write_product(model,product,primitive_rows,carrier_rows,frame,witness):
    bodies=[r for r in product.Representation.Representations if r.RepresentationIdentifier=="Body"]
    need(len(bodies)==1 and len(bodies[0].Items)==1,"unexpected baseline representation")
    body=bodies[0];old=body.Items[0]
    need(old.is_a("IfcExtrudedAreaSolid") and body.RepresentationType=="SweptSolid"
         and set(model.get_inverse(old))=={body},"not isolated unstyled baseline box")
    site_id,scale,_=gate.ref.site_frame(model)
    gate.ref.require_site_ancestry(product,site_id)
    site=get_local_placement(model.by_id(site_id)); placement=get_local_placement(product.ObjectPlacement)
    # Preserve each source face's original vertex/index structure; never
    # merge/weld across carriers or coincident corners.
    coords=[]; ix=[];offset=0
    for row in primitive_rows:
        c=carrier_rows[(row["owner"],row["carrier"])]
        v=np.asarray(row["vertices"],dtype=float);i=np.asarray(row["triangles"],dtype=np.int64)
        row_frame=row.get("coordinate_frame") if frame=="mixed_native" else frame
        gate.checked_mesh(row,c,row_frame)
        if row_frame=="local_feet":
            m=gate.rigid(c["transform"])
            # Compose rotations and offsets first, keeping the small native
            # coordinates local instead of adding and subtracting site origins
            # for every corner. No inferred or fitted placement.
            rotation=m[:3,:3].T@site[:3,:3].T@placement[:3,:3]
            shift=((m[:3,3]*.3048/scale)@site[:3,:3].T+site[:3,3]-placement[:3,3])@placement[:3,:3]
            local=(v*.3048/scale)@rotation+shift
            if np.linalg.det(m[:3,:3])<0:i=i[:,[0,2,1]]
        else:
            world=(v*.3048/scale)@site[:3,:3].T+site[:3,3]
            local=(world-placement[:3,3])@placement[:3,:3]
        coords.append(local);ix.append(i+offset+1);offset+=len(v)
    coords=np.concatenate(coords);ix=np.concatenate(ix)
    plist=model.create_entity("IfcCartesianPointList3D",CoordList=coords.tolist())
    face=model.create_entity("IfcTriangulatedFaceSet",Coordinates=plist,Closed=False,CoordIndex=ix.tolist())
    body.RepresentationType="Tessellation";body.Items=(face,)
    # Preserve former unreferenced solid graph; no unrelated entities deleted.
    sets=[r.RelatingPropertyDefinition for r in product.IsDefinedBy if r.is_a("IfcRelDefinesByProperties") and
          r.RelatingPropertyDefinition.is_a("IfcPropertySet") and r.RelatingPropertyDefinition.Name=="RvtElementRecordGeometry"]
    need(len(sets)==1,"unresolved target provenance set")
    ps=sets[0]; props={p.Name:p for p in ps.HasProperties}
    need(len(props)==len(ps.HasProperties) and props["BodySource"].NominalValue.wrappedValue==sem.BOX
         and props["SavedMeshRefusal"].NominalValue.wrappedValue==sem.REFUSAL,"wrong review baseline")
    need(not any(k in props for k in sem.REVIEW_FIELDS-{"BodySource","ProfileResolved","SavedMeshRefusal"}),"preexisting review metadata")
    props["BodySource"].NominalValue=model.create_entity("IfcText",REVIEW)
    props["ProfileResolved"].NominalValue=model.create_entity("IfcBoolean",False)
    new=[p for p in ps.HasProperties if p.Name!="SavedMeshRefusal"]
    for name,typ,val in (
        ("GeometryReviewRequired","IfcBoolean",True),
        ("GeometryReviewPolicy","IfcText",POLICY),
        ("GeometryReviewNativeSourceOwners","IfcText",";".join(f"{k}:{v}" for k,v in sorted(witness["owners"].items(),key=lambda x:int(x[0])))),
        ("GeometryReviewNativeCarrierCount","IfcInteger",witness["carrier_count"]),
    ):
        new.append(model.create_entity("IfcPropertySingleValue",Name=name,NominalValue=model.create_entity(typ,val)))
    ps.HasProperties=tuple(new)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--model",choices=gate.ref.PINS,required=True)
    for k in ("rvt","reference","prior-baseline","baseline","scope","source","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--native-control",type=Path,required=True)
    p.add_argument("--bvh",type=Path,required=True)
    p.add_argument("--ruled-chord-proof",type=Path)
    p.add_argument("--source-format",choices=("normalized","raw-mesher","alternative"),default="raw-mesher")
    a=p.parse_args();need(not a.output.exists(),"review export must use new directory")
    a.candidate=None;a.review_marker=REVIEW;a.review_policy=POLICY
    score=gate.run(a)
    need(score["visible_source_roots"]>0 and score["accepted_for_visual_review_only"]==score["visible_source_roots"],"not all source-complete meshes pass native reference gate")
    pin=gate.ref.PINS[a.model]
    h,s,c=gate.scope_rows(gate.read(a.scope),pin)
    rows=gate.read(a.source)
    if a.source_format=="raw-mesher":rows=gate.normalize_raw_mesher(rows,h,s,c)
    elif a.source_format=="alternative":rows=gate.normalize_alternative(rows,h,s,c)
    rows,retained=gate.merge_complete_source_controls(rows,gate.read(a.native_control),h,s,c)
    rows=list(rows); meshes,witness=gate.source_rows(rows,h,s,c)
    frame=rows[0]["coordinate_frame"]
    bm=ifc.open(str(a.baseline/"model.ifc"));tags,_=gate.ref.scope(bm,pin)
    for t in meshes:
        primitives=[r for r in rows if r["kind"]=="primitive" and r["root"]==t]
        write_product(bm,gate.ref.product(bm,t,tags[t]),primitives,c[t],frame,witness[str(t)])
    d=write_diagnostics(json.loads((a.baseline/"diagnostics.json").read_text()),set(meshes))
    a.output.mkdir(parents=True)
    bm.write(str(a.output/"model.ifc"));del bm;gc.collect()
    (a.output/"diagnostics.json").write_text(json.dumps(d,indent=2)+"\n")
    for name in ("takeoff.json","colors.json"):shutil.copyfile(a.baseline/name,a.output/name)
    # Actual writer is a second independent acceptance step. Refuse to present
    # the preview as validated unless the direct oriented mesh, all quantity,
    # IFC identities/relationships/context and sidecar gates pass.
    a.candidate=a.output
    result=score
    result.update(gate.verify_candidate(a,meshes,witness,tags,{i:r for i,r in enumerate(score["rows"])}))
    (a.output/"review-validation.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
if __name__=="__main__":main()
