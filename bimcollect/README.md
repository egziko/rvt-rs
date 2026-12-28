# Standalone RVT takeoff extension — first milestone

Based on rvt-rs v0.31.0 (Apache-2.0). This is an isolated extension, not a production BIMCollect deployment. It adds an opt-in estimating evidence report while preserving the upstream IFC, geometry, GUIDs and standard IFC quantities unchanged. The first pass exposes already-decoded wall curve / join-trimmed lengths, nominal type and opening dimensions where available, and a review-only equivalent section area derived from reported net volume and length. It deliberately does **not** replace a missing standard IFC `Qto_` quantity with an unverified estimate. Slab volume recovery and more family-specific dimensions remain follow-up work.

## Build and run

```sh
cargo build --locked --profile ci --bin rvt-ifc
./target/ci/rvt-ifc source.rvt -o output.ifc --revit-property-sets --mode geometry --takeoff-report takeoff.json --diagnostics diagnostics.json --export-decisions
```

The JSON report has schema version 1, per-IFC-class estimating coverage and per-element Revit ID, IFC GUID when recovered, geometry source, SI quantities, missing fields and separately labelled `review_alternatives`. Geometry approximations have a separate flag. `expected_fields` are our estimating checklist, **not IFC-mandated fields**. Every alternative requires review. Missing values are never zero-filled; no prices, customer data or private BIMCollect code are included. Report values use m, m2 and m3 regardless of the source display units.

## Validation

Use the native Revit IFC export of the **same** RVT and phase/export settings. The public Revit 2025 fixture manifest is `research/r2025-models.tsv`; the concrete office pair is in `research/bim4lca-measure.tsv`. Both precede these changes and are used for regression only. Use the official v0.31.0 converter as baseline, then the patched converter with the report. Install IfcOpenShell 0.9.0.post1 and run:

```sh
python bimcollect/verify_takeoff.py baseline.ifc output.ifc revit-reference.ifc takeoff.json
```

The comparator verifies GUID/type and all shared dimensional IFC Qto values remain unchanged vs baseline. It assesses each candidate separately against the native reference where available, and never marks a candidate authoritative. For a production acceptance test, use approved BIMCollect RVT/IFC pairs with the same phase and exporter options; keep model bytes and reports in the authorised workspace. Run against varied disciplines, releases and large files. No code was deployed to BIMCollect.

## Tested first milestone

See `benchmark-results/RESULTS.md` and the three machine-readable summaries. In particular, the volume-equivalent member area matched none of the reference cross-section areas; it is diagnostic only, not a substitute for nominal section area. Do not choose wall-curve versus trimmed length based on which happens to agree in a benchmark: derive a defensible selection rule and validate against independent models first.
