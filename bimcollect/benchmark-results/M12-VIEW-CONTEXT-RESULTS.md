# M12 native view context: actual public corpus and independent API audit

This is an opt-in research sidecar and a newly located set of serialized
view-setting objects, not a completed Revit visibility engine. Production
IFC and selected-plan SVG conversion behavior are unchanged. No setting is
applied to a preview, or promoted to an effective native view state.

## Source and build

The native probe was built with Rust 1.101.0 against the M11 exact
`0ba4078087ef6cdbcbbca612640c76f24eee45d5` cached research-feature library.
Probe source SHA-256
`1151ad6238e562f9f2dc3ec1592350c6c5bb3b5977aa7909ddbb76e0b6a0ff73`;
actual standalone probe binary SHA-256
`9a51d22629f816f575d067a06913b533ae77e0bab04db12c5c349591d8ed0e33`.
The existing M11 default `rvt-views`, `rvt-sheet` and `rvt_plans.py`
produce the plan manifests and SVG without a change from this research.

Three public inputs:

| Input | Saved/layout release | SHA-256 |
| --- | ---: | --- |
| #1117 original Revit API synthetic model (upstream pinned revision 1778255ea91bceffb3405e862195b1f26b11435e) | 2020/2020 | `9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a` |
| magnetar MIT 2024 Core Interior (pinned in witness-registry.json) | 2024/2024 | `c805df445d613b408e37337765572021265e3f5dfdc7d1fa53b22ba1600b8014` |
| Nordic BIM4LCA Office Concrete As-Built (pinned in bim4lca-measure.tsv) | 2024/2024 | `747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906` |

Use the existing public fixture download instructions; keep generated
owner-census records, manifests, context JSONs, and SVG local.

## Actual native setting record census

| Outcome | #1117 | Core Interior | Nordic office |
| --- | ---: | ---: | ---: |
| Complete current selected owner graphs | 40/40 | 49/49 | 342/342 |
| View-owner `GraphicOverrides` / `HiddenElementsViewSettings` local objects | 19 each | 23 each | 167 each |
| `OverrideGraphicSettings` local objects | 0 | 10 | 53 |
| `GSurfacesTransparencyOverrider` local objects | 0 | 0 | 13 |
| `FilterGraphicSettings` local objects | 0 | 0 | 2 |
| Root `ParameterFilterElement` records | 0 | 0 | 2 |
| Plans in same-source manifest with exact native-context joins | 15/15 | 17/17 | 74/74 |

No unread partitions or refused selected owner graphs on these three
censuses. The actual raw JSONL output hashes for this probe version are:

- synthetic 2020: `357d598643b588ec81ab39377588e66947b31d9d667f4e98f054f283f5fcc1ff`
- Core Interior: `3478b450e202de50cc21ed7a6dbb32cb8d5a1d8610b332928bcc5849bc806dfd`
- Nordic office: `9b19ddf8e912caee982ebc86fe6ffdc5888014f1a39d6de41865450f442e2a14`

