# M7 — Analytic circular volumes, curved landings and native proxy surfaces

Base fork commit `b4cdf2f5d6a4b17a52a25fd3ae8052fc6d948778`.
Rust 1.101.0 locked default-feature `ci` profile, Linux x86_64;
IfcOpenShell 0.9.0.post1; fixed `SOURCE_DATE_EPOCH=946684800`.
Final tested binary SHA-256
`b1ab100355536c16e88a2d440f4eec87843ecc7beef13574edca9c079f67092a`.

All additional standard measures require `--recover-quantities`. Existing
standard values and the default output are protected by the regression gate.
The explicit wall-length review selector never writes IFC Qto or alters the
source sidecar.

## Verified output census

| Recovery family | 11 core pairs | 4 extra stair pairs | 7 holdouts | Total |
|---|---:|---:|---:|---:|
| Native family-space analytic GrossVolume | 84 | 0 | 42 | 126 |
| Native single closed planar proxy NetSurfaceArea | 23 | 12 | 16 | 51 |
| Native disjoint closed planar proxy NetSurfaceArea | 6 | 12 | 20 | 38 |
| Native curved tread perimeter, depth, gross area, gross volume | 4 | 0 | 4 | 8 |
| **Total** | **117** | **24** | **82** | **223** |

Six of the 23 core single-shell proxy measures are from the public RE1
architecture/electrical/mechanical models whose IFC2X3 Coordination View
exports contain no explicit dimensional Qto. Those are separately tested
against independent actual closed reference geometry: never count them as
new conventional reference-quantity matches. For this narrow exporter
convention, the ordinary oracle may only accept the two explicit
native-proxy methods on the correct GUID/class/Qto field and SI unit,
with a closed reference tessellation, no unresolved or explicit Qto for
that field, and no dimensional reference Qto in the source. Otherwise
existing reference Qto rules remain in force.

## What makes these values distinct

- The 126 circular family-instance spaces have exactly one validated
  vertical unvoided ring body. Existing M6 NetVolume remains the measured
  tessellated solid, while Revit 2024 GrossVolume uses a separate analytic
  radius and depth. The reference is a mapped singular exact circular
  extrusion. A regular room prism does not inherit this exporter policy.
- Both public offices contain one native landing tread with four lines and
  one arc. The exact closed and simple analytic indexed profile and vertical
  native extrusion measure perimeter, depth, area and gross volume;
  already-held NetVolume corroborates the prism. Open, intersecting,
  retracing, malformed, nonvertical or ambiguous multi-arc profiles refuse.
- A planar native proxy body must have existing independently held
  NetVolume from the native saved-mesh pass, no hosted cuts or uncertain
  pieces, and a complete closed mesh. Count only complete oriented
  edge-connected shells. The multiple-shell path requires strict pairwise
  separation of bounding intervals and individually positive, closed,
  uniformly oriented components; touching, nested, overlapping and
  duplicate shells refuse. Neither path calculates area from a box.
- The [explicit length basis selector](../WALL-LENGTH-SEMANTICS.md)
  returns native location or trimmed review evidence only. In the office
  and housing, 549 unique missing-length location and 117 trimmed evidence
  choices are available under explicit selection. 115 of the 117 shared
  rows differ by more than 1%; there is no valid unconditional choice.

The initial experimental legacy wall and nonsquare roofing-family
producers yielded zero new fields on the applicable public cases. They
were removed from the final build, not shipped as unused native scans.
See [deferred research](M7-DEFERRED-RESEARCH.md) for measured source
topology, door exporter semantics, covering-family and old-wall leads.

## Regression results

All 22 historical public pairs passed the full final audit. All 66 default
IFC, diagnostics and takeoff files reproduce the M6 SHA-256 digests
exactly. All prior opt-in quantities, recovery provenance, review
evidence, and non-Qto IFC semantic graphs are preserved. Every one of the
223 additions passed the strict reference and specialized geometry gates:
217 explicit reference matches and six independently verified RE1
geometry-only measures. The additional two Revit 2019 controls have
12 exact final artifact hashes, no new recovery, and no regression in
the 24 existing comparable quantities. Total 24 public pairs.

The unchanged core denominator is 45,396 legitimate explicit reference
measurements after documented defects. M6 was 43,239/45,396 (95.25%);
M7 is **43,350/45,396 (95.49%)**. The 111 new conventional core matches
reduce omissions to 2,046 (1,999 matched missing plus 47 unmatched).
The six geometry-only core measures increase actual physical evidence
but not that conventional percentage. Previously known defects (including
10,357 mullion section and 53 slab perimeter reference values) and four
old holdout mismatches retain their prior classification. No newly
incorrect or unverified additions.

109 Python tests and 29 actual-source standalone proxy/member contracts
passed. Additional targeted Rust helper contracts and geometry probes
tested the analytic circle, curved tread and separated planar proxy paths;
all production changes were also verified through the actual native
CLI. This is not a production-readiness or universal accuracy guarantee,
and no private client RVT/IFC data was used.

[Aggregate results](M7-RECOVERY-RESULTS.json) |
[Additional holdouts](M7-HOLDOUTS-RESULTS.json) |
[Revit 2019 controls](M7-2019-CONTROLS.json) |
[Reproduce the benchmark](M7-REPRODUCE.md)
