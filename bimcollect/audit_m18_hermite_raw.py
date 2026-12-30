#!/usr/bin/env python3
"""Read-only independent M18 public Hermite source audit.

The exact-pointer probe independently rereads native schema fields and outputs
local source data. We evaluate the bicubic using a tensor-product Bezier net,
rather than the converter's Hermite basis, and test both sides of reciprocal
native edge samples. For UV gaps, restrict the curve to actual grid cells
and bound arc length by its (numerically reconstructed) degree-six Bezier
control polygon. No geometry export, welding, or solid/quantity claim.
"""
import argparse, collections, json, math, pathlib
import numpy as np
from numpy.polynomial import Polynomial
FT_MM = 304.8

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def numeric(x, shape=None):
    a=np.asarray(x)
    need(a.dtype.kind in "fiu" and np.isfinite(a).all() and
         (shape is None or a.shape==shape), "invalid native numeric data")
    return a.astype(float)

def bern(n, t):
    return np.array([math.comb(n, i)*t**i*(1-t)**(n-i) for i in range(n+1)])

def tensor(net,t,s):
    return np.einsum("i,j,ijw->w",bern(net.shape[0]-1,t),bern(net.shape[1]-1,s),net)

class Hermite:
    def __init__(self,f):
        self.u=numeric(f["m_uParams"]); self.v=numeric(f["m_vParams"])
        need(self.u.ndim==self.v.ndim==1 and 2<=len(self.u)<=256 and 2<=len(self.v)<=256 and
             (np.diff(self.u)>0).all() and (np.diff(self.v)>0).all(), "invalid Hermite grid")
        self.env=numeric(f["m_Envelope"]["m_corners"],(2,2))
        self.nodes=f["m_NodeArray"]; need(len(self.nodes)==len(self.u)*len(self.v), "node count")
        need(f["m_periodic"]==[False,False] and type(f["m_orientFlag"]) is bool, "unsupported periodic/orientation")
        self.constructed=f["m_constructedOK"];self.orient=f["m_orientFlag"]
        self.cache={}
    def cell(self,p):
        return (int(np.clip(np.searchsorted(self.u,p[0],side="right")-1,0,len(self.u)-2)),
                int(np.clip(np.searchsorted(self.v,p[1],side="right")-1,0,len(self.v)-2)))
    def net(self,i,j):
        if (i,j) in self.cache: return self.cache[i,j]
        du=self.u[i+1]-self.u[i];dv=self.v[j+1]-self.v[j]
        net=np.empty((4,4,3))
        for a in (0,1):
            for b in (0,1):
                node=self.nodes[(j+b)*len(self.u)+i+a]
                pos=numeric(node["m_iPoint"],(3,))
                d=numeric(node["m_iTangent"],(2,3))
                mixed=numeric(node["m_iMixedDer"],(3,))
                # Each corner contributes its 2x2 adjacent control points.
                x,y=3*a,3*b; sx,sy=1-2*a,1-2*b
                net[x,y]=pos
                net[x+sx,y]=pos+sx*(du/3)*d[0]
                net[x,y+sy]=pos+sy*(dv/3)*d[1]
                net[x+sx,y+sy]=pos+sx*(du/3)*d[0]+sy*(dv/3)*d[1]+sx*sy*(du*dv/9)*mixed
        self.cache[i,j]=net
        return net
    def evaluate(self,p):
        i,j=self.cell(p)
        t=(p[0]-self.u[i])/(self.u[i+1]-self.u[i]);s=(p[1]-self.v[j])/(self.v[j+1]-self.v[j])
        net=self.net(i,j)
        pos=tensor(net,t,s)
        # Center the control net to avoid spurious derivatives at large translations.
        du=3*tensor(np.diff(net,axis=0),t,s)/(self.u[i+1]-self.u[i])
        dv=3*tensor(np.diff(net,axis=1),t,s)/(self.v[j+1]-self.v[j])
        norm=np.cross(du,dv); nn=float(np.linalg.norm(norm))
        return pos, norm*(1 if self.orient else -1)/nn if nn>1e-12 else None
    def rectangle_grid_estimate(self,grid):
        """Numerical Hessian-control-net estimate on the decoder's nominal cells.

        For each bicubic cell (including continuation outside the node grid),
        restrict its control net to the covered rectangle and bound the norms
        of its derivative control vectors. Not a mesh certificate: actual
        triangles, clipping and all cross-knot spans still need verification.
        """
        bounds=numeric(grid["bounds"],(2,2))
        values=[numeric(grid["u"]),numeric(grid["v"])]
        spans=[np.column_stack((v[:-1],v[1:])) for v in values]
        need(all((w[:,1]>w[:,0]).all() for w in spans),"nonincreasing decoder grid")
        n_cross=sum(int(any(float(a)+1e-12<k<float(b)-1e-12 for k in knots[1:-1]))
                    for xy,knots in zip(spans,(self.u,self.v)) for a,b in xy)
        def sections(knots,lo,hi):
            for i in range(len(knots)-1):
                a=max(lo,knots[i] if i else lo)
                b=min(hi,knots[i+1] if i<len(knots)-2 else hi)
                if b>a:yield i,a,b
        sample=np.array([0.,1/3,2/3,1.])
        inv=np.linalg.inv(np.stack([bern(3,t) for t in sample]))
        max_sag=0.
        for i,ua,ub in sections(self.u,*bounds[:,0]):
            for j,va,vb in sections(self.v,*bounds[:,1]):
                hw,hv=ub-ua,vb-va
                du,dv=self.u[i+1]-self.u[i],self.v[j+1]-self.v[j]
                net=self.net(i,j);relative=net-net[0,0]
                ts=(ua+hw*sample-self.u[i])/du
                vs=(va+hv*sample-self.v[j])/dv
                sampled=np.array([[tensor(relative,t,v) for v in vs] for t in ts])
                restricted=np.einsum("ia,jb,abw->ijw",inv,inv,sampled)
                uu=6*np.diff(restricted,n=2,axis=0)/hw**2
                vv=6*np.diff(restricted,n=2,axis=1)/hv**2
                uv=9*np.diff(np.diff(restricted,axis=0),axis=1)/(hw*hv)
                maxvec=lambda a:float(np.linalg.norm(a,axis=-1).max())
                mx,my,mxy=map(maxvec,(uu,vv,uv))
                delta=[]
                for axis,a,b in ((0,ua,ub),(1,va,vb)):
                    block=spans[axis]
                    d=max(0.,float((np.minimum(block[:,1],b)-np.maximum(block[:,0],a)).max()))
                    delta.append(d)
                h,k=delta
                max_sag=max(max_sag,(h*h*mx+2*h*k*mxy+k*k*my)/8)
        return {"numerical_nominal_grid_hessian_estimate_ft":max_sag,"grid_spans_crossing_internal_knots":n_cross}
    def path_bound(self,a,b):
        """Numerical convex-hull length upper estimate for each restricted bicubic.

        A UV line becomes a degree <=6 polynomial within a grid cell. Build
        its power coefficients from Bernstein products of linear functions,
        then convert to degree-six Bezier control points. The polyline length
        bounds true arc length in exact arithmetic; no interval rounding here.
        """
        a,b=numeric(a,(2,)),numeric(b,(2,))
        delta=b-a
        cuts=[0.,1.]
        for k, knots in enumerate((self.u,self.v)):
            if delta[k]!=0:
                cuts.extend(float((x-a[k])/delta[k]) for x in knots
                            if 0<(x-a[k])/delta[k]<1)
        cuts=sorted(set(cuts))
        need(len(cuts)<=513,"too many curve restriction cells")
        total=0.
        for x,y in zip(cuts,cuts[1:]):
            p=a+x*delta;q=a+y*delta
            i,j=self.cell((p+q)/2)
            t=Polynomial([(p[0]-self.u[i])/(self.u[i+1]-self.u[i]),(q[0]-p[0])/(self.u[i+1]-self.u[i])])
            s=Polynomial([(p[1]-self.v[j])/(self.v[j+1]-self.v[j]),(q[1]-p[1])/(self.v[j+1]-self.v[j])])
            bs=lambda t:[math.comb(3,k)*t**k*(1-t)**(3-k) for k in range(4)]
            bu,bv=bs(t),bs(s)
            net=self.net(i,j); origin=net[0,0].copy()
            coeff=np.zeros((7,3))
            for m in range(4):
                for n in range(4):
                    c=(bu[m]*bv[n]).coef
                    coeff[:len(c)]+=c[:,None]*(net[m,n]-origin)
            bez=np.array([sum((math.comb(k,l)/math.comb(6,l))*coeff[l] for l in range(k+1)) for k in range(7)])
            length=float(np.linalg.norm(np.diff(bez,axis=0),axis=1).sum())
            need(math.isfinite(length),"nonfinite path bound")
            total+=length
        return total

