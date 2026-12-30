#!/usr/bin/env python3
import collections, json, sys
from pathlib import Path
import numpy as np
import ifcopenshell
import ifcopenshell.geom

if len(sys.argv) not in (4, 7):
    raise SystemExit("REPO BASELINE.ifc REFERENCE.ifc [D3.json D2.json D1.json]")
repo, bp, rp = map(Path, sys.argv[1:4])
sys.path.insert(0, str(repo / "tools/re"))
from ifc_common import site_frame, lost_items
from mesh_bodies_vs_ifc import surface_distance, vertices, volume

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def products(f):
    es = [e for e in f.by_type("IfcElement") if e.Representation
          and not getattr(e, "IsDecomposedBy", ()) and not getattr(e, "IsNestedBy", ())
          and not e.is_a("IfcOpeningElement") and e.Tag is not None
          and str(e.Tag).isdecimal() and int(e.Tag) > 0]
    tag_counts = collections.Counter(str(e.Tag) for e in es)
    guid_counts = collections.Counter(e.GlobalId for e in es)
    return {e.GlobalId:e for e in es if tag_counts[str(e.Tag)] == guid_counts[e.GlobalId] == 1}

def geom_props(e):
    out = {}
    for rel in e.IsDefinedBy:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        ps = rel.RelatingPropertyDefinition
        if not ps.is_a("IfcPropertySet") or ps.Name != "RvtElementRecordGeometry":
            continue
        for p in ps.HasProperties:
            if p.is_a("IfcPropertySingleValue") and p.NominalValue is not None:
                require(p.Name not in out, "duplicate RvtElementRecordGeometry property")
                out[p.Name] = p.NominalValue.wrappedValue
    return out

def typ(e):
    rs = list(getattr(e, "IsTypedBy", ())) + [
        r for r in e.IsDefinedBy if r.is_a("IfcRelDefinesByType")]
    if len(rs) == 1:
        return rs[0].RelatingType.GlobalId
    return None

def identity(e):
    return (e.GlobalId, e.is_a(), str(e.Tag))

base, ref = ifcopenshell.open(str(bp)), ifcopenshell.open(str(rp))
b, r = products(base), products(ref)
matches = {g:e for g,e in b.items() if g in r and identity(e) == identity(r[g])}
boxes = {"partition_element_record_bbox", "partition_beam_box_along_axis",
         "partition_family_instance_turned_box", "partition_family_instance_oriented_box"}
targets = []
controls = []
for g,e in matches.items():
    p = geom_props(e)
    reason = p.get("SavedMeshRefusal", "")
    src = p.get("BodySource")
    row = {"tag":int(e.Tag), "guid":g, "class":e.is_a(),
           "type_guid":typ(e), "reason":reason, "source":src}
    if e.is_a("IfcFlowTerminal") and src in boxes and reason and (
        "HermiteSurf" in reason or "collapsed ruled profile outside the measured duct fittings" in reason):
        targets.append(dict(row, role="target"))
    elif src == "saved_graphics_mesh":
        controls.append(dict(row, role="control"))

def diverse(rows, n):
    out, seen = [], set()
    for row in rows:
        key = (row["class"], row["type_guid"])
        if key not in seen:
            out.append(row)
            seen.add(key)
            if len(out) == n: return out
    out.extend(x for x in rows if x not in out and len(out) < n)
    return out[:n]

selected = (diverse(sorted(targets, key=lambda x:(x["reason"],x["tag"])),6)
            + diverse(sorted(controls, key=lambda x:(not b[x["guid"]].is_a("IfcFlowTerminal"),x["tag"])),2))
if len(sys.argv) == 4:
    print(json.dumps(selected, indent=2))
    raise SystemExit(0)

require(any(x["role"]=="target" for x in selected), "no exact candidate reference matches")
require(sum(x["role"]=="control" for x in selected) >= 2, "insufficient matched-frame controls")
require(len({x["tag"] for x in selected})==len(selected), "duplicate selected tag")

def finite_mesh(v, ix):
    v = np.asarray(v, dtype=float).reshape(-1,3)
    ix = np.asarray(ix)
    require(ix.ndim==2 and ix.shape[1]==3 and np.issubdtype(ix.dtype,np.integer),
            "invalid/inexact triangle indices")
    require(len(v) and len(ix) and np.isfinite(v).all(), "empty/nonfinite vertices or triangles")
    require(ix.min()>=0 and ix.max()<len(v), "invalid triangle index")
    return v[ix]

def ifcmesh(f,e):
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    s = ifcopenshell.geom.create_shape(settings,e)
    require(not lost_items(settings,e,s.geometry.item_ids), "IFC reference body lost items")
    v = site_frame(f)(np.asarray(s.geometry.verts,dtype=float).reshape(-1,3))
    return finite_mesh(v,np.asarray(s.geometry.faces,dtype=np.int64).reshape(-1,3))

