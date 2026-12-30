#!/usr/bin/env python3
"""Independent raw-source NURBS witness. Publish aggregate only, not local raw rows.

Decode the five exact schema spans of every pinned GNurbSpline profile using
struct and check native Cartesian-to-homogeneous conversion against the Rust
source probe. Independently evaluate surface points at the exact saved
reciprocal edge UV samples; classify discrepancy before any trim repair.
No geometry changes, no inferred correspondence or fitted registration.
"""
import argparse, collections, hashlib, json, math, struct
from pathlib import Path
import numpy as np
from scipy.interpolate import BSpline, CubicHermiteSpline

FT_MM=304.8
def need(ok,msg):
    if not ok: raise ValueError(msg)
def numeric(x,shape=None):
    a=np.asarray(x,dtype=float)
    need(np.isfinite(a).all() and (shape is None or a.shape==shape),"invalid source numeric array")
    return a
def data(d):
    b=bytes.fromhex(d["hex"])
    need(d["span"][1]-d["span"][0]==len(b),"bad span bounds")
    return b

def scalar(d):
    fmts={1:"B",2:"B",3:"h",4:"i",5:"I",6:"f",7:"d",11:"q"}
    need(d["modifier"]==0 and d["base"] in fmts,"non scalar raw span")
    v,=struct.unpack("<"+fmts[d["base"]],data(d))
    if d["base"]==1:
        need(v<=1,"malformed bool");return bool(v)
    return v

def doubles(d):
    b=data(d)
    need(d["base"]==7 and d["modifier"] in (16,80),"non-double array span")
    if d["modifier"]==80:
        n,=struct.unpack("<I",b[:4]);b=b[4:]
    else: n=d["count"]
    need(n*8==len(b),"double array size")
    return np.asarray(struct.unpack("<"+"d"*n,b),dtype=float)

def controls(d):
    # The source vector is inline class objects. Require its one source schema
    # class to contain exactly the serialized m_Point and m_w, in schema order.
    need(d["base"]==14 and d["modifier"]==80 and len(d["inline_classes"])==1,"unexpected raw control container schema")
    c=d["inline_classes"][0]
    fields=[x for x in c["fields"] if not (x["uninterpreted_flags"]&2)]
    need({x["name"] for x in fields}=={"m_Point","m_w"} and len(fields)==2,"unmeasured control point schema")
    need(c["name"]=="WPoint" and c["tag"]==2133 and c["parent_reference"]["tag"]==0,"unmeasured control base class")
    for f in fields:
        if f["name"]=="m_Point":
            need(f["base"]==7 and f["modifier"]==16 and f["array_count"]==3,"unmeasured Cartesian point schema")
        else: need(f["base"]==7 and f["modifier"]==0,"unmeasured weight schema")
    b=data(d);n,=struct.unpack("<I",b[:4])
    need(0<n<=4096 and len(b)==4+32*n,"raw control vector size")
    a=np.frombuffer(b[4:],dtype="<f8").reshape(n,4).copy()
    if fields[0]["name"]=="m_Point": p=a[:,:3];w=a[:,3]
    else: p=a[:,1:];w=a[:,0]
    need(np.isfinite(p).all() and np.isfinite(w).all() and (w>0).all(),"invalid raw control")
    return p,w

def hermite_nodes(d):
    need(d["base"]==14 and d["modifier"]==80 and len(d["inline_classes"])==1,"unexpected raw Hermite node schema")
    c=d["inline_classes"][0]
    need(c["name"]=="SplineNode" and c["tag"]==2125 and c["parent_reference"]["tag"]==0,"unmeasured Hermite node base")
    fields=[x for x in c["fields"] if not (x["uninterpreted_flags"]&2)]
    need([f["name"] for f in fields]==["m_iParametr","m_iPoint","m_iTangent"],"wrong Hermite node field order")
    need(fields[0]["base"]==7 and fields[0]["modifier"]==0 and all(f["base"]==7 and f["modifier"]==16 and f["array_count"]==3 for f in fields[1:]),"unmeasured Hermite node field schema")
    b=data(d);n,=struct.unpack("<I",b[:4]);need(2<=n<=4096 and len(b)==4+56*n,"raw Hermite node vector size")
    v=np.frombuffer(b[4:],dtype="<f8").reshape(n,7).copy()
    need(np.isfinite(v).all() and (np.diff(v[:,0])>0).all(),"invalid raw Hermite nodes")
    return v

