# M21 additional sanitary reference validation (source-only)
 
The M20 exact-current raw/independent owner census established source-complete
meshes for 46 of 66 public 2024 Nordic sanitary holdout occurrences. This
work verifies their actual same-save IFC references independently. It does
not modify geometry, STEP, quantities, the converter default, or the
reference. References are tessellations; the strict 1 mm finite-sample
criterion is unchanged, not a continuous Hausdorff or production bound.

## 46/46 actual reference scored, 0/46 strict passes

The 21 shower full-occurrence scores are retained from M20. M21 evaluates
every one of the 19 IDO washbasin and six toilet occurrences (previously
only two and one representatives, respectively), using exact current source
placements, actual filled triangles, every unique vertex, face centroid,
edge midpoint, and independent native reference Body leaf census. All 46
improve over their actual record-box baseline in both directions, but
**none pass 1 mm**.

| Family | Occurrences | Max source → reference | Max reference → source | Max native reference vertex error | Strict passes |
|---|---:|---:|---:|---:|---:|
| Shower | 21 | 6.375405 mm | 6.493696 mm | 1.515079 mm | 0 |
| IDO | 19 | 3.808212 mm | 3.767171 mm | 1.174903 mm | 0 |
| Toilet | 6 | 4.457269 mm | 14.541094 mm | 1.576271 mm | 0 |

The values are from source-only M20 test meshes, not a native Rust IFC
writer qualification of these holdouts. The actual source arrays total
13,060,004 placed triangles.

## Actual reference chord evidence, not threshold relaxation

Extend the M13 filled-triangle BVH with indexed nearest result and
deterministic distance reporting. Independently recompute extrema using
direct filled-triangle distance. For a measured outlier, attribute an actual
source face and actual native reference triangle. In the source-face local
native rigid pose, require real reference triangle corners to have
witnesses on the same analytic source face (≤0.05 mm, within existing
diagnostic bound), inside its exact native trim polygon, with its whole UV
triangle contained. For an actual forward source sample require a source
analytic witness within the existing 0.1524 mm sampled chord budget, and a
same-UV point of the actual reference triangle giving an independent upper
bound. For reverse samples, reference point must lie on the actual triangle;
same-face analytic normal deficit must agree with the independent source
mesh distance within the existing sampled chord budget. Numeric inversion
provides existence witnesses only; failed/ambiguous inversion remains
unclassified. No new admission rule.

| Representative | Forward classified / observed >1 mm | Reverse classified / observed >1 mm |
|---|---:|---:|
| Office shower, cylindrical faces only | 15,552 / 47,601 | 692 / 2,350 |
| IDO current owner A, Hermite tags 8/9 | 18,062 / 21,594 | 341 / 380 |
| IDO current owner B, Hermite tags 8/9 | 18,055 / 21,594 | 342 / 380 |

Shower maximum forward/reverse identified, but remaining unclassified maxima
6.17335/2.84299 mm. Both IDO owner representative maxima classified, but
remaining 3.55227/1.88467 mm unclassified. All representative reference
vertices over 1 mm are actual **used raw STEP coordinates**, not invented
kernel vertices: 202 shower, one per IDO owner, 18 toilet. Their differences
need separate source-vs-reference evidence; a reference chord interior
explanation does not automatically cover raw reference vertices.

## Toilet reference-kernel void fill, proved on all six occurrences

The largest reverse toilet discrepancy (14.541094 mm) is NOT a source plane
deficit or an arbitrary chord allowance. Actual reference triangles from a
self-intersecting indexed polygonal reference face with one explicit void
have all three corners coincident with its actual raw STEP outer ring
vertices. The reference polygon/ring points lie on current RVT Plane tag
773 within 0.0000001 mm. The actual source plane has three native inner trim
loops and 106 source triangles; triangulation outside the native trim area
is ≤9.65e-10 mm² (roundoff). An actual reference-kernel sample in this
triangle instead lies inside a real source void AND outside the native raw
STEP outer ring by oriented ray winding zero (all hole rings also winding
zero). The sample is not at an uncertain boundary (all classified samples
are >1 mm from every raw ring edge). The closest actual source plane for
the worst sample is a different parallel face, tag 597, 14.541 mm away.

