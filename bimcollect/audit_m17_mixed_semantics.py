#!/usr/bin/env python3
"""Independent M17 semantic parity gate for the pinned public mixed WC review.

No geometry fitting, IFC rewriting or quantity promotion. Uses M12's complete
product/placement/relationship/Qto graph oracle, then additionally checks
style/material definitions and inverse bindings, and exact target review scope.
"""
import argparse
import collections
import functools
import gc
import json
import re
from pathlib import Path

import ifcopenshell

from audit_m12_faceted_lab import (
    PINS, REVIEW, digest, require, semantic, sha, scope_guid, snapshot, wrapped,
)

from audit_m11_faceted_surfaces import ROOT_SOURCE_SHA, FACET_OWNER_SHA, WITNESSES

TARGETS = frozenset(PINS["office"][2])
ANALYTIC_OWNER = {
    1414271: (1414255, "ca6af8ab66fd41c7582280e48750fb048f8e867a45ca5243081a2adc8af3b4ed"),
    2607843: (1415139, "0e21af07aea9263aada8c854ab17b8972957b7c9e12ccb2816d1e3faaa357e91"),
}
ARTIFACTS = ("takeoff.json", "colors.json")
SOURCE_FRAME_OFFSETS = {1414271: 4903394, 2607843: 4629254}


def visual_inventory(model):
    """Compare graph values instead of unstable STEP entity numbers.

    A styled-item hash includes its Item attachment, full Styles and Name.
    Material representations include the style and the actual represented
    material. Indexed color / texture maps and presentation layer membership
    likewise participate. Any visual association drift is a refusal, even on
    the reviewed bodies; no native color fidelity is inferred.
    """
    active = set()

    @functools.lru_cache(maxsize=None)
    def entity(i):
        require(i not in active, "cyclic forward visual IFC graph")
        active.add(i)
        try:
            e = model.by_id(i)
            return digest([e.is_a(), [value(v) for v in e]])
        finally:
            active.remove(i)

    def value(v):
        if isinstance(v, ifcopenshell.entity_instance):
            if not v.id():
                return ("typed", v.is_a(), value(v.wrappedValue))
            if v.is_a("IfcRoot"):
                # Relations use exact global identities, not the target body
                # representation. Material/type/association drift is checked.
                return ("root", v.is_a(), v.GlobalId)
            return ("entity", entity(v.id()))
        if isinstance(v, (list, tuple)):
            return [value(x) for x in v]
        return v

    groups = (
        "IfcMaterialDefinition",
        "IfcMaterialDefinitionRepresentation",
        "IfcPresentationStyle",
        "IfcStyledItem",
        "IfcIndexedColourMap",
        "IfcIndexedTextureMap",
        "IfcPresentationLayerAssignment",
        "IfcRelAssociatesMaterial",
    )
    out = {}
    for group in groups:
        # A deliberately pinned IFC4 converter oracle; unsupported schema or
        # missing class is an error instead of silently treating it as empty.
        instances = model.by_type(group)
        out[group] = collections.Counter(entity(e.id()) for e in instances)
    entity.cache_clear()
    return out


def compare_visual(before, after):
    require(before.keys() == after.keys(), "visual census classes differ")
    for k in before:
        require(before[k] == after[k], f"{k} visual/material graph changed")
    return {k: sum(v.values()) for k, v in before.items()}