def evaluate(row,uv,surfaces):
    f=row["surface_fields"];c=row["class"]; uv=numeric(uv,(2,))
    if c=="HermiteSurf":return surfaces[row["face"]].evaluate(uv)[0]
    if c=="Plane":return numeric(f["m_origin"],(3,))+uv[0]*numeric(f["m_xVec"],(3,))+uv[1]*numeric(f["m_yVec"],(3,))
    if c=="CylSurf":return numeric(f["m_center"],(3,))+float(f["m_radius"])*(math.cos(uv[0])*numeric(f["m_xVec"],(3,))+math.sin(uv[0])*numeric(f["m_yVec"],(3,)))+uv[1]*numeric(f["m_zVec"],(3,))
    return None

def magnitude(a,b):
    return float(np.linalg.norm(a-b))

def loop_trial(edges,surf,reverse):
    samples=[numeric(e["uv"]) for e in edges]
    for s in samples:
        need(s.ndim==2 and s.shape[1]==2 and len(s)>=2,"bad edge UV array")
    first,last=(samples[0][-1],samples[0][0]) if reverse else (samples[0][0],samples[0][-1])
    joins=[]
    for seq in samples[1:]:
        a,b=seq[0],seq[-1]
        p=surf.evaluate(last)[0]
        da,db=(magnitude(p,surf.evaluate(q)[0]) for q in (a,b))
        near,far=(a,b) if da<=db else (b,a)
        joins.append((last,near,abs(da-db)<1e-12))
        last=far
    joins.append((last,first,False))
    rows=[]
    for a,b,amb in joins:
        d=magnitude(surf.evaluate(a)[0],surf.evaluate(b)[0])
        jump=float(np.max(np.abs(a-b)/np.maximum(surf.env[1]-surf.env[0],1e-12)))
        if jump>1e-9 or d>1e-7:
            bound=surf.path_bound(a,b)
            # A bound cannot be smaller than its chord except floating error.
            need(bound+1e-10>=d,"curve bound smaller than chord")
        else:bound=d
        rows.append(dict(gap_ft=d,normalized_uv_gap=jump,path_upper_estimate_ft=bound,ambiguous_nearest=amb))
    return rows

