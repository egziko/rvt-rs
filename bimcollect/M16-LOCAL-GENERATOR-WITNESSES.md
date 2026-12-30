# M16: exact source-local generator hypotheses (research only)

The M15 result distinguished repeated positions from three distinct exact
serialized points on a line. Most of the 117,952 zero-area warnings were
coincident position cases; only 95 were three-position collinear faces.
Changing coordinate precision globally recovered warnings but split many
previous position groups. This investigation instead considers two very
limited generator-local operations. Neither alters a model or its IFC.

## Exact planar diagonal-pair witness

`audit_m16_diagonal_flip.py` reads only the M15 sparse witness sets, matching
ordered faces and six-decimal emitted coordinate tokens, and checks all four
baseline and instrumented IFC/diagnostics/takeoff/color hashes. It does not
move coordinates or propose welding. On a serialized three-distinct-point
zero-area triangle it searches the three existing **index** edges for an
oppositely wound neighboring nonzero face. An exactly shared index edge
must appear twice and form a four-distinct-index quadrilateral.

The two old triangles and two proposed new triangles must cover the same
oriented planar quadrilateral. Strict convexity, coplanarity and nonzero area
are established on exact binary64 dyadic coordinate values both before and
after the writer's feet-to-metres multiplication. On the actual six-decimal
integer micrometre grid, weak convexity is allowed: the existing collinear
triangle has zero area, but both proposed triangle area vectors must be
nonzero, have the same orientation and sum to the same exact area vector as
the originals. The outer signed boundary is unchanged exactly.

The prospective old and new diagonals and facets are checked against the
whole serialized face set at both index and exact-position identity.
Existing alias seams, extra adjacent faces, a new diagonal already in
use, or duplicate position/index facets all refuse the proposal.

This is an **individual mathematical pair witness**, not an authorized
edit. The source-native face and region material, per-vertex normal values,
map owner, actual analytic face support and interaction with any other pair
must also match. These are not proven by M15 pre-writer logs. The output
does not claim native surface fidelity, closure, or quantity accuracy; no
face is admitted for a write even if its mathematical pair passes.

```sh
python bimcollect/audit_m16_diagonal_flip.py /path/to/baseline /path/to/witness
python -m unittest discover -s bimcollect -p test_audit_m16_diagonal_flip.py
```

The baseline and witness directories contain `model.ifc`,
`diagnostics.json`, `takeoff.json`, and `colors.json`; witness-directory
`witness.log` contains the exact pre-writer rows. Complete sparse coverage is
independently established by the M15 degeneracy auditor, not inferred from
these sparse rows alone. 12 unit/integration controls passed.

## Native cylinder multi-loop strip half-quad hypothesis

Source inspection of `src/research/native_saved_mesh.rs` finds that
`cylinder_face_with_shared_edges` uses `band_mesh` for multi-loop cylinder
faces. It emits fixed triangle pairs over each strip between lower and
upper ring crossings. Both halves are currently included unless **both**
end widths fall within the existing strip tolerance. If one end's lower and
upper **UV values are bit-identical**, that half has an explicitly repeated
evaluated generator parameter vertex, distinct from final STEP rounding artifacts.

`research/m16_cylinder_band_exact.py` is a synthetic pure proof kernel for
that restricted case. It asks for the exact existing four UV, evaluated
XYZ and normal vertices in generator order. It refuses nonfinite inputs,
inverted spans, both-side skips, non-identical binary64 UV, conflicting
evaluated coordinate or normal bits, or a zero-area survivor. In either
winding orientation, omission of the one exact-zero half must preserve the
signed boundary in the joint UV/XYZ/normal equivalence relation, not raw
index-edge chains or material part-run identity. No values
are perturbed and the surviving triangle retains its original ordering.
There is no additional near-zero tolerance. 11 synthetic tests pass.

This kernel does not prove that the seven public models hit this native
generator branch; an occurrence-level UV witness must still tie any actual
face to `band_mesh` rather than infer it from surface class alone. It is not
a production removal rule. Exact zero mathematical area is not sufficient
to assert bit-identical computed quantities: upstream oriented-volume sums
use floating triple products, part triangle counts must follow the actual
generator output, and repeated-mesh maps may depend on ordered representation.
Any future opt-in requires full native identity, complete output parity of
quantities/diagnostics/color and unaffected IFC entities, and shape-specific
source/reference verification. No default geometry or quantity code changes.

