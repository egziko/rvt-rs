#!/usr/bin/env python3
"""Continuous source-profile diagnostic for two coarse-reference ruled faces.
Only pinned carrier 417 tags12/58. Exact binary64 controls as rationals.
No reference geometry input and no source mesh modification.
"""
import argparse,collections,json,sys
from pathlib import Path
from fractions import Fraction as F
import numpy as np
from audit_m19_nurbs_raw import Curve,need
from audit_m19_revolution_trim import (power_from_bern,bern_from_power,add,mul,scale)
PINS={
"747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":8,
"b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":4,
}
def control_rows(c):
    need(c.raw_verified and c.f["m_Degree"]==3,"unmeasured exact profile")
    return [[F(v) for v in r["m_Point"]]+[F(r["m_w"])] for r in c.f["m_ctrlPoints"]]
def circle(p):
    # Compute circle directly through exact source knot-boundary controls; no fitting.
    if len(p)==4:
        # exact midpoint of diametric endpoints, single rational semicircle
        c=[(p[0][i]+p[-1][i])/2 for i in (0,1)]
        a=p[0]
    else:
        need(len(p)==13,"unmeasured multiple-span curve")
        a,b,d=(p[i] for i in (3,6,9))
        t1=[2*(b[i]-a[i]) for i in (0,1)];t2=[2*(d[i]-a[i]) for i in (0,1)]
        e1=sum(b[i]**2-a[i]**2 for i in (0,1));e2=sum(d[i]**2-a[i]**2 for i in (0,1))
        det=t1[0]*t2[1]-t1[1]*t2[0];need(det!=0,"collinear source circle knots")
        c=[(e1*t2[1]-e2*t1[1])/det,(t1[0]*e2-t2[0]*e1)/det]
    r2=sum((a[i]-c[i])**2 for i in (0,1));need(r2>0,"invalid circle radius")
    return c,r2
def span_h(p,c):
    return [[r[3]*(r[i]-c[i]) for i in (0,1)]+[r[3]] for r in p]
def circle_residual(p,c,r2):
    h=span_h(p,c);a,b,w=(power_from_bern([r[i] for r in h]) for i in (0,1,2))
    n=bern_from_power(add(add(mul(a,a),mul(b,b)),scale(mul(w,w),-r2)))
    # Exact rational upper bound on squared-radius discrepancy. Convert to
    # radial error using a conservative rational lower bound sqrt(r2)>0.01ft.
    rl=F(1,100);need(r2>rl*rl,"unexpected radius")
    return max(abs(x) for x in n)/(min(r[2] for r in h)**2*rl)
def scaled_profile_discrepancy(p,q,c,s):
    # Bound exact Cartesian rational profile2 - [s*profile1 + c*(1-s)]
    # coordinate-wise, on each shared knot span; denominator Wp*Wq positive.
    hp=span_h(p,c);hq=span_h(q,c)
    wp=power_from_bern([r[2] for r in hp]);wq=power_from_bern([r[2] for r in hq])
    den=min(r[2] for r in hp)*min(r[2] for r in hq)
    errors=[]
    for i in (0,1):
        pp=power_from_bern([r[i] for r in hp]);qq=power_from_bern([r[i] for r in hq])
        n=bern_from_power(add(mul(qq,wp),scale(mul(pp,wq),-s)))
        errors.append(max(abs(x) for x in n)/den)
    return sum(errors)
def audit(rows):
    header=next(r for r in rows if r["kind"]=="header");expected=PINS[header["file_sha"]]
    curves={(r["owner"],r["curve_index"]):Curve(r) for r in rows if r["kind"]=="raw_curve"}
    count=collections.Counter();maxima=collections.defaultdict(float)
    for r in rows:
        if r["kind"]!="raw_face" or r["carrier"]!=417 or r["tag"] not in (12,58):continue
        need(r["class"]=="RuledSurf","unexpected face class")
        a,b=[curves[(r["owner"],r["profile_ids"][f"m_pProfileCurve{k}"])] for k in (1,2)]
        p,q=control_rows(a),control_rows(b);need(len(p)==len(q) and a.f["m_Knots"]==b.f["m_Knots"] and a.f["m_endParams"]==b.f["m_endParams"],"unmatched ruled profile stations")
        n=len(p);ks=a.f["m_Knots"];need((n-1)%3==0 and len(ks)==n+4,"not piecewise cubic Bezier")
        need(ks[:4]==[a.range[0]]*4 and ks[-4:]==[a.range[1]]*4 and all(len(set(ks[i:i+3]))==1 for i in range(4,len(ks)-4,3)),"non-Bezier profile knot spans")
        c,r2=circle(p);c2,r22=circle(q)
        # Source-control-derived scale from exact x difference: use first
        # nonzero source control coordinate spread, not least-squares fitting.
        if r["tag"]==58:s=F(1)
        else:
            i,j=max(((i,j) for i in range(n) for j in range(n)),key=lambda pair:abs(p[pair[0]][0]-p[pair[1]][0]))
            s=(q[i][0]-q[j][0])/(p[i][0]-p[j][0])
        need(s>0,"negative source scale")
        z0,z1=p[0][2],q[0][2]
        zr=max(max(abs(x[2]-z0) for x in p),max(abs(x[2]-z1) for x in q))
        maxima["max_planar_profile_z_bound_mm"]=max(maxima["max_planar_profile_z_bound_mm"],float(zr)*304.8)
        maxima["max_exact_circle_center_difference_l1_mm"]=max(maxima["max_exact_circle_center_difference_l1_mm"],float(sum(abs(c[i]-c2[i]) for i in (0,1)))*304.8)
        for start in range(0,n-1,3):
            pa=tuple(p[start:start+4]);qa=tuple(q[start:start+4])
            rp=circle_residual(pa,c,r2);rq=circle_residual(qa,c2,r22)
            residual=max(rp,rq)*F(304.8)
            kind="core" if n==4 or start not in (0,n-4) else "extension"
            maxima[f"max_{kind}_source_profile_circle_radial_bound_mm"]=max(maxima[f"max_{kind}_source_profile_circle_radial_bound_mm"],float(residual))
            sd=scaled_profile_discrepancy(pa,qa,c,s)
            maxima["max_homothetic_profile_discrepancy_l1_mm"]=max(maxima["max_homothetic_profile_discrepancy_l1_mm"],float(sd)*304.8)
            count[f"verified_{kind}_profile_pairs"]+=1
        maxima[f"max_source_tag{r['tag']}_xy_scale"]=max(maxima[f"max_source_tag{r['tag']}_xy_scale"],float(s))
        count[f"unique_ruled_tag{r['tag']}_faces"]+=1
        count["verified_ruled_faces"]+=1
    need(count["verified_ruled_faces"]==expected,"incomplete pinned ruled source profile scope")
    return {"source_sha256":header["file_sha"],"counts":dict(count),"maxima":dict(maxima),
       "limitations":["exact rational source profile-circle residual and corresponding homothety bounds, not reference facet matching","tangent extension spans on tag12 have measurable noncircular behavior, preserve them","no IFC geometry, closure or quantity changes"]}
def main():
    ap=argparse.ArgumentParser();ap.add_argument("input");a=ap.parse_args();rs=[json.loads(l) for l in Path(a.input).read_text().splitlines()]
    print(json.dumps(audit(rs),indent=2,sort_keys=True))
if __name__=="__main__":main()