def savedmesh(row):
    m=row["meshes"]
    if (row["status"] != "decoded_saved_graphics" or m["diagnostics"]
        or m["unbounded_faces"] or m.get("has_collapsed_ruled_profile")):
        return None, {"diagnostics":m["diagnostics"],"unbounded_faces":m["unbounded_faces"],
                      "collapsed_ruled_profile":m.get("has_collapsed_ruled_profile",False)}
    if not m["primitives"]:
        return None, {"reason":"empty native representation"}
    parts=[]
    for p in m["primitives"]:
        require(not p.get("hidden") and not p.get("filtered"), "excluded primitive")
        owner=p.get("source_owner_id")
        require(owner is None or owner == row["id"] or str(owner) in row["referenced_graph_sources"],
                "source owner missing")
        parts.append(finite_mesh(p["vertices"],p["triangles"]))
        # p.regions are alternate material subdivisions, not additional body surfaces.
    return np.concatenate(parts), None

def closed(x):
    cross = np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0])
    if not np.isfinite(x).all() or (np.linalg.norm(cross,axis=1)<=1e-12).any():
        return False
    scaled = np.rint(x.reshape(-1,3)*1e6)
    if np.abs(scaled).max() >= 2**62:
        return False
    keys = [tuple(p) for p in scaled.astype(np.int64)]
    faces, edge = set(), collections.Counter()
    for a,b,c in zip(keys[0::3],keys[1::3],keys[2::3]):
        f=tuple(sorted((a,b,c)))
        if len(set(f))!=3 or f in faces:
            return False
        faces.add(f)
        edge.update(((a,b),(b,c),(c,a)))
    return bool(faces) and all(n==1 and edge.get((b,a),0)==1 for (a,b),n in edge.items())

def compare(x,y):
    a=float(surface_distance(np.concatenate((vertices(x),x.mean(axis=1))),y))
    z=float(surface_distance(np.concatenate((vertices(y),y.mean(axis=1))),x))
    require(np.isfinite([a,z]).all(),"nonfinite comparison")
    xc,yc=closed(x),closed(y)
    vx,vy=(float(volume(x)),float(volume(y))) if xc and yc else (None,None)
    return dict(x_to_y_ft=a,y_to_x_ft=z,max_ft=max(a,z),max_mm=max(a,z)*304.8,
                x_closed=xc,y_closed=yc,x_triangles=len(x),y_triangles=len(y),
                volume_rel=abs(vx-vy)/vy if vy and vx is not None else None)

scenes={}
for path,d in zip(sys.argv[4:],(3,2,1)):
    s=json.load(open(path))
    require(s["format"]=="rvt-native-saved-scene-v1" and s["detail_level"]==d
            and s["units"]=="feet" and s["coordinate_frame"]=="document Z-up","scene frame/detail")
    rr={e["id"]:e for e in s["elements"]}
    require(len(rr)==len(s["elements"]) and set(rr)=={x["tag"] for x in selected},"scene roots")
    scenes[d]=rr

for x in selected:
    if x["role"]!="control":continue
    a,refusal=savedmesh(scenes[3][x["tag"]])
    if a is None:raise ValueError(f"strict frame control did not decode: {refusal}")
    ab=compare(a,ifcmesh(base,b[x["guid"]]))
    require(ab["max_ft"]<=1e-5, f"frame control fails: {ab}")

out=[]
for x in selected:
    if x["role"]!="target":continue
    refmesh=ifcmesh(ref,r[x["guid"]])
    basemesh=ifcmesh(base,b[x["guid"]])
    bb=compare(basemesh,refmesh)
    findings={}
    for d in (3,2,1):
        row=scenes[d][x["tag"]]
        try:
            candidate,refusal=savedmesh(row)
            if candidate is None:
                findings[d]={"eligible":False,"refusal":refusal}
                continue
            sc=compare(candidate,refmesh)
            # An unclosed reference/candidate can prove only sampled surface proximity.
            findings[d]={"eligible":bool(sc["max_ft"]<=.001 and bb["max_ft"]>.001),
                         "comparison":sc,
                         "source_owners":sorted({p.get("source_owner_id") or row["id"] for p in row["meshes"]["primitives"]})}
        except (ValueError, RuntimeError) as exc:
            findings[d]={"eligible":False,"refusal":type(exc).__name__+": "+str(exc)}
    out.append(dict(x,base_reference=bb,details=findings))
print(json.dumps({"frame_controls_passed":2,"review_only":True,"findings":out},indent=2,allow_nan=False))
