# M21 additional mixed sanitary source trim recovery (research only)

Exact previous M20 public Nordic 2024 fixture raw/independent scope witnesses,
same owner hashes and baseline refusal census; no reference IFC in the
mesh generation. The remaining 20 mixed units are still not complete
source bodies or production IFCs.

| Fixture group | M20 outstanding distinct faces | M21 repaired | Placed faces repaired | Distinct remaining | Placed remaining |
|---|---:|---:|---:|---:|---:|
| Office Sense, 15 occurrences | 22 | 20 | 150 | 2 | 15 |
| Housing Allas, 5 occurrences | 63 | 54 | 270 | 9 | 45 |
| Total | 85 | 74 | 420 | 11 | 60 |

The 74 recovered distinct source faces produce 503,616 distinct face-local
triangles. Existing finite sampled 0.1524mm chord threshold and 65,536
grid-cell/200,000 per-face triangle budgets remain unchanged; maximum
sampled sag 0.152275mm, maximum grid 37,492 cells. No arbitrary triangle
culling: exact binary64 zero-area only, exact rational winding fallback
for measured nonzero tiny Hermite facets. The preexisting M20 46 complete
source holdouts remain unchanged; no new complete holdout inferred.
No model IFC, quantification, volume, kernel or production claim.

## Source-derived changes

- Office: 12 disjoint outer-loop cases: both native successor rings
  simple, nonoverlapping, same signed orientation matching native
  surface flags, independently triangulated and all canonical M19
  stations retained. 8 Hermite faces: refine only knot-preserving grid
  intervals implicated in sampled chord failures, within original
  bounds. No alternate geometry inserted.
- Housing: 26 near-pole Hermite connectors now constrained by an exact
  rational L1 control polygon length bound. Split the UV segment at
  all crossed native knots. Each bicubic cell restriction to a line
  has degree ≤6: invert seven rational Bernstein evaluations for
  exact binary64 source nodes and tangents to bound the true length.
  Preserve both large-gap successor endpoints and crossed stations;
  max exact bound 0.000002559mm. No claim that nonzero near-poles are
  mathematically constant.
- Housing: 2 additional measured nonconstant Hermite successor
  connectors with exact rational length upper bounds ≤0.033210mm,
  below the preexisting 0.12mm physical join bound; both endpoints
  retained. Not labelled poles.
- 18 native narrow two-edge cylinder faces: exact rational L1 bound
  on analytic cylinder derivative along the UV connector; both
  endpoints retained. Max 0.003729mm. No welding or centerline collapse.
- 2 native simple loops with every source endpoint retained: no
  corner search. Other 4 prior corner-budget refusals use exactly the
  first stored-corner choice already used by frozen M19; no increase
  in the 12-corner combinatorial search budget. All interior stations
  retained. For these four only, one of two bounded native successor
  endpoints is chosen as canonical, as in M19; **not** strict retention
  of both corner endpoints.
- One Hermite native saved boundary station omitted by GEOS constrained
  clipping: insert exactly the missing native U station into the grid,
  without dropping it or changing tolerances; all 32 canonical trim
  station distances become zero.
- One periodic Hermite source layout: native periodic flags [false,true]
  from raw bitmask 2, 11 u and 48 v knots, exactly 11×47 stored nodes.
  The absent endpoint row is repeated from the original first native
  v row, including both tangents and mixed derivatives (periodic C1
  chart). Native v envelope spans part of both periods; translate
  existing knot chart by one, preserve native nodes. No arbitrary
  interpolated poles/new control points. All 85 independent same-side
  peer-edge Rust-evaluated stations across 14 edges agree within
  0.118641mm (prior 0.12mm physical join cap); repeated-period source
  evaluation ≤4.282e-13mm; actual source mesh 36,413 triangles,
  max sampled sag 0.029074mm. Direct original native evaluator
  declined periodic surface; this is explicitly source research, not
  a native Rust/IFC acceptance result.

## Remaining refusals

The Office plane successor gap (two owners) is real: actual stored
plane endpoints and independent adjacent Hermite surface endpoint
samples match within rounding, yet are physically 0.158082mm apart.
The prior 0.12mm cap is not widened; no inferred bridge.

Housing: four self-crossing/nonsimple native rings, three revolution
large-UV cases whose bounded physical connectors fail to yield a
simple polygon when both endpoints are retained, and two ConeSurf
source evaluator refusals (native envelopes cross the apex at
−3.104e-14 ft, not approved continuation). These stay refused.

## Reproduce

Use the same exact M20 raw/scope2/mesh-local inputs from
[M20-HOLDOUT-RECOVERY.md](M20-HOLDOUT-RECOVERY.md). No reference geometry
input to this experiment. Keep local JSONL vertices and fixture files
out of Git. Run from repository root in a disposable local directory:

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=bimcollect python bimcollect/audit_m21_mixed_repairs.py --input "$HOLDOUT" --output "$OUTPUT"
    PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p test_audit_m21_mixed_repairs.py

Eight focused unit/mutation tests passed. Compact aggregate
[M21-MIXED-REPAIRS-PUBLIC-RESULTS.json](benchmark-results/M21-MIXED-REPAIRS-PUBLIC-RESULTS.json).
