#!/usr/bin/env python3
"""Validate an RVT color sidecar and, optionally, compare with matching IFC.

Report-only validation and unchanged-artifact hashing use the standard library.
For IFC comparisons, install the repository's pinned IfcOpenShell 0.9.0.post1.

The native material catalog is compared only on unique, exact case-sensitive
material names on both sides. An explicit IFC material-definition representation
is stronger evidence than a similarly named surface style. Name-only styles are
reported separately as candidates; they never count as confirmed matches.
A missing transparency does not mean zero. View overrides are not verified.

Examples:
    python bimcollect/verify_colors.py colors.json
    python bimcollect/verify_colors.py colors.json --reference-ifc reference.ifc \
      --candidate-ifc candidate/model.ifc --baseline-dir baseline --candidate-dir candidate

All inputs stay local. Output contains aggregate counts and hashes, not model
material names or element identifiers.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path


MATCH_RGB = "unique_exact_name_rgb"
MATCH_RGBA = "unique_exact_name_rgb_and_transparency"
MATCHED = {MATCH_RGB, MATCH_RGBA}
MATCH_STATES = MATCHED | {"ambiguous", "unmatched", "insufficient_evidence"}
SOURCES = {"native_material_record_match", "decoded_model_material",
           "decoded_layer_material", "unknown"}
ROLES = {"element", "layer", "profile", "constituent", "display_layer",
         "saved_mesh_part"}
CATALOG_ALPHA_TOLERANCE = 1e-6
IFC_ALPHA_TOLERANCE = 5e-4
RGB_ROUNDING_TOLERANCE = 0.500001  # half of one 8-bit sRGB step


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def required(row, key, label):
    ensure(isinstance(row, dict) and key in row, f"{label}: missing {key}")
    return row[key]


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def finite_unit(value, label):
    ensure(value is None or (is_number(value) and 0 <= value <= 1),
           f"{label}: expected null or finite [0,1]")
    return value


def nonnegative_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def indexed_list(report, key, index):
    rows = required(report, key, "report")
    ensure(isinstance(rows, list), f"{key}: expected array")
    mapping = {}
    for row in rows:
        i = required(row, index, key)
        ensure(nonnegative_int(i), f"{key}.{index}: invalid integer")
        ensure(i not in mapping, f"{key}.{index}: duplicate integer {i}")
        mapping[i] = row
    ensure(list(mapping) == sorted(mapping), f"{key}: non-deterministic index order")
    return mapping


def validate_display_fields(row, label):
    rgb = required(row, "srgb", label)
    hex_color = required(row, "hex", label)
    if rgb is None:
        ensure(hex_color is None, f"{label}: HEX without RGB")
    else:
        ensure(isinstance(rgb, list) and len(rgb) == 3
               and all(nonnegative_int(x) and x <= 255 for x in rgb),
               f"{label}: invalid sRGB bytes")
        expected = "#" + "".join(f"{x:02X}" for x in rgb)
        ensure(hex_color == expected, f"{label}: HEX/RGB mismatch")
    transparency = finite_unit(required(row, "transparency", label), label + ".transparency")
    opacity = finite_unit(required(row, "opacity", label), label + ".opacity")
    ensure((transparency is None) == (opacity is None),
           f"{label}: opacity must not be invented for unknown transparency")
    if transparency is not None:
        ensure(math.isclose(opacity, 1 - transparency, rel_tol=0, abs_tol=CATALOG_ALPHA_TOLERANCE),
               f"{label}: opacity is not 1 - transparency")


def validate_native_match(row, native, by_name, label):
    validate_display_fields(row, label)
    name = required(row, "name", label)
    ensure(name is None or isinstance(name, str), f"{label}: invalid material name")
    state = required(row, "native_match", label)
    ensure(state in MATCH_STATES, f"{label}: unsupported native_match {state}")
    native_id = required(row, "native_material_id", label)
    colour_source = required(row, "color_source", label)
    alpha_source = required(row, "alpha_source", label)
    ensure(colour_source in SOURCES, f"{label}: unsupported color_source {colour_source}")
    ensure(alpha_source in SOURCES, f"{label}: unsupported alpha_source {alpha_source}")
    # A generated display palette must not leak into the native evidence.
    ensure((row["srgb"] is None) == (colour_source == "unknown"),
           f"{label}: RGB and color_source disagree")
    ensure((row["transparency"] is None) == (alpha_source == "unknown"),
           f"{label}: alpha and alpha_source disagree")
    shininess = required(row, "shininess", label)
    ensure(shininess is None or nonnegative_int(shininess), f"{label}: invalid shininess")
    eligible = []
    if name and row["srgb"] is not None:
        eligible = [n for n in by_name.get(name, ()) if n["srgb"] == row["srgb"]
                    and (row["transparency"] is None or
                         (n["transparency"] is not None
                          and abs(n["transparency"] - row["transparency"])
                          <= CATALOG_ALPHA_TOLERANCE))]
    expected_state = (
        "insufficient_evidence" if not name or row["srgb"] is None else
        "unmatched" if not eligible else "ambiguous" if len(eligible) > 1 else
        MATCH_RGB if row["transparency"] is None else MATCH_RGBA
    )
    ensure(state == expected_state, f"{label}: native matching state contradicts catalog")
    if state not in MATCHED:
        ensure(shininess is None, f"{label}: unproven native shininess")
        ensure(native_id is None, f"{label}: unproven native id")
        ensure(colour_source != "native_material_record_match"
               and alpha_source != "native_material_record_match",
               f"{label}: unproven native provenance")
        return
    ensure(nonnegative_int(native_id) and native_id in native, f"{label}: invalid native material id")
    ensure(shininess == native[native_id]["shininess"], f"{label}: native shininess mismatch")
    ensure(colour_source == "native_material_record_match",
           f"{label}: exact match must identify its provenance")
    ensure(name == native[native_id]["name"] and row["srgb"] is not None
           and row["srgb"] == native[native_id]["srgb"],
           f"{label}: native id evidence contradicts catalog")
    matches = [n for n in by_name[name] if n["srgb"] == row["srgb"]]
    if state == MATCH_RGBA:
        alpha = row["transparency"]
        ensure(alpha is not None, f"{label}: RGBA match without alpha")
        matches = [n for n in matches if n["transparency"] is not None
                   and abs(n["transparency"] - alpha) <= CATALOG_ALPHA_TOLERANCE]
        ensure(alpha_source == "native_material_record_match",
               f"{label}: exact transparency lacks native provenance")
    else:
        ensure(row["transparency"] is None,
               f"{label}: RGB-only match must not silently claim transparency")
        ensure(alpha_source == "unknown", f"{label}: RGB-only alpha source")
    ensure(len(matches) == 1 and matches[0]["element_id"] == native_id,
           f"{label}: native id is not unique by claimed match rule")


def validate_report(report):
    ensure(required(report, "schema_version", "report") == 1, "unsupported schema version")
    ensure(required(report, "scope", "report") == "native_material_and_decoded_geometry_assignments",
           "unsupported report scope")
    native = indexed_list(report, "native_materials", "element_id")
    status = required(report, "native_catalog_status", "report")
    expected_status = "records_recovered_completeness_unknown" if native else "empty_or_unavailable"
    ensure(status == expected_status, "native catalog status contradicts material count")
    ensure(isinstance(required(report, "limitations", "report"), str), "invalid report limitations")
    by_name = defaultdict(list)
    for i, row in native.items():
        label = f"native_materials[{i}]"
        validate_display_fields(row, label)
        name = required(row, "name", label)
        ensure(isinstance(name, str) and name, f"{label}: invalid name")
        shininess = required(row, "shininess", label)
        ensure(shininess is None or nonnegative_int(shininess), f"{label}: invalid shininess")
        by_name[name].append(row)

    model = indexed_list(report, "model_materials", "material_index")
    ensure(list(model) == list(range(len(model))), "model_materials: non-contiguous material indices")
    for i, row in model.items():
        validate_native_match(row, native, by_name, f"model_materials[{i}]")

    elements = indexed_list(report, "elements", "entity_index")
    seen_guid = set()
    row_counts, assignment_counts, roles = Counter(), Counter(), Counter()
    mesh_parts, colored_mesh_parts, mesh_elements = 0, 0, 0
    for i, element in elements.items():
        label = f"elements[{i}]"
        tag = required(element, "element_id", label)
        ensure(tag is None or isinstance(tag, str), f"{label}: invalid Revit Tag")
        guid = required(element, "ifc_global_id", label)
        ensure(guid is None or (isinstance(guid, str) and len(guid) == 22),
               f"{label}: invalid IFC GlobalId")
        if guid is not None:
            ensure(guid not in seen_guid, f"{label}: duplicate IFC GlobalId")
            seen_guid.add(guid)
        klass = required(element, "ifc_class", label)
        ensure(isinstance(klass, str) and klass.upper().startswith("IFC")
               and klass.upper() != "IFCOPENINGELEMENT", f"{label}: invalid IFC class")
        ensure(required(element, "ifc_global_id_source", label) in {"revit", "exporter_generated"},
               f"{label}: invalid IFC GlobalId source")
        assignments = required(element, "material_assignments", label)
        ensure(isinstance(assignments, list), f"{label}: invalid assignments")
        row_counts["elements"] += 1
        row_counts["with_assignments"] += bool(assignments)
        row_counts["with_srgb"] += any(a.get("srgb") is not None for a in assignments)
        row_counts["with_native_material_match"] += any(a.get("native_material_id") is not None for a in assignments)
        mesh_elements += any(a.get("role") == "saved_mesh_part" for a in assignments)
        next_order = Counter()
        expected_triangle_start = 0
        for j, item in enumerate(assignments):
            field = f"{label}.material_assignments[{j}]"
            validate_native_match(item, native, by_name, field)
            role = required(item, "role", field)
            ensure(role in ROLES, f"{field}: unknown role {role}")
            order = required(item, "order", field)
            ensure(nonnegative_int(order) and order == next_order[role],
                   f"{field}: invalid or noncontiguous role-local order")
            next_order[role] += 1
            index = required(item, "material_index", field)
            if index is not None:
                ensure(nonnegative_int(index) and index in model,
                       f"{field}: unknown model material index")
                # An explicit model-material reference resolves to precisely the
                # same evidence. Display-layer evidence may be independently decoded.
                if role != "display_layer":
                    for key in ("name", "srgb", "hex", "transparency", "opacity",
                                "shininess", "native_material_id", "native_match", "color_source", "alpha_source"):
                        ensure(item[key] == model[index][key],
                               f"{field}: {key} contradicts referenced model material")
            source = required(item, "assignment_source", field)
            sources_by_role = {
                "element": {"model_element_material_reference"},
                "layer": {"model_layer_set_material_reference"},
                "profile": {"model_profile_set_material_reference"},
                "constituent": {"model_constituent_set_material_reference"},
                "display_layer": {"decoded_layer_shading_band"},
                "saved_mesh_part": {"saved_mesh_render_style_material_reference",
                                    "saved_mesh_style_unresolved_or_element_fallback"},
            }
            ensure(source in sources_by_role[role], f"{field}: invalid assignment source")
            label_value = required(item, "label", field)
            ensure(label_value is None or isinstance(label_value, str), f"{field}: invalid label")
            if role == "display_layer":
                ensure(index is None, f"{field}: layer band cannot claim model material index")
            elif index is None:
                ensure(item["srgb"] is None and item["transparency"] is None,
                       f"{field}: unresolved material reference claims known color or alpha")
            if source == "saved_mesh_style_unresolved_or_element_fallback":
                ensure(index is None, f"{field}: unresolved style has model material index")
            width = required(item, "width_m", field)
            ensure(width is None or (is_number(width) and width >= 0),
                   f"{field}: invalid width")
            start, count = required(item, "triangle_start", field), required(item, "triangle_count", field)
            if role == "saved_mesh_part":
                ensure(nonnegative_int(start) and nonnegative_int(count)
                       and start == expected_triangle_start,
                       f"{field}: invalid or noncontiguous saved mesh triangle range")
                expected_triangle_start += count
                mesh_parts += 1
                colored_mesh_parts += item["srgb"] is not None
            else:
                ensure(start is None and count is None, f"{field}: triangle range outside saved mesh part")
            assignment_counts["assignments"] += 1
            assignment_counts["with_srgb"] += item["srgb"] is not None
            assignment_counts["with_native_material_match"] += item["native_material_id"] is not None
            assignment_counts["unknown_rgb"] += item["srgb"] is None
            roles[role] += 1

    coverage = required(report, "coverage", "report")
    ensure(isinstance(coverage, dict), "coverage: expected object")
    expected_coverage = {
        "native_materials": len(native),
        "native_materials_with_color": sum(n["srgb"] is not None for n in native.values()),
        "model_materials": len(model),
        "model_materials_with_color": sum(n["srgb"] is not None for n in model.values()),
        "model_materials_with_native_match": sum(n["native_material_id"] is not None for n in model.values()),
        "elements": len(elements),
        "elements_with_color": row_counts["with_srgb"],
        "elements_with_native_match": row_counts["with_native_material_match"],
        "elements_with_saved_mesh_parts": mesh_elements,
        "saved_mesh_parts": mesh_parts,
        "saved_mesh_parts_with_color": colored_mesh_parts,
    }
    ensure(coverage == expected_coverage, "reported coverage disagrees with independently counted rows")
    return native, model, elements, {
        "native_materials": len(native),
        "native_materials_with_srgb": sum(n["srgb"] is not None for n in native.values()),
        "native_materials_with_transparency": sum(n["transparency"] is not None for n in native.values()),
        "duplicate_native_material_names": sum(len(n) > 1 for n in by_name.values()),
        "model_materials": len(model),
        "model_material_matches": dict(Counter(n["native_match"] for n in model.values())),
        "elements": dict(row_counts),
        "material_assignments": dict(assignment_counts),
        "assignment_roles": dict(roles),
    }


def checked_style(item):
    """Return an actual IFC surface-style shading tuple, not style.Name."""
    if not item.is_a("IfcSurfaceStyleShading") and not item.is_a("IfcSurfaceStyleRendering"):
        return None
    colour = getattr(item, "SurfaceColour", None)
    if colour is None:
        return None
    rgb = (colour.Red, colour.Green, colour.Blue)
    transparency = getattr(item, "Transparency", None)
    if not all(is_number(x) and 0 <= x <= 1 for x in rgb):
        return None
    if transparency is not None and not (is_number(transparency) and 0 <= transparency <= 1):
        return None
    return rgb, transparency


def surface_styles(assignments):
    """Follow IFC's two style assignment forms (IFC2X3 and IFC4)."""
    for assignment in assignments or ():
        styles = [assignment] if assignment.is_a("IfcSurfaceStyle") else (
            getattr(assignment, "Styles", ()) if assignment.is_a("IfcPresentationStyleAssignment") else ())
        for style in styles or ():
            if not style.is_a("IfcSurfaceStyle"):
                continue
            for component in style.Styles or ():
                shading = checked_style(component)
                if shading is not None:
                    yield shading


