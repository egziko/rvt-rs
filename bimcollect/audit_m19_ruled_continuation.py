#!/usr/bin/env python3
"""M19 independent source audit of one pinned RuledSurf profile extrapolation.

The native RuledSurf envelope permits u outside [0,1]. In this exact
measured source only, extending the endpoint cubic of its two Hermite
profiles reproduces the reciprocal stored edge positions, unlike clamping
the curve parameter. This is a sampled source check, not a general curve
extension permission or continuous native-reference/quantity claim.
"""
import argparse
import bisect
import json
import math
from pathlib import Path

PINS={
    "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906":{
        1409529:"a7a235b8d88dcecaf5488db900254bc1d15e40f9261358b3cea81fdb0ea0d3c3",
        1764667:"49cf5804e73998645012ea6522783d50f5f9bd8957a87aac8e1b4ed4c1b031b4",
        2320247:"4f2d001f300b936201464c5e3bbc167ecadc5d997a63f4e26801aa0bf68edd05",
        1448640:"c557072f38ee902f1ecb718978956e5ab32aea475c15feb6c6e4586f36022118",
        3436315:"a0bc814f2838669682aac9fca84b80db33de05405a30c6ec22ed0a7685201e0b",
    },
    "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c":{
        1496147:"00944d650556a233c2e6ddc801475460a29fadd4a89919a07d7ae857984f9692",
        1715573:"10b532074d6db75d1c896a920b75b0dcce33f631165228c0077e277228b298cb",
    },
}
def need(b,s):
    if not b:raise ValueError(s)
def vec3(p):
    need(len(p)==3 and all(math.isfinite(x) for x in p),"nonfinite native triple")
    return p
def profile(p,t,extend):
    f=p["fields"];n=f["m_NodeArray"];r=f["m_endParams"]
    xs=[x["m_iParametr"] for x in n]
    need(p["class"]=="GHermiteSpline" and f["m_Periodic"] is False and len(xs)==6 and all(math.isfinite(x) for x in xs) and all(a<b for a,b in zip(xs,xs[1:])) and r==[xs[0],xs[-1]],"unexpected exact open Hermite profile domain")
    if not extend:t=min(max(t,r[0]),r[1])
    i=max(0,min(len(xs)-2,bisect.bisect_right(xs,t)-1))
    a,b=n[i:i+2];d=xs[i+1]-xs[i];s=(t-xs[i])/d
    h00=2*s**3-3*s*s+1;h10=s**3-2*s*s+s;h01=-2*s**3+3*s*s;h11=s**3-s*s
    return [h00*x+h10*d*y+h01*z+h11*d*w for x,y,z,w in zip(vec3(a["m_iPoint"]),vec3(a["m_iTangent"]),vec3(b["m_iPoint"]),vec3(b["m_iTangent"]))]
def evaluate(f,uv,extend):
    u,v=uv;env=f["surface_fields"]["m_Envelope"]["m_corners"]
    need(f["class"]=="RuledSurf" and f["carrier"]==384 and f["face"]==660 and f["tag"]==64 and f["surface"]==1232,"unexpected exact ruled face")
    need(-0.013<env[0][0]<0 and 1<env[1][0]<1.013 and env[0][0]-1e-9<=u<=env[1][0]+1e-9 and env[0][1]-1e-9<=v<=env[1][1]+1e-9,"outside measured source envelope")
    p1,p2=f["profiles"]
    need([(p["field"],p["index"],p["class"]) for p in (p1,p2)]==[("m_pProfileCurve1",1381,"GHermiteSpline"),("m_pProfileCurve2",1382,"GHermiteSpline")],"unexpected source profile pointer")
    a=[]
    for p in (p1,p2):
        lo,hi=p["fields"]["m_endParams"]
        a.append(profile(p,lo+u*(hi-lo),extend))
    return vec3([(1-v)*x+v*y for x,y in zip(*a)])
def rawpoint(p):
    return vec3(p["point"] if p["point"] is not None else p["clamped_point"])
