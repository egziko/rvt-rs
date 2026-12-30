#!/usr/bin/env python3
"""Independent source-backed SurfRev/Ruled trim reparameterization for pinned sink faces.
Read-only: exact reciprocal source UV stations, exact raw profile witnesses,
monotone radius certificate using exact Fraction Bernstein controls.
No extracted IFC mesh, no volume claim, no global trim modification.
"""
import argparse,collections,json,math,sys
from pathlib import Path
from fractions import Fraction as F
from math import comb
import numpy as np
from scipy.optimize import brentq
from audit_m19_nurbs_raw import Curve,Surface,numeric,need

TARGETS={140:(793,141),146:(787,139)}
PINS={
"747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":10,
"b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":4,
}
def add(a,b):
    return [(a[i] if i<len(a) else F(0))+(b[i] if i<len(b) else F(0)) for i in range(max(len(a),len(b)))]
def mul(a,b):
    c=[F(0)]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):c[i+j]+=x*y
    return c
def scale(a,s):return [x*s for x in a]
def derivative(a):return [a[i]*i for i in range(1,len(a))]
def power_from_bern(a):
    n=len(a)-1
    return [sum(a[i]*comb(n,i)*comb(n-i,j-i)*(-1)**(j-i) for i in range(j+1)) for j in range(n+1)]
def bern_from_power(a):
    n=len(a)-1
    return [sum(a[i]*F(comb(j,i),comb(n,i)) for i in range(j+1)) for j in range(n+1)]
def bez_homogeneous(curve):
    need(curve.cls=="GNurbSpline","not raw source NURBS")
    f=curve.f;d=f["m_Degree"];n=len(f["m_ctrlPoints"]);k=f["m_Knots"];r=f["m_endParams"]
    need(n==d+1 and k==[r[0]]*n+[r[1]]*n,"not one clamped native Bezier span")
    h=[]
    for c in f["m_ctrlPoints"]:
        w=F(c["m_w"]); p=[F(x) for x in c["m_Point"]]
        need(w>0,"nonpositive exact native weight")
        h.append([v*w for v in p]+[w])
    return h
def radial_derivative_controls(h):
    A,B,W=(power_from_bern([q[i] for q in h]) for i in (0,1,3))
    N=add(mul(add(mul(A,derivative(A)),mul(B,derivative(B))),W),
          scale(mul(add(mul(A,A),mul(B,B)),derivative(W)),-1))
    return bern_from_power(N)
def local_homogeneous(h,f):
    axes=[[F(v) for v in f[n]] for n in ("m_xVec","m_yVec","m_zVec")]
    o=[F(v) for v in f["m_center"]]
    return [[sum(axes[k][i]*(p[i]-p[3]*o[i]) for i in range(3)) for k in range(3)]+[p[3]] for p in h]
def sphere_bound(profile_h,adjacent_h):
    # Select the source profile's axis-end elevation and exact sphere center
    # from one raw profile point, rather than a fitted sphere. This is a
    # diagnostic analytic constraint; exact rational residual bounds include
    # all binary64 roundoff in the stored points/weights and local basis.
    a=[v/profile_h[0][3] for v in profile_h[0][:3]]
    b=[v/profile_h[-1][3] for v in profile_h[-1][:3]]
    z0=b[2];dz=a[2]-z0
    need(dz<0,"invalid source profile sphere branch")
    R=-(a[0]*a[0]+a[1]*a[1]+dz*dz)/(2*dz)
    need(R>0,"invalid source sphere center")
    residuals=[];zmins=[]
    for h in (profile_h,adjacent_h):
        A,B,C,W=(power_from_bern([q[i] for q in h]) for i in range(4));D=add(C,scale(W,-z0))
        N=add(add(add(mul(A,A),mul(B,B)),mul(D,D)),scale(mul(D,W),2*R))
        nb=bern_from_power(N)
        # positive W controls bound the squared denominator everywhere
        wmin=min(q[3] for q in h)
        residuals.append(max(abs(x) for x in nb)/(wmin*wmin))
        zmins.append(min(q[2]/q[3] for q in h))
    # For two equal radii r, the two z values on these branches satisfy
    #   (F1-F2) = (z1-z2)*(z1+z2-2z0+2R).
    # Lower bound from positive-weight convex hull z bounds.
    d=zmins[0]+zmins[1]-2*z0+2*R
    need(d>0,"could not prove same sphere branch")
    return (residuals[0]+residuals[1])/d