def explicit_material_styles(material):
    values = set()
    for definition in getattr(material, "HasRepresentation", ()) or ():
        if not definition.is_a("IfcMaterialDefinitionRepresentation"):
            continue
        if getattr(definition, "RepresentedMaterial", None) != material:
            continue
        for representation in definition.Representations or ():
            for item in representation.Items or ():
                if item.is_a("IfcStyledItem"):
                    values.update(surface_styles(item.Styles))
    return values


def named_styles(assignments):
    """Yield names from actual style entities, not from StyledItem labels."""
    for assignment in assignments or ():
        styles = [assignment] if assignment.is_a("IfcSurfaceStyle") else (
            getattr(assignment, "Styles", ()) if assignment.is_a("IfcPresentationStyleAssignment") else ())
        for style in styles or ():
            if not style.is_a("IfcSurfaceStyle") or not style.Name:
                continue
            for component in style.Styles or ():
                shading = checked_style(component)
                if shading is not None:
                    yield style.Name, shading


def linked_body_styles(reference):
    """Candidate material styles supported by an actual single-material element.

    Follow direct body styles and their mapped source/boolean operands. Do not
    infer per-face native IDs or inspect every shell/mesh triangle; an absent
    link means this bounded traversal found no evidence, not that no style
    exists. A style attached to a body may still be appearance/paint evidence,
    so this is weaker than a material-definition representation.
    """
    import ifcopenshell.util.element as eu
    links = defaultdict(set)

    # Cache only completed top-level traversals. Recursive cycles are refused
    # via a path set, and the depth cap keeps malformed nested maps bounded.
    memo = {}
    def walk(item, visited, depth):
        if item is None or depth > 12 or item.id() in visited:
            return set()
        seen = visited | {item.id()}
        out = set()
        for styled in getattr(item, "StyledByItem", ()) or ():
            out.update(named_styles(styled.Styles))
        if item.is_a("IfcMappedItem"):
            for sub in item.MappingSource.MappedRepresentation.Items or ():
                out.update(walk(sub, seen, depth + 1))
        elif item.is_a("IfcBooleanResult"):
            # A cutter is not the host material. Only the first operand
            # contributes candidate appearance evidence.
            out.update(walk(item.FirstOperand, seen, depth + 1))
        return out

    for element in reference.by_type("IfcProduct"):
        rep = getattr(element, "Representation", None)
        if rep is None or element.is_a("IfcOpeningElement"):
            continue
        materials = ifc_material_names(eu.get_material(element, should_skip_usage=True))
        if len(materials) != 1:
            continue
        name, = materials
        for body in rep.Representations or ():
            if body.RepresentationIdentifier not in ("Body", "Facetation"):
                continue
            for item in body.Items or ():
                if item.id() not in memo:
                    memo[item.id()] = walk(item, set(), 0)
                for style_name, shading in memo[item.id()]:
                    if style_name == name:
                        links[name].add(shading)
    return links


