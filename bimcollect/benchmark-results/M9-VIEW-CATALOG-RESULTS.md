# M9 — Native view and sheet catalog and selected-plan previews

Base fork commit `57d16040be16dfd748464f6fdb999fda1987a428` (M8).
Rust 1.101.0 locked CI profile on Linux x86_64. The old M8 native catalog
was built with `unstable-research`; the M9 CLI, library and preview are
built with default features. Neither changes the normal conversion
workflow or opts the user into a quantity-recovery method.

## Stable versioned extraction

`rvt-views input.rvt` retains the historical raw native JSON interface.
`rvt-views input.rvt --versioned` or `--output views.json` produces a
version 1 catalog with native view IDs, raw plan-generated Level references,
native frame/crop/range, sheet fields, viewport placement references,
annotation crop state, explicit units and coverage diagnostics. All
existing file paths (including input aliases and symlinks) are refused
by the exclusive output mode. The stable library surface is
`rvt::views::ViewCatalogReport`; native data and evidence gaps stay explicit.

The 26 public catalog inputs comprise the existing 25 pinned RVT/IFC
pairs plus the independent public synthetic Revit 2020 API viewport
fixture. Actual versioned catalog census:

| Item | Count |
|---|---:|
| Native views | 1,231 |
| Sheets | 248 |
| Viewport records (placed or internal) | 1,161 |
| Actual sheet-owner-linked placed viewports | 206 |
| Native frames | 975 |
| Native crop boxes | 184 |
| Valid geometric crop projections | 76 |
| Rotated valid crop projections | 2 |
| Native plan-generated Level IDs | 333 |
| Native annotation margin states | 20 |

Historical raw sheet lists represent internal viewport records and
omit all 206 actual owner-linked placements in this corpus. The
versioned report derives sheet membership from the native owner's and
target's exact ID, preserves the original list separately, and refuses
dangling/ambiguous layout data. A crop-derived viewport rectangle is
not a Revit plotted/annotation-inclusive paper rectangle.

## Independent API reference

The exact public #2502 Revit 2020 same-save API source has 14 placed
viewports. Its originating data and pinned fixture SHA are recorded in
[M9-VIEW-EVIDENCE.md](../M9-VIEW-EVIDENCE.md). Each exact native
owner/view ID, kind, scale, title settings, rotation, plane/frame,
annotation crop state and crop was compared. All 11 active crop layouts
agree with independent geometry, including two turned viewports and
three annotation-margin sets; three uncropped cases refuse geometric
layout. Six crop centers coincide with actual API GetBoxCenter;
five differ because the actual API box includes other extents and
three have no crop. The center of the API Outline projected via
the independently measured frame matches all 14 API centers within
1.78e-15 ft; that API geometry is reference-only, not reconstructed
printed bounds.

The historical old catalog fails 10 expected API checks. The
versioned M9 oracle has 371 passing check instances, no failures.
An independent read-only rvt-prt record crosscheck on three pinned
models agrees on 26 shared views and 21 ranges (after its documented
unlimited sentinel clamp); the extra project root view per model
is omitted by the catalog intentionally. No PDF renderer or
third-party runtime is incorporated into RVT-RS.

## Selected-plan preview

`rvt-sheet input.rvt --view-id 2563 -o plan.svg` uses the selected
actual native plan's horizontal frame, active rectangular XY crop,
and raw absolute cut elevation with independent native Level corroboration.
It slices supported actual saved triangle bodies and direct measured
vertical profiles rather than drawing a record box or convex hull.
Native ElementIds and optional exact IFC GlobalIds identify each group.
Unsupported/ambiguous geometry, explicit cuts not composed by the
preview, mapped bodies and uncertain view types are withheld. No
view-specific visibility, above/below drafting conventions, tags,
annotations, title blocks, paper size or exact Revit printed-sheet
fidelity are implied.

The 2024 housing nonzero-Level view 695 is an additional independent
geometry witness: Level elevation 180.216535433 ft (54.93 m), absolute
native plane cut 184.153543307 ft (56.13 m), offset 3.937007874 ft.
Actual CLI drew 103 linked native/IFC elements and 1,813 cut segments
inside its native crop, and omitted 360 unsupported elements. Actual
IFC tessellation intersection independently sampled 12,691 SVG→IFC and
14,735 IFC→SVG clipped points, both maximum deviations under 3.42e-6 ft.
The actual native cut/range field is not added a second time to the Level.

