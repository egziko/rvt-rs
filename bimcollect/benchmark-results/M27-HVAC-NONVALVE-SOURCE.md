# M27: Native collapsed-profile source review on five remaining public HVAC boxes

**Status: exact source-only visual-review evidence and isolated feature patch.**
No production category relaxation, no authoritative quantity, material, or
classification inference, no combined M23+M27 actual export. A separately
selected M27 candidate must reduce the ordinary same-flags HVAC baseline
from 91 to 86 box bodies, not from 20 to 15.

## Source identity and measurement

The source is the already-pinned public Nordic HVAC Housing Concrete
2024 RVT, source SHA-256
`7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`
and schema `0bfb947b3c9a0cec2ea9692873e3b0325f1c9387caaffddbce4cc2509e77cf21`.
The exact M23 same-flags ordinary baseline and previously verified vendor
GUID bridge are used to identify 4 RbsDuctInsulation / IFCCOVERING and one
FamilyInstance / IFCFLOWTERMINAL box refusal. The existing M23 opt-in
candidate identifies the same five; its separate 71 selected valve scope
is not included. The 15 known disconnected trim cases remain excluded.
The ordinary refusal is "collapsed ruled profile outside the measured
duct fittings"; not an unread or malformed native body.

The independent source probe reads exact current channel-103 graphs and
their bounded raw bodies; verifies source owner IDs, SHA and raw native
field spans; performs the existing ordinary saved graphics read without
environment overrides. Across 5 target roots plus 8 deterministic
same-class current saved graphics negative controls, all 18 native owner
records decode complete, no unread partition and no refused graph:

- 4 coverings: each direct single owner, one nonempty carrier, ten native
  face primitives. Triangle counts 244,356,324,324.
- One terminal: one drawn native symbol owner, 24 ordered selected
  carriers, 23 nonempty and exact empty Geometry carrier with 3 empty
  vectors, 148 primitives, 4,222 triangles.
- All 5 raw collapsed carriers have four exact collapsed RuledSurf
  surfaces each: null native first profile pointer with exact point,
  ordinary GArc partner, unit normalized UV envelope, 3 closed-loop edges,
  explicit source region-free faces and inherited style. Across the whole
  five collapsed carriers, 50 exact raw native faces, 82 edges appearing
  on two reciprocal face sides, 272 compared source sample pairs;
  maximum reciprocal disagreement 6.126e-12 mm; maximum native loop
  endpoint discrepancy 9.394e-14 mm. Independent analytic point-to-arc
  interpolation equals the source evaluator on every recorded sample.
- No numerical gap repair, geometry guessing or changed tessellation.
  Each target has zero diagnostics, unbounded faces and region/material
  overrides. 8 ordinary controls have no collapsed flag. Total target
  5,470 triangles, 188 primitives, 27 nonempty native carrier leaves.
  Only a source-only geometry review is claimed.

## Independent visual diagnostic

The source, actual M23 candidate and vendor IFC use exact source identity
matching through the independently verified M23 native GUID/Tag bridge,
explicit project/site frame and IFC units, never fitted registration.
The vendor is **not** a same-save Autodesk geometry, classification or
quantity oracle.

| Native cohort | Geometry-only bidirectional worst sampled discrepancy to vendor | Old record box discrepancy |
|---|---:|---:|
| Four duct insulation targets | 0.1073–0.1634 mm | 76.78–219.14 mm |
| One terminal | 0.85874 mm | 159.13 mm |

All target source meshes strictly improve the previous box and are
below 1 mm on this finite sample metric. All four coverings have closed
oriented-edge incidence at a 1e-6-foot census rounding, zero degenerate
or duplicate facets. This is **not** a source solid/volume certificate.
The terminal has 55 bad incidence edges on the whole 23-leaf body.
It remains explicitly open visual review. The vendor class for the
terminal differs (IfcSanitaryTerminal vs current IfcFlowTerminal); no
reclassification. Among eight ordinary negative controls, source mesh
and actual ordinary IFC geometry agree within 0.001008 mm, and vendor
agreement varies including up to 99.52 mm for covering controls. This
checks frame alignment and reinforces that cross-export vendor sample
agreement does not prove general authored geometry truth.

## Isolated candidate and exact gate

`m27-hvac-review.patch` is a source-only candidate, zero-fuzz dry-run on
exact M24 runtime. The patch reuses the existing byte-pinned public HVAC
reader, validates an independent exact five-root cohort and six graphics
owners. Every selected root and draw carrier is pinned by current native
body digest and ordered rigid binary64 transform digest; exact raw
Geometry face/edge/shared surface vectors, four collapsed faces per
target, ordered native face census, source primitive serialization digest,
selection exclusion counts, and finite source triangle index arrays are
rechecked. No broader category reader change.

It adds a separate feature-only marker
`research_review_native_collapsed_profile_surface`. The ordinary
collapsed-profile category gate is unchanged except for the exact
explicit source-verified M27 review record. The ordinary decoder's
collapsed marker stays true. Only the M27 review writer branch accepts
these meshes; per-native-carrier open tessellated leaves are serialized
without new quantities, changing class, metadata, material or port
properties, inferred connectivity, or certifying closed volume.
The final output gate requires the entire exact selected set and proper
per-class leaf and triangle counts, otherwise refuses the output.

The source proof is not an actual writer qualification. The isolated
actual A/B runner and independent audit require exact old ordinary IFC
hashes (91 boxes), only five recovered body representations, all old
non-target geometry, identity, standard Qto and relation/material/
appearance/ports unchanged, exact takeoff and color sidecars, exact
target-only diagnostic change, precise source review marker/owner
digest/count, independent per-native-carrier oriented serialization and
actual IFC kernel surface/winding checks. Candidate kernel geometry
also independently compared to vendor using the same explicit frame,
still no same-save claim.

The separate negative harness tests missing/duplicate roots, held and
ordinary saved substitution, added held root, wrong public source,
modified input byte, ambient research environment, and incompatible
quantity/mesh/extrusion/nested/site options. Exact standard production
build must refuse this feature-only selection. All IFC/raw artifacts and
raw identity/geometry witnesses are local only.

## Reproduce in isolated local workspace

- `probe_m27_remaining.rs`: raw source proof; direct Rust compile against
  exact public M24 feature test library, pinned SHA in aggregate; no Cargo
  rebuild required. Scope selected from actual diagnostic records and
  same-class ordinary controls.
- `build_m27_pins.py`, `audit_m27_geometry.py`,
  `audit_m27_source.py`: digest pins and independent source-only metrics.
- `prepare_m27_patch.py`, `m27_review.rs`,
  `M27-HVAC-NONVALVE-PINS.json`: exact experiment source generator;
  parent may add stricter route checking, no admission relaxation.
- `run_m27_actual.py`, `audit_m27_actual.py`,
  `run_m27_negatives.py`: actual CLI, identity-bound graph and output
  gate; do not infer completion from source-only success.

Only source code/patch, manifest and sanitized aggregates are
publishable. No source model files, candidate IFC or raw owner/mesh
witness arrays.
