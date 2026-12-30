# M20 native selected-source visual review integration

This is the integrated Rust entry point for the successful M19 public sink
visual recovery. It is not a generic release promotion or a closed-solid /
quantity calculator. Reference IFC files are used only by the independent
validation oracle, never the native converter or its source mesher.

## Explicit input and source identity

The `unstable-research` build accepts the existing `--review-faceted-id`
switch with the exact **complete** M20 public 2024 fixture selection:

- Office: 1448650, 1764626, 1764999, 2318627, 2607190, 2634594, 2634765,
  3117816.
- Housing: 1496176, 1550897, 1566651, 1715502, 1961431, 1974894,
  1975382.

No subset, duplicate, unknown ID, mixed selection, wrong release/layout, or
quantity-recovery combination opens the M20 lane. The 2024 CLI additionally
requires the original full public RVT SHA-256; it opens the actual checked
buffer, so the bytes used by the converter are those whose hash was
checked. The native library path independently verifies each complete
current channel-103 root and selected symbol record's source digest,
identity, release, exact native carrier/face census, and finite rigid
native placement. Existing explicit 2026 authored-facet review is not
changed.

Ordinary converter passes remain projected and unchanged. The native
M20 reader obtains a separate complete graph only for the exact selected
roots and their known current symbol owners; the normal projected pass
does not expand to hold GNurbSpline or other M20 source-only fields.
The saved-graphics field checker distinguishes those exact new source-only
fields from its ordinary 84 projected field names.

## Native review assembly

The selected visibility/filter traversal must match the exact measured
carrier set and source face tags. Every nonempty carrier must have its
complete face/trim census. Exact native empty carrier 7 is counted in
provenance, never converted to an artificial surface.

- The previous complete native carrier 148/149 meshes are retained from
  the existing saved-graphics reader under the scoped Hermite-only recovery
  flag, without enabling unrelated research environment switches. Exactly
  27 retained source faces are required for each root.
- Carrier 384 and the optional 417 carrier are source-meshed by the new
  selected native review path, with exact graph/owner/carrier scope.
- All placed primitives preserve native owner, carrier, face tag, source
  render style, bounding budgets and finite indexed triangles. The original
  native rigid transform is used, including proper handling of mirrored
  winding. No reference geometry is copied or fitted.

The review writer returns early, before all ordinary mesh-derived quantity,
host, wall, room, or material paths. The reviewed IFC Body is a direct
`IfcTriangulatedFaceSet`, not a certified closed solid. Metadata is
`BodySource=research_review_native_hermite_surface`,
`GeometryReviewRequired=true`,
`GeometryReviewPolicy="M20 selected native sanitary surface review only; not proven closed; no new quantities"`,
with exact current root/owner digest evidence and total native carrier
count. If any selected body fails the source review, the explicit M20
export refuses the whole request; it does not report success with a
partial box or incomplete body.

## Reproduction

Use the pinned Nordic source files from M19, a research build, and the
same ordinary baseline flags with `--takeoff-report` and
`--color-report`. No Python geometry writer is involved.

```sh
cargo build --locked --profile ci --features unstable-research --bin rvt-ifc
SOURCE_DATE_EPOCH=946684800 target/ci/rvt-ifc "$OFFICE" -o office-reviewed.ifc \
  --mode geometry --revit-property-sets --diagnostics office-diag.json \
  --takeoff-report office-takeoff.json --color-report office-colors.json \
  --element-provenance --export-decisions \
  --review-faceted-id 1448650 --review-faceted-id 1764626 \
  --review-faceted-id 1764999 --review-faceted-id 2318627 \
  --review-faceted-id 2607190 --review-faceted-id 2634594 \
  --review-faceted-id 2634765 --review-faceted-id 3117816
SOURCE_DATE_EPOCH=946684800 target/ci/rvt-ifc "$HOUSING" -o housing-reviewed.ifc \
  --mode geometry --revit-property-sets --diagnostics housing-diag.json \
  --takeoff-report housing-takeoff.json --color-report housing-colors.json \
  --element-provenance --export-decisions \
  --review-faceted-id 1496176 --review-faceted-id 1550897 \
  --review-faceted-id 1566651 --review-faceted-id 1715502 \
  --review-faceted-id 1961431 --review-faceted-id 1974894 \
  --review-faceted-id 1975382
```

The native source review accessor for a separately scoped oracle is
`research::native_saved_scene::m20_extract_selected_review`, which uses
the same explicit source gates and returns placed source primitives for
independent comparison to serialized triangles and complete source census.
The final IFC validation report is distinct from raw source tessellation
and face-level mesh counts.


## Selected review performance control

The complete selected-source review caches only validated source-local
`FaceMesh` values by current pinned owner, carrier and face. Every root
still undergoes exact current identity, selected face census, and native
placement checks, and each placed occurrence receives its own transform.
The cache is bounded and local to one selected review call; it does not
affect ordinary conversion. Set `RVT_M20_REVIEW_NO_CACHE=1` only for an
explicit selected-source timing/control comparison. This switch is read
after all exact selected native root/owner records have been validated
and cannot enable the review path.


## Actual native CLI entry-point result (v3)

Both pinned input sets recovered every selected native Body (Office 8/8,
Housing 7/7) with no refused requested IDs. Both complete native Rust IFC
files were emitted directly by `rvt-ifc`. The independent reconstructed
diagnostic scope matched exactly, and both takeoff and color sidecars
were byte-identical to the corresponding ordinary no-recovery baseline.
Office baseline boxes 69 → 61, Housing 43 → 36. The actual output files
are kept out of the repository.

The full independent native reference and serialized geometry oracle is
separate from these successful entry-point, diagnostic and sidecar checks.

The reproducible performance/control driver is
`benchmark_m20_review_cache.py`, using the exact same feature-build native
review probe as the independent source oracle. It alternates AB/BA cache
orders, times the complete direct extraction plus JSONL output, and requires
all output sizes and SHA-256 hashes to agree. It does not claim a speedup from
uncontrolled timings. On the actual Housing v3 full native IFC control,
setting the no-cache switch reproduced all four cached files byte-for-byte
(IFC, diagnostics, takeoff, colors). The cached run was measured separately,
so this full-file parity check makes no wall-time claim.

Example quiet-window source comparison:

```sh
python bimcollect/benchmark_m20_review_cache.py \
  --probe "$NATIVE_REVIEW_PROBE" --fixtures "$NORDIC_FIXTURES" \
  --output "$LOCAL_BENCHMARK_DIR" --models office housing --pairs 3 \
  --timing-label quiet --drop-probe-output
```

The probe executable must correspond to the exact same feature-build native
source code as the reviewed converter. Keep generated raw probe data and
native IFCs local. Only aggregate timings, public fixture and binary hashes,
and exact-output assertions are publication artifacts.