def inspect_candidate(model, tags):
    """Require one direct, unshared open triangulated Body per selected root."""
    counts = {}
    for tag, guid in tags.items():
        e = model.by_guid(guid)
        require(e.is_a() == "IfcSanitaryTerminal" and str(e.Tag) == str(tag),
                "review owner class/Tag mismatch")
        require(not getattr(e, "IsDecomposedBy", ()) and not getattr(e, "IsNestedBy", ()),
                "review owner is a container")
        rep = e.Representation
        require(rep is not None, "missing candidate representation")
        bodies = [r for r in rep.Representations if r.RepresentationIdentifier == "Body"]
        require(len(bodies) == 1 and len(bodies[0].Items) == 1,
                "ambiguous review Body")
        body = bodies[0]
        face = body.Items[0]
        require(face.is_a("IfcTriangulatedFaceSet") and face.Closed is not True,
                "review Body not direct open triangles")
        require(not face.PnIndex and not face.Normals, "unverified normals/point remap")
        # All inverse graph owners are exact and direct. Reject mapped/shared
        # Items or shape representations, regardless of equal geometry.
        require(set(model.get_inverse(face)) == {body}, "shared or styled direct face set")
        require(set(model.get_inverse(body)) == {rep}, "shared/mapped Body representation")
        require(set(model.get_inverse(rep)) == {e}, "shared product definition shape")
        coords = face.Coordinates.CoordList
        tri = face.CoordIndex
        require(len(coords)>0 and len(tri)==976 and all(
            len(t)==3 and all(isinstance(i,int) and 1<=i<=len(coords) for i in t)
            for t in tri), "unexpected review triangle count/indices")
        counts[tag] = len(tri)
    return counts


def audit(source, before, after):
    require(sha(source) == PINS["office"][0], "source pin mismatch")
    baseline = before / "model.ifc"
    candidate = after / "model.ifc"
    a_hash, b_hash = sha(baseline), sha(candidate)
    require(a_hash != b_hash, "review output did not change")
    tags, changed, result = semantic(baseline, candidate, TARGETS, set())
    require(changed == set(tags.values()), "not all and only pinned review targets recovered")
    require(tags == WITNESSES, "pinned native GUID/Tag identity mismatch")
    # M12 compares all allowed Pset fields; additionally demand exact M17
    # policy text and one authored faceted carrier per reviewed mixed body.
    s = snapshot(candidate)
    for tag, guid in tags.items():
        props = s["review"][guid]
        require(wrapped(props.get("BodySource")) == REVIEW, "not mixed review source")
        require(wrapped(props.get("GeometryReviewPolicy")) ==
                "M17 pinned mixed native sanitary surface review only; not proven closed; no new quantities",
                "M17 review-only policy missing")
        require(wrapped(props.get("GeometryReviewNativeCarrierCount")) == 1,
                "unexpected reviewed carrier count")
        rows = str(wrapped(props.get("GeometryReviewNativeSourceOwners"))).split(";")
        owners = {}
        for row in rows:
            require(re.fullmatch(r"[1-9][0-9]*:[0-9a-f]{64}", row) is not None,
                    "invalid owner source evidence")
            key, h = row.split(":")
            require(int(key) not in owners, "duplicate owner evidence")
            owners[int(key)] = h
        aid, ahash = ANALYTIC_OWNER[tag]
        require(owners == {tag: ROOT_SOURCE_SHA[tag], 1414247: FACET_OWNER_SHA, aid: ahash},
                "pinned root/facet/analytic owner evidence mismatch")
        require(wrapped(props.get("GeometryReviewRequired")) is True and
                wrapped(props.get("ProfileResolved")) is False,
                "candidate asserts trusted profile")
    del s
    gc.collect()
    a = ifcopenshell.open(str(baseline))
    va = visual_inventory(a)
    del a
    gc.collect()
    b = ifcopenshell.open(str(candidate))
    require(b.schema == "IFC4", "unexpected candidate schema")
    vb = visual_inventory(b)
    tri = inspect_candidate(b, tags)
    del b
    gc.collect()
    exact = compare_visual(va, vb)
    art = {}
    for name in ARTIFACTS:
        x, y = sha(before / name), sha(after / name)
        require(x==y, name + " changed")
        art[name] = x
    result.update(positive_diagnostics(before/"diagnostics.json", after/"diagnostics.json"))
    result.update(
        pinned_source_sha256=PINS["office"][0], baseline_ifc_sha256=a_hash,
        candidate_ifc_sha256=b_hash, reviewed_bodies=len(tri),
        total_candidate_serialized_triangles=sum(tri.values()),
        style_material_graph_counts_exact=exact,
        direct_unique_body_count=len(tri), asserted_closed_body_count=0,
        byte_exact_sidecars=art,
        all_allowed_review_flags_exact=True, review_only=True, no_new_quantities=True,
        native_geometry_accuracy_certified=False,
    )
    return result


