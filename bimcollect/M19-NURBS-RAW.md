# M19 exact raw NURBS field and saved interface audit

This is a read-only source experiment on the same 15 pinned public Nordic sink roots as M18.
It independently checks the two questions left open by M18:

1. Were raw Cartesian control points and weights converted correctly to homogeneous weights?
2. Are the remaining planar/curved shared-edge failures due to the evaluator or source UV approximation?

The probe is based on the M18 raw Hermite pointer witness; unlike M18 it traverses **all** selected visible Geometry carriers (74 occurrences, 34 unique owner/carriers), declares their face membership, and compares each source-side saved UV sample. It retains exact source stream object bounds and current owner SHA. Every curve pointer is resolved using the exact schema declaration and span, with unique same-owner backreference or exact owning edge; every referenced GNurbSpline object is witnessed once. No missing or duplicate selected faces or profiles are accepted. The 15 selected empty carriers remain empty. It emits local raw data only; do not publish raw JSONL or per-element coordinate details.

The Python audit validates the pinned RVT SHA, exact 2024 layout, schema SHA, target roots and source pointer census. The solver reconstructs each open NURBS profile from actual serialized byte spans using struct: signed 32-bit degree, bool closed, f64 knot vector, fixed two-f64 parameter span, inline WPoint vector (schema tag 2133, no parent, one weight f64 followed by three Cartesian f64). No search for likely point values. It verifies vector counts, exact native field values, positive finite weights and exact conversion to Rust homogeneous controls, then independent SciPy BSpline evaluations/derivatives at the Rust witness stations. Surface points use independent analytic formulas for Plane, CylSurf, RuledSurf and SurfRev, cubic Hermite (M18 Bézier evaluator), and ConeSurf. Source paired samples use exact shared edge pointer identity, opposite face side and native saved sample index, never nearest matching. Curves/points outside the intended native domain remain constrained; this is not a whole-body mesh.

## Actual results

| Evidence | Office | Housing | Total |
|---|---:|---:|---:|
| Declared and witnessed distinct faces | 555 | 236 | 791 |
| Distinct NURBS profiles reconstructed from raw bytes | 328 | 148 | 476 |
| Independent raw profile point+derivative stations | 2,328 | 1,076 | 3,404 |
| Actual NURBS surface UV evaluations matched | 4,017 | 1,838 | 5,855 |
| Reciprocal NURBS source edges | 526 | 238 | 764 |
| Reciprocal NURBS saved sample pairs | 2,945 | 1,330 | 4,275 |
| NURBS↔plane edges | 237 | 106 | 343 |
| NURBS↔plane saved sample pairs | 1,412 | 630 | 2,042 |
| Plane normal residual >1e-7 ft | 192 | 92 | 284 |
| Plane/curved paired point gap >1e-7 ft | 214 | 102 | 316 |

All 476 independent raw Cartesian-to-homogeneous reconstructions matched exactly. Maximum independent raw curve point difference from Rust 4.55e-13 mm; relative-scaled derivative error 2.16e-13. The 5,855 NURBS surface sample evaluations agree to 7.42e-13 mm, yet native NURBS paired edge samples differ by up to 0.102218222 mm, normal-to-plane residual up to 0.004131148 mm. All 11,182 parametric sample evaluations succeeded; all 791 face witnesses complete, 28 unpaired native carrier edges not scored. All paired surfaces (not just NURBS) maximum native UV sample disagreement 1.278649 mm in the existing evaluator. The scoped GHermite continuation test below reduces this specific discrepancy.

These remaining NURBS discrepancies occur on in-range source samples, not evidence of incorrect NURBS control weights or clamping. The exhaustive saved UV census evaluates NURBS profile parameters 11,156 times; just 26 are outside the closed parameter interval by at most 1.529e-16 native parameter units, so NURBS clamp is immaterial to the measured discrepancy. They do not justify widening a global tolerance, welding, filling missing faces, or promoting a closed mesh, volume or Qto. In carrier 417 the recorded source plane/curve cases include endpoint-only tangent mismatches and interior normal residual. Exact ruled plane intersection at fixed u may require v outside its native envelope, so arbitrary inverse/parameter snap is unsafe. This work deliberately does not assert a continuous shared-curve error bound; only measured saved samples are evaluated.

## Separate source-proven GHermiteSpline continuation

The independent audit also rereads all 56 GHermiteSpline raw SplineNode vectors (inline schema tag 2125, exactly parameter f64, Cartesian point 3xf64, tangent 3xf64) and validates complete source values before constructing SciPy cubic Hermite splines. Unlike the NURBS range census, native RuledSurf carrier384 face tag64 actually records u outside [0,1] but within its saved surface envelope. Its two GHermiteSpline profile curves use source-native endpoint polynomials; a strictly scoped trial continues those native end segments rather than clamping u. Across seven unique current owner faces, 56 exact reciprocal edges and 294 saved sample pairs, 56 mismatches improve and zero worsen (>1e-9 mm variation). Edge749/753 maximum falls from 1.278648966 to 0.009402109 mm, and overall tag64 paired sample maximum falls from 1.278648966 to 0.102218222 mm (the remaining in-range edge747 is unchanged). This is a differential source-sample reproduction of the trim lane's proposed correction, not a global extrapolation rule or a verified full fixture export.

## Reproduction

