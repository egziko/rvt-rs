# M17: exact native urinal carrier and junction witness

**Status:** isolated read-only source investigation. No default converter,
geometry, source admission, export units or quantities changed.

M13 and M14 established the two actual negative public Autodesk 2023 terminal
instances (543319, 593903) and an already-admitted duct-fitting control
(419137). Earlier M13 had exact collapsed Point/Arc local strips but the
published earlier native reference comparison missed the strict 0.3048 mm
sample gate by 0.720662 mm at a plane/cylinder junction; that reference file
is unavailable. Prior M14 found no admissible alternate ruled-neighbor seam.
This pass fills the source edge-identity gap without recreating a reference
or broadening the measured native duct-fitting category gate.

## Reproduction and pins

- Base source: M16 `f4a106893a2c74675d162d85bc02b34bd9fcd88f`.
- Autodesk's public Revit 2023 basic MEP sample:
  `https://revit.downloads.autodesk.com/download/2023RVT_RTM/Docs/InProd/rmebasicsampleproject.rvt`,
  30,797,824 bytes, SHA-256
  `5b2331579140cc621d23b5642d24b2b7bbb6727e26610156962909d725e44e6a`.
  Saved/layout 2023/2023; not redistributed. No corresponding native IFC
  archive is available to this work.
- The optional generated baseline is the pinned M17 IFC (not a native
  reference), SHA-256
  `c04015106fea368a2f434d4ee6c7b6af0f16dd4183e182dd369af3e2586eaeac`.
- Measured direct rustc linking used the M17 V2 feature library, Rust 1.101.0;
  all executable, source and local probe-output hashes are pinned in
  `benchmark-results/M17-URINAL-SOURCE-RESULTS.json`. The probe does not
  enable or depend on the isolated M17 WC research switch.

~~~sh
cargo build --locked --profile ci -p rvt-probes --example probe_m17_urinal_topology
target/ci/examples/probe_m17_urinal_topology "$PINNED_AUTODESK_RVT" > native.local.jsonl
python bimcollect/audit_m17_urinal_topology.py native.local.jsonl --baseline "$PINNED_GENERATED_IFC"
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p test_audit_m17_urinal_topology.py
~~~

NumPy is required; IfcOpenShell 0.9.0.post1 is needed only for the optional
generated baseline check. Keep raw source mesh, pointer evidence and output
rows local. The committed result is an aggregate on the public controls.

## Exact native graph and placement witness

The standalone Rust probe checks the full public source digest, current
channel-103 owner bodies and consumed bytes, independent source-object field
re-decode against schema declarations and exact pointer/array-member offsets.
Owning pointers require their raw token, class tag and unique GraphEdge.
External pointers require the raw token and a unique expected same-owner
object. Every Geometry face and edge-vector member is included; every
native edge is independently linked back to its opposite face and closed
loop successor, with the complete Geometry edge vector equal to the loop
edge set. Empty Geometry carriers require three exact raw four-zero-byte
vector counts, independently re-read in the relevant inherited schema.

Native graph reciprocal closure does not certify polygon or solid closure.
The independent Python audit validates reciprocal rows, loop successors and
full decoded local/placed face counts. Every actual source face mesh's
ordered indices and local vertex coordinates, evaluated under the exact
selected native rigid transform (with mirrored winding handled), agree
with the decoded placed primitive sequence; no fitted registration.

| Actual source control | Nonempty carriers | Exact empty carriers | Faces | Loops | Reciprocal edges | Placed triangles |
|---|---:|---:|---:|---:|---:|---:|
| 419137 duct fitting | 3 | 1 | 30 | 30 | 48 | 612 |
| 543319 urinal | 5 | 1 | 52 | 54 | 124 | 860 |
| 593903 urinal | 5 | 1 | 52 | 54 | 124 | 860 |

All 13 nonempty carriers have complete declared edge lists, no
native boundary/external/mismatched incidences, and no refused local faces.
All 134 source face parts and 2,332 ordered triangles match their decoded
placed records with measured rigid-coordinate residual 0 mm. These source
meshes are **not** the released urinal IFC bodies: the optional baseline
independently finds unique direct record-geometry Psets and actual
rectangular-profile extrusions for the two urinals
(0.445 × 0.450 × 0.661863 m), with their exact collapsed-category refusal.
The duct-fitting control exports a source-derived mapped mesh.

## Exact native Plane/CylSurf junction identities

For each urinal, 40 of its 124 native reciprocal edges are Plane/CylSurf;
the other pairs are 8 CylSurf/CylSurf, 64 Plane/Plane, and 12 Plane/RuledSurf.
The 40 exact native edge rows each carry the two saved UV parameter columns.
Independent raw plane/cylinder evaluation of the 264 edge samples agrees
within 1.183e-11 mm per occurrence, without fitted registration.

The audit extracts each local polygon face boundary by exact vertex
coordinates, then only accepts a unique opposite-directed pair of mesh
segments within the stated 1e-8 ft numerical witness. A segment must be
analytically on both respective carriers and must belong to exactly one
raw native edge's measured monotone parameter interval. The mate must
agree separately. Every edge's complete interval must be covered with
no gaps or overlaps. Each urinal passes all 40 edge intervals and 320
shared opposite mesh segments. The maximum parameter residual is
1.278e-14 (angular or axial parameter units depending on the edge).
No source or mesh coordinate is moved, welded, or generated by this audit.

For a non-axis-parallel plane, the cylinder intersection is analytically
an affine circle `C + A cos(u) + B sin(u)`. The corresponding affine arc/chord
distance is bounded numerically by
`||[A B]||₂ · 2 sin²(Δu/4)`, plus the maximum actual endpoint
deviation on both faces, with a small numerical norm slack.
Straight cylinder generators have zero intrinsic chord sag. All evaluated
intervals have angular span at most π; incompatible or ambiguous curve
intervals are refused. The maximum numerical bound is
**0.291997575 mm** for the 320 actual matched junction segments of
each occurrence. This is not formally machine-directed rounding or an
independent continuous native-IFC surface theorem, and covers only the
proved polygon junction segments, not the adjacent surface interiors
or complete body. Sixteen synthetic controls passed.

## Decision and next diagnostic

This is a stronger exact native adjacency witness than the earlier
coincidence-only M13 plane/cylinder diagnostic, and it measures the same
order of chord deviation. The previously measured 0.720662 mm native IFC
junction residual is not explained by this isolated numerical
source-intersection bound. It does **not** qualify category-gate relaxation,
closure, solid volume, Qto, a geometry edit, or an exported visual repair.
The next specific diagnostic is a matched native-export junction/surface
comparison on the proved edge identities, plus the other raw native edge
families and surface interiors. An absent same-save reference is still
an actual blocker to that whole-shape claim.
