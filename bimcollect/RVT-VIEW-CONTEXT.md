# Native saved view context (research-only, opt-in)

This sidecar links native saved view-setting fields to the exact same-source
plan manifest. It does **not** evaluate Revit effective visibility, category
or filter membership, detail-level display, design options, phases, or view
template inheritance, and makes no modification to the SVG previews.

The Rust research probe reads current bounded channel-102 owner graphs. For
selected root view/viewer/filter classes it retains raw field names and
values, reachable local setting objects with class names, object indices,
and incoming pointer edges. Complete owner records are bound to their
record source digest, current element ID and channel. Any oversized field
value is explicitly withheld. Absence or refusal cannot be treated as
absence of overrides or a visible/hidden decision.

The separate Python utility uses the plan manifest's SHA-256 and byte count
to verify the exact same RVT source before and after extraction. It joins
current `DBViewPlan` owner records by exact native ElementId, native name,
scale, associated level, saved template reference and stored template
flag. A positively named native viewer and template owner may be attached
as raw records; unresolved references stay explicit. It does not propagate
template settings or turn a selection rule into element membership.

The sidecar exposes these independently traceable saved observations:

- `saved_hidden_elements`: exact direct owner pointer to
  `HiddenElementsViewSettings`, unique positive local IDs and separately
  retained foreign entries. They are **stored** IDs, not all hidden elements
  or evaluated membership.
- `saved_category_graphic_maps`: direct owner `GraphicOverrides` structure,
  exact stored native key IDs, raw style/line/fill/transparency/detail data
  and separate sets (such as raw halftone IDs). Unread/invalid maps are
  identified; no RGB, line-style or effective category visibility is inferred.
- `saved_element_override_slots`: `AdHocOverrides` element map and exact
  owner-resolved `AdHocGraphicSettings` slot pointers, cross-checked by the
  saved per-slot reference counters and downstream `OverrideGraphicSettings`
  pointers. This reports stored bindings only.
- `saved_filter_bindings`: exact local `FilterOverrides` / `FilterGraphicSettings`
  pointer chain, serialized enabled/visibility booleans and native filter ID.
  Where the named current `ParameterFilterElement` or `SelectionFilterElement`
  owner exists, its raw rule graph is attached without evaluation.
- `saved_view_parameters`: strict direct-owner parameter-set references,
  exactly one correctly typed selected built-in value for detail
  (-1011002), discipline (-1005163), phase (-1012102) and phase filter
  (-1012103). Numeric detail/discipline labels use the documented Revit API
  enums; a saved parameter is not necessarily the effective templated
  setting. Phase references remain native IDs. Source: Autodesk's
  [BuiltInParameter enum](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/fb011c91-be7e-f737-28c7-3f1e1917a0e0.htm),
  [ViewDetailLevel](https://help.autodesk.com/view/RVT/2026/ENU/?guid=1f75aa53-ca98-df48-3286-a06b56096054)
  and [ViewDiscipline](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/94363df8-8e46-3d70-8273-dfa0abaf2c46.htm).
- `measured_2020_crop_activity`: only for actual saved/layout release 2020,
  stored Viewer flags 5/7 and agreeing raw XY bound activity; mask 2 is
  independently corroborated by 11 active and three inactive #1117 API
  viewpoints. Bit 0 stays constant in these witnesses; there is no
  crop-boundary-visible negative control from which to calibrate its meaning.
- `preview_saved_hidden_overlap`: where a selected exported SVG exists and
  its source-manifest SHA and native geometry contract verify, report the
  intersection between drawn SVG group IDs and direct stored local hidden
  IDs as a diagnostic. No group is removed, and even a zero intersection
  cannot establish native view visibility. Listing-only manifests have no
  preview overlap to assess.

## Run

Build this opt-in research probe independently of production converters:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m12_view_context
# use the existing production rvt-views/rvt-sheet and plan tool
python3 bimcollect/rvt_plans.py model.rvt --bin-dir target/ci --list > plan-manifest.json

python3 bimcollect/rvt_view_context.py model.rvt \
  --manifest plan-manifest.json \
  --probe target/ci/examples/probe_m12_view_context \
  -o native-view-context.json
```

An already exported plan directory's `manifest.json` is also accepted.
To reuse a successful same-source research census, optionally run the
probe directly and pass its output via `--census`:

```sh
target/ci/examples/probe_m12_view_context model.rvt > raw-view-context.jsonl
python3 bimcollect/rvt_view_context.py model.rvt \
  --manifest plan-dir/manifest.json --census raw-view-context.jsonl \
  -o native-view-context.json
```

The probe also supports exact positive owner IDs after the RVT path for
targeted forensic inspections. A targeted census may leave named viewer
or template records unavailable; the sidecar does not fill them by guess.
The default census scans narrowly selected view, viewer and possible
filter/override owner classes, rather than every project element.

The sidecar is a new JSON file, published exclusively with no overwrite.
Its `effective_visibility` is always `not_evaluated`, and
`applied_to_preview` is always false. Refused selected views remain in the
result with a reason. Exit status 0 means all selected plan owner records
were linked, 1 means a partial/refusal result with a saved sidecar, and 2
denotes fatal input/probe/validation/output error; a successful link is not
an assertion of full native visibility coverage.

## Test

```sh
python3 -m unittest discover -s bimcollect -p test_rvt_view_context.py
python3 bimcollect/audit_m12_view_context_api.py "$FIXTURES/views-2020" \
  "$LOCAL_2020_CENSUS"
```

The independent API audit requires the original #1117 synthetic Revit 2020
source and API truth file with their pinned SHA-256 hashes. That fixture
provides native view names/types, scales, crop activity and annotation-crop
activity. It does not capture native hidden-element/category/filter
membership, detail level, discipline or effective template settings, so
only the measured fields are compared. See the actual public
[context results](benchmark-results/M12-VIEW-CONTEXT-RESULTS.md) for the
three reference corpora and saved-setting counts.

The next native fidelity milestone requires a shareable controlled Revit
API fixture with deliberately varied `GetCategoryHidden`, explicit
`IsHidden`/hidden element IDs, `GetFilters`, filter visibility/enabled
state, detail/disciplines, native template relationship and the exact
view's collected element IDs. Use separate positive and negative cases
and independently captured API source truth. Revit IFC output is not
an oracle for view-specific graphics overrides (upstream #1973).
