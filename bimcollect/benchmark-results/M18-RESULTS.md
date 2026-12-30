# M18 — sanitary fixture native spline and trim recovery investigation

Base commit: `f1e90b151ff09351e1f9a7269aae7e5937ef5ceb` (M17).
Scope is the two pinned 2024/2024 public Nordic concrete RVT and same-save
Revit IFC pairs, 8 Office Pesuallas PA-2 and 7 Housing Allas PA-1 sinks.
All data in committed results are public aggregate measurements. No private
model or output is used here. The ordinary converter and export units
remain unchanged.

## Confirm the actual remaining deficiency

[Reference oracle](M18-HERMITE-REFERENCE-PUBLIC-RESULTS.json) matches all
15 products by their exact GUID, Tag and class, model-local type and
native Body leaves. All records currently export independent 12-triangle
boxes (180 triangles total); reference kernel yields 168,569 triangles.
Eight Office and seven Housing targets are covered (one Office variant
has three rather than five reference leaves). Reference meshes are not
proven closed and are not a volume oracle. Finite-sample world-frame
discrepancy reaches 839.551 mm; the reference-to-box direction reaches
180.445 mm. This is not a shape-only error: all boxes have a lower Z
bound 780 mm below the native IFC mesh while the upper bound matches
sub-micron. No fitted registration, origin correction, or arbitrary
rescaling is used. Independent source-bound/placement proof is needed
before changing a fallback box.

[Independent semantic audit](M18-HERMITE-SEMANTICS-PUBLIC-RESULTS.json)
tests the existing global switch on the actual CLI. All eight default
artifacts match M15 historical hashes. On equivalent no-quantity-recovery
runs, **zero of fifteen sink bodies change**. All 15,512 product
representations, metadata, placements, 13,921 typed quantity
associations, all quantity roots and relationship/type/context/material
graphs remain exact. Four takeoff/color sidecars are byte-identical.
The switch changes 57 refusal lines (15 targets and 42 other products),
and the corresponding diagnostic details only. It is therefore not
an approved geometry recovery or release feature.

## Native source isolation

[Source face and profile census](M18-HERMITE-SOURCE-PUBLIC-RESULTS.json)
independently tests every selected face in 74 carrier occurrences:
1,735 direct faces, including 266 Hermite faces. Current direct face
decode increases from 45 to 146 Hermite faces with the upstream switch,
101 extra individual faces, none lost. This is **not** a complete body
recovery: all fifteen roots retain diagnostics. The carrier-level error
masked unsupported GNurbSpline profiles; direct source enumeration finds
476 distinct current native owner/curve indices, 1,068 profile occurrences,
all open degree 2 or 3 and satisfying the archived M12 structural checks.
Even the Office variant without that curve in its first carrier refusal
contains unsupported spline profiles in later faces.

[Raw Hermite audit](../M18-HERMITE-RAW-AUDIT.md) separately reads exact schema
spans, source loops and native reciprocal edges; no generic trim relaxation.
20 distinct Hermite-containing current owner/carriers, 735 total faces
and 122 distinct Hermite surfaces. All 122 construction flags true; the
independent bicubic control-net evaluator agrees on 3,269 saved UV samples
to 2.27e-15 ft. 495 reciprocal Hermite-related edges, 1,809 scored two-side
UV samples (max disagreement 0.03960 mm), 716 unsupported-neighbor samples
unscored, seven unpaired edges. All 619 native trim joins are examined;
133 exceed 1e-7 ft and the largest model-space gap is 0.02454 mm.
Seven large UV jumps have exactly constant omitted native patch sides.
Native graph reciprocity, sampled agreement and numerical derivative
bounds do not establish IFC surface/solid closure or standard quantities.

### Isolated source-face recovery

