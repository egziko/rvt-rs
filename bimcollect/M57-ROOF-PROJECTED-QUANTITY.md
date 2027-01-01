# M57 — one exact-source 2025 roof extrusion projected top area

**Scope:** missing-only `--recover-quantities`, Revit 2025, one direct unjoined
single-layer extrusion roof with explicit zero-start positive native run and
one complete non-rational clamped cubic top section. No NetArea, GrossArea or
volume proposal; no change to geometry, default conversion, export units,
production admission or deployment. The selected authored public fixture
is not evidence of general native roof accuracy.

## Matching saved revision and quantity convention

The previously qualified [M54–M55 architecture census](M54-MITRE-QUANTITY.md)
found three exact matching saved Revit 2025 architecture pairs, including
`11_RoofByExtrusion` in the pinned Apache-2.0 author archive and its second
native IFC4 Reference View export with Revit sets enabled. Its source and two
references are pinned in the published census; the SHA-256 values are
`2b803582b82940ca51afc2f2a0321451a2b058c520bcfa4d9b3cb12cf927b334`,
`26af7b65e351a08dccd850f57ae1fdd02b595b355c8101f51f1984bdade02cae`,
and `efc85e2b943ed84d4cc22dcd84712023710a182cb01b5d17b1fec5d57dc9031e`.
The [model author](https://github.com/DrunkOnJava/rvt-rs/issues/356) licenses
both collections, and the native exact version GUID, both save counters and
validated History member were independently matched, not presumed from file
names. Both references have exactly one common roof occurrence, the same
unique native GUID/Tag and typed dimensional SI roof quantities. The source
phase census finds the roof absent in the first of two project phases and
present in the last/default phase. An independent repeated-export reference is
necessary but not sufficient for correctness: the quantity derivation below
is from native source geometry, not from IFC values.

[IFC4 roof Qto specification](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcsharedbldgelements/qset/qto_roofbasequantities.htm)
defines ProjectedArea as the ground projection of the gross outer roof surface.
Roof openings are ignored by that gross measure; nevertheless this proof
is intentionally limited to an uncut roof. The previous RE-211
section reader uses its record box for the run and sampled chords; that is
sufficient for visual reconstruction in its own scope, but not the basis of
this quantity. M57 binds the quantity to the explicit stored extrusion
parameters and exact continuous monotone section.

## Native source certificate, top only

The current channel-102 `Roof` root owns explicit `m_extrusionDepth` start=0
and positive end, auto depth false, a `RoofExtrusionHelper` with one complete
open `CurveLoop` and one cubic non-rational `GNurbSpline`. The separately read
current `VarSketch`, its user/roof and plane IDs, exact `SketchMembership`,
`CurveElem` driver's sole unjoined curve, `SketchPlane` transform and own
`RoofAttributes` bind the same section, +Y normal and explicit one-layer
constant thickness. All five metadata owners and the direct current channel
103 graphics carrier are bounded exact-route reads, no duplicate, missing,
unsupported or outside-current-route data allowed. Distinct owner IDs,
matching derived native GUID, phase, type, no competing geometry/cut/edit
fields, and unchanged native history are required at runtime. No particular
ElementId, coordinate, fixture hash, or reference value is hard-coded into
runtime.

The native roof has exactly one active extrusion form generator, one empty
CutSweep history, dormant empty shape edit, empty cut/tweak/adjustment and
snapshot fields, and matching explicit face-/edge-history keys and tags.
The native graphics root owns one carrier, six faces and twelve edges,
with a reciprocal four-edge loop for each face and no additional loop or
face-treatment region. Four side/cap planes are vertical; two ruled faces
have exactly four distinct spline owners. One outward-up face matches the
authored cubic top; each of its four full rectangular parameter-boundary edges
is cyclically adjacent to the correct next edge and paired to a vertical
plane, with 266 saved paired source UV stations evaluating to matching model
coordinates within 1e-8 ft. It is the unique exterior top, not an arbitrary
projected bounding box or mesh surrogate.

For the authored non-rational cubic B-spline the derivative is a quadratic
B-spline. Over each distinct full knot span the three exact quadratic
Bernstein coefficients are reconstructed from endpoint/midpoint derivative
values. Subdivision is bounded and convex-hull lower bounds certify positive
X derivative continuously. Independent exact rational proof requires just one
split for the one negative middle Bernstein coefficient; the minimum
positive Bernstein lower endpoint is about 0.15986158 ft/parameter. Runtime uses
directed binary64 interval arithmetic (every rounded endpoint expanded by one
representable float, guarded denominator, bounded polynomial arithmetic)
instead of exact rationals; retained positive interval lower bounds provide the
same continuous certificate. No sampling-only monotonicity or chord estimate
is used to determine ProjectedArea.

The native top ruled face contains two Hermite profile copies at the same
reversed source knot parameters and with matched source tangents. Both copies
have exactly identical parameter domains, X/Z point and tangent components,
so X is independent of V even on the saved negative-V strip [-1,0]. Their Y
Bezier control intervals remain within the strict witness tolerance of the
respective explicit extrusion planes, with positive lower bound on profile
separation throughout all parameter spans. Together with the continuous
negative-X Hermite derivative proof and actual outward sense (orientation
true xor face reversal flag), this establishes a nonfolding top projection,
not just similar sampled profiles. The independent source top rectangle's
projection is therefore exact authored endpoint span × explicit stored run.

The native other ruled face is independently corroborated as the underside:
opposite outward sign, positive X derivative over all declared node spans,
exact paired profile X/Z/time and directed positive run separation. All 64
saved lower nodes equal the authored top normal-offset by the independently
owned type layer thickness to within 1e-8 ft. The exact rational evaluator's
maximum node deviation is approximately 7.11e-15 ft. Its active trim starts
slightly before the first saved lower node: that extrapolated region is **not
evaluated or certified**. Consequently this is only a top-area proof, not a
continuous whole solid/volume or bottom-surface proof; no mesh repair and no
NetArea are promoted.

## Source measurement and independent NetArea withholding

The explicitly stored projected area is 68.17406251667545 m²; both native
reference typed ProjectedArea values are 68.17406251667542 m² (difference
about 2.84e-14 m², not copied or fitted). A separate exact rational spline
polynomial conversion to Bezier form and directed integer-square-root chord/
control polygon arc-length enclosures bound the analytic top area to
76.61534677033934–76.61534763860486 m² (9,643 bounded subdivisions). Both
reference NetArea values are 76.61415299112984 m². This is a relative
approximately 0.00156% difference, consistent with reference curve
tessellation but not proof of the precise origin. Unlike ProjectedArea, the
continuous surface area differs from the authored IFC metric; it remains
research-only. No NetArea or volume inference from the existing chord mesh is
added. The pinned M56 synthetic opening-wall check likewise separates exporter
agreement from independent analytic correctness.

## Consumer constraints

Runtime proposes only for one unique current roof occurrence, direct
`partition_roof_extrusion` `FacetedBrep`, no mapped representation,
aggregate, hosted/opened body, extra body pieces, or previously held roof Qto
set. O(n) collection of disqualified model indices precedes singleton
selection. The ordinary prewriter body's closed reciprocal indexed triangles,
connectedness, nonzero triangle areas and both projected signed-face sums
independently corroborate the source projected area. The original mesh is not
used as its source, nor altered. Its XY extent and existing source section's
bounded Z envelope must agree; no bottom geometry inference is made. The
same current source type and GUID and selected creation phase are mandatory.
The shared quantity recovery writer permits only this one new ProjectedArea
method/unit and existing missing-only/unique relation checks remain intact.
Other releases and cases lacking any witness retain the prior behavior.

## Reproduction and negative controls

With the exact M57 source tree and pinned toolchain, use the existing bounded
public model fixtures; never include raw RVT/IFC or native object graphs in
public outputs. The independent `math_certificate.py` accepts a local JSONL
source graph from the explicit selected native probe (see `raw_profile_probe.rs`), and
`test_math_certificate.py` runs 3 groups. Source proof and consumer mutation
replays are generated by `render_replays.py REPO OUT_DIR`; these copy the
exact candidate modules and assemble the test-only harnesses, built against
the existing locked `unstable-research` library. See the M54 document for
native feature-library linking; no changes to shipped default feature policy.
Pass the selected licensed model and numeric source owner from its local
native takeoff to the source replay; do not put those IDs or local probe
stdout into published reports.

The source-only direct `source_summary_probe.rs` (copy candidate
`m57_roof_source.rs` beside as `roof_source.rs`) emits only aggregate area,
station count and phase-presence. 64 actual source graph adverse mutations
refuse wrong native owner, explicit run/offset, active cut/shape edit, history
keys, linked sketch and curve/plane, thickness, rational/folded spline,
malformed graphics flags, wrong top sense/trim, sub-tolerance XZ profile
mismatch, continuous Y-control excursion, opposite neighboring UV edges in an
otherwise reciprocal ring, wrong lower profile offset/derivative/sense and
source mismatches. 19 actual prewriter consumer negative controls cover class,
body source, mapping/host/aggregate, duplicate owner/set, release, type/GUID,
location, mesh triangle/vertex/topology, extents and area mismatch. All pass.

Actual CLI regression uses `regress_roof.py BASELINE CANDIDATE PREVIOUS_RESULTS
OUT MODEL1 ... MODEL24`, fixed SOURCE_DATE_EPOCH and the published M55 prior
hash manifest. `audit_roof.py REPO OLD_DIR NEW_DIR REFERENCE_IFC REPEATED_IFC
SOURCE_AGGREGATE_JSON` verifies exact occurrence Qto semantics and complete
unrelated STEP forward-graph multiset after stripping the newly added set,
relation and leaf. `rvt_ifc_quality.py` and `verify_takeoff.py --allow-recovered`
remain separate checks. No arbitrary-file production claim, full schema WHERE
claim, native bottom-domain claim, user data or VPS provider changes.

## Actual selected writer and regression

The locked Rust 1.101.0 normal CI candidate binary SHA-256 is
`80df2244065d43fd0df6ec22f929cffca3b8fa32d3e0a420348ba0a439f8e489`.
The actual selected recovery-on conversion adds exactly one standard typed
`Qto_RoofBaseQuantities.ProjectedArea`; coverage becomes 1/2 from 0/2, with
NetArea still missing. Native-source to typed reference error is 2.84e-14 m²,
and actual six-decimal serialized error 4.83325e-7 m²; both author reference
Qto maps agree exactly. The full actual forward STEP multiset after removing
only the new area leaf, its new quantity set and assignment relation matches
all 17,488 prior STEP entities. All five prior recovery entries, all
unrelated takeoff data, and the entire color artifact remain exact; the
exported-model diagnostics entity count alone increments by one. General
paired takeoff verification marks the one new method reference-verified and
zero nonverified recoveries. IFC4 attribute/schema and self-consistency
validation reports 0 errors/warnings, 140 unique valid roots, 57 matched
quantity fields, explicitly not full EXPRESS WHERE validation.

24 approved public models on both modes and both exact M55/candidate binaries
produce 96 successful actual CLI conversions, 47 unaffected pairs and 188
exact artifact comparisons, with the sole intended roof-recovery delta.
An extra actual target repeat reproduces all four candidate artifact hashes.
The earlier project phase is empty for geometry; both binaries correctly
refuse exit 1 with byte-identical diagnostics only and no IFC/takeoff/color.
Two invalid CLI option pairs likewise refuse for both binaries without
outputs. No new standard quantity is admitted by this evidence in an
arbitrary real-world project or on another release.

## Locked Rust and actual feature-build parity

`cargo test --locked --offline --profile ci --lib --bin rvt-ifc -j2`
passes 491 library and 15 CLI unit tests, zero failures or ignores; the
normal candidate binary digest is unchanged. Full locked optimized
`unstable-research` binary build also succeeds with six pre-existing
research warnings, SHA-256
`28bb8dc56c281d58d495e6d990f7370dff136a480bc8e19580edeebda69be4b6`.
Seven actual feature-versus-normal ordinary flag cases (roof off/on, 2025
wall joins/walls/rooms, 2024 Nordic office and 2026 Villa) reproduce all 28
artifact hashes exactly. Re-linking the independent source and consumer
replays against this final feature library again refuses all 64 and 19
adverse cases, with the selected positive intact. See
[the aggregate actual regression](benchmark-results/M57-ROOF-PROJECTED-PUBLIC-RESULTS.json)
and [locked Rust validation](benchmark-results/M57-RUST-VALIDATION.json).
The existing fail-closed production admission and test-VPS/reference/viewer
gates remain untouched.

## Quiet paired end-to-end overhead gate (not a speedup claim)

Using fixed epoch and per-build exact previously verified hashes, a first
six-pair AB/BA batch on the selected roof with recovery off/on and a modern
unrelated Villa recovery-on model was repeated reverse-start. A third
10-pair selected recovery-on batch investigated the one noisy +12.01% wall
median. All 46 measured and seven warmup pairs (106 actual conversions, 424
artifact-hash observations) matched their exact expected artifacts; the sole
baseline/candidate artifact difference is the independently verified selected
recovery-on quantity and related report/entity count already documented.

| Case | Measured pairs | Combined paired wall median | CPU median | Peak RSS median |
|---|---:|---:|---:|---:|
| Selected roof, recovery off | 12 | −11.97% | −11.63% | 0% |
| Selected roof, recovery on | 22 | +3.11% | +1.70% | 0% |
| Villa 2026, recovery on | 12 | −1.08% | −3.08% | +0.25% |

The selected recovery-on three batch paired wall medians are +0.37%,
+12.01%, −1.66%; the non-target two are +4.15% and −4.45%. Noise is substantial
(sometimes tens of percent), so neither isolated apparent wins nor the single
>5% wall batch demonstrate a repeatable change. The actual new proof cost is
isolated in the takeoff-build stage for the selected opt-in case: median
0.2203 ms → 7.9733 ms (about +7.75 ms), or ~3.1% of the 0.253 s median
baseline end-to-end time. The ordinary roof-off candidate and the unrelated
2026 code path do not perform those native proof reads. Combined paired
medians remain within the 5% no-regression criterion, and there is no
repeated >5% paired-median wall or CPU regression. This is an acceptable
narrow optional accuracy cost on these fixtures, not evidence of general
production acceleration or performance on private projects. See
[aggregate overhead measurements](benchmark-results/M57-OVERHEAD-RESULTS.json)
and the quiet-gated `overhead_benchmark.py` reproduction script.
