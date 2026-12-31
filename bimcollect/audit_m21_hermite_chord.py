#!/usr/bin/env python3
"""Classify representative IDO Hermite and shower cylinder discrepancies with exact raw
source surface + actual reference triangle corner witnesses. No fit, no new
acceptance threshold, no source geometry creation, no continuous bound.
A measured coincidence is admitted only inside the actual native source trim.
"""
import argparse, pathlib, json
import numpy as np
import shapely
from scipy.spatial import cKDTree
import audit_m21_reference_outliers as diagnostic
import recover_m19_uv as uv
MM=304.8
CORNER_MM=.05
TRIM_UV=1e-8
SAG_MM=uv.CHORD_FT*MM

class HermiteWitness:
    def __init__(self,face):
        self.s=uv.Surface(face);diagnostic.need(self.s.c=="HermiteSurf","not Hermite")
        self.poly,self.lo,self.sc,*_=uv.ring_polygon(face,self.s)
        us=np.unique(np.r_[np.linspace(0,1,65),(self.s.h.u-self.lo[0])/self.sc[0]])
        vs=np.unique(np.r_[np.linspace(0,1,65),(self.s.h.v-self.lo[1])/self.sc[1]])
        us=us[(us>=0)&(us<=1)];vs=vs[(vs>=0)&(vs<=1)]
        U,V=np.meshgrid(us,vs,indexing="ij");z=np.c_[U.ravel(),V.ravel()]
        self.seeds=z;self.tree=cKDTree(self.eval(z)[0])
    def eval(self,z):
        """Independently evaluate original bicubic control nets and derivatives."""
        h=self.s.h;u,v=(z*self.sc+self.lo).T
        i=np.clip(np.searchsorted(h.u,u,side="right")-1,0,len(h.u)-2)
        j=np.clip(np.searchsorted(h.v,v,side="right")-1,0,len(h.v)-2)
        p=np.empty((len(z),3));du=p.copy();dv=p.copy()
        for a,b in np.unique(np.c_[i,j],axis=0):
            m=(i==a)&(j==b);dx=h.u[a+1]-h.u[a];dy=h.v[b+1]-h.v[b]
            x=(u[m]-h.u[a])/dx;y=(v[m]-h.v[b])/dy;n=h.net(a,b)
            p[m]=np.einsum("ki,kj,ijm->km",uv.b3(x),uv.b3(y),n)
            du[m]=3*np.einsum("ki,kj,ijm->km",uv.b2(x),uv.b3(y),np.diff(n,axis=0))*self.sc[0]/dx
            dv[m]=3*np.einsum("ki,kj,ijm->km",uv.b3(x),uv.b2(y),np.diff(n,axis=1))*self.sc[1]/dy
        return p,du,dv
    def inv(self,p):
        p=np.asarray(p,float);z=self.seeds[self.tree.query(p)[1]].copy()
        dot=lambda a,b:np.einsum("ij,ij->i",a,b)
        for _ in range(16):
            previous=z.copy();f,du,dv=self.eval(z);d=p-f;before=dot(d,d)
            aa=dot(du,du);ab=dot(du,dv);bb=dot(dv,dv);ad=dot(du,d);bd=dot(dv,d);den=aa*bb-ab*ab
            valid=(den>1e-28)&np.isfinite(den);delta=np.zeros_like(z)
            delta[valid,0]=(ad[valid]*bb[valid]-bd[valid]*ab[valid])/den[valid]
            delta[valid,1]=(bd[valid]*aa[valid]-ad[valid]*ab[valid])/den[valid]
            delta=np.clip(delta,-.25,.25)
            # bounded deterministic backtracking; only accept improving step
            for factor in (1.,.5,.25,.125):
                trial=np.clip(z+delta*factor,0.,1.)
                tf=self.eval(trial)[0];use=dot(tf-p,tf-p)<before
                z[use]=trial[use];before[use]=dot(tf[use]-p[use],tf[use]-p[use])
                delta[use]=0.
            if np.max(np.abs(z-previous),initial=0.)<1e-12:break
        f=self.eval(z)[0]
        return z,np.linalg.norm(f-p,axis=1)*MM,np.asarray(shapely.distance(self.poly,shapely.points(z)))
    def triangle_corner_uv(self,t):
        z,e,g=self.inv(t.reshape(-1,3));z=z.reshape(-1,3,2);e=e.reshape(-1,3);g=g.reshape(-1,3)
        pg=shapely.polygons(z);area=shapely.area(pg)
        uv_out=np.full(len(z),np.inf)
        valid=(area>1e-16)&shapely.is_valid(pg)
        uv_out[valid]=shapely.area(shapely.difference(pg[valid],self.poly))
        good=(e.max(1)<=CORNER_MM)&(g.max(1)<=TRIM_UV)&(uv_out<=1e-10)
        return z,e.max(1),g.max(1),uv_out,good