Run using exact baseline M18 NURBS research feature with `bimcollect/research/m18-nurbs-source-probe.patch` temporarily applied; the probe must be compiled against that feature (not default). Use Rust 1.101.0, SciPy and NumPy. The script fails on missing or wrong source scope, wrong schema, duplicate or missing face/profile references, malformed source control vectors, nonfinite numeric samples, changed raw values or homogeneous conversion drift. This code uses no IFC writer.

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m19_nurbs_raw
RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 target/ci/examples/probe_m19_nurbs_raw "$OFFICE_RVT" \
  1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office.raw.jsonl
RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 target/ci/examples/probe_m19_nurbs_raw "$HOUSING_RVT" \
  1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing.raw.jsonl
python bimcollect/audit_m19_nurbs_raw.py office.raw.jsonl --base .
python bimcollect/audit_m19_nurbs_raw.py housing.raw.jsonl --base .
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p 'test_audit_m19_nurbs_raw.py'
```

Actual probe direct-linked against the same locked CI feature rlib to avoid rebuilding the library. Seven synthetic tests passed: positive rational, incorrect source weight, wrong control field order, incorrect vector count, changed homogeneous controls, derivative drift, and independent Hermite raw-node/continuation mutation. Keep raw JSONL and optional local detailed diagnostics local.

## Exact source-backed reparameterization of revolution trim

The larger apparent mismatch on carrier384 SurfRev tag140/146 arises **between** saved UV stations, not in the profile-control decoder. Native adjacent tags141/139 are RuledSurf faces and shared edge793/787 is an actual iso-v=0 profile boundary. Its GNurbSpline cubic profile is a single clamped rational Bézier (four positive control weights); the revolution's own raw profile is a decreasing-radius single rational quadratic Bézier (three positive control weights). Both profiles and reciprocal pointers have independent exact raw source witnesses above.

Use the adjacent source's native curve parameter between stored stations, evaluate its 3D point, and invert the original revolution surface instead of linearly connecting its much more distorted UV coordinates. In the source revolution's local basis, solve native radial magnitude at v (monotone root), then recover the unique u azimuth by the difference between atan2 of the source point and the evaluated native profile. This operates only on exact bound reciprocal source owners/faces and the measured native envelope; it does not fit a curve to reference geometry.

All 14 distinct current-owner trim edges (10 Office and four Housing) pass:

- Exact rational polynomial derivative numerator for the squared revolution radius has 84 strictly negative Bernstein coefficients across the 14 profiles, proving monotonicity.
- Exact rational bounds place each entire adjacent cubic edge's radius inside the native radial interval (upper endpoint allowance 1e-12 ft for binary64 source roundoff, lower radius >1e-4 ft excludes the pole). Half-space roundoff bound 2.773e-16 ft supports unique azimuth.
- An independent exact rational implicit sphere residual, using the source profile's actual axis-end elevation and first point to construct the sphere equation (not fitted), bounds the difference in z at equal radius by 5.908e-13 mm over the raw rational source curves. This is conditional on equal radius; numeric inversion and endpoint roundoff are assessed separately.
- Numeric inverse recovers all 91 stored UV stations within 2.939e-13 parameter units. In 2,541 source sample comparisons, maximum naive linear paired UV mismatch 1.342891825 mm falls to <=5.415e-13 mm after reparameterization. All recovered UV remain in native envelope (within existing 1e-9 numeric allowance).
- Five focused tests passed, including reversed/nonmonotone radius, domain escape, exact Bernstein bisection and deliberate implicit-surface perturbation.

This demonstrates how to recover the nonlinear source trim on these faces, not the exact complete sink body; the source-only face mesh and whole IFC reference gate are independent obligations. No default code change, closure or quantity follows from this source proof alone.

Reproduce using the same local raw JSONL from above:

```sh
python bimcollect/audit_m19_revolution_trim.py office.raw.jsonl --base .
python bimcollect/audit_m19_revolution_trim.py housing.raw.jsonl --base .
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p 'test_audit_m19_revolution_trim.py'
```

## Raw source circular profile diagnostics for native IFC chord attribution

In carrier417, tag12 has two planar source profiles with identical degree-three knot sequences and corresponding weights; their XY control positions differ by source-derived scale 1.37147072863 around a common source circle center. Tag58 is the analogous vertical extrusion with scale exactly one and each profile at constant z. The center/radius are independently derived from exact raw knot-boundary points on tag12 or diametric endpoints on tag58; there is no fit to reference mesh. Tag12's tiny initial/final native extension spans are distinct from the central circular arcs and must be retained as stored.

The additional exact rational source auditor computes a squared-radius residual polynomial on each raw cubic Bézier span and bounds its radial error using Bernstein coefficient extrema and the positive homogeneous denominator. It separately computes a bound on the difference of corresponding rational profile points under the exact source-control scale and common center. All 12 distinct current-owner faces (8 Office and four Housing) pass: core profile circle radial discrepancy upper bound 2.415e-12 mm, homogeneous XY profile discrepancy L1 bound 1.523e-12 mm, planar-profile z bound 1.354e-13 mm; the two native tiny extension spans on tag12 have conservative radial discrepancy bound 0.109902 mm and should not be idealized as perfect circles. These independent source facts distinguish accurate analytic curved geometry from coarse faceted reference chord sag; they are not by themselves a reference facet attribution test or a waiver of the whole-body gate. Three synthetic tests pass (exact rational cubic semicircle, perturbed control, exact homothety and perturbation).

```sh
python bimcollect/audit_m19_ruled_chord_source.py office.raw.jsonl
python bimcollect/audit_m19_ruled_chord_source.py housing.raw.jsonl
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p 'test_audit_m19_ruled_chord_source.py'
```
