# M17 — MEP shape recovery and native interface evidence

Base: `f4a106893a2c74675d162d85bc02b34bd9fcd88f` (M16).
All seven pinned public RVT baseline conversions reproduced their 28
M15/M16 IFC, diagnostics, takeoff and color hashes. No private source or
derived data is included. New geometry work is explicitly selected
and experimental; ordinary converter source and export units unchanged.

## Prioritize real MEP fallbacks

[Inventory and public results](../M17-MEP-INVENTORY.md) classify actual
emitted BodySource, mapped/direct representation and scoped native type
evidence, not a shape-accuracy claim. 4,856 public MEP occurrences:
4,769 source-declared shapes, 87 independent fallback boxes (54 Office
sanitary, 29 Housing sanitary, two Autodesk urinals, two RE1 Electrical
proxies); 12 model-local native type groups. Both RE1 mechanical/plumbing
models have no actual independent fallback, so they serve as positive
controls. All 54 Office sanitary fallbacks matched the pinned native IFC
GUID, Tag and class, with reference Body items present. Fifteen remaining
Hermite-only sink occurrences across two distinct types are the next
bounded opportunity; 41 further Hermite cases have additional trim
blockers and must not be promised by a Hermite-only fix.

## Actual two-placement sanitary recovery

The [mixed native surface lab](../M17-MIXED-WC-REVIEW.md) is an archived
feature-gated patch behind the selected review CLI; no default enable.
The first experimental gate refused both because the analytic faces and
faceted leaf are different exact source owners. Independent semantic
audit confirmed only the two refusal notes changed, not geometry or
quantity. The tightened V2 gate requires exact current source root,
shared leaf owner and distinct per-root analytic owner hashes, exact
carrier/face/triangle tuple census, and only the two explicitly selected
pinned 2024/2024 public WC occurrences. The external runner pins the
source RVT SHA. It rejects missing/extra IDs, wrong release/layout,
ordinary switch-off 2024 request and simultaneous quantity recovery.

Actual V2 review IFC recovered both bodies and no others: 976 directly
serialized oriented source triangles per placement, 1,952 total rather
than two bounding boxes. This reduces Office scoped boxes 54 to 52
and adds two **review-only** shapes; source-declared count 316 unchanged.
Both are unshared direct nonclosed Body surfaces. No new Qto.

[Independent native-reference/source proof](../M17-WC-REFERENCE-REVIEW.md):
all original oriented source triangles correspond continuously within
0.00089461 mm after STEP serialization. Both authored leaves cover all
332 native polygon partitions; continuous candidate to native leaf bound
0.00088011 mm. Worst sampled discrepancy to native reference fell from
346.381712 mm to 7.789525 mm, principally previously measured coarse
native reference cylinder chord sag, not a proof of whole-body zero
error. Independent kernel tessellates 940 per body versus 976 direct
triangles; omitted 36 include exact serialized zero triangles and small
nonzero nonduplicate microfacets. Direct IFC still retains all source
triangles. Native reference and candidate are nonclosed.

[Independent full semantic/visual/diagnostics gate](../M17-MIXED-SEMANTICS.md):
13,742 product identities, metadata and placements identical, 13,740
unrelated representations, 12,664 Qto associations, all quantity roots,
type/relations/context/units unchanged. 1,093 material definitions,
814 styles/styled items/material definition representations and 778
material relationships unchanged. Only exact two-target diagnostic
delta and explicit research provenance admitted. Takeoff and color
reports byte-identical. All five no-review runs (original, V1/V2 off
and V1/V2 switch without ids) matched all 20 pinned artifacts. V2 five
invalid requests refused before IFC output. The source files touched
during the isolated build were reversed and independently verified
byte-identical to their pinned original archive; publish only research
patches and audit utilities.

## Native analytic topology for future local seam recovery

Both sanitary placements' respective analytic source carriers have
12 native faces (3 planes,9 cylinders), 30 reciprocal native edges,
12 loops and zero native graph boundary/mismatch; 505 raw pointer-span
witnesses independently resolved. Every original paired UV sample is
retained in both neighboring meshes, with max two-side difference
2.31e-11 mm, yet independent meshing leaves 305 bad quantized oriented
edges. Each occurrence has 78 paired native intervals, 42 boundary
chain discrepancies (36 station count differences), sampled max
0.0912703 mm. This directs work toward joint source-supported boundary
station refinement (particularly faces 45/60 and 48/60), not blanket
welding. Shared authored leaf is independently open. Source graph
closure is not actual surface/solid closure.

For the two Autodesk urinals, [independent source topology](../M17-URINAL-SOURCE-TOPOLOGY.md)
confirms 52 faces, 54 loops, 124 reciprocal native edges and 860 correctly
placed source triangles per instance. All 40 exact native plane/cylinder
junction edges per instance match 320 opposite mesh segments; numerical
analytic arc-to-chord bound 0.291998 mm only for these junctions.
Earlier native comparison discrepancy 0.720662 mm remains unresolved,
no same-save reference for these public source files; keep the category
gate and fallback. No whole-shape or volume promotion.

## MEP connector interfaces

[Independent interface audit](../M17-MEP-INTERFACES.md) used exact native
owner/index GUID identity and declared native source/site/WCS transforms,
no fitted registration. RE1 native comparison IFCs say Revit 26.2,
IFC2X3 Shared Coordinates; RVTs are release 2025 so comparison is
cross-release diagnostic only. All 410 matched IFC port centers agree
within 0.003520 mm, flow and axis agreements measured. Independently
reread 226 raw FamilyInstance connector frames; 224 appear in both
exports and source-to-generated center max 0.001111 mm. Both reference
and converter omit two tank endpoints, and 199 exported reciprocal
links agree with native exact source topology. No standard quantity
sets in the reference; no quantity oracle or geometry repair claim.
All 102 fitting/terminal bodies are saved-graphics shape controls;
body extent endpoint max 2.518 mm and sampled mesh bidirectional
differences reflect different tessellation, not exact whole-shape proof.

## Next

Investigate the 15 Hermite-only sink fallbacks across two native types
(first Office type has pinned same-save reference). Independently
validate source shape, exact placements and quantities; don't treat
the 41 compound Hermite/trim refusals as solved by a simple surface
decoder. Source-authored reciprocal boundary synchronization on the
two WC analytic carriers is a complementary research target. Keep
the default converter, units and standard estimating quantities safe.

## Tests and artifact gates

588 Python tests passed (119 added since M16), plus four direct Rust
source-frame tests and independent native connector report reread
checks with seven mutation controls per RE1 source. Actual seven
public default runs passed all 28 prior artifact pins. Five actual
no-selection/default controls across both laboratory binaries passed
all 20 artifacts. V1 refusal and V2 successful review output were
each independently checked with explicit diagnostic delta rules.