This locates the actual serialized setting instances previously unlocated
in upstream [#1973](https://github.com/DrunkOnJava/rvt-rs/issues/1973).
For example Core Interior has 10 actual local `OverrideGraphicSettings`
objects under current view owners `130555` and `132605`, and nonempty
direct hidden lists under `65104` and `132605`. These are stored native
record observations, not Revit API visibility readback.

The Nordic office's 74 plans were the positive Plan corpus:

| Strict saved observation | Actual result |
| --- | ---: |
| Plans with direct stored detail and discipline parameters | 74/74 each |
| Plans with unique positive saved phase reference | 64/74 |
| Plans with unique positive saved phase-filter reference | 73/74 |
| Plans with direct stored hidden-ID list (including empty) | 74/74 |
| Nonempty stored hidden lists | 23 plans, 673 local-ID occurrences |
| Nonempty direct graphic-key maps/sets | 51 plans, 893 keyed entries |
| Override owners with actual local OverrideGraphicSettings objects | 32 plans |
| Nonempty AdHoc saved element-to-slot bindings, with exact pointer and reference-counter agreement | 17 plans, 4,667 element-ID occurrences |
| Direct saved FilterGraphicSettings bindings | 2 plans |

The actual detail parameter values for these 74 are 33 coarse and 41
medium; raw discipline values map to the documented API enums 48
Architectural and 26 Coordination. That is a stored parameter label, not
resolved effective detail/discipline under a template. Ten phase values
were absent/ambiguous and one phase-filter ID was invalid; these remain
explicitly withheld. The other two corpora's 32 plans each held coarse
detail and Coordination as saved parameters, and 32/32 phase and
phase-filter references.

Both Nordic filter bindings are real view-local `FilterGraphicSettings`
objects, on views `1347186` and `3370512`; each holds native filter ID
`462912`, which resolves to the corresponding current
`ParameterFilterElement` in the same source. The serialized enabled flag
is true and visibility flag false in both, and the exact stored
`OverrideGraphicSettings` pointer resolves. The rule graph remains raw;
no filter results are inferred. The distinct current filter record
`116099` is also present; that does not imply it is enabled in any view.

## Independent API scope and crop flag correction

The #1117 independent API truth SHA-256
`5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f`
contains 14 actual placed view measurements (11 plans and three
sections). The native-context audit independently matched all 14 exact
view IDs, classes, names and reciprocal scales; all 14 named Viewer
owners; all 14 `m_bAnnotationCropActive` raw flags, including three on;
and all 14 crop-active values using native flags **mask 2** plus all four
raw XY active-bound booleans.

- All 11 API crop-active positives have `m_viewerFlags=7` and four true XY
  bounds.
- All three API crop-inactive negatives have `m_viewerFlags=5` and four
  false XY bounds.
- Mask 1 alone differs from three API crop-active outcomes. The API's
  `CropBoxVisible` is true in all 14; thus its negative control is absent,
  and the semantics of bit 0 are **not** established by this fixture.
- The existing preview behavior remains unchanged because it also checks
  active bounds. The opt-in mask-2 observation is restricted to measured
  2020 saved/layout release and observed raw flags/bounds; no other
  release interprets the mask.

Raw output of the independent API audit SHA-256
`35849821a11865a735f3e97eda73d549dfbc9eb9c4e25e0f0311b9cbc09e4f13`.
The independent truth lacks effective visibility, hidden element/category
membership, filter, detail and discipline readbacks; no such accuracy
claim can be made from its exact crop/identity agreement.

## Actual selected-preview overlap

The Nordic office plan `2937823` produced the ordinary M11 cut
preview (608 unique element groups, 7,783 segments, no unread streams;
1,278 unsupported elements omitted). SVG SHA-256
`a690d1e2c2acb3f972ce91adcfc0d6501735f95708fa28ed67f490502367815b`.
The separately generated sidecar verified that exact validated SVG and
the manifest's source SHA. Its direct saved local hidden-ID list holds
12 IDs; **zero** are drawn in that preview. This measures overlap only:
the native direct ID list may contain non-model or out-of-cut elements,
and a zero overlap is not proof that the export evaluated visibility.
No SVG was changed by the context utility.

## Regression and next gate

The context script passed 18 synthetic tests for exact identity and
source pins, positive/negative crop-flag scope, direct owner graph
pointers, duplicate/ambiguous raw IDs and parameter maps, storage and
slot mismatches, filter-pointer refusal, unchanged preview semantics,
and exclusive output. Actual same-source sidecars on all three inputs
were generated using the final code (including the direct-probe
entry point on the synthetic source and source-bound census route on
the others).

The next proof must independently capture actual Revit API hidden
element/category IDs, view filter enable/visibility, filter rules and
collected view membership with nontrivial positive/negative fixture
controls before an automatic SVG visibility change is enabled.
