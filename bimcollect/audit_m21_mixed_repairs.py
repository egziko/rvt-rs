#!/usr/bin/env python3
"""Selected M21 mixed fixture source-only repairs, preserving saved stations.

No IFC, reference geometry, or quantity promotion. Exact public owner/face
scope and baseline refusal census are checked before each repair.
"""
import argparse, collections, copy, itertools, json, math, pathlib
from fractions import Fraction as F
import numpy as np
from scipy.spatial import cKDTree
import shapely
from shapely.geometry import Polygon
import recover_m19_uv as uv
from audit_m20_holdout_recovery import GROUPS, rows, verify_group, local_key, need
from audit_m20_ido_adaptive import V, add, sub, scale, cross, bern, rational_surface, refine_axes
from audit_m20_shower_chart import exact_cross, exact_uv_area

OFFICE_OWNERS={1611986:"7589f9cb9f5738b72593202abc90e8a8dc48ac1701ed3620619ac8cb1bd09c63",1661132:"f9f7719a99f591df812038b60a468e59e7e778aab8fe3e3431648982726f32d3"}
HOUSING_OWNER=1546467
HOUSING_OWNER_SHA="823ed1c9afe8206c5a18387c0ec7f9c4af74f658e542144d8ebb6909357d5424"
OFFICE_DISJOINT={1366,3515,3547,3581,3582,3583}
OFFICE_ADAPT={3518,3520,3550,3551}
HOUSING_HERMITE={5777,5779,6308,6310,6436,6438,6483,6484,6506,6507,6527,6528,6544,6545,6551,6552,6560,6561,6754,6755,6766,6767,6824,6825,6826,6827}
HOUSING_CYL={6570,6588,6592,6596,6610,6628,6630,6637,6642,6644,6655,6660,6676,6815,6876,6878,6890,6894}
HOUSING_CORNERS={6456,6486,6715,6723,6740,6829}
BARY=np.asarray([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],[.5,.25,.25],[.25,.5,.25],[.25,.25,.5]])

def exact_net(s,i,j):
    h=s.h;U=V(h.u);W=V(h.v);du=U[i+1]-U[i];dv=W[j+1]-W[j]
    net=[[None]*4 for _ in range(4)]
    for a,b in itertools.product((0,1),repeat=2):
        q=h.nodes[(j+b)*len(U)+i+a];p=V(q['m_iPoint']);t=[V(x) for x in q['m_iTangent']];m=V(q['m_iMixedDer']);x,y=3*a,3*b;sx,sy=1-2*a,1-2*b
        t0=scale(t[0],F(sx)*du/3);t1=scale(t[1],F(sy)*dv/3)
        net[x][y]=p;net[x+sx][y]=add(p,t0);net[x][y+sy]=add(p,t1);net[x+sx][y+sy]=add(add(add(p,t0),t1),scale(m,F(sx*sy)*du*dv/9))
    return net

def invert(a):
    n=len(a); A=[list(r)+[F(i==j) for j in range(n)] for i,r in enumerate(a)]
    for i in range(n):
        j=next(j for j in range(i,n) if A[j][i]);A[i],A[j]=A[j],A[i];d=A[i][i];A[i]=[x/d for x in A[i]]
        for j in range(n):
            if j!=i:
                d=A[j][i];A[j]=[x-d*y for x,y in zip(A[j],A[i])]
    return [x[n:] for x in A]
BERN6_INVERSE=invert([bern(6,F(i,6)) for i in range(7)])