def positive_diagnostics(before, after):
    """Normalize only the independently verified V2 exact target deltas.

    The selected-frame reader provenance is removed for replaced geometry,
    not a changed placement (the product graph oracle independently requires
    exact placements). Every unrelated diagnostic byte-value stays equal.
    """
    x, y = json.loads(Path(before).read_text()), json.loads(Path(after).read_text())
    p = x["decoded"]["element_provenance"]
    for tag, offset in SOURCE_FRAME_OFFSETS.items():
        row = p["elements"][str(tag)]
        source = [{"reader":"selected_frame", "rule":"selected", "copies":1,
                   "stream":"Partitions/425", "offset":offset}]
        require(row.get("value_sources") == source, "unexpected target selected-frame provenance")
        del row["value_sources"]
    count = p["value_source_counts"]["selected_frame"]
    require(count == {"elements":885,"differ_from_frame":0}, "unexpected baseline frame census")
    count["elements"] -= 2
    e = x["exported"]
    sources = e["body_sources"]
    require(sources.get("partition_element_record_bbox")==349 and REVIEW not in sources,
            "unexpected baseline body-source census")
    sources["partition_element_record_bbox"] -= 2
    sources[REVIEW] = 2
    require(e["bounding_box_bodies"]==69, "unexpected prior box count")
    e["bounding_box_bodies"] -= 2
    refusals = e["saved_mesh_refusals"]
    require(refusals.get("partial: unsupported faceted topology")==2,
            "unexpected baseline native leaflet refusal count")
    del refusals["partial: unsupported faceted topology"]
    d = x["export_decisions"]
    names = {"body_is_record_box": (69,"partition_element_record_bbox"),
             "saved_mesh_not_used": (76,"partial: unsupported faceted topology")}
    for reason,(total,_) in names.items():
        summary=d["reasons"][reason]
        require(summary == {"stage":"body_left_as_box","total":total,"recorded":total,"dropped":0},
                "unexpected baseline decision summary")
        summary["total"] -= 2
        summary["recorded"] -= 2
    found = set()
    retained = []
    for row in d["entries"]:
        rid, reason = row.get("element_id"), row.get("reason")
        if rid in TARGETS and reason in names and row.get("stage")=="body_left_as_box":
            expected = {"stage":"body_left_as_box","reason":reason,"element_id":rid,
                        "class":"IFCSANITARYTERMINAL","stream":"Partitions/425",
                        "offset":SOURCE_FRAME_OFFSETS[rid],"detail":names[reason][1]}
            require(row == expected and (rid,reason) not in found,
                    "unexpected or duplicate target decision")
            found.add((rid,reason))
        else:
            retained.append(row)
    require(found == {(rid,reason) for rid in TARGETS for reason in names},
            "missing expected target review decision")
    d["entries"] = retained
    require(x == y, "diagnostic drift outside exact two-target review proof")
    return {"exact_two_target_diagnostic_delta_only": True,
            "box_bodies_before":69,"box_bodies_after":67,
            "selected_frame_source_entries_removed":2,"target_body_decisions_removed":4}


