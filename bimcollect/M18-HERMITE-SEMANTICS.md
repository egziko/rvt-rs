# M18 independent Hermite-only semantic gate

The gate is read-only and restricted to the two exact public Nordic Office and
Housing source/reference pairs. It discovers the positive target universe
independently of the candidate, by native baseline record-box provenance,
the exact sole refusal `partial: unsupported surface HermiteSurf`,
and an exact Revit-exported IFC class, GUID and Tag with one represented Body.
It requires eight Office and seven Housing occurrences. Neither a family
name nor a candidate's own review marker selects an occurrence.

## Commands

```sh
python -m unittest discover -s bimcollect -p test_audit_m18_hermite_semantics.py
python bimcollect/audit_m18_hermite_semantics.py office "$OFFICE_RVT" "$BASE_DIR" \
    --default-manifest bimcollect/benchmark-results/M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json
python bimcollect/audit_m18_hermite_semantics.py office "$OFFICE_RVT" "$BASE_DIR" \
    --reference "$OFFICE_NATIVE_IFC" --inventory
```

Repeat with `housing` and its pinned inputs. The first command tests
synthetic controls; the second checks all four actual default-conversion
artifacts against M15's public pinned SHA-256 hashes; the third checks
actual baseline target identities and direct record box structure. The
inventory does not claim shape recovery. An additional no-hit or disabled
conversion may be checked with `--identical-control DIR` under the same
conversion options and timestamp.

For a successful isolated review-only export (without `--recover-quantities`),
compare the same converter and options with the laboratory switch off and on:

```sh
python bimcollect/audit_m18_hermite_semantics.py office "$OFFICE_RVT" "$REVIEW_OFF_DIR" \
    --reference "$OFFICE_NATIVE_IFC" --candidate-dir "$REVIEW_ON_DIR" \
    --all-targets --native-witness "$INDEPENDENT_NATIVE_OWNER_JSON"
```

`--recovered-id ID` (repeatable) requests an explicit selected subset instead
of all pinned targets. IDs cannot be inferred from whatever the candidate
happened to change. The independent native witness JSON has one entry per
selected occurrence, with an `owners` dictionary (decimal source element IDs
to exact lowercase SHA-256 hex) and `carrier_count` integer. The optional
witness must come from an independent native source probe, never from the
candidate IFC labels. Without it, only label syntax is established, not
native source hash correspondence.

The comparison requires:

- Exact all product GUIDs/classes, placements, direct scalar attributes
  including dimensions and owner history, and every unchanged IFC product
  representation. All root GUIDs and classes remain unique and exact.
- Exact all typed quantity sets and associations, all non-review property-set
  associations, explicit relationships, type objects, project units and
  representation contexts. No new quantities or unit changes.
- Target property sets may change only their explicit review provenance
  fields. Review source, policy, flag, false `ProfileResolved`, absence of
  a residual refusal, owner hash ordering and native carrier count are
  independently checked. A positive target must have one unique direct
  open `IfcTriangulatedFaceSet`, more than 12 valid indexed triangles, no
  point remapping or asserted normals, and no shared/styled ownership.
  Representation contexts and non-Body representation metadata stay exact.
- Every material definition, material association, material representation,
  style definition, actual styled-item binding, indexed color/texture map
  and presentation-layer membership stays exact in canonical IFC graph
  values, irrespective of STEP entity renumbering. All existing takeoff and
  colors bytes must be identical.
- The full diagnostic JSON is checked against an independently reconstructed
  exact delta: remove only the selected root's baseline box and native
  refusal decisions (both with identical recorded source stream/offset);
  remove that target's exact selected-frame provenance, decrement the
  corresponding report census, replace its source count with review-only,
  and decrement only the relevant refusal count. All other values and
  decisions retain exact order and values, not merely comparable totals.

Synthetic controls include invalid triangle index, false closure claim,
wrong Tag, shared product definition and mesh item ownership, direct-product
attribute mutation, product definition metadata mutation, target context
mutation, duplicate root GUID, wrong/missing native graph hash, trusted
quantity-profile mislabel, mismatched diagnostic owner/stream/offset, unrelated
decision/provenance changes, refusal census change and a byte-artifact mutation.
These controls do not constitute a successful source recovery or native
geometric validation. Geometry accuracy, physical material fidelity and solid
closure remain independent questions.

If a selected CLI request refuses rather than recovers the target, use the
same exact scope with `--expect-refused-reason 'exact emitted refusal detail'`.
This separate negative gate requires zero product/placement/representation
changes and permits only the selected pre-existing `SavedMeshRefusal` value
and matching diagnostic details/census to change. The tested default
byte-identical control remains separate. The refusal controls are
tested, including this explicit refusal reconstruction.

The existing experimental global `RVT_2085_HERMITE_RECOVERY=1` switch
can be observed independently without admitting it as a review feature:
```sh
python bimcollect/audit_m18_hermite_semantics.py office "$OFFICE_RVT" "$BASE_NO_RECOVERY_DIR" \
    --reference "$OFFICE_NATIVE_IFC" --candidate-dir "$UPSTREAM_SWITCH_DIR" --upstream-switch
```
This read-only observation checks actual four-artifact equality first. If any
artifact differs, it measures all target/non-target representation changes,
typed Qto associations and roots, other IFC graph values, and aggregate
diagnostic changes. It does not assert geometric accuracy or authorize
promotion of the global experiment.

## Actual pinned public experiment

The [aggregate result](benchmark-results/M18-HERMITE-SEMANTICS-PUBLIC-RESULTS.json)
records both source/reference pairs, the frozen default binary SHA, actual
artifact hashes, and aggregate observations (no per-element model data).

- Both actual `--recover-quantities` default conversions exactly match all
  eight historical M15 artifact hashes. Their same-save reference identity
  inventories establish all fifteen selected record-box bodies (8 Office,
  7 Housing).
- The unmodified binary's global `RVT_2085_HERMITE_RECOVERY=1` experiment
  (same conversion options, without `--recover-quantities`) recovers **zero
  of fifteen** selected sinks. All 15,512 product identities, direct
  attributes, placements and representations, all 13,921 typed quantity
  associations and roots, all relationship/type/context and material/style
  graph values remain unchanged. Four takeoff/color sidecars are exact.
- Office changes 34 refusal labels (eight selected sinks, 25 other sanitary
  occurrences, one unrelated railing); Housing changes 23 (seven selected
  sinks, sixteen other sanitary occurrences). The independently parsed IFC
  refusal properties and their exact inverse product associations reproduce
  all 57 corresponding decision-detail and refusal-census transitions.
  Every other STEP line is byte-identical and the complete remaining
  diagnostic JSON is exactly equal. There is no hidden geometry or quantity
  change under different STEP IDs.
- The experiment exposes additional native constraints (fourteen selected
  occurrences also report GNurbSpline profile curves in the carrier-level
  refusal; one Office occurrence reports only a Hermite/trim refusal. The
  separate per-face probe finds GNurbSpline-related failures in all fifteen), but neither variant
  is admitted for production. The default converter stays unchanged.
- All 24 independent Python controls passed. The positive-only IFC review
  permit path is not exercised on a successfully converted M18 body: the
  measured global experiment was a negative result. Native source shape,
  material fidelity and solid closure remain unproven.
