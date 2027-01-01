"""Source-only sufficient certificate for a collapsed ruled rectangular surface.

No RVT/IFC IO, no trim/topology/mesh/quantity or production approval. Native
binary64 values are converted to exact rationals. Return only exact samples;
caller must independently prove record authority, trim and reciprocal edges.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from math import comb, isfinite


class Refused(ValueError):
    pass


@dataclass(frozen=True)
class Limits:
    max_knots: int = 128
    max_stations: int = 4096
    max_depth: int = 16
    max_work: int = 250_000
    max_bits: int = 4096
    max_candidates: int = 64


@dataclass(frozen=True)
class Certificate:
    hemisphere: tuple
    direction: tuple
    monotone_sign: int
    min_D: F
    min_abs_W: F  # derivative in local span coordinates, not global t
    active: tuple
    profile_stations: tuple
    profile_points: tuple
    radial_start_stations: tuple
    radial_start_points: tuple
    radial_end_stations: tuple
    radial_end_points: tuple
    max_chord_bound_sq: F
    work: int
    profile_only: bool = False
    review_only: bool = True
    production_eligible: bool = False


class Budget:
    def __init__(self, limits):
        if not isinstance(limits, Limits):
            raise Refused('invalid limits')
        hard = Limits()
        for name in limits.__dataclass_fields__:
            x = getattr(limits, name)
            if type(x) is not int or not 1 <= x <= getattr(hard, name):
                raise Refused('invalid/cap-increasing limits')
        self.limits = limits
        self.work = 0

    def check(self, x):
        self.work += 1
        if self.work > self.limits.max_work:
            raise Refused('work cap')
        if not isinstance(x, F) or max(x.numerator.bit_length(), x.denominator.bit_length()) > self.limits.max_bits:
            raise Refused('rational bit cap')
        return x

    def step(self):
        self.check(F(0))

    def native(self, x):
        # Accept JSON-style int only when exactly representable as binary64.
        if type(x) is int:
            if abs(x) > 2**53:
                raise Refused('not exact native binary64 integer')
            x = float(x)
        if type(x) is not float or not isfinite(x):
            raise Refused('nonfinite/non-native binary64')
        return self.check(F.from_float(x))

    def vec(self, p):
        if not isinstance(p, (list, tuple)) or len(p) != 3:
            raise Refused('invalid 3d vector')
        return tuple(self.native(v) for v in p)

    def add(self, a, b): return self.check(a+b)
    def sub(self, a, b): return self.check(a-b)
    def mul(self, a, b): return self.check(a*b)
    def div(self, a, b):
        if b == 0: raise Refused('zero denominator')
        return self.check(a/b)
    def vadd(self, a, b): return tuple(self.add(x,y) for x,y in zip(a,b))
    def vsub(self, a, b): return tuple(self.sub(x,y) for x,y in zip(a,b))
    def scale(self, a, s): return tuple(self.mul(x,s) for x in a)
    def dot(self, a, b):
        z=F(0)
        for x,y in zip(a,b): z=self.add(z,self.mul(x,y))
        return z
    def lerp(self, a, b, t):
        return self.vadd(a, self.scale(self.vsub(b,a),t))


def split(b, controls, t):
    if not F(0) <= t <= F(1): raise Refused('split outside interval')
    levels=[tuple(controls)]
    while len(levels[-1]) > 1:
        a=levels[-1]
        if isinstance(a[0], tuple):
            levels.append(tuple(b.lerp(x,y,t) for x,y in zip(a,a[1:])))
        else:
            levels.append(tuple(b.add(x,b.mul(b.sub(y,x),t)) for x,y in zip(a,a[1:])))
    return tuple(x[0] for x in levels), tuple(x[-1] for x in reversed(levels))


def clip(b, c, a, z):
    if not F(0) <= a < z <= F(1): raise Refused('invalid clip')
    if z != 1: c,_=split(b,c,z)
    if a != 0: _,c=split(b,c,b.div(a,z))
    return c


def derivative(b, c):
    n=F(len(c)-1)
    return tuple(b.mul(n,b.sub(y,x)) for x,y in zip(c,c[1:]))


def product(b, p, q):
    m,n=len(p)-1,len(q)-1
    out=[]
    for k in range(m+n+1):
        s=F(0)
        for i in range(max(0,k-n),min(m,k)+1):
            j=k-i
            weight=F(comb(m,i)*comb(n,j),comb(m+n,k))
            s=b.add(s,b.mul(weight,b.mul(p[i],q[j])))
        out.append(s)
    return tuple(out)


def positive_bound(b, c, depth=0):
    """Sufficient strict positivity via all Bernstein controls or bounded split."""
    b.step()
    if min(c)>0:return min(c)
    if c[0]<=0 or c[-1]<=0 or max(c)<=0: return None
    if depth>=b.limits.max_depth:return None
    left,right=split(b,c,F(1,2))
    a=positive_bound(b,left,depth+1)
    if a is None:return None
    z=positive_bound(b,right,depth+1)
    return None if z is None else min(a,z)


def ordered_stations(b, xs, lo, hi):
    if not isinstance(xs,(list,tuple)) or len(xs)>b.limits.max_stations:
        raise Refused('station type/count cap')
    xs=tuple(b.native(v) for v in xs)
    if any(v<lo or v>hi for v in xs) or any(x>=y for x,y in zip(xs,xs[1:])):
        raise Refused('station range/order/duplicate')
    return xs


def controls_hermite(b, knots, periodic):
    if periodic is not False:raise Refused('periodic/unknown profile')
    if not isinstance(knots,(list,tuple)) or not 2<=len(knots)<=b.limits.max_knots:
        raise Refused('invalid Hermite knot count')
    k=[]
    for node in knots:
        if not isinstance(node,(list,tuple)) or len(node)!=3:raise Refused('malformed knot')
        k.append((b.native(node[0]),b.vec(node[1]),b.vec(node[2])))
    spans=[]
    for (a,p,v),(z,q,w) in zip(k,k[1:]):
        if z<=a:raise Refused('nonascending/duplicate knots')
        dt=b.div(b.sub(z,a),F(3))
        spans.append((a,z,(p,b.vadd(p,b.scale(v,dt)),b.vsub(q,b.scale(w,dt)),q)))
    return spans


def controls_line(b, endpoints, periodic):
    if periodic is not False:raise Refused('periodic/unknown profile')
    if not isinstance(endpoints,(list,tuple)) or len(endpoints)!=2:
        raise Refused('invalid line endpoint count')
    if any(not isinstance(x,(tuple,list)) or len(x)!=2 for x in endpoints):
        raise Refused('invalid line endpoint')
    (a,p),(z,q)=((b.native(t),b.vec(v)) for t,v in endpoints)
    if z<=a or p==q:raise Refused('degenerate line/domain')
    return [(a,z,(p,b.lerp(p,q,F(1,3)),b.lerp(p,q,F(2,3)),q))]


def restrict(b, spans, active, active_u_interval):
    if not isinstance(active,(list,tuple)) or len(active)!=2:raise Refused('missing active interval')
    declared_lo,declared_hi=map(b.native,active)
    if not spans[0][0]<=declared_lo<declared_hi<=spans[-1][1]:raise Refused('invalid active interval/extrapolation')
    if active_u_interval is None:u0,u1=F(0),F(1)
    else:
        if not isinstance(active_u_interval,(list,tuple)) or len(active_u_interval)!=2:
            raise Refused('invalid normalized clip interval')
        u0,u1=map(b.native,active_u_interval)
        if not F(0)<=u0<u1<=F(1):raise Refused('normalized clip extrapolation')
    dt=b.sub(declared_hi,declared_lo)
    lo,hi=b.add(declared_lo,b.mul(u0,dt)),b.add(declared_lo,b.mul(u1,dt))
    out=[]
    for a,z,c in spans:
        p,q=max(lo,a),min(hi,z)
        if p<q:
            dt=b.sub(z,a)
            out.append((p,q,clip(b,c,b.div(b.sub(p,a),dt),b.div(b.sub(q,a),dt))))
    if not out or out[0][0]!=lo or out[-1][1]!=hi or any(x[1]!=y[0] or x[2][-1]!=y[2][0] for x,y in zip(out,out[1:])):
        raise Refused('gap in active source curve')
    return lo,hi,out,(declared_lo,declared_hi),(u0,u1)


def direction_certificate(b, spans, pole):
    axes=[tuple(F(int(i==j)) for i in range(3)) for j in range(3)]
    rays=[b.vsub(spans[0][2][0],pole),b.vsub(spans[-1][2][-1],pole)]
    e_candidates=axes+[b.scale(x,F(-1)) for x in axes]+rays+[b.vadd(*rays)]
    d_candidates=axes+[b.vsub(rays[1],rays[0])]
    # Deterministic finite sufficient search. Fixed and endpoint-only axes; no reference data.
    qs=[tuple(b.vsub(p,pole) for p in c) for _,_,c in spans]
    attempts=0
    for e in dict.fromkeys(e_candidates):
        if e==(F(0),)*3:continue
        ds=[tuple(b.dot(e,q) for q in c) for c in qs]
        db=[positive_bound(b,d) for d in ds]
        if any(v is None for v in db):continue
        for d in dict.fromkeys(d_candidates):
            attempts+=1
            if attempts>b.limits.max_candidates:raise Refused('axis candidate cap')
            if d==(F(0),)*3:continue
            ws=[]
            for q,D in zip(qs,ds):
                A=tuple(b.dot(d,x) for x in q)
                p=product(b,derivative(b,A),D)
                z=product(b,A,derivative(b,D))
                ws.append(tuple(b.sub(x,y) for x,y in zip(p,z)))
            # Nonzero sign at first exact endpoint selects the only possible sign.
            if ws[0][0]==0:continue
            sign=1 if ws[0][0]>0 else -1
            wb=[positive_bound(b,tuple(b.mul(F(sign),x) for x in w)) for w in ws]
            if all(v is not None for v in wb):return e,d,sign,min(db),min(wb)
    raise Refused('no certified open hemisphere and strictly monotone direction')


def chord_bound_sq(b,c):
    # cubic difference from degree-elevated endpoint chord; convex hull norm bound.
    chord=(c[0],b.lerp(c[0],c[-1],F(1,3)),b.lerp(c[0],c[-1],F(2,3)),c[-1])
    diffs=[b.vsub(x,y) for x,y in zip(c,chord)]
    return max(b.dot(x,x) for x in diffs)


# Exact decimal target, not floating conversion and not 0.0005 ft².
CHORD_LIMIT_SQ=F(1,2000)**2


def mesh_samples(b, spans, required):
    stations=[];points=[];max_bound=F(0)
    def record(t,p):
        if stations and t==stations[-1]:
            if p!=points[-1]:raise Refused('span endpoint discontinuity')
            return
        if stations and t<stations[-1]:raise Refused('unordered samples')
        if len(stations)>=b.limits.max_stations:raise Refused('sample cap')
        stations.append(t);points.append(p)
    def rec(a,z,c,depth):
        nonlocal max_bound
        b.step(); bound=chord_bound_sq(b,c)
        if bound<=CHORD_LIMIT_SQ:
            record(a,c[0]);record(z,c[-1]);max_bound=max(max_bound,bound);return
        if depth>=b.limits.max_depth:raise Refused('chord depth cap')
        mid=b.div(b.add(a,z),F(2));left,right=split(b,c,F(1,2))
        rec(a,mid,left,depth+1);rec(mid,z,right,depth+1)
    for a,z,c in spans:
        ts=[a]+[t for t in required if a<t<z]+[z]
        dt=b.sub(z,a)
        for p,q in zip(ts,ts[1:]):
            rec(p,q,clip(b,c,b.div(b.sub(p,a),dt),b.div(b.sub(q,a),dt)),0)
    if not set(required)<=set(stations):raise Refused('required station lost')
    return tuple(stations),tuple(points),max_bound


def certify(*, pole, kind, active, periodic, knots=None, endpoints=None,
            profile_stations=(), profile_u=(), radial_start=(), radial_end=(),
            radial_v_start=(), radial_v_end=(), point_profile=None,
            active_u_interval=None, profile_only=False, limits=Limits()):
    """Return exact proof and sample points, or raise Refused. No geometry emitted.

    Hermite knots are (native parameter, XYZ, dXYZ/d(native parameter)). GLine
    endpoints are (native parameter, XYZ), with a verified affine source interval.
    Radial station input lists describe explicit normalized generator-edge r values
    (pole=0, profile=1); returned positions preserve them. In no way does their
    mere presence prove native boundary ownership or neighboring trace agreement.

    If the raw saved stations are normalized u/v instead of native t/r, use
    profile_u and radial_v_start/end (explicit point_profile=1 or 2). The
    affine transformation of binary64 bits is then exact rational, never a
    rounded float t or 1-v. Provide only one representation per station list.

    A source-declared normalized u subinterval inside [0,1] is admitted only
    in profile_only=True mode: active remains the full original native
    curve range; active_u_interval clips by exact affine transformation.
    profile_u remains in the ORIGINAL normalized u coordinate system and
    must lie inside the clipped interval. No radial outputs/admission in
    profile_only mode, regardless of whether the interval is full or partial.
    """
    b=Budget(limits);pole=b.vec(pole)
    if type(profile_only) is not bool:raise Refused('invalid proof scope')
    if active_u_interval is not None and not profile_only:raise Refused('clipped domain requires profile-only proof')
    if profile_only and any((radial_start,radial_end,radial_v_start,radial_v_end)):
        raise Refused('radial stations not admitted in profile-only proof')
    for xs in (profile_stations,profile_u,radial_start,radial_end,radial_v_start,radial_v_end):
        if not isinstance(xs,(list,tuple)) or len(xs)>limits.max_stations:
            raise Refused('station type/count cap')
    if kind=='GHermiteSpline' and endpoints is None:spans=controls_hermite(b,knots,periodic)
    elif kind=='GLine' and knots is None:spans=controls_line(b,endpoints,periodic)
    else:raise Refused('unqualified or ambiguous profile')
    lo,hi,spans,(declared_lo,declared_hi),(u0,u1)=restrict(b,spans,active,active_u_interval)
    if profile_stations and profile_u:raise Refused('ambiguous station coordinate system')
    if profile_u:
        us=ordered_stations(b,profile_u,u0,u1);dt=b.sub(declared_hi,declared_lo)
        saved=tuple(b.add(declared_lo,b.mul(u,dt)) for u in us)
    else:saved=ordered_stations(b,profile_stations,lo,hi)
    required=tuple(sorted(set(saved)|{a for a,_,_ in spans}|{z for _,z,_ in spans}))
    if len(required)>b.limits.max_stations:raise Refused('required station cap')
    if (radial_v_start or radial_v_end) and (type(point_profile) is not int or point_profile not in (1,2)):
        raise Refused('missing explicit collapsed profile side for v')
    if point_profile is not None and (type(point_profile) is not int or point_profile not in (1,2)):
        raise Refused('invalid collapsed profile side')
    def radial(rs,vs):
        if rs and vs:raise Refused('ambiguous radial station coordinate system')
        if vs:
            vs=ordered_stations(b,vs,F(0),F(1))
            return vs if point_profile==1 else tuple(b.sub(F(1),v) for v in reversed(vs))
        return ordered_stations(b,rs,F(0),F(1))
    r0=radial(radial_start,radial_v_start);r1=radial(radial_end,radial_v_end)
    if not profile_only:
        r0=tuple(sorted(set(r0)|{F(0),F(1)}));r1=tuple(sorted(set(r1)|{F(0),F(1)}))
    if len(r0)+len(r1)>b.limits.max_stations:raise Refused('radial station cap')
    e,d,sign,minD,minW=direction_certificate(b,spans,pole)
    ts,points,bound=mesh_samples(b,spans,required)
    a=tuple(b.lerp(pole,points[0],r) for r in r0);z=tuple(b.lerp(pole,points[-1],r) for r in r1)
    return Certificate(e,d,sign,minD,minW,(lo,hi),ts,points,r0,a,r1,z,bound,b.work,profile_only)