class Curve:
    def __init__(self,row):
        self.cls=row["class"]; self.f=row["fields"]
        self.range=numeric(self.f["m_endParams"],(2,))
        self.raw_verified=False;self.eval_errors=None
        if self.cls=="GNurbSpline":
            d=scalar(row["raw"]["m_Degree"]);closed=scalar(row["raw"]["m_Closed"])
            k=doubles(row["raw"]["m_Knots"]);r=doubles(row["raw"]["m_endParams"])
            p,w=controls(row["raw"]["m_ctrlPoints"])
            need(1<=d<=5 and not closed and d==self.f["m_Degree"] and closed==self.f["m_Closed"],"raw degree/closed mismatch")
            need(np.array_equal(k,self.f["m_Knots"]) and np.array_equal(r,self.range),"raw knots/range mismatch")
            need(np.array_equal(p,[x["m_Point"] for x in self.f["m_ctrlPoints"]]) and np.array_equal(w,[x["m_w"] for x in self.f["m_ctrlPoints"]]),"raw Cartesian/weight mismatch")
            need(len(k)==len(w)+d+1 and np.all(np.diff(k)>=0) and k[d]<=r[0]<r[1]<=k[len(w)],"invalid raw knots/range")
            h=np.column_stack((p*w[:,None],w));self.spline=BSpline(k,h,d,extrapolate=False)
            z=row["rust_witness"]
            need(d==z["degree"] and np.array_equal(h,z["homogeneous_control"]) and np.array_equal(k,z["knots"]) and np.array_equal(r,z["range"]),"homogeneous conversion differs from raw")
            t=numeric([s["t"] for s in z["samples"]])
            q=self.spline(t);dq=self.spline(t,nu=1)
            xyz=q[:,:3]/q[:,3,None];dv=(dq[:,:3]-xyz*dq[:,3,None])/q[:,3,None]
            e=np.linalg.norm(xyz-numeric([s["point"] for s in z["samples"]]),axis=1)
            de=np.linalg.norm(dv-numeric([s["derivative"] for s in z["samples"]]),axis=1)/np.maximum(1.,np.linalg.norm(dv,axis=1))
            need(e.max()<=1e-9 and de.max()<=1e-8,"raw evaluation mismatch")
            self.eval_errors=(len(t),float(e.max()),float(de.max()))
            self.raw_verified=True
        elif self.cls=="GHermiteSpline":
            ns=self.f["m_NodeArray"]
            values=hermite_nodes(row["raw"]["m_NodeArray"])
            need(self.f["m_Periodic"] is False and scalar(row["raw"]["m_Periodic"]) is False,"unsupported periodic curve")
            need(np.array_equal(doubles(row["raw"]["m_endParams"]),self.range) and np.array_equal(values[:,0],[x["m_iParametr"] for x in ns]) and np.array_equal(values[:,1:4],[x["m_iPoint"] for x in ns]) and np.array_equal(values[:,4:],[x["m_iTangent"] for x in ns]),"raw Hermite node/range mismatch")
            self.spline=CubicHermiteSpline(values[:,0],values[:,1:4],values[:,4:],axis=0,extrapolate=True)

    def point(self,t):
        f=self.f
        if self.cls=="GLine": return numeric(f["m_origin"])+t*numeric(f["m_dirVec"])
        if self.cls=="GArc": return numeric(f["m_center"])+f["m_radius"]*(math.cos(t)*numeric(f["m_xVec"])+math.sin(t)*numeric(f["m_yVec"]))
        if self.cls=="GEllipse": return numeric(f["m_center"])+f["m_xLen"]*math.cos(t)*numeric(f["m_xVec"])+f["m_yLen"]*math.sin(t)*numeric(f["m_yVec"])
        t=np.clip(t,*self.range)
        if self.cls=="GHermiteSpline": return self.spline(t)
        if self.cls=="GNurbSpline":
            h=self.spline(t);need(np.isfinite(h).all() and h[3]>0,"invalid rational sample")
            return h[:3]/h[3]
        raise ValueError("unsupported curve")

