# RVT native sheet layout preview

This standalone Python 3.11+ tool exports native sheet metadata and diagnostic
SVG previews in **paper feet**, using the existing measured native catalog
and supported plan-cut renderer. No Revit, IFC intermediate, external service or
third-party Python module is needed. It is not Revit's plotted/printed sheet.

```sh
cargo build --locked --profile ci --bin rvt-views --bin rvt-sheet --bin rvt-elements
python3 bimcollect/rvt_sheets.py model.rvt --bin-dir target/ci --list
python3 bimcollect/rvt_sheets.py model.rvt --bin-dir target/ci --sheet-id 2705 -o sheet-2705
python3 bimcollect/rvt_sheets.py model.rvt --bin-dir target/ci --sheet-id 2705 --sheet-id 2800 -o sheets
python3 bimcollect/rvt_sheets.py model.rvt --bin-dir target/ci --all --no-plan-geometry --owner-inventory -o sheet-layouts
```

If the commands are on PATH, omit `--bin-dir`. Listing is the default, with
no directory output. Export creates a **new** directory and writes
`manifest.json` and one `sheet-<native ID>.svg` for each sheet with a
corroborated crop or a stored offset. No existing path is overwritten.
Unsupported and empty sheets retain metadata. Numeric IDs are exact positive
u64 values, not sheet names or numbers. JavaScript consumers must parse IDs
losslessly. A given native plan cut is rendered once and shared across its
placements; the native renderer still has its own performance limits.

Use `--no-plan-geometry` for the fast path: only native crop rectangles and
origin markers are drawn, without invoking the geometry reader.
`--large-model` is supported for listing and this metadata-only export, not
for full plan geometry (the native renderer does not accept that flag).
`--owner-inventory` optionally streams the existing `rvt-elements --all`
output and links exact native `owner_view_id` records to selected sheets and
their placed views, retaining ID, UniqueId and class spelling. It does not
read printable text, dimension values, tag leaders, view visibility or title
block categories. Owner memberships include internal records, not only
annotations. Native read warnings and empty counts are explicit, not proof
of complete annotation inventory.

## Output contract

- Sheet number/name, native date, author/designer/checker/approver, issue date,
  revision IDs, schedule state and known text/integer custom parameter values
  are saved metadata (not drawn fields or title-block geometry).
- Actual placed viewport IDs come only from the native viewport owner
  relationship. The internal raw sheet viewport list is separately preserved.
  Unresolved sheet-owner and view-target relationships remain explicit.
- Every viewport includes native sheet/view IDs, stored detail number,
  reciprocal scale, orientation, paper-foot offset, native label origin/
  length, title visibility/family/extension-line settings, and native
  annotation crop active/margins. Unknown values remain null.
- The independent M9 native catalog validator must accept the catalog before
  composing any SVG. For corroborated active XY crop bounds only, projection
  uses the independently measured native paper transform (Y up):

      (u, v) = T.xy + rotate(S * [x, y])
      S = native reciprocal scale (0.01 means 1:100)
      0 = identity, 1 = clockwise (x,y)->(y,-x),
      2 = counterclockwise (x,y)->(-y,x)
      SVG coordinates = (u, -v).

  Nonzero unknown rotations, crop-off, inactive sides, unknown targets or
  missing transform evidence receive no guessed crop box. A known native
  offset may appear as a crosshair origin marker; this is not the printed
  box center. All printed viewport bounds and physical sheet/paper dimensions
  stay null.
- For eligible native floor plans, reuse the rigorously validated selected
  plan-cut SVG from [RVT-PLANS.md](RVT-PLANS.md). Every line endpoint is
  transformed into paper feet and checked again against the verified crop.
  The original native element ID, geometry source, IFC type/GUID (if present)
  and tooltip identity are retained **within each viewport**, along with
  exact source SVG hash and segment/omission diagnostics. Unsupported plans,
  sections, elevations, reflected views, and refused native cuts never get
  fabricated linework.
- The dashed rectangles are native crop bounds, **not printed viewport
  boxes**. The SVG canvas encloses diagnostic bounds/markers; it is not a
  paper rectangle or a print-size declaration. Labels exposed in SVG
  tooltips are diagnostic metadata, not author-drawn labels. No annotations,
  dimension text, exact title block, projection above/below the cut, hidden
  lines, complete view visibility/filter membership or printed fidelity
  are claimed. Native annotation-crop margins are not printed extents.