def check(path,local_corrected=None):
    rows=[json.loads(l) for l in Path(path).read_text().splitlines()]
    hs=[r for r in rows if r["kind"]=="header"];need(len(hs)==1 and hs[0]["file_sha"] in PINS,"source not pinned")
    pin=hs[0]["file_sha"];owners=PINS[pin]
    selected={r["owner"]:r["owner_body_sha"] for r in rows if r["kind"]=="carrier" and r["carrier"]==384}
    need(selected==owners,"selected current owner digest mismatch")
    max_before=max_after=max_eval=0.;samples=out=all_evals=0
    for owner in owners:
        fs={r["tag"]:r for r in rows if r["kind"]=="raw_face" and r["carrier"]==384 and r["owner"]==owner and r["tag"] in (64,66)}
        need(set(fs)=={64,66},"selected exact reciprocal faces missing")
        es={}
        for f in fs.values():
            for lp in f["loops"]:
                for e in lp["edges"]:
                    if e["edge"] in (749,753):
                        need(f["tag"] not in es.setdefault(e["edge"],{}),"duplicate exact edge on face")
                        es[e["edge"]][f["tag"]]=e
        need(set(es)=={749,753},"missing exact paired edge")
        for pair in es.values():
            need(set(pair)=={64,66},"missing reciprocal face side")
            a,b=pair[64],pair[66]
            need(a["side"]==0 and b["side"]==1 and a["faces"]==b["faces"] and len(a["uv"])==len(b["uv"])==6,"unexpected reciprocal edge shape")
            for uv,pa,pb in zip(a["uv"],a["rust_samples"],b["rust_samples"]):
                old=rawpoint(pa);q=rawpoint(pb)
                clamped=evaluate(fs[64],uv,False);continued=evaluate(fs[64],uv,True)
                max_eval=max(max_eval,math.dist(clamped,old)*304.8)
                max_before=max(max_before,math.dist(old,q)*304.8)
                max_after=max(max_after,math.dist(continued,q)*304.8)
                if not 0<=uv[0]<=1:
                    out+=1
                    need(math.dist(continued,q)*304.8<0.03048,"continued sample not reciprocally corroborated")
                samples+=1
        for lp in fs[64]["loops"]:
            for e in lp["edges"]:
                for uv,row in zip(e["uv"],e["rust_samples"]):
                    p=evaluate(fs[64],uv,True)
                    if not 0<=uv[0]<=1:need(e["edge"] in (749,753),"unmeasured extrapolation outside paired scope")
                    max_eval=max(max_eval,math.dist(evaluate(fs[64],uv,False),rawpoint(row))*304.8)
                    all_evals+=1
                    if local_corrected is not None:
                        row["m19_precontinuation_point"]=row["point"]
                        row["point"]=p
                        row["clamped_point"]=p
    need(max_eval<1e-8 and max_after<0.03048,"independent evaluated/source pair mismatch")
    if local_corrected is not None:
        with Path(local_corrected).open("x") as f:
            for r in rows:f.write(json.dumps(r,allow_nan=False,separators=(",",":"))+"\n")
    return {"source_sha":pin,"owner_count":len(owners),"face_index":660,"reciprocal_edges_per_owner":2,
        "paired_samples":samples,"outside_normalized_u_samples":out,"all_ruled_face_samples":all_evals,
        "max_independent_clamped_vs_native_decoder_mm":max_eval,
        "max_original_paired_gap_mm":max_before,"max_continued_paired_gap_mm":max_after,
        "alters_only_source_lab_not_ifc_or_quantity":True}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw",type=Path);p.add_argument("--local-corrected",type=Path);p.add_argument("--aggregate",type=Path)
    a=p.parse_args();r=check(a.raw,a.local_corrected)
    if a.aggregate:
        with a.aggregate.open("x") as f:json.dump(r,f,indent=2,allow_nan=False)
    else:print(json.dumps(r,indent=2,allow_nan=False))
if __name__=="__main__":main()

