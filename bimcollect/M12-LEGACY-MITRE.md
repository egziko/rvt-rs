# M12: native single-mitre wall quantity witness

This narrow opt-in path fills only a missing `GrossFootprintArea` or
`GrossVolume` for an independently measured 2019 one-layer wall plan. It does
not infer a joined centerline `Length`, `GrossSideArea`, `NetSideArea` or
`NetVolume` from a mitred body. It never changes geometry, existing quantities,
user export units, or default conversion behavior. It runs only in the
existing `--recover-quantities` lane.

## Source gate

- Exact native save/release cohort 2019; unique `SWall` element identity and
  verified wall category in the existing selected native graphics scan. One
  positive material-layer width; no stacked wall, explicit opening, alternate
  representation map or split body. Ordinary bounded graphic primitives belong
  to the actual wall; unknown, foreign, hidden, filtered, unsupported or
  unclassified auxiliary faces remain refused.
- Complete raw directed-edge closed single shell; no degenerate triangles;
  no synthetic closing faces, record-box-only measure, repaired or substituted
  mesh. Every triangle is a level cap or lies on one of the exact boundary
  planes. Both caps have one coherently wound boundary loop, the same convex
  four corners (after removing only demonstrably collinear edge subdivisions),
  and consistent measured area. Side-plane areas fill each actual side.
- The two opposing long edges must be parallel, and both ends span the exact
  one-layer thickness. Exactly one is perpendicular and the other the measured
  30-degree mitre (longitudinal shift = thickness / sqrt(3)); no generalized
  arbitrary nonrectangular wall, multi-layer gross-volume inference, or other
  angle admitted. Closed mesh volume independently agrees with cap area times
  height. Held width/height/footprint/volume must be unique with matching units
  and values; already exported quantity values remain immutable.
- The M10 rectangular lane remains first and unchanged. New single-mitre proof
  is stored separately and only approved field pairs are proposed. The old
  native-wall volume/length cache is not populated with a prism shortcut.

## Independent same-save reference scope

Two existing Apache-2.0 original-wall Revit 2019 controls from
[upstream issue #1982](https://github.com/DrunkOnJava/rvt-rs/issues/1982),
pinned with exact RVT/IFC hashes in the existing M11 aggregate. Before any
candidate actual conversion the eight standard Qto were all confirmed absent
from the M11 prior-on output, while the matching native IFC instance identity,
explicit dimensional Qto and direct, horizontal, whole arbitrary extruded
profile measures independently agree:

| Public fixture | ElementId | Reference footprint (m²) | Reference gross volume (m³) |
|--|--:|--:|--:|
| function | 2464 | 2.212660669829416 | 6.637982009488250 |
| function | 2466 | 0.909252286780390 | 2.727756860341170 |
| parameters | 2469 | 2.302660669829416 | 6.907982009488250 |
| parameters | 2471 | 0.909252286780390 | 2.727756860341170 |

These are independent native same-save references, not measured candidate
emissions. A field is not counted as newly recovered until an actual candidate
conversion passes the independent delta gate. Tolerance against source IFC
explicit dimensional quantities is 1e-4 relative or tighter; the reference
itself must independently agree with its physical sweep to 1e-9. Prior Qto
values, prior report evidence, identity/type/placement/material/relation graphs,
and ordinary diagnostic bytes must remain unchanged.

## Reproduce

Restore the 25 pinned pairs using `bimcollect/fetch_m9_fixtures.sh` as in M11.
Build an exact M11 `rvt-ifc` (`bd28687ae18ef82851bde8904703ef1f7de9da02f7f2252b712a39534a51fecb`)
and candidate with the locked Linux x86_64 Rust 1.101.0 `ci` profile; install
IfcOpenShell 0.9.0.post1. Run:

```bash
python3 bimcollect/run_m12_legacy_mitre_regression.py FIXTURE_DIR \
  --binary path/to/candidate-rvt-ifc --baseline path/to/exact-m11-rvt-ifc \
  --output-root local-results --jobs 1
```

Release acceptance: actual 75/75 default artifacts byte-identical M11, all 25
opt-in diagnostics byte-identical, actual 71/75 opt-in artifacts exact M11
(only the two approved IFC/report pairs may change), actual M11-on baseline
reconstructed for both changed controls, exactly eight new reference-verified
standard Qto entries, and strict unchanged prior evidence/non-Qto IFC graph.
`audit_m12_legacy_mitre.py` also audits a single actual prior-on/candidate-on
conversion directory against the corresponding exact native reference.

The source-contract tests include a native synthetic single-mitre prism,
collinear subdivision, rotated/translated prism, and rejection of a rectangle,
unmeasured angle, double mitre, contradictory width/height, missing/duplicate
triangle, winding error and nonmatching cap. These verify the narrow
mathematical contract; the release also requires the actual native file gate.

## Final actual result

The combined candidate (`6685d4609736343d96527e5f54c8fe968c88cfa58a712c4d05eb82f16627df2f`)
passed the independent strict delta audit for all eight approved fields.
The worst reference relative residual was 1.5544e-15. All 25 pinned public
same-save fixture pairs passed: 75/75 default artifacts exact M11,
71/75 opt-in artifacts exact M11, all 25 opt-in diagnostics exact, only the
two explicitly approved IFC/takeoff pairs changed. All prior evidence,
standard quantities, identities and non-Qto IFC graphs were preserved.
The [actual public aggregate](benchmark-results/M12-LEGACY-MITRE-PUBLIC-RESULTS.json)
has SHA-256 `b9edcbc18d9546a79308e50ebb95c526947d9ca987cb609d0490de6f7ab1ff74`.

No original fixture or user-model derivative is committed. This older-release
witness must not be extrapolated to 2023–2026 mixed-layout models awaiting
matched native IFC exports.