def exact_hermite_path(s,p,q):
    """Exact rational per-cell Bernstein L1 length bound for a line in UV.
    A bicubic restricted to a straight segment has polynomial degree <=6.
    Seven rational evaluations determine its exact degree-6 Bernstein net.
    Split at all crossed source knots, even when native coordinates extend
    slightly along the polynomial in the native recorded envelope.
    """
    P,Q=V(p),V(q);D=sub(Q,P);axes=[V(s.h.u),V(s.h.v)];cuts={F(0),F(1)}
    for k in range(2):
        if D[k]:cuts.update((t-P[k])/D[k] for t in axes[k] if 0<(t-P[k])/D[k]<1)
    cuts=sorted(cuts);total=F(0)
    for a,b in zip(cuts,cuts[1:]):
        mid=add(P,scale(D,(a+b)/2))
        ij=[max(0,min(len(k)-2,sum(t<=m for t in k)-1)) for k,m in zip(axes,mid)]
        net=exact_net(s,*ij)
        points=[]
        for l in range(7):
            z=add(P,scale(D,a+(b-a)*F(l,6)));u,v=[(x-k[i])/(k[i+1]-k[i]) for x,k,i in zip(z,axes,ij)]
            bu,bv=bern(3,u),bern(3,v)
            points.append([sum(net[i][j][k]*bu[i]*bv[j] for i,j in itertools.product(range(4),repeat=2)) for k in range(3)])
        ctrl=[[sum(x*y[k] for x,y in zip(row,points)) for k in range(3)] for row in BERN6_INVERSE]
        total+=sum(sum(abs(c) for c in sub(y,x)) for x,y in zip(ctrl,ctrl[1:]))
    return total,np.asarray([list(map(float,add(P,scale(D,t)))) for t in cuts])

def source_check(row,s):
    need(not row.get('face_regions'),'subdivided face')
    for lp in row['loops']:
        for e in lp['edges']:
            xyz=s.eval(e['uv']);pts=[x['point'] for x in e['rust_samples']]
            need(all(x is not None for x in pts) and np.max(np.linalg.norm(xyz-np.asarray(pts),axis=1),initial=0)<1e-8,'native raw evaluator mismatch')

def chain_paths(loop,s):
    UV=[np.asarray(e['uv'],float) for e in loop['edges']]
    ends=np.asarray([[a[0],a[-1]] for a in UV]);P=s.eval(ends.reshape(-1,2)).reshape(-1,2,3);paths=[]
    for first in (0,1):
        state=[(first,[first])]
        for i in range(1,len(UV)):
            state=[(d,ds+[d]) for prev,ds in state for d in (0,1) if np.linalg.norm(P[i-1,1-prev]-P[i,d])<=uv.JOIN_MAX_FT]
            need(len(state)<=64,'ambiguous loop orientation budget')
        paths.extend(ds for prev,ds in state if np.linalg.norm(P[-1,1-prev]-P[0,first])<=uv.JOIN_MAX_FT)
    if len(paths)==2 and len(UV)<=2 and all(a!=b for a,b in zip(*paths)):paths=paths[:1]
    need(len(paths)==1,'no unique topological loop orientation')
    return [a[::-1] if d else a for d,a in zip(paths[0],UV)]