## Actual diagonal results

All seven public M16 witness conversions match the original four artifact
hashes per model. Across 225 sparse face sets the audit re-observed 117,952
exact-zero triangles, of which 95 had three distinct serialized points.
All 285 possible edge attempts were examined. 43 distinct zero faces
each had one preliminary exact mathematical pair witness (17 office,
7 housing, 19 Autodesk); no actual edit. The independent
[diagonal source cross-join](benchmark-results/M16-DIAGONAL-SOURCE-PUBLIC-RESULTS.json)
further matched all 43 to the same native Plane primitive and constant
world normals, but lacked the adjacent nonzero mate's full intrinsic
witness. They remain individual, not simultaneous repair candidates.

## Actual native rectangular cylinder strip mechanism

The M16 native source audit found all 40 intrinsically zero triangles on
four single-loop `Geometry:CylSurf` native railing faces in the public
Nordic office model. The original band-mesh hypothesis **does not apply**:
these are rectangular 8-column by 6-row grids (48 vertices, 70 triangles
each), not the multiple-loop band route.

The separate `probe_m16_native_grid` research example re-read the four
specific source-native faces from their exact channel-103 complete bounded
graph. It replayed the pinned rectangularity test, chord-derived
`tessellation_axis`, vertex/normal evaluations and ordered grid triangles,
matching **all 192 vertex/normal rows and 280 triangle indices exactly**.
The audited 40 collapsed triangles matched their actual M16 source trace
by face, triangle ordinal, original corner indices and intrinsic XYZ bits.
There was no source region or part-run ambiguity on the selected face.

In every face, one `u` interval consisted of a pure regular generator
knot and a distinct pure saved trim knot. Its positive angular width was
1.2217–1.2252e−12 radians, just above the current 1e−12 axis deduplication
threshold. The radius was 0.0082021 ft (0.0025 m), making the arc width
3.0542–3.0631e−15 m. All six evaluated XYZ pairs in the two columns were
bit-identical, but their normals were not. The cause is thus numerical
evaluation of a genuine, extremely small parameter interval, not repeated
native indices or a multiple-loop band cusp. A blanket increase to the
axis dedup tolerance would also choose the wrong knot on two of these
faces, where the regular knot precedes the saved trim knot.

The read-only `audit_m16_native_grid.py` models one narrow mathematical
review candidate: retain the saved trim knot, redirect only the redundant
regular column's indices to the corresponding bit-identical XYZ trim
vertices, and remove the now collapsed strip's two triangles per row.
The original vertex and normal arrays remain unchanged. The original
saved trim anchors and angular chord step bound are preserved on all four
faces. The review candidate removes all 40 zero triangles and preserves
all 240 nonzero triangles' exact ordered XYZ triples, winding, facet
multiplicity, signed geometric boundary, redirected index boundary, exact
oriented area vector and signed tetrahedral numerator. The latter is an
open-surface arithmetic witness, **not** a closed-body volume or actual
quantity result. 60 surviving triangle corners redirect to a saved
trim normal with maximum component discrepancy 8.665e−13 and maximum
native/world angular discrepancy 1.226e−12 rad; this passed the explicit
research-only 1e−9 review cap. The analytic source surface area of each
tiny removed parameter strip remains positive (4.0621–4.0739e−15 m²).

The candidate therefore passes the position/area/topology mathematical
review but fails strict native parameter and normal bit identity. The source-only kernel itself is
**not an actual IFC or production repair**; it rewrites neither native
source nor generated files. The separate pinned laboratory conversion below
tests the actual emitted IFC. Native geometry and quantity acceptance would require
the actual opt-in conversion, mapped/part/material semantics, complete
report parity, and reference comparison. The separate band hypothesis
remains a synthetic refusal/positive-control exercise only.

The direct probe takes explicit private-to-the-local-test owner:face
selectors from the actual M16S witness (not guessed geometry):
```sh
cargo run --locked --profile ci -p rvt-probes --example probe_m16_native_grid -- \
  source.rvt OWNER:FACE OWNER:FACE > grid.local.jsonl
python bimcollect/audit_m16_native_grid.py grid.local.jsonl witness.log
python -m unittest discover -s bimcollect -p test_audit_m16_native_grid.py
```
The local trace and probe output contain raw model coordinates and source
identities; the [public aggregate](benchmark-results/M16-LOCAL-GENERATOR-PUBLIC-RESULTS.json)
omits those. Ten synthetic native grid controls pass.