class Surface:
    def __init__(self,row,curves,Hermite):
        self.row=row; self.cls=row["class"]; self.f=row["surface_fields"]
        self.profiles={k:(curves[(row["owner"],i)] if i is not None else None) for k,i in row["profile_ids"].items()}
        self.has_nurbs=any(p and p.cls=="GNurbSpline" for p in self.profiles.values())
        if self.cls=="HermiteSurf": self.hermite=Hermite(self.f)
    def point(self,uv):
        u,v=uv; f=self.f; kind=self.cls
        if kind=="Plane": return numeric(f["m_origin"])+u*numeric(f["m_xVec"])+v*numeric(f["m_yVec"])
        if kind=="CylSurf": return numeric(f["m_center"])+f["m_radius"]*(math.cos(u)*numeric(f["m_xVec"])+math.sin(u)*numeric(f["m_yVec"]))+v*numeric(f["m_zVec"])
        if kind=="HermiteSurf": return self.hermite.evaluate(uv)[0]
        if kind=="SurfRev":
            q=self.profiles["m_pProfileCurve"].point(v)
            x,y,z=q;c,s=math.cos(u),math.sin(u)
            return numeric(f["m_center"])+(x*c-y*s)*numeric(f["m_xVec"])+(x*s+y*c)*numeric(f["m_yVec"])+z*numeric(f["m_zVec"])
        if kind=="RuledSurf":
            qq=[]
            for n in (1,2):
                c=self.profiles[f"m_pProfileCurve{n}"]
                qq.append(numeric(f[f"m_Point{n}"]) if c is None else c.point(c.range[0]+u*(c.range[1]-c.range[0])))
            return qq[0]*(1-v)+qq[1]*v
        if kind=="ConeSurf":
            c,s=math.cos(u),math.sin(u);a=f["m_halfAngle"]
            return numeric(f["m_center"])+v*(math.cos(a)*numeric(f["m_zVec"])+math.sin(a)*(c*numeric(f["m_xVec"])+s*numeric(f["m_yVec"])))
        raise ValueError("unsupported surface "+kind)