def supplemental_loop(loop,s,kind):
    """Retain both endpoint witnesses at each measured large UV gap.
    Original small corner handling remains the frozen M19 algorithm.
    """
    A=chain_paths(loop,s);edges=loop['edges'];rng=np.maximum(s.env[1]-s.env[0],1e-12)
    J=[];special={};maxgap=maxuv=0.
    for i,(a,b) in enumerate(zip(A,A[1:]+A[:1])):
        p,q=a[-1],b[0];relative=float(np.linalg.norm((p-q)/rng,np.inf));diam=float(np.linalg.norm(s.eval(np.linspace(p,q,17))-s.eval([p])[0],axis=1).max())
        if s.c=='HermiteSurf':diam=max(diam,s.h.path_bound(p,q))
        if relative>uv.REL_JOIN_MAX:
            if kind in ('hermite','hermite_bounded'):
                bound,stations=exact_hermite_path(s,p,q)
                # Exact native path upper bound (even the slightly nonconstant
                # measured trimmed side) is small, not an inferred zero pole.
                cap=F('0.00001') if kind=='hermite' else F('0.12')
                need(bound*F('304.8')<=cap,'native exact Hermite connector exceeds measured path cap')
                need(np.all(stations>=s.env[0]-1e-12) and np.all(stations<=s.env[1]+1e-12),'connector outside recorded native envelope')
                proof={'type':'exact_binary64_bicubic_bernstein_L1', 'bound_mm':float(bound*F('304.8'))}
            elif kind=='cyl':
                # Narrow cylindrical sliver. Exact analytic speed bound for
                # native cylinder curve u(t),v(t); no centreline collapse.
                need(len(A)==2 and s.c=='CylSurf' and abs(p[0]-q[0])<1e-5 and s.env[1][1]-s.env[0][1]<2e-5,'not measured narrow two-edge cylinder')
                r=abs(float(s.f['m_radius']));x,y,z=[np.asarray(s.f[k]) for k in ('m_xVec','m_yVec','m_zVec')]
                bound=F(r)*(sum(map(abs,V(x)))+sum(map(abs,V(y))))*abs(F(float(p[0]))-F(float(q[0])))+sum(map(abs,V(z)))*abs(F(float(p[1]))-F(float(q[1])))
                need(bound*F('304.8')<=F('0.12'),'cylinder analytic path exceeds existing join bound')
                stations=np.asarray([p,q]);proof={'type':'native_cylinder_exact_rational_L1_speed_bound','bound_mm':float(bound*F('304.8'))}
            elif kind=='revolution':
                # Native meridional GArc with sine/cosine basis; bound both
                # derivatives of the profile revolution along the UV segment.
                c=s.profiles[0];need(c.c=='GArc','not exact native arc revolution')
                x,y,z=[sum(map(abs,V(s.f[k]))) for k in ('m_xVec','m_yVec','m_zVec')]
                o=V(c.f['m_center']);a=V(c.f['m_xVec']);b=V(c.f['m_yVec']);rad=abs(F(float(c.f['m_radius'])))
                R=[abs(t)+rad*(abs(v)+abs(w)) for t,v,w in zip(o,a,b)]
                D=[rad*(abs(v)+abs(w)) for v,w in zip(a,b)]
                bound=(R[0]+R[1])*(x+y)*abs(F(float(p[0]))-F(float(q[0])))+((D[0]+D[1])*(x+y)+D[2]*z)*abs(F(float(p[1]))-F(float(q[1])))
                # This conservative global profile arc bound may be loose;
                # no change to the admission limit if it fails.
                need(bound*F('304.8')<=F('0.12'),'native arc revolution L1 bound exceeds existing join cap')
                stations=np.asarray([p,q]);proof={'type':'native_arc_revolution_exact_rational_L1_speed_bound','bound_mm':float(bound*F('304.8'))}
            else:raise ValueError('unsupported large UV connector')
            need(diam<=uv.JOIN_MAX_FT,'source sampled connector exceeds existing bound')
            special[i]=(stations,proof)
        else:need(diam<=uv.JOIN_MAX_FT,'native ordinary connector exceeds existing join bound')
        J.append((p,q));maxgap=max(maxgap,diam);maxuv=max(maxuv,relative)
    need(len(special)==1,'measured large native connector count changed')
    significant=[i for i,(a,b) in enumerate(J) if i not in special and np.linalg.norm((a-b)/rng,np.inf)>1e-11]
    need(len(significant)<=12,'corner choice budget')
    for bits in itertools.product((0,1),repeat=len(significant)):
        choose=dict(zip(significant,bits));out=[]
        for i,a in enumerate(A):
            prev=(i-1)%len(J)
            out.extend(special[prev][0] if prev in special else [J[prev][choose.get(prev,0)]])
            out.extend(a[1:-1])
        keep=[out[0]]
        for p in out[1:]:
            if not np.array_equal(p,keep[-1]):keep.append(p)
        if np.array_equal(keep[-1],keep[0]):keep.pop()
        arr=np.asarray(keep)
        if len(keep)>=3 and Polygon((arr-arr.min(axis=0))/np.maximum(np.ptp(arr,axis=0),1e-12)).is_valid:
            return arr,maxgap,maxuv,[x[1] for x in special.values()]
    raise ValueError('no simple native trim preserving measured connector stations')

