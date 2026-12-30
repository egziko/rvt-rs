# M20 native selected trim path

`src/research/native_parametric_mesh/m20_trim.rs` is called only from the
selected M20 review resolver. That resolver must first establish the exact
current public source file/root/owner digest, rigid native transform and
selected carrier face census. The trim module independently checks the
carrier is native Geometry 384 (56 faces) or 417 (35 faces); each requested
face is in the actual carrier vector; all native loops belong to the face;
and every exact ordered Edge successor belongs to the correct side. Paired
edges resolve to the reciprocal face and sample count; original paired
samples are evaluated on the two source surfaces with a 0.12 mm cap after
the separately validated endpoint continuation. The 28 explicitly native
NULL-side open edges do not acquire synthetic counterparts.

For each measured loop, at most 64 orientation candidates are expanded
within its exact native successor order. Both endpoints of each adjacent
edge are evaluated; there is one unique orientation (or the identical
one-/two-edge cyclic order reversed). A small connector is accepted only
within 0.12 mm and normalized UV gap 0.02. Hermite connectors additionally
use the numerical degree-six Bernstein control-polygon path estimate:
restrict the tensor bicubic to the straight UV segment in each crossed
native knot cell, multiply Bernstein polynomials, and sum control polygon
edge lengths. The cap is not a globally rigorous interval certificate.

The native revolution axis pole is retained only for the measured endpoint
profile radius collapse; both source UV endpoints remain. The fixed ruled
generator on carrier 417 / face 858 / tag 61 permits its measured exact
edge 917 ↔ 929 endpoint connection (0.052 mm cap). Other small joints
choose one of the original stored UV endpoints, never a midpoint or fitted
point; all original interior stations remain. The trim ring must be a
simple polygon with a unique shell, disjoint holes, nonzero area and no
synthetic closure. Polygon validity and endpoint ordering are checked
before meshing.

Two source-pinned curved trim corrections are implemented:

* Carrier 384 plane tag 67 / face 663 paired with Hermite tags 66 and 73
  (edges 760/763): trace at the same native V stations. Search the native
  U envelope and Hermite knot grid for a unique sign-changing plane
  intersection, bisect, invert plane coordinates by the source Gram
  matrix, require plane residual <1e-10 ft and nearby source trace change
  <0.31 mm. Preserve all three original saved stations, insert 31 per
  adjacent interval on both surfaces.
* Carrier 384 revolution tags 140/146 paired with RuledSurf tags 141/139
  (edges 793/787): the adjacent native first spline profile boundary
  (v=0) has an exact current-source degree-three curve. The revolution's
  degree-two radial profile has sampled monotonic radius, and its native
  basis/range give a bracketed radial inverse, then source azimuth. Native
  original saved UV stations must match the inverse within 1e-9; each of
  the inserted 31 stations per interval has source residual <1e-9 ft.
  Neither correction uses reference IFC geometry.

The M19 raw source witnesses prove these specific corrections independently.
Before compiling M20, `audit_m20_trim_choice.py` emulated the Rust simple
polygon and exact endpoint enumeration on all 614 selected non-pole
loops in the two measured public source witnesses after the M19
source-only refinements. All 614 choices exactly matched the GEOS-based
M19 implementation; this is explicitly not a substitute for compiled
Rust source/mesh validation. Reproduce with:

```
python bimcollect/audit_m20_trim_choice.py "$OFFICE_RAW" "$HOUSING_RAW"
```

No general production topology, closed-solid or measured quantity claim.
