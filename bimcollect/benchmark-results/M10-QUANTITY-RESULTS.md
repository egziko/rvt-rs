# M10 native geometry evidence and quantity recovery results

**Final actual CLI and strict independent oracle: PASS (25/25 public same-save
RVT/IFC pairs).** 25 new missing-only IFC dimensional quantities were recovered
and independently verified. No existing exported quantity changed, no
unapproved quantity was added, and the audited non-Qto IFC graphs are
equivalent. This work improves quantity evidence from native geometry; it
does not change the exported geometry or claim generic RVT completeness.

## Scope and result

Baseline: M9 commit `62584722a49ff4c3e6bdd806b227aced90f509e6`, locked Rust
1.101.0 ci default-features IFC binary
`8f1c8c84ad05709555a45fd96cb5043c01db391f0822cd77f571bce2711fb3db`.
The 25 public same-save RVT/IFC fixture hashes and exact baseline on/off
artifact hashes are pinned in the M9 aggregate. Final immutable M10 IFC
binary SHA-256:
`e3f2338fad95397413910239e3eb795bfb78f0fa9ffcb03ec0be22869407b7a5`.
Tests use IfcOpenShell 0.9.0.post1. No original RVT is changed; IFC metres,
m² and m³ remain unchanged.

| Public witness scope | Actual new fields | Explicit reference verified | Geometry-only verified |
|---|---:|---:|---:|
| 2019 East rectangular wall, function fixture | 4 | 4 | 0 |
| 2019 East rectangular wall, parameter fixture | 4 | 4 | 0 |
| Six 2020 directly native rectangular walls | 12 | 12 | 0 |
| 2024 directly native closed compound floor | 5 | 4 | 1 |
| **Total** | **25** | **24** | **1** |

The narrow native proof allows only scoped, classified auxiliary/untrimmed
faces while requiring the complete measured own solid. It retains the actual
raw unbounded-face diagnostics rather than reinterpreting unbounded surfaces
globally. Ambiguous ownership, incomplete solids, unmeasured or unresolved
reference fields remain outside the promotion gate.

The two legacy 2019 East walls recovered Length, GrossFootprintArea,
GrossSideArea and GrossVolume. The six 2020 walls recovered Length and
GrossFootprintArea only; the 12 duplicate reference NetSideArea/NetVolume
keys remain unresolved. The independent legacy reference geometry oracle
verified all 20 fields (worst relative residual 1.022e-14). No arbitrary
mitred wall length/side area, duplicate Qto key, or bounding-box-only
volume was promoted.

The housing floor public ElementId 1457056 recovered:

| Standard IFC Qto field | Actual candidate SI measure | Independent reference |
|---|---:|---:|
| Width | 0.395 m | 0.395 m |
| Depth | 0.32 m | 0.31999999999999656 m |
| GrossVolume | 28.5886898715879 m³ | 28.58868987158732 m³ |
| NetVolume | 35.2891640602407 m³ | 35.2891640602407 m³ |
| Perimeter | 47.6239999726884 m | 47.623999972687855 m, actual outer geometry |

The native reference perimeter has a documented unit anomaly, so the
perimeter is verified against intact reference geometry instead of the
erroneous raw Qto. The same-save independently reconstructed contiguous
floor layers and matched full-through void corroborate NetVolume and all
four related fields (worst relative residual 2.021e-14). Width, Depth and
Perimeter are outside the takeoff *tracked profile* but are independently
measured standard dimensional IFC Qto. They must not be counted as newly
filled tracked-profile fields. Values above are presented to distinguish
the measured semantics, not to imply physical construction tolerances.

The reviewed [allowlist](../m10_auxiliary_approved.json) identifies all 25
additions by exact public IFC GlobalId, native tag, set, field and method.
SHA-256
`4741269d0f3766f50f90c1252e091f1f4af733fa09219433a6b47d39e68574e9`.
The actual final strict gate independently verifies every approved row;
none are absent and none are unapproved.

## Actual release gates