This independently explains **468 of 2,994 reverse >1 mm samples** (78 out
of 499 for each exact occurrence), including the worst for ALL six toilets.
Reference raw ring is invalid (`Ring Self-intersection`); a kernel triangle
fills up to 26,474.003 mm² outside the exact source trim. No reference
triangles are silently removed or accepted as valid. Other 2,526 reverse
samples and numerous forward samples remain unclassified. Do not use the
single proved reference-kernel artifact as a global tolerance waiver.

## Reproducing

Use exact public M20 source witness and mesh arrays (see
[M20-HOLDOUT-RECOVERY.md](M20-HOLDOUT-RECOVERY.md)); pin SHA of both reference
and M19 baseline IFC, and compare recorded source mesh array hashes in
[M21-HOLDOUT-REFERENCE-PUBLIC-RESULTS.json](benchmark-results/M21-HOLDOUT-REFERENCE-PUBLIC-RESULTS.json).
Native source meshing does not read reference. Use a separate disposable
output directory; no raw local vertex/coordinate arrays committed.

Build the existing M13 BVH, and M21 indexed extension; use IfcOpenShell
0.9.0.post1 (same M20 kernel), NumPy/SciPy/Shapely.

    g++ -std=c++17 -O3 bimcollect/research/m13_surface_distance_bvh.cpp -o "$BVH"
    g++ -std=c++17 -O3 bimcollect/research/m21_surface_nearest_bvh.cpp -o "$INDEXED_BVH"
    export PYTHONPATH="$PWD/bimcollect"
    export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1

    python bimcollect/audit_m21_holdout_reference.py --repo . --fixtures "$FIXTURES" --baseline "$BASELINE" --input "$HOLDOUT" --output "$OUT" --bvh "$BVH" --model office --ido-only
    python bimcollect/audit_m21_holdout_reference.py --repo . --fixtures "$FIXTURES" --baseline "$BASELINE" --input "$HOLDOUT" --output "$OUT" --bvh "$BVH" --model housing --toilet-only

    for spec in "office-0 1832412 shower" "office-2 2576358 ido-2576358" "office-2 2607905 ido-2607905" "housing-3 1496170 toilet"; do
      read -r group root name <<< "$spec"
      python bimcollect/audit_m21_reference_outliers.py --repo . --fixtures "$FIXTURES" --baseline "$BASELINE" --input "$HOLDOUT" --output "$OUT/$name-outliers-local.json" --bvh "$INDEXED_BVH" --group "$group" --root "$root"
      if [ "$group" != housing-3 ]; then
        python bimcollect/audit_m21_hermite_chord.py --repo . --fixtures "$FIXTURES" --baseline "$BASELINE" --input "$HOLDOUT" --output "$OUT/$name-chord-$root.json" --bvh "$INDEXED_BVH" --group "$group" --root "$root"
      fi
    done
    # IDO output names in aggregate are ido-chord-ROOT.json
    mv "$OUT/ido-2576358-chord-2576358.json" "$OUT/ido-chord-2576358.json"
    mv "$OUT/ido-2607905-chord-2607905.json" "$OUT/ido-chord-2607905.json"
    python bimcollect/audit_m21_toilet_void.py --repo . --fixtures "$FIXTURES" --baseline "$BASELINE" --input "$HOLDOUT" --output "$OUT/toilet-void-results.json" --bvh "$INDEXED_BVH"
    python bimcollect/audit_m21_holdout_results.py --m20 "$HOLDOUT" --m21 "$OUT" --output "$OUT/M21-HOLDOUT-REFERENCE-PUBLIC-RESULTS.json"
    M21_NEAREST_BVH="$INDEXED_BVH" python -m unittest discover -s bimcollect -p test_audit_m21_reference.py

The six focused unit/mutation tests passed, including indexed-vs-independent
direct filled triangle nearest distances, source sample origin indexing,
conservative UV barycentrics, rejection of off-triangle points and invalid
triangle input, and weakly-simple ring winding. Publish only code and
aggregate public results. All remaining discrepancies must be qualified
before general/default IFC conversion promotion.
