# M24: late-release MEP properties, tray ports, and conservative slab quantity correction

This milestone adds narrowly source-proven native corrections on Revit 2027
and a more conservative estimating-profile admission check. The two newly
pinned public model pairs are engineering holdouts, not a production
qualification. The existing incumbent provider is unchanged.

## New independent holdouts

The publisher's [Prefab RCC corpus](https://github.com/The-Studio-of-Sadiq/Prefab-RCC-feasibility-in-BD)
provides Revit 2027 native files and Autodesk IFC4 ReferenceView output.
Exact model hashes and publisher provenance are documented in
[public pins](M24-PREFAB-RCC-PUBLIC-PINS.json) and
[baseline results](M24-PREFAB-RCC-PUBLIC-RESULTS.json).
Both pairs share content-document IDs; the MEP pair also shares the exact
native/IFC VersionGUID and save count. The structural pair has a
VersionGUID discrepancy and is not a same-save oracle. Neither reference
contains typed IFC base quantities. All 65 MEP and 681 structural current
native owner GUIDs/Tags are independently matched; we do not use a forced
identity or geometry alignment. All 65 MEP bodies match their source-linked
reference endpoints and section dimensions within 0.01 mm; maximum
independent tessellated body AABB discrepancy is 0.371 mm for circular pipe.

## Actual MEP port and explicit native property correction

The original 21 cable-tray bodies are correct, but their 42 nested ports had
no ObjectPlacement, leading to an origin fallback in consumers. The new
scope requires exact current Revit 2027 owner, driver, connector manager,
rigid bounded GLine, two distinct unflipped endpoint connectors and native
connector indices, not type/name heuristics. Actual IFC results:

- 42/42 tray port positions within 4.17e-12 mm of the native same-save IFC,
  outward axes exact. 88 previously placed pipe/duct ports, 130 stable port
  GUIDs, 65 nesting relations and zero interelement port connects preserved.
  No connectors or links inferred; no body or quantity changed.
- With explicit `--revit-property-sets`, 358 native occurrence values added
  across 65 owners: 130 Mark/Comments strings, 65 lengths, 99 pipe
  nominal/internal/external diameters, and 64 rectangular duct/tray
  dimensions. All 358 same-save independent reference values and IFC
  nominal types matched (228 length measurements with max absolute
  error 1.78e-15 m). Added 130 occurrence psets and 130 relations, no type
  properties. Existing property roots, identity, Qto sets/values and
  material/geometry unchanged; takeoff and colors byte-exact. The sole
  diagnostics count change is exported.total_entities 472 to 602.
- With property-set flag disabled, no new properties and all three sidecars
  byte-exact. All 1,137 normalized other roots exact, excluding only the
  intended placement of the 42 ports. The eight original/current ON and
  OFF artifact hash comparisons for the final v2 build preserve these exact
  actual v1 qualified outputs. Final feature SHA
  `8e75d77d49ed0734b1266f8931607fa9459d9437194b40d5f1837ed01b2cefaa`.

See [tray](../M24-TRAY-PORTS.md), [native properties](../M24-NATIVE-MEP-PROPERTIES.md),
[actual tray checks](M24-TRAY-PORTS-ACTUAL-PUBLIC-RESULTS.json),
[actual native properties](M24-NATIVE-MEP-ACTUAL-PUBLIC-RESULTS.json),
and [final MEP parity](M24-V2-MEP-PARITY-PUBLIC-RESULTS.json).

## Slab shaft guard: withhold incorrect standard NetVolume

The structural reference is same-document but not proven same-save. Its
ten shaft hosts and native saved-graphic bodies both have the opening;
the incumbent output body already includes the cut. The old standard
NetVolume fallback was 45 m³, whereas the independently checked actual
body volume is approximately 44.55 m³. The current native source proves
one shaft, exact sketch relationship, four rectangular closed line
owners and the explicit current shaft+sketch reference in ten host records.
Historical pre-cut frame references are negative controls. The first
candidate failed closed because the sketch also owns 11 non-curve records.
The corrected bounded guard independently verifies all 27 current
native owner/route graphs (including ten dimension annotations and one
SketchPlane) and restricts the cut-host evidence to the current 2027 layout,
one distinct shaft, unique four-line sketch, strict interior containment
and native height interval. It removes only a false uncut assertion;
it never performs another cut, reconstructs a void, or adds a new
authoritative quantity.

