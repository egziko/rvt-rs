#!/usr/bin/env python3
"""Compare exact raw selected partition bbox and draw root pose to public IFCs.

No fitted alignment. Source envelope need not be rendered geometry bounds.
A draw origin is not a visible-surface extremum, and no incomplete source
carrier is treated as proof of a full visible extent or a corrected quantity.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import gc
import numpy as np
import audit_m18_hermite_reference as a

def need(x,msg):
    if not x:raise ValueError(msg)

def parse(path,targets):
    groups=defaultdict(dict)
    with Path(path).open() as f:
        for line in f:
            r=json.loads(line)
            tag=r["root"]; k=r["kind"]
            need(tag in targets and k in ("record_box","instance_pose") and k not in groups[tag],
                 "scope or duplicate source record")
            groups[tag][k]=r
    need(groups.keys()==targets and all(set(r)=={"record_box","instance_pose"} for r in groups.values()),
         "source scope missing boxes or draw poses")
    return groups

def checked_box(row,provenance):
    # Every pre-dedup placed record is retained. Identify selected exact
    # source frame by independently emitted byte location and raw category.
    need(provenance["carrier"]=="partition_element_record_first_prologue"
         and provenance["class_name"]=="FamilyInstance" and provenance["builtin_category"]==-2001160,
         "unexpected selected source carrier")
    selected=[x for x in provenance["value_sources"]
              if x["reader"]=="selected_frame" and x["rule"]=="selected"]
    need(len(selected)==1 and selected[0]["stream"]==provenance["stream"]
         and selected[0]["offset"]==provenance["offset"]==provenance["record_offset"],
         "selected frame provenance ambiguous")
    frames=row["frames"]
    need(row["placed_raw_frames"]==len(frames)>0 and row["all_frames"]>=len(frames)
         and len({(r["source_stream"],r["offset"]) for r in frames})==len(frames),
         "raw pre-dedup frame count or unique byte locations")
    for r in frames:
        b=np.asarray(r["bbox_feet"],dtype=float)
        need(r["is_exported_instance"] is True and b.shape==(6,) and np.isfinite(b).all()
             and np.all(b[3:]>b[:3]),"invalid raw standalone bbox")
    match=[r for r in frames if r["source_stream"]==selected[0]["stream"] and r["offset"]==selected[0]["offset"]]
    need(len(match)==1,"cannot resolve exact emitted selected raw source frame")
    return np.asarray(match[0]["bbox_feet"],dtype=float),match[0]

def checked_poses(row):
    need(isinstance(row["owner_sha256"],str) and len(row["owner_sha256"])==64
         and all(x in "0123456789abcdef" for x in row["owner_sha256"]),"invalid source graph owner hash")
    poses=[]
    for p in row["draw_poses"]:
        mat=np.asarray(p["basis"],dtype=float); origin=np.asarray(p["origin_feet"],dtype=float)
        need(mat.shape==(3,3) and origin.shape==(3,) and np.isfinite(mat).all() and np.isfinite(origin).all()
             and np.allclose(mat.T@mat,np.eye(3),atol=1e-6,rtol=0)
             and abs(abs(np.linalg.det(mat))-1)<=1e-6,"nonrigid or invalid source draw pose")
        poses.append((mat,origin))
    return poses

def extrema(v):
    v=np.asarray(v,dtype=float).reshape(-1,3)
    return np.concatenate([v.min(axis=0),v.max(axis=0)])

def run(args):
    a.wc.setup(args.repo);a.wc.MAX_TRIANGLES=50_000
    pin=a.PINS[args.model]
    need(a.digest(args.rvt)==pin["rvt"] and a.digest(args.reference)==pin["reference"],"public pin mismatch")
    base=args.baseline/"model.ifc"; prior=args.prior_baseline/"model.ifc"
    need(a.digest(prior)==pin["prior"],"prior baseline pin mismatch")
    default=a.wc.ifc.open(str(prior));tags,expected_type=a.scope(default,pin);del default;gc.collect()
    rows=parse(args.source_witness,tags.keys())
    provenance=json.loads((args.baseline/"diagnostics.json").read_text())["decoded"]["element_provenance"]["elements"]
    b=a.wc.ifc.open(str(base)); fr=a.site_frame(b)
    actual,typ=a.scope(b,pin)
    need(actual==tags and typ==expected_type,"A/B scope mismatch")
    summary={}
    for tag,guid in tags.items():
        row=rows[tag]["record_box"]; raw,selected=checked_box(row,provenance[str(tag)])
        e=a.product(b,tag,guid)
        need(a.field(a.inv.props(e),"SourceStream",str)==selected["source_stream"],"IFC source stream mismatch")
        tri,*_=a.mesh(b,e,fr); coded=extrema(tri)
        diff=np.abs(raw-coded)*304.8
        need(float(diff.max())<=.003048,"IFC baseline box does not match exact raw partition box")
        poses=checked_poses(rows[tag]["instance_pose"])
        # Box and draw origin have different semantics; keep both source facts.
        summary[tag]={"raw_box_to_actual_ifc_max_mm":float(diff.max()),
                      "raw_box_preceding_symbol_ref_matches_emitted_type_id":str(selected.get("type_ref"))==expected_type,
                      "raw_box_all_frames":row["all_frames"],"raw_box_placed_frames":row["placed_raw_frames"],"exact_unique_draw_pose":len(poses)==1,
                      "poses":poses,"box":raw}
    del b;gc.collect()
    r=a.wc.ifc.open(str(args.reference));fr=a.site_frame(r)
    for tag,guid in tags.items():
        e=a.product(r,tag,guid); native=extrema(a.raw_reference_body_points(r,e,fr))
        rf,ra=a.product_frame(e,fr); v=summary[tag]
        raw=v.pop("box");poses=v.pop("poses")
        v["raw_record_lower_z_minus_native_body_mm"]=(raw[2]-native[2])*304.8
        v["raw_record_upper_z_minus_native_body_mm"]=(raw[5]-native[5])*304.8
        if len(poses)==1:
            mat,origin=poses[0]
            v["source_draw_origin_z_minus_raw_box_lower_z_mm"]=(origin[2]-raw[2])*304.8
            v["source_draw_origin_z_minus_native_visible_body_lower_z_mm"]=(origin[2]-native[2])*304.8
            v["source_draw_origin_vs_native_ifc_product_origin_mm"]=float(np.linalg.norm(origin-rf)*304.8)
            # Matrix rows perform world = M @ local + origin, while product
            # comparison uses transformed basis vectors as rows, hence M.T.
            v["source_draw_axes_vs_native_ifc_product_axis_max_vector_delta"]=float(np.linalg.norm(mat.T-ra,axis=1).max())
    del r;gc.collect()
    selected=list(summary.values())
    def span(key):
        xs=[x[key] for x in selected if key in x]
        return [min(xs),max(xs)] if xs else None
    return {"model":args.model,"source_rvt_sha256":pin["rvt"],"source_probe_sha256":a.digest(args.source_witness),
            "baseline_ifc_sha256":a.digest(base),"reference_ifc_sha256":pin["reference"],
            "raw_record_exact_box_occurrences":len(selected),
            "raw_box_preceding_symbol_refs_matching_emitted_type_ids":sum(x["raw_box_preceding_symbol_ref_matches_emitted_type_id"] for x in selected),
            "unique_native_draw_pose_occurrences":sum(x["exact_unique_draw_pose"] for x in selected),
            "raw_box_all_frames_range":span("raw_box_all_frames"),
            "raw_box_placed_frames_range":span("raw_box_placed_frames"),
            "exact_selected_byte_location_verified_against_export":True,
            "raw_box_to_actual_ifc_max_mm_range":span("raw_box_to_actual_ifc_max_mm"),
            "raw_record_lower_z_minus_native_body_mm_range":span("raw_record_lower_z_minus_native_body_mm"),
            "raw_record_upper_z_minus_native_body_mm_range":span("raw_record_upper_z_minus_native_body_mm"),
            "source_draw_origin_z_minus_raw_box_lower_z_mm_range":span("source_draw_origin_z_minus_raw_box_lower_z_mm"),
            "source_draw_origin_z_minus_native_visible_body_lower_z_mm_range":span("source_draw_origin_z_minus_native_visible_body_lower_z_mm"),
            "source_draw_origin_vs_native_ifc_product_origin_mm_range":span("source_draw_origin_vs_native_ifc_product_origin_mm"),
            "source_draw_axes_vs_native_ifc_product_axis_max_vector_delta_range":span("source_draw_axes_vs_native_ifc_product_axis_max_vector_delta"),
            "source_visible_body_bound_certified":False,"corrected_box_promoted":False,
            "no_registration_fitted":True,"quantity_changes":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent)
    p.add_argument("--model",choices=a.PINS,required=True)
    for key in ("rvt","reference","baseline","prior-baseline","source-witness"):
        p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(run(args),indent=2,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()

