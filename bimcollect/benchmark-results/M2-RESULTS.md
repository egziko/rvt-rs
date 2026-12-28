# Second milestone: public-model regression results

Build passed with Rust 1.101.0 and the locked CI profile. Baseline was the
official v0.31.0 executable, archive SHA-256
`2fea350377275e0fab9798581f3d238e920e3b1e919004fc4f66f5fd18fa1e8d`.
Both fixture archives and BIM4LCA model pairs were hash-verified against
the upstream manifests. All runs used `--mode geometry --revit-property-sets`.

| Fixture | Unchanged non-opening IFC element GUID/class and dimensional Qto keys/values | NetVolume candidates matching native reference |
|---|---:|---:|
| Revit 2025 walls | 5 | — |
| Revit 2025 rooms, doors, windows | 19 | — |
| Revit 2025 WallJoins (new) | 9 | — |
| Revit 2024 concrete office | 12,667 | 22/22 |
| Revit 2024 concrete housing (new) | 1,438 | 7/7 |
| **Total** | **14,138** | **29/29** |

Office: 21 closed joined landings and one analytic tread landing reproduce
the reference NetVolume within 1%. One further missing saved-mesh slab
volume remains withheld. Housing: five closed saved meshes and two
analytic tread landings match. All 29 are review alternatives, not
automatically inserted into the IFC. Existing standard quantities are
unchanged; the regression does not prove full geometric equality.

Office missing door dimensions: at least one candidate matches the
reference for 68 of 72 comparable heights, 6 of 72 widths and 2 of 72
rectangular areas. Housing: 2/7 matches for each of height, width and area;
0/6 for each missing window field. No unconditional rule passes.
Office missing wall Length remains 464/514 at least one matching
candidate; housing 283/342, new wall-joins model 3/5. See
M2-INVESTIGATION.md for rejected selection rules.

The sidecar with schema version 2 flags disagreement (214 fields in
office, 147 in housing) and keeps 10,000 and 357 non-quantity diagnostic
observations separate respectively. The housing includes three sidecar
rows with unknown recovered GUID; they were excluded from reference
comparisons. The opt-out smoke test passed, and a takeoff path equal to
the source RVT was rejected without altering its SHA-256.

M2-RESULTS.json contains all per-class and per-alternative counts.
Timing in the final large tests was measured while both models were
running concurrently; it is not an isolated performance benchmark.
No customer RVT/IFC pair was used; private validation awaits a matching
source RVT. No user model files or reports were uploaded to GitHub.