Actual final-v2 tests, both recovery disabled and enabled:

| Measurement | Outcome |
|---|---:|
| Distinct unsafe standard NetVolume values withheld | 10 |
| Other typed quantities | All exact |
| Exact normalized forward graph fingerprints excluding ten leaves | 40,632 / 40,672 |
| Root GUID/class and product GUID/Tag preserved | 12,205 / 681 |
| Exact oriented host triangles | 1,440 in each mode |
| Interior empty shaft and exterior material rays | 90 + 40 in each mode |
| New review-only existing mesh NetVolume alternatives | 10 (44.55 m³, review required) |
| Max mesh alternative/kernel absolute difference | 3.98e-13 m³ |
| Diagnostics and color artifacts | Byte exact |
| New explicit IFC void relations | 0 |

The number of reported standard slab profile fields drops from 30 to 20
on this model. This is deliberate; the previously reported values were
contradicted by actual geometry. Review-only alternatives are clearly
separate, not standard Qto promotion. The explicit profile operation
reason code `shaft_opening_not_cut` is unchanged and does not mean a
saved-body shaft is absent. See [native source](M24-SHAFT-SOURCE-PUBLIC-RESULTS.json),
[v1 refusal](M24-SHAFT-V1-REFUSAL-PUBLIC-RESULTS.json) and
[actual withholding](M24-SHAFT-WITHHOLDING-PUBLIC-RESULTS.json).

## Estimating profile scope

The new MEP fixture originally reported 110/110 known-profile fields but
excluded 21 cable carriers; the structure excluded 70 footings despite
the known profile reporting 1,934/2,604 fields. The quality gate now
reports the actual non-opening physical IFC occurrences, profiled and
unprofiled class counts separately. Unprofiled classes force fallback
even if exact-file hashes are otherwise qualified. No invented field
denominator or quantity is added. Space/port/opening scope is kept
separate. Both actual preexisting holdouts still correctly fall back with
all prior refusal codes, identity, artifact bindings and quantity metrics
unchanged, and now explicitly identify the omitted class. Exact-qualified
synthetic unsupported class fails solely for that reason; supported
positive still admits. 39/39 production host, gate and staging tests pass.
See [profile gate results](M24-PROFILE-GATE-PUBLIC-RESULTS.json).

## Historical feature regression

The exact final-v2 feature build passed all 26 historical positive
conversions: 25 ordinary cases (100 exact hashes) plus the fully selected
M23 native valve review (four exact hashes). All 12 malformed DIFAT
controls and 22 selected feature refusals produced no artifacts. No
historical output drift, including prior 2027 models with recovery on/off,
and all unrelated published quantity/geometry evidence preserved. See
[feature regression](M24-FEATURE-REGRESSION-PUBLIC-RESULTS.json).

The final normal, non-feature GNU build (SHA-256
`25e2a833f7386fa014a0bcb258fed32299dbb9fe1bb1cd4dc7cf1f89921aa7c2`)
passed 29 positive conversions with all 116 feature-artifact hashes
exact: 25 historical ordinary controls (100) and the four new MEP property
and structural recovery controls (16). All 12 malformed inputs and both
pinned research-only requests refused without output; help passed and
all 286 source digest bindings remained unchanged. The complete Rust
library test suite passed all 448 tests (including the new strict source
controls). General Python discovery passed 835 of 837 tests, with only
two existing skips, and the dedicated production suite passed 39/39. See
[normal release parity](M24-PRODUCTION-PARITY-PUBLIC-RESULTS.json).

## Remaining qualification

There is no new authoritative Qto on the 2027 holdouts, no native
connectivity inference and no generalized structural opening semantics.
The unprofiled tray/footing classes, additional MEP/architectural family
geometry, representative quantity references and real BIMCollect test
host/viewer acceptance must still be measured. This milestone intentionally
strengthens fallback rather than declaring a model production-ready from
a high incomplete-profile percentage. Unit choices remain unchanged.