def ring_data(row,s,kind):
    if kind=='disjoint':
        rings=[uv.orient_ring(lp,s) for lp in row['loops']]
        need(len(rings)==2,'measured disjoint ring count changed')
        a,b=[Polygon(x[0]) for x in rings]
        need(a.is_valid and b.is_valid and a.disjoint(b) and a.area>0 and b.area>0 and a.exterior.is_ccw==b.exterior.is_ccw==s.orientation,'not disjoint same signed native outer loops')
        return [([r[0]],r[1],r[2],[]) for r in rings]
    if kind in ('hermite','cyl','hermite_bounded','revolution'):
        need(len(row['loops'])==1,'measured connector ring count changed')
        r=supplemental_loop(row['loops'][0],s,kind)
        return [([r[0]],r[1],r[2],r[3])]
    if kind in ('corners','canonical_budget'):
        rings=[];maxgap=maxuv=0.
        for lp in row['loops']:
            A=chain_paths(lp,s);rng=np.maximum(s.env[1]-s.env[0],1e-12)
            full=[]
            for i,(a,b) in enumerate(zip(A,A[1:]+A[:1])):
                p,q=a[-1],b[0];relative=float(np.linalg.norm((p-q)/rng,np.inf));diam=float(np.linalg.norm(s.eval(np.linspace(p,q,17))-s.eval([p])[0],axis=1).max())
                if s.c=='HermiteSurf':diam=max(diam,s.h.path_bound(p,q))
                need(relative<=uv.REL_JOIN_MAX and diam<=uv.JOIN_MAX_FT,'native connector exceeds existing bound')
                maxgap=max(maxgap,diam);maxuv=max(maxuv,relative)
                full.extend(a if kind=='corners' else np.vstack([A[(i-1)%len(A)][-1],a[1:-1]]))
            kept=[full[0]]
            for p in full[1:]:
                if not np.array_equal(p,kept[-1]):kept.append(p)
            if np.array_equal(kept[-1],kept[0]):kept.pop()
            rings.append(np.array(kept))
        norm=[(x-np.min(np.concatenate(rings),axis=0))/np.maximum(np.ptp(np.concatenate(rings),axis=0),1e-12) for x in rings]
        polys=[Polygon(x) for x in norm]
        shell=[i for i,p in enumerate(polys) if p.is_valid and all(i==j or p.contains(q) for j,q in enumerate(polys))]
        need(len(shell)==1,'all-endpoint native rings are not uniquely simple and containing')
        i=shell[0]
        return [([rings[i]]+[x for j,x in enumerate(rings) if j!=i],maxgap,maxuv,[{'type':'all_native_endpoints_retained_no_corner_search' if kind=='corners' else 'frozen_M19_first_stored_corner_choice_no_combinatorial_search','all_native_interior_stations_retained':True,'both_corner_endpoints_retained':kind=='corners'}])]
    return None

