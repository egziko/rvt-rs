# M20 native selected-source UV mesher

The Rust mesher is called only after M20's selected, current native owner
and carrier census admits the source scope. It never consumes reference IFC
geometry and does not infer a closed solid or quantity. Source face normals,
native owner and render style identities are retained. Ordinary converter
faces and the already successful carrier 148/149 path are unaffected.

The native trim module supplies a verified shell and holes from exact
successor pointers, native UV samples and the bounded measured corrections.
The mesh uses:
- normalized UV shell/hole earcut decomposition with area and domain checks;
- insertion of any omitted original collinear trim station only on its unique
  existing boundary segment, refusing an ambiguous repair;
- deterministic convex clipping of the earcut triangles on an adaptive
  regular grid plus every native analytic knot;
- retention of every source trim station within 1e-10 normalized UV after
  clipping, no source-knot or source-station quantization/merging;
- independent source-surface evaluation at seven barycentric points per
  triangle, increasing grid levels through 1, 2, 4, ... 128 until the sampled
  source interpolation error is at most 0.0005 ft (0.1524 mm);
- native analytic normal winding at the centroid, native per-vertex normals,
  and exact floating expansion cross-product recomputation for tiny source
  physical triangles. Only a zero physical cross product is omitted, never
  a nonzero source triangle merely because its area is small.

The first actual native port found four grid-induced microtriangles whose
rounded physical cross was orthogonal to the analytic normal. Maximum
observed longest edge was about 1.7e-15 ft, and these triangles were created
at nearly coincident algorithmic grid cuts. The final repair omits only a
regular cut if it is within 1e-12 normalized UV of a distinct existing raw
station or native analytic knot. Every actual native station and knot remains
unchanged. Adaptive sag and area/station checks validate the resulting grid.
All four refusals were eliminated without arbitrary winding overrides or
nonzero geometry culling. The exact M19 pole construction is entered via a
narrow graph/face checked RAII scope, not an environment switch.

## Validation

- audit_m20_uv_kernel.py directly links the verbatim Rust UV clipping
  kernel and tests all 595 distinct repaired non-pole faces from the pinned
  M19 source-only witness. All passed area, native station and sampled
  analytic error checks at the original M19 grids; max observed
  0.141826 mm (benchmark-results/M20-UV-KERNEL-PUBLIC-RESULTS.json).
- M20-NATIVE-FACE-PORT-PUBLIC-RESULTS.json reports the final exact native
  source-module diagnostic (including the seven analytically proven pole
  faces). All 602 distinct repaired faces qualified. Office 325,179 triangles,
  Housing 141,231; maximum non-pole sampled 0.149600 mm. Adaptive maximum
  regular grid size 32. No arbitrary orientation fallback.
- research/probe_m20_all_faces.rs calls the actual compiled native
  feature-only mesher on all distinct selected repair faces and asserts
  refusal of calls outside the exact source scope or with a wrong owner
  digest. Optional --local-mesh output contains source position arrays
  intended only for local independent geometry comparison, not publication.

Reference comparison and actual IFC writer gates are separate. These sag
checks are finite sampling, not a continuous bound or a solid closure
certification. The earcut-grid method may generate more triangles than the
M19 GEOS constrained-Delaunay prototype; that is a measured implementation
tradeoff, not a higher accuracy claim.