| Gate | Final result |
|---|---|
| Exact RVT and same-save reference IFC input pins | 25/25 pairs |
| Canonical M9 actual prior opt-in conversion | 75/75 artifacts exact historical hashes |
| M10 actual default conversion | 75/75 artifacts byte-identical M9 |
| M10 actual opt-in conversion | 67/75 artifacts exact M9; only the four intended IFC/report pairs differ |
| M10 opt-in diagnostics | 25/25 exact M9 |
| Audited non-Qto IFC product/type/placement/material/relation graphs | 25/25 equivalent |
| Prior recovered Qto evidence | 20,255 rows exactly preserved |
| Prior supplemental review evidence | 1,669 rows exactly preserved |
| Other old IFC Qto and unrelated takeoff/native/review/conflict evidence | All preserved |
| Strict approved additions | 25/25, no extras or missing expected |
| Existing explicit reference denominator and identity | Unchanged |
| New mismatch/unresolved/unmatched reference counts | 0 |
| Specialized legacy and compound floor physical geometry oracle | 25/25 fields verified |
| Strict report extension/hash-stamp contract and legacy geometry oracle unit tests | 15/15 + 8/8 PASS |

All 25 canonical M9 prior-on reference and non-Qto audits actually ran,
using actual provisional-candidate default artifacts with all three
per-fixture bytes checked against the exact canonical M9 default pins.
Their immutable producing binary SHA-256 was
`80207eeaedfac10646ad2a2d4473bf0ba05e5557d691c558ce86b296c0f7e016`.
Final V4 separately launched all 25 default and 25 opt-in conversions.
The final default artifacts match those exact same M9 pins; this is
byte-equivalent baseline evidence, **not** an additional M9 prior-off CLI
launch. No provisional opt-in artifact was reused in the final conversion
or final independent candidate oracle.

## Same-save conventional quantity results

The conventional numerator counts explicit comparable instance dimensional
reference Qto within 1%. Denominators include unmatched reference values but
exclude unresolved keys and separately documented defective reference
quantities. The geometry-only perimeter does not inflate the conventional
numerator.

| Scope | Pairs | Before | After | Conventional additions |
|---|---:|---:|---:|---:|
| Core | 11 | 43,355 / 45,396 | 43,359 / 45,396 | 4 |
| Additional 2025 | 4 | 320 / 402 | 320 / 402 | 0 |
| Legacy 2019 | 2 | 24 / 72 | 32 / 72 | 8 |
| Seven holdouts | 7 | 32,728 / 35,533 | 32,740 / 35,533 | 12 |
| Separate 2027 office | 1 | 161 / 248 | 161 / 248 | 0 |
| **All 25** | **25** | **76,588 / 81,651** | **76,612 / 81,651** | **24** |

Core remains the historical separate metric: **95.504% → 95.513%**.
Core matched missing values fall from 1,994 to 1,990, plus 47 unchanged
unmatched reference values. Across all 25 pairs, conventional within-1%
coverage is 93.799% → 93.829%; the 7 pre-existing outside-1% counts, 12
unresolved keys and 1,183 unmatched unique reference quantities remain
explicitly tracked, no new mismatches. Neither measure estimates the
percentage of all RVT construction elements with correct geometry.

The full [public aggregate](M10-RECOVERY-RESULTS.json) retains exact fixture
and artifact digests, approval/conventional/reference geometry tallies,
all per-fixture prior evidence preservation counts and separate scopes.
SHA-256 `159e8da23368fdae0ce296455a8e37dc1321dd8ec09079a50c207f4b86fc3ca0`
(285,100 bytes). See [M10-REPRODUCE.md](M10-REPRODUCE.md).

The separate public 2023 location-line review evidence is documented in
[M10-WALL-LOCATION-REVIEW.md](M10-WALL-LOCATION-REVIEW.md); it is deliberately
not promoted to joined-wall IFC Length, and the final native view/sheet
regression is in [M10-VIEW-REGRESSION.md](M10-VIEW-REGRESSION.md). No
private model output or derived project data belongs in this repository.
