# M21: production-readiness checkpoint (not a production release)

M21 improves native review geometry, extends independently validated
standard quantities, introduces a fail-closed pilot transport and adds
independent holdout evidence. The incumbent workflow remains authoritative.
The review geometry remains restricted to the exact pinned native source
scope and is never admitted by the production policy.

## Actual native geometry review

The first combined binary deliberately refused all 8 office bodies before
writing any IFC: its final postcondition recognized only one tessellated
face set, while the new source-carrier partition correctly produced several
leaves. M21 v2 corrects the **scoped** guard to require the native carrier
count marker, 3/4 nonempty finite in-bounds tessellated leaves, and the
same exact reviewed source identity. Older M12 remains single-leaf; ordinary
export is unchanged.

Final CLI SHA256 `eca8794c4003ca7422f9b9fd6ae88bc565d0c6054ee3ad964191ad878b18fedd`.
Actual independent selected-source, orientation, writer direct/mapped,
semantic graph and external kernel gates passed on **15/15** exact public
2024 selected fixtures. The M20 and M21 triangle counts represent these
same selected bodies, not all geometry in either file.

| Metric | M20 | M21 v2 |
|---|---:|---:|
| Placed source triangles | 1,261,817 | 890,938 (-29.39%) |
| Office full IFC bytes | 97,669,947 | 91,509,705 (-6.31%) |
| Housing full IFC bytes | 32,737,720 | 29,434,795 (-10.09%) |
| Strict downstream winding passes | 14/15 | 15/15 |
| Meaningful exact position-triple winding reversals | 2 | 0 |
| Prior quantity associations preserved | 13,921 | 13,921 |

59 actual source-carrier leaves independently match every oriented placed
source triangle. 36 exact same-position kernel triangles reverse at the
numerical micro scale, maximum altitude 0.000813398 mm, below the existing
0.003048 mm serialization comparison bound. Zero meaningful reversals; all
kernel vertices are exact subsets of serialized positions, and max sampled
kernel/serialized surface discrepancy is 0.00593436 mm. The actual source
serialization corner max is 0.003047 mm; all 15,512 product poses/metadata
and 15,497 unrelated representations, prior Qto associations, relationships,
styles, units and diagnostic/takeoff/color invariants pass. No claim of
closed-solid volumes or arbitrary RVT source qualification.

See [native review aggregate](M21-NATIVE-REVIEW-PUBLIC-RESULTS.json),
[office](M21-NATIVE-OFFICE-PUBLIC-RESULTS.json),
[housing](M21-NATIVE-HOUSING-PUBLIC-RESULTS.json),
[mesh experiments](../M21-COMPACT-UV.md), and
[winding diagnosis](../M21-WINDING-DIAGNOSIS.md).

## Paired source-stage performance

Eight quiet sequential AB/BA runs (two pairs per model); every output is
byte-identical to its own independently validated source variant.
The exact selected source probe includes JSONL serialization, not complete
RVT-to-IFC conversion. Office median paired wall reduction 10.97%, CPU
10.79%, but individual pair wall ratios overlap; Housing wall reduction
26.27%, CPU 26.00%. Peak RSS ranges: Office 589,660–589,724 to
574,812–574,980 KiB; Housing 676,644–676,720 to 661,220–661,320 KiB.
No general full-conversion acceleration or p95 production claim. See
[paired performance](M21-SOURCE-PERFORMANCE-PUBLIC-RESULTS.json).

## Quantity and default regressions

29 new missing standard door/window Perimeters are independently verified
on native 2022 house (15) and office (14) same-save references. Maximum
source/reference error 1.546e-13 m. 29 Area inferences remain withheld.
91 prior raw Qto sets and 131 prior recovery rows exact, non-Qto graph
unchanged, all diagnostic and color bytes unchanged. Both recovery-off
models match all 8 artifacts. Perimeter is a standard non-core-profile
quantity; do not claim an increase in the core profile percentage.