def mesh(row,kind,source_surface=None,external_proof=None):
    s=uv.Surface(row) if source_surface is None else source_surface
    if source_surface is None:source_check(row,s)
    else:need(external_proof is not None,'independent source witness absent')
    parts=ring_data(row,s,kind)
    polys=[]
    if parts is None:
        poly,lo,sc,saved,gap,ugap=uv.ring_polygon(row,s);polys=[(poly,lo,sc,saved,gap,ugap,[])]
    else:
        for rings,gap,ugap,proof in parts:
            all_uv=np.concatenate(rings);lo=all_uv.min(axis=0);sc=all_uv.max(axis=0)-lo
            need(np.all(sc>0),'degenerate trim')
            norm=[(a-lo)/sc for a in rings];poly=Polygon(norm[0],norm[1:])
            need(poly.is_valid and poly.area>1e-14,'invalid native polygon')
            polys.append((poly,lo,sc,np.concatenate(norm),gap,ugap,proof))
    placed=[];maxsag=maxgap=0.;zeros=0;exact_count=0;steps=[];proofs=[] if external_proof is None else [external_proof]
    for poly,lo,sc,saved,gap,ugap,proof in polys:
        n=128 if kind in ('adaptive','periodic') else 8 if kind=='disjoint' and s.c=='CylSurf' else 1
        def init(n):
            axis=[np.unique(np.r_[np.linspace(0,1,n+1),(k[(k>lo[i])&(k<lo[i]+sc[i])]-lo[i])/sc[i]]) for i,k in enumerate(s.knots)]
            if kind=='station':
                need(row['face']==4884 and len(saved)==32,'measured omitted station scope changed')
                initial=uv.triangulate(poly,axis);d=cKDTree(initial.reshape(-1,2)).query(saved)[0]
                need(np.array_equal(np.flatnonzero(d>1e-10),[15]),'measured omitted station set changed')
                axis[0]=np.unique(np.r_[axis[0],saved[15,0]])
            return axis
        axes=init(n)
        for trial in range(10):
            t=uv.triangulate(poly,axes);need(cKDTree(t.reshape(-1,2)).query(saved)[0].max(initial=0)<=1e-10,'saved UV station omitted')
            real=t*sc+lo;xyz=s.eval(real.reshape(-1,2)).reshape(-1,3,3);q=np.einsum('bi,tij->tbj',BARY,real)
            d0=np.linalg.norm(s.eval(q.reshape(-1,2)).reshape(-1,len(BARY),3)-np.einsum('bi,tij->tbj',BARY,xyz),axis=2).max(axis=1)
            bad=d0>uv.CHORD_FT;steps.append({'grid_cells':int(np.prod([len(a)-1 for a in axes])),'triangles':len(t),'max_sampled_sag_mm':float(d0.max()*304.8),'failed_triangles':int(bad.sum())})
            if bad.any():
                if kind not in ('adaptive','periodic') and n<128:n*=2;axes=init(n)
                else:axes=refine_axes(axes,t,bad)
                continue
            _,norm=s.eval(real.mean(axis=1),True);cr=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]);lengths=np.linalg.norm(cr,axis=1)
            for i in np.flatnonzero(lengths<=1e-12):
                ex=exact_cross(xyz[i]);cr[i]=np.asarray([float(t) for t in ex]);lengths[i]=np.linalg.norm(cr[i]);need(all(x==0 for x in ex) or lengths[i]>0,'exact nonzero cross underflow')
            good=lengths>0.;need(np.any(good),'all facets exact degenerate');dots=np.einsum('ij,ij->i',cr,norm)
            for i in np.flatnonzero(good&(dots==0.)):
                need(s.c=='HermiteSurf','ambiguous analytic winding')
                a,b,c=[rational_surface(s,p)[0] for p in real[i]];nn=rational_surface(s,real[i].mean(0))[1];dot=sum(x*y for x,y in zip(cross(sub(b,a),sub(c,a)),nn));area=exact_uv_area(real[i])
                need(lengths[i]<1e-16 and 0<abs(area)<F(1,10**14) and dot!=0 and (dot>0)==((area>0)==s.orientation),'exact rational orientation unqualified')
                dots[i]=1. if dot>0 else -1.;exact_count+=1
            need(np.all(np.isfinite(dots)) and np.all(np.abs(dots[good])>0),'ambiguous native orientation')
            xyz[dots<0]=xyz[dots<0][:,[0,2,1]];placed.append(xyz[good]);maxsag=max(maxsag,float(d0.max()));maxgap=max(maxgap,gap);zeros+=int((~good).sum());proofs.extend(proof);break
        else:raise ValueError('unchanged adaptive grid budget exhausted')
    v,idx=np.unique(np.concatenate(placed).reshape(-1,3),axis=0,return_inverse=True)
    need(len(idx)//3<=uv.MAX_TRIANGLES,'combined per-face triangle budget')
    return {'vertices':v.tolist(),'triangles':idx.reshape(-1,3).tolist(),'sampled_sag_ft':maxsag,'join_gap_ft':maxgap,'exact_zero_triangles_omitted':zeros,'exact_rational_winding_count':exact_count,'steps':steps,'proofs':proofs}


def periodic_face(row,raw):
    need(row['owner']==HOUSING_OWNER and row['carrier']==4807 and row['face']==9337 and row['tag']==0 and row['class']=='HermiteSurf','unmeasured periodic face')
    r=copy.deepcopy(row);f=r['surface_fields'];u=f['m_uParams'];v=f['m_vParams'];nodes=f['m_NodeArray'];n=len(u)
    # Explicit flag and omitted duplicate endpoint node row. All native
    # knots/nodes retained; periodic v continuation creates exact translated
    # copies of the existing knot chart. No invented shape control points.
    need(f['m_periodic']==[False,True] and n==11 and len(v)==48 and len(nodes)==n*(len(v)-1) and v[0]==0. and v[-1]==1.,'native periodic station/node format changed')
    need(f['m_Envelope']['m_corners'][0][1]>=0 and 1<f['m_Envelope']['m_corners'][1][1]<2,'native periodic chart exceeds measured two periods')
    f['m_vParams']=v[:-1]+[x+1 for x in v];f['m_NodeArray']=nodes+nodes+nodes[:n];f['m_periodic']=[False,False]
    need(f['m_NodeArray'][:n]==f['m_NodeArray'][47*n:48*n]==f['m_NodeArray'][-n:],'native periodic seam row mismatch')
    s=uv.Surface(r);maxgap=0.;count=0;edges=0
    for lp in row['loops']:
        for e in lp['edges']:
            need(all(x['point'] is None for x in e['rust_samples']),'unexpected native periodic evaluator sample')
            peer=raw[(row['owner'],row['carrier'],e['faces'][1-e['side']])]
            mates=[a for l in peer['loops'] for a in l['edges'] if a['edge']==e['edge']]
            need(len(mates)==1,'periodic independent paired edge occurrence changed')
            mate=mates[0];pts=[x['point'] for x in mate['rust_samples']]
            need(len(pts)==len(e['uv']) and all(x is not None for x in pts),'periodic adjacent source sample absent')
            P=s.eval(e['uv']);dist=np.linalg.norm(P-np.asarray(pts),axis=1)
            need(dist.max()<=uv.JOIN_MAX_FT,'periodic source paired station exceeds original physical join cap')
            maxgap=max(maxgap,float(dist.max()*304.8));count+=len(pts);edges+=1
    need((edges,count)==(14,85),'periodic native edge station census changed')
    # Same row and both tangent directions at v=0,1 gives C1 seam by
    # construction of the native bicubic. Check independent finite sample
    # equivalent values in the two domains, including all u knots.
    points=np.array([(a,b) for a in u for b in np.linspace(0,.33,17)])
    seam=float(np.max(np.linalg.norm(s.eval(points)-s.eval(points+[0,1]),axis=1))*304.8)
    need(seam<1e-8,'native periodic chart evaluation mismatch')
    return mesh(r,'periodic',s,{'type':'native_periodic_v_flag_missing_duplicate_row','paired_source_edges':edges,'paired_source_stations':count,'maximum_peer_station_gap_mm':maxgap,'maximum_period_equivalent_sample_gap_mm':seam})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--group',choices=('office-1','housing-5'),action='append');a=p.parse_args()
    for g in a.group or ('office-1','housing-5'):
        rr,raw,proof=verify_group(rows(a.input/(g+'.jsonl')),rows(a.input/(g+'.scope2.jsonl')),g)
        owner={r['owner']:r['owner_body_sha'] for r in rr.values() if r['owner'] in OFFICE_OWNERS or r['owner']==HOUSING_OWNER}
        print(g,'owners',owner,flush=True)
        if g=='office-1':need(owner==OFFICE_OWNERS,'exact Sense owner hashes changed')
        else:need(owner=={HOUSING_OWNER:HOUSING_OWNER_SHA},'exact Allas owner hash changed')
        before={(*local_key(r),r['face']):r for r in rows(a.input/(g+'.mesh-local.jsonl'))};need(before.keys()==raw.keys(),'source census changed')
        expected=28 if g=='office-1' else 63
        need(sum(x['kind']=='source_face_refusal' for x in before.values())==expected,'frozen refusal census changed')
        repairs={};out=[]
        for k,b in before.items():
            if b['kind']!='source_face_refusal':continue
            f=k[-1];r=raw[k];kind='disjoint' if g=='office-1' and f in OFFICE_DISJOINT else 'adaptive' if g=='office-1' and f in OFFICE_ADAPT else 'hermite' if g=='housing-5' and f in HOUSING_HERMITE else 'cyl' if g=='housing-5' and f in HOUSING_CYL else 'hermite_bounded' if g=='housing-5' and f in {6671,6899} else 'revolution' if g=='housing-5' and f in {6669,6672,6895} else 'canonical_budget' if g=='housing-5' and f in HOUSING_CORNERS-{6486,6829} else 'corners' if g=='housing-5' and f in {6486,6829,5809,6370,6759,6873} else 'periodic' if g=='housing-5' and f==9337 else 'station' if g=='housing-5' and f==4884 else None
            if kind is None:continue
            expected_reason={'disjoint':'native loop containment ambiguous','adaptive':'sampled chord tolerance not met within grid budget','hermite':'unqualified trim jump or gap','hermite_bounded':'unqualified trim jump or gap','cyl':'unqualified trim jump or gap','revolution':'unqualified revolution pole','canonical_budget':'corner choice budget','periodic':'node count','station':'saved UV station omitted'}.get(kind)
            if expected_reason is None:need(b['reason'] in ('corner choice budget','no simple native trim using stored endpoint choices'),'unexpected corner refusal')
            else:need(b['reason']==expected_reason,'unexpected native baseline refusal')
            z={'face':f,'carrier':k[1],'owner':k[0],'tag':r['tag'],'class':r['class'],'repair':kind}
            try:
                m=periodic_face(r,raw) if kind=='periodic' else mesh(r,kind);repairs[k]={'kind':'source_face_mesh',**{i:r[i] for i in ('owner','carrier','face','class','tag')},**m}
                z.update({'passed':True,'triangles':len(m['triangles']),'maximum_sampled_sag_mm':m['sampled_sag_ft']*304.8,'proofs':m['proofs'],'steps':m['steps'],'exact_rational_winding_count':m['exact_rational_winding_count']})
            except (ValueError,ArithmeticError,shapely.errors.GEOSException) as e:z.update({'passed':False,'reason':str(e)})
            print(z,flush=True);out.append(z)
        with open(a.output/(g+'.m21-repairs.jsonl'),'w') as f:
            for k,r in sorted(repairs.items()):f.write(json.dumps(r)+'\n')
        # Distinct source faces and repeated exact placements: measured M20
        # point-side repairs remain a separate prior contribution.
        m=before|repairs;previous=6 if g=='office-1' else 0
        placed_repairs=sum(1 for r in rr.values() for f in r['faces'] if (*local_key(r),f) in repairs)
        per_root=[sum(m[(*local_key(r),f)]['kind']!='source_face_mesh' and not (g=='office-1' and f in {1560,1562,1566} and r['owner'] in OFFICE_OWNERS) for r in rr.values() if r['root']==root for f in r['faces']) for root in GROUPS[g][2]]
        aggregate={'group':g,'source_only':True,'new_local_repairs':len(repairs),'new_placed_repairs':placed_repairs,'remaining_local_failures':sum(x['kind']!='source_face_mesh' for x in m.values())-previous,'remaining_placed_failures':sum(per_root),'complete_source_roots':sum(x==0 for x in per_root),'results':out}
        (a.output/(g+'.m21-repairs-aggregate.json')).write_text(json.dumps(aggregate,indent=2,allow_nan=False))
if __name__=='__main__':main()
