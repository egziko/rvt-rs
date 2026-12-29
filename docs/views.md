# Views, sheets and placed viewports

`rvt::research::views::read` lists a project's views from the file's own
records, `rvt-views` prints the catalog as JSON, and
`probes/examples/probe_1117_views.rs` prints its counts, sheets, placed
viewports and 3D cameras. It is the reader behind #1117: before
it, a view's name, a sheet's number and a viewport's position on its sheet
could not be read through the API. BIMCollect M9 exposes these measured
fields through the default-feature `rvt::views` API and optional
schema-versioned JSON sidecar. The underlying research parser remains
evidence-scoped and may refuse unsupported records. The native catalog
is not an exact plotted Revit sheet or view-specific element membership.

## What is read

A view is a `DBView*` record on channel 102. The catalog carries its ElementId,
class, kind (`plan`, `three_d`, `section`, `drafting`, `sheet`, `legend`,
`schedule` or `other`), name, description, scale, view plane (`m_origin`,
`m_horzDir`, `m_vertDir`, `m_viewDir`), view range (plans), template and
whether it is a template. A 3D view also carries its `Viewer`'s camera: eye
(`m_boundedSpace.m_orig`), up and looking direction (`m_basis`), and the
stored target where that target lies on the looking axis. The camera is
accepted only when the basis is orthonormal and agrees with the view plane's
own axes, so a set of fields that does not describe one frame is not reported
as one.

Every view whose `Viewer` stores a bounded space, plans, sections and
elevations as well as 3D views, also carries that frame as stored
(`ViewFrame`): `m_orig` and the rows of `m_basis`, the view's right, up and
looking directions. The crop box is in its coordinates. The crop box keeps
each of its six sides' own `m_boundActive` flag (`CropBox::active`): a side
that is not active does not bound the view, and a section whose far clip is
off has `z_max` inactive.

A sheet is a `DBViewDrafting` record with an `m_sheetNumber`: its number, name,
date, drawn-by, checked-by, designed-by, approved-by and issue-date fields,
whether it is scheduled, the viewport ids its record lists, the revisions
set on it (`m_explicitlyPresentRevisionIds`), and its project and shared
parameters that hold text or an integer (a Yes/No is an integer): the
`m_paramSet` entries of its graph's `ParamValueSetAString` and
`ParamValueSetInt` whose parameter id is an element's (positive). Built-in
parameters and values with units are not read.