def refusal_diagnostics(before, after):
    """V1 failed-closed result must change exactly two refusal reasons."""
    x, y = json.loads(Path(before).read_text()), json.loads(Path(after).read_text())
    require(x.keys() == y.keys(), "diagnostics top-level keys changed")
    require(all(x[k] == y[k] for k in x if k not in ("exported", "export_decisions")),
            "unrelated V1 diagnostic changed")
    ex, ey = x["exported"], y["exported"]
    require(ex.keys() == ey.keys() and all(ex[k] == ey[k] for k in ex if k != "saved_mesh_refusals"),
            "unrelated V1 exported diagnostic changed")
    rb, ra = collections.Counter(ex["saved_mesh_refusals"]), collections.Counter(ey["saved_mesh_refusals"])
    require(rb-ra == {"partial: unsupported faceted topology": 2}
            and ra-rb == {"review faceted gate refused": 2}, "unexpected V1 refusal census")
    db, da = x["export_decisions"], y["export_decisions"]
    require(db.keys() == da.keys() and all(db[k] == da[k] for k in db if k != "entries")
            and len(db["entries"]) == len(da["entries"]), "V1 decision log structure changed")
    changed = set()
    for p, q in zip(db["entries"], da["entries"]):
        if p == q:
            continue
        require(p.keys() == q.keys() and all(p[k] == q[k] for k in p if k != "detail")
                and p["element_id"] in TARGETS and p["element_id"] not in changed
                and p["class"] == "IFCSANITARYTERMINAL" and p["stage"] == "body_left_as_box"
                and p["reason"] == "saved_mesh_not_used"
                and p["detail"] == "partial: unsupported faceted topology"
                and q["detail"] == "review faceted gate refused", "unexpected V1 decision change")
        changed.add(p["element_id"])
    require(changed == TARGETS, "missing V1 refusal decision")
    return {"only_two_exact_refusal_diagnostic_reasons_changed": True}


def audit_refusal(source, before, after):
    """Actual first narrow V1 guard refused both owners; no body may change."""
    require(sha(source) == PINS["office"][0], "source pin mismatch")
    x, y = snapshot(before / "model.ifc"), snapshot(after / "model.ifc")
    require(scope_guid(x, TARGETS) == WITNESSES, "pinned native GUID/Tag identity mismatch")
    require(x["products"] == y["products"], "product/placement/representation drift")
    for key in ("qs", "allqs", "types", "relations", "context"):
        require(x[key] == y[key], key + " drift")
    changed = {k for k in x["ps"].keys() | y["ps"].keys() if x["ps"].get(k) != y["ps"].get(k)}
    require(changed == {(g, "IfcPropertySet", "RvtElementRecordGeometry")
                        for g in WITNESSES.values()}, "unexpected V1 Pset change")
    for g in WITNESSES.values():
        a, b = x["review"][g], y["review"][g]
        diff = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
        require(diff == {"SavedMeshRefusal"}, "non-refusal target Pset changed")
        require(wrapped(a["BodySource"]) == wrapped(b["BodySource"]) == "partition_element_record_bbox"
                and wrapped(a["SavedMeshRefusal"]) == "partial: unsupported faceted topology"
                and wrapped(b["SavedMeshRefusal"]) == "review faceted gate refused",
                "V1 box/refusal source mismatch")
    result = {"actual_geometry_changes": 0, "exact_product_placement_representation_count": len(x["products"]),
              "exact_qto_associations": len(x["qs"]), "all_quantity_sets_exact": True,
              "all_relationships_types_units_context_exact": True,
              "only_two_target_refusal_psets_changed": True}
    del x, y
    gc.collect()
    f = ifcopenshell.open(str(before / "model.ifc"))
    va = visual_inventory(f)
    del f
    gc.collect()
    f = ifcopenshell.open(str(after / "model.ifc"))
    vb = visual_inventory(f)
    del f
    gc.collect()
    result["exact_visual_graph_counts"] = compare_visual(va, vb)
    for name in ARTIFACTS:
        require(sha(before/name) == sha(after/name), name + " drift")
    result["exact_takeoff_colors"] = True
    result["baseline_ifc_sha256"] = sha(before/"model.ifc")
    result["v1_ifc_sha256"] = sha(after/"model.ifc")
    result.update(refusal_diagnostics(before/"diagnostics.json", after/"diagnostics.json"))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("baseline_dir", type=Path)
    p.add_argument("candidate_dir", type=Path)
    p.add_argument("--expect-refused-v1", action="store_true",
                   help="verify first exact fail-closed laboratory guard, not positive recovery")
    a = p.parse_args()
    fn = audit_refusal if a.expect_refused_v1 else audit
    print(json.dumps(fn(a.source, a.baseline_dir, a.candidate_dir),
                     indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
