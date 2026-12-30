# M12 combined release results

Final Linux x86-64 default-feature `ci` binary built with Rust 1.101.0:
`6685d4609736343d96527e5f54c8fe968c88cfa58a712c4d05eb82f16627df2f`.

| Validation | Actual result |
|---|---:|
| Previously pinned same-save RVT/IFC pairs | 25/25 pass |
| Default IFC, diagnostics and takeoff artifacts exact | 75/75 |
| Opt-in artifacts exact except the two approved wall IFC/takeoff pairs | 71/75 |
| Prior quantities and non-Qto geometry preserved | yes |
| New standard 2019 wall footprint/volume fields | 8 |
| New standard 2026 window width/height/area fields (additional local holdout) | 42 |
| Explicit visual-review recovered / refused IDs (additional holdout) | 11 / 2 |
| Original authored triangles matched in the actual review IFC | 618,256 |
| Python suite | 299 tests pass |

The held-out window run adds fourteen exact single-window quantity sets and
relationships; only the diagnostic model-entity count increases by fourteen.
The actual default candidate on that additional model and both 2026 house/office
holdout opt-in controls preserves IFC, diagnostics, takeoff and color bytes.
The explicit visual-review run preserves existing quantity values,
quantity associations, identity/placement and non-target representations;
its authored surfaces are not closed solids and do not justify volumes.

All final optional research probe examples compiled. The actual final 2026
window variant probe reproduces the independently checked source census
semantically exactly; final Revit2020 view-context output is byte-identical,
and all eleven stored TextNote contents and original anchors match again.
Source contract tests passed independently for the native prism geometry,
strict source owner/variant witness, TextNote pointer/grammar checks and pure
faceted admission. These are not a substitute for the actual conversion gates.

- [2019 actual public regression](M12-LEGACY-MITRE-PUBLIC-RESULTS.json)
- [2026 actual aggregate Qto results](M12-WINDOW-VARIANTS-PUBLIC-RESULTS.json)
- [Actual faceted review result and explicit limits](M12-FACETED-REVIEW-RESULTS.md)
- [Rejected B-spline carrier-adjacency research](M12-NURBS-CARRIER-RESEARCH.md)
- [Sheet layout API proof](M12-SHEET-LAYOUT-PUBLIC-RESULTS.json)
- [TextNote proof](M12-TEXT-NOTES-PUBLIC-RESULTS.json)
- [View context metadata proof](M12-VIEW-CONTEXT-RESULTS.md)
- [Revision comparison workflow and tests](../RVT-REVISION.md)

No original model files or user project derivatives belong in this release.
The additional local evaluation pair is reported as aggregate evidence only;
it is not permission to redistribute its model or derived artifacts.