### Isolated actual IFC laboratory switch

The additional `research/m16-cylinder-grid-trim-review.patch` is kept
unapplied to the repository's production source. With the native research
feature compiled and `RVT_M16_GRID_REVIEW=1` set, the patch checks an
explicit comma-separated `RVT_M16_GRID_REVIEW_ALLOW` list of
`face_object:intrinsic_full_mesh_sha256:expected_removed_count` selectors.
The SHA covers all original vertex and normal binary64 bits and all ordered
triangle indices, each with an unambiguous row count. It is a source-specific
positive control, not a general repair permission. An independent runner
also pins the original source RVT SHA-256. The selector list can be computed
from the local source probe with the `signature` helper in the lab auditor;
do not publish model-specific selectors or raw source coordinates.

The isolated switch checks the same regular-only versus saved-trim-only
interior column identity, exact evaluated XYZ bit equality, original
angular chord bound, a bounded normal review discrepancy, and an expected
literal repeated-index collapse count. It retains all original vertex and
normal rows and changes no surviving triangle's ordered coordinates. Every
actual qualifying source decode logs the selected signature and triangle
counts; repeated source decode invocations are possible and do not alone
prove edits to the final emitted IFC.

`audit_m16_cylinder_lab.py` independently revalidates the source grid
proof, baseline-versus-source-witness hashes, source RVT pin, all allowlisted
signature events, selected native triangle ordinal and vertex alias plan,
and exact actual emitted IFC index sequence. It accepts exactly one
changed direct railing mesh row, all other IFC text unchanged, all three
diagnostics/takeoff/color sidecars byte-exact, and unique direct IFC
railing Body ownership with no unhandled inverse users. It is an explicit
refusal gate for any drift, not an IFC repair or mutation tool. Eight
synthetic gate controls passed. Actual laboratory output status and
control results are recorded separately in the milestone result.

## Independent SurfRev source trim anchor witness

The same direct probe also replayed two rectangular 11×25 Arc-profile
`SurfRev` faces on the public RE1 Mechanical source, matching their
source vertex order and all 494 actual intrinsic suspect triangle rows
across six emitted primitive occurrences (two faces in three fittings).
`audit_m16_surfrev_grid.py` identifies each shortest intrinsic edge by
exact squared binary-rational distance, rather than a tolerance weld.
All 494 shortest edges connected adjacent V knots at the same U, and
both endpoints were exact distinct raw trim sample values. The V
parameter interval ranged from 2.41189065002e−5 to 2.41189065040e−5; this
is not a redundant regular sampling knot. Removing either would alter
source trim evidence, so no change is admitted. Four synthetic controls
passed; the local-generator aggregate includes these source-backed
counts without raw IDs.

### Actual five-conversion laboratory result

The [public lab aggregate](benchmark-results/M16-CYLINDER-LAB-PUBLIC-RESULTS.json)
pins the source file, default/witness/lab binaries, applied patch and
independent actual-output validator. On the single public office source, the
signature-pinned switch produced one changed indexed face-set entity: its
direct railing Body went from **10,532 to 10,492 triangles** and from
**40 to zero exact serialized-zero triangles**. The new ordered index list
matched the independently predicted 40 source-ordinal deletions and 24
regular-column vertex aliases exactly. Every surviving triangle kept its
same ordered serialized coordinates. All other STEP lines, including
placement, root identity, units, property sets and material links, were
byte-identical. Diagnostics, quantity/takeoff and color reports were each
byte-identical. IfcOpenShell confirmed a uniquely owned direct railing
Body, no extra styled face-set consumer and one unchanged material
association. All 16 source decode events matched the four signatures;
they were repeated native reads of the same four source faces, not 16
distinct emitted changes.

Four independent controls were byte-identical to the default baseline
(all 16 artifact files): office with switch off, office with a nonmatching
signature list, RE1 Mechanical and RE1 Architecture with the office
allowlist. No control logged a qualifying source event. Thus this is a
verified **actual isolated research conversion** for one source shape,
not a general cylinder repair claim. The positive native UV interval
and tiny normal discrepancy still prevent strict native-identity
promotion; the patch remains unapplied and default geometry and
quantities are unchanged. The output is not a native-reference accuracy
or estimating acceptance result.

