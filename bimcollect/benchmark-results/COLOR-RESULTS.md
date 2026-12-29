# Native color report v1 — public-model validation

Built with Rust 1.101.0, locked CI profile, default features, Linux x86_64. Five pinned public RVT/IFC pairs, fixed STEP timestamp 946684800, geometry mode and Revit property sets. All ten conversions (off/on) matched the previous stable IFC, diagnostics and takeoff SHA256 hashes exactly. Cross-check with IfcOpenShell 0.9.0.post1. No private model data used.

| Model | Native materials with RGB/alpha | Elements with color / emitted | Saved mesh parts with color / parts | Report construction |
|---|---:|---:|---:|---:|
| 01_Walls.rvt | 33 / 33 | 5 / 5 | 0 / 0 | 0.038 ms |
| 12_Rooms_Door_Windows.rvt | 54 / 54 | 19 / 21 | 0 / 0 | 0.147 ms |
| 18_WallJoins.rvt | 33 / 33 | 9 / 9 | 0 / 0 | 0.043 ms |
| ARK_NordicLCA_Housing_Concrete_As-Built.rvt | 167 / 167 | 1,233 / 1,583 | 1,198 / 9,089 | 6.612 ms |
| ARK_NordicLCA_Office_Concrete_As-Built.rvt | 814 / 814 | 12,049 / 12,975 | 9,318 / 33,335 | 42.325 ms |
| **Total** | **1,101 / 1,101** | **13,315 / 14,593 (91.24%)** | **10,516 / 42,424 (24.79%)** | — |

Report construction is the timed collection stage, not total serialization or wall-clock overhead. The office report is 38.4 MB of pretty JSON; build stage 42.3 ms. Housing report is 8.9 MB; build stage 6.6 ms. Wall times for enabled/disabled conversions overlapped prior run variability; no acceleration claim.

## Evidence quality and coverage

- Every native material record recovered in these fixtures carried RGB and transparency; this does not establish full material-catalog recovery for an arbitrary file. 1,101/1,103 decoded model material entries match a unique native record by exact name/RGB/alpha; two entries are insufficient evidence, not fabricated native colors.
- 14,593/14,593 report rows match the candidate IFC GUID/class/Tag exactly. Every 13,818 candidate IFC element with material associations has the same material-name set in the report. 775 candidate elements have no material association; a color-bearing row can also have independent layer or saved mesh evidence.
- The matched Revit IFC references expose 157 named material entities, 155 unique exact material name pairs. Their files contain no explicit material definition style relationships for these pairs. **51/51** single-material geometry-linked style candidates agree on RGB and transparency; **155/155** unique name-only style candidates agree (including the 51; not additive). The 104 without a bounded body link remain weaker review evidence, not authoritative per-face proof. RGB tolerance is half an 8-bit step, transparency tolerance 0.0005. Zero comparable mismatches. 946 native catalog names are not instantiated as materials in these reference IFC exports and cannot be assessed this way.
- Against Revit IFC element metadata, 14,586/14,593 match GUID/class/Tag, four class mismatches and three missing reference GUIDs. Of 13,896 matched reference elements with material associations, 13,873 have equal material-name sets, 22 differ and one report association is missing. These are current converter/reference differences and must not be hidden by the report; no prior IFC bytes changed.
- 459 elements have saved mesh runs. 31,908 of 42,424 runs lack direct recovered RGB and remain null. The report does **not** claim complete per-face appearance or recover view override/filter colors.

## Regression and safety checks

- Eleven Python contract tests pass (including positive IFC relationship and negative malformed/provenance/coverage/triangle span cases).
- Rooms/doors/windows repeat report matched its first color JSON byte-for-byte, alongside IFC, diagnostics and takeoff.
- Ten CLI collision/option guards passed before writes (input/output/diagnostics/takeoff/observation/partial/alias/anonymize/placeholder/proxies); additional unrelated pre-existing hard-linked scratch file refused and unchanged.
- The v1 report is opt-in and does not rebuild geometry or invent a category palette; omitted/folded/opening elements are not part of the report. Partial exports may reduce coverage.

## Next improvements

Test native styles against a held-out client RVT/IFC pair when provided. Integrate upstream #2494 separately for per-face and layered styling with semantic/geometry regression, then recover direct native material IDs at the point of association instead of relying on exact matching. Support view-specific override/filter colors only with a controlled Revit view oracle. The prepared multicore/compaction performance workstreams remain independent.

Machine-readable counts and artifact hashes: [COLOR-RESULTS.json](COLOR-RESULTS.json).
