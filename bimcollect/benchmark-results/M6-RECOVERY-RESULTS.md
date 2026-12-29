# M6 — Join-aware surfaces, room volumes, coverings and native perimeters

Rust 1.101.0 locked default-feature CI profile, Linux x86_64; IfcOpenShell
0.9.0.post1; fixed SOURCE_DATE_EPOCH=946684800. Base fork commit
6bca6e8c25be45c746d3ec6b1967bee290291c2e. Final binary SHA-256
dc7633170a0b757635a8d297f3e13d72ff0716eab7d203ecd50ca72b5bf08ea1.
All added IFC quantities remain explicitly opt-in via --recover-quantities.

## Measured results

| Recovery family | Core 11 pairs | Added holdouts | Total |
|---|---:|---:|---:|
| Exact native wall NetVolume and one-layer Length | 52 | 1 | 53 |
| Curtain mullion kept-end-aware NetSurfaceArea | 25 | 28 | 53 |
| Native closed circular family-space mesh NetVolume | 84 | 42 | 126 |
| Native room-outline-corroborated bounded mesh NetVolume | 10 | 3 | 13 |
| Native folded ceiling Width | 19 | 19 | 38 |
| Native compound wall covering Width | 5 | 0 | 5 |
| Native square roofing-family Width | 13 | 10 | 23 |
| Native actual outer cut-floor perimeter | 9 | 5 | 14 |
| Native exact line/arc sketch perimeter | 1 | 0 | 1 |
| Legacy room actual height and stored solid NetVolume | 0 | 12 | 12 |
| **Total** | **218** | **120** | **338** |

All 338 are verified against independently exported original reference IFC
quantities or supported reference geometry. No previously present IFC
quantity is overwritten. The 12 legacy fields comprise 4 on a same-save
Revit 2020 control and 8 on the existing Revit 2022 house holdout.
The timber office as-built pair is a newly tested public held-out model,
contributing 108 additions. The 11 core fixtures retain their own
denominator; the 11 additional fixtures do not silently enter that score.

## Core conventional score

An additional 14 specific defective reference floor perimeters were proved
using exact reference geometry and unit factor 304.8 (5 office and 9
housing). They sum real outer and, in these cases, hole/piece perimeters
as raw feet under a millimetre length unit. Do not reproduce these raw
values as standard IFC perimeter. The actual measured outer boundary is
the intended physical quantity. In the core, 9 of those newly diagnosed
defects have newly recovered outer-only physical measurements; one legacy
proved defect and several new ones remain withheld.

After excluding the 14 additionally proven defects, M5 was 43,030/45,396;
M6 is 43,239/45,396 (**95.25%**) explicit conventional reference quantities
present and in tolerance (209 new comparable fields, 9 corrected physical
perimeters separately). Remaining legitimate conventional omissions:
2,157, including unmatched reference elements. This is a benchmark result,
not a claim that every RVT release or geometry type has 95.25% coverage.

## Why these rules are narrow

- Walls: independent native one-layer plan/closed mesh and held Qto agree;
  bounded tiny-gap planar native shell volume uses existing 1e-5 bound.
  This is a physical measurement, not a bounding-box ratio. Layered wall
  full location length and trimmed Axis length may have different exporter
  semantics; ambiguous lengths remain review-only.
- Mullions: independent 2024 host grouping with near-singular oriented-box
  floor 0.001 for kept-end inference, and actual native saved closed mesh
  prism with held volume corroboration, never a box area. Default grouping
  and 0.05 solver remain unchanged. Office 25 additions equal the precise
  upstream #2597 set; independent reference surface geometry also confirms
  all 25. Timber 28 additions independently validated. Do not fill full
  mesh surface indiscriminately when the exporter removes joined end faces.
- Spaces: direct/native circle-prism closed mesh with independently
  measured analytic ring corroboration, with mesh volume error bounded
  within 0.1%. All 126 newly recovered circular-space volumes pass actual
  reference circle geometry (maximum relative error below 0.048%).
  13 complex room volumes use a native floor-outline agreement and the
  existing bounded tiny-gap 1e-5 volume method; all 13 match reference
  Qto, 11 also pass strict independent reference polyhedron checks. Two
  multi-shell reference solids lack strict independent containment proof,
  so geometry verification is not claimed for those two. Actual room
  height and stored native prism volume for legacy files are independently
  checked against the actual reference extrusion, not gross volume.
- Coverings: exact native folded owner and its explicit pieces, each
  depth agreeing with the attached native layer thickness; or direct
  exact compound layer measurements (not generic bounding-box thickness).
  Square roof-family footprints are orientation invariant and require
  an existing measured GrossArea with exact closed square geometry.
  Nonsquare family Width requires the native exporter profile axis.
- Slabs: exact native sketch line/arc length and native constant-depth
  closed prism corroboration. Interior holes and openings must match
  one-to-one and through depth, never be counted as outer perimeter.
- Railing contiguous-collinear path extension passes its strict helper
  contracts but yields zero additional quantities on these models; no
  unvalidated values are counted.

## Upstream comparison — targeted adaptation rather than bulk merge

Pinned upstream 1778255ea91bceffb3405e862195b1f26b11435e, exact
binary SHA-256 1368ed950799178ae306fadc919cc5970fab9a5e4318248a3a6b12cf853cc7bd.
The office pair has the same exact 10,003 mullion, 607 wall and 308 space
GUID/class matches. Upstream #2597 (ec91dbf2) independently adds the same
25 missing mullion surfaces with no prior surface changes.
However, upstream adds 46 matching new wall Length and 188 new differing
wall Length against the pinned Reference View, leaves 129 missing,
and loses three previously valid M5 lengths. The 188 differing lengths
all have the upstream native Dimensions.Length matching the reference;
upstream standard Length follows the trimmed Axis. Other existing
verified fields also disappear, and shape representation counts change.
The upstream implementation is physically useful, but not a safe
drop-in replacement for the fork's invariant reference-compatible
path. See M6-UPSTREAM-PROBE-AGGREGATE.json for the read-only evidence.
The new recovery borrows only the needed measured semantics.

The new Apache-licensed same-save Revit 2020 room control has exact 2.4384 m
heights and actual independent geometric volumes 198.095616 and
124.455936 m³. The reference's explicit GrossVolume is exactly
1000× actual geometry under its declared m³ unit; two proved
defects are counted separately, not substituted for NetVolume.
Other unresolved reference fields remain unresolved.

## Acceptance

All candidate outputs are compared to reproduced M5 opt-in output and
normal output: exact off-mode IFC/diagnostic/takeoff file hashes,
prior standard values and recovery evidence, and semantic geometry and
non-Qto products, material/types and relationships. The new verified
measurements are additive and default output remains unchanged.

- 66 Python oracle tests and 21 standalone Rust mesh/native wall contracts
  passed. Independent helper contracts for covering/rail chains and
  strict room/prism/curve geometry were also exercised.
- Original 11 + four previously added 2025 staircase variants + five
  previous version holdouts + 2020 same-save control + timber office:
  22 public pairs. Holdout comparison retains prior limitations in
  legacy quantity compatibility; nothing here certifies universal coverage.
- No private RVT/IFC model data, element records or unlicensed fixture
  bytes published. Source and fixture pins in the aggregate reports.

Machine-readable aggregate and hashes: M6-RECOVERY-RESULTS.json,
M6-HOLDOUTS-RESULTS.json, M6-UPSTREAM-PROBE-AGGREGATE.json.
