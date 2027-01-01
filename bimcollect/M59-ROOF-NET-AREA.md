# M59 — source-enclosed net outer skin of one Revit 2025 extrusion-roof class

**Scope:** missing-only `--recover-quantities`, for the source-and-reference-validated
[M57 full native extrusion roof](M57-ROOF-PROJECTED-QUANTITY.md) and a
strictly narrower, additional outer-skin certificate. No default conversion
change; no geometry changes, opening/solid/underside/GrossArea/volume
promotion, altered units or production deployment. Independent validation
below is on one public exact-revision roof, not on arbitrary RVT roofs.

## Quantity convention

The [IFC4 ADD2 TC1 roof base quantity definition](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/schema/ifcsharedbldgelements/qset/qto_roofbasequantities.htm)
defines NetArea as the outer surface area after subtracting openings.
This includes the curved/sloped outer skin, not its ground projection,
the underside or total solid surface. The M57 complete extrusion history,
one direct geometry carrier, six-face/twelve-edge reciprocal ownership,
distinct source sketch/curve/type owners, no cuts, no alternate faces
and phase proof remain mandatory. A separate narrow top-area witness
does not certify unavailable extrapolation at the bottom profile.

The previously pinned M54/M57 Revit 2025 author RVT and two exact persisted
revision IFC4 reference exports are unchanged. The references both contain
the same typed SI NetArea, 76.61415299112984 m², and
ProjectedArea, 68.17406251667542 m². The independently exported native
Dimensions.Area (IfcAreaMeasure) in the second reference is exactly equal
to NetArea. Autodesk's [2025 exporter quantity registration](https://github.com/Autodesk/revit-ifc/blob/Release_25.x.x/Source/Revit.IFC.Export/Exporter/ExporterInitializer_QsetDef.cs)
and [NetAreaCalculator](https://github.com/Autodesk/revit-ifc/blob/Release_25.x.x/Source/Revit.IFC.Export/Exporter/PropertySet/Calculators/NetAreaCalculator.cs)
map the quantity to a Revit host-area parameter fallback, not to a sum of
the final IFC triangles. The source-stored computed area itself was not
decoded as a native owned numeric field for this specimen, and the exact
host-area numerical algorithm is not established.

An independent IfcOpenShell kernel on the two saved native polygonal
face-set bodies gives identical upward skin area 76.60821773742457 m² and
ground projection 68.17406251667546 m². Both downward skin and vertical
side areas differ substantially from the reference NetArea convention.
The two 131-station native top edge polylines independently give
76.6128030280995 m² when multiplied by the explicit extrusion run.
The exact continuous authored and saved native spline area is about
76.6153472 m². These differences are consistent with distinct numerical
approximations to the curved host area; neither the reference tessellation
nor saved station chord sum is the host-area algorithm. The candidate
quantity comes from native continuous geometry, not either reference
quantity or tessellated area.

## Source area enclosure and narrow physical trim corroboration

The M57 saved ruled top has bit-identical (x,z,time) point and tangent
components in both Hermite rails, and a rigorously positive continuously
decreasing x derivative along the top. Write the ruled surface
`S(t,v) = (x(t), y1(t) + v*d(t), z(t))` with positive
`d(t) = y2(t) - y1(t)`. Its area integrand over the canonical
`v ∈ [-1,0]` strip is `d(t)·sqrt(x'(t)^2 + z'(t)^2)`.
Derivatives of the y components cancel in the cross product; the claim
does not rely on zero tiny y tangents.

Each saved Hermite segment is converted to cubic Bézier controls using
exact saved node parameters and derivatives. Chord and control-polygon
lengths enclose the XZ curve length, and minimum/maximum Bernstein
coefficients enclose the positive Y separation. Multiplying those
bounds encloses segment area. De Casteljau subdivision splits both
the curve and the separation polynomial synchronously. Directed binary64
interval arithmetic encloses every operation including squared norms,
square roots, sums and products. Each area proof is capped at depth 16,
32768 leaves, 16 nodes, and the existing bounded current graph reads.
A second independent runtime enclosure reconstructs the authored cubic
B-spline span controls from de Boor endpoint evaluations and derivative
controls with exact explicit run; both area intervals must agree.
No lower-profile extrapolation is evaluated.

The new lane rejects noncanonical trim corroboration even where M57's
projected area proof remains valid. It requires all four reciprocal
side/cap planes to be true X- or Y-axis planes, each X cap within
1e-10 ft of **both** actual native rail endpoints and the authored
endpoint, each Y cap within 1e-10 ft of its authored run plane, and all
actual Y Bézier controls within the tight 1e-10 ft run-plane bands.
Recorded native trim and envelope residuals must agree with the full
canonical rectangle within 1e-12 (normalized UV); all existing M57
cyclic loop/paired station checks still apply. The exact Y-plane
separation interval provides an independent physical-width correction.
A conservative in-domain cap strip allowance is bounded from the
cap-to-endpoint discrepancy, normalized UV residual, continuous M57
minimum |x'| and new convex-hull upper derivative norm. Microscopic cap
coordinates just outside a native node span are treated as numerical
corroboration residuals, never as authority to extrapolate. The quantity
is the complete authored outer skin, with matching saved native top
evidence and bounded numerical disagreement.

The final combined interval width may not exceed 2e-6 of projected
area. The midpoint is used as the deterministic recovered quantity and
the actual closed connected prewriter body must independently agree
within 0.02% on upward triangle area. The mesh does not determine the
value. A proof refusal suppresses this additional quantity and retains
the prior M57 ProjectedArea; unsupported geometry and missing
source/identity/phase evidence remain fail-closed as before.

Independent exact-rational replay (binary64 values as fractions,
directed integer square-root norm bound, separate subdivision implementation)
encloses the nominal saved Hermite top at
76.6153469206153..76.61534748790787 m² (12,136 leaves, max depth 13).
The runtime combined native/authored/trim interval is
76.61532643985987..76.61536822732663 m², containing the entire independent
rational interval. Its deterministic midpoint is 76.61534733359325 m²,
differing from both native NetArea references by approximately 0.00119434 m²
(0.00156%, within the declared 1% reference acceptance threshold).
The runtime interval is an enclosure of the physical top geometry, not
a claim that the native host-area rounded algorithm returns the same
value to submicrometre precision.

## Actual selected CLI and broad regression

Ordinary locked GNU x86-64 CI-profile converter SHA-256
`0abce939c2faa4589f88f50de3b556b53ca08720a5a77006f650212a1b24dfdd`,
built with Rust 1.101.0. M58 baseline SHA is
`80df2244065d43fd0df6ec22f929cffca3b8fa32d3e0a420348ba0a439f8e489`.
With explicit recovery, the serialized NetArea leaf is **76.615347 m²**.
All 17,491 prior STEP entity forward graphs are exact after removing
that sole added leaf from the preexisting occurrence quantity set.
All 6 prior recovery rows, unrelated takeoff data, geometry, color and
diagnostics remain unchanged. Actual serialized candidate mesh via
IfcOpenShell has upward area 76.61522951331897 m², identical before and
after. New quantity is independent of that mesh sum.

Selected roof coverage 1/2 → 2/2; whole tracked eight-occurrence target
57/58 → **58/58**. Relative to the M58 recovery-off baseline the
independent reference verifier found all 58 dimensional quantity values
within 1%, all 7 cumulative missing-only additions reference-verified
and zero nonverified. IFC schema attribute/type/inverse-cardinality
audit, STEP references, exact identities and SI report agreement all
passed with 0 errors/warnings, not a full EXPRESS WHERE or viewer test.

Across 24 approved public models, 48 actual A/B pairs (96 normal CLI
conversions), all 47 unaffected pairs × four artifacts were byte-exact
(188 hashes); the selected target repeated all four expected hashes.
Both earlier-phase positive-free conversions refused with identical
diagnostics and no model outputs, and both invalid option pairs refused
without artifacts. The actual source graph and consumer mutation replays
retained all 64 prior source negatives and 19 prior consumer negatives.
Four new sub-EPS source mutations retain M57 projected eligibility but
withhold NetArea (common rail Y shift, common endpoint X shift, envelope
residual, edge trim residual). Six new consumer negatives refuse the
NetArea proposal, including a closed, projected-correct body with
distorted upward skin.

The exact fixed host conversion flags with Revit property sets and
deterministic host timestamp separately retained all 17,543 prior STEP
entity graphs, six prior recovery rows and all other reports; only the
same NetArea leaf was added. The actual acceptance gate measured the
whole target field coverage at 100% and removed only its
insufficient_quantity_coverage refusal. Unsupported-feature, diagnostics
and unqualified-source refusals remain. The empty-policy shadow wrapper
returned converter 0 / gate 2 / wrapper 2 with no published file,
stage leftovers or input modification. It is intentionally not a
production admission.

## Feature build, tests, and overhead

The locked feature binary SHA-256 is
`f450f0301f3f9eb41e88672bf4e9732192f83e433a901ebbf5354808049b1b67`.
Seven actual ordinary feature/normal cases matched all 28 artifact hashes
exactly; recompiled standalone source/consumer replays against the actual
candidate feature library returned byte-identical aggregate results to
the first replays. All three new direct source arithmetic Rust test
groups passed (straight and varying positive weight, independent smooth
parabolic arc, invalid/budget refusal controls). The isolated full
cargo test invocation was resource-killed compiling the dev-unified
research library in a contended host. No isolated whole-suite pass is
claimed. Full combined milestone Rust testing follows separately.

Quiet actual normal M58/M59 timing: 24 measured A/B or B/A pairs plus
three warmup pairs (54 successful CLI invocations, all 216 expected
artifact hashes), on the selected roof with recovery on/off and an
unaffected roof-free wall-join model. Target recovery-on paired median
wall/CPU changes were -6.23% / -6.52%, but recovery-off and wall-join
controls changed by -15.13% / -13.65% wall. This is not a demonstrated
performance improvement; noise in these very short conversions is
larger than the additional area calculation. The measured median
takeoff stage was 7.843 → 9.525 ms (+1.683 ms, about 0.7% of baseline
total wall time), peak RSS was unchanged. No performance change is
promoted. Larger-model performance work is separate.

## Reproduction and release limits

See the [aggregate paired evidence](benchmark-results/M59-ROOF-NET-PUBLIC-RESULTS.json),
[feature and test evidence](benchmark-results/M59-ROOF-RUST-VALIDATION.json)
and [overhead runs](benchmark-results/M59-ROOF-OVERHEAD-RESULTS.json).
Under `research/m59-roof-net-area/`, `regress_net.py` pins the prior
M58 binary and M57 public result report, checks the source digest for all
24 licensed fixture cases, runs both actual binaries and asserts exact
expected artifacts (except the explicitly audited target addition);
`audit_net.py` independently verifies the sole targeted quantity,
native reference semantics, kernel geometry, graph and report parity.
The scripts accept explicit RVT/reference/binary paths and new output
directories, with no network or upload.

For the source research replay, build a locked feature binary in a fresh
target with Rust 1.101.0 and retain its library artifacts. Use
`render_replays.py REF_REPO TEMP` to copy the exact runtime modules into
a local temporary directory and assemble the source and consumer replays.
Compile them with `build_replay.sh FEATURE_TARGET TEMP/test_source.rs
TEMP/test_source` (and similarly for test_consumer.rs), using the same
toolchain's rustc. The explicit local RVT and owner ID can be obtained
from the pinned public native IFC roof Tag; do not guess an ID from a
different model. The source replay returns only numbers of mutations
and the aggregate bounds; the consumer replay derives the selected
native owner from the actual model. Pass `--test` as fourth argument
to build_replay.sh on test_source.rs to run its three new arithmetic
groups. `graphics_probe.rs` compiled using that same feature library
can reproduce a bounded channel-103 raw local graph for the selected
public owner; its stdout is raw source evidence and is **not** included
in any published artifact. Pass the locally stored graph to
`rational_area_certificate.py`; use `assemble_source_evidence.py` on
the corresponding replay logs and rational report to reconstruct the
independent aggregate. The earlier M54/M57 source/revision and authored
rational proofs remain the same. The worker script runs the exact
fixed host flags and empty qualification policy; its successful shadow
refusal is the expected test outcome, not deployment approval.

The normal release branch remains default-safe; this is an opt-in
quantity candidate for a narrow source shape/geometry class, not
99% general coverage or certification of unseen files. Representative
matching native private IFC4 references, actual BIMCollect viewer,
incumbent throughput comparison and authorized test VPS validation
still gate production. No private model, raw graph, credential or
BIMCollect production source is present in the publication.

