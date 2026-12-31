#!/usr/bin/env python3
"""Source-only exact measured native cone near-apex continuation.

The baseline native evaluator declines both half-cone faces because the
recorded v range crosses apex by -3.1035e-14 ft. Keep both native angular
witnesses, preserve the signed recorded chart, partition at v=0, and omit
only exact mathematical apex-coincident facets. No IFC/volume claim.
"""
import argparse,json,pathlib
from decimal import Decimal,localcontext
from fractions import Fraction as F
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import Polygon
import recover_m19_uv as uv
from audit_m20_holdout_recovery import GROUPS,rows,verify_group,need,local_key
from audit_m21_mixed_repairs import HOUSING_OWNER,HOUSING_OWNER_SHA,chain_paths,BARY
from audit_m20_shower_chart import exact_cross,exact_uv_area,trig
from audit_m20_ido_adaptive import cross,sub,V

TARGETS={6176:27,6197:48}

def analytic_cone_dot(s,t,prec):
    with localcontext() as ctx:
        ctx.prec=prec
        eps=Decimal(10)**(-(prec-10));angle=Decimal(float(s.f['m_halfAngle']))
        ca=trig(angle,True,eps);sa=trig(angle,False,eps)
        x,y,z=[[Decimal(float(t)) for t in s.f[k]] for k in ('m_xVec','m_yVec','m_zVec')]
        def evaluate(u,v):
            c=trig(u,True,eps);ss=trig(u,False,eps)
            radial=[c*X+ss*Y for X,Y in zip(x,y)]
            tangent=[-ss*X+c*Y for X,Y in zip(x,y)]
            dr=[ca*Z+sa*R for Z,R in zip(z,radial)]
            return [v*D for D in dr],cross([v*sa*T for T in tangent],dr)
        a,b,c=[evaluate(*[Decimal(float(x)) for x in p])[0] for p in t]
        u,v=[sum(Decimal(float(x)) for x in t[:,i])/3 for i in range(2)]
        n=evaluate(u,v)[1]
        return sum(a*b for a,b in zip(cross(sub(b,a),sub(c,a)),n))

