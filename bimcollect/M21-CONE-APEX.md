# M21 additional exact cone apex continuation (source-only research)

Follow-up to M21-MIXED-TRIM: two previously refused curved native half
cones of one public Housing owner. Current exact 2024 owner hash,
native surface flags, geometry graph, face/edge census, and previous
63 frozen refusals independently verified. Native default evaluator
rejects the two faces because v envelope reaches −3.103511e−14 ft;
default gate unchanged.

Both native half cones share the exact source cone generator (basis,
center, half angle). For each face, the two shared cone seam edges
have 10 paired native source stations (equal v; u either identical
or offset by full revolution); two neighboring SurfRev edges have
6 independent Rust-evaluated source stations. Max same-position
peer difference 6.759e−10 mm. Preserve the signed native chart,
both large-angular-gap apex-side endpoints, and exact v=0 grid
partition. The exact rational L1 analytic connector length bound
≤5.944e−11 mm. No new tolerance or new shape control point.

Actual source meshing: 521 retained triangles per face, 16 per face
in the tiny negative native chart. Every omitted exact-zero triangle
has two exact v=0 native UV points (same mathematical apex), not a
rounded collapse of a nonzero analytic triangle. 25 tiny nonzero facets
per face independently pass analytic 80/110-decimal source-normal
sign against exact binary64 UV orientation; actual rounded nonzero
facet signs agree. Max sampled sag 0.056001 mm; 272 grid cells.
No default or production IFC write, no quantities/solid claims.

This adds 2 distinct source faces and 10 placed source faces to the
previous +74/+420 M21 mixed-source experiment, making combined
+76 distinct / +430 placed. Now 9 distinct and 50 placed refusals
remain in the mixed fixture groups; still no additional complete
source body. Housing residuals: four nonsimple native trim rings,
three revolution rings whose bounded connectors are nonsimple.
Office physical gap remains refused.

Reproduce with exact previous raw/scope2/mesh-local M20 holdout input,
using the preceding M21 mixed source script as module:

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=bimcollect python bimcollect/audit_m21_cone_apex.py --input "$HOLDOUT" --output "$OUTPUT"
    PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p test_audit_m21_cone_apex.py

Three focused mutation/math tests passed. Publish only code/doc and
[M21-CONE-APEX-PUBLIC-RESULTS.json](benchmark-results/M21-CONE-APEX-PUBLIC-RESULTS.json),
not the local vertex array JSONL.
