# M18 raw Hermite source audit (research only)

This probe is deliberately read-only and restricted by source SHA-256 to the two public Nordic concrete models and their known sink IDs. It extracts selected channel 103 graphics at detail level 3 and follows their native instance/symbol relationships. For the selected Geometry carriers containing a Hermite surface, it independently rereads exact schema-declared bounded pointer fields. The resolver distinguishes an owning six-byte pointer, a null pointer, and a schema-declared four-byte external backreference which must resolve uniquely to an object token in the same complete bounded owner. Loop traversal requires correct side, reciprocal owner and successor. No byte scan, arbitrary geometry or cross-owner token matching is permitted.

Hermite node, parameter, envelope, construction flag, orientation and periodicity fields are independently reread from their schema spans, as are saved edge endpoints and interior UVs. Adjacent plane/cylinder parameters are also reread. The Python auditor reconstructs a tensor-product bicubic Bézier control net from native corner points, tangents and mixed derivatives (scaled by physical grid-cell parameter widths). It compares original native edge samples and oriented normals against the Rust evaluator where available; two-sided samples are independent comparisons from native surfaces, not nearest guesses.

A UV join with coincident endpoints is not necessarily a collapsed pole. The auditor computes a numerical control-polygon length upper estimate for the restriction of the bicubic to the UV line in each crossed knot cell. The restriction is a polynomial of degree at most six; its Bézier control polygon bounds arc length in exact arithmetic. Floating arithmetic here is not interval-certified. A long control polygon does not prove a large arc, but prevents using the bound to authorize that join. A short control polygon still does not prove topology, orientation, or reference-body accuracy. The independent nominal-grid Hessian estimate uses control-vector norms of second derivative Bézier nets. It is an estimate for nominal grid rectangles, not a certificate for the emitted clipped mesh.

The existing upstream reader's hermite_second_derivatives computes five by five finite-difference samples and multiplies by 1.25. That is a heuristic: central second differences are exact for univariate cubics in exact arithmetic, but the central mixed difference is not exact for a general bicubic, and a fixed margin on sampled maxima is not a supremum proof. No claimed 0.0005 ft Hermite chord is treated as an analytic guarantee. Earlier RE-460 and M13 found source-evaluation agreement but did not recover a complete, independently validated basin body.

