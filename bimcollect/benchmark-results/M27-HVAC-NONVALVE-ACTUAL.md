# M27 isolated actual IFC writer qualification

**Passed the independent, feature-only, exact-five-root A/B geometry
review gate. Not a combined M23+M27 export or production default.**

The exact pinned public Nordic 2024 HVAC input and same-flags M24
ordinary baseline yield 91 box bodies before and 86 after selecting
the separate M27 cohort. Four duct insulation coverings and one
flow terminal are replaced by bounded native open tessellations. The
86 other boxes, including the 15 previously disconnected valve trim
holds and all earlier valve selections, remain ordinary baseline
boxes in this actual M27 output.

| Comparison | Result |
|---|---:|
| Exact native-owner identity resolution | 7,211/7,211 |
| Recovered roots | 5 |
| Ordered nonempty native leaves | 27 |
| Placed source triangles | 5,470 |
| Actual IFC kernel triangles matching exact oriented position triples | 5,470 |
| Reversed triples | 0 |
| Different position triples | 0 |
| Max placed corner residual | 0.00129811 mm |
| Max direct kernel sampled residual | 1.1536e-11 mm |
| Actual vendor diagnostic, four coverings | 0.10763–0.16330 mm |
| Actual vendor diagnostic, terminal | 0.85886 mm |
| All unrelated graph, material/style, port and quantity checks | Exact |

The comparison checks each native carrier's rigid transformed oriented
triangle multiset, whole actual IFC kernel shape, unchanged product
identity and placements, and unaffected representation graph. The
independent cross-export vendor diagnostic is strictly improved over
the old boxes and below 1 mm on the finite sample metric; it is **not**
an authoritative same-save export or a closed solid/volume certificate.
No standard quantity, classification, connectivity, inferred bridge,
or authored material claim is added. The terminal's source remains an
open visual review body; covering edge closure does not establish a
certified source solid.

The color report is byte-identical. The takeoff report differs **only**
in the four recovered covering rows' geometry-source and approximation
review fields; all standard IFC quantity sets, quantity field values,
other rows/fields, headers/counts, and alternatives are exact. The
terminal is not part of the takeoff profile. The diagnostics differ
only in the permitted exact five-root representation/provenance delta,
including ten target box decisions and five selected-frame entries
removed.

Actual IFC SHA-256 `0597646c7dbc68709dd477fc44690a3f7a07ff8bac07fbd58daea9db02f5c3ea`.
Feature executable SHA-256 `dc728169504d73283824ad910679605aac4ff8ea06a37850d94f459d5534134e`.
Sanitized actual gate report `actual/M27-ACTUAL-PUBLIC-RESULTS.json`
SHA-256 `40d5a3d349840a2b6d4a59da81181e94901649cde45635381f75e1b63684a471`.
Audit `audit_m27_actual.py` SHA-256
`335991ff92cfd035976d7768cc02ce907e706e2e95faba75d8f8cd4cca81c64e`.
Source evidence separately recorded in `M27-HVAC-NONVALVE-SOURCE.md`.

Share only sanitized reports and reproducible source code. Source
models, generated IFC, raw identities/geometry and binaries stay local.
This is an isolated experiment; historical/negative control runs are
separate qualification evidence, not implied by the geometry A/B gate.
