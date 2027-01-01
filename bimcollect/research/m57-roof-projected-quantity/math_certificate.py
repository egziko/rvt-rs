"""Independent continuous polynomial proof for non-rational open cubic spline.
No RVT/IFC data embedded. All saved binary64 coefficients become exact rationals.
"""
from fractions import Fraction as F
from math import isqrt, isfinite

def exact(x):
    assert type(x) in (float,int) and isfinite(x) and abs(x)<=1e6
    return F(x)

def curve_data(fields):
    assert fields['m_Degree']==3 and fields['m_Closed'] is False and fields['m_Rational'] is False
    cp=fields['m_ctrlPoints']; assert 4<=len(cp)<=16 and all(x['m_w']==1 for x in cp)
    p=[tuple(map(exact,x['m_Point'])) for x in cp]; assert all(len(x)==3 for x in p)
    k=list(map(exact,fields['m_Knots'])); assert len(k)==len(p)+4
    start,end=map(exact,fields['m_endParams']); assert start<end
    assert k[:4]==[start]*4 and k[-4:]==[end]*4 and all(a<b for a,b in zip(k[3:-4],k[4:-3]))
    return p,k

def ev(t,p,k,d):
    assert k[d]<=t<=k[len(p)]
    s=next((i for i in range(d,len(p)) if k[i]<=t<k[i+1]),len(p)-1)
    q=p[s-d:s+1]
    for r in range(1,d+1):
        for j in range(d,r-1,-1):
            i=s-d+j; den=k[i+d-r+1]-k[i]; assert den>0
            a=(t-k[i])/den; assert 0<=a<=1
            q[j]=tuple((1-a)*x+a*y for x,y in zip(q[j-1],q[j]))
    return q[-1]

def midpoint(a,b): return tuple((x+y)/2 for x,y in zip(a,b))
def split_controls(c):
    lower=[c[0]]; upper=[c[-1]]
    while len(c)>1:
        c=[midpoint(a,b) for a,b in zip(c,c[1:])]; lower.append(c[0]); upper.append(c[-1])
    return lower,upper[::-1]

def min_positive(c,axis,depth=0):
    low=min(p[axis] for p in c)
    if low>0:return low
    assert depth<12, 'derivative not proved strictly positive'
    a,b=split_controls(c)
    return min(min_positive(a,axis,depth+1),min_positive(b,axis,depth+1))

def norm_interval(p,q):
    # Exact integer square-root enclosure to 10^-24 ft, directed rounding.
    x=sum((a-b)**2 for a,b in zip(p,q)); scale=10**24
    n=isqrt(x.numerator*scale**2//x.denominator)
    return F(n,scale),F(n+1,scale)

def length_bound(c,delta,depth=0):
    lo=norm_interval(c[0],c[-1])[0]
    hi=sum(norm_interval(a,b)[1] for a,b in zip(c,c[1:]))
    if hi-lo<=delta:return lo,hi,1
    assert depth<20, 'curve length enclosure budget'
    a,b=split_controls(c); l,h,n=length_bound(a,delta/2,depth+1); x,y,m=length_bound(b,delta/2,depth+1)
    return l+x,h+y,n+m

def certify(fields,axis,run):
    p,k=curve_data(fields); assert axis in (0,1)
    u=1-axis; assert all(x[axis]==p[0][axis] for x in p) and p[-1][u]>p[0][u]
    run=exact(run); assert 0<run<=1e5
    d=[tuple(3*(b-a)/(k[i+4]-k[i+1]) for a,b in zip(p[i],p[i+1])) for i in range(len(p)-1)]; t=k[1:-1]
    bs=sorted(set(k)); lo=hi=F(0); leaves=0; margin=None; spans=[]
    for a,b in zip(bs,bs[1:]):
        x,y,z=ev(a,d,t,2),ev((a+b)/2,d,t,2),ev(b,d,t,2)
        middle=tuple(2*m-(l+r)/2 for l,m,r in zip(x,y,z)); mm=min_positive([x,middle,z],u); margin=mm if margin is None else min(margin,mm)
        pa,pb=ev(a,p,k,3),ev(b,p,k,3)
        c=[pa,tuple(v+(b-a)*w/3 for v,w in zip(pa,x)),tuple(v-(b-a)*w/3 for v,w in zip(pb,z)),pb]
        spans.append((a,b,c))
        l,h,n=length_bound(c,F(1,1000000)/(len(bs)-1));lo+=l;hi+=h;leaves+=n
    scale=F(381,1250)**2
    return {'projected_area':(p[-1][u]-p[0][u])*run*scale,'net_area_lower':lo*run*scale,'net_area_upper':hi*run*scale,'derivative_margin':margin,'length_leaf_count':leaves,'spans':spans,'point':p,'knot':k,'derivative':d}

if __name__=='__main__':
    import json,sys
    rows=[json.loads(l) for l in open(sys.argv[1])];roof=[r for r in rows if r['class']=='Roof' and r['channel']==102 and r['status']=='complete_bounded_graph'];assert len(roof)==1
    r=roof[0];root=r['objects'][0];assert root['class']=='Roof' and root['fields']['m_extrusionDepthAuto'] is False
    start,run=root['fields']['m_extrusionDepth'];assert start==0
    sp=[o['fields'] for o in r['objects'] if o['class']=='GNurbSpline'];assert len(sp)==1
    result=certify(sp[0],1,run)
    print(json.dumps({k:float(v) for k,v in result.items() if k not in ('spans','point','knot','derivative')},indent=2))
