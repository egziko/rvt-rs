# M16 — native primitive origins and local repair feasibility

Base: `783e4b4d002d282509d4ace37a58a2a214fc1dcd` (M15).
All seven public RVT sources match their pinned hashes. Default binary
reproduced the previous SHA; a separate source-witness build with M15 and
M16 switches enabled reproduced all 28 IFC/diagnostic/takeoff/color
artifacts. Independently, all 28 default output hashes also matched the
M15 published manifest. Raw coordinate and native object logs remain local.

## Native origin and the scale of the warning

[Native source trace](../M16-NATIVE-SOURCE.md) identifies the actual writer
emitter, joins ordered triangle and coordinate bits to native saved-body
primitive ranges, and guards map representatives rather than attributing
their geometry to all mapped instances. All 117,952 exact serialized
zero-area faces were attributed; 117,912 were already nonzero in the
intrinsic tessellated primitive, remained nonzero through world/local
transforms, and collapsed only during STEP serialization. The remaining
40 are four cylindrical faces of one railing body. The principal
warning source is 102,961 duct-segment cylinder triangles, not the pipe
fitting duplicate-position warning class investigated in M15.

[Exact sliver area audit](../M16-SLIVER-AREA.md) independently measured
117,912 nonzero lost facets: approximate summed prewriter facet area
5.468961 mm², rigorous rational L1 upper 7.088702 mm²; every altitude
to the longest edge below 0.728 µm. The total counts serialized mesh
representatives, not every mapped occurrence, and is **not** a native
surface quantity or enclosed-volume estimate. 117,702 triangles have
exact prewriter dyadic surviving edge support, but only 13,118 share
the same index support. Equal positions do not establish face identity,
safe welding or valid material/normal equivalence. No blanket precision,
tolerance, removal, or quantity adjustment is justified.

## Local topology-preserving candidate gates

[Local precision and provenance](../M16-LOCAL-PRECISION.md) tests exact
coordinate-group identity, full edge incidence, bounded movement, area
and normal orientation against both source and baseline, and unique direct
Body ownership. Ten of 95 distinct-collinear triangles are mathematically
recoverable (three Office, four Housing, three Autodesk), with no new
zero area, position-group split or merge. None passes the stronger
native primitive/material/intrinsic-neighbor gate: all touch source
primitive boundaries; no explicit material/part-run evidence and no
complete intrinsic support for touched nonzero neighbors. No IFC copy.

[Diagonal/source cross-join](../M16-DIAGONAL-SOURCE.md) independently
found 43 individual mathematical alternative diagonals for the 95
distinct-collinear faces. All have an exact matching unique direct
Plane source primitive and constant world normals. None has the
nonzero mate's intrinsic/world coordinates in the sparse trace or
native material/part-run evidence. No edit is admitted; the proposals
are not combined or assumed nonoverlapping.

## Actual native cylinder grid case

[Source grid replay and generator witnesses](../M16-LOCAL-GENERATOR-WITNESSES.md)
independently decoded and re-tessellated all four actual railing cylinder
faces. The adjacent regular and saved trim angular knots differ by about
1.22e-12 rad, barely above the pinned generator's dedup threshold; six rows
evaluate to bit-identical XYZ at both knots despite subtly different
normal vectors. This is not a multi-loop strip half-quad or an exact
duplicate native UV. The strict bit-identical removal gate refuses.
A separate source-only trim-anchor-preserving review candidate redirects
only redundant regular-column indices, retains all original rows and
the 240 surviving nonzero triangle XYZ/winding/order, and removes 40
exactly collapsed triangles. The full point/normal arrays remain, but
60 surviving corner normal indices redirect to the saved trim normal
(max angle about 1.23e-12 rad). Original chord bound, signed geometric
boundary, exact vector area and signed tetrahedral numerator preserved.
No native reference surface fidelity or general rounding fix is claimed.

## Actual opt-in converter review

A second isolated build adds the explicit full-intrinsic-signature-gated
[rectangular cylinder grid review patch](../research/m16-cylinder-grid-trim-review.patch).
The external runner pins the source file; the patch requires selected original face index and full
ordered vertex/normal/triangle SHA-256, single-loop rectangular grid,
regular knot versus saved trim knot distinction, bit-identical evaluated
XYZ along every row, preserved original chord bound and a bounded
normal discrepancy. The switch is disabled by default. This is restricted
to public-fixture review, not a general tolerance or production feature.

Actual Office RVT conversion with the four proven signatures succeeded:
one unique direct railing IFC face set reduced from 10,532 to 10,492
triangles with **40 to zero exact serialized zero-area faces**.
The exact predicted original-index removals and aliases agree with output.
All 10,492 nonzero faces retain ordered serialized coordinates and winding;
signed geometric boundary unchanged. All 711,064 other STEP lines and
diagnostic, takeoff and color artifacts are byte-identical. Native triangle
normal aliasing has the measured tiny discrepancy; no claim of bit-identical
normal selection or reference-equivalent geometry is made. Independent
validator checked unique direct Body ownership and unchanged material
association, not merely the line count.

Four off/no-hit controls (Office disabled, Office nonmatching signature,
RE1 Mechanical and RE1 Architecture with the Office allowlist) produced all
16 exact default artifact hashes and zero review events. No default
converter change; the actual tested switch is archived, not applied to
production source. These correctness conversions are not speed trials.
See [the actual pinned lab aggregate](M16-CYLINDER-LAB-PUBLIC-RESULTS.json).

## Regression and next

469 Python tests passed (95 new tests since M15), including exact
source-grid, precision, area, source join and lab controls. The three
temporary applied research patches were reversed, all six touched source
files matched the pinned source archive exactly, and only standalone tools,
tests, research patches and public aggregate results are included.

Next: evaluate the actual duct-cylinder near-coincident geometry at
regular/saved trim stations and native analytic topology. A replay of
494 RE1 mechanical SurfRev suspect edges already shows both endpoints are
distinct saved trim samples, so cannot be treated as redundant generated
regular knots. Native reference IFCs remain required before accepting
generalized geometry/quantity changes.
