# M19 — complete native sink surface recovery (explicit review)

Base `8422f5329a3c8200543312c5adcdd63b9e893b7c` (M18).
Two pinned public 2024/2024 Nordic RVT/Revit IFC pairs, exact prior
Hermite-only sink universe: 8 Office and 7 Housing. Native geometry is
built solely from the current source RVT graphics graph; no reference
IFC geometry is copied or fitted. The output is an explicit visual
review surface, not a production-default converter change or a certified
closed solid. No new quantities or unit changes.

## Complete source face recovery

See [source mesher](../M19-UV-MESH.md) and
[aggregate proof](M19-UV-MESH-PUBLIC-RESULTS.json).
All 791 distinct native source faces (555 Office + 236 Housing), all
1,735 selected face occurrences, 74 selected carrier occurrences
and 15 exact empty native carrier vectors independently accounted for.
The V8 mesher produces 386,967 distinct source triangles and 840,822
placed standalone triangles before preserving exact pre-existing
complete carrier148/149 arrays. All 15 source bodies have no omitted
selected faces. The independent scope probe separately verifies each
current owner hash, face/surface pointer, selected carrier and native
matrix, across every detail level. No alternate authored mesh or embedded
import CAD payload was present ([alternative source audit](../M19-ALTERNATIVE-SOURCE.md)).

The direct standalone source mesher preserves the exact source edge
samples and raw loop successors, treats only measured small joins
and exact scoped source-specific exceptions explicitly and retains
all nonzero local facets. Maximum observed source UV interpolation sag
0.140778 mm, maximum measured corner connector 0.057534 mm.
No synthetic planar fill, fitted pose, positional welding, solid closure
or volume calculation. Explicitly native unpaired sides remain open.

- All 476 raw NURBS curves independently reconstructed from exact
  schema spans; 3,404 curve evaluation samples and 5,855 actual native
  surface evaluations independently agree ([raw source](../M19-NURBS-RAW.md)).
- Fixed scoped GHermite endpoint polynomial continuation for seven
  native ruled faces with saved envelope beyond nominal profile range:
  paired edge gap 1.278649 → 0.009402 mm, both source profiles exact.
- Exact native plane/Hermite intersections on 14 distinct source edges,
  868 new source-derived stations; raw straight trim departure
  1.789986 mm, source plane residual below 9e-14 mm.
- Exact adjacent source NURBS/revolution inverse recovers 14 distinct
  source edges, 2,387 newly evaluated trim stations; old sampled path
  difference 1.342892 mm → below 6e-13 mm. Independently proved radial
  monotonicity/core source domain, not a fit to reference.
- Actual isolated Rust pole and plane source lab: 25 previously refused
  distinct direct source faces now decode, 7 pole owner faces (5,033
  triangles, 15 placed instances) match rational M18 triangulation
  ≤8.38e-13 mm, plus 18 exact selected plane faces (414 triangles).
  No other raw face refusal transitions; both raw switch-off controls
  byte-exact. Archived feature-only source patch; direct probe only.

## Explicitly scoped reference calibration

The 15 current owner meshes are complete. Preserve the old complete
native carriers 148/149 exactly (235,515 original placed triangles),
repair only previously refused carriers 384/417. In the actual hybrid
V8 review candidate, 608,094 placed source triangles (319,590 Office,
288,504 Housing). Native references independently resolve all
three/five expected Body leaves, never fitted registration.

- Newly recovered carrier384: sampled forward maximum 0.382742 mm,
  reverse 0.356453 mm. Native vertices to source ≤0.281404 mm.
- Optional 417 (14 roots): sampled forward max2.401049 mm, reverse
  max2.448254 mm; native vertices ≤0.258476 mm. Exact source circle/cone
  evidence and independent native coarse reference chord inversion
  across all six distinct owners explain the large curved polygonal
  leaf deviations (native sampled sag up to2.578401 mm). The initial
  conservative writer gate cites 347 of356 representative high
  samples classified and nine unresolved under that criterion; subsequent
  independent stronger corresponding-leaf affine native UV witness
  classifies all 356/356. Both original and subsequent aggregate
  evidence retained. The scoped visual review cap is 2.6 mm only
  for that measured carrier, not a relaxed decoder tolerance.
- Exact retained prior source controls: ceramic polygonal leaf has a
  measured source/reference discrepancy about4.03331 mm, drain about
  1.07682 mm. Independent raw ellipse/cylinder inversions show coarse
  chord deviations, not missing source shape. They retain the existing
  decoder triangles exactly; all reference leaves independently scored.

The reference itself has coarse planar facets spanning curved analytic
source surfaces. These finite sample comparisons do not establish a
continuous reference error bound, full analytic agreement for every
face, or closed source solids.

[M19 reproduction](../M19-REPRODUCE.md) describes the explicit review
export workflow, preserving native source arrays, exact transforms
and unrelated geometry/quantity graph. Keep the resulting IFC and
local source witness outputs out of Git.

## Actual complete IFC review export: PASS (15/15)

[Actual full writer/semantic results](M19-FULL-REVIEW-PUBLIC-RESULTS.json)
are from re-reading both generated files, not only the source mesher.
Both actual preview exports exit zero and pass:
- Office 8/8, Housing 7/7 complete independent actual direct IFC Bodies;
  record boxes 69→61 and 43→36. Exactly 608,094/608,094 oriented source
  triangles correspond to the serialized IFC (maximum corner distance
  1.985e-11 mm). No asserted closed bodies.
- Maximum sampled source/native-reference discrepancy falls from
  839.551 mm fallback to 4.033310 mm (retained ceramic coarse native
  tessellation); extracted visible world bounds differ by at most
  0.120174 mm. New main carrier384 sampled discrepancy <0.383 mm.
- Independent actual kernel read: all kernel vertices are exact member
  positions of the serialized source vertices; no gain on removing
  orientation constraints; maximum sampled kernel/serialized surface
  discrepancy 0.030195 mm. Report kernel omissions/retriangulation
  separately from the complete exact direct serialized triangle census.
- All 15,512 product placements/metadata, all 15,497 unrelated
  representations, all 13,921 typed Qto associations and sets,
  material/style and relationship/type/context graph exact. Four
  takeoff/color sidecars byte-identical, only exact diagnostic review
  scope changes. No new estimates or units.
- Both ordinary CLI env-only controls reproduce all eight prior default
  artifacts byte-for-byte; all 273 original converter source files
  verified exact after reverting the temporary M18/M19 patches.
- All 726 Python tests pass. Actual scope, source profile, pole, boundary
  and overlap audits are independently exercised.

Actual reviewed IFC SHA-256 (files local/private delivery, not Git):
Office `93ec1c2b32ef9b6d65989b4de7c849703a2554896321bde245930cc411deaccf`,
Housing `69e5f4c46512337018f9d8cbde42dd72281a64fdda51f6f3f62cc05ed99f2a56`.

The 15 identified source-complete fixtures are now available in actual
IFC review output. General default promotion and closed-solid quantity
recovery remain separate engineering work, requiring broader held-out
native model validation, not just this measured target family.
