# M19 source-only selected sink meshing experiment

This program builds source-local review geometry from the exact current native
face/edge witness in `probe_m19_trim_raw.rs`. It has no access to reference IFC
geometry, and cannot modify the converter, quantities or an IFC file. Input is
limited to previously pinned public Nordic concrete sources, selected 2024
native roots, exact visible selected carrier and face census. It validates
owner digest consistency, selected occurrence count, native loop successor
ordering and exact paired edge side/sample identity. Explicit native unpaired
sides remain open and are counted. No closure, synthetic fill or welding across
carriers or source faces is performed. The scope/provenance oracle independently
matches this witness back to the native extraction and its current root matrices.

## Reproduce

First produce local raw witnesses using the M18-patched feature build and
`probe_m19_trim_raw.rs`, with both explicit source-probe switches documented
in that probe's report. Keep raw witness JSONL local; it contains source arrays.

```sh
PYTHONPATH=bimcollect python bimcollect/recover_m19_uv.py office-raw.jsonl office-mesh.jsonl --refine-plane --refine-rev
PYTHONPATH=bimcollect python bimcollect/recover_m19_uv.py housing-raw.jsonl housing-mesh.jsonl --refine-plane --refine-rev
PYTHONPATH=bimcollect python bimcollect/audit_m19_uv_mesh_summary.py \
  --office office-raw.jsonl office-mesh.jsonl \
  --housing housing-raw.jsonl housing-mesh.jsonl
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p 'test_recover_m19_uv.py'
```

Dependencies: NumPy, SciPy, Shapely (GEOS constrained Delaunay triangulation;
measured with Shapely 2.2.0 and GEOS 3.14.1). The generated mesh JSONL includes
local source coordinates, primitive indices and exact native occurrence transforms;
do not publish it. The aggregate result contains only counts and errors.

## Source mesh

* Reconstruct raw Hermite surfaces using bicubic Bezier nets, NURBS profiles
  using independently evaluated Cartesian control points and positive rational
  weights, plus exact line/arc/cylinder/revolution/ruled formulas. Compare all
  original saved UV sample positions to the native source evaluator (before any
  specifically proven profile extension). Curves with malformed bounds,
  unsupported classes or nonfinite values are refused. Native face flags fix
  triangle orientation.
* Resolve only the exact native successor chain, requiring a unique candidate
  orientation modulo the identical two-edge/single-edge global reversal.
  A small corner mismatch can be canonicalized to one of its **existing saved
  UV endpoints**, with a sampled source curve connector bound of 0.12 mm and
  2% relative UV gap, only in this pinned source lab. All distinct interior
  native samples are retained. Hermite connectors also undergo numerical
  restricted-control-polygon length estimation. Endpoint choice searches only
  exact stored alternatives and requires a simple polygon; no free fitting,
  arbitrary hole fill, tolerance change in the converter, or global spatial
  weld. Ring containment identifies the unique outer shell.
* The one measured carrier417 face858/tag61 joint, exact edge917/929, has
  normalized (v) gap ~0.0374321 but only 0.051962 mm physical discrepancy
  along the fixed (u=1) ruled generator. Retain both endpoint samples and
  the exact linear generator segment (no broader normalized gap change).
* Source-proven revolution-axis trims retain both UV endpoints and their
  analytic omitted side, where raw profile radius is numerically <1e-12 ft,
  v endpoints match the saved envelope to measured roundoff, and the entire
  evaluated connector is within 1e-10 ft. The exact M18 Hermite constant-pole
  case uses its existing rational proof and native bowed UV domain.
* Mesh the constrained polygon using Shapely/GEOS CDT on clipped UV grid
  cells. Preserve the UV station census and numerically check covered area.
  Source profile/patch knots are included (also (u=0,1) where the ordinary
  clamped ruled profile is evaluated). Double grid resolution until 7
  barycentric samples per triangle agree with the source surface within
  0.0005 ft (0.1524 mm) or refuse. This is a finite-sample sag check, not a
  universal analytic bound. For the distinct prior Hermite pole proof the
  exact canonical-domain bound is separate.
* Preserve all source-local nonzero facets, including tiny ones. Recompute
  tiny float cross products using exact rational binary64 coordinates, omit
  only exact collinear source-local triangles; the prior M18 Hermite pole
  drops only exactly proven intrinsic zeros. World-coordinate rounding
  may make very small genuine source facets collinear or coincident; report
  that diagnostic and do not cull based on it. The mesh is not a solid or
  quantity source.

## Narrow source-backed corrections

1. Carrier384 RuledSurf tag64's two saved GHermiteSpline profiles are read over
   the native (u) envelope extending beyond 0 and 1. The current trial
   profile evaluator clamps, artificially flattening the boundary. Use the
   exact endpoint cubic continuation only for this measured carrier/face
   and actual envelope, and require reciprocal native samples on edges749
   and753 to improve from >1.2 mm to <0.01 mm. Never apply generic
   extrapolation elsewhere.
2. Carrier384 tag67 plane face663 has sparse trim UV chords on Hermite
   face66/73 neighbors (edges760/763). At 31 interior stations per each
   native interval, trace the actual plane-Hermite intersection using the
   dominant native (v) parameter and unique observed sign-changing root
   of the exact raw bicubic source in its envelope. Require physical
   residual <1e-10 ft, correction from nearby original Hermite UV line
   <0.31 mm. Preserve original paired stations and add the resulting
   interior UV to both surface trim boundaries. This is numerical
   continuation with observed bracket uniqueness, not an interval proof
   of every possible root.
3. Carrier384 SurfRev140/146 edges793/787 are the adjacent Ruled141/139
   first-profile boundary (v=0). Evaluate the original rational cubic
   boundary at actual stored parameter intervals; inverse-map to the
   native revolution profile using radial monotonicity and a numerical
   bracketed inverse. Require original stored paired UV agreement, points
   within native envelope, exact source analytic position residual <1e-9 ft.
   Preserve original stations. This corrects sparse linear parameter
   interpolation, not the underlying source curves.

The separate native control pass retains the already complete source carrier
148/149 geometry exactly. This standalone source-only mesher includes those
faces for its complete source census, but the final hybrid review workflow
uses their original converter-decoded source meshes. Independent native
reference comparison of the hybrid is a separate acceptance gate.
