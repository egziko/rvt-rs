# M16: local exact-position-partition precision experiment

M15 established that 117,912 of 117,952 exact zero-area serialized
triangles had exact nonzero dyadic cross products immediately before
writing, but globally raising precision to twelve decimals introduced
6.81 times as many exact-position boundary edges in the suspect sets.
This experiment asks a narrower question: can any **three-distinct-position
collinear** triangles be restored by refining only whole existing coordinate
equivalence classes while proving that every within-set exact-position
edge incidence stays unchanged?

## Scope and reproduction

This is a read-only simulation against the pinned M15 sparse pre-writer
witness, not a Rust writer or generator patch. Run the M15 witness
instrument and matching fixed-clock conversion; store the uninstrumented
and instrumented IFC, diagnostics, takeoff and colors as described in
[M15 exact degeneracy](M15-EXACT-DEGENERACY.md), with instrumented stderr
named `witness.log`.

```sh
python bimcollect/audit_m16_local_precision.py /path/to/baseline /path/to/witness
python -m unittest discover -s bimcollect -p test_audit_m16_local_precision.py
```

The tool verifies all four artifact hashes, exact IFC point-list identity,
ordered faces and every supplied witness coordinate against its six-decimal
STEP token. It independently requires a matching witness for every exact
zero-area face set, rejecting missing, duplicated or unexpected witnesses.
No output IFC or raw witness data is published. The experiment is local to
witnessed face sets only.

## Conservative gates

* Use exact integer coordinates on a common twelve-decimal metre grid.
  Only three-distinct-position zero-area faces can seed a transaction;
  two-position/repeated-coordinate faces remain zero by construction,
  because separating them would split an existing coordinate equivalence
  class. No vertex index, normal, material, connectivity or face order changes.
* Quantize exact same float64 feet-to-metres product used by the writer at
  nine or twelve decimals. Every member of a candidate six-decimal
  equivalence class, including unused point rows and distinct indices
  from other faces, must quantize to one identical finer position.
* Try the smallest subset of eligible groups first in deterministic
  precision and lexicographic order. Previously admitted group positions
  are frozen; any proposed merge with another original position class is
  refused. Every refined coordinate component moves at most half a
  micrometre and is no farther from its exact dyadic metric point.
* For **every** affected originally nonzero triangle, require nonzero
  orientation and area relative to both baseline and exact pre-writer
  coordinates: area ratio in [0.99, 1.01], exact normal cosine squared
  at least 0.999695 (about one degree, positive dot product). For every
  original zero that becomes nonzero (seed or neighbor), require the
  same limits vs. exact pre-writer dyadic metric cross product, with
  an independently exact nonzero feet cross product. A feet-zero triangle
  revived only by unit-conversion roundoff cannot qualify. Previously
  recovered faces remain nonzero and match source. These are strict
  research thresholds, not native tolerances or geometry claims.
* Independently check a full one-to-one correspondence of old and new
  exact-position classes, including all unused point rows, and a full
  before/after edge-incidence count plus zero-transition census.
  Consequently every abstract position-edge key and ordered incidence
  maps by a bijection; the arbitrary coordinate ordering of a diagnostic
  pair does not change the undirected multiplicity or winding anomaly.
* Keep mathematically admitted candidates distinct from semantic owner
  candidates. Require closure unspecified (pinned writer's default
  ordinary direct tessellation) and use M15's independently checked raw
  inverse and unique direct nonfeature Body owner gate. Mapped/shared
  representations, closed cuts, alternate face-index consumers and
  missing owners cannot be treated as uniquely editable candidates.

The tool reports position-group split/merge counts (always zero in a
successful proof), exact maximum displacement component in picometres,
squared displacement in square picometres, and maximum touched original
nonzero face relative squared-area difference and cosine-squared loss
in parts per million (ceil, exact integer arithmetic).

## Why this is not a geometry modification

A preserved within-set coordinate partition proves **combinatorial**
edge-incidence equivalence, not exact physical geometry, lack of new
intersections, source part/run identity, cross-set seams, watertightness,
native Revit surface accuracy or permission to alter a shared representation.
The tiny refined areas may be arithmetic artifacts of earlier transforms.