# Exact edge identities, not geometric nearest-neighbor matching.
def analyze(rows,Hermite,local=None):
    headers=[r for r in rows if r["kind"]=="header"]
    need(len(headers)==1,"source header count")
    h=headers[0]
    expected={
        "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":({1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816},328),
        "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":({1496176,1550897,1566651,1715502,1961431,1974894,1975382},148)
    }.get(h["file_sha"])
    need(expected and set(h["roots"])==expected[0] and h["saved"]==h["layout"]==2024 and h["schema_sha"]=="0bfb947b3c9a0cec2ea9692873e3b0325f1c9387caaffddbce4cc2509e77cf21","wrong pinned source/root/schema scope")
    roots=[r["root"] for r in rows if r["kind"]=="root"]
    need(set(roots)==expected[0] and len(roots)==len(expected[0]),"root witness coverage")
    curves={};faces={};count=collections.Counter();maxima=collections.defaultdict(float)
    declared=set(); carriers={}
    for r in rows:
        if r["kind"]!="carrier":continue
        k=(r["owner"],r["carrier"])
        need(not r["hidden"] and not r["filtered"] and r["root"] in expected[0],"non-visible selected source carrier")
        fs=set(r["faces"])
        need(len(fs)==len(r["faces"]),"duplicate declared faces")
        if not fs:count["selected_empty_carrier_occurrences"]+=1
        need(k not in carriers or carriers[k]==fs,"source carrier face-ownership disagreement")
        carriers[k]=fs
        declared.update((k[0],k[1],f) for f in fs)
        count["selected_carrier_occurrences"]+=1
    count["distinct_selected_carriers"]=len(carriers)
    count["declared_distinct_faces"]=len(declared)
    for r in rows:
        if r["kind"]=="raw_curve":
            key=(r["owner"],r["curve_index"])
            need(key not in curves,"duplicate raw curve")
            curves[key]=Curve(r)
            count["curve_"+r["class"]]+=1
            if r["class"]=="GHermiteSpline":count["raw_hermite_node_profiles_verified"]+=1
            if curves[key].raw_verified:
                n,e,de=curves[key].eval_errors
                count["raw_nurbs_verified"]+=1;count["raw_profile_numeric_samples"]+=n
                maxima["max_raw_curve_point_error_mm"]=max(maxima["max_raw_curve_point_error_mm"],e*FT_MM)
                maxima["max_raw_curve_derivative_scaled"]=max(maxima["max_raw_curve_derivative_scaled"],de)
    sides=collections.defaultdict(list)
    for r in rows:
        if r["kind"]=="raw_face_refusal":
            count["source_face_witness_refused"]+=1;continue
        if r["kind"]!="raw_face": continue
        key=(r["owner"],r["carrier"],r["face"])
        need(key not in faces,"duplicate source face")
        need(key in declared and r["spans_reread"]>0,"undeclared/unwitnessed native face");faces[key]=r
        count["witnessed_distinct_faces"]+=1
        try:s=Surface(r,curves,Hermite)
        except ValueError as e:
            count["unsupported_surface_"+r["class"]]+=1;continue
        for loop in r["loops"]:
            for e in loop["edges"]:
                uv=numeric(e["uv"])
                xyz=np.asarray([s.point(x) for x in uv])
                if e["rust_samples"] is not None:
                    need(len(e["rust_samples"])==len(xyz),"missing Rust saved UV samples")
                    for q,rs in zip(xyz,e["rust_samples"]):
                        if rs["point"] is None:
                            count["rust_sample_refused"]+=1;continue
                        err=float(np.linalg.norm(q-rs["point"]))
                        count["independent_surface_samples"]+=1
                        if s.has_nurbs:count["independent_nurbs_surface_samples"]+=1
                        maxima["max_rust_source_surface_eval_delta_mm"]=max(maxima["max_rust_source_surface_eval_delta_mm"],err*FT_MM)
                        if s.has_nurbs:maxima["max_rust_nurbs_surface_eval_delta_mm"]=max(maxima["max_rust_nurbs_surface_eval_delta_mm"],err*FT_MM)
                        need(err<=1e-8,"independent surface evaluator mismatch")
                for profile in s.profiles.values():
                    if profile is None or profile.cls!="GNurbSpline":continue
                    ts=uv[:,1] if s.cls=="SurfRev" else profile.range[0]+uv[:,0]*(profile.range[1]-profile.range[0])
                    ext=np.maximum(0.,np.maximum(profile.range[0]-ts,ts-profile.range[1]))
                    count["nurbs_saved_profile_parameter_evaluations"]+=len(ts)
                    count["nurbs_saved_profile_parameters_outside_range"]+=int(np.sum(ext>0))
                    maxima["max_nurbs_saved_parameter_outside_range"]=max(maxima["max_nurbs_saved_parameter_outside_range"],float(ext.max()))
                alt=xyz.copy()
                if r["carrier"]==384 and r["tag"]==64:
                    need(s.cls=="RuledSurf" and all(p and p.cls=="GHermiteSpline" for p in s.profiles.values()),"unexpected tag64 profile")
                    env=numeric(s.f["m_Envelope"]["m_corners"],(2,2))
                    need(np.all(uv>=env[0]-1e-9) and np.all(uv<=env[1]+1e-9),"tag64 outside source envelope")
                    a,b=s.profiles["m_pProfileCurve1"],s.profiles["m_pProfileCurve2"]
                    for j,(u,v) in enumerate(uv):
                        if not 0<=u<=1:
                            p=a.spline(a.range[0]+u*(a.range[1]-a.range[0]))
                            q=b.spline(b.range[0]+u*(b.range[1]-b.range[0]))
                            alt[j]=p*(1-v)+q*v
                sides[(key[0],key[1],e["edge"])].append((key[2],r["tag"],e,s,xyz,alt))
    count["source_face_witness_refused"]+=0
    count["rust_sample_refused"]+=0
    need(set(faces)==declared and count["source_face_witness_refused"]==0,"incomplete exact source face witness")
    referenced={(r["owner"],i) for r in faces.values() for i in r["profile_ids"].values() if i is not None}
    need(referenced==set(curves) and count["raw_nurbs_verified"]==expected[1],"incomplete raw NURBS profile scope")
    details=[]
    for key,ss in sides.items():
        if len(ss)!=2:
            count["unpaired_edges"]+=1;continue
        a,b=ss
        need(a[2]["side"]!=b[2]["side"] and a[2]["faces"]==b[2]["faces"] and set(a[2]["faces"])=={a[0],b[0]} and a[4].shape==b[4].shape,"invalid reciprocal identity")
        count["reciprocal_edges"]+=1
        delta=np.linalg.norm(a[4]-b[4],axis=1)*FT_MM
        count["reciprocal_samples"]+=len(delta)
        if key[1]==384 and (a[1]==64 or b[1]==64):
            delta_alt=np.linalg.norm(a[5]-b[5],axis=1)*FT_MM
            count["tag64_hermite_continuation_pair_edges"]+=1
            count["tag64_hermite_continuation_pair_samples"]+=len(delta)
            count["tag64_hermite_continuation_improved_samples"]+=int(np.sum(delta-delta_alt>1e-9))
            count["tag64_hermite_continuation_worsened_samples"]+=int(np.sum(delta_alt-delta>1e-9))
            maxima["tag64_before_max_gap_mm"]=max(maxima["tag64_before_max_gap_mm"],float(delta.max()))
            maxima["tag64_after_max_gap_mm"]=max(maxima["tag64_after_max_gap_mm"],float(delta_alt.max()))
            if key[2] in (749,753):
                maxima["tag64_749_753_before_max_gap_mm"]=max(maxima["tag64_749_753_before_max_gap_mm"],float(delta.max()))
                maxima["tag64_749_753_after_max_gap_mm"]=max(maxima["tag64_749_753_after_max_gap_mm"],float(delta_alt.max()))
        maxima["max_reciprocal_sample_gap_mm"]=max(maxima["max_reciprocal_sample_gap_mm"],float(delta.max()))
        if not (a[3].has_nurbs or b[3].has_nurbs): continue
        count["nurbs_reciprocal_edges"]+=1;count["nurbs_reciprocal_samples"]+=len(delta)
        maxima["max_nurbs_reciprocal_sample_gap_mm"]=max(maxima["max_nurbs_reciprocal_sample_gap_mm"],float(delta.max()))
        if a[3].cls=="Plane" or b[3].cls=="Plane":
            p,c=(a,b) if a[3].cls=="Plane" else (b,a)
            f=p[3].f;n=np.cross(numeric(f["m_xVec"]),numeric(f["m_yVec"]));n/=np.linalg.norm(n)
            residual=np.abs((c[4]-numeric(f["m_origin"]))@n)*FT_MM
            count["nurbs_plane_edges"]+=1
            count["nurbs_plane_samples"]+=len(delta)
            count["nurbs_plane_samples_over_1e_7_ft"]+=int(np.sum(residual>1e-7*FT_MM))
            count["nurbs_plane_samples_gap_over_1e_7_ft"]+=int(np.sum(delta>1e-7*FT_MM))
            maxima["max_source_curved_to_plane_residual_mm"]=max(maxima["max_source_curved_to_plane_residual_mm"],float(residual.max()))
            d={"owner":key[0],"carrier":key[1],"edge":key[2],"plane_face":p[0],"plane_tag":p[1],"other_face":c[0],"other_tag":c[1],"other_class":c[3].cls,"samples":len(delta),"residual_mm":[float(x) for x in residual],"gap_mm":[float(x) for x in delta],"plane_direct_error":faces[(key[0],key[1],p[0])]["direct_face_error"]}
            details.append(d)
    if local:Path(local).write_text(json.dumps(details,indent=2)+"\n")
    return {"source_sha256":h["file_sha"],"schema_sha256":h["schema_sha"],"counts":dict(count),"maxima":dict(maxima),"limitations":["independent raw profile spans only on exact selected pinned source","saved sample comparisons only; no continuous shared curve certification","no geometry or quantity export"]}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("input");ap.add_argument("--base",required=True);ap.add_argument("--local-details")
    a=ap.parse_args();import sys;sys.path.insert(0,str(Path(a.base)/"bimcollect"))
    from audit_m18_hermite_raw import Hermite
    rows=[json.loads(l) for l in Path(a.input).read_text().splitlines()]
    print(json.dumps(analyze(rows,Hermite,a.local_details),indent=2,sort_keys=True))
if __name__=="__main__":main()