def compare_native_ifc(native, reference):
    """Compare catalog records to the native IFC's *material* representations."""
    source = defaultdict(list)
    target = defaultdict(list)
    named_styles = defaultdict(set)
    for m in native.values():
        source[m["name"]].append(m)
    for m in reference.by_type("IfcMaterial"):
        target[m.Name].append(m)
    for style in reference.by_type("IfcSurfaceStyle"):
        if style.Name:
            named_styles[style.Name].update(surface_styles([style]))
    counts, candidates, linked_candidates = Counter(), Counter(), Counter()
    links = linked_body_styles(reference)

    def compare(counts, native_row, styles):
        ensure(len(styles) == 1, "internal: style must be unique")
        (rgb, transparency), = styles
        nrgb = native_row["srgb"]
        if nrgb is None:
            counts["native_rgb_missing"] += 1
        else:
            counts["rgb_comparable"] += 1
            same_rgb = all(abs(a - b * 255) <= RGB_ROUNDING_TOLERANCE for a, b in zip(nrgb, rgb))
            counts["rgb_match" if same_rgb else "rgb_mismatch"] += 1
        ntrans = native_row["transparency"]
        if transparency is None:
            counts["ifc_transparency_missing"] += 1
        if ntrans is None:
            counts["native_transparency_missing"] += 1
        if transparency is not None and ntrans is not None:
            counts["transparency_comparable"] += 1
            same_alpha = abs(ntrans - transparency) <= IFC_ALPHA_TOLERANCE
            counts["transparency_match" if same_alpha else "transparency_mismatch"] += 1
            if nrgb is not None:
                counts["rgb_and_transparency_comparable"] += 1
                counts["rgb_and_transparency_match" if same_rgb and same_alpha
                       else "rgb_or_transparency_mismatch"] += 1

    for name, native_rows in source.items():
        counts["native_names"] += 1
        if len(native_rows) != 1:
            counts["native_name_ambiguous"] += 1
            continue
        reference_materials = target.get(name, ())
        if len(reference_materials) != 1:
            counts["reference_name_ambiguous" if reference_materials else "reference_material_missing"] += 1
            continue
        counts["unique_exact_name_pairs"] += 1
        styles = explicit_material_styles(reference_materials[0])
        if len(styles) == 1:
            counts["explicit_material_style_unique"] += 1
            compare(counts, native_rows[0], styles)
        elif len(styles) > 1:
            counts["explicit_material_style_ambiguous"] += 1
        else:
            counts["explicit_material_style_missing"] += 1
            if len(links[name]) == 1:
                linked_candidates["unique_linked_body_style_candidates"] += 1
                compare(linked_candidates, native_rows[0], links[name])
            elif links[name]:
                linked_candidates["ambiguous_linked_body_style"] += 1
            else:
                linked_candidates["linked_body_style_missing"] += 1
            if len(named_styles[name]) == 1:
                candidates["unique_named_style_candidates"] += 1
                compare(candidates, native_rows[0], named_styles[name])
            elif named_styles[name]:
                candidates["ambiguous_named_style"] += 1
            else:
                candidates["named_style_missing"] += 1
    counts["reference_material_names"] = len(target)
    counts["reference_material_entities"] = sum(len(x) for x in target.values())
    counts["reference_material_names_missing_in_native"] = len(set(target) - set(source))
    return {
        "explicit_relationship_matches": dict(counts),
        "linked_single_material_body_style_review_candidates": dict(linked_candidates),
        "name_only_review_candidates": dict(candidates),
        "rgb_tolerance_in_8bit_steps": RGB_ROUNDING_TOLERANCE,
        "transparency_absolute_tolerance": IFC_ALPHA_TOLERANCE,
    }


