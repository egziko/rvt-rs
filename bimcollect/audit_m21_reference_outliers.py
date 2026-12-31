#!/usr/bin/env python3
"""Independent reference outlier diagnostics for exact M20 public source meshes.
Unchanged strict 1mm threshold: no geometry alteration, fitted registration,
or admission on coarse reference discrepancies. Inspect raw used STEP vertices
separately from kernel triangles. Reproducible finite samples only.
"""
import argparse, collections, hashlib, json, pathlib, struct, subprocess
import numpy as np
from scipy.spatial import cKDTree
import audit_m19_complete_body as oracle
from audit_m20_holdout_recovery import GROUPS,BASE,rows,verify_group,need,local_key
from audit_m19_reference_chord417 import closest_all
import recover_m19_uv as uv
MM=304.8
HIT=np.dtype([("point","<u8"),("triangle","<u8"),("distance","<f8")])

def hits(p,t,bvh,threshold=1.):
    p=np.asarray(p,dtype="<f8",order="C");t=np.asarray(t,dtype="<f8",order="C")
    need(p.ndim==2 and p.shape[1]==3 and t.ndim==3 and t.shape[1:]==(3,3)
      and len(t)<=2_000_000 and np.isfinite(p).all() and np.isfinite(t).all(),"bad nearest input")
    worst=None; out=[]
    for start in range(0,len(p),1_000_000):
        x=p[start:start+1_000_000]
        r=subprocess.run([str(bvh.resolve()),str(threshold/MM)],input=struct.pack("<QQ",len(x),len(t))+x.tobytes()+t.tobytes(),capture_output=True,check=True)
        n,=struct.unpack_from("<Q",r.stdout);q=np.frombuffer(r.stdout,dtype=HIT,offset=8).copy()
        need(len(q)==n+1 and np.all(q["point"]<len(x)) and np.all(q["triangle"]<len(t))
            and np.all(np.isfinite(q["distance"])) and np.all(q["distance"]>=0)
            and np.all(q[1:]["distance"]*MM>threshold-1e-10),"invalid nearest output")
        q["point"]+=start;q["distance"]*=MM
        if worst is None or q[0]["distance"]>worst["distance"]:worst=q[0]
        out.append(q[1:])
    return worst,np.concatenate(out)