Final default-feature CLI selected previews all pass:

| View | Linked native/IFC element groups | Clipped section segments |
|---|---:|---:|
| 2020 API fixture A1 (2563) | 16 | 64 |
| 2020 API fixture D1 (2652) | 16 | 62 |
| 2020 API fixture E1 (2672) | 11 | 39 |
| 2024 housing Level_02 (695) | 103 | 1,813 |
| **Total instances across previews** | **146** | **1,978** |

The older 2020 fixture's ordinary partition Level pass could not resolve
the associated Level. The new narrow fallback reads only the unique
complete native Level graph for the exact associated ID, validates
its two distinct own horizontal Plane pointers, and corroborates the
raw plan bottom elevation before accepting the absolute cut plane.
The exact public Level IDs 2470/2471 have independent native plane
elevations 0/12 ft. A1 actual output uses Level 2470, selected view
2563 and measured cut 4 ft. Its 16 native IDs/GUIDs (wall Tags
2476–2491) and 64 segments agree with the independent public
original fixture generator and the actual IFC cut, maximum
bidirectional sample deviation below 4.72e-10 ft. The interior wall
whose top touches the exact cut plane is deliberately omitted
rather than guessed. D1/E1 clipping also passes independent actual
IFC geometry. These measured previews have zero geometry mismatches;
all group identities and crop/range metadata are checked. Missing
view ID, uncropped plan, section and sheet refuse without output.
The previous generic SVG is byte-identical. No input overwrite.

## Conversion regression and parallel quantity research

Final default-feature binaries (SHA-256):

- rvt-views: `523da0ef7ad00297566bd1d4f966d4a1bc76d74918cdc63df1b7a90c981ea570`
- rvt-sheet: `8f61b6d16e453f0b8cf170bc2b4ee8675ebe7c59c4e651e62c4874c0fd2841c0`
- rvt-ifc: `8f1c8c84ad05709555a45fd96cb5043c01db391f0822cd77f571bce2711fb3db`

All 26 final view catalogs read successfully, match old raw native
JSON byte for byte, and pass independent schema and versioned sheet
relationship/layout validation. The strict versioned projection gate
withholds nine unsupported historical raw centers. All four actual
selected previews pass their native metadata and bidirectional
actual-IFC geometry oracle, checking 30,877 sample points over
1,978 segments. 161 Python tests, seven selected-geometry source
contracts, four versioned wrapper/layout and seven sheet-layout
source contracts pass.

All 25 public RVT/IFC pairs also pass the full conversion regression.
The 75 default IFC, diagnostics and takeoff artifacts and 75 opt-in
quantity-recovery artifacts match M8 byte-for-byte. Previous quantity
and review evidence and non-Qto semantic graphs are preserved. Core
completeness remains 43,355/45,396 (95.50%), 2,041 remaining, with no
new quantity fields shipped in M9.

Parallel native quantity research located the exact previously
unidentified auxiliary-surface blockers (22 retired untrimmed Plane
faces on 2019/20 walls including complex caps, and three unbounded
support Plane records on the 2024 layered slab). The isolated
research classifier admitted exactly 25 measured auxiliary records,
rejected 92 bounded records and passed 375 negative mutations.
No converter recovery call sites or public unbounded diagnostics
were changed in M9. The potential 20 legacy rectangular wall and
five compound cut-floor quantities still need a separate actual
CLI regression before any standard Qto is promoted.

See the [aggregate results](M9-VIEW-RESULTS.json) and
[reproduction guide](M9-REPRODUCE.md). The test VPS integration
contract is supplied, but the test server was not connected to the
current environment; no deployment or provider switch occurred.

[Selected plan preview contract](../SELECTED-PLAN-PREVIEW.md) |
[Native view API evidence](../M9-VIEW-EVIDENCE.md) |
[Test VPS integration guide](../TEST-VPS-INTEGRATION.md)
