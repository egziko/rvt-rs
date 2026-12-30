# M13: strict 2022 quantities and native geometry research

Final Linux x86-64 default-feature CI binary (Rust 1.101.0):
`d377ceef1a41bd0bfb55620f0049e8b05903db62c21bc1faed24df23ddaf28b9`.
The 25-pair public regression, targeted final conversions and six controls
passed. The first candidate
was deliberately rejected: one independently pinned 2020 model with no native
IFC quantity sets acquired 111 unverified opening quantities. A positive 2020
research pair confirmed 12 values, but the source does not justify a principled
rule distinguishing the two cases. The final source removes all 2020 standard
promotion while retaining its research witness. The normal converter and export
units remain unchanged by these opt-in quantity lanes.

## Quantities independently confirmed on the actual final binary

| Standard IFC quantity scope | Verified additions |
| --- | ---: |
| Door and window Width, Height (29 elements) | 58 |
| Wall Height (19 elements) | 19 |
| Room GrossVolume, GrossFloorArea, NetFloorArea, GrossCeilingArea (7 rooms) | 28 |
| Total exact, independently approved 2022 cohort | 105 |

Actual final and first combined 2022 outputs are byte-identical (eight artifacts).
Two 2022 same-save native IFC models verified exact missing-only fields,
source/native identity, declared units, preserved prior quantities, unchanged
non-Qto graph and colors, and only the exact internal entity count change
from 15 and 14 new opening quantity sets. An eighth room has an extra
collinear wall face: its four measured values remain review-only. Revit 2022
nominal opening Area, wall gross/net and length remain withheld. All 24 actual control artifacts
(IFC, diagnostics, takeoff, colors; three authorized project models and three
public controls) match the previous converter byte-for-byte. Private records
and artifacts are not published. The Python suite passed all 308 tests.

## Actual canonical regression

All 25 previously pinned same-save pairs passed, 75/75 default artifacts
byte-identical and 72/75 opt-in artifacts byte-identical. The only changes
were the approved 2022 house IFC, takeoff and its exact 15-set diagnostic
entity-count delta; 52 standard fields matched native reference. The extra
2022 office passed 53 approved fields independently. All prior dimensional
Qto values, recovery evidence and non-Qto geometry are preserved.
[Machine-readable actual results](M13-QUANTITY-PUBLIC-RESULTS.json).

## Geometry experiments — not production admissions

* [Carrier adjacency](M13-CARRIER-ADJACENCY-RESEARCH.md): 24 exact source
  component/reference matches across 12 instances; native empty carrier
  explicitly proven. Full overlapping/spline bodies remain unproven.
* [Collapsed ruled witness](../M13-COLLAPSED-RULED-WITNESS.md): exact
  source generator-boundary subdivision relieves one class of T-junction
  without vertex movement. No complete-body closure or native quantity
  promotion. Private model evidence remains local.
* [Hermite research](M13-HERMITE-RESEARCH.md): one corresponding sampled face
  per basin passes the strict source-to-reference threshold; complete bodies
  are unresolved, and exact serialized pole proof refused.
* [RE623 tolerance lab](M13-RE623-VERTEX-TOLERANCE-RESEARCH.md): large visual
  error reduction on four waste terminals and seven doors, but failed strict
  surface and topology gates; unrelated space volume lost. Do not promote.

Further production qualification needs matching native Revit IFC with base
quantities enabled for the authorized project inputs; 2D printed-sheet fidelity,
precise MEP bodies and actual test-VPS acceptance remain separate tasks.