A viewport is a `Viewport` record. Every view carries one internally; a
viewport placed on a sheet also carries `m_ownerDBViewId` (the sheet's view)
and `m_dbViewId` (the view it shows). The catalog reports its detail number,
offset, scale, orientation, label origin and length, the view's crop box, the
title settings of its `ViewportAttributes` type (whether the title shows,
whether its extension line does, and the view title family `m_familyTagId`,
none where the type has none), and its box centre where one is measured:

```text
centre = m_offset + m_scale * ((crop.x_min + crop.x_max) / 2,
                               (crop.y_min + crop.y_max) / 2)
```

`m_offset` is where the view's origin lands on the sheet. One viewport of a
contributor's Revit 2024 model was compared with the Revit API's
`Viewport.GetBoxCenter()` and agreed to the five decimals it printed (#1117).
A viewport turned on its sheet (orientation other than 0), a view whose crop
region is off and a viewport whose crop box is not read have no centre here:
the turn and the uncropped extent are not measured.

## Usage

```rust
use rvt::RevitFile;
use rvt::views::ViewCatalog;

let mut file = RevitFile::open("project.rvt")?;
let catalog = ViewCatalog::read(&mut file)?;
for sheet in &catalog.sheets {
    println!("{} {}", sheet.number, sheet.name);
    for viewport in catalog.viewports_on(sheet.id) {
        println!("  view {} at {:?}", viewport.view_id, viewport.center);
    }
}
```

```bash
cargo install rvt
# Historical raw JSON shape is retained on stdout.
rvt-views project.rvt
# Versioned interchange, stdout or a new exclusive-create sidecar:
rvt-views large-project.rvt --large-model --versioned > views.json
rvt-views project.rvt --output views-v1.json
```

The versioned sidecar contains `schema_version: 1`, saved `source_release`,
actual `layout_release`, explicit `source_units`, `limitations`,
native-reader `diagnostics`, the native `views`, `sheets` and `viewports`
arrays, `sheet_layout` and `plan_generated_level_ids` (positive DBViewPlan
`m_genElemId` references, keyed by view id). The level references are not
resolved by guessed coordinates. Lengths remain in feet, axes dimensionless,
scale the reciprocal denominator (0.01 is 1:100), IDs exact JSON integers
(use a lossless integer parser in JavaScript for 64-bit values). Missing,
unread or disabled values remain null or omitted. Selected-reader graph
counts and refusal ids are coverage indicators, not a completeness guarantee.
The versioned report normalizes `sheets[].viewport_ids` from the native
viewport owner relationship (`Viewport.m_ownerDBViewId`), retaining the
sheet's own raw internal viewport lists separately as
`sheet_layout.native_sheet_viewport_ids` (#2503). It projects the finite
XY crop of a resolved plan or section onto the sheet for measured
orientations 0 (unturned), 1 (clockwise), and 2 (counterclockwise), positive
finite scale, a matching native view crop and all four XY bounds active.
Its `sheet_layout.crop_rectangles_by_viewport` stores projected bounds and
`layout_status_by_viewport` gives a refusal reason when not measured. The
center is only a crop projection, not a printed annotation bounding box.
The native annotation-crop active flag and measured offsets in sheet
feet are reported as `annotation_crop_by_view`; no annotation extent is
inferred. The historical raw stdout shape and values remain unchanged. The stable Rust entry point is
`rvt::views::ViewCatalogReport::read(&mut file)`; its `catalog` member
holds the records. The machine-readable interchange contract is
[`docs/schemas/view-catalog-v1.schema.json`](schemas/view-catalog-v1.schema.json).

`probes/examples/probe_1117_views.rs` prints the same catalog as counts and
one line per sheet, placed viewport and 3D camera:

```bash
cargo run --profile ci -p rvt-probes --example probe_1117_views -- project.rvt
```

## Evidence boundary

- The raw catalog box-centre rule was measured on **one** viewport of
  one Revit 2024 project, against the Revit API (#1117). M9 also applies
  the measured crop projection rotations and owner-derived sheet membership
  described in upstream #2502/#2503. The raw catalog does not change. The
  versioned report says crop projection, not printed viewport extent:
  annotation can widen the API box asymmetrically. Native annotation crop
  margins are preserved where measured, not used to fabricate printed bounds.
- The reader is measured on a local Revit 2024 project (`rmeadvancedsampleproject`):
  165 views (75 plans, 39 sections, 19 3D views, 14 schedules, 8 sheets,
  7 legends, 2 drafting views and 1 report), 8 sheets, 161 viewport records,
  22 of them placed on sheets. Seven placed viewports have an active crop and
  a centre; the others are uncropped, schedules or legends. Twelve 3D views
  have a camera; nine have a stored target on the looking axis. On all twelve
  the `Viewer` basis equals the view plane's `m_horzDir`, `m_vertDir` and
  reversed `m_viewDir`.
- Revit 2015, 2018 and 2020 projects were opened for views with the same
  reader; the 2020 and 2018 projects read their view records and no sheets.
  The reader follows the native record framing on 2015 to 2027; the element
  data around it is only measured on 2023 to 2025.
- #2289 compared the catalog field by field with an independent Python
  reader of the same records, the sheet printer `rvt-prt`, on Autodesk's
  Snowdon Towers (seven Revit 2025 models), the three BIM4LCA models,
  Autodesk's `rac_advanced` of 2017, 2019, 2021, 2026 and 2027, `rac_basic`
  of 2023 and 2024, `rst_basic` of 2021, and two models with no sheets
  (Einhoven 2023, Core Interior 2024): 20 files. Every view,
  sheet and placed viewport both read agrees: names, scales, view planes and
  ranges, templates, sheet fields, revisions and parameters, viewport
  placement and title settings, each placed view's frame, reflection, crop
  sides and depth. Where they differ, the views are not the same set: the
  catalog leaves out `DBViewProject` (the project's own view record), and
  `rvt-prt` also reads elements the file's element index no longer holds
  (eleven plans and one viewport of the BIM4LCA office's building-permit
  model, six plans and a section of its housing model, kept in older
  partitions); the catalog reads only current records. No sheet lists those
  viewports.
- The synthetic `corpus/tier1/` files are writer-generated and hold no native
  partition records, so `read` returns their stream error rather than an empty
  catalog. A test uses the office model under `RVT_NORDIC_LCA_DIR` instead.
- Not read: view graphics and visibility overrides (#1973), per-view filters,
  the view title's printed position, arbitrary viewport orientations, the
  uncropped view's extent, sheet size, and anything that needs Revit to
  print. The browser viewer, Python bindings and MCP server do not expose the
  catalog yet.
