# Standalone RVT takeoff extension

Based on rvt-rs v0.31.0 (Apache-2.0). This is an isolated extension, not a production BIMCollect deployment. It adds an opt-in estimating evidence report while preserving the upstream IFC, geometry, GUIDs and standard IFC quantities unchanged. The first pass exposes already-decoded wall curve / join-trimmed lengths, nominal type and opening dimensions where available, and a diagnostic equivalent section area derived from reported net volume and length. It deliberately does **not** replace a missing standard IFC `Qto_` quantity with an unverified estimate. Milestone 2 adds further evidence, conflict detection and a regression runner. Actual automatic recovery remains gated on validation.

## Build and run

```sh
cargo build --locked --profile ci --bin rvt-ifc
./target/ci/rvt-ifc source.rvt -o output.ifc --revit-property-sets --mode geometry --takeoff-report takeoff.json --diagnostics diagnostics.json --export-decisions
```

The JSON report now has schema version 2, per-IFC-class estimating coverage and per-element Revit ID, IFC GUID when recovered, geometry source, SI quantities, missing fields and separately labelled `review_alternatives`. Geometry approximations have a separate flag. Version 2 adds `conflicting_fields` (positive alternatives differing by more than 1%, with 1e-5 SI absolute tolerance), and separates non-quantity `diagnostics` from review candidates. The volume-equivalent cross section no longer counts as a quantity recovered. Raw element-level evidence is withheld for repeated exported Revit Tags to avoid double application to decomposed pieces. `expected_fields` are our estimating checklist, **not IFC-mandated fields**. Every alternative requires review. Missing values are never zero-filled; no prices, customer data or private BIMCollect code are included. Report values use m, m2 and m3 regardless of the source display units.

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

Alternatively use `--baseline-ifc` for an already-produced baseline with identical exporter flags. The script insists on a new output directory and stores both logs and the verifier's summary locally, without uploading model data. See the public fixture manifests mentioned above. The verifier accepts both schema versions and compares each candidate to the native reference, records union hits per missing field, and checks that diagnostic values are not counted as recoveries.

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

## Parser ablation (experimental branch only)

The research binary exposes a per-native-pass ledger (timing, record
selections, channel, caller and logical group bytes). Build once and
benchmark the same executable with different explicit masks:

```sh
cargo build --locked --profile ci --features unstable-research --bin rvt-ifc
python bimcollect/benchmark_ablation.py --binary target/ci/rvt-ifc \\
  --out-dir /path/to/new-ablation --masks 0 15 2 13 16 0 -- /path/to/model.rvt
```

Bits: 1 = vectorized gzip marker scan; 2 = raw DEFLATE slice adapter;
4 = dense class-tag array; 8 = diagnostic recount/STEP guard/worker changes;
16 = native selection index and revision-route cache. Mask 0 selects
the reference algorithms. Mask 15 selects the first experimental patch,
and mask 16 selects only the new native index experiment. Mask 31 enables
both. The benchmark sets `RVT_PERF_ABLATION` for each fresh process, fixes
the timestamp, logs peak RSS/CPU time and fails if IFC, diagnostics or
takeoff hashes change. The environment mask is only read by a build with
`unstable-research`; the ordinary experimental build retains its
previous default mask 15. The stable development branch remains separate.

With that same research build, `--profile-native-passes` adds
`rvt-native-pass:` JSON lines on stderr. A pass's reported inflated bytes
are logical decoded group bytes traversed, including bytes from shared
buffers, not proof of disk I/O or repeated decompression. Explicitly
uncached passes are identifiable. The ledger stays local.