The seven exactly constant omitted sides belong to seven distinct current
owner faces, with exactly one selected visible occurrence in each of
the fifteen sink roots. The source-only [pole laboratory](../M18-HERMITE-RAW-AUDIT.md)
proves the omitted side constant from native rational control nets and
a positive nonsingular first-order normal limit. It preserves the
actual bowed third trim (v up to 1.00927642318 in the saved envelope),
not an invented rectangle. Boundary endpoint canonicalization changes
UV by at most 3.55e-15; exact rational UV polygon area is covered.
The conservative exact rational Hessian/chord error upper bound on
this canonical clipped parametric domain is 0.000486308 ft
(0.148227 mm), distinct from numerical output roundoff and native IFC
reference discrepancy. Each distinct face produces 406 numerically
evaluated vertices and 719 nonzero triangles (5,033 total); only 15
intrinsic zero-area pole triangles per face are omitted. Retained
triangle/corner normal agreement is checked numerically. This is an
actual isolated source-face mesh experiment, **not** a complete sink
shape or IFC body export. Two adjacent ruled faces still need source
evaluation and shared-edge parity.

The [independent reference check](M18-POLE-REFERENCE-PUBLIC-RESULTS.json)
regenerates the source mesh from the raw proof, applies the exact native
carrier transform, and compares one exact actual occurrence per distinct
owner with its matched same-save Revit IFC Body and main triangulated leaf.
All seven comparisons have 2,219 samples each; maximum observed
source-to-reference distance 0.143668108 mm. This is a one-way sampled
source-face comparison, not a two-way whole-body equivalence or a continuous
reference bound.

### Source-only NURBS profile laboratory

[Scoped source lab](../M18-NURBS-SOURCE.md) temporarily applies a feature-only
archived patch. The NURBS decoder is accessible only from the explicit
direct-probe wrapper with its exact environment switch. The ordinary
IFC entry point cannot enter it by setting that switch alone. Both
patched switch-off source probes are byte-identical to their original
Hermite-on controls. All 476 scoped rational spline profiles (78 quadratic,
398 cubic) pass 3,404 independent SciPy homogeneous interpolation/derivative
samples at active knots and span interiors; maximum point error
4.55e-13 mm and scaled derivative error 2.16e-13. This verifies evaluation
of the Rust-decoded homogeneous control data, not independent conversion
from raw Cartesian points/weights. The original structural source guard
is a distinct check.

The lab increases actual direct face passes from 610 to 1,334 of 1,735:
474 profile faces and 250 neighboring faces newly pass, no losses.
Remaining 401 direct face refusals: 284 disconnected model-space trim,
45 UV closure, 15 disconnected UV boundary, 41 adjacent-plane curved
edge, 14 shared-surface sample disagreements, two outside envelope.
All 15 roots still report incomplete carriers; assembled partial graphics
remain unchanged. No new complete sink IFC body or standard Qto.

Both public models' ordinary CLI with the isolated lab environment
variable set match all eight historical default artifacts byte-for-byte.
After the lab run its patch was reversed: all 273 original source files
and the original direct probe were verified byte-identical to their
pre-lab versions. Only research patch, audit scripts, tests and aggregate
results are published. All 658 Python tests passed.

## Next

Port the exact constant-pole face experiment to the selected native
research route, with independently matched adjacent ruled profiles;
resolve reciprocal shared-edge stations, starting with the distinct
carrier 417's four remaining failures. Do not turn the source-only
lab, globally widened tolerances, or partial graphics into a default
IFC representation. Require exact owner, complete native selected
carriers, same-save reference Body and unchanged quantity associations.

### Raw record-box provenance

[Independent source record bounds](M18-SINK-RECORD-BOUNDS-PUBLIC-RESULTS.json)
match all fifteen actual fallback boxes to the precise, current native
partition stream and byte offset selected by the exporter. Actual box
bounds differ by at most 0.000738340 mm from raw native records. Each
native channel-102 draw origin Z equals the raw lower bound exactly,
while the visible Revit export begins 780 mm higher. Source/native IFC
draw axes agree within 1.503e-7 vector units; origins use different local
frame conventions. In Housing, all seven roots have 2–3 raw placed frames,
six have identical box copies and one has a conflicting historical copy.
Exact selected byte provenance, not choosing the most convenient box,
resolves every actual export. The oversized fallback is therefore a
source envelope limitation, not a STEP writer height arithmetic error.
No speculative box shrink or source pose correction is made.