def product_by_guid(model):
    rows = defaultdict(list)
    for element in model.by_type("IfcProduct"):
        if not element.is_a("IfcOpeningElement"):
            rows[element.GlobalId].append(element)
    return rows


def ifc_material_names(material):
    if material is None:
        return set()
    if material.is_a("IfcMaterial"):
        materials = [material]
    elif material.is_a("IfcMaterialLayerSet"):
        materials = [layer.Material for layer in material.MaterialLayers or ()]
    elif material.is_a("IfcMaterialConstituentSet"):
        materials = [part.Material for part in material.MaterialConstituents or ()]
    elif material.is_a("IfcMaterialProfileSet"):
        materials = [part.Material for part in material.MaterialProfiles or ()]
    elif material.is_a("IfcMaterialList"):
        materials = material.Materials or ()
    else:
        return set()
    return {m.Name for m in materials if m is not None and m.Name is not None}


def compare_elements(elements, model, *, strict):
    import ifcopenshell.util.element as eu
    by_guid = product_by_guid(model)
    counts = Counter()
    for row in elements.values():
        guid = row["ifc_global_id"]
        if guid is None:
            counts["report_guid_missing"] += 1
            continue
        matches = by_guid[guid]
        if len(matches) != 1:
            counts["guid_ambiguous" if matches else "guid_missing"] += 1
            ensure(not strict, "candidate IFC does not uniquely contain report GUID")
            continue
        element = matches[0]
        if element.is_a().upper() != row["ifc_class"].upper():
            counts["class_mismatch"] += 1
            ensure(not strict, "candidate IFC class differs from report")
            continue
        if hasattr(element, "Tag") and element.Tag != row["element_id"]:
            counts["tag_mismatch"] += 1
            ensure(not strict, "candidate IFC Tag differs from report")
            continue
        counts["same_guid_class_and_tag"] += 1
        expected = ifc_material_names(eu.get_material(element, should_skip_usage=True))
        if not expected:
            counts["ifc_no_material_assignment"] += 1
            continue
        # The color report includes observations that can be richer than IFC's
        # chosen material association; compare only the set of associated names
        # and keep this as coverage evidence, not per-face or identity proof.
        names_by_role = defaultdict(set)
        for item in row["material_assignments"]:
            if item["name"] and item["role"] in {"element", "profile", "layer", "constituent"}:
                names_by_role[item["role"]].add(item["name"])
        actual = next((names_by_role[r] for r in ("profile", "layer", "constituent", "element")
                       if names_by_role[r]), set())
        counts["ifc_material_assignment_present"] += 1
        if actual == expected:
            counts["same_material_name_set"] += 1
        elif not actual:
            counts["report_assignment_missing"] += 1
        else:
            counts["different_material_name_set"] += 1
    return dict(counts)


