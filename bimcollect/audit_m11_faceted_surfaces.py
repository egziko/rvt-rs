#!/usr/bin/env python3
"""M11 read-only public office facet witness: compare authored selected facets
plus all already-decoded primitives to exact same-save Revit IFC geometry.

No changes to the converter, no reconstructed volume or Qto. These are
sampled two-way surface distances, not continuous Hausdorff bounds.
"""
import argparse
import collections
import hashlib
import json
import pathlib
import re
import sys

PIN_RVT = "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906"
PIN_REF = "b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382"
PIN_BASELINE = "f9fcd8e7163ab2932af06fb9aa1626550ed6a0dd49a0829fc0e92ac144e73499"
ROOT_SOURCE_SHA = {
    1414271:"1214d52876a09b6900908b4096c9103186c51c6dac393821de869d6e0aeee7bd",
    2607843:"ed1c9e50adac369c542a4b44bafa1c9a0550706e0d5d07760cfea947292beaca",
}
FACET_OWNER_SHA = "88f52aef1f9859363a30e796828984f016aefeaf6a0d8ba54f729f90ede2f6c6"
REFERENCE_ITEMS = {1414271:(83464,83290), 2607843:(372786,372615)}
DETAIL_DIAGNOSTIC = "nested detail-family filter requires view semantics"
WITNESSES = {1414271: "3jzuKaCoj7duM8YUpx6QEY", 2607843: "2T7gRjEFvBgRaNLZHAfFno"}
MM_PER_FOOT = 304.8


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def arr_triangles(row, apply_transform):
    v0 = np.asarray(row["vertices"])
    t0 = np.asarray(row["triangles"])
    require(v0.dtype.kind in "iuf" and t0.dtype.kind in "iu",
            "nonnumeric vertices/noninteger facet indices")
    v, t = v0.astype(float), t0.astype(np.int64)
    require(v.ndim == 2 and v.shape[1] == 3 and 0 < len(v) <= 1_000_000, "vertex shape/budget")
    require(t.ndim == 2 and t.shape[1] == 3 and 0 < len(t) <= 1_000_000, "triangle shape/budget")
    require(np.isfinite(v).all() and (0 <= t).all() and (t < len(v)).all(), "invalid mesh")
    # Do not silently drop malformed or degenerate facets.
    if apply_transform:
        a = np.asarray(row["world_transform"], dtype=float)
        require(a.shape == (4, 4) and np.isfinite(a).all(), "invalid selected transform")
        require(np.array_equal(a[3], [0., 0., 0., 1.]), "not affine")
        det = float(np.linalg.det(a[:3, :3]))
        require(abs(det) > 1e-12 and np.isfinite(det), "singular selected transform")
        v = v @ a[:3, :3].T + a[:3, 3]
        if det < 0:
            t = t[:, [0, 2, 1]]
    tri = v[t]
    require(np.isfinite(tri).all(), "nonfinite transformed points")
    return tri


def census_mesh(tri):
    """Oriented edge-incidence proof (rounded at 1e-6 foot), diagnostic only."""
    area2 = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    quant = np.rint(tri * 1e6).astype(np.int64)
    edges = collections.defaultdict(lambda: [0, 0])
    facets = set()
    duplicates = 0
    degenerate = 0
    for t, a in zip(quant.tolist(), area2.tolist()):
        keys = list(map(tuple, t))
        if len(set(keys)) != 3 or a <= 1e-12:
            degenerate += 1
        facet = tuple(sorted(keys))
        if facet in facets:
            duplicates += 1
        facets.add(facet)
        for u, v in zip(keys, keys[1:] + keys[:1]):
            k = min(u, v), max(u, v)
            edges[k][0] += 1
            edges[k][1] += 1 if u < v else -1
    bad = sum(n != 2 or s != 0 for n, s in edges.values())
    closed = bad == 0 and duplicates == 0 and degenerate == 0 and len(tri) > 0
    return dict(triangles=len(tri), area_sqft=float(area2.sum() / 2),
                bad_oriented_edges=bad, duplicate_facets=duplicates, degenerate_facets=degenerate,
                closed_edge_incidence=closed, volume_cuft=volume(tri) if closed else None,
                low=tri.reshape(-1, 3).min(axis=0).tolist(), high=tri.reshape(-1, 3).max(axis=0).tolist())


def samples(tri):
    # Every vertex, centroid, and midpoint of every triangle edge.
    return np.unique(np.concatenate([tri.reshape(-1, 3), tri.mean(axis=1),
        (tri[:, 0] + tri[:, 1]) / 2, (tri[:, 1] + tri[:, 2]) / 2,
        (tri[:, 2] + tri[:, 0]) / 2]), axis=0)


