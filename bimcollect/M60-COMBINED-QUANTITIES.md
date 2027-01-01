# M60 — combined quantity correctness candidate

Two independently reviewed narrow opt-in improvements were integrated
against exact M58 `b413cebbabcbd2d12ea176acd1c303ee177f3a9e`. The combined
source snapshot overlays exactly nine files (including the new gate test),
recorded in [source-manifest.json](research/m60-combined/source-manifest.json).
There is no change to the ordinary recovery-off conversion on the tested
corpus and no production traffic change or general source qualification.

## Quantities

1. **Revit 2025 extrusion roof NetArea**: complete native continuous top
   surface proof and exact saved-revision typed reference exports. Bounded
   native area midpoint 76.6153473336 m², serialized 76.615347 m², repeated
   native reference 76.6141529911 m², relative difference 0.0015589%.
   Geometry is unchanged. The selected roof has both expected standard
   quantity fields and the entire fixture now has 58/58 profile-positive
   quantities. The source/reference tessellation discrepancy stays explicit;
   this is not a full underside/volume guarantee. See
   [M59 roof proof](M59-ROOF-NET-AREA.md).
2. **Revit 2024 authored L-shaped slab**: exact native source disproves
   the provisional 224 m² rectangle and 68.2752 m³ gross/net volume.
   Actual geometry was already correct at 152 m² and 46.3296 m³; remove
   only the three incorrect standard leaves in the explicit recovery path,
   expose existing 46.3296 m³ physical closed-body result separately as
   review required. No new standard amount is promoted from the related
   cross-save reference. Explicit suppression marker independently refuses
   production admission. See the
   [native slab suppression proof](research/m59-2024-slab-suppression/README.md).

The second change deliberately reduces measured numerical completeness in
one selected fixture because those three previously positive fields were
wrong. Reliability is the goal; this is not a percentage-maximizing patch.

## Actual locked normal CLI regression

The exact M60 normal executable SHA-256 is
`bcda5e488190a957a97087d6428cef0e96cb82436246196b7c04d0e30325519a`.
Against exact M58 normal executable
`80df2244065d43fd0df6ec22f929cffca3b8fa32d3e0a420348ba0a439f8e489`,
28 licensed public RVTs recovered off/on with fixed SOURCE_DATE_EPOCH and
identical output flags, 56 actual paired conversions plus two target repeats
(114 successful CLI invocations). All historical baseline artifact hashes
matched their prior exact reports. Of 56 pairs, 54 were byte-identical across
all four artifacts (216 exact comparisons); only the two explicit recovery-on
targets changed. Both target repeat sets' eight hashes were exact.
The earlier-phase empty-geometry negative refused on both binaries with
the same diagnostic; both invalid option pairs refused without outputs.

The independent full IFC graph comparison of both selected actual
conversions (removing only the intended quantity leaves in the comparison
copies) showed 17,491 unchanged STEP graph entities for the roof and 5,394
unchanged remaining STEP graph entities for the slab. All 189 other slab
quantity leaves and 642 non-Qto graph signatures unchanged. Both diagnostics,
color, geometry, and unrelated report rows preserved.

## Worker and gate

All 66 Python production worker/validation test groups passed. Both actual
canonical fixed-worker CLI tests (including Revit property sets) and the real
shadow wrapper were exercised with exact hashed empty qualification policies.
The roof's 17,543 existing graph entities and the slab's 6,014 remaining
graph entities were preserved exactly under worker flags. Both gate reports
had zero IFC audit errors and warnings and exact four-artifact bindings;
roof 58/58 and slab 144/180 profile-positive (the latter intentionally lacks
the three disproved leaves). Both real shadow wrapper runs converter exit 0,
gate exit 2, wrapper exit 2, unchanged source and no IFC/staged output left.
No admissions were enabled. Exact native source, reference evidence, viewer,
test-VPS and release decisions remain necessary.

Use only the matching new gate with the new converter in isolated test
workers; an older gate is not the suppression-aware release contract. No
production deployment or replacement of the existing provider is proposed.

## Reproduce

See the data-free [combined regression scripts](research/m60-combined/).
The tests require licensed, exact pinned public sources and actual normal and
feature-capable CLI executables built with the same locked compiler and
profile. Source model bytes and native graph dumps remain local, and only
aggregate hashes/counts are published. Normal and feature builds should be
run sequentially on a resource-bounded shared machine; do not compare
performance during compiler or unrelated process contention.

Results:
- [Actual paired CLI regression](benchmark-results/M60-COMBINED-PUBLIC-RESULTS.json)
- [Roof IFC/source audit](benchmark-results/M60-ROOF-NET-AUDIT.json)
- [Slab IFC/source audit](benchmark-results/M60-SLAB-SUPPRESSION-AUDIT.json)
- [Direct actual gates](benchmark-results/M60-ACTUAL-GATE-RESULTS.json)
- [Roof worker-flags audit](benchmark-results/M60-WORKER-ROOF-AUDIT.json)
- [Slab worker-flags audit](benchmark-results/M60-WORKER-SLAB-AUDIT.json)
- [Actual roof shadow wrapper](benchmark-results/M60-WORKER-ROOF-RESULTS.json)
- [Actual slab shadow wrapper](benchmark-results/M60-WORKER-SLAB-RESULTS.json)

## Exact build and test verification

Locked normal build and full normal Rust tests passed: 496 library and 15
CLI tests (511 total, zero failures). Feature-capable optimized executable
SHA-256 `334b497ea94e912ee04911d43f6406ff5d06e75e26f50c580a8132b78ae7330c`.
Nine additional actual feature-capable ordinary conversions across both
targets and architecture/legacy/large controls matched the combined normal
binary byte-for-byte across all four artifacts (36 exact hashes). The
source and consumer replay rebuilt against the exact combined feature
library again passed four source-positive graphs and 66 adverse refusals,
including the full 2024 selector's actual three suppressions.
[Build/test validation](benchmark-results/M60-RUST-VALIDATION.json),
[feature parity](benchmark-results/M60-FEATURE-PARITY-RESULTS.json), and
[combined source replay](benchmark-results/M60-SLAB-COMBINED-SOURCE-REPLAY.json).
No performance improvement is asserted by this quantity candidate; the
large-model measured optimization campaign is a separate lane.
