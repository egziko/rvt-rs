# M53 candidate — bounded native DirectShape structural column cylinder

**Source-only research; no IFC writer, normal behavior or standard quantity
promotion.** The public Revit 2026 Villa Savoye pair and accompanying final
report are pinned in `bimcollect/benchmark-results/VILLA-SAVOYE-DISCOVERY.json`.
The publisher describes native project saving and IFC4 export in its final
modeling run. The independent M52 metadata audit now establishes that its
ContentGUID and all three save counters (5) match, but reference VersionGUID
**differs** from native BasicFileInfo and is absent from the validated native
History member. Thus exact same-save provenance is not qualified. It is
useful cross-version-identifier typed reference evidence, not a release gate. All source, reference, and actual M49 conversion
artifacts remain local, never committed.

A separate source census of all 34 current DirectShape structural columns
was complete: 34 exact indexed/emitted/complete channel-102 owner graphs,
0 unsupported, 0 stale/alternate-route, 0 unread partitions, 0 missing owners.
Every source category is `-2001330`; each root owns its DirectShape geometry
cell, GElement and exactly one Geometry carrier, with identity source transform.
Each shape has one direct copy-and-tag form step and no cut, postcut, tweak,
adjustment or non-BRep steps, nor active snapshots. Exact native face and edge
history IDs agree with the declared geometry. Each contains two level planes,
two vertical cylindrical halves, four complete circular half-edges and two
axial seams, four closed loops (2/2/4/4 edges), and six edges each represented
exactly twice with opposed orientation. The certificate verifies all explicit
forward pointer edges and unique nonanonymous back-reference tokens,
actual source bounds, positive dimensions, orthonormal measured basis,
closed in-order loop ownership, cap/side plane-circle intersection, half-domain
coverage and monotonically ordered saved UV stations. Numeric checks are
bounded to 1e-9 ft or radians, not fuzzy mesh welding. 1,904 paired source
stations agreed within 7.10543e-15 ft. For the exact admitted profile, the
unvoided intended envelope is one level cylinder; no arbitrary AABB or
triangle-based solid volume is used. Source area is pi*r^2; source geometric
volume is pi*r^2*h. The candidate/native reference comparison is separate.

| Evidence | Count / maximum relative error |
|---|---:|
| Exact source cylinder profile certificates | 34/34 |
| Actual other source-class controls refused | 10/10 |
| Native graph mutation controls refused | 12/12 |
| Existing candidate Length vs native axial span | 34/34 within 1e-7 relative |
| Independent occurrence `CrossSectionArea` vs analytic pi*r^2 | 34/34; 0.0133721% |
| Independent occurrence `GrossVolume` vs analytic pi*r^2*h | 34/34; 0.0133721% |
| Independent occurrence `NetVolume` vs analytic pi*r^2*h | 34/34; 0.00372207% |

All 102 missing-quantity reference comparisons used exact matching GUID,
Tag, `IfcColumn`, occurrence typed `Qto_ColumnBaseQuantities` field and SI
normalization. Distinct reference Gross/Net values differ slightly from the
analytic native cylinder; the small systematic difference is visible, not
copied from reference and not a claim the IFC tessellation is exact. All are
inside the declared 1% production quantity comparison target, but do not meet
the exact saved revision requirement and cannot qualify standard quantities. The baseline mesh exists independently; additional
authoritative `GrossVolume` and `NetVolume` semantics must be separately
reviewed against the no-cut source history before promotion.

## Reproduction

1. Verify exact public source and IFC SHA-256s from the discovery manifest;
   build exact M49 (the M50/M51 changes are documentation/research only).
2. Run the actual converter with `--recover-quantities --takeoff-report`,
   `--diagnostics --element-provenance --export-decisions --color-report` and
   fixed `SOURCE_DATE_EPOCH=0`. From this local report choose only unique actual
   `IFCCOLUMN` numeric native IDs. Never publish the raw local report or IDs.
3. Build `probe.rs` against the same `unstable-research` rvt library.
   `probe MODEL.rvt <space-separated native ids> > raw.local.jsonl 2> summary.local.json`.
   This probe retains its raw native object fields and graph pointers, so
   its output is private, even for public licensed fixture sources. Verify
   Revit layout/header 2026 and source route summary: every requested ID
   emitted exactly once, complete graph, no unread/unrouted/absent records.
4. Run `python certificate.py raw.local.jsonl` for aggregate source-only
   proof; call `certify` locally for its geometric SI values. Compare
   separately to the exact unique native-reference GUID, Tag, class and
   independently typed occurrence qset/name/unit, not type-level inherited
   quantities. Run source graph mutation and actual other-class negative
   controls. Never use IFC reference values in source certificate.
5. A future isolated Rust implementation must retain exact owner/type/class,
   source bounds, source topology/history controls, bounded aggregate reads,
   no default change, complete semantic/geometry/sidecar regressions and
   actual CLI writer validation before these values can become missing-only
   opt-in Qto. Do not claim support for arbitrary DirectShape or other releases.

The source-only report does not establish a watertight serialized IFC body,
viewer compatibility or production acceptance. No runtime changes or raw
model data are included.