def with_origins(t,vertices_only=False):
    n=len(t); seq=[t.reshape(-1,3)]
    if not vertices_only:
        seq += [t.mean(axis=1), (t[:,0]+t[:,1])/2, (t[:,1]+t[:,2])/2, (t[:,2]+t[:,0])/2]
    x,ind=np.unique(np.concatenate(seq),axis=0,return_index=True)
    return x,np.where(ind<3*n,ind//3,(ind-3*n)%n)

def raw_leaves(e,fr):
    site_id,unit,transform=fr; oracle.ref.require_site_ancestry(e,site_id)
    rep,ids=oracle.ref.wc.body_leaf_items(e)
    root=np.asarray(oracle.ref.wc.placement.get_local_placement(e.ObjectPlacement),float)
    seen={}
    def walk(item,m):
        if item.is_a()=="IfcMappedItem":
            mm=m@oracle.ref.wc.placement.get_mappeditem_transformation(item)
            for child in item.MappingSource.MappedRepresentation.Items:walk(child,mm)
        elif item.is_a() in ("IfcTriangulatedFaceSet","IfcPolygonalFaceSet"):
            need(not item.PnIndex,"reference point remapping unsupported")
            v=np.asarray(item.Coordinates.CoordList,float);need(np.isfinite(v).all() and item.id() not in seen,"ambiguous raw leaf")
            faces=[list(x) for x in item.CoordIndex] if item.is_a()=="IfcTriangulatedFaceSet" else [list(f.CoordIndex) for f in item.Faces]
            if item.is_a()=="IfcPolygonalFaceSet":
                faces.extend(list(h) for f in item.Faces for h in (getattr(f,"InnerCoordIndices",[]) or []))
            used=np.unique(np.concatenate(faces))-1
            need(used.min()>=0 and used.max()<len(v),"raw reference index bounds")
            q=transform((v@m[:3,:3].T+m[:3,3])*unit)
            seen[item.id()]=(q,faces,used)
        else:raise ValueError("reference Body leaf unsupported")
    for item in rep.Items:walk(item,root)
    need(set(seen)==set(ids),"raw leaf census disagreement")
    return seen

def rep_context(a,g,root):
    model,family,roots=GROUPS[g];pin=oracle.ref.PINS[model];need(root in roots,"root out of scope")
    bp=a.baseline/model/"base"/"model.ifc";rp=a.fixtures/f"ARK_NordicLCA_{model.capitalize()}_Concrete_As-Built_Revit.ifc"
    need(oracle.ref.digest(bp)==BASE[model] and oracle.ref.digest(rp)==pin["reference"],"pinned input mismatch")
    bm=oracle.ref.wc.ifc.open(str(bp));rm=oracle.ref.wc.ifc.open(str(rp));rf=oracle.ref.site_frame(rm)
    bq=[x for x in bm.by_type("IfcSanitaryTerminal") if x.Tag==str(root)];rq=[x for x in rm.by_type("IfcSanitaryTerminal") if x.Tag==str(root)]
    need(len(bq)==len(rq)==1 and bq[0].GlobalId==rq[0].GlobalId and bq[0].Name==rq[0].Name==f"{family}:{root}","product mismatch")
    rr,raw,_=verify_group(rows(a.input/(g+".jsonl")),rows(a.input/(g+".scope2.jsonl")),g)
    mesh={(*local_key(r),r["face"]):r for r in rows(a.input/(g+".measured-mesh-local.jsonl"))}
    need(mesh.keys()==raw.keys(),"source census")
    source=[];sr=[];si=0
    for k,c in rr.items():
        if k[0]!=root:continue
        for fid in c["faces"]:
            key=(*local_key(c),fid);row=mesh[key];need(row["kind"]=="source_face_mesh" and row["tag"]==raw[key]["tag"] and row["class"]==raw[key]["class"],"source failure or face mismatch")
            t=oracle.checked_mesh(row,c,"local_feet")
            source.append(t);sr.append((si,si+len(t),c,row,raw[key]));si+=len(t)
    ref=[];nr=[];ni=0
    for key,(cls,t) in oracle.native_parts(rm,rq[0],rf).items():
        ref.append(t);nr.append((ni,ni+len(t),key,cls));ni+=len(t)
    return np.concatenate(source),sr,np.concatenate(ref),nr,raw_leaves(rq[0],rf)

def face_at(inds,ranges):
    return np.searchsorted([r[1] for r in ranges],inds,side="right")

def summarize(which,x,t,w,found,src_idxs,ref_idxs,sr,nr,raw):
    o={}
    skey=tuple(sr[src_idxs[0]][3][k] for k in ("class","tag"))
    for face,leaf,d in zip(src_idxs[1:],ref_idxs[1:],found["distance"]):
        k=f'{sr[face][3]["class"]}:{sr[face][3]["tag"]}'
        v=o.setdefault(k,{"outliers":0,"max_mm":0.});v["outliers"]+=1;v["max_mm"]=max(v["max_mm"],float(d))
    s=sr[src_idxs[0]];ref=nr[ref_idxs[0]];M=np.asarray(s[2]["transform"])
    loc=lambda p:(p-M[:3,3])@M[:3,:3]
    pt=x[w["point"]];distance,k,bary,q=closest_all(pt,t)
    need(abs(distance-w["distance"])<1e-6,"independent vector nearest mismatch")
    # Actual nearest Id may be tied. Recompute its triangle distance exactly.
    own=closest_all(pt,t[w["triangle"]:w["triangle"]+1])[0]
    need(abs(own-distance)<1e-6,"indexed nearest triangle fails direct verification")
    rp,_,used=raw[ref[2]]
    native_pt=q if which=="forward" else pt
    kd=cKDTree(rp[used]);rv=float(kd.query(native_pt)[0]*MM)
    return {"finite_samples":len(x),"over_1mm":len(found),"maximum_mm":float(w["distance"]),
      "over_1mm_by_source_face_class_and_tag":dict(sorted(o.items(),key=lambda y:-y[1]["max_mm"])),
      "maximum_source_face":{"class":skey[0],"tag":skey[1],"owner":s[3]["owner"],"carrier":s[3]["carrier"],"face":s[3]["face"]},
      "maximum_reference_leaf_class":ref[3],"reference_point_distance_to_used_raw_STEP_vertex_mm":rv,
      "worst_source_point_and_reference_triangle_local_only": [loc(pt if which=="forward" else q).tolist(),loc(t[w["triangle"]]).tolist()] if which=="forward" else [loc(q).tolist(),loc(pt).tolist()]}

def run(a,g,root):
    src,sr,ref,nr,raw=rep_context(a,g,root);out={}
    # Source face ownership for forward sample is preserved by originating triangle.
    for which,A,B,As,Bs in (("forward",src,ref,sr,nr),("reverse",ref,src,nr,sr),("reference_vertices",ref,src,nr,sr)):
        x,origin=with_origins(A,which=="reference_vertices")
        w,h=hits(x,B,a.bvh);allhits=np.r_[np.array([w],dtype=HIT),h]
        ai=face_at(origin[allhits["point"]],As);bi=face_at(allhits["triangle"],Bs)
        sv,rv=(ai,bi) if which=="forward" else (bi,ai)
        z=summarize(which,x,B,w,h,sv,rv,sr,nr,raw)
        if which=="reference_vertices":
            all_raw=np.concatenate([tri[used] for tri,_,used in raw.values()]);tree=cKDTree(all_raw)
            errs=tree.query(x[h["point"]])[0]*MM
            z.update({"outlier_actual_used_raw_STEP_vertex_count":int(np.sum(errs<=1e-5)),
              "outlier_not_used_raw_STEP_vertex_count":int(np.sum(errs>1e-5)),
              "max_outlier_nearest_raw_STEP_vertex_distance_mm":float(max(errs,default=0))})
        out[which]=z
        print(g,root,which,z["maximum_mm"],z["over_1mm"],z["maximum_source_face"],flush=True)
    return {"group":g,"public_root":root,"source_triangles":len(src),"reference_triangles":len(ref),
     "strict_1mm_gate_pass": max(out[k]["maximum_mm"] for k in ("forward","reverse"))<=1.,
     "continuous_surface_bound_certified":False,"results":out}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("repo","fixtures","baseline","input","output","bvh"):p.add_argument("--"+key,type=pathlib.Path,required=True)
    p.add_argument("--group",required=True,choices=tuple(GROUPS));p.add_argument("--root",type=int,required=True)
    a=p.parse_args();oracle.ref.wc.setup(a.repo);oracle.ref.wc.MAX_TRIANGLES=500_000
    result=run(a,a.group,a.root)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