class CylinderWitness(HermiteWitness):
    """Analytic inverse on exact native cylindrical frame; no fitting."""
    def __init__(self,face):
        self.s=uv.Surface(face);diagnostic.need(self.s.c=="CylSurf","not cylinder")
        f=self.s.f;self.center=np.array(f["m_center"]);self.X=np.array(f["m_xVec"]);self.Y=np.array(f["m_yVec"]);self.Z=np.array(f["m_zVec"])
        axes=np.stack([self.X,self.Y,self.Z]);diagnostic.need(np.max(np.abs(axes@axes.T-np.eye(3)))<1e-10,"invalid source cylindrical frame")
        self.poly,self.lo,self.sc,*_=uv.ring_polygon(face,self.s)
    def inv(self,p):
        p=np.asarray(p,float);q=p-self.center
        u=np.arctan2(q@self.Y,q@self.X)
        u+=2*np.pi*np.rint((self.lo[0]+self.sc[0]/2-u)/(2*np.pi))
        z=(np.c_[u,q@self.Z]-self.lo)/self.sc
        f=self.eval(z)[0]
        return z,np.linalg.norm(f-p,axis=1)*MM,np.asarray(shapely.distance(self.poly,shapely.points(z)))
    def eval(self,z):
        return self.s.eval(z*self.sc+self.lo),None,None

def project_uv(p,t):
    # Normalized UV barycentrics; never accept an unconstrained triangle join.
    a=t[:,1]-t[:,0];b=t[:,2]-t[:,0];d=p-t[:,0]
    den=a[:,0]*b[:,1]-a[:,1]*b[:,0]
    use=np.abs(den)>1e-16;x=np.full(len(t),np.inf);y=x.copy()
    x[use]=(d[use,0]*b[use,1]-d[use,1]*b[use,0])/den[use]
    y[use]=(a[use,0]*d[use,1]-a[use,1]*d[use,0])/den[use]
    return np.c_[1-x-y,x,y],use

def affine_3d(pt,t):
    x=t[:,1]-t[:,0];y=t[:,2]-t[:,0];d=pt-t[:,0];dot=lambda a,b:np.einsum("ij,ij->i",a,b)
    a=dot(x,x);b=dot(x,y);c=dot(y,y);dx=dot(d,x);dy=dot(d,y);den=a*c-b*b
    use=den>1e-24;u=np.full(len(t),np.inf);v=u.copy()
    u[use]=(dx[use]*c[use]-dy[use]*b[use])/den[use];v[use]=(dy[use]*a[use]-dx[use]*b[use])/den[use]
    bar=np.c_[1-u-v,u,v]
    residual=np.full(len(t),np.inf);residual[use]=np.linalg.norm(np.einsum("ij,ijk->ik",bar[use],t[use])-pt[use],axis=-1)*MM
    return bar,use&(bar.min(1)>=-1e-8)&(residual<=1e-5)