def recover(row,raw):
    owner,carrier,face=[row[k] for k in ('owner','carrier','face')]
    need(owner==HOUSING_OWNER and carrier==4770 and face in TARGETS and row['tag']==TARGETS[face] and row['class']=='ConeSurf' and len(row['loops'])==1 and not row.get('face_regions'),'unmeasured cone source')
    s=uv.Surface(row); need(s.env[0,1]==-3.1035110262529283e-14 and 0<s.env[1,1]<.034,'unmeasured native apex envelope')
    paired=0;analytic=0;peer_gap=0.;edges=row['loops'][0]['edges']
    for e in edges:
        need(all(x['point'] is None for x in e['rust_samples']),'unexpected native baseline cone samples')
        peer=raw[owner,carrier,e['faces'][1-e['side']]]
        mates=[x for l in peer['loops'] for x in l['edges'] if x['edge']==e['edge']]
        need(len(mates)==1,'native unique opposite edge changed');mate=mates[0]
        xyz=s.eval(e['uv'])
        if peer['class']=='ConeSurf':
            p=uv.Surface(peer)
            need(peer['face'] in TARGETS and peer['face']!=face and all(p.f[x]==s.f[x] for x in ('m_center','m_halfAngle','m_xVec','m_yVec','m_zVec')),'native same-generator cone changed')
            # Paired half-cones share exact native generator basis. Native
            # endpoints differ in angular chart by 0 or full revolution.
            a,b=np.asarray(e['uv']),np.asarray(mate['uv'])
            need(np.array_equal(a[:,1],b[:,1]) and (np.max(abs(a[:,0]-b[:,0]))<1e-12 or np.max(abs(abs(a[:,0]-b[:,0])-2*np.pi))<1e-12),'native half-cone chart pair mismatch')
            pts=p.eval(mate['uv']);analytic+=len(pts)
        else:
            need(peer['class']=='SurfRev' and all(x['point'] is not None for x in mate['rust_samples']),'native adjacent revolution sample absent')
            pts=np.array([x['point'] for x in mate['rust_samples']]);paired+=len(pts)
        need(len(xyz)==len(pts),'cone source peer station census mismatch')
        gap=float(np.max(np.linalg.norm(xyz-pts,axis=1))*304.8)
        need(gap<1e-8,'cone paired raw source sample mismatch')
        peer_gap=max(peer_gap,gap)
    need((paired,analytic)==(6,10),'measured source cone edge station count changed')
    A=chain_paths(row['loops'][0],s);J=[(a[-1],b[0]) for a,b in zip(A,A[1:]+A[:1])]
    out=[];apex=[]
    for i,a in enumerate(A):
        p,q=J[(i-1)%len(J)]
        if abs(p[0]-q[0])>3:
            need(p[1]==q[1]==s.env[0,1],'not measured near-apex signed native side')
            # Along constant v, |sin(half_angle)|<=1 and native radial
            # tangent L1 norm <= sum of exact x/y basis L1 norms.
            bound=abs(F(float(p[1])))*(sum(map(abs,V(s.f['m_xVec'])))+sum(map(abs,V(s.f['m_yVec']))))*abs(F(float(p[0]))-F(float(q[0])))
            need(bound*F('304.8')<=F('0.12'),'apex native connector bound exceeds existing cap')
            apex.append(float(bound*F('304.8')));out.extend([p,q])
        else:out.append(p)
        out.extend(a[1:-1])
    need(len(apex)==1,'measured near-apex successor count changed')
    out=np.asarray(out);lo=out.min(axis=0);sc=out.max(axis=0)-lo;saved=(out-lo)/sc;poly=Polygon(saved)
    need(poly.is_valid,'not simple signed source cone trim')
    for n in (1,2,4,8,16,32,64,128):
        axes=[np.linspace(0,1,n+1),np.unique(np.r_[np.linspace(0,1,n+1),-lo[1]/sc[1]])]
        t=uv.triangulate(poly,axes);need(cKDTree(t.reshape(-1,2)).query(saved)[0].max()<=1e-10,'saved native station omitted')
        real=t*sc+lo;xyz=s.eval(real.reshape(-1,2)).reshape(-1,3,3)
        sag=float(np.linalg.norm(s.eval(np.einsum('bi,tij->tbj',BARY,real).reshape(-1,2)).reshape(-1,len(BARY),3)-np.einsum('bi,tij->tbj',BARY,xyz),axis=2).max())
        if sag>uv.CHORD_FT:continue
        _,norm=s.eval(real.mean(axis=1),True);cr=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]);lengths=np.linalg.norm(cr,axis=1)
        for i in np.flatnonzero(lengths<=1e-12):
            ex=exact_cross(xyz[i]);cr[i]=np.array([float(v) for v in ex]);lengths[i]=np.linalg.norm(cr[i]);need(all(x==0 for x in ex) or lengths[i]>0,'nonzero exact cross underflow')
        good=lengths>0;dots=np.einsum('ij,ij->i',cr,norm)
        # All removed faces must have >=2 exact v=0 UV points (same
        # analytic native apex), not a rounded collapse of nonzero facet.
        need(np.all(np.sum(real[~good,:,1]==0,axis=1)>=2),'nonzero analytical cone face rounded to zero')
        tiny=np.flatnonzero(good&(lengths<=1e-12));high_precision=0
        for i in tiny:
            area=exact_uv_area(real[i]);a=analytic_cone_dot(s,real[i],80);b=analytic_cone_dot(s,real[i],110)
            need(area!=0 and a!=0 and b!=0 and (a>0)==(b>0)==(area>0),'independent analytic cone winding unresolved')
            sign=(bool(b>0)==s.orientation)
            need(dots[i]==0. or (dots[i]>0)==sign,'rounded cone triangle winding disagrees with source')
            if dots[i]==0.:dots[i]=1. if sign else -1.
            high_precision+=1
        need(np.all(np.isfinite(dots)) and np.all(np.abs(dots[good])>0),'ambiguous native cone winding')
        xyz[dots<0]=xyz[dots<0][:,[0,2,1]]
        v,idx=np.unique(xyz[good].reshape(-1,3),axis=0,return_inverse=True)
        return {'vertices':v.tolist(),'triangles':idx.reshape(-1,3).tolist(),'sampled_sag_ft':sag,
          'exact_zero_triangles_omitted':int((~good).sum()),'all_omitted_analytic_apex_coincident':True,
          'retained_negative_chart_triangles':int(np.sum(good&(real[:,:,1].min(axis=1)<0))),
          'high_precision_analytic_winding_count':high_precision,'grid_cells':(len(axes[0])-1)*(len(axes[1])-1),
          'peer_Rust_SurfRev_stations':paired,'peer_same_native_cone_chart_stations':analytic,
          'max_source_peer_gap_mm':peer_gap,'apex_successor_exact_rational_speed_bound_mm':apex[0]}
    raise ValueError('unchanged chord grid limits exhausted')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    group='housing-5'
    rr,raw,_=verify_group(rows(a.input/(group+'.jsonl')),rows(a.input/(group+'.scope2.jsonl')),group)
    need({r['owner']:r['owner_body_sha'] for r in rr.values() if r['owner']==HOUSING_OWNER}=={HOUSING_OWNER:HOUSING_OWNER_SHA},'exact Allas owner hash changed')
    before={(*local_key(r),r['face']):r for r in rows(a.input/(group+'.mesh-local.jsonl'))}
    need(before.keys()==raw.keys() and sum(r['kind']=='source_face_refusal' for r in before.values())==63,'frozen source census changed')
    result=[]
    with open(a.output/'housing-5.m21-cone-apex-local.jsonl','w') as f:
        for face in sorted(TARGETS):
            k=(HOUSING_OWNER,4770,face);row=raw[k]
            need(before[k]['reason']=='native source sample evaluation refused','frozen cone refusal scope changed')
            m=recover(row,raw)
            f.write(json.dumps({'kind':'source_face_mesh',**{i:row[i] for i in ('owner','carrier','face','class','tag')},**m})+'\n')
            z={i:v for i,v in m.items() if i not in ('vertices','triangles')};z.update(tag=row['tag'],triangles=len(m['triangles']))
            result.append(z)
    placed=sum(1 for r in rr.values() for f in r['faces'] if r['owner']==HOUSING_OWNER and r['carrier']==4770 and f in TARGETS)
    out={'source_only':True,'native_default_refusal_retained':True,'no_ifc_or_quantity_claim':True,
      'new_distinct_cone_faces':len(result),'new_placed_cone_faces':placed,'new_complete_source_holdout_bodies':0,'results':result}
    (a.output/'M21-CONE-APEX-PUBLIC-RESULTS.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