M15 demonstrated that the existing repeated-mesh grouping compares
six-decimal coordinates. Increasing actual writer precision would have
to be coordinated before mapping selection; otherwise a shared map
can silently choose one owner's finer coordinates even when every
owner matched at six decimals. This read-only experiment therefore
cannot promote a writer change, even for a nonzero admitted count,
until native/source material-node/face provenance, actual repeated map
identity and complete surface acceptance are established.

Fifteen synthetic tests include successful refinement with an unchanged
position partition, whole-class alias treatment, repeated-position
refusal, unstable unused aliases, adjacent nonzero surface area
regression, exact native-zero and tiny-area refusals, direction/area
integer gates, merge/split refusal, invalid face, missing-zero witness,
ordered sparse matching and missing/duplicate sparse records.

## Measured public-model results

All seven public RVT source pins and all 28 baseline versus combined
witness/instrumentation IFC, diagnostics, takeoff and color artifact
hash pairs matched. The complete sparse audit covers 225 suspect sets,
1,026,003 triangles and 1,800,201 point rows. 117,857 of the 117,952
baseline zero triangles have repeated positions and cannot qualify under
this policy. Only 95 have three distinct collinear positions.

| Fixture | Repeated-position zero | Three-position collinear | Locally restored (hypothetical) | Unique direct Body |
|---|---:|---:|---:|---:|
| RE1 Mechanical | 566 | 0 | 0 | 0 |
| RE1 Plumbing | 952 | 0 | 0 | 0 |
| RE1 Architecture | 309 | 0 | 0 | 0 |
| RE1 Electrical | 0 | 0 | 0 | 0 |
| Nordic Office | 9,339 | 24 | 3 | 3 |
| Nordic Housing | 2,590 | 13 | 4 | 4 |
| Autodesk 2023 | 104,101 | 58 | 3 | 3 |
| **Total** | **117,857** | **95** | **10** | **10** |

Ten transactions across seven direct Body sets admit local twelve-decimal
refinement (none at nine decimals), restoring 10/95 collinear faces,
updating 26 whole equivalent-position groups (77 point rows), touching
185 distinct-within-set faces. Zero group splits/merges, zero newly
degenerate triangles. Maximum component displacement 486,443 pm
(0.486443 micrometres), maximum squared displacement 275,983,003,705 pm²,
maximum existing nonzero face squared-area relative change 12 ppm and
normal cosine-squared loss 1 ppm. The remaining 85 collinear seeds are
withheld. Refusal counters represent attempted transactions, not disjoint
counts of faces.

### Native-source provenance cross-join

```sh
python bimcollect/audit_m16_local_provenance.py /path/to/baseline /path/to/witness
python -m unittest discover -s bimcollect -p 'test_audit_m16_local*.py'
```

The optional audit-only cross-join uses the M16 native trace (M16S/M16E)
and local internal transaction plan in memory. It independently checks
the same four artifact hashes, actual emitter role, unique direct Body
owner, full exact pre-writer mesh hash, exact zero ordinal/index/coordinate
ledger digest, and source primitive triangle/vertex/material ranges.
No raw candidate coordinate, index, owner ID or plan is emitted.

All ten geometrically admitted seeds map to directly emitted exact
Geometry:Plane primitives with constant world normals (7 spaces, 1 wall,
2 slabs). However, **every** transaction touches faces or raw point rows
outside its seed's native primitive. All ten lack explicit per-face
material/run evidence; intrinsic and normal bits cover only 10 of the 199
transaction-wise touched face occurrences (the ten suspect seeds, not the
adjacent nonzero faces). Thus **zero** pass the strict source gate.
Repeated material/refusal categories overlap, not disjoint counts.

Do not refine the actual IFC, even as a review copy, based on this result.
The next positive route is a complete cross-primitive intrinsic vertex and
face witness with native join/normal/material identity, rather than
weakening the partition or source gates. The separate M16 generator-lane
experiments may address other native-source degeneracies.

All 19 synthetic source/precision tests passed. See the
[pinned public aggregate](benchmark-results/M16-LOCAL-PRECISION-PUBLIC-RESULTS.json).