Actual final v2 feature-capable ordinary CLI: 12/12 pinned models
(2019–2027) passed, 46/48 artifact hashes identical to M20, with exactly
15 new perimeter fields in the 2022 house IFC and its takeoff sidecar.
3,419 prior IFC entity graph fingerprints unchanged; recovery-off comparison
all four exact; all five invalid review requests refused before IFC.
The non-feature normal GNU converter built with locked dependencies,
SHA256 `0976be67ce3009a6a776f114096aaa801b5ea0bf86c5f27b1a60e5075a0bf323`,
passed **15/15** ordinary and recovery-control cases, **60/60** exact
artifacts against the independently checked feature-capable ordinary
outputs; help accepted and valid 2024 research review refused with no
artifact.

See [quantity evidence](M21-OPENING-PERIMETER-PUBLIC-RESULTS.json),
[12-model default regression](M21-DEFAULT-REGRESSION-PUBLIC-RESULTS.json)
and [normal binary parity](M21-PRODUCTION-PARITY-PUBLIC-RESULTS.json).

## Other held-out geometry

The wider 46 source-complete fixtures all beat their bounding-box baseline
in both directions, but none pass the unchanged strict 1 mm reference gate;
reference tessellation defects explain only a measured subset. For six
toilets, 468 reverse outliers including the 14.54 mm worst examples are
proved to be external reference kernel fill across the actual native holes;
remaining error must still be investigated. Source repair recovers 76/85
distinct mixed failing faces, representing 430/480 placed failures;
9 distinct/50 placed remain, and zero of the 20 mixed roots is newly
source-complete. They remain refused rather than filling ambiguous trim
regions or widening physical tolerances.

See [holdout reference](M21-HOLDOUT-REFERENCE-PUBLIC-RESULTS.json),
[mixed source repairs](M21-MIXED-REPAIRS-PUBLIC-RESULTS.json), and
[cone source atlas](M21-CONE-APEX-PUBLIC-RESULTS.json).

## Production integration path and further validation

37 local gate, host-wrapper and staging tests passed in the exact offline
hash-locked IfcOpenShell runtime. Native-first admission skips unknown
source hashes before expensive conversion; on the public mechanical smoke,
the unqualified canary returned fallback in 76ms without launching the
converter. The same source still runs in shadow and refuses on the real
gate, preserving the incumbent. Times are shared-host single smoke results,
not general performance claims. The shadow gate on 12 public default
and two reviewed historical models refused all 14 unqualified inputs.
No actual project sources are approved for production admission.

Current new small public native 2026 Villa Savoye holdout cross-save
evidence is strong: 271/271 matched non-opening/space GUIDs, 267 exact
classes, four ramps misclassified as slabs, 720/1081 expected profile quantity fields reported
as counted in the takeoff (66.6%),
one swept-solid wall erased by an oversized opening cut (both gross wall
extents match independently, candidate cut exceeds host); 35 reference
openings vs 30 candidate. The exact source native cut-loop witness is
still required before changing the cutter. Raw native IFC quantity agreement and independent
geometric member-profile correction are reported separately. It exposes
next production priorities, not grounds to relax the gate. Additional
pinned realistic 2024 MEP discipline holdout from Nordic HVAC uses MagiCAD
IFC export (no typed Qto or port references), so cannot establish native
Autodesk quantity or connectivity truth.

See [additional public corpus](../M22-PUBLIC-CORPUS.md),
[production host](../production/README.md) and
[release goal](../production/PRODUCTION_GOAL.md). Next: validated narrow
2027 window perimeters; safe pinned CFB/DIFAT corruption handling, area
IsExternal and beam refusal diagnostic candidates with independent A/B;
ramp classification, wall solid/void and genuine core quantity gaps
from the new holdout; broader real MEP geometry and matched private
reference testing. Actual test-server container/launcher, private application
integration, hardware viewer, SLA and representative load acceptance
must pass before production promotion.
