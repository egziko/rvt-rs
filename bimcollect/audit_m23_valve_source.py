#!/usr/bin/env python3
"""Research-only source witness, not an IFC writer. All lengths in Revit feet.
Inputs are the exact public pinned native valve probe witness. No vendor IFC
identity or geometry is used. Never promotes the source shell to quantity.
"""
import argparse, collections, hashlib, itertools, json, math
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon

SOURCE_SHA="7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba"
TOL=1e-10
ANGLE_EPS=1e-12
SAG_FT=.0005
OWNERS={5918188,5982769}
DISCONNECTED={4931787,4926263,5852712,4933798,5850083,5852710}
def req(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def close(a,b,t=TOL):
    return np.linalg.norm(np.asarray(a)-np.asarray(b))<=t
def norm(a): return np.linalg.norm(a)
def angle(p,c): return math.atan2(p[1]-c[1],p[0]-c[0])%(2*math.pi)
def ang_distance(a,b): return abs((a-b+math.pi)%(2*math.pi)-math.pi)
def surface(face,uv):
    f=face["surface_fields"];u,v=uv
    if face["class"]=="Plane":
        return np.array(f["m_origin"])+u*np.array(f["m_xVec"])+v*np.array(f["m_yVec"])
    if face["class"]=="ConeSurf":
        a=f["m_halfAngle"];x,y,z=(np.array(f[k]) for k in ("m_xVec","m_yVec","m_zVec"))
        return np.array(f["m_center"])+v*(math.cos(a)*z+math.sin(a)*(math.cos(u)*x+math.sin(u)*y))
    # For disconnected diagnostics only, keep the independently measured
    # native Rust evaluation, not reconstructed analytic data.
    raise ValueError("unqualified surface")
def edges(face): return [e for lp in face["loops"] for e in lp["edges"]]
def points(e):
    req(all(x["point"] is not None and x["eval_error"] is None for x in e["rust_samples"]),"unread source sample")
    return np.array([x["point"] for x in e["rust_samples"]])
def loop_chain(pts):
    """Proof of stored loop in its actual successor order; each join is unique."""
    out=[]
    for rev in (False,True):
        chain=[pts[0][::-1] if rev else pts[0]]
        widest=0.
        ok=True
        for x in pts[1:]:
            ds=[norm(chain[-1][-1]-x[0]),norm(chain[-1][-1]-x[-1])]
            if abs(ds[0]-ds[1])<=TOL:ok=False;break
            widest=max(widest,min(ds));chain.append(x if ds[0]<ds[1] else x[::-1])
        if not ok:continue
        widest=max(widest,norm(chain[-1][-1]-chain[0][0]));out.append((widest,chain))
    req(out,"no unique chain orientation")
    out.sort(key=lambda x:x[0])
    if len(out)>1 and out[1][0]-out[0][0]<=TOL:
        # Two reciprocal semicircle edges admit both directions; each is
        # precisely the reversal of the same ordered cycle, not a different
        # geometry. Refuse if the actual point cycle is not equivalent.
        a=np.concatenate([x[:-1] for x in out[0][1]])
        b=np.concatenate([x[:-1] for x in out[1][1]])
        req(len(a)==len(b) and any(np.max(np.linalg.norm(a-np.roll(b[::-1],k,axis=0),axis=1))<=TOL for k in range(len(b))),"ambiguous loop order")
    return out[0]
def old_plane_polygon(face):
    rings=[]
    for lp in face["loops"]:
        _,chain=loop_chain([np.asarray(e["uv"]) for e in lp["edges"]])
        rings.append(np.concatenate([x[:-1] for x in chain]))
    return rings
def normal(face,p):
    f=face["surface_fields"];x,y=(np.array(f[k]) for k in ("m_xVec","m_yVec"))
    if face["class"]=="Plane": n=np.cross(x,y)
    else:
        z=np.array(f["m_zVec"]);a=f["m_halfAngle"];dp=np.array(p)-np.array(f["m_center"])
        rad=dp-np.dot(dp,z)*z;rad=rad/norm(rad);u=math.atan2(np.dot(rad,y),np.dot(rad,x))
        n=np.cross(-math.sin(u)*x+math.cos(u)*y,math.cos(a)*z+math.sin(a)*rad)
    if bool(f["m_orientFlag"]) != (not (face["face_flags"] & 2)):n=-n
    return n/norm(n)
def verify_closed_shell(faces):
    """Only exact six-face annular cone pair; source proof rejects other forms."""
    req(len(faces)==6 and len({f["face"] for f in faces})==6,"not six distinct faces")
    flags={f["face"]:f["face_flags"] for f in faces}
    req(all(x in (4,6) for x in flags.values()),"unmeasured face flags")
    req(all(not f["face_regions"] for f in faces),"unqualified regions")
    req(all(f["source_render_style"]=={"m_id":{"m_id64":-1}} for f in faces),"unmeasured native face style")
    planes=sorted([f for f in faces if f["class"]=="Plane"],key=lambda f:f["surface_fields"]["m_origin"][2]);cones=[f for f in faces if f["class"]=="ConeSurf"]
    req(len(planes)==2 and len(cones)==4,"wrong carrier surface census")
    edge_lookup=collections.defaultdict(list);raw_eval_error=0.; max_loop_gap=0.
    for f in faces:
        ff=f["surface_fields"];vectors=[np.array(ff[k]) for k in ("m_xVec","m_yVec")]
        if f["class"]=="ConeSurf":vectors.append(np.array(ff["m_zVec"]))
        req(np.max(np.abs(np.array(vectors)@np.array(vectors).T-np.eye(len(vectors))))<=TOL,"non-orthonormal source axes")
        if f["class"]=="Plane":req(max(abs(v[2]) for v in vectors)<=TOL,"plane not horizontal")
        else:req(close(ff["m_zVec"],[0,0,-1]),"cone not common vertical")
        for lp in f["loops"]:
            g,_=loop_chain([points(e) for e in lp["edges"]]);max_loop_gap=max(max_loop_gap,g);req(g<=TOL,"native loop does not close")
            for e in lp["edges"]:
                req(e["faces"][e["side"]]==f["face"] and e["other_in_carrier"],"edge left exact carrier")
                q=np.array([surface(f,uv) for uv in e["uv"]])
                delta=np.max(np.linalg.norm(q-points(e),axis=1));raw_eval_error=max(raw_eval_error,delta);req(delta<=TOL,"independent surface evaluator disagreement")
                edge_lookup[e["edge"]].append((f,e))
    reciprocal=0.
    for key,es in edge_lookup.items():
        req(len(es)==2,"edge incidence not two")
        (f,a),(g,b)=es
        req(a["faces"]==b["faces"] and a["side"]!=b["side"] and a["faces"][1-a["side"]]==g["face"],"reciprocal raw owner differs")
        p,q=points(a),points(b);req(p.shape==q.shape,"reciprocal station count differs")
        delta=min(np.max(np.linalg.norm(p-q,axis=1)),np.max(np.linalg.norm(p-q[::-1],axis=1)))
        reciprocal=max(reciprocal,delta);req(delta<=TOL,"reciprocal physical stations disagree")
    req(len(edge_lookup)==12,"expected twelve authored edges")
    z=[p["surface_fields"]["m_origin"][2] for p in planes]
    c=np.array(planes[0]["surface_fields"]["m_origin"][:2]); req(z[1]-z[0]>TOL,"zero axial span")
    req(close(c,planes[1]["surface_fields"]["m_origin"][:2]),"different planar centres")
    req(all(close(c,f["surface_fields"]["m_center"][:2]) for f in cones),"different cone axes")
    half=[f["surface_fields"]["m_halfAngle"] for f in cones]
    req(max(half)-min(half)<=TOL and 0<half[0]<math.pi/2,"not parallel conical profiles")
    radii=[];native_angles=[];native_points=[];circle_classes=[]
    # Two independent annulus loops per plane, all exactly two adjacent cone
    # arcs; angular sweep exactly one closed circle, no hidden intervals.
    for k,p in enumerate(planes):
        req(len(p["loops"])==2 and all(len(lp["edges"])==2 for lp in p["loops"]),"not two two-edge rings")
        rows=[]
        for lp in p["loops"]:
            pts=np.concatenate([points(e) for e in lp["edges"]])
            rs=np.linalg.norm(pts[:,:2]-c,axis=1)
            req(max(rs)-min(rs)<=TOL and np.max(np.abs(pts[:,2]-z[k]))<=TOL,"noncircular / nonplanar ring")
            radius=float(np.mean(rs))
            _,chain=loop_chain([points(e) for e in lp["edges"]])
            seq=np.concatenate([x[:-1] for x in chain]);a=np.unwrap([angle(v,c) for v in np.vstack([seq,seq[0]])]);d=np.diff(a)
            req(abs(abs(sum(d))-2*math.pi)<=TOL and (all(d>ANGLE_EPS) or all(d<-ANGLE_EPS)) and max(abs(d))<math.pi/2,"ring does not sweep once")
            adjacent={e["faces"][1-e["side"]] for e in lp["edges"]}
            req(len(adjacent)==2 and all(any(f["face"]==i for f in cones) for i in adjacent),"wrong ring adjacencies")
            rows.append((radius,adjacent))
            native_angles.extend(angle(v,c) for v in pts)
            native_points.extend((k,radius,v.tolist()) for v in pts)
        rows.sort(key=lambda x:x[0]);req(rows[1][0]-rows[0][0]>TOL,"zero/inverted wall thickness")
        radii.append([x[0] for x in rows]);circle_classes.append([x[1] for x in rows])
    req(circle_classes[0]==circle_classes[1],"pair switches radial role across levels")
    # Each conical half has two exact constant-v circular edges and two
    # exact constant-u straight seams, sharing the same companion half.
    for f in cones:
        req(len(f["loops"])==1 and len(edges(f))==4,"cone trim is not rectangle")
        role=0 if f["face"] in circle_classes[0][0] else 1
        pids={p["face"] for p in planes};sids=circle_classes[0][role]-{f["face"]}
        circ=[];seams=[]
        for e in edges(f):
            other=e["faces"][1-e["side"]];u=np.array(e["uv"])
            if other in pids:
                req(np.ptp(u[:,1])<=TOL and abs(np.ptp(u[:,0])-math.pi)<=TOL,"nonsemicircle cone trimming")
                req(np.all(np.diff(u[:,0])>ANGLE_EPS) or np.all(np.diff(u[:,0])<-ANGLE_EPS),"nonmonotonic cone arc")
                circ.append(other)
            elif other in sids:
                req(np.ptp(u[:,0])<=TOL and len(u)==2,"nonlinear cone axial seam")
                seams.append(other)
            else:raise ValueError("cone edge not admitted ring or seam")
        req(set(circ)==pids and len(circ)==2 and len(seams)==2,"wrong conical half census")
        h=f["surface_fields"]["m_halfAngle"];vfrom=lambda zz:(f["surface_fields"]["m_center"][2]-zz)/math.cos(h)
        for k in range(2):
            req(abs(vfrom(z[k])*math.sin(h)-radii[k][role])<=TOL,"analytic cone/plane ring differs")
    # No geometric welding of arbitrary positions: angular equivalence only
    # between two evaluations of a shared analytic ray, under 1e-12 rad.
    # Every authored station is checked again on the constructed carrier.
    angles=sorted((0. if ang_distance(a,0.)<=ANGLE_EPS else a) for a in native_angles)
    arr=[]
    for a in angles:
        if not arr or a-arr[-1]>ANGLE_EPS: arr.append(a)
    req(arr[0]==0. and len(arr)<=256,"native station budget")
    # Each arc is refined only to bounded source chord deviation; all
    # original source stations remain, no drop by area/length threshold.
    max_r=max(max(x) for x in radii); refined=[]
    for a,b in zip(arr,arr[1:]+[2*math.pi]):
        n=1
        while max_r*(1-math.cos((b-a)/(2*n)))>SAG_FT:n*=2;req(n<=64,"chord budget")
        refined.extend(a+(b-a)*i/n for i in range(n))
    n=len(refined);req(8<=n<=4096,"mesh station budget")
    vertices=np.array([[c[0]+r*math.cos(a),c[1]+r*math.sin(a),z[k]] for k in range(2) for r in radii[k] for a in refined])
    def idx(k,role,i):return (2*k+role)*n+i%n
    triangles=[]; owner=[]
    def orient_tri(t,f):
        q=vertices[list(t)];a=np.cross(q[1]-q[0],q[2]-q[0]);req(norm(a)>0,"nonzero triangle lost")
        score=np.dot(a,normal(f,q.mean(axis=0)))
        req(abs(score)>0,"orientation ambiguous")
        if score<0:t=(t[0],t[2],t[1])
        triangles.append(t);owner.append(f["face"])
    # Match each half from its exact local source chart, not arbitrary face tag.
    def cone_part(role,a):
        out=[]
        for f in cones:
            if f["face"] not in circle_classes[0][role]:continue
            x,y=(np.array(f["surface_fields"][k]) for k in ("m_xVec","m_yVec"))
            radial=np.array([math.cos(a),math.sin(a),0]);u=math.atan2(np.dot(radial,y),np.dot(radial,x))
            bounds=f["surface_fields"]["m_Envelope"]["m_corners"]
            if bounds[0][0]<u<bounds[1][0]:out.append(f)
        req(len(out)==1,"undefined/overlapping conical chart")
        return out[0]
    for i,a in enumerate(refined):
        j=(i+1)%n;b=refined[i+1] if i<n-1 else 2*math.pi;mid=(a+b)/2
        for k,p in enumerate(planes):
            v=(idx(k,0,i),idx(k,1,i),idx(k,1,j),idx(k,0,j))
            orient_tri(v[:3],p);orient_tri((v[0],v[2],v[3]),p)
        for role in range(2):
            f=cone_part(role,mid)
            v=(idx(0,role,i),idx(0,role,j),idx(1,role,j),idx(1,role,i))
            orient_tri(v[:3],f);orient_tri((v[0],v[2],v[3]),f)
    source_error=max(min(np.linalg.norm(vertices[idx(k,int(abs(r-radii[k][1])<TOL),i)]-p) for i in range(n)) for k,r,p in native_points)
    req(source_error<=TOL,"authored stations missed")
    all_raw=np.concatenate([points(e) for f in faces for e in edges(f)])
    all_station_error=max(float(np.min(np.linalg.norm(vertices-p,axis=1))) for p in all_raw)
    req(all_station_error<=TOL,"reciprocal/native source station missing")
    dirs=collections.Counter((x,y) for t in triangles for x,y in zip(t,t[1:]+t[:1]))
    req(all(count==1 and dirs.get((y,x))==1 for (x,y),count in dirs.items()),"carrier not closed/paired opposite winding")
    origin=np.array([*c,sum(z)/2]);vol=sum(np.dot(vertices[t[0]]-origin,np.cross(vertices[t[1]]-origin,vertices[t[2]]-origin))/6 for t in triangles)
    expected=math.pi*(z[1]-z[0])/3*((radii[0][1]**2+radii[0][1]*radii[1][1]+radii[1][1]**2)-(radii[0][0]**2+radii[0][0]*radii[1][0]+radii[1][0]**2))
    req(vol>0 and expected>0,"nonpositive orientation or annular shell")
    # Exact radial chord bound; no claim of exact continuous-surface equality.
    sag=max(max_r*(1-math.cos((b-a)/2)) for a,b in zip(refined,refined[1:]+[2*math.pi]))
    req(sag<=SAG_FT,"source chord error")
    failures={}
    for p in planes:
        rings=old_plane_polygon(p); rings=sorted(rings,key=lambda q:np.mean(np.linalg.norm(q,axis=1)))
        inner,outer=(Polygon(q) for q in rings)
        cross=inner.boundary.intersection(outer.boundary)
        failures[str(p["face"])]={"inner_stations":len(rings[0]),"outer_stations":len(rings[1]),"raw_inner_inside_outer":outer.contains(inner),"raw_ring_crossing_count":len(cross.geoms) if hasattr(cross,"geoms") else int(not cross.is_empty),"raw_inner_outside_outer_ft2":inner.difference(outer).area}
    return {"native_faces":6,"native_reciprocal_edges":12,"native_max_reciprocal_error_ft":reciprocal,"independent_eval_max_ft":raw_eval_error,"native_loop_max_gap_ft":max_loop_gap,"radii_ft":radii,"raw_plane_polygon":failures,"native_angle_stations":len(arr),"common_angle_stations":n,"source_stations_max_error_ft":all_station_error,"planar_source_stations_max_error_ft":source_error,"native_face_render_styles_all_unassigned":True,"candidate_triangles":len(triangles),"candidate_face_counts":dict(collections.Counter(owner)),"candidate_closed_opposite_winding":True,"analytic_chord_bound_ft":sag,"candidate_shell_volume_ft3":vol,"analytic_shell_volume_ft3":expected,"shell_relative_volume_difference":abs(vol-expected)/expected,"qto_promoted":False}

def disconnected_source_gate(faces, refused):
    lookup=collections.defaultdict(list)
    for f in faces:
        for e in edges(f):lookup[e["edge"]].append((f,e))
    req(len(faces)==6,"scope six faces")
    req(all(len(v)==2 for v in lookup.values()),"reciprocal edge count")
    recipro=0.
    for es in lookup.values():
        (f,a),(g,b)=es;req(a["faces"]==b["faces"] and a["side"]!=b["side"],"shared owner mismatch")
        p,q=points(a),points(b);req(p.shape==q.shape,"edge station mismatch")
        delta=min(np.max(np.linalg.norm(p-q,axis=1)),np.max(np.linalg.norm(p-q[::-1],axis=1)))
        recipro=max(recipro,delta)
    gaps=[]
    for f in faces:
        if f["face"] not in refused:continue
        for lp in f["loops"]:
            widest,chain=loop_chain([points(e) for e in lp["edges"]])
            for p,q in zip(chain,chain[1:]+chain[:1]):
                a,b=p[-1],q[0];dist=norm(a-b)
                if dist<=TOL:continue
                # Search complete carrier raw edge endpoint pairs. No inferred
                # polygon bridging. Exact .2 mm gap cannot be closed by tolerance.
                bridging_edges=[]
                for edge,es in lookup.items():
                    pp=points(es[0][1])
                    if min(max(norm(pp[0]-a),norm(pp[-1]-b)),max(norm(pp[0]-b),norm(pp[-1]-a)))<=TOL:bridging_edges.append(edge)
                gaps.append({"gap_ft":dist,"gap_mm":dist*304.8,"native_bridge_edge_count":len(bridging_edges)})
    req(len(gaps)==2,"expected two gap faces")
    req(all(abs(x["gap_mm"]-.2)<1e-6 and x["native_bridge_edge_count"]==0 for x in gaps),"unexpected gap or bridge")
    return {"native_faces":6,"native_reciprocal_edges":len(lookup),"max_reciprocal_sample_disagreement_ft":recipro,"source_gaps":gaps,"decision":"hold; missing native bridge, no tolerance widening"}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("census",type=Path);ap.add_argument("scope",type=Path);ap.add_argument("output",type=Path);args=ap.parse_args()
    rs=[json.loads(l) for l in args.census.open()];scope=json.load(args.scope.open())
    req(rs[0]["file_sha"]==SOURCE_SHA,"unexpected source pin")
    by=collections.defaultdict(list); placements=collections.defaultdict(list); statuses=collections.defaultdict(list)
    for x in rs:
        if x["kind"]=="raw_face":by[x["owner"],x["carrier"]].append(x)
        if x["kind"]=="placement":placements[x["root"]].append(x)
        if x["kind"]=="face_status":statuses[x["owner"],x["carrier"]].append(x)
    req(not any(x["kind"] in ("root_refused","raw_face_refusal") for x in rs),"source witness refusal")
    req(all(not x["diagnostics"] for x in rs if x["kind"]=="root"),"selection diagnostics")
    req(all(not x["hidden"] and not x["filtered"] and x["class"]=="Geometry" for q in placements.values() for x in q),"unexpected selection")
    repaired={};hold={}
    for key,faces in by.items():
        if key[0] in OWNERS:
            req(key[1]==93,"unqualified owner carrier")
            repaired[key]=verify_closed_shell(faces)
        elif key[0] in DISCONNECTED:
            failed={x["face"] for x in statuses[key] if x["status"]=="refused"}
            hold[key]=disconnected_source_gate(faces,failed)
        else:raise ValueError("unexpected raw carrier")
    req(len(repaired)==2 and len(hold)==12,"unexpected carrier count")
    box_ready=box_held=negative=0;root_counts=collections.Counter();max_rigid=0.
    for r,pp in placements.items():
        failed={(x["owner"],x["carrier"]) for x in pp if any(y["status"]=="refused" for y in statuses[x["owner"],x["carrier"]])}
        for x in pp:
            m=np.array(x["transform"]);req(close(m[3],[0,0,0,1]),"nonaffine placement")
            err=float(np.max(np.abs(m[:3,:3].T @ m[:3,:3]-np.eye(3))));max_rigid=max(max_rigid,err)
            req(err<=TOL and abs(abs(np.linalg.det(m[:3,:3]))-1)<=TOL,"nonrigid native placement")
        if scope[str(r)]["class"]=="valve_saved":
            req(not failed,"negative controls have failed face");negative+=1
        elif failed and failed<=set(repaired):
            req(len(failed)==1 and "triangulated area mismatch" in scope[str(r)]["reason"],"diagnostic mismatch");box_ready+=1
            root_counts[next(iter(failed))]+=1
        elif failed and failed<=set(hold):
            req(len(failed)==2 and "disconnected UV" in scope[str(r)]["reason"],"diagnostic mismatch");box_held+=1
        else:raise ValueError("unreconciled root")
    req((box_ready,box_held,negative)==(71,15,16),"root scope changed")
    report={"schema_version":1,"source_sha256":SOURCE_SHA,"raw_probe_sha256":sha(args.census),"source_scope_sha256":sha(args.scope),"root_census":{"box":box_ready+box_held,"negative_saved":negative,"candidate_source_complete":box_ready,"withheld_disconnected":box_held},"native_record_census":[x for x in rs if x["kind"]=="scan"],"native_pointer_calls":next(x for x in rs if x["kind"]=="pointer_census"),"selected_placement_count":sum(map(len,placements.values())),"max_rigid_transform_gram_error":max_rigid,"distinct_source_faces":sum(map(len,statuses.values())),"refused_faces":sum(x["status"]=="refused" for v in statuses.values() for x in v),"source_annulus_prototype":[{"owner_public_id":key[0],"carrier":key[1],"placed_occurrences":root_counts[key],**v} for key,v in sorted(repaired.items())],"held":[{"owner_public_id":key[0],"carrier":key[1],**v} for key,v in sorted(hold.items())],"production_ifc_written":False,"production_quantity_promoted":False,"vendor_tag_identity_claim":False,"limitations":["Analytic source shell prototype only; code exercises no actual IFC writer or downstream renderer, no material/semantic preservation or vendor geometry accuracy claim.","M20-v1 feature rlib retained locally; default face refusal categories reproduce actual M21 measured outputs. Exact ownership, no raw triangle arrays published."]}
    args.output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
if __name__=="__main__":main()
