# M5 measured dimensions and quantity recovery

Rust 1.101.0 locked default-feature CI profile, Linux x86_64; IfcOpenShell
0.9.0.post1; fixed SOURCE_DATE_EPOCH=946684800. Final binary SHA-256
2595506e1c172731f043eb393107c784a98ca21d094b06dcf5d912f6db97b439.
Base stable commit 9234ffcde1ec87bfc1a764dc40c0fd8e99a2ffd0.
M5 remains opt-in via the existing --recover-quantities flag. The normal
conversion is not changed.

## Measured additions to the 11-model core suite

| Family | New standard quantities | Verification |
|---|---:|---|
| Rebated door frames and true curtain-panel door | 201 | 67 doors × width, height, area; actual reference geometry and Qto |
| Covering widths | 139 | 95 native placed layers, 44 exact compound wall type thicknesses |
| Wall dimensions | 83 | 50 lengths, 33 heights, held quantities and exact native shape |
| Rooms | 46 | 45 floor/ceiling areas and 1 closed native net volume |
| Floor perimeter and square length | 40 | 38 corrected physical perimeters, 2 standard side lengths |
| Stair landing dimensions, area and volumes | 24 | 6 landings × perimeter, depth, gross area, gross volume |
| Stair support cross-section, surface and gross volume | 20 | 4 supports × 5 quantities |
| Level straight railing length | 13 | Sketch and full-length closed prism agree |
| Remaining mullion true cross-section | 9 | Native transform axis plus independent held volume; exact reference profile/mesh |
| **Total** | **575** | **575 independently verified; no unverified additions** |

The rebated door frame rule measures actual end caps and the three-sided
trim flange, rather than subtracting a fixed trim size from OverallWidth
or OverallHeight. All 66 reference frames passed the independent reference
geometry oracle; one separate solid curtain panel exported as a door
also agrees with its independent reference body. This identifies measured
insertion dimensions, not an arbitrary door-envelope rule.

All 10,704 original M4 recovery values and provenance are preserved.
M5 does not overwrite any present quantity or relabel an estimate as
standard Qto. Previously review-only values are promoted only where the
same measurement passes the new narrowly scoped rule.

## Core completeness and reference defects

We additionally proved 39 specific reference slab perimeters are stored
as raw feet in a millimetre IFC, by independently measuring the actual
reference geometry and checking exactly the 304.8 conversion ratio.
38 corrected physical perimeters are recovered; one remains withheld.
The 10,357 already documented mullion reference defects remain separately
counted; 10,355 now have verified true cross-section, and two remain
withheld. Ten other RE1 mullion sections, already added in M4, were
independently geometry verified even though the reference lacks Qto.

Using the same newly corrected denominator, M4 was 42,535/45,410
(93.7%) and M5 is 43,030/45,410 (**94.8% present and within 1%**).
495 new legitimate explicit reference fields are present, 47 corrected
defective fields (38 perimeters + 9 sections) are independently verified,
and 33 RE1 room floor/ceiling fields lacking reference Qto are independently
verified from actual unvoided horizontal reference extrusion profiles.
2,333 matched and 47 unmatched legitimate explicit reference measurements
remain missing (2,380 total). All 43,030 comparable conventional values
agree within 1%; none disagree. This scope is not universal RVT coverage.

## Expanded holdouts

Four additional R2025 stair/room configurations (end riser off, no risers,
monolithic, spiral) add **44/44 independently verified** fields (24 room
areas and 20 stringer quantities), preserving all prior Qto and geometry.
Five additional pinned pairs across Revit 2015, 2020, 2022, 2024 and 2027
add another **20/20 verified** stringer fields (10 each on 2022 and 2027).
Across 20 public model pairs, this is **639 new independently verified
measurements** relative to M4.

The five version holdouts retain four pre-existing explicit Qto mismatches.
Their much lower coverage is not hidden in the core score: 2022 28/188,
2024 145/234, 2027 169/311 in tolerance. The 2020 reference contains zero
explicit dimensional Qto, so cannot validate quantity correctness.
For the 2015 structural pair the numeric tags match all 241 elements,
but GUIDs do not match the optimized IFC2X3 reference; the separate tag
audit normalizing only equivalent wall classes finds 243 in-tolerance,
252 differing comparable quantities and 582 missing (1,077 reference
fields). 16 footing/slab class differences must not be conflated. This
is a major outstanding compatibility limitation, not a new regression;
reference optimization and different save/export times may also affect
the comparison. See M5-HOLDOUTS-RESULTS.json for aggregate evidence.

## Acceptance and next steps

- All 20 off-mode IFC, diagnostic and sidecar artifacts reproduced their
  respective M4 baselines byte for byte (60 artifacts). Non-Qto geometry,
  placement, product/material/type/relationship graph equivalence and all
  prior opt-in quantities proven on all 20.
- 37 Python oracle contracts and 11 standalone Rust mesh section contracts
  pass. Independent measured frame geometry oracle checks all 66 reference
  doors; room prism profiles, defective perimeter conversion and reference
  member section geometry use dedicated strict oracles.
- No private RVT/IFC files, client data or model bytes published. Public
  references and fixture pins are inherited from the upstream corpus.
- Remaining priorities: joined wall definitions, actual complex room
  solids and cylindrical family-instance spaces, curved sketch perimeter,
  complex custom openings, join-aware mullion surfaces, structural and
  older-version identity/quantity compatibility, additional native
  geometry and materials/MEP. Do not use a bounding-box ratio, fabricated
  frame deduction or incorrect exporter number to raise coverage.

Machine-readable per-fixture counts, method tallies and hashes:
[M5-RECOVERY-RESULTS.json](M5-RECOVERY-RESULTS.json).
