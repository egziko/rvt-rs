# M50 — exact-rational collapsed ruled profile certificate (research only)

This isolated standard-library Python utility is **not imported by the converter, not a mesh exporter, and not a production admission tool**. It provides a sufficient mathematical test for a source-authoritative profile of a collapsed ruled patch `F(t,r) = P + r(C(t)-P)`. The caller must separately establish current native owner/curve/pole authority, raw trim and reciprocal edge traces, source visibility and placement, and complete connected oriented carrier topology. The utility never reads an IFC reference or invents a quantity. A rejected proof remains a refusal, not a reason to relax existing converter tolerances.

## Design and tests

Use exact rationals derived from native finite binary64 fields. On every active cubic Hermite span (or exact line), certify a strict open hemisphere for the pole-relative curve and a common strictly monotone projected direction ratio using Bernstein coefficient signs and bounded exact subdivision. This sufficient condition excludes duplicate rays, folds and an interior radial singularity on the certified interval. Keep every native knot and required saved profile station. Bound the difference between the cubic and its degree-elevated endpoint chord by the convex hull of the exact difference controls, using the squared tolerance `(0.0005 ft)^2`; the corresponding ruled fan deviation is bounded by the same value for `0 <= r <= 1`. The bound is a parameterized source comparison, not an arbitrary mesh Hausdorff certificate. A clipped-domain profile-only result emits no radial mesh or face data. All mathematical outputs remain research-only.

```sh
cd bimcollect/research/m50-ruled-certificate
python3 -B -m unittest -v
```

12 synthetic tests passed, including exact line and curved multispan polynomial, source stations and clipped-domain mapping, strict monotonicity, malformed inputs, pole and folding negatives, and bounded-resource refusals. Independent review and additional exact-polynomial/folding controls passed. No external dependencies or runtime integration are required.

## Actual source-only screening (not conversion qualification)

An independently extracted, licensed Revit 2024 residential terrain source was screened locally (BIM4LCA, Nordic Innovation, CC BY-SA 4.0). Source coordinates, model records and raw witnesses are intentionally not included in this repository. The associated published native IFC is not established to be an exact same-save reference.

| Result | Count / bound |
| --- | ---: |
| Native collapsed ruled Hermite+point faces observed | 110 |
| Profiles certified within the explicit native unit domain | 49 (2 full unit, 47 clipped V-domain) |
| Distinct exact pole-relative profile tuples among these 49 | 19 |
| Max certified profile chord bound | 0.1413 mm (rounded upward; target 0.1524 mm) |
| Out-of-unit source envelopes excluded without clamping/extrapolation | 61 |
| Complete face / closed carrier / production certificates | 0 / 0 / 0 |

25 of the 47 clipped V-domain intervals do not contain the pole. The two full-unit candidates have a plausible rectangular source trim under existing bounds, but their neighboring cylinder/profile traces differ at saved paired stations; corresponding midpoint diagnostics also differ. Other adjacent source surfaces remain unqualified. Independent owner/shape-edit history did not establish a unique authoritative explicit arc or other curve for those disputed edges. There is no source-supported way to reconcile the competing curves yet; do not force a shared edge, weld, project, fit from IFC, widen tolerances, or infer a solid from isolated profile proofs. Ordinary converter withholding remains correct.

The exact published M49 binaries were rebuilt from the pinned source and the prior selected M49 actual review smoke reproduced all four artifacts byte-for-byte. M50 adds only this isolated research utility, synthetic tests and aggregate evidence; no Rust/production code or ordinary conversion outputs are modified. Further work must prove complete reciprocal source trim and shell geometry and independently qualify the IFC writer and same-save reference before any recovery is eligible for an explicit review path, much less production.
