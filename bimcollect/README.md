# Standalone RVT takeoff extension

Standalone tools:

- [Native MEP network report](RVT-MEP-NETWORK.md): exact saved connector
  references, reciprocal mechanical/plumbing joins, and independently
  corroborated flow-system and electrical circuit memberships; no inference
  from proximity or IFC reference required.
- [IFC output quality audit](RVT-IFC-QUALITY.md): structural checks, output
  quantity/sidecar agreement and serialized mesh topology warnings without a
  native reference IFC. This is self-consistency, not source accuracy.
- [Native generator conformance research](M14-GENERATOR-CONFORMANCE.md):
  bounded source-only seam audit preserving existing vertices and area;
  never claims complete closed solids or quantity authority.
- [RVT to Excel](RVT-EXCEL.md): direct native `.xlsx` inventory and parameters,
  optional generated element/room schedules and separately labeled IFC takeoff
  evidence. No Revit installation required.
- [RVT revision comparison](RVT-REVISION.md): compare same-lineage saved
  documents by exact native identity, with observed record changes and
  compatible standard quantity deltas in an XLSX workbook.
- [RVT plan extractor](RVT-PLANS.md): list saved plans, select exact native view
  IDs, and export supported crop-bounded 2D cut previews as SVG with a JSON
  manifest. It reports unsupported and incomplete views instead of inventing
  an authored drawing.
- [RVT native sheet layout preview](RVT-SHEETS.md): compose measured plan
  cuts into their saved viewport placements in paper feet; preserve sheet
  metadata, scale, crop and owner inventory without claiming printed parity.
- [Native TextNote source metadata](RVT-TEXT-NOTES.md): recover exact stored
  note content, owner-view identities, and anchors; retain richer RTF as
  source evidence rather than guessing rendered annotation styles.
- [Native saved view context](RVT-VIEW-CONTEXT.md): link direct hidden IDs,
  view parameters, graphic overrides and filter bindings to the same-source
  plan manifest. Stored context is not evaluated Revit visibility.
- [Opening-dimension source audit](M11-OPENING-DIMENSION-AUDIT.md): strict
  pre-deduplication native owner verification and narrow opt-in nominal
  review evidence for corroborated mixed-release drawn/master symbol aliases;
  [public regression results](benchmark-results/M11-OPENING-PUBLIC-RESULTS.md).
- [Faceted-surface research](benchmark-results/M11-FACETED-SURFACE-RESEARCH.md):
  measured native leaf geometry with explicit nonclosed/review-only limits.
- [M12 single-mitre wall quantities](M12-LEGACY-MITRE.md) and
  [2026 window variant quantities](M12-WINDOW-VARIANTS.md): narrowly
  source- and reference-verified missing standard quantity recovery.
- [Explicit faceted-surface review](RVT-FACETED-REVIEW.md): opt-in visual IFC
  recovery for selected 2026 native IDs, not certified closed solids or
  quantity authority. See the [combined M12 results](benchmark-results/M12-RESULTS.md).

Based on rvt-rs v0.31.0 (Apache-2.0). This is an isolated extension, not a production BIMCollect deployment. It adds an opt-in estimating evidence report while preserving the upstream IFC, geometry, GUIDs and standard IFC quantities unchanged. The first pass exposes already-decoded wall curve / join-trimmed lengths, nominal type and opening dimensions where available, and a diagnostic equivalent section area derived from reported net volume and length. It deliberately does **not** replace a missing standard IFC `Qto_` quantity with an unverified estimate. Milestone 2 adds further evidence, conflict detection and a regression runner. Actual automatic recovery remains gated on validation.

## Build and run

```sh
cargo build --locked --profile ci --bin rvt-ifc
./target/ci/rvt-ifc source.rvt -o output.ifc --revit-property-sets --mode geometry --takeoff-report takeoff.json --diagnostics diagnostics.json --export-decisions
```

The JSON report now has schema version 4 (the IfcSpace estimating profile uses the actual IFC4 GrossFloorArea and NetFloorArea names, not the former nonstandard GrossArea/NetArea checklist entries; historical schema 3 remains auditable without relabeling any quantity), per-IFC-class estimating coverage and per-element Revit ID, IFC GUID when recovered, geometry source, SI quantities, missing fields and separately labelled `review_alternatives`. Geometry approximations have a separate flag. Version 2 introduced `conflicting_fields` (positive alternatives differing by more than 1%, with 1e-5 SI absolute tolerance), and separates non-quantity `diagnostics` from review candidates. The volume-equivalent cross section no longer counts as a quantity recovered. Raw element-level evidence is withheld for repeated exported Revit Tags to avoid double application to decomposed pieces. `expected_fields` are our estimating checklist, **not IFC-mandated fields**. Every alternative requires review. Missing values are never zero-filled; no prices, customer data or private BIMCollect code are included. Report values use m, m2 and m3 regardless of the source display units.

## Validation

