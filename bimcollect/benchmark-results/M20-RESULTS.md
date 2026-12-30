# M20 — native Rust sanitary recovery and cross-version validation

Base: `13d1fe1cc8eadbfc4a93e3b98004dd63f0f1afbb` (M19).
Unlike M19's source-mesh/Python writer pipeline, M20 reads the selected
complete native graphics owners, performs the source geometry recovery
and writes the IFC in the single native Rust `rvt-ifc` process.
The measured opt-in scope is still the two exact public 2024 Nordic
RVTs and their 15 previously refused sinks. No reference IFC is read
during conversion, and there is no new estimated quantity or solid
closure claim.

## Native converter

[M20 integration and reproduction](../M20-INTEGRATION.md):
build the native binary with `--features unstable-research` and
select exactly the full measured 2024 fixture set using the existing
`--review-faceted-id` options. The CLI hashes the exact RVT buffer
before explicit review, then opens that same buffer; the ordinary
entry point does not incur this hashing cost. Complete current root
and owner SHA pins, exact selected visible carrier/face census, physical
empty vectors, native occurrence matrices, bounded source UV/edge
checks and direct writer gates independently constrain the review.
All selected bodies must succeed or no IFC is emitted. The original
2026 pure-authored review route remains unchanged.

The native modules preserve previously complete carriers148/149 exactly.
For carriers384/417, source-only profile reads, exact scoped continuation,
native reciprocal trim samples, exact pole/plane and revolution refinement,
constrained UV grid subdivision and original position/winding make all
602 distinct repaired faces decode. Maximum actual non-pole source
sampled interpolation sag .149600 mm, all station/area/domain guards pass.
Artificial regular grid cuts are omitted only if within 1e-12 normalized
of a distinct exact native station/analytic knot; no native station is
merged or moved, no nonzero local facet is culled by tolerance. Four
previous artificial micro-strip orientation refusals are resolved.
Actual compiled v3 direct diagnostic independently covers all 602
faces, both sources, wrong-owner/out-of-scope refusals.

[Actual source scope](M20-SURFACE-SCOPE-PUBLIC-RESULTS.json) verifies 791
native source faces and 34 distinct owner/carriers, 17,296 unchanged
source sample values bit-exact to M19 including 5,855 NURBS surface
samples, independent native cubic endpoint continuation 294 points,
56 outside nominal range but inside saved source envelope. Max repaired
paired discrepancy 0.009402109 mm from 1.278649 mm. Actual 1,278
reciprocal raw edges with 6,590 stations all ≤0.102219 mm under
explicit 0.12 mm cap ([trim proof](M20-TRIM-PAIR-PUBLIC-RESULTS.json)).
No forced native boundary joining of 28 explicitly unpaired sides.

## Actual native IFC output

The actual v3 feature binary SHA-256 is
`647a7a342a547f8e3be57e7d3ae73c73515bd5df53d55d8ce78ebd14e87330bd`.
Actual native review Office succeeds all 8, Housing all 7, record boxes
69→61 and 43→36. Exact native current-owner source probe independently
produces all 1,261,817 placed oriented triangles (657,554 Office,
604,263 Housing), matching actual native serializer per occurrence.
Five direct and ten mapped IFC Body occurrences; selected native
representation reuse is verified from actual inverse map owner graph
and declared rigid transformations, not assumed. Direct mapped source
triangles preserve orientation and complete count, maximum writer
corner difference .003047 mm (STEP precision). Existing native source
control faces remain exact. Source/reference geometry gate passes all
15; newly reconstructed carrier384 representative max .382742 mm
forward/.356453 mm reverse; 417 max2.455367/2.501154 mm under the
independently proved scoped native coarse-reference chord criterion,
native reference vertices ≤.257465 mm. Whole body max4.03331 mm reflects
the unchanged ceramic reference coarse tessellation. Source triangle
count is ~2.07x the M19 Python hybrid; further mesh-density tuning is
needed, not an improvement claim.

Both actual outputs preserve all 15,512 product identities, poses and
metadata, all 15,497 unrelated representations, all 13,921 typed Qto
associations, quantities/roots, relationship/type/context and
material/style graph, exact selected review diagnostic scope. All four
takeoff/color sidecars byte-identical. Actual native IFC file hashes:
Office `097ed8178545a2955db005cc575229098e24bd88d82034364edaf339d4655715`,
Housing `ca82b17dcbc9e8d1947ee07451b15d72ae479554e9471376b89200ed169d0c4b`.
The actual native writer optimization is allowed only after independently
resolving the map/placement and complete source orientation.

## Additional complex fixtures