def file_digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_artifacts(pairs):
    rows = []
    for baseline, candidate in pairs:
        bh, ch = file_digest(baseline), file_digest(candidate)
        ensure(bh == ch, f"artifact hash changed: {Path(candidate).name}")
        rows.append({"artifact": Path(candidate).name, "sha256": ch, "byte_identical": True})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report", type=Path)
    ap.add_argument("--reference-ifc", type=Path)
    ap.add_argument("--candidate-ifc", type=Path)
    ap.add_argument("--baseline-dir", type=Path)
    ap.add_argument("--candidate-dir", type=Path)
    ap.add_argument("--compare-artifact", action="append", nargs=2, default=[], type=Path,
                    metavar=("BASELINE", "CANDIDATE"))
    ap.add_argument("--fail-on-reference-color-mismatch", action="store_true",
                    help="fail on any comparable explicit-relationship RGB/transparency mismatch")
    args = ap.parse_args()
    if bool(args.baseline_dir) != bool(args.candidate_dir):
        ap.error("provide both --baseline-dir and --candidate-dir")
    pairs = list(args.compare_artifact)
    if args.baseline_dir:
        pairs.extend((args.baseline_dir / name, args.candidate_dir / name)
                     for name in ("model.ifc", "diagnostics.json", "takeoff.json"))
    with args.report.open(encoding="utf-8") as f:
        report = json.load(f)
    native, model, elements, result = validate_report(report)
    result["unchanged_artifacts"] = verify_artifacts(pairs)
    if args.candidate_ifc or args.reference_ifc:
        try:
            import ifcopenshell
        except ImportError as exc:
            raise SystemExit("IFC comparison requires IfcOpenShell 0.9.0.post1") from exc
        if args.candidate_ifc:
            candidate = ifcopenshell.open(str(args.candidate_ifc))
            result["candidate_ifc_element_check"] = compare_elements(elements, candidate, strict=True)
        if args.reference_ifc:
            reference = ifcopenshell.open(str(args.reference_ifc))
            comparison = compare_native_ifc(native, reference)
            result["reference_ifc_material_check"] = comparison
            result["reference_ifc_element_check"] = compare_elements(elements, reference, strict=False)
            if args.fail_on_reference_color_mismatch:
                checks = comparison["explicit_relationship_matches"]
                ensure(not checks.get("rgb_mismatch") and not checks.get("transparency_mismatch"),
                       "comparable reference material color or alpha differs")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