#### Reproduce locally, using the public fixture only

Use the pinned Nordic office RVT from the corpus (ARK_NordicLCA_Office_Concrete_As-Built.rvt)
and verify its SHA-256:

```sh
echo "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906  $SOURCE_RVT" | sha256sum -c -
```

First reproduce the default conversion and exact M16 source witness
using the milestone's documented fixed-clock geometry/quantity/color
flags. Keep the trace local. Derive the explicit owner/face selectors
from the actual native-stage coincident-position M16S railing rows;
no selectors are hardcoded in the default converter:

```sh
python - "$WITNESS_DIR/witness.log" > grid-targets.local.txt <<'PY'
import json, sys
hits=set()
for line in open(sys.argv[1]):
    if not line.startswith("M16S\t"): continue
    body=json.loads(line[5:])
    if body["ifc_type"]!="IFCRAILING": continue
    for row in body["rows"]:
        if row["source_class"]!="CylSurf": continue
        if any(q["intrinsic"] is not None and
               len({tuple(p) for p in q["intrinsic"]})<3 for q in row["suspects"]):
            owner=row["source_owner_id"] if row["source_owner_id"] is not None else body["element_id"]
            hits.add((owner,row["face_object"]))
assert len(hits)==4
print(" ".join(f"{owner}:{face}" for owner,face in sorted(hits)))
PY
cargo run --locked --profile ci -p rvt-probes --example probe_m16_native_grid -- \
  "$SOURCE_RVT" $(cat grid-targets.local.txt) > grid.local.jsonl
python bimcollect/audit_m16_native_grid.py grid.local.jsonl "$WITNESS_DIR/witness.log"
PYTHONPATH=bimcollect python - grid.local.jsonl > grid-allow.local.txt <<'PY'
import sys
from pathlib import Path
from audit_m16_cylinder_lab import probe_faces, signature
rows=probe_faces(Path(sys.argv[1]))
assert len(rows)==4
print(",".join(f"{p['face_object']}:{signature(p)}:10" for p in rows.values()))
PY
```

In an isolated copy, apply the archived research patch and build the
feature-enabled CLI. To reproduce the pinned lab binary, first apply
`m16-native-source-trace.patch` then `m15-degenerate-witness.patch`
as for the source witness binary, then apply the grid review patch below
using Rust 1.101.0 and the locked CI profile. Keep the M15/M16 trace switches OFF during the
candidate conversion; they are not part of the actual candidate
provenance report. Use the same source, flags, paths and fixed clock as
the corresponding baseline conversion:

```sh
git apply --check bimcollect/research/m16-cylinder-grid-trim-review.patch
git apply bimcollect/research/m16-cylinder-grid-trim-review.patch
cargo build --locked --profile ci --bin rvt-ifc --features unstable-research -j 4
RVT_M16_GRID_REVIEW=1 RVT_M16_GRID_REVIEW_ALLOW="$(cat grid-allow.local.txt)" \
  RVT_M15_TRIANGLE_WITNESS=0 RVT_M16_SOURCE_TRACE=0 SOURCE_DATE_EPOCH=946684800 \
  target/ci/rvt-ifc "$SOURCE_RVT" -o "$CANDIDATE_DIR/model.ifc" \
  --mode geometry --revit-property-sets --diagnostics "$CANDIDATE_DIR/diagnostics.json" \
  --takeoff-report "$CANDIDATE_DIR/takeoff.json" --recover-quantities \
  --color-report "$CANDIDATE_DIR/colors.json" --element-provenance --export-decisions \
  2>"$CANDIDATE_DIR/grid.log"

python bimcollect/audit_m16_cylinder_lab.py "$SOURCE_RVT" \
  747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906 \
  "$BASELINE_DIR" "$WITNESS_DIR" grid.local.jsonl "$CANDIDATE_DIR" \
  "$CANDIDATE_DIR/grid.log"
```

The source trace, probe, local allowlist, actual IFC and material report
contents are not committed. Preserve the four no-hit/off controls before
any wider qualification. The other research scripts and aggregate results
are read-only.