def classify(directions,a,g,root,classes=("HermiteSurf",)):
    src,sr,reference,nr,_=diagnostic.rep_context(a,g,root)
    results=[]
    for which in directions:
        A,B=(src,reference) if which=="forward" else (reference,src)
        samples,origin=diagnostic.with_origins(A);w,h=diagnostic.hits(samples,B,a.bvh)
        si=diagnostic.face_at(origin[h["point"]] if which=="forward" else h["triangle"],sr)
        ri=h["triangle"] if which=="forward" else origin[h["point"]]
        for i in np.unique(si):
            c,row,face=sr[i][2:]
            v=si==i;point=samples[h[v]["point"]];dist=h[v]["distance"]
            if row["class"] not in classes:
                results.append({"direction":which,"source_face_class":row["class"],"source_face_tag":row["tag"],
                  "sample_outliers":int(v.sum()),"classifiable_actual_same_face_chord_sample_outliers":0,
                  "unclassified_outliers":int(v.sum()),"max_actual_outlier_mm":float(dist.max()),
                  "max_unclassified_outlier_mm":float(dist.max()),"reason":"face class not in measured witness scope"})
                continue
            M=np.asarray(c["transform"]);local=lambda q:(q-M[:3,3])@M[:3,:3]
            point=local(point)
            k,inv=np.unique(ri[v],return_inverse=True)
            rt=local(reference[k]);witness=HermiteWitness(face) if row["class"]=="HermiteSurf" else CylinderWitness(face)
            zu,corner,trim,area,corner_ok=witness.triangle_corner_uv(rt)
            t,uvtri=rt[inv],zu[inv]
            puv,err,point_trim=witness.inv(point)
            if which=="forward":
                bs,valid=project_uv(puv,uvtri)
                valid&=bs.min(1)>=-TRIM_UV
                sag=np.full(len(point),np.inf)
                sag[valid]=np.linalg.norm(np.einsum("ij,ijk->ik",bs[valid],t[valid])-point[valid],axis=1)*MM
                # Actual source mesh finite sample on analytic trim within
                # prior sampled chord budget. Actual nearest reference triangle
                # corners all on same analytic source face, and corresponding
                # same-UV affine point in that triangle bounds measured distance.
                good=corner_ok[inv]&valid&(err<=SAG_MM+1e-7)&(point_trim<=TRIM_UV)&(dist<=sag+1e-6)
            else:
                bs,valid=affine_3d(point,t)
                uv_affine=np.einsum("ij,ijk->ik",bs[valid],uvtri[valid])
                sag=np.full(len(point),np.inf)
                sag[valid]=np.linalg.norm(witness.eval(uv_affine)[0]-point[valid],axis=1)*MM
                # Distance to a found same-face analytic point agrees with
                # independent mesh distance within the preexisting chord budget.
                good=corner_ok[inv]&valid&(point_trim<=TRIM_UV)&(np.abs(err-dist)<=SAG_MM+1e-7)&(dist<=sag+SAG_MM+1e-7)
            outcome={"direction":which,"source_face_class":row["class"],"source_face_tag":row["tag"],
                "sample_outliers":int(v.sum()),"source_triangle_same_face_corner_proven_outliers":int((corner_ok[inv]).sum()),
                "classifiable_actual_same_face_chord_sample_outliers":int(good.sum()),
                "unclassified_outliers":int((~good).sum()),"unique_reference_triangles":len(k),
                "corner_proven_reference_triangles":int(corner_ok.sum()),
                "max_actual_outlier_mm":float(dist.max()),"max_unclassified_outlier_mm":float(dist[~good].max(initial=0)),
                "max_classified_corner_residual_mm":float(corner[inv][good].max(initial=0)),
                "max_classified_same_uv_chord_mm":float(sag[good].max(initial=0))}
            print(row["tag"],outcome,flush=True);results.append(outcome)
    return {"group":g,"public_root":root,"strict_1mm_gate_pass":False,"reference_chord_classification_only":True,
     "continuous_bound_certified":False,"corner_residual_limit_mm":CORNER_MM,"source_sample_sag_limit_mm":SAG_MM,
     "results":results}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("repo","fixtures","baseline","input","output","bvh"):p.add_argument("--"+key,type=pathlib.Path,required=True)
    p.add_argument("--root",type=int,required=True);p.add_argument("--group",choices=("office-2","office-0","housing-4"),default="office-2")
    a=p.parse_args();diagnostic.oracle.ref.wc.setup(a.repo);diagnostic.oracle.ref.wc.MAX_TRIANGLES=500000
    d=classify(("forward","reverse"),a,a.group,a.root,("HermiteSurf",) if a.group=="office-2" else ("CylSurf",))
    a.output.write_text(json.dumps(d,indent=2,allow_nan=False))
if __name__=="__main__":main()
