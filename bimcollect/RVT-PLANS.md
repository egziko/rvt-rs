# RVT plan extractor (standalone SVG and JSON)

The BIMCollect plan utility uses two existing native RVT-RS commands:
`rvt-views --versioned` for the catalog and `rvt-sheet --view-id` for a
crop-bounded 2D horizontal section of the decoded model. No Revit, IFC
intermediate, graphics app or third-party Python module is needed.
Use Python 3.11+ and binaries built from this fork:

```sh
cargo build --locked --profile ci --bin rvt-views --bin rvt-sheet
python3 bimcollect/rvt_plans.py model.rvt --bin-dir target/ci --list
python3 bimcollect/rvt_plans.py model.rvt --bin-dir target/ci --view-id 2563 -o plan-2563
python3 bimcollect/rvt_plans.py model.rvt --bin-dir target/ci --view-id 2563 --view-id 2652 -o selected-plans
python3 bimcollect/rvt_plans.py model.rvt --bin-dir target/ci --all -o model-plans
```

If the compiled commands are on PATH, omit `--bin-dir`. Running without an
operation defaults to listing. Element IDs are exact, positive u64 integers, not
view names, viewport IDs or sheet IDs. An explicit unknown ID or duplicate
request is an error. A known non-plan view or template is unsupported, so no
SVG is created for it.

## Output

Listing prints a versioned JSON manifest. Export writes a **new output
directory**, with a `manifest.json` and one `view-<native ID>.svg` per accepted
preview. The manifest includes the source RVT filename, SHA256 and byte count,
native save and layout releases, catalog diagnostics, explicit limits, saved
view name/class/type, associated Level ID, reciprocal scale, native view range,
crop and frame, sheet viewport owner relationships and any resolved crop
projection, and a per-view result. Numeric IDs are preserved exactly in JSON;
consumers using JavaScript must parse them losslessly.

Possible statuses:

- `not_attempted`: metadata passed the initial screen; exact renderer has not run.
- `unsupported`: missing/inactive crop, reflected frame, template or unavailable
  essential metadata (or requested view is not a floor plan).
- `refused`: exact native renderer failed or the output did not satisfy the SVG
  identity/crop/geometry contract. Native reason is retained. No fallback output.
- `exported_preview`: actual native geometric cut rendered and validated. Includes
  the SHA256, bytes, cut elevation/offset, native Level elevation, drawn element
  and segment counts, omitted unsupported count and unread stream count.

Exit status 0 means a successful list or all explicitly requested previews
were exported. Exit status 1 means the export completed with an unsupported or
refused request; inspect the manifest and use the successful SVGs if any. Status 2
means a fatal error (e.g. input/collision/invalid ID). Existing directories,
files and symlinks are never overwritten. Native names are metadata only, never
filenames. Source stability is checked during the run. The utility uses private
temporary output paths and same-filesystem exclusive hard links to publish files;
a filesystem that does not support hard links reports an error rather than
overwriting an existing path.

Use `--width` and `--height` for presentation pixels, `--no-labels` to omit
element-name tooltips, and `--no-background` for transparent SVG. The optional
`--timeout SECONDS` applies to each native command, not the whole batch.
`--large-model` is listing-only because the existing `rvt-sheet` CLI does not
provide that flag. Each selected preview currently invokes the native renderer
separately, so large batches can cost substantial decode time.

## Accuracy boundary

This tool does **not** render an exact authored Revit plan, PDF, or drawing
sheet. It uses the saved plan's proven cut height and active rectangular
XY crop with the native plan frame. The existing strict renderer explicitly
refuses unsafe ranges, crops, unknown offset/level relationships, reflected
frames, and unsupported empty views. It does not invent generic plans or
bounding rectangle geometry. The manifest's sheet viewport placement and
scale are metadata only; SVG pixels are not print/paper dimensions.

Only unique supported native saved mesh/direct polygonal bodies passing the
current geometric cut algorithm are drawn. Unsupported bodies, body-piece
assemblies, mapped bodies, hosts requiring separate void subtraction, and
ambiguous coplanar geometry may be omitted. It does not reproduce view
visibility/graphics settings, design options, view-specific phase, annotation,
text, tags, dimension strings, title blocks, projected linework above or below
the cut, or exact hidden-line removal. A successful preview is not a proof of
complete geometry or estimating quantities. See
[SELECTED-PLAN-PREVIEW.md](SELECTED-PLAN-PREVIEW.md) and
[M9-VIEW-EVIDENCE.md](M9-VIEW-EVIDENCE.md) for the independent geometric proof
and prior bounds.

## Regression

```sh
cd bimcollect
python3 -m unittest -v test_rvt_plans.py
```

Eleven synthetic tests exercise native metadata and owner relationships, u64 ID
validation, duplicate and mismatched identities, unsupported selections,
safe numeric filenames, crop clipping, SVG active/external references,
non-overwrite semantics, input mutation and renderer refusals.

Actual test using exact M10 native binaries, pinned upstream #1117 Revit 2020
synthetic fixture (RVT SHA256
`9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a`):
15 catalogued native plan views, 8 SVG previews exported and 7 unsupported
(crop-off/unavailable or reflected), no fallback artifacts. Three actual
previously audited preview SHA256s match the M10 view regression exactly:
2563, 2652 and 2672. The five additional preview files pass wrapper identity,
crop and segment checks but have not been independently compared to Revit
printed drawings. View 2563 has 16 drawn elements, 64 segments, 1 omitted
unsupported element, no unread streams, and SHA256
`80c9ba2d782c902f77aac72b79e01be9ec5d96cf24fcb84270aa61d981111bd4`.
Its viewBox is `-30 -50 130 75` (native feet, reversed Y). Crop-off 2622 and
section 2594 were explicitly refused without SVGs.
