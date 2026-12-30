#!/usr/bin/env python3
"""Exact-rational collapsed Hermite edge + isolated source-face experiment.

Pinned public raw source witness only. No IFC, quantity, or solid assertion.
All exact-arithmetic statements concern serialized binary64 data interpreted
as exact rationals. Numeric mesh and nearest normal checks are diagnostics.
"""
import argparse, collections, json, math, pathlib
from fractions import Fraction as F
import numpy as np
from audit_m18_hermite_raw import Hermite, need, bern

def q(v):return F(float(v))
def vec(x):return tuple(map(q,x))
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def scale(a,b):return tuple(x*b for x in a)
def l1(a):return sum(map(abs,a))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
Z=(F(0),)*3

def exact_net(f,i,j):
    us,vs=list(map(q,f["m_uParams"])),list(map(q,f["m_vParams"]))
    du=us[i+1]-us[i];dv=vs[j+1]-vs[j]
    net=[[None]*4 for _ in range(4)]
    for a in (0,1):
        for b in (0,1):
            x,y=3*a,3*b; sx,sy=1-2*a,1-2*b
            n=f["m_NodeArray"][(j+b)*len(us)+i+a]
            p=vec(n["m_iPoint"])
            U=scale(vec(n["m_iTangent"][0]),sx*du/3)
            V=scale(vec(n["m_iTangent"][1]),sy*dv/3)
            W=scale(vec(n["m_iMixedDer"]),sx*sy*du*dv/9)
            net[x][y]=p;net[x+sx][y]=add(p,U);net[x][y+sy]=add(p,V)
            net[x+sx][y+sy]=add(add(add(p,U),V),W)
    return net,du,dv

def pole_limit_controls(net,du,dv):
    need(all(p==net[0][0] for p in net[0]),"collapsed side is not exactly constant")
    # P_v(0,v)=0; P_u x P_v / u -> P_u(0,v) x P_uv(0,v).
    A=[scale(sub(net[1][j],net[0][j]),3/du) for j in range(4)]
    B=[scale(sub(A[j+1],A[j]),3/dv) for j in range(3)]
    # Bernstein product of degree 3 and 2 -> degree 5 vector cross coefficients.
    C=[Z for _ in range(6)]
    for i,a in enumerate(A):
        for j,b in enumerate(B):
            w=F(math.comb(3,i)*math.comb(2,j),math.comb(5,i+j))
            C[i+j]=add(C[i+j],scale(cross(a,b),w))
    return C

def derivative_bounds(net,du,dv):
    U=[scale(add(sub(net[i+2][j],scale(net[i+1][j],2)),net[i][j]),6/du**2)
       for i in range(2) for j in range(4)]
    V=[scale(add(sub(net[i][j+2],scale(net[i][j+1],2)),net[i][j]),6/dv**2)
       for i in range(4) for j in range(2)]
    W=[scale(sub(sub(net[i+1][j+1],net[i+1][j]),sub(net[i][j+1],net[i][j])),9/(du*dv))
       for i in range(3) for j in range(3)]
    # L1 norm >= Euclidean; exact rational conservative bound.
    return tuple(max(map(l1,x)) for x in (U,V,W))

