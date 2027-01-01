#!/usr/bin/env python3
"""Independent exact-rational enclosure of the public native top ruled strip.
Run on a locally emitted approved raw graphics graph; no source IDs/coords
are printed or bundled. Not a production eligibility oracle.
"""
import argparse,json,math,struct
from fractions import Fraction as F

def exact(x):
    assert type(x) in (float,int) and math.isfinite(x) and abs(x)<=1e5
    return F(x)
def eqbits(a,b):
    return struct.pack('<d',a)==struct.pack('<d',b)
def midpoint(a,b):
    return tuple((x+y)/2 for x,y in zip(a,b))
def split(c):
    lower=[c[0]];upper=[c[-1]]
    while len(c)>1:
        c=[midpoint(a,b) for a,b in zip(c,c[1:])]
        lower.append(c[0]);upper.append(c[-1])
    return lower,upper[::-1]
def norm(a,b):
    # Direct integer sqrt enclosure at 10^-20 feet, independent of runtime.
    v=sum((x-y)**2 for x,y in zip(a,b));scale=10**20
    n=math.isqrt(v.numerator*scale**2//v.denominator)
    return F(n,scale),F(n+1,scale)
def bound(c,d,delta,depth=0):
    assert min(d)>0
    a=norm(c[0],c[-1])[0]*min(d)
    b=sum(norm(x,y)[1] for x,y in zip(c,c[1:]))*max(d)
    if b-a<=delta:return a,b,1,depth
    assert depth<18,'area budget'
    l,r=split(c);p,q=split([(x,) for x in d])
    x,y,n,j=bound(l,[x[0] for x in p],delta/2,depth+1);a,b,m,k=bound(r,[x[0] for x in q],delta/2,depth+1)
    return x+a,y+b,n+m,max(j,k)
def controls(p,q,m,n,dt):
    return [p,p+dt*m/3,q-dt*n/3,q]
def certify(record):
    assert record['channel']==103 and record['class']=='GElement' and record['status']=='complete_bounded_graph'
    rows=[o['fields'] for o in record['objects'] if o['class']=='GHermiteSpline']
    assert len(rows)==4
    def full(f):
        a=f['m_NodeArray'];return 2<=len(a)<=16 and f['m_Periodic'] is False and f['m_endParams']==[a[0]['m_iParametr'],a[-1]['m_iParametr']]
    rows=[r for r in rows if full(r)];assert len(rows)==2
    a,b=rows;assert a['m_endParams']==b['m_endParams']
    aa,bb=a['m_NodeArray'],b['m_NodeArray'];assert len(aa)==len(bb)
    ns=[]
    for p,q in zip(aa,bb):
        t=p['m_iParametr'];assert eqbits(t,q['m_iParametr'])
        for name in ('m_iPoint','m_iTangent'):
            assert all(eqbits(p[name][i],q[name][i]) for i in (0,2))
        ns.append((exact(t),tuple(map(exact,p['m_iPoint'])),tuple(map(exact,q['m_iPoint'])),tuple(map(exact,p['m_iTangent'])),tuple(map(exact,q['m_iTangent']))))
    lo=hi=F(0);leaves=depth=0
    for (t,p,q,m,n),(u,x,y,j,k) in zip(ns,ns[1:]):
        dt=u-t;assert dt>0
        xx=controls(p[0],x[0],m[0],j[0],dt);zz=controls(p[2],x[2],m[2],j[2],dt)
        cc=list(zip(xx,zz));sep=[v-w for w,v in zip(controls(p[1],x[1],m[1],j[1],dt),controls(q[1],y[1],n[1],k[1],dt))]
        l,h,n,d=bound(cc,sep,F(1,100000)/(len(ns)-1));lo+=l;hi+=h;leaves+=n;depth=max(depth,d);assert leaves<=65536
    scale=F(381,1250)**2
    return {'nominal_native_top_area_lower_m2':float(lo*scale),'nominal_native_top_area_upper_m2':float(hi*scale),'interval_width_m2':float((hi-lo)*scale),'leaf_count':leaves,'maximum_depth':depth,'exact_binary64_rational_inputs':True,'bottom_domain_not_evaluated':True}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('graphics_graph');args=parser.parse_args()
    rows=[json.loads(l) for l in open(args.graphics_graph)];assert len(rows)==1
    print(json.dumps(certify(rows[0]),indent=2))
