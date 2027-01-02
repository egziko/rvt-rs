# M65 public quantity coverage priority (research)

This is a read-only aggregate screen of previously measured public inputs,
not a new conversion, a native-source proof for missing fields, or production
admission. No private data was read. Public per-occurrence identifiers and quantity values
were used internally for matching only, never published; no geometry analysis
was performed. Exact source scope is the M64 regression binary
SHA-256 `7616a57f16dd2b2f6b777fa48ca9b1420cc60441e5827e248637b73439f67ce9`.

## The exact-reference corpus is exhausted for profile additions

The M54 revision witness and M59 preflight identified three *distinct* public
Revit 2025 model snapshots with exact saved-revision IFC4 References, plus two
alternate exports of the same snapshots. This screen independently reopened
only the three tiny public IFC pairs. The retained recovery-on converter
artifacts have **all 12 hashes equal** to their corresponding actual M64
regressions; reference IFC hashes and the saved-revision check were verified.
The existing matching-class, exact GUID/Tag, typed SI Qto comparator gives:

| Exact public snapshot | Occurrences | Positive fields matched | Within 1% or 1e-5 SI | Missing positive reference fields |
|---|---:|---:|---:|---:|
| 01_Walls (2025) | 5 walls | 40/40 | 40 | 0 |
| 11_RoofByExtrusion (2025) | 7 walls, 1 roof | 58/58 | 58 | 0 |
| 18_WallJoins (2025) | 9 walls | 72/72 | 72 | 0 |
| Total | 21 walls, 1 roof | 170/170 | 170 | 0 |

These are a small, narrow scope of positive quantity evidence. They do not
qualify arbitrary walls/roofs, even less slabs, columns, rooms, MEP or other
Revit releases. M59 records still lack authenticated operator export setup
and viewer acceptance. The existing wider M57 library contains 12 revision
pairs, zero exact; six comparisons (historical M55 candidate artifacts) are
ranking hints, not authority to recover/replace any standardized quantity.
In those historical cross-save comparisons, 64 positive reference Qto fields
were missing for spaces, 57 for walls, 22 for windows, 8 for roofs, 7 for
doors, 6 for slabs, and 3 for railings. 414 common positive member fields
were outside the numeric threshold; this merits investigation but cannot be
ascribed to a converter error without exact same-save native convention and
identity evidence. Do not reinterpret the offset save counter as an exact
match or infer correctness from geometry/mesh alone.

## Current sampled architecture + structural quantity coverage

Four public actual worker gate reports (different models) were retained:
M63 rooms (2025), office (2024), Villa (2026) with exact matching M64
regression takeoff hashes, and the M64 actual house (2026) worker. The
counted field is a positive exported Qto in the existing BIMCollect estimating
profile; review-only alternatives and withheld quantities do not count.
No denominator adjustment, missing class exemption or zero-as-positive.

| Class | Positive / expected | Missing | Largest missing fields |
|---|---:|---:|---|
| Wall | 383 / 512 | 129 | GrossFootprintArea 33, Length 32, GrossSideArea 19, GrossVolume 19 |
| Column | 34 / 136 | 102 | CrossSectionArea, GrossVolume, NetVolume (34 each) |
| Space | 58 / 135 | 77 | GrossVolume 27, GrossFloorArea 25, NetFloorArea 25 |
| Member | 272 / 320 | 48 | NetSurfaceArea 28, CrossSectionArea 16, Length 4 |
| Slab | 17 / 52 | 35 | GrossArea 11, GrossVolume 11, NetArea 7, NetVolume 6 |
| Stair flight | 2 / 14 | 12 | Length 6, NetVolume 6 |
| Railing | 14 / 24 | 10 | Length 10 |
| Plate | 39 / 48 | 9 | Width 9 |
| Ramp flight | 0 / 8 | 8 | Width 4, NetVolume 4 |
| Roof | 0 / 6 | 6 | NetArea and ProjectedArea (3 each) |
| Curtain wall | 4 / 6 | 2 | Length 2 |
| Door, window and building-element proxy | 280 / 280 | 0 | No positive field missing in these four results |
| **Total** | **1,103 / 1,541 (71.58%)** | **438** | Not independently qualified accuracy |