Use the native Revit IFC export of the **same** RVT and phase/export settings. The public Revit 2025 fixture manifest is `research/r2025-models.tsv`; the concrete office pair is in `research/bim4lca-measure.tsv`. Both precede these changes and are used for regression only. Use the official v0.31.0 converter as baseline, then the patched converter with the report. Install IfcOpenShell 0.9.0.post1 and run:

```sh
python bimcollect/verify_takeoff.py baseline.ifc output.ifc revit-reference.ifc takeoff.json
```

The comparator verifies GUID/type and all shared dimensional IFC Qto values remain unchanged vs baseline. It assesses each candidate separately against the native reference where available, and never marks a candidate authoritative. For a production acceptance test, use approved BIMCollect RVT/IFC pairs with the same phase and exporter options; keep model bytes and reports in the authorised workspace. Run against varied disciplines, releases and large files. No code was deployed to BIMCollect.

## Tested first milestone

See `benchmark-results/RESULTS.md` and the three machine-readable summaries. In particular, the volume-equivalent member area matched none of the reference cross-section areas; it is diagnostic only, not a substitute for nominal section area. Do not choose wall-curve versus trimmed length based on which happens to agree in a benchmark: derive a defensible selection rule and validate against independent models first.

## Second milestone: quantification evidence and regression runner

- Door/window evidence adds decoded cutting-solid dimensions, local instance-box dimensions, symbol-wire width, and exported overall dimensions. Each paired rectangular area is the product of dimensions from the same source, not the measured area of a curved opening.
- Slab evidence uses only a decoded single-piece floor sketch with known flat shape, with holes accounted for. A sketch/type-thickness volume additionally requires the native record to report no solid cutting steps and no explicit sketch void. This full-thickness volume is a diagnostic only for missing GrossVolume: it failed 8/8 public comparisons, which demonstrates the distinction between Revit's layer-based gross quantity and physical body volume. Separate net-body volume candidates are available for a closed, coherently wound saved mesh, a closed native joined-landing brep and an analytic native tread-landing extrusion, excluding mapped bodies, folded pieces and hosts with explicit openings. These are review-only candidates, not IFC quantity definitions.
- Rectangular/round column section parameters can provide separate nominal type-section area evidence. Volume divided by length is diagnostic only.
- Existing IFC Qto and geometry are unchanged. A conflicting native curve and trimmed wall length remains unresolved; the report flags conflicting values and does not choose one.

Run a complete regression for one RVT and reference IFC pair using the pinned upstream executable:

```sh
python bimcollect/run_regression.py \
  --candidate-bin target/ci/rvt-ifc --baseline-bin /path/to/upstream/rvt-ifc \
  --rvt /path/to/model.rvt --reference-ifc /path/to/reference.ifc \
  --out-dir /path/to/new-results-directory
```

Alternatively use `--baseline-ifc` for an already-produced baseline with identical exporter flags. The script insists on a new output directory and stores both logs and the verifier's summary locally, without uploading model data. See the public fixture manifests mentioned above. The verifier accepts all three schema versions and compares each candidate to the native reference, records union hits per missing field, and checks that diagnostic values are not counted as recoveries.

## Third milestone: native opening parameters and full dimensional Qto audit

Schema 3 reads the saved Revit **Width** (`-1001301`) and **Height** (`-1001300`) built-ins for doors/windows. The exact measured parameter ID, raw internal feet, SI metres, owner element/type record ID, level and identity basis are recorded. Wrong storage units, zero/nonfinite dimensions, mismatched source IDs, rough dimensions, and ambiguous duplicate tags are withheld. An instance's own value takes precedence through the existing native parameter reader; a family's default for an unsaved instance value is not invented. A type ID absent from the IFC model is explicitly marked `native_master_symbol_only`. A rectangle area is an alternative only when both dimensions come from the same source record and level. These are direct native parameter observations, **not automatically verified IFC base quantities**; they remain review-only even if the value agrees on one fixture.

With `--revit-property-sets`, evidence reuses the read already performed by that exporter stage. Without it, a dedicated opening-parameter evidence read runs after the IFC model and diagnostics are final. An empty/failed read is not called success: the status and missing dimensions remain explicit. The M3 opening-parameter evidence change did not alter the emitted IFC model or its quantities; schema 3 report bytes intentionally differed from schema 2. The M52 schema 4 report corrects the room floor-area checklist only.

All written GUIDs, including exporter-generated GUIDs, are returned with their provenance so a missing raw Revit GUID cannot silently evade report/IFC comparison. Schema 3 additionally profiles existing dimensional Qto sets for covering, spaces, plates, curtain walls, stair/ramp flights, railings, pipe/duct segments and proxy net volumes. This exposes already exported values rather than fabricating geometry quantities. Unprofiled classes and estimator-specific needs remain visible limitations. Neither profiles nor sidecar coverage percentages are IFC certification.

