#!/usr/bin/env python3
"""M13 research-only scorer for selected native Hermite faces. Inputs must be
pinned same-save public native RVT/IFC, and an exact source probe output.
One-direction proof for individual faces; no IFC export or volume calculation."""
import collections, json, sys
import numpy as np
import ifcopenshell
import ifcopenshell.geom
sys.path.insert(0,sys.argv[1]+"/tools/re")
from ifc_common import site_frame, lost_items
from mesh_bodies_vs_ifc import vertices, surface_distance

def require(ok,msg):
    if not ok: raise ValueError(msg)

def key(x):
    return x["root"],x["source_owner"],x.get("carrier_index",x.get("object_index"))
def fk(x):
    return (*key(x),x["face_index"])

def mesh(v,t,tf=None):
    v=np.asarray(v,dtype=float).reshape(-1,3)
    t=np.asarray(t)
    require(len(v)>0 and len(t)>0 and t.ndim==2 and t.shape[1]==3
          and np.issubdtype(t.dtype,np.integer) and t.min()>=0 and t.max()<len(v)
          and np.isfinite(v).all(),"invalid mesh")
    if tf is not None:
        tf=np.asarray(tf,dtype=float)
        require(tf.shape==(4,4) and np.isfinite(tf).all() and
                np.allclose(tf[3],[0,0,0,1],atol=1e-10,rtol=0),"invalid affine")
        v=v@tf[:3,:3].T+tf[:3,3]
    return v[t]
def sampled(t):
    return np.concatenate((vertices(t),t.mean(axis=1)))
def score(src,ref):
    return float(surface_distance(sampled(src),ref))*304.8

rows=collections.defaultdict(list)
for line in sys.stdin:
    if line.startswith("{"):
        x=json.loads(line)
        rows[x["kind"]].append(x)
require(len(rows["selection"])>0,"missing selected roots")
roots={x["root"]:x for x in rows["selection"]}
require(len(roots)==len(rows["selection"]),"duplicate selected root")
carriers={key(x):x for x in rows["carrier"]}
require(len(carriers)==len(rows["carrier"]),"duplicated carrier occurrence; need explicit occurrence key")
faces={fk(x):x for x in rows["analytic_face"]}
require(len(faces)==len(rows["analytic_face"]),"duplicate face within carrier")
trials={fk(x):x for x in rows["hermite_mesh_trial"]}
require(len(trials)==len(rows["hermite_mesh_trial"]),"duplicate trial")
witness={fk(x):x for x in rows["hermite_trim_witness"]}
require(len(witness)==len(rows["hermite_trim_witness"]),"duplicate witness")
ifc=ifcopenshell.open(sys.argv[2])
ref={}
for root in roots:
    elems=[e for e in ifc.by_type("IfcElement") if str(e.Tag)==str(root)]
    require(len(elems)==1 and elems[0].is_a("IfcSanitaryTerminal"),"missing/ambiguous native reference terminal")
    e=elems[0]; settings=ifcopenshell.geom.settings()
    settings.set("use-world-coords",True)
    shape=ifcopenshell.geom.create_shape(settings,e)
    require(not lost_items(settings,e,shape.geometry.item_ids),"native reference lost items")
    v=site_frame(ifc)(np.asarray(shape.geometry.verts,dtype=float).reshape(-1,3))
    ref[root]=mesh(v,np.asarray(shape.geometry.faces,dtype=np.int64).reshape(-1,3))
    print(json.dumps({"kind":"reference","root":root,"guid":e.GlobalId,
       "ifc_type":e.is_a(),"triangles":len(ref[root])}))

for x in rows["selection"]:
    root=x["root"]
    print(json.dumps({"kind":"selection","root":root,"ordinary_primitives":x["ordinary_primitives"],
     "ordinary_diagnostics":x["ordinary_diagnostics"],"ordinary_unbounded":x["ordinary_unbounded"],
     "traversal_diagnostics":x["traversal_diagnostics"],"selected":x["selected"]}))
    parts=[mesh(p["vertices"],p["triangles"]) for p in rows["ordinary_mesh"] if p["root"]==root]
    if parts:
        a=np.concatenate(parts)
        print(json.dumps({"kind":"ordinary_partial_surface","root":root,"triangles":len(a),
              "native_directed_max_mm":score(a,ref[root]),"reverse_max_mm":score(ref[root],a)}))
    native=[]; omitted=[]; count=collections.Counter()
    for k,c in carriers.items():
        if k[0]!=root:continue
        require(not c["hidden"] and not c["filtered"],"excluded selected carrier")
        member=[f for kf,f in faces.items() if kf[:3]==k]
        if c["class"]!="Geometry":
            ps=[p for p in rows["ordinary_mesh"] if key(p)==k]
            if not ps: omitted.append([str(k),"missing non-Geometry"])
            for p in ps:native.append(mesh(p["vertices"],p["triangles"]))
            continue
        if not member: omitted.append([str(k),"empty Geometry face enumeration"])
        for face in member:
            fkey=fk(face)
            if face["surface_class"]=="HermiteSurf":
                t=trials.get(fkey); w=witness.get(fkey)
                require(t is not None and w is not None,"missing Hermite-specific trial")
                proof=bool(w["carrier_to_face_edges"] and 
                  any(e["target_object_index"]==face["surface_index"] for e in w["face_edges"]))
                row={"kind":"hermite_face","root":root,"source_owner":fkey[1],
                     "carrier":fkey[2],"face_index":fkey[3],"face_tag":face["face_tag"],
                     "exact_graph_edges":proof,"error":t["error"],
                     "trim_breaks":w["trim_breaks"],"polygon_breaks":w["polygon_breaks"]}
                if t["mesh"] is None:
                    omitted.append([str(fkey),t["error"]]);count["hermite_refused"]+=1
                else:
                    m=t["mesh"]
                    a=mesh(m["vertices"],m["triangles"],face["world_transform"])
                    row.update(triangles=len(a),native_directed_max_mm=score(a,ref[root]))
                    native.append(a);count["hermite_direct_mesh"]+=1
                    if not proof:omitted.append([str(fkey),"no exact carrier/face/surface edges"])
                print(json.dumps(row))
            else:
                ps=[p for p in rows["local_face"] if fk(p)==fkey]
                if not ps:omitted.append([str(fkey),"missing non-Hermite face"]);count["other_refused"]+=1
                for p in ps:
                    m=p["mesh"];native.append(mesh(m["vertices"],m["triangles"],face["world_transform"]))
                    count["other_read"]+=1
    if native:
        a=np.concatenate(native)
        print(json.dumps({"kind":"source_surface_review","root":root,"triangles":len(a),
          "omitted":omitted,"counts":count,"native_directed_max_mm":score(a,ref[root]),
          "reverse_max_mm":score(ref[root],a),"complete_face_enumeration":not omitted,
          "visual_only":True,"no_volume":True}))