Coverage above is representative of these **four specific public reports**,
not a random sample or all candidate model coverage. Furniture and stairs
are also unprofiled in some models and excluded from the profile denominator;
the existing gate separately reports such classes and refuses accordingly.
The cut-slab reduction in positive fields is intentional safety, not a reason
for promotion.

## MEP (separate historical performance fixture)

The M61 Nordic 2024 HVAC gate report retained for M62 performance tests has
7,172/8,733 positive profile fields (82.13%), with duct and pipe lengths and
other tracked fields complete in this fixture. The largest single deficit is
1,363 covering GrossArea fields, followed by 198 proxy NetVolume fields.
There are 2,742 unprofiled non-opening occurrences in five classes (110 air
terminals, 447 duct fittings, 87 flow terminals, 1,728 pipe fittings, 370
valves). This is older actual diagnostic evidence (not a new M64 conversion).
No scope-wide coverage claim; these semantics need the native IFC4 Qto oracle
and classification proof, rather than category-wide exemptions or inferred
measurements from envelopes. This is neither a same-save native quantity
comparison nor a release result.

## Recommended next reference exports (in order of impact)

1. Architecture/structure: one approved model that covers columns and members,
   joined/cut/opening walls, cut and uncut slabs, rooms and preferably ordinary
   ramps/stairs. Ideally source native age 2023–2027. Prioritize typed standard
   cross-section/volume, wall length/footprint and gross vs net area and room
   floor area/volume. This addresses the biggest current architecture/structure
   profile gaps and the structural member convention uncertainty.
2. MEP: one approved model with duct/pipe insulation coverings, straight runs,
   fittings, valves and terminals, with deliberate native Qto output and source
   ownership. Record if a native exporter does not emit a quantity; missing
   native authority must not become a synthesized positive. Use distinct
   discipline reference files if needed, not a merged or revised export.
3. Additional representative modern releases for independent positive/negative
   holdouts before generalization. A new source can establish an eligible
   recovery candidate; it does not on its own qualify the whole converter.

Use the existing M59 exact persisted-source preflight handoff from the
isolated authorized Revit snapshot, preserving the native release. Before
opening/exporting, capture RVT digest; reopen without modification; native
IFC4 Reference View with base quantities enabled, same selected phase as
candidate, no view-only filter, split-by-level, linked-model or persisted GUID
changes; record exact Revit exporter build, phase, unit/room settings, source
revision and export setup privately. Close without save; post-RVT hash must
match pre-RVT hash. Pass reference and source through authorized private test
storage, never public commit or telemetry. Use the existing preflight and
actual class/GUID/Tag/typed SI comparisons. Independent viewer and test VPS
release checks still remain necessary. No need to ask for a repeat export of
the known public 2025 fixtures; their tracked positives are exhausted.

## Reproduce

`gap_matrix.py` expects the existing pinned public artifact/checkpoint layout
in a local scratch root and the previously hash-locked IfcOpenShell
0.9.0.post1 Python environment. It uses the existing M57 typed comparator
and M64 quantity oracle; run normally, not `-O`. It checks the M64 binary
pin, exact public IFC artifact and reference digests, M59 revision witness,
retained public gate/takeoff hashes and exact M64 regression takeoff parity
where applicable, and outputs only counts, public hash evidence and fixed
class/field names. No arbitrary path, geometry, source bytes or record-level
output is required. Earlier public artifacts can be reproduced using their
checked-in regression and gate command recipes. These scripts are evidence
research, not standalone qualification or gate code.

```sh
python gap_matrix.py <scratch-root> > GAP-MATRIX.json
```