def bern_split_half(v):
    """Exact de Casteljau bisection of Bernstein coefficients."""
    l=[v[0]];r=[v[-1]]
    while len(v)>1:
        v=[(a+b)/2 for a,b in zip(v,v[1:])]
        l.append(v[0]);r.append(v[-1])
    return l,r[::-1]
def prove_nonpositive(coeff,budget=4096):
    stack=[coeff];n=0
    while stack:
        q=stack.pop();n+=1
        if max(q)<=0:continue
        if min(q)>0 or n>=budget:return False,n
        stack.extend(bern_split_half(q))
    return True,n
def radius_limit_polynomial(h,r2):
    A,B,W=(power_from_bern([q[i] for q in h]) for i in (0,1,3))
    return bern_from_power(add(add(mul(A,A),mul(B,B)),scale(mul(W,W),-r2)))
def radius_domain_proof(h,ah):
    # Bound the entire adjacent curve's radial norm into the revolution
    # interval, allowing a tiny exact endpoint allowance for source binary64
    # noise. Profile y≈0, radial maximum differs from exact x by <<1e-12ft.
    r0=abs(h[0][0]/h[0][3])
    eps=F(1,10**12)
    # lower radius proof excludes pole/undefined azimuth on this trim.
    lower=F(1,10**4)
    hi,n1=prove_nonpositive(radius_limit_polynomial(ah,(r0+eps)**2))
    lo,n2=prove_nonpositive(scale(radius_limit_polynomial(ah,lower**2),-1))
    need(hi and lo,"adjacent source curve radius is not bounded in native profile interval")
    return n1+n2