def score(candidate, ref):
    a = census_mesh(candidate)
    b = census_mesh(ref)
    pa, pb = samples(candidate), samples(ref)
    ca = surface_distance(pa, ref) * MM_PER_FOOT
    cb = surface_distance(pb, candidate) * MM_PER_FOOT
    va, vb = np.unique(candidate.reshape(-1,3),axis=0), np.unique(ref.reshape(-1,3),axis=0)
    return dict(candidate=a, reference=b, candidate_sample_count=len(pa),
        candidate_vertex_count=len(va), reference_vertex_count=len(vb),
        candidate_vertices_to_ref_mm=surface_distance(va,ref)*MM_PER_FOOT,
        reference_vertices_to_candidate_mm=surface_distance(vb,candidate)*MM_PER_FOOT,
        reference_sample_count=len(pb), candidate_to_ref_mm=ca, ref_to_candidate_mm=cb,
        worst_sample_mm=max(ca, cb),
        world_bounds_max_delta_mm=float(max(np.abs(np.asarray(a["low"]) - b["low"]).max(),
                                            np.abs(np.asarray(a["high"]) - b["high"]).max()) * MM_PER_FOOT),
        area_relative_delta=(a["area_sqft"] / b["area_sqft"] - 1))


def mesh_from_ifc(model, root, parts=False):
    guid = WITNESSES[root]
    matches = [e for e in model.by_type("IfcElement") if e.GlobalId == guid]
    require(len(matches) == 1, "GUID not unique: " + guid)
    e = matches[0]
    require(e.is_a("IfcSanitaryTerminal") and e.Tag == str(root), "class/Tag mismatch")
    require(not getattr(e, "IsDecomposedBy", ()) and not getattr(e, "IsNestedBy", ()) and e.Representation,
            "not one represented product")
    require(len([r for r in e.Representation.Representations if r.RepresentationIdentifier == "Body"]) == 1,
            "ambiguous or missing Body")
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    shape = ifcopenshell.geom.create_shape(settings, e)
    require(not lost_items(settings, e, shape.geometry.item_ids), "reference/candidate lost body items")
    v = np.asarray(shape.geometry.verts, dtype=float).reshape(-1, 3)
    f = np.asarray(shape.geometry.faces, dtype=np.int64).reshape(-1, 3)
    require(len(v) and len(f) and np.isfinite(v).all() and (f >= 0).all() and (f < len(v)).all(), "bad IFC mesh")
    tri = site_frame(model)(v)[f]
    if not parts:
        return tri
    ids = np.asarray(shape.geometry.item_ids,dtype=np.int64)
    require(len(ids)==len(tri), "missing IFC body-item identity")
    by_item = {int(i):tri[ids==i] for i in np.unique(ids)}
    faceted, ordinary = REFERENCE_ITEMS[root]
    require(set(by_item)=={faceted, ordinary} and len(by_item[faceted])==390 and len(by_item[ordinary])==140,
            "pinned native IFC body-item identity/count mismatch")
    require(all(model.by_id(i).is_a("IfcPolygonalFaceSet") for i in by_item),
            "pinned native IFC body-item class mismatch")
    return tri, by_item