Reproduce locally using pinned public files. Do not publish raw source arrays or per-element data:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m18_hermite_raw
env -u RVT_2085_HERMITE_RECOVERY -u RVT_2085_HERMITE_PERIMETER target/ci/examples/probe_m18_hermite_raw "$OFFICE" 1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office.raw.jsonl
env -u RVT_2085_HERMITE_RECOVERY -u RVT_2085_HERMITE_PERIMETER target/ci/examples/probe_m18_hermite_raw "$HOUSING" 1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing.raw.jsonl
python bimcollect/audit_m18_hermite_raw.py office.raw.jsonl
python bimcollect/audit_m18_hermite_raw.py housing.raw.jsonl
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p 'test_audit_m18_hermite_raw.py'
```

The synthetic tests independently verify evaluation of a nonuniform-grid bicubic with a nonzero mixed derivative, orientation reversal, extrapolation outside the node range, a non-isoparametric restriction across grid cells, and a returning cubic with its endpoints and midpoint coincident despite nonzero arc length. Tests of this narrowly scoped source analysis do not establish native IFC geometric equivalence or closed-solid quantities.

## Measured public result

Both public RVTs were read with layout and saved release 2024. Across all 15
sink roots, 20 distinct current owner/carriers containing Hermite surfaces
were selected. All 735 faces passed exact raw pointer/field resolution; there
were 16,886 successful resolver calls (not unique spans): 4,973 owning,
11,150 external, 763 null. All 122 Hermite surfaces report the native
construction flag true. Only 21 strict parametric faces decoded; 63 had a
model-coordinate trim disconnection, 26 failed UV closure and 12 reported
an open/crossing trim. These are distinct native owner faces, not counts of
exported occurrences.

On 3,269 saved Hermite UV samples, the independent Bézier evaluator and
Rust positions differed at most 2.268e-15 ft. Where both normals exist,
maximum unit-vector discrepancy was 6.517e-13; 14 samples had undefined or
refused normals. Across 495 reciprocal Hermite-related native edges, 1,809
supported two-sided samples had maximum disagreement 0.000129910 ft
(0.03960 mm); 716 neighbor samples remained unscored because the other
surface was not implemented by the independent evaluator. Seven edges did
not have both faces within these measured carriers. Thus neither graph
coverage nor point agreement establishes a closed mesh.

Of 619 raw nearest-end joins, 133 had a gap over 1e-7 ft, with max gap
0.000080504 ft (0.02454 mm). Of 77 jumps above 1e-4 of the parameter range,
seven have coincident endpoint XYZ with a zero arc-length estimate. The
normal at the coincident boundary is singular. The nominal-grid Hessian
estimate for 33 grids was at most 0.000399619 ft; it is not a whole mesh
chord certificate.

## Isolated collapsed-boundary source face laboratory

The seven pole owner faces are five distinct Office owners (placed once in
all eight roots) and two Housing owners (placed once in all seven roots).
Every root has exactly one selected, visible, unfiltered carrier for this
face and a finite saved transform. Each raw face has three edge members.
Two edges cover the bottom and right boundary of the parameter domain, and
the third is a bowed upper edge, with saved v maximum 1.00927642318. It
cannot be replaced by a full rectangular trim. The omitted fourth side is
u=0, v in [0,1]. Across both v cells the exact-rational control-net first row
is constant, so that side is truly a single local point in the decoded
bicubic, not merely coincident endpoints or midpoint. The source topology
of the other two adjacent ruled faces is known, but their geometry was not
source-evaluated in this laboratory.

Treating the native binary64 node values as exact rationals, the inward
normal limit at the collapsed u=0 side is the direction of Pu x Puv. This
follows from P_v(0,v)=0 and the first-order expansion of P_v in u. Its
Bernstein cross-product controls have strictly positive Y with a minimum
1.891595688833681e-6 and the two adjacent v patches agree exactly at the
native middle knot. All limits lie within a conservative 3.992 degree cone
of +Y. Do not replace these parameter-dependent normal limits with a single
normal or weld corners before preserving their corresponding normals.

The isolated Python experiment uses an exact-rational UV triangulation.
It preserves the source upper trim, extends the final v-cell cubic exactly
as required by the saved domain, and clips a refined regular grid against
each linear saved UV trim segment. Boundary-coordinate canonicalization of
source roundoff is at most 3.553e-15 parameter units. Exact-rational areas
of all UV triangles equal the canonical polygon area. The derivative
control-net norms give an exact-arithmetic conservative source-to-linear
interpolant bound on each canonical triangle of at most 0.000486307300 ft
(0.148226 mm); this is a bound against the decoded spline, not against Revit's
reference IFC, and does not include floating-point rounding of emitted
mesh corners. The resulting local floating mesh contains 406 vertices and
719 nonzero triangles per distinct owner face, 5,033 across seven owners.
Only 15 intrinsic zero pole triangles per owner are omitted; minimum
triangle-to-corner-normal dot product is 0.89639789. All coordinates and
normal/triangle checks are numeric diagnostics, distinct from the rational
UV and derivative proofs. Preservation of adjacent face edge stations and
whole-body reference comparison remain separate requirements.

Reproduce the exact source-face lab from the raw local witness files:

```sh
python bimcollect/audit_m18_hermite_raw.py office.raw.jsonl --aggregate
python bimcollect/audit_m18_hermite_raw.py housing.raw.jsonl --aggregate
python bimcollect/audit_m18_hermite_pole.py office.raw.jsonl housing.raw.jsonl
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p 'test_audit_m18_hermite*.py'
```

Eight tests passed: three independent evaluation/path-bound tests, two
positive exact-pole tests and three negative controls for nonconstant
pole tangent, reversed normal and out-of-envelope trim. The public aggregate
contains no raw source points, UV samples, mesh arrays or per-owner IDs.
This lab does not alter the converter, any IFC, or any quantity. It provides
an explicit source-derived route for one otherwise refused face on each
candidate root while withholding all full-body geometry claims.