def summarize(path):
    rows=[json.loads(line) for line in path.open() if line.strip()]
    header=rows[0];need(header["kind"]=="header","missing pinned source header")
    carriers=collections.defaultdict(list)
    for row in rows:
        if row["kind"] in ("carrier","raw_face","raw_face_refusal"):
            carriers[row["owner"],row["carrier"]].append(row)
    census=[r["successful_resolver_calls_not_unique_spans"] for r in rows if r["kind"]=="pointer_census"]
    need(len(census)==1 and rows[-1]["kind"]=="pointer_census","missing raw pointer census/truncated output")
    out=[]
    for key, rr in carriers.items():
        occs=[r for r in rr if r["kind"]=="carrier"]
        need(occs,"unbound raw carrier")
        face_rows=[r for r in rr if r["kind"]=="raw_face"]
        refused_rows=[r for r in rr if r["kind"]=="raw_face_refusal"]
        faces={r["face"]:r for r in face_rows}
        refused={r["face"]:r["reason"] for r in refused_rows}
        need(len(faces)==len(face_rows) and len(refused)==len(refused_rows),"duplicate native face row")
        need(all(o["faces"]==occs[0]["faces"] and o["owner_body_sha"]==occs[0]["owner_body_sha"] and o["surface_classes"]==occs[0]["surface_classes"] for o in occs),
             "carrier source selection inconsistent")
        need(set(faces).isdisjoint(refused) and set(faces)|set(refused)==set(occs[0]["faces"]),"face census mismatch")
        surfaces={i:Hermite(r["surface_fields"]) for i,r in faces.items() if r["class"]=="HermiteSurf"}
        data=collections.Counter();errors=collections.Counter();classes=collections.Counter();joins=collections.Counter()
        maxima=dict(point_error_ft=0.,normal_error=0.,paired_edge_gap_ft=0.,trim_join_gap_ft=0.,trim_path_upper_estimate_ft=0.,nominal_grid_hessian_estimate_ft=0.)
        edge_rows=collections.defaultdict(list); face_stats=[]
        for i,r in faces.items():
            for loop in r["loops"]:
                for pos,e in enumerate(loop["edges"]):
                    need(e["faces"][e["side"]]==i and e["next"]==(loop["edges"][pos+1]["edge"] if pos+1<len(loop["edges"]) else loop["loop"]),"native reciprocal/successor disagreement")
                    edge_rows[e["edge"]].append((i,e))
            if i not in surfaces:continue
            s=surfaces[i];classes[str(s.constructed)]+=1
            errors[r["default_parametric_error"] or "decoded"]+=1
            data["hermite_raw_field_spans"]+=r["spans_reread"]
            if r["mesh_grid"] is not None:
                estimate=s.rectangle_grid_estimate(r["mesh_grid"])
                data["grids_estimated"]+=1
                data["grid_spans_crossing_internal_knots"]+=estimate["grid_spans_crossing_internal_knots"]
                sag=estimate["numerical_nominal_grid_hessian_estimate_ft"]
                maxima["nominal_grid_hessian_estimate_ft"]=max(maxima["nominal_grid_hessian_estimate_ft"],sag)
                if sag>0.0005:data["nominal_grid_estimates_over_requested_hermite_chord"]+=1
            face_max=0.
            for loop in r["loops"]:
                for e in loop["edges"]:
                    for uv,rs in zip(e["uv"],e["rust_samples"],strict=True):
                        p,n=s.evaluate(uv);data["hermite_uv_samples"]+=1
                        excess=float(np.max(np.maximum(np.maximum(s.env[0]-uv,np.asarray(uv)-s.env[1]),0.)))
                        if excess>0.:data["raw_uv_samples_outside_envelope"]+=1
                        if excess>1e-7:data["raw_uv_samples_outside_mesher_clamp_bound"]+=1
                        if rs["point"] is None:data["rust_point_refused"]+=1
                        else:
                            d=magnitude(p,numeric(rs["point"],(3,)));maxima["point_error_ft"]=max(maxima["point_error_ft"],d)
                        if rs["normal"] is None or n is None:data["undefined_or_refused_normals"]+=1
                        else:
                            d=magnitude(n,numeric(rs["normal"],(3,)));maxima["normal_error"]=max(maxima["normal_error"],d)
                trial=min((loop_trial(loop["edges"],s,v) for v in (False,True)),key=lambda r:(sum(j["gap_ft"]>1e-7 for j in r),max(j["gap_ft"] for j in r),sum(j["gap_ft"] for j in r)))
                for j in trial:
                    data["native_trim_joins"]+=1
                    gap=j["gap_ft"];bound=j["path_upper_estimate_ft"];jump=j["normalized_uv_gap"]
                    face_max=max(face_max,gap)
                    maxima["trim_join_gap_ft"]=max(maxima["trim_join_gap_ft"],gap)
                    if gap>1e-7:joins["model_space_open_gt_1e7_ft"]+=1
                    if jump>1e-4:
                        joins["normalized_uv_jump_gt_1e4"]+=1
                        maxima["trim_path_upper_estimate_ft"]=max(maxima["trim_path_upper_estimate_ft"],bound)
                        if gap<=1e-7:
                            joins["large_uv_jump_endpoints_coincident"]+=1
                            if bound<=1e-7:joins["large_uv_jump_short_arc_estimate"]+=1
                            else:joins["large_uv_jump_not_certifiable_pole"]+=1
            face_stats.append((r["tag"],r["default_parametric_error"],face_max*FT_MM))
        for e,pair in edge_rows.items():
            if not any(i in surfaces for i,_ in pair):continue
            if len(pair)!=2:
                data["hermite_edges_nonpaired"]+=1;continue
            (i,a),(j,b)=sorted(pair,key=lambda x:x[1]["side"])
            if a["side"]!=0 or b["side"]!=1 or a["faces"]!=b["faces"]:
                data["hermite_edges_reciprocal_mismatch"]+=1;continue
            need(len(a["uv"])==len(b["uv"]),"paired native UV sample mismatch")
            data["hermite_reciprocal_edges"]+=1
            for u,v in zip(a["uv"],b["uv"],strict=True):
                pa,pb=evaluate(faces[i],u,surfaces),evaluate(faces[j],v,surfaces)
                if pa is None or pb is None:data["unsupported_neighbor_samples"]+=1;continue
                data["paired_samples"]+=1
                d=magnitude(pa,pb);maxima["paired_edge_gap_ft"]=max(maxima["paired_edge_gap_ft"],d)
                if d>1e-6:data["paired_samples_over_1e6_ft"]+=1
                if d>1e-3:data["paired_samples_over_1e3_ft"]+=1
        out.append(dict(owner=key[0],carrier=key[1],occurrences=sorted({r["root"] for r in occs}),
                        source_faces=len(faces),refusals=refused,hermite_surfaces=len(surfaces),
                        constructed_flag_counts=classes,default_parametric_results=errors,
                        counts=data,trim_join_counts=joins,maxima=maxima,face_stats=face_stats))
    return dict(header=header,raw_pointer_census=census[0],carriers=out,limitations=["native graph reciprocity is not mesh closure",
      "path bound uses floating point Bezier coefficients, not interval arithmetic",
      "nearest loop orientation is diagnostic, not an authorization to rewrite trim",
      "comparison to source edge samples only, not reference IFC fidelity",
      "no quantity or geometry changes"])