def read_probe(path):
    rows = collections.defaultdict(list)
    release = []
    with path.open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["kind"] == "release":
                release.append(row)
            else:
                require(row["root"] in WITNESSES, "unexpected probe root")
                rows[row["root"]].append(row)
    require(len(release) == 1 and rows.keys() == WITNESSES.keys(), "probe scope mismatch")
    for root, rs in rows.items():
        selection = [r for r in rs if r["kind"] == "selection"]
        require(len(selection) == 1, "ambiguous selection")
        s = selection[0]
        require(s["status"] == "complete_bounded_graph" and not s["diagnostic"] and s["root_class"] == "GElement",
                "root graph not complete")
        require(s["identity"]["element_id"] == root and s["source"]["body_sha256"] == ROOT_SOURCE_SHA[root],
                "root identity/source mismatch")
        # This exact witness has the already-measured RE-577 nested detail filter.
        # M10's saved_meshes::leaves_partial deliberately tolerates it on >=2023.
        # No other diagnostics or unbounded faces are tolerated.
        require(release[0]["saved"] == 2024 and release[0]["layout"] == 2024
                and s["traversal_diagnostics"] == [{"object_index":5,"message":"nested detail-family filter requires view semantics"}]
                and not s["ordinary_unbounded"], "selection incomplete")
        refuses = []
        require(s["ordinary_diagnostics"].count("object 5: nested detail-family filter requires view semantics") == 1,
                "measured detail diagnostic not exactly once")
        for d in s["ordinary_diagnostics"]:
            if d == "object 5: nested detail-family filter requires view semantics":
                continue
            m = re.fullmatch(r"object (\d+): unsupported faceted topology", d)
            require(m is not None, "non-faceted refusal: " + d)
            refuses.append(int(m[1]))
        require(refuses, "no unsupported facets")
        carriers = [r for r in rs if r["kind"] == "carrier"]
        normal = [r for r in rs if r["kind"] == "ordinary_mesh"]
        require(len(carriers) == s["selected"] and len(normal) == s["ordinary_primitives"],
                "selected/ordinary count mismatch (refresh probe if ordinary arrays absent)")
        groups = []
        for i, row in enumerate(rs):
            if row["kind"] != "topology":
                continue
            prev, raw = rs[i - 1], rs[i + 1]
            require(prev["kind"] == "carrier" and raw["kind"] == "mesh", "broken carrier linkage")
            key = row["source_owner"], row["carrier_index"]
            require(prev["source_owner"] == raw["source_owner"] == key[0] and
                    prev["object_index"] == raw["carrier_index"] == key[1] and
                    raw["topology_index"] == row["topology_index"], "topology carrier/link mismatch")
            require(prev["owner_status"] == "complete_bounded_graph" and prev["owner_identity"]["element_id"] == key[0]
                    and len(prev["source"]["body_sha256"]) == 64 and not prev["hidden"] and not prev["filtered"]
                    and prev["transform_finite"] and prev["world_transform"] == raw["world_transform"],
                    "owner/visibility/transform mismatch")
            require(row["points"] == len(raw["vertices"]) and row["normals"] == len(raw["normals"]) and
                    row["facets"] == len(raw["triangles"]), "raw array count mismatch")
            if row["class"] != "FacetedTopology0":
                require(key==(1414247,63) and prev["source"]["body_sha256"]==FACET_OWNER_SHA
                        and prev["path"]==[0,1,0,2,16,0,1,2,63]
                        and row["class"]=="FacetedTopology8" and row["binding"]==2
                        and row["topology_index"]==64 and row["topology_start"]==19922
                        and row["pointer"]=={"class_tag":1763,"offset":19896,"pointer_token":4294967295}
                        and row["points"]==255 and row["used_points"]==255
                        and row["facets"]==390 and row["normals"]==390 and row["winding_rule"]
                        and row["edge_flags"]==390 and row["flag_values"]=={"3":93,"5":10,"6":83,"7":204}
                        and row["raw_index_bad_edges"]==144,
                        "pinned selected native faceted-carrier witness mismatch")
                groups.append((row, raw, prev))
        require(collections.Counter(row["carrier_index"] for row, _, _ in groups) == collections.Counter(refuses),
                "unsupported facet carriers don't exactly match every ordinary refusal")
        require(len(groups)==1 and len(normal)==12, "pinned selected source shape mismatch")
        # Raw mesh comparison is forensic only; a passing result is no production admission.
        ordinary = np.concatenate([arr_triangles(r, False) for r in normal],axis=0)
        topology, raw, carrier = groups[0]
        faceted = arr_triangles(raw,True)
        require(len(ordinary)==586 and len(faceted)==390, "pinned source triangle counts")
        proposed = np.concatenate([ordinary,faceted],axis=0)
        yield root, release[0], s, topology, carrier, raw, ordinary, faceted, proposed


