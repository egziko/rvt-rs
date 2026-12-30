#!/usr/bin/env python3
"""Cross-release RE1 MEP port/body diagnostic; no inferred geometry or fitted registration.

Join only native M14 owner/index and explicit IFC port-host relationships with
native-derived owner GUID corroboration. IFC2X3 Revit 26.2 exports are diagnostic
companions to 2025 saves, never same-save quantity or geometry oracles.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.guid
import ifcopenshell.util.placement as placement
import ifcopenshell.util.unit as unit
import numpy as np
from rvt_ifc_quality import body_source

PORT_NAME = re.compile(r"(?:(In|Out))?Port_([1-9][0-9]*)_(0|[1-9][0-9]*)\Z")
ID = re.compile(r"[1-9][0-9]*\Z")
UNIQUE = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})-([0-9a-fA-F]{8,16})\Z")
FEET = 0.3048
CENTER_TOL = .003
AXIS_TOL = 1e-3
FRAME_TOL = 1e-6
MAX_VERTICES = 1_000_000
MAX_TRIANGLES = 1_000_000
SYSTEMS = {"RbsHvacSystem", "RbsPipingSystem", "RbsElectricalSystem",
           "RbsHvacSystemType", "RbsPipingSystemType"}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pin(path, manifest):
    spec = {}
    for line in Path(manifest).read_text().splitlines():
        row = line.split("\t")
        if row[0] == "file":
            need(len(row) == 4 and row[1] not in spec, "malformed manifest")
            spec[row[1]] = (row[2], int(row[3]))
    path = Path(path)
    need(path.name in spec, "input not pinned in RE1 manifest")
    h, n = spec[path.name]
    need(path.stat().st_size == n and sha(path) == h, "source/reference pin mismatch")
    return h


def derived_guid(unique_id, element_id):
    m = UNIQUE.fullmatch(unique_id)
    need(m is not None and int(m[2], 16) == int(element_id),
         "native owner UniqueId suffix is not exact ElementId")
    value = int(m[1].replace("-", ""), 16) ^ int(m[2], 16)
    return ifcopenshell.guid.compress(f"{value:032x}")


def native_key(row):
    owner, idx = row["element_id"], row["connector_index"]
    need(isinstance(owner, str) and ID.fullmatch(owner) and type(idx) is int and 0 <= idx < 2**32,
         "invalid native endpoint")
    return owner, idx


def native_report(path, source_hash):
    data = json.loads(Path(path).read_text())
    need(data["schema_version"] == 1 and data["source_sha256"] == source_hash
         and data["saved_release"] == data["layout_release"], "native report source/version mismatch")
    need(data["semantics"]["connector_indices"] == "native Connector.m_nIndex only"
         and data["semantics"]["geometry_proximity_used"] is False, "native report semantics mismatch")
    keys, owners, rows = set(), {}, {}
    for owner in data["owners"]:
        src = owner["source"]
        name = src["element_id"]
        need(name not in owners and isinstance(name, str) and ID.fullmatch(name), "duplicate/invalid native owner")
        # Physical ports and system memberships are different observations.
        owners[name] = {"guid": derived_guid(src["unique_id"], name),
                        "class": owner["native_class"], "body_sha256": src["body_sha256"]}
        need(src["native_record_status"] == "complete_bounded_graph"
             and src["indexed_routed_partition"] is not None
             and src["indexed_routed_partition"] == src["actual_source_partition"]
             and len(src["body_sha256"]) == 64, "native owner evidence mismatch")
        for row in owner["ports"]:
            key = native_key(row["endpoint"])
            need(key[0] == name and key not in rows
                 and row["source"]["m_nIndex"] == key[1]
                 and row["source"]["manager_edge"] is not None, "native port owner evidence mismatch")
            rows[key] = row
            if owner["native_class"] not in SYSTEMS:
                keys.add(key)
    need(len(rows) == data["counts"]["connectors"], "native connector count mismatch")
    edges = set()
    for row in data["reciprocal_connections"]:
        a, b = map(native_key, row["endpoints"])
        edge = tuple(sorted((a, b)))
        need(a in keys and b in keys and a[0] != b[0] and edge not in edges
             and row["native_connection_type"] == 1, "invalid native reciprocal edge")
        # Re-read the raw exact source observations, not only the claimed pair.
        for x, y, field in [(a, b, "a_to_b_reference_ordinals"), (b, a, "b_to_a_reference_ordinals")]:
            witnesses = [r["ordinal"] for r in rows[x]["native_references"]
                         if r["native_connection_type"] == 1 and
                         (r["target_element_id_raw"], r["target_connector_index"]) == y]
            need(len(witnesses) == 1 and witnesses == row[field], "native reciprocal witness mismatch")
        edges.add(edge)
    need(len(edges) == data["counts"]["reciprocal_connections"], "native reciprocal count mismatch")
    return data, owners, keys, edges


def rigid(matrix):
    m = np.asarray(matrix, dtype=float)
    need(m.shape == (4, 4) and np.isfinite(m).all() and np.array_equal(m[3], [0., 0., 0., 1.]),
         "malformed placement matrix")
    r = m[:3, :3]
    need(np.allclose(r.T @ r, np.eye(3), rtol=0., atol=1e-8)
         and abs(np.linalg.det(r) - 1.) <= 1e-8, "non-rigid placement")
    return m


def local_matrix(row):
    """Validate actual complete 3D LocalPlacement chain, no identity default."""
    chain, seen = [], set()
    while row is not None:
        need(row.is_a("IfcLocalPlacement") and row.id() not in seen and len(chain) < 256,
             "unsupported/cyclic placement chain")
        a = row.RelativePlacement
        need(a is not None and a.is_a("IfcAxis2Placement3D"), "not 3D local placement")
        need(len(a.Location.Coordinates) == 3, "bad placement point")
        chain.append(row)
        seen.add(row.id())
        row = row.PlacementRelTo
    need(chain, "missing placement")
    m = np.eye(4)
    for row in reversed(chain):
        m = m @ rigid(placement.get_axis2placement(row.RelativePlacement))
    return rigid(m), seen


def scaled_matrix(m, scale):
    out = m.copy()
    out[:3, 3] *= scale
    return out


@dataclass
class Frame:
    scale: float
    wcs: np.ndarray
    site: np.ndarray
    site_placement: int
    context: int


def frame(model):
    projects = model.by_type("IfcProject")
    sites = model.by_type("IfcSite")
    need(len(projects) == len(sites) == 1, "not unique project/site")
    length_units = [u for u in projects[0].UnitsInContext.Units if u.UnitType == "LENGTHUNIT"]
    need(len(length_units) == 1 and (length_units[0].is_a("IfcSIUnit")
         or length_units[0].is_a("IfcConversionBasedUnit")), "unsupported project length unit")
    scale = float(unit.calculate_unit_scale(model))
    need(math.isfinite(scale) and scale > 0, "invalid length scale")
    contexts = [r for r in model.by_type("IfcGeometricRepresentationContext", include_subtypes=False)
                if r.ContextType == "Model" and r.CoordinateSpaceDimension == 3]
    need(len(contexts) == 1, "not unique 3D model context")
    # CRS/map conversions require separate source-backed normalization.
    if model.schema != "IFC2X3":
        need(not model.by_type("IfcCoordinateOperation"), "external coordinate operation unsupported")
    wcs = rigid(placement.get_axis2placement(contexts[0].WorldCoordinateSystem))
    site, _ = local_matrix(sites[0].ObjectPlacement)
    return Frame(scale, scaled_matrix(wcs, scale), scaled_matrix(site, scale),
                 sites[0].ObjectPlacement.id(), contexts[0].id())


def frame_witness(path, source_hash, saved):
    row = json.loads(Path(path).read_text())
    need(row["source_sha256"] == source_hash and row["saved_release"] == row["layout_release"] == saved
         and row["read_only"] is True, "native site source mismatch")
    w = row["native_site_frame"]
    need(w is not None and w["source"] == "RevitFile.site_location active native GeoLocation",
         "native site frame unavailable")
    loc = np.asarray(w["internal_origin_in_shared_feet"], dtype=float)
    need(loc.shape == (3,) and np.isfinite(loc).all(), "bad native site translation")
    a = math.radians(w["internal_x_axis_turn_degrees"])
    out = np.eye(4)
    out[:3, :3] = [[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]
    out[:3, 3] = loc * FEET
    return rigid(out)


def frame_status(a, b, native):
    # Raw WCS/site matrices preserved in report; no learned/fitted alignment.
    equal = np.allclose(a.wcs @ a.site, b.wcs @ b.site, rtol=0., atol=FRAME_TOL)
    source_match = [bool(np.allclose(f.wcs @ f.site, native, rtol=0., atol=FRAME_TOL)) for f in (a, b)]
    return {"candidate_unit_scale_to_m": a.scale, "reference_unit_scale_to_m": b.scale,
            "candidate_wcs": a.wcs.tolist(), "reference_wcs": b.wcs.tolist(),
            "candidate_site": a.site.tolist(), "reference_site": b.site.tolist(),
            "native_site": native.tolist(), "declared_site_frames_agree": bool(equal),
            "native_site_matches_candidate": source_match[0],
            "native_site_matches_reference": source_match[1],
            "source_frame_comparison_admitted": bool(equal and all(source_match)),
            "registration_fitted": False}


def prefix_direction(port, prefix):
    directions = {"In": "SINK", "Out": "SOURCE", None: "SOURCEANDSINK"}
    # NOTDEFINED can still have the unprefixed name; never infer a sign.
    return port.FlowDirection == directions[prefix] or (prefix is None and
            port.FlowDirection in (None, "NOTDEFINED"))


@dataclass
class Port:
    entity: object
    owner: object
    flow: str
    world: object
    site_local: object


def port_rows(model, fr, owners):
    diagnostics, candidates, assoc = Counter(), defaultdict(list), defaultdict(set)
    host_tags = defaultdict(set)
    for e in model.by_type("IfcElement"):
        tag = getattr(e, "Tag", None)
        if isinstance(tag, str) and ID.fullmatch(tag):
            host_tags[tag].add(e.id())
    # Preserve multiplicity by relation id; repeated relation to same host is ambiguous too.
    for rel in model.by_type("IfcRelConnectsPortToElement"):
        assoc[rel.RelatingPort.id()].add((rel.id(), rel.RelatedElement.id()))
    if model.schema != "IFC2X3":
        for rel in model.by_type("IfcRelNests"):
            for e in rel.RelatedObjects:
                if e.is_a("IfcDistributionPort"):
                    assoc[e.id()].add((rel.id(), rel.RelatingObject.id()))
    for p in model.by_type("IfcDistributionPort"):
        diagnostics["ifc_ports"] += 1
        m = PORT_NAME.fullmatch(p.Name or "")
        if not m:
            diagnostics["invalid_name"] += 1
            continue
        key = (m[2], int(m[3]))
        candidates[key].append(p)
    out, allkeys = {}, set()
    for key, rows in candidates.items():
        if len(rows) != 1:
            diagnostics["duplicate_port_keys"] += len(rows)
            continue
        p, = rows
        rels = assoc[p.id()]
        if len(rels) != 1:
            diagnostics["ambiguous_or_missing_host_relation"] += 1
            continue
        _, hostid = next(iter(rels))
        host = model.by_id(hostid)
        if getattr(host, "Tag", None) != key[0] or host_tags[key[0]] != {hostid}:
            diagnostics["host_tag_mismatch_or_duplicate"] += 1
            continue
        if (native := owners.get(key[0])) is None or native["class"] in SYSTEMS:
            diagnostics["missing_native_physical_owner"] += 1
            continue
        if host.GlobalId != native["guid"]:
            diagnostics["native_owner_guid_mismatch"] += 1
            continue
        m = PORT_NAME.fullmatch(p.Name)
        flow = p.FlowDirection if prefix_direction(p, m[1]) else None
        if not prefix_direction(p, m[1]):
            diagnostics["port_name_flow_mismatch"] += 1
        allkeys.add(key)
        world = local = None
        try:
            raw, chain = local_matrix(p.ObjectPlacement)
            need(fr.site_placement in chain, "port not below declared site")
            own, _ = local_matrix(host.ObjectPlacement)
            need(host.ObjectPlacement.id() in chain, "port not below explicit owner placement")
            global_matrix = scaled_matrix(raw, fr.scale)
            world = rigid(fr.wcs @ global_matrix)
            local = rigid(np.linalg.inv(fr.site) @ global_matrix)
            diagnostics["usable_placement"] += 1
        except ValueError:
            diagnostics["missing_or_unproven_placement"] += 1
        out[key] = Port(p, host, flow, world, local)
    diagnostics["identity_bound_ports"] = len(allkeys)
    return out, diagnostics, host_tags


def ifc_edges(model, ports):
    ids = {p.entity.id(): k for k, p in ports.items()}
    observed, counts = Counter(), Counter()
    for rel in model.by_type("IfcRelConnectsPorts"):
        a, b = ids.get(rel.RelatingPort.id()), ids.get(rel.RelatedPort.id())
        counts["ifc_connects_ports_relations"] += 1
        if a is None or b is None or a[0] == b[0]:
            counts["unbound_or_self_connection"] += 1
            continue
        observed[tuple(sorted((a, b)))] += 1
    counts["duplicate_connection_pairs"] = sum(n for n in observed.values() if n != 1)
    return {k for k, n in observed.items() if n == 1}, counts


def dist(a, b):
    return float(np.linalg.norm(a - b))


def direction_metrics(a, b, fa, fb):
    z, z2 = a[:3, 2], b[:3, 2]
    report = {"declared_z_difference": dist(z, z2),
              "unsigned_z_line_difference": min(dist(z, z2), dist(z, -z2)),
              "physical_axis_difference": None}
    # IFC writer points SINK inwards, SOURCE (and SOURCEANDSINK) outwards.
    # Unknown directional convention is not guessed; roll is not compared.
    if fa in ("SINK", "SOURCE", "SOURCEANDSINK") and fb in ("SINK", "SOURCE", "SOURCEANDSINK"):
        outward = (-z if fa == "SINK" else z)
        outer = (-z2 if fb == "SINK" else z2)
        report["physical_axis_difference"] = dist(outward, outer)
    return report


def port_metrics(a, b):
    if a.world is None or b.world is None:
        return None
    return {"world_center_error_m": dist(a.world[:3, 3], b.world[:3, 3]),
            "site_local_center_error_m": dist(a.site_local[:3, 3], b.site_local[:3, 3]),
            "flow_matches": a.flow is not None and a.flow == b.flow,
            **direction_metrics(a.world, b.world, a.flow, b.flow)}


def stats(rows, field, limit):
    v = sorted(float(row[field]) for row in rows if row[field] is not None)
    return {"measured": len(v), "within_threshold": sum(x <= limit for x in v),
            "threshold": limit, "max": max(v) if v else None,
            "median": float(np.median(v)) if v else None}


def edge_summary(edges, native, both):
    return {"emitted_unique_connections": len(edges), "exact_native_reciprocal": len(edges & native),
            "without_native_reciprocal": len(edges - native),
            "native_reciprocal_both_ifc_ports_available": sum(x[0] in both and x[1] in both for x in native),
            "native_reciprocal_missing_ifc_link_with_both_ports": sum(x[0] in both and x[1] in both for x in native - edges),
            "native_reciprocal_endpoint_omitted": sum(x[0] not in both or x[1] not in both for x in native)}


def body_leaf_ids(product):
    reps = [r for r in product.Representation.Representations
            if r.RepresentationIdentifier == "Body"] if product.Representation else []
    need(len(reps) == 1 and reps[0].Items, "not one explicit nonempty Body")
    leaves, active = [], set()
    def walk(item):
        need(item.id() not in active and len(active) < 128, "cyclic mapped item")
        if item.is_a("IfcMappedItem"):
            active.add(item.id())
            inner = item.MappingSource.MappedRepresentation
            need(inner is not None and inner.Items, "empty mapping")
            for child in inner.Items:
                walk(child)
            active.remove(item.id())
        else:
            leaves.append(item.id())
    for item in reps[0].Items:
        walk(item)
    need(leaves and len(set(leaves)) == len(leaves), "reused or absent Body leaf")
    return set(leaves)


def check_item_coverage(expected, item_ids, triangles):
    need(len(item_ids) == triangles and set(item_ids) == expected,
         "mesh Body item coverage incomplete or unexpected representation items")


def mesh(product):
    expected = body_leaf_ids(product)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    shape = ifcopenshell.geom.create_shape(settings, product)
    geom = shape.geometry
    vertices = np.asarray(geom.verts, dtype=float).reshape(-1, 3).copy()
    indices = np.asarray(geom.faces, dtype=np.int64).reshape(-1, 3).copy()
    need(0 < len(vertices) <= MAX_VERTICES and 0 < len(indices) <= MAX_TRIANGLES
         and np.isfinite(vertices).all() and (indices >= 0).all()
         and (indices < len(vertices)).all(), "missing/oversized/invalid mesh")
    # Fail closed on missing Body leaves, duplicate map leaf occurrences or
    # unexpected Axis/other representation triangles.
    check_item_coverage(expected, geom.item_ids, len(indices))
    return vertices, indices


def distance_bvh(binary, points, triangles):
    points = np.ascontiguousarray(points, dtype="<f8")
    tri = np.ascontiguousarray(triangles, dtype="<f8")
    need(len(points) and len(tri) and len(points) <= MAX_VERTICES and len(tri) <= MAX_TRIANGLES,
         "surface sample budget")
    p = subprocess.run([str(Path(binary).resolve())],
                       input=struct.pack("<QQ", len(points), len(tri)) + points.tobytes() + tri.tobytes(),
                       capture_output=True, check=True, timeout=120)
    v = float(p.stdout.strip())
    need(math.isfinite(v) and v >= 0, "bad BVH result")
    return v


def shape_metrics(a, b, binary):
    av, ai = mesh(a)
    bv, bi = mesh(b)
    ar = [av.min(axis=0), av.max(axis=0)]
    br = [bv.min(axis=0), bv.max(axis=0)]
    return {"candidate_triangles": len(ai), "reference_triangles": len(bi),
            "world_extent_endpoint_error_m": float(np.abs(np.asarray(ar) - br).max()),
            "candidate_vertices_to_reference_surface_max_m": distance_bvh(binary, np.unique(av, axis=0), bv[bi]),
            "reference_vertices_to_candidate_surface_max_m": distance_bvh(binary, np.unique(bv, axis=0), av[ai])}


def body_rows(candidate, reference, owners, cp, rp, ctags, fr_state, bvh):
    """IfcFlowFitting and IfcFlowTerminal, exact owner GID + unique Tag only."""
    rows, counts = [], Counter()
    refs = {p.owner.id(): p.owner for p in rp.values()
            if p.owner.is_a("IfcFlowFitting") or p.owner.is_a("IfcFlowTerminal")}
    for host in sorted(refs.values(), key=lambda x: int(x.Tag)):
        counts["reference_fitting_or_terminal_owners_identity_bound"] += 1
        key = host.Tag
        r = {"native_owner": key, "reference_class": host.is_a(), "candidate_body_source": None}
        hosts = ctags.get(key, set())
        if len(hosts) != 1:
            r["status"] = "candidate_owner_missing_or_duplicate"
        else:
            e = candidate.by_id(next(iter(hosts)))
            r["candidate_class"] = e.is_a()
            if e.GlobalId != owners[key]["guid"]:
                r["status"] = "candidate_owner_native_guid_mismatch"
            else:
                r["candidate_body_source"] = body_source(e)
                r["candidate_bound_ports"] = sum(p.owner.id() == e.id() for p in cp.values())
                r["reference_bound_ports"] = sum(p.owner.id() == host.id() for p in rp.values())
                if not fr_state or bvh is None:
                    r["status"] = "body_distance_not_admitted"
                else:
                    try:
                        r.update(shape_metrics(e, host, bvh))
                        r["status"] = "sampled_cross_release_body_diagnostic"
                    except (ValueError, RuntimeError, subprocess.SubprocessError):
                        r["status"] = "body_mesh_or_distance_unavailable"
        counts[r["status"]] += 1
        rows.append(r)
    return rows, counts


def source_frame_metrics(path, network_path, source_hash, saved, owners, nkeys, site, cp, rp, admitted):
    data = json.loads(Path(path).read_text())
    need(data["source_sha256"] == source_hash and data["network_sha256"] == sha(network_path)
         and data["saved_release"] == data["layout_release"] == saved
         and data["status"] == "source_only_coordinate_witness", "native pose witness pin mismatch")
    seen, counts, rows = set(), Counter(), {"candidate": [], "reference": []}
    for item in data["rows"]:
        # Exact owner graph witness checked against original M14; symbol hash
        # identifies the independently decoded native drawing symbol.
        k = native_key({"element_id":item["element_id"],"connector_index":item["connector_index"]})
        need(k in nkeys and k not in seen and owners[k[0]]["class"]=="FamilyInstance"
             and owners[k[0]]["body_sha256"] == item["instance_body_sha256"]
             and len(item["symbol_body_sha256"]) == 64
             and isinstance(item["drawn_symbol_id"],str) and ID.fullmatch(item["drawn_symbol_id"]),
             "unproven native pose identity")
        seen.add(k)
        xyz = np.asarray(item["native_centre_internal_feet"],dtype=float)*FEET
        axis = np.asarray(item["native_outward_axis"],dtype=float)
        need(xyz.shape==axis.shape==(3,) and np.isfinite(xyz).all() and np.isfinite(axis).all()
             and abs(np.linalg.norm(axis)-1.)<=1e-6, "unproven native pose coordinates")
        world = site[:3,:3]@xyz+site[:3,3]
        z = site[:3,:3]@axis
        for side, ports in (("candidate",cp),("reference",rp)):
            p=ports.get(k)
            if not admitted or p is None or p.world is None:
                counts[side+"_unavailable"]+=1
                continue
            q=p.world[:3,2]
            outward=(-q if p.flow=="SINK" else q) if p.flow in ("SINK","SOURCE","SOURCEANDSINK") else None
            rows[side].append({"centre_error_m":dist(world,p.world[:3,3]),
                               "unsigned_axis_error":min(dist(q,z),dist(q,-z)),
                               "flow_normalized_outward_axis_error":dist(z,outward) if outward is not None else None})
    return {"native_pose_source_sha256":sha(path),"selected_family_owners":data["selected_family_owners"],
            "native_pose_witnesses":len(seen),"withheld_source":data["withheld"],
            "matched_frames_without_geometry_registration":admitted,
            "unavailable_ifc_pose":dict(counts),
            "limitations":"source connector frame of drawing symbol; placed IFC connection can deliberately use mating segment endpoint; no Qto/shape certification",
            **{side:{"centres":stats(r,"centre_error_m",CENTER_TOL),
                      "unsigned_axis":stats(r,"unsigned_axis_error",AXIS_TOL),
                      "flow_normalized_outward_axis":stats(r,"flow_normalized_outward_axis_error",AXIS_TOL)}
               for side,r in rows.items()}}


def omitted_endpoint_evidence(path, native, cp, rp):
    """Explicit omission census; diagnostics report states its reason, not native truth."""
    both_missing = native - set(cp) - set(rp)
    counts = Counter()
    reasons = defaultdict(set)
    if path is not None:
        d = json.loads(Path(path).read_text())
        for row in d.get("export_decisions", {}).get("entries", []):
            eid = str(row.get("element_id", ""))
            if eid in {k[0] for k in both_missing}:
                reasons[eid].add((str(row.get("stage")),str(row.get("reason"))))
    for owner in {k[0] for k in both_missing}:
        matches = reasons.get(owner,set())
        if len(matches) == 1:
            stage,reason = next(iter(matches))
            counts[stage+":"+reason] += 1
        else:
            counts["diagnostic_reason_missing_or_ambiguous"] += 1
    return {"native_physical_endpoints_absent_both_ifcs":len(both_missing),
            "native_owners_with_endpoints_absent_both_ifcs":len({x[0] for x in both_missing}),
            "candidate_only_native_physical_endpoints":len((set(cp)-set(rp))&native),
            "reference_only_native_physical_endpoints":len((set(rp)-set(cp))&native),
            "candidate_reported_omission_reasons_by_owner_count":dict(counts),
            "candidate_diagnostics_sha256":sha(path) if path is not None else None}


def audit(args):
    src_hash = pin(args.rvt, args.manifest)
    ref_hash = pin(args.reference, args.manifest)
    need(Path(args.rvt).stem == Path(args.reference).stem, "different RE1 fixture")
    native, owners, nkeys, nedges = native_report(args.network, src_hash)
    site = frame_witness(args.site, src_hash, native["saved_release"])
    cf, rf = ifcopenshell.open(str(args.candidate)), ifcopenshell.open(str(args.reference))
    need(cf.schema == "IFC4" and rf.schema == "IFC2X3", "unexpected candidate/reference schemas")
    ca, ra = frame(cf), frame(rf)
    fs = frame_status(ca, ra, site)
    cp, ccount, ctags = port_rows(cf, ca, owners)
    rp, rcount, _ = port_rows(rf, ra, owners)
    ce, cc = ifc_edges(cf, cp)
    re, rc = ifc_edges(rf, rp)
    matches = set(cp) & set(rp) & nkeys
    rows, unmatched = [], 0
    for k in sorted(matches):
        metrics = port_metrics(cp[k], rp[k])
        if metrics is None:
            unmatched += 1
            continue
        rows.append({"native_owner": k[0], "connector_index": k[1],
                     "candidate_class": cp[k].owner.is_a(), "reference_class": rp[k].owner.is_a(),
                     **metrics})
    # Mesh helper has a tested identity-frame/world-SI route; nonidentity WCS/site
    # held for independent triangulation normalization. Port frame metrics above
    # still report raw and site-local residuals without fitted registration.
    geom_ok = fs["source_frame_comparison_admitted"] and all(
        np.allclose(x, np.eye(4), atol=FRAME_TOL, rtol=0)
        for x in (ca.wcs, ra.wcs, ca.site, ra.site))
    br, bcount = body_rows(cf, rf, owners, cp, rp, ctags, geom_ok, args.bvh)
    groups = {}
    for label in sorted({r["reference_class"] for r in rows}):
        group = [r for r in rows if r["reference_class"] == label]
        groups[label] = {"ports": len(group), "flow_matches": sum(r["flow_matches"] for r in group),
            "world_centres": stats(group, "world_center_error_m", CENTER_TOL),
            "site_local_centres": stats(group, "site_local_center_error_m", CENTER_TOL),
            "declared_z": stats(group, "declared_z_difference", AXIS_TOL),
            "unsigned_axis_line": stats(group, "unsigned_z_line_difference", AXIS_TOL),
            "flow_normalized_axis": stats(group, "physical_axis_difference", AXIS_TOL)}
    bg = {}
    for label in sorted({r["candidate_body_source"] or "unknown" for r in br}):
        group = [r for r in br if (r["candidate_body_source"] or "unknown") == label]
        good = [r for r in group if r["status"] == "sampled_cross_release_body_diagnostic"]
        bg[label] = {"owners": len(group), "geometry_measured": len(good),
                     "extent_error_m": stats(good, "world_extent_endpoint_error_m", CENTER_TOL),
                     "candidate_to_reference_m": stats(good, "candidate_vertices_to_reference_surface_max_m", CENTER_TOL),
                     "reference_to_candidate_m": stats(good, "reference_vertices_to_candidate_surface_max_m", CENTER_TOL)}
    result = {"status": "cross_release_diagnostic_only", "source_rvt_sha256": src_hash,
              "reference_ifc_sha256": ref_hash, "candidate_ifc_sha256": sha(args.candidate),
              "native_network_sha256": sha(args.network), "native_site_sha256": sha(args.site),
              "saved_rvt_release": native["saved_release"], "native_selected_coverage": native["coverage"]["complete_selected_read"],
              "reference_ifc_application": rf.header.file_name.originating_system,
              "reference_ifc_description": list(rf.header.file_description.description),
              "reference_ifc_element_quantities": len(rf.by_type("IfcElementQuantity")),
              "same_save_reference_claimed": False, "standard_quantity_oracle": False,
              "geometry_accuracy_certified": False, "frame": fs,
              "native_physical_endpoints": len(nkeys), "native_reciprocal_connections":len(nedges),
              "candidate_ports": dict(ccount), "reference_ports": dict(rcount),
              "candidate_keys_in_native": len(set(cp) & nkeys), "reference_keys_in_native": len(set(rp)&nkeys),
              "candidate_port_keys_without_native_connector": len(set(cp)-nkeys),
              "reference_port_keys_without_native_connector": len(set(rp)-nkeys),
              "exact_native_port_matches_both": len(matches), "pose_unavailable_matches": unmatched,
              "world_centres": stats(rows, "world_center_error_m", CENTER_TOL),
              "site_local_centres": stats(rows, "site_local_center_error_m", CENTER_TOL),
              "declared_z": stats(rows, "declared_z_difference", AXIS_TOL),
              "unsigned_axis_line": stats(rows, "unsigned_z_line_difference", AXIS_TOL),
              "flow_normalized_axis": stats(rows, "physical_axis_difference", AXIS_TOL),
              "flow_matches": sum(r["flow_matches"] for r in rows),
              "port_results_by_reference_class": groups,
              "candidate_connections": {**cc, **edge_summary(ce,nedges,set(cp))},
              "reference_connections": {**rc, **edge_summary(re,nedges,set(rp))},
              "ifc_connection_pairs_in_both": len(ce & re),
              "matching_native_ifc_connection_pairs_in_both": len(ce & re & nedges),
              "only_candidate_ifc_connections": len(ce - re), "only_reference_ifc_connections": len(re-ce),
              "body_diagnostics": dict(bcount), "body_results_by_candidate_body_source": bg,
              "body_distance_kind": "all unique meshed vertices to opposite triangle surface, not continuous Hausdorff; coarse native IFC faceting can differ",
              "port_roll_comparison": "not measured; no symmetric cross-section or in-plane rotation assumed",
              "omission_evidence":omitted_endpoint_evidence(args.diagnostics,nkeys,cp,rp)}
    if args.native_frames is not None:
        result["independent_native_family_connector_pose"] = source_frame_metrics(
            args.native_frames,args.network,src_hash,native["saved_release"],owners,nkeys,site,cp,rp,fs["source_frame_comparison_admitted"])
    if args.details:
        result["local_port_rows"] = rows
        result["local_body_rows"] = br
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("rvt", "network", "site", "candidate", "reference", "manifest"):
        p.add_argument(k, type=Path)
    p.add_argument("--bvh", type=Path, help="compiled m13_surface_distance_bvh; diagnostic only")
    p.add_argument("--diagnostics",type=Path,help="candidate export-decision report for explicit omissions")
    p.add_argument("--native-frames",type=Path,help="independent source-only family symbol/instance pose witness")
    p.add_argument("--details", action="store_true", help="local owner IDs and per-row results, not public aggregates")
    args = p.parse_args()
    print(json.dumps(audit(args), indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