def audit(rows,Hermite):
    head=next(r for r in rows if r["kind"]=="header");expected=PINS[head["file_sha"]]
    curves={(r["owner"],r["curve_index"]):Curve(r) for r in rows if r["kind"]=="raw_curve"}
    faces={(r["owner"],r["carrier"],r["face"]):r for r in rows if r["kind"]=="raw_face"}
    maxima=collections.defaultdict(float);c=collections.Counter();seen=set()
    for key,r in faces.items():
        if r["carrier"]!=384 or r["tag"] not in TARGETS:continue
        et,ot=TARGETS[r["tag"]]
        surf=Surface(r,curves,Hermite);pf=surf.profiles["m_pProfileCurve"];f=surf.f
        need(surf.cls=="SurfRev" and pf.raw_verified and pf.f["m_Degree"]==2,"unexpected survey surface/profile")
        h=bez_homogeneous(pf)
        controls=radial_derivative_controls(h)
        need(max(controls)<0,"native revolution radius not provably monotone")
        c["exact_negative_revolution_radial_derivative_controls"]+=len(controls)
        mat=np.stack([numeric(f[n]) for n in ("m_xVec","m_yVec","m_zVec")])
        o=numeric(f["m_center"]);env=numeric(f["m_Envelope"]["m_corners"])
        need(np.max(np.abs(mat@mat.T-np.eye(3)))<1e-12,"nonorthogonal native revolution frame")
        e=next(x for l in r["loops"] for x in l["edges"] if x["edge"]==et)
        need((key[0],et) not in seen,"duplicate source trim")
        seen.add((key[0],et))
        fid=e["faces"][1-e["side"]];other=faces[(key[0],key[1],fid)];adj=Surface(other,curves,Hermite)
        oe=next(s for t in other["loops"] for s in t["edges"] if s["edge"]==et)
        need(other["tag"]==ot and adj.cls=="RuledSurf" and e["side"]!=oe["side"] and e["faces"]==oe["faces"],"wrong reciprocal source trim")
        x=numeric(oe["uv"]);y=numeric(e["uv"])
        need(x.shape==y.shape and np.max(np.abs(x[:,1]))<1e-12,"not native iso-v=0 trim")
        need(np.all(np.diff(x[:,0])>0) or np.all(np.diff(x[:,0])<0),"nonmonotonic adjacent source parameter")
        ap=adj.profiles["m_pProfileCurve1"];need(ap.raw_verified and ap.f["m_Degree"]==3,"unmeasured adjacent native profile")
        ah=local_homogeneous(bez_homogeneous(ap),f)
        # Convex-hull azimuth half-space up to source floating residual;
        # the angular origin is local x, with y tiny negative only at seam.
        ylower=min(p[1]/p[3] for p in ah)
        need(ylower>=F(-1e-12),"adjacent curve leaves native half revolution")
        c["exact_radius_domain_proofs"]+=1
        c["exact_radius_bernstein_subdivision_nodes"]+=radius_domain_proof(h,ah)
        maxima["max_adjacent_half_plane_roundoff_ft"]=max(maxima["max_adjacent_half_plane_roundoff_ft"],float(max(F(0),-ylower)))
        zbound=sphere_bound(h,ah)
        maxima["max_exact_rational_implicit_same_radius_z_bound_mm"]=max(maxima["max_exact_rational_implicit_same_radius_z_bound_mm"],float(zbound)*304.8)
        rd=radial_derivative_controls(ah)
        if min(rd)>=0 or max(rd)<=0:
            c["adjacent_radial_monotone_bernstein_proofs"]+=1
        # Numerical inversion of exact source profile's radius, not a fitted
        # path. This guard admits only endpoints within source roundoff.
        def inv(q):
            lx,ly,lz=mat@(q-o); rad=math.hypot(lx,ly)
            a,b=env[:,1];rr=lambda v:np.linalg.norm(pf.point(v)[:2])-rad
            if rr(a)*rr(b)>0:
                t=min((a,b),key=lambda z:abs(rr(z)))
                need(abs(rr(t))<=1e-12,"radius outside native envelope")
                c["numerically_canonicalized_radial_endpoints"]+=1
            else:t=brentq(rr,a,b,xtol=1e-12)
            p=pf.point(t);u=math.atan2(ly,lx)-math.atan2(p[1],p[0])
            # Source half revolution selects the unique branch, not a fitted angle.
            options=[u+2*math.pi*k for k in (-1,0,1) if env[0,0]-1e-9<=u+2*math.pi*k<=env[1,0]+1e-9]
            need(len(options)==1,"nonunique native azimuth")
            uv=np.array([options[0],t]);need(np.all(uv>=env[0]-1e-9) and np.all(uv<=env[1]+1e-9),"recovered UV outside envelope")
            return uv
        for sx,sy in zip(x,y):
            uv=inv(adj.point(sx));c["exact_saved_stations_recovered"]+=1
            maxima["max_saved_station_parameter_error"]=max(maxima["max_saved_station_parameter_error"],float(np.linalg.norm(uv-sy)))
        for j in range(len(x)-1):
            for t in np.linspace(0.,1.,33):
                p=adj.point(x[j]*(1-t)+x[j+1]*t)
                old=np.linalg.norm(surf.point(y[j]*(1-t)+y[j+1]*t)-p)*304.8
                uv=inv(p);new=np.linalg.norm(surf.point(uv)-p)*304.8
                c["source_trim_samples"]+=1
                maxima["max_old_linear_uv_gap_mm"]=max(maxima["max_old_linear_uv_gap_mm"],float(old))
                maxima["max_new_remapped_gap_mm"]=max(maxima["max_new_remapped_gap_mm"],float(new))
        c["verified_distinct_trim_edges"]+=1
    need(c["verified_distinct_trim_edges"]==expected,"incomplete pinned source edge scope")
    return {"source_sha256":head["file_sha"],"counts":dict(c),"maxima":dict(maxima),
            "limitations":["exact rational monotone profile radius and adjacent radius-domain proof (1e-12 ft upper source endpoint allowance), implicit same-radius z discrepancy bound from raw binary64 control data","numerical source UV inversion and sample comparison; no full-face or IFC validation","no global continuation/trim rule or quantity changes"]}
def main():
    p=argparse.ArgumentParser();p.add_argument("input");p.add_argument("--base",required=True);a=p.parse_args()
    sys.path.insert(0,str(Path(a.base)/"bimcollect"));from audit_m18_hermite_raw import Hermite
    rows=[json.loads(l) for l in Path(a.input).read_text().splitlines()]
    print(json.dumps(audit(rows,Hermite),indent=2,sort_keys=True))
if __name__=="__main__":main()