def trial(row,occ):
    f=row["surface_fields"];h=Hermite(f)
    us,vs=list(map(q,f["m_uParams"])),list(map(q,f["m_vParams"]))
    need(h.constructed is True and h.orient is True,"unmeasured flags")
    need(us[0]==vs[0]==0 and vs[-1]==1 and len(us)==4 and len(vs)==3,"unmeasured grid signature")
    need(len(row["loops"])==1 and len(row["loops"][0]["edges"])==3,"not exactly three saved trim edges")
    need(all(e["other_in_carrier"] for e in row["loops"][0]["edges"]),"unresolved adjacent face")
    # Exact collapsed-side proof and limit non-singularity, including shared
    # normal at middle v knot from independent adjacent native patches.
    pole=[];limits=[];min_y=None;max_x=F(0);max_z=F(0)
    for j in range(len(vs)-1):
        net,du,dv=exact_net(f,0,j)
        need(all(p==net[0][0] for p in net[0]),"nonconstant source pole")
        pole.append(net[0][0])
        C=pole_limit_controls(net,du,dv)
        need(all(c[1]>0 for c in C),"normal limit not positively bounded")
        if limits:need(limits[-1][-1]==C[0],"nonmatching derivative limit at native v knot")
        limits.append(C)
        min_y=min(c[1] for c in C) if min_y is None else min(min_y,*(c[1] for c in C))
        max_x=max(max_x,*(abs(c[0]) for c in C));max_z=max(max_z,*(abs(c[2]) for c in C))
    need(all(x==pole[0] for x in pole),"pole point differs by knot cell")
    # The saved third edge is *not* a rectangle side. It bows to
    # v>1, within the native envelope, with monotone u. Preserve its exact
    # piecewise-linear UV samples instead of filling a rectangle.
    U=float(us[-1]);V=float(vs[-1]);sides={};snap=0.;top=None
    for edge in row["loops"][0]["edges"]:
        uv=np.asarray(edge["uv"],float); possibilities=[]
        for side,axis,fixed,maxval in ((0,1,0.,U),(1,0,U,V)):
            variation=uv[:,1-axis]
            residual=max(float(np.max(np.abs(uv[:,axis]-fixed))),abs(float(variation.min())),abs(float(variation.max())-maxval))
            monotone=bool((np.diff(variation)>=-1e-12).all() or (np.diff(variation)<=1e-12).all())
            if residual<=1e-12 and monotone:possibilities.append((side,variation,residual))
        if len(possibilities)==1:
            side,var,err=possibilities[0];need(side not in sides,"duplicate trim side")
            sides[side]=list(np.clip(var,0.,U if side==0 else V));snap=max(snap,err)
        else:
            need(not possibilities and top is None,"ambiguous third edge")
            uv=uv if uv[0,0]<uv[-1,0] else uv[::-1]
            err=max(abs(float(uv[0,0])),abs(float(uv[-1,0])-U),abs(float(uv[0,1])-V),abs(float(uv[-1,1])-V))
            need(err<=1e-12 and (np.diff(uv[:,0])>0).all() and (uv[:,1]>=V-1e-12).all() and (uv[:,1]<=h.env[1,1]).all(),"third edge not a measured monotone upper trim")
            top=[tuple(map(q,p)) for p in uv];top[0]=(F(0),F(1));top[-1]=(us[-1],F(1));snap=max(snap,err)
    need(set(sides)=={0,1} and top is not None,"not exact lower, right and bowed upper trim")
    vmax=max(p[1] for p in top)
    need(vmax>1 and vmax<=q(h.env[1,1]),"upper trim continuation missing/outside envelope")
    vcover=[*vs[:-1],vmax]
    # Exact extension of each last-v cubic beyond its final knot.
    def bez(c,t):
        return tuple(sum(F(math.comb(len(c)-1,k))*t**k*(1-t)**(len(c)-1-k)*c[k][a] for k in range(len(c))) for a in range(3))
    def extend(net,t):
        result=[]
        for c in net:
            d=[scale(sub(c[k+1],c[k]),3) for k in range(3)]
            end=bez(c,t)
            result.append([c[0],add(c[0],scale(d[0],t/3)),sub(end,scale(bez(d,t),t/3)),end])
        return result
    n_u=[1]*(len(us)-1);n_v=[1]*(len(vs)-1);cell_bounds={}
    target=F(1,2000)
    for i in range(len(us)-1):
        for j in range(len(vs)-1):
            net,du,dv=exact_net(f,i,j)
            if j==len(vs)-2:
                ext=(vcover[j+1]-vcover[j])/dv
                net=extend(net,ext);dv*=ext
            bounds=derivative_bounds(net,du,dv)
            cell_bounds[i,j]=(du,dv,bounds)
            mu,mv,muv=bounds
            choices=[]
            for ku in range(1,65):
                for kv in range(1,65):
                    a,b=du/ku,dv/kv
                    if (a*a*mu+2*a*b*muv+b*b*mv)/8<=target:
                        choices.append((ku*kv,ku,kv));break
            need(choices,"source-cell subdivision budget")
            _,ku,kv=min(choices)
            n_u[i]=max(n_u[i],ku);n_v[j]=max(n_v[j],kv)
    sag=F(0)
    for (i,j),(du,dv,(mu,mv,muv)) in cell_bounds.items():
        a,b=du/n_u[i],dv/n_v[j]
        sag=max(sag,(a*a*mu+2*a*b*muv+b*b*mv)/8)
    need(sag<=target,"exact rational clipped-grid chord estimate")
    # Add native edge stations and top knots to the exact-rational regular
    # lattice; clip each rectangle by the corresponding exact UV line.
    def stations(knots,count,extra):
        x={a+(b-a)*F(k,n) for a,b,n in zip(knots,knots[1:],count) for k in range(n+1)}
        for e in extra:
            e=min(max(q(e),knots[0]),knots[-1])
            # Canonicalize only sub-1e-12 boundary roundoff, preserving exact
            # regular knots; measure resulting error separately above.
            if not any(abs(e-k)<=F(1,10**12) for k in x):x.add(e)
        return sorted(x)
    ug=stations(us,n_u,sides[0])
    ug=sorted(set(ug)|{p[0] for p in top})
    vg=stations(vcover,n_v,sides[1]+[1.])
    def normal_limit(v):
        j=min(int(np.searchsorted(h.v,v,side="right")-1),len(vs)-2)
        t=(v-h.v[j])/(h.v[j+1]-h.v[j]);C=np.asarray(limits[j],float)
        N=bern(5,t)@C;return N/np.linalg.norm(N)
    verts=[];normals=[];index={}
    def vertex(uv):
        if uv in index:return index[uv]
        u,v=map(float,uv)
        if u==0.:
            need(0<=v<=1,"pole vertex outside exact proof")
            p=np.asarray(pole[0],float);n=normal_limit(v)
        else:p,n=h.evaluate([u,v])
        need(n is not None and np.isfinite(n).all(),f"non-pole vertex normal singular at {(u,v)}")
        index[uv]=len(verts);verts.append(p);normals.append(n);return index[uv]
    tri=[];omitted=0;min_dot=1.;minimum_area=math.inf;uv_area=F(0)
    for u0,u1 in zip(ug,ug[1:]):
        seg=next((t for t in zip(top,top[1:]) if t[0][0]<=u0<u1<=t[1][0]),None)
        need(seg is not None,"grid strip crosses source trim knot")
        (x0,y0),(x1,y1)=seg
        upper=lambda u:y0+(y1-y0)*(u-x0)/(x1-x0)
        at=lambda p:p[1]-upper(p[0])
        for v0,v1 in zip(vg,vg[1:]):
            polygon=[(u0,v0),(u1,v0),(u1,v1),(u0,v1)];clipped=[]
            for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                da,db=at(a),at(b)
                if da<=0:clipped.append(a)
                if (da<0<db) or (db<0<da):
                    t=da/(da-db);clipped.append(tuple(a[k]+t*(b[k]-a[k]) for k in (0,1)))
            clipped=list(dict.fromkeys(clipped))
            if len(clipped)<3:continue
            for k in range(1,len(clipped)-1):
                uv=(clipped[0],clipped[k],clipped[k+1])
                area=((uv[1][0]-uv[0][0])*(uv[2][1]-uv[0][1])-(uv[1][1]-uv[0][1])*(uv[2][0]-uv[0][0]))/2
                need(area>=0,"trim triangle UV winding")
                if area==0:continue
                uv_area+=area
                t=tuple(vertex(x) for x in uv)
                x,y,z=[verts[j] for j in t];N=np.cross(y-x,z-x);norm=np.linalg.norm(N)
                if sum(p[0]==0 for p in uv)==2:
                    need(norm==0.,"purported pole triangle not intrinsically zero");omitted+=1;continue
                need(norm>0 and math.isfinite(norm),"unexpected degenerate face triangle")
                dots=np.array([normals[j] for j in t])@(N/norm)
                need(float(dots.min())>0.,"triangle orientation disagrees with analytic corner normals")
                min_dot=min(min_dot,float(dots.min()));minimum_area=min(minimum_area,float(norm/2));tri.append(t)
    expected_area=sum((b[0]-a[0])*(a[1]+b[1])/2 for a,b in zip(top,top[1:]))
    need(uv_area==expected_area,"clipped UV tiling does not cover source polygon exactly")
    verts=np.asarray(verts);normals=np.asarray(normals)
    return dict(exact_constant_boundary=True,exact_positive_limit_y_lower=float(min_y),
        exact_limit_x_abs_bound=float(max_x),exact_limit_z_abs_bound=float(max_z),
        exact_shared_limit_at_native_v_knot=True,first_order_limit_angle_conservative_deg=math.degrees(math.atan(float((max_x+max_z)/min_y))),
        max_trim_uv_boundary_canonicalization=snap,upper_trim_v_max=float(vmax),source_face_clipped_grid_sag_exact_bound_ft=float(sag),exact_uv_polygon_area_covered=True,
        nominal_grid_pieces_u=n_u,nominal_grid_pieces_v=n_v,actual_source_face_vertices=len(verts),
        actual_source_face_triangles=len(tri),intrinsic_pole_zero_triangles_omitted=omitted,
        minimum_positive_triangle_area_ft2=minimum_area,minimum_triangle_corner_normal_dot=min_dot),verts,np.asarray(tri,int),normals

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("raw",type=pathlib.Path,nargs="+");p.add_argument("--mesh-dir",type=pathlib.Path)
    a=p.parse_args();by_model=[];proofs=[]
    for path in a.raw:
        rows=[json.loads(l) for l in path.open() if l.strip()]
        header=rows[0];need(header["file_sha"] in {"747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906","b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c"},"unknown public input digest")
        need(rows[-1]["kind"]=="pointer_census","incomplete raw source proof")
        candidates=[r for r in rows if r.get("kind")=="raw_face" and r["class"]=="HermiteSurf" and r["carrier"]==384 and r["face"]==653 and r["tag"]==14]
        count=0;covered=collections.Counter()
        for r in candidates:
            occ=[x for x in rows if x["kind"]=="carrier" and x["owner"]==r["owner"] and x["carrier"]==r["carrier"]]
            need(len(occ)>0 and all(x["hidden"] is False and x["filtered"] is False for x in occ),"no exact selected visible carrier evidence")
            for x in occ:
                need(np.isfinite(np.asarray(x["transform"],float)).all(),"nonfinite native placement")
                covered[x["root"]]+=1
            proof,verts,tri,normals=trial(r,occ);proofs.append(proof);count+=1
            if a.mesh_dir:
                a.mesh_dir.mkdir(parents=True,exist_ok=True)
                np.savez(a.mesh_dir/(path.stem+"-"+str(r["owner"])+".npz"),vertices=verts,triangles=tri,normals=normals)
        need(set(covered)==set(header["roots"]) and all(n==1 for n in covered.values()),"not exactly one selected pole carrier for each pinned root")
        by_model.append(dict(source_sha=header["file_sha"],distinct_current_owner_pole_faces=count,
            source_roots_with_exactly_one_selected_visible_pole_carrier=len(covered)))
    need(sum(x["distinct_current_owner_pole_faces"] for x in by_model)==7,"not measured seven pole owner faces")
    shared={k:v for k,v in proofs[0].items() if all(p[k]==v for p in proofs)}
    ranges={k:[min(p[k] for p in proofs),max(p[k] for p in proofs)] for k in proofs[0] if k not in shared}
    need(all(type(proofs[0][k]) is float for k in ranges),"discrete topology/mesh proof changed")
    print(json.dumps(dict(models=by_model,shared_pole_face_proof=shared,range_of_per_owner_numeric_results=ranges,
        total_experimental_source_face_triangles=sum(p["actual_source_face_triangles"] for p in proofs),whole_body_validated=False,
        source_face_only=True,analytic_exact_arithmetic_scope="native binary64 nodes interpreted as rationals, canonical three-edge UV polygon with exact clipped-grid continuation",
        limitations=["two adjacent ruled faces not source-evaluated here","no IFC geometry or Qto emitted","actual mesh coordinates and orientation verified numerically; exact sag applies canonical clipped UV polygon, not any rounded output corner"]),indent=2,sort_keys=True))
if __name__=="__main__":main()