[Holdout reproduction](../M20-HOLDOUT-RECOVERY.md) and
[M20 holdout results](M20-HOLDOUT-PUBLIC-RESULTS.json): 66 other public
sanitary fallback occurrences across six family groups, all exact
native-reference product identities and actual Body leaf census.
All 44,963 placed source face occurrences scanned (3,670 distinct);
frozen M19 generic 44,203 passed. New isolated source-only repairs
add 280 placed passes (33 distinct), making 46 complete source bodies:
21 showers (exact spherical chart and analytic microfacet orientation),
19 malformed ruled washbasins (bounded adaptive targeted grid), six
toilets (native near-pole constant-side proof and targeted knot refinement).
Remaining 20 mixed sinks retain 85 distinct/480 placed face refusals.
No arbitrary global tolerance changes. 24 actual same-save reference
comparisons, zero approvals at the strict uncalibrated 1 mm gate; measured
shower large native chord extrema specifically explained, not a blanket
certificate. All holdouts remain research-only, not part of the native
IFC review admission. Their source mesh density (13,060,004 triangles
across 46) is a notable performance blocker before production.

## Cross-version regression

Final v3 actual normal/default operation matches all eight previously
selected Nordic artifacts and 20 other historical artifacts (seven
M15 models total), plus 20 artifacts from five additional public
2019/2020/2022/2026/2027 pairs, all byte-identical against prior
converter. Previous 2026 authored review route default/selected
actual artifacts 8/8 exactly reproduce old hashes, 11 authored bodies
and 108 Qto unchanged. All five explicitly invalid 2024 reviews refuse
before IFC output. Ordinary feature-disabled build check passes and
84-field CI saved-graphics projection check passes without changing
the default projection. No default admission broadened because holdout
reference and downstream kernel gates still require work.

New focused compiled Rust unit suite **11/11** passes, complete
Python test suite passed; see final aggregate and timing notes below.

## Actual mapped writer and separate kernel validation

[Final native review aggregate](M20-NATIVE-REVIEW-PUBLIC-RESULTS.json)
independently resolves the five direct and ten actual native mapped
occurrences. All 1,261,817 oriented direct serialized source triangles
match in their own current instance poses. All map inverse users remain
in the measured selected same-owner set; no foreign map users.
Maximum serialized source corner error 0.003047 mm. All 15 actual
products and their complete selected source/native-reference scope pass.

The independent IFC kernel re-render is a separate result. For all
15 actual occurrences every kernel vertex belongs to the serialized
vertex set, maximum sampled kernel/direct surface distance .031492 mm,
bounds unchanged. However, Office's three-leaf variant has **two exact
opposite kernel position triples** (area max .0005525 mm², longest
edge .073682 mm, max altitude .014997 mm); remaining 14 occurrences
zero exact reverse triples. Direct serialized source orientations
are exact; the strict *kernel winding* gate does not pass all 15.
Do not claim full viewer/closed-solid certification or enable default
based on these results. A native IFC review surface and its downstream
kernel approximation are different objects.

Both models' exact material/style and quantity/metadata graph
regressions passed, and Housing cached/no-cache actual native IFC
file, diagnostics, takeoff, and color reports are byte-identical.
All 11 scoped Rust tests passed, 759 Python tests passed, ordinary
feature-disabled binary cargo check succeeds. All 12 public models
spanning 2019/2020/2022/2023/2024/2025/2026/2027 preserve the four
normal export artifacts (48 exact); separate 2026 prior selected
review OFF/ON eight exact.

## Measured timing and cache control

[Quiet paired default controls](M20-DEFAULT-REGRESSION-PUBLIC-RESULTS.json):
two alternating AB/BA pairs on RE1 Mechanical and Housing1 (all 32
actual timing artifacts exact). Housing previous median 28.659 s,
candidate median 29.976 s; median paired wall ratio 1.046806
(about +4.7%, few repeats, no acceleration claim). CPU ratio 1.052325;
peak RSS 1,054,764→1,058,072 KiB. Subsecond RE1 timing is noisy and
not interpreted as speedup. Additional cross-version single runs also
preserve exact four artifacts, but concurrent timings are not benchmarks.

[Selected native review source cache timing](M20-NATIVE-CACHE-PERFORMANCE-PUBLIC-RESULTS.json):
two quiet AB/BA pairs per public model, exact v3 source-probe JSONL
bytes across all eight executions. End-to-end selected source extraction
and JSONL serialization median wall reduction **10.806% Office**
(4.235→3.771 s median), **32.905% Housing** (4.665→3.135 s).
All original owner transforms applied separately. This is a selected
source-extraction benchmark, not full conversion speed or general
file parsing. Actual full native Housing cached/no-cache control four
output artifacts byte-identical, same actual IFC SHA. The opt-in cache
uses exact selected owner/carrier/face identity and a strict bounded
allocation; ordinary export never uses it.

Final test status: **759 Python + 11 scoped Rust tests passed**.
Default feature-disabled `cargo check --locked --bin rvt-ifc` passes.
Actual all15 native IFC direct serialization/semantic gates pass;
14/15 downstream exact kernel winding checks pass, one with the two
explicit reversed tiny triangles described above. Default remains
protected. Source-only holdout work cannot be promoted merely because
native face census is complete.
