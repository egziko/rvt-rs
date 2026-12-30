# M17 mixed sanitary visual review: independent IFC semantic gate

This read-only gate intentionally compares the exact pinned Nordic office RVT
against the converter with the opt-in review disabled and enabled under the
same ordinary export options (no measured quantity recovery). The public
source file SHA-256 is pinned. It does not establish geometric or material
fidelity to Revit, solid closure, or estimating acceptance.

```sh
python bimcollect/audit_m17_mixed_semantics.py "$SOURCE_RVT" "$BASELINE_DIR" "$CANDIDATE_DIR"
python -m unittest discover -s bimcollect -p test_audit_m17_mixed_semantics.py
```

- Reuse M12's canonical forward IFC graph oracle: exact complete product
  root identities, metadata and placements; unchanged representations outside
  the two selected sanitary products; all quantity set entities and
  associations, explicit relationships, type objects, units and project context.
- Require the exact M11 public GUID/Tag identities and native root/shared faceted/per-occurrence analytic
  graph hashes on both review property sets, one authored faceted carrier,
  a false `ProfileResolved` and explicit `GeometryReviewRequired`.
- Require unique, direct, non-container and non-mapped tessellated Body
  ownership. No declared closed body, point remapping or unsupported normals
  are permitted. Exactly 976 serialized triangles per review body are required on these
  pinned two placements. This is not the geometric kernel tessellation
  count or a general native source facet-count guarantee.
- Independently fingerprint all material definitions, material definition
  representations (including their inverse-style attachment), presentation
  style definitions, styled item destinations, per-face color/texture map
  references, presentation layer membership, and material associations.
  Compare canonical values and bindings, not transient STEP IDs. Refuse
  any changed visual/material graph, even on the reviewed bodies.
- Require byte-identical existing takeoff and colors sidecars. The diagnostic gate independently
  reconstructs the exact expected two-target V2 delta and compares the
  entire candidate JSON without any unrelated omitted field or tolerance.
- This gate never edits an IFC, fabricates source geometry, claims that
  the visual body is closed, or promotes an unsupported quantity.

The initial ten controls test unique direct owner, declared closedness refusal,
shared representations and items, wrong Tag, direct style attachments,
material and style value/attachment drift, and equivalent graph hashes
with different STEP entity numbering. Four V1 and four V2 diagnostic controls
add exact delta and unrelated-field/owner/count refusal coverage (18 total).

## First narrow guard (V1) refusal control

The first source-guard experiment refused both requests because its premise
that all selected primitives belonged to a single shared graph was disproved.
The direct authored faceted leaf is in one shared owner, but the ordinary
analytic carrier resolves to a *different exact current owner per root*. The
actual earlier build is therefore kept as a negative control, not confused
with the final positive V2 scope.

Apply `research/m17-mixed-wc-review.patch` to the exact base in an isolated
checkout, followed by `research/m17-mixed-wc-v1-refusal-control.patch` to
restore the earlier V1 gate's source exactly. The second patch is only an
intentional lab-negative delta; it is not a production patch. Compare the
first guard's enabled result against the same binary with the switch off:

```sh
python bimcollect/audit_m17_mixed_semantics.py --expect-refused-v1 \
  "$SOURCE_RVT" "$V1_OFF_DIR" "$V1_REQUESTED_DIR"
```

The gate requires zero product, placement or representation changes, all
quantity/type/relationship/context/style/material graphs unchanged, both
sidecars byte-identical, and exactly two target `SavedMeshRefusal` Pset values
plus the corresponding two exact export-decision details and diagnostic
refusal census counts changed. Unexpected diagnostic fields, counts, class,
Tag or decision ordering are refused rather than excused.

## Actual V2 diagnostic scope

The full diagnostic JSON is checked after permitting only the following
observed exact source-selected visual change: two earlier selected-frame
reader provenance rows are removed (their native stream/offset identity is
pinned and the actual product placement is independently required unchanged);
the selected-frame source census is 885→883; the record box body source
census is 349→347 and new review-only source census is two; independently
reported box bodies are 69→67; the two partial: unsupported faceted
topology refusals are removed. The explicit body_is_record_box and
saved_mesh_not_used decisions for the two target owner IDs are removed
with reason totals and recorded counts reduced by two each. Every remaining
decision retains its exact value and order. No other diagnostic field is
permitted to change, even if it belongs to the two reviewed elements.

## Measured acceptance

[Public aggregate](benchmark-results/M17-MIXED-SEMANTICS-PUBLIC-RESULTS.json)
pins the actual five no-review conversions (20 byte-identical artifacts),
the first refused guard and the final positive guard. V1 preserved all
13,742 representations and exact placements, with only two exact refusal
Psets / diagnostic details changed. V2 changed exactly the two target
representations; the other 13,740 representations, all 13,742 placements,
product metadata and GUID identities, 12,664 Qto associations, all Qto
roots, type and relationship graphs and project context are unchanged.
Both target bodies are direct unique open indexed surfaces with 976
serialized triangles each. The full visual/material census is unchanged:
1,093 material definitions, 814 style and styled-item definitions / material
definition representations, 778 material associations, no indexed
color/texture maps or presentation layer assignments. Takeoff and colors
are byte-identical. The complete diagnostic JSON also satisfies the exact
two-target delta above. These are IFC semantic nonregression results, not
certification of native physical material or whole-body shape/solid accuracy.