def aggregate(report):
    counts=collections.Counter(); errors=collections.Counter(); refused=collections.Counter()
    joins=collections.Counter(); flags=collections.Counter(); totals=collections.Counter()
    maxima=collections.defaultdict(float)
    observed=set()
    for c in report["carriers"]:
        totals["distinct_owner_carriers"]+=1
        totals["hermite_surfaces"]+=c["hermite_surfaces"]
        totals["resolved_native_faces"]+=c["source_faces"]
        totals["raw_face_refusals"]+=len(c["refusals"])
        counts.update(c["counts"]);errors.update(c["default_parametric_results"]);joins.update(c["trim_join_counts"]);flags.update(c["constructed_flag_counts"])
        refused.update(c["refusals"].values());observed.update(c["occurrences"])
        for n,v in c["maxima"].items():maxima[n]=max(maxima[n],v)
    return dict(source_sha256=report["header"]["file_sha"], saved_release=report["header"]["saved"],
        layout_release=report["header"]["layout"],schema_sha256=report["header"]["schema_sha"],
        root_count=len(report["header"]["roots"]),root_count_with_selected_hermite_carrier=len(observed),
        unique_carrier_totals=totals,successful_raw_resolver_calls_not_unique_spans=report["raw_pointer_census"],distinct_carrier_source_counts=counts,
        raw_face_refusals_by_reason=refused,constructed_flag_counts=flags,
        default_parametric_results=errors,trim_join_counts=joins,maxima_ft_except_normal=maxima,
        limitations=report["limitations"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("raw",type=pathlib.Path)
    p.add_argument("--aggregate",action="store_true",help="omit raw element, face and owner ids")
    a=p.parse_args(); report=summarize(a.raw)
    print(json.dumps(aggregate(report) if a.aggregate else report,indent=2,sort_keys=True,allow_nan=False))