def preview_obj(preview_dir, root, carrier, raw, leaf_score):
    """Local review artifact containing only the independently matched native
    faceted leaf, not the whole fixture and not a closed/quantity-bearing solid.
    Never modifies the RVT/IFC, and never generates Qto."""
    require(leaf_score["worst_sample_mm"]<0.0001 and not leaf_score["candidate"]["closed_edge_incidence"]
            and not leaf_score["candidate"]["degenerate_facets"] and not leaf_score["candidate"]["duplicate_facets"],
            "native leaf has not passed the exact review witness")
    v=np.asarray(raw["vertices"],dtype=float)
    t=np.asarray(raw["triangles"],dtype=np.int64)
    transform=np.asarray(raw["world_transform"],dtype=float)
    v=v @ transform[:3,:3].T + transform[:3,3]
    if np.linalg.det(transform[:3,:3])<0:
        t=t[:,[0,2,1]]
    path=preview_dir/f"native-faceted-leaf-{root}.obj"
    with path.open("x",encoding="utf-8") as f:
        f.write("# Native saved graphic review only: isolated surface, not whole body or closed solid.\n")
        f.write("# Units: Revit internal feet, document frame; no IFC or quantity modification.\n")
        f.write("# Public BIM4LCA NordicLCA concrete office as-built, CC BY-SA 4.0.\n")
        f.write("# Source: https://cris.vtt.fi/en/publications/bim-files-to-download/\n")
        f.write("# Source RVT SHA256: "+PIN_RVT+"\n")
        f.write("# Source graphics owner: "+str(carrier["source_owner"])+"; SHA256: "+FACET_OWNER_SHA+"\n")
        f.write("# Geometry is non-closed (144 unoriented/unpaired edges); existing product diagnostics retained in audit JSON.\n")
        f.write(f"o native_facet_review_{root}\n")
        for p in v:
            f.write("v "+" ".join(format(float(x),".17g") for x in p)+"\n")
        for tri in t:
            f.write("f "+" ".join(str(int(x)+1) for x in tri)+"\n")
    return {"file":path.name,"sha256":sha(path),"vertices":len(v),"triangles":len(t),
            "units":"ft","coordinate_frame":"document","scope":"native_faceted_leaf_only",
            "geometry_use":"non_closed_visual_review_only","quantity_use":"none"}


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, type=pathlib.Path)
    p.add_argument("--probe", required=True, type=pathlib.Path)
    p.add_argument("--rvt", required=True, type=pathlib.Path)
    p.add_argument("--reference", required=True, type=pathlib.Path)
    p.add_argument("--baseline", type=pathlib.Path)
    p.add_argument("--candidate", type=pathlib.Path)
    p.add_argument("--output", type=pathlib.Path)
    p.add_argument("--preview-dir",type=pathlib.Path,help="Optional local OBJ leaf previews; output JSON required")
    a = p.parse_args()
    global np, ifcopenshell, site_frame, lost_items, surface_distance, volume
    import numpy as np
    import ifcopenshell
    import ifcopenshell.geom
    sys.path.insert(0, str(a.repo / "tools/re"))
    from ifc_common import site_frame, lost_items
    from mesh_bodies_vs_ifc import surface_distance, volume
    require(sha(a.rvt)==PIN_RVT, "source RVT SHA mismatch")
    require(sha(a.reference) == PIN_REF, "reference SHA mismatch")
    if a.baseline:
        require(sha(a.baseline)==PIN_BASELINE,"baseline exact M10 IFC SHA mismatch")
    if a.output:
        require(not a.output.exists(), "audit output would overwrite an artifact")
    if a.preview_dir:
        require(a.output is not None and a.preview_dir.is_dir(),"preview needs an existing dir and audit JSON path")
        require(not any((a.preview_dir/f"native-faceted-leaf-{root}.obj").exists() for root in WITNESSES),
                "preview would overwrite an artifact")
    ref = ifcopenshell.open(str(a.reference))
    baseline = ifcopenshell.open(str(a.baseline)) if a.baseline else None
    candidate = ifcopenshell.open(str(a.candidate)) if a.candidate else None
    report = {"source_rvt_sha256":PIN_RVT,"reference_sha256": PIN_REF,
              "probe_sha256":sha(a.probe),"scope":"public same-save two instances of one WC family",
              "geometry_use":"research only; no IFC or Qto changes","witnesses":[]}
    preview_rows=[]
    for root, release, selection, topology, carrier, raw, ordinary, faceted, proposed in read_probe(a.probe):
        truth, items = mesh_from_ifc(ref, root,parts=True)
        leaf_item, ordinary_item=REFERENCE_ITEMS[root]
        leaf_score=score(faceted,items[leaf_item])
        ordinary_score=score(ordinary,items[ordinary_item])
        row = {"tag":str(root), "guid":WITNESSES[root], "release":release,
               "selection":selection, "topology":topology,"carrier":carrier,
               "raw_proposal":score(proposed, truth),
               "native_faceted_leaf_item":leaf_item,"native_faceted_leaf":leaf_score,
               "ordinary_analytic_item":ordinary_item,"ordinary_analytic_surfaces":ordinary_score}
        if baseline:
            row["baseline"] = score(mesh_from_ifc(baseline, root), truth)
        if candidate:
            actual = mesh_from_ifc(candidate, root)
            row["candidate"] = score(actual, truth)
            row["candidate_vs_probed_native"] = score(actual, proposed)
        if a.preview_dir:
            require(leaf_score["worst_sample_mm"]<0.0001 and not leaf_score["candidate"]["closed_edge_incidence"]
                    and not leaf_score["candidate"]["degenerate_facets"] and not leaf_score["candidate"]["duplicate_facets"],
                    "native leaf has not passed the exact review witness")
            preview_rows.append((row,root,carrier,raw,leaf_score))
        report["witnesses"].append(row)
    for row,root,carrier,raw,leaf_score in preview_rows:
        row["preview"]=preview_obj(a.preview_dir,root,carrier,raw,leaf_score)
    result = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if a.output:
        with a.output.open("x",encoding="utf-8") as f:
            f.write(result)
    else:
        print(result, end="")


if __name__ == "__main__":
    cli()
