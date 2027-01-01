# Selected native planar terrain review (research only)

This command is an explicit inspection tool, **not a conversion provider**. It is compiled only with `unstable-research`. It refuses if any required source or topology evidence is missing. The ordinary RVT→IFC command and estimating quantities remain unchanged.

```sh
rvt-ifc model.rvt --review-planar-terrain "$NATIVE_OWNER_ID" \
  --review-source-sha256 "$EXACT_RVT_SHA256" \
  -o review.ifc --diagnostics review.diagnostics.json \
  --element-provenance --export-decisions \
  --takeoff-report review.takeoff.json --color-report review.colors.json
```

Use a fresh isolated private output directory and the exact SHA-256 of the regular input RVT. This lane currently admits a narrowly evidenced Revit 2024 layout; there is no claim of complete Toposolid or Revit-version support. The input is bound to the caller-supplied digest; the digest is not an authorization to recover arbitrary geometry. The converter independently checks current owner/host/sketch identity and record routes, raw pointer/spans and native history, visibility and exact planar source authority. It does not use an IFC reference to generate geometry. Only a unique source-supported correction with complete closed, consistently oriented source topology can produce the review body. Missing, ambiguous, hidden, collapsed, self-intersecting or contradictory source evidence must refuse rather than widen ordinary tolerances. No material, placement, type, quantity or unit is invented or promoted.

A successful research review attaches a body to exactly one already-exported, typed, bodyless terrain occurrence, preserving the existing occurrence and ordinary evidence. Every ordinary quantity and sidecar value remains unchanged; a final `planar_terrain_review` marker is appended to diagnostics, takeoff and colors. The identical marker records the source and registry digests, native record witnesses, selected owner and GUID, source proof counts, local mesh digest, ordinary STEP digest, and `review_only: true`, `production_eligible: false`. The ordinary BodySource and geometry readiness counters remain the pre-review values by design. They are **not** silently reclassified as production geometry success.

An actual direct IFC property set `Pset_BIMCollectPlanarTerrainReview` persists review status independently of sidecars. The production acceptance gate refuses on the reserved property set or on any top-level review marker, including malformed or detached markers; exact file or artifact digest bindings do not bypass review status. The existing withheld-terrain refusal also remains. Do not enable this mode in a normal worker, allowlist its output for production, or infer standardized IFC quantity values from a source-facing mesh measurement. Existing legacy terrain review and normal conversion remain separate paths.

Broader documented same-save reference evidence, independent geometry and quantity qualification, actual BIMCollect viewer/runtime testing and authorized test-worker deployment are required before any default or production promotion.