Exit 0 means the diagnostic export/list completed, including explicit
unsupported or metadata-only cases. Exit 1 means an attempted native plan
cut refused; the manifest and successful sheet previews remain usable. Exit 2
means a fatal input/collision/validation error. Source stability is checked;
publication uses a new output directory and exclusive same-filesystem links.

## Evidence

The pinned synthetic Revit 2020 [#1117](https://github.com/DrunkOnJava/rvt-rs/issues/1117)
fixture has independently measured live API crop boxes, viewport centers,
paper scale, rotations, annotation crop offsets and placement ownership
([M9 evidence](M9-VIEW-EVIDENCE.md), upstream commit
`1778255ea91bceffb3405e862195b1f26b11435e`). Its generator creates sheet
`2705` with no title block, 14 placed viewports, eight sheet TextNotes and
one TextNote in each of three annotated views. The native owner inventory
corroborates all eleven annotation records and their owner relationships;
it does not fabricate their strings from the generator.

Actual native M11 baseline regression: 14/14 viewport identities, scale
and offsets, 11 projected crop rectangles, 3 uncropped native origin
markers, 8 rendered plan viewports (both rotations included), 6 explicit
unsupported cuts. A second independent CLI run rendered the eight individual
native plan SVGs. The [paper placement audit](audit_m12_sheet_layout.py)
solves native paper offsets independently from API `GetBoxCenter` and
`Outline` midpoint, projects API crop corners, and checks every placed
native line endpoint plus ID/GUID/type/source against those separate SVGs.
All 445 cut segments agree; maximum paper-coordinate residual
1.7763568394002505e-15 ft. All three annotation-crop margin sets agree.
The SVG records the absent paper boundary and no annotation rendering.
No independent plotted-linework comparison is available, and the test
does not assert physical drawing accuracy or model quantity accuracy.

Real Revit 2024 Nordic LCA Office Concrete As-Built model check (published
fixture pin SHA-256
`747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906`):
51 sheets/195 catalogued views, 21 owner-derived placed viewports, 8 measured
crop rectangles, 13 explicit unmeasured/uncropped boxes. Metadata-only
export produced 18 diagnostic SVG sheet previews and kept 33 sheets as
metadata-only without invented extents. Independent native relationship
audit found 0 inconsistencies. Native owner inventory (selected sources
only) returned 11,640 exact saved owner records including 130 `TextNote`,
56 `LinearDimString`, 558 `RoomTag`, 34 `SpotElevation` and 3
`IndependentTag` records, plus internal SketchPlane/CurveElem/etc.
and 51 sheet-owned `FamilyInstance` records; these are not identified as
title blocks without native category proof. No published model files or
project-derived SVGs are added to this source repository.

The current upstream #1117 remains open; its measured associations are
implemented, not an exact printed-sheet oracle. Native view visibility,
template/category/filter semantics, title block and text/dimension content
require independent evidence and remain separate from this utility.

## Reproduction

Restore the pinned public fixture according to [M9-VIEW-EVIDENCE.md](M9-VIEW-EVIDENCE.md)
and also fetch `generator/App.cs` into the fixture directory as `App.cs`
(the audit verifies its exact SHA-256). With native binaries from this fork:

```sh
python -m unittest discover -s bimcollect -p test_rvt_sheets.py -v
python bimcollect/rvt_sheets.py "$FIXTURE/model.rvt" --bin-dir "$BIN" \
  --sheet-id 2705 --owner-inventory -o "$OUT/sheet"
python bimcollect/rvt_plans.py "$FIXTURE/model.rvt" --bin-dir "$BIN" \
  --view-id 2563 --view-id 2573 --view-id 2583 --view-id 2652 --view-id 2662 \
  --view-id 2672 --view-id 2682 --view-id 2692 \
  --width 1600 --height 1100 --no-background -o "$OUT/native-plans"
python bimcollect/audit_m12_sheet_layout.py "$FIXTURE" "$OUT/sheet" "$OUT/native-plans"
```

Eleven standard-library synthetic tests cover independent rotation,
negative SVG Y, crop and paper identity, native metadata/owner membership,
uncropped or missing extent refusal, strict active SVG validation, exact
64-bit element IDs, streamed native inventory/duplicate refusal, exclusive
publication and source mutation refusal.