The updated verifier reads **instance** `IfcElementQuantity` definitions by their actual IFC quantity type (not by names containing “Area”), honors explicit SI or conversion-based units and declared project units, and compares exact candidate report field keys and units (allowing the writer's 6-decimal SI roundoff). It enumerates comparable, correct, wrong, missing candidate, missing reference, unresolved units, and unmatched element/class counts. An IFC2X3 export may put the desired MEP measurements in property sets and not in `IfcElementQuantity`. Such a file lacking verifiable Qto is an unavailable quantity oracle, not a pass. Counts are limited to dimensional length/area/volume; mass, weight, count, time and complex quantities are separate work. Reference `BaseQuantities` maps to the known profile only on the exact IFC class. Classification and geometry correctness still need independent checks.

Before promoting any native quantity, use all five prior public model pairs and a held-out model (including RE1 and discipline-specific fixtures) to verify exact unchanged IFC/diagnostics at fixed `SOURCE_DATE_EPOCH`, then assess the separate versioned takeoff evidence. Private matching RVT/IFC pairs and interpretation (gross vs net, joins/cuts, phase/export choices) remain a release gate.

## Performance profiling

```sh
rvt-ifc model.rvt -o model.ifc --mode geometry --revit-property-sets --takeoff-report model.takeoff.json --profile-timings
```

The opt-in native CLI flag emits one `rvt-ifc-profile:` JSON line to
stderr with wall-clock times in milliseconds: open, decode and build,
saved meshes, native Revit parameter sets, STEP writer, takeoff and other
pipeline stages. `export_total` is the encompassing in-memory export;
`total` encompasses the entire CLI conversion. They must not be summed
with their own component durations. The timing data is not part of
the IFC/diagnostics or takeoff report and does not contain model contents.

For a controlled before/after test, build both versions with the same
Rust compiler, profile and features, then run the Linux benchmark:

```sh
python bimcollect/benchmark_performance.py --baseline-bin /path/to/baseline/rvt-ifc \\
  --candidate-bin target/ci/rvt-ifc --out-dir /path/to/new-benchmark-results \\
  --takeoff --repeat 3 /path/to/model-a.rvt /path/to/model-b.rvt
```

Omit `--takeoff` to benchmark plain IFC conversion; use
`--no-timings` for uninstrumented runs on builds without the timing
flag. The script alternates binaries, uses separate processes on the
same machine, fixes the STEP timestamp, verifies byte-identical IFC,
diagnostics and optional sidecar, and records wall/CPU time, peak
RSS, input SHA-256 and per-stage measurements. Model artifacts remain
in the supplied local directory. Do not publish reports with private
model names or hashes. The timing profile is available on native targets;
the optional takeoff remains a separate, review-only sidecar.

## Opt-in measured missing quantity recovery

Use [quantity recovery](QUANTITY-RECOVERY.md) to add only independently supported missing IFC quantities and preserve method-level provenance. The default M3 report is unchanged.


## M10: independently corroborated wall and floor quantities

The opt-in converter adds bounded, source-verified legacy-wall and layered
floor quantity recovery, plus separate native 2023 wall-location review
evidence. It does not change export units or ordinary geometry.
See [M10 quantity validation](benchmark-results/M10-QUANTITY-RESULTS.md),
[reproduction](benchmark-results/M10-REPRODUCE.md), and
[wall-location semantics and validation](benchmark-results/M10-WALL-LOCATION-REVIEW.md).

## M15: source-backed IFC mesh quality research

Read-only utilities (no default converter change or IFC edits):

- [Exact degeneracy audit and pre-writer witness](M15-EXACT-DEGENERACY.md).
- [Duplicate-facet and oriented-edge audit](M15-DUPLICATE-FACETS.md).
- [Decimal precision sensitivity](M15-PRECISION-SENSITIVITY.md).
- [Bounded oversized native closure reuse experiment](M15-CLOSURE-REUSE.md).

The seven-source aggregate is in [M15 results](benchmark-results/M15-RESULTS.md).

## M16: source primitive origins and local topology research

- [Native source trace](M16-NATIVE-SOURCE.md) links actual emitted IFC
  representative meshes to the decoded primitive origins and source stages.
- [Sliver area audit](M16-SLIVER-AREA.md) measures the lost prewriter
  facet areas, not standard IFC quantities.
- [Local precision and provenance](M16-LOCAL-PRECISION.md) and
  [diagonal-source cross-join](M16-DIAGONAL-SOURCE.md) retain conservative
  source/ownership gates.
- [Native generator witnesses](M16-LOCAL-GENERATOR-WITNESSES.md) target
  explicit source-supported cylinder grid cases.

See [M16 results](benchmark-results/M16-RESULTS.md).

## M17: MEP shape review and interface diagnostics

- [MEP fallback inventory](M17-MEP-INVENTORY.md).
- [Pinned mixed WC visual review](M17-MIXED-WC-REVIEW.md),
  [same-save reference comparison](M17-WC-REFERENCE-REVIEW.md) and
  [semantic/visual/quantity gate](M17-MIXED-SEMANTICS.md).
- [Native urinal topology](M17-URINAL-SOURCE-TOPOLOGY.md).
- [Native connector interface audit](M17-MEP-INTERFACES.md).

See [M17 results](benchmark-results/M17-RESULTS.md).
