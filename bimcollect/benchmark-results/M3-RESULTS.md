# M3: measured native opening dimensions and strict quantity census

Rust 1.101.0 locked CI default-feature build (7m00s), IfcOpenShell 0.9.0.post1, fixed STEP date. Eleven public models converted; **all 11 IFC and diagnostics files byte-identical to independent pre-M3 conversions** (five original fixture hashes also match historical stable output). The schema 3 takeoff report changes intentionally. 29 matched public pairs are now identified/acquired; only 11 tested in this pass. No private model files in the fork.

## Native parameters

1,222 saved nominal door/window Width/Height parameter observations recovered with native parameter ID, storage and SI unit, and instance/type source ID. **1,214/1,214 comparable observations agree with Revit IFC within 1%.** Eight RE1 observations lack an explicit reference Qto. 22 observations independently match missing standard IFC Width/Height fields (8 office and 14 housing); they are review-only, not replacements automatically written into IFC. Rough opening values and uncertain IDs are not substituted. Native parameters are recovered with or without Revit property-set export; combined color and takeoff report matches the prior color JSON hash.

## Quantity completeness (not just precision)

The reference oracle covers explicit instance length, area, volume quantity values, in SI, matching exact GUID, class and quantity set/field. Counts are distinct measurements, not element counts. Seven references have explicit dimensional Qto. Four IFC2X3 RE1 exports lack dimensional Qto (not counted as proof of correctness).

| Fixture | Comparable and within 1% | Missing on matched elements | Reference values on unmatched elements |
|---|---:|---:|---:|
| Walls | 39 | 1 | 0 |
| Rooms, Doors, Windows | 57 | 27 | 6 |
| WallJoins | 65 | 7 | 0 |
| Gable | 37 | 5 | 24 |
| Rooms, Stairs | 63 | 38 | 6 |
| Concrete office | 37,699 | 11,935 | 0 |
| Concrete housing | 4,227 | 1,559 | 11 |
| **Total** | **42,187** | **13,572** | **47** |

0/42,187 comparable measurements differ beyond tolerance (1% relative or 1e-5 absolute SI). Against all 55,806 explicit reference measurements, that is **75.6% present and concordant**, not 100% completeness. Also 109 candidate measurements lack a comparable reference value (108 RE1, 1 housing); 270 candidate measurements are on mismatched-class RE1 identities. No comparability claim for those. All report-profile candidate identities represented exactly, including generated GUIDs. 18 profile classes in scope; the full census also checks explicit dimensional Qto outside report profiles.

Office IfcMember CrossSectionArea alone accounts for 10,003 missing fields; follow with joined wall Length (514), space GrossVolume (136) and covering Width (111). The next highest-coverage task is native member section recovery (not V/L guesses), with independent section geometry and reference validation. Existing IFC and default output are not modified.

Six Python oracle contract tests passed, 11 real public model sidecars passed strict consistency/identity/units checks, small standalone takeoff on/off IFC/diagnostics matched, and input collision refused unchanged. Combined takeoff/colour preserves IFC, diagnostic, takeoff and prior color report hashes. The added Rust unit-test module has not been compiled as a separate test harness; real CLI regression exercised the native path.

Full per-class and per-field results: [M3-RESULTS.json](M3-RESULTS.json). Model sources: upstream pinned R2025 archive, BIM4LCA concrete office/housing pairs and RE1 MIT fixture manifest. Structural Revit 2015 fixture acquired for separate version validation. Private matched reference pilot remains a later release gate as requested.
