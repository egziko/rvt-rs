# RVT revision comparison workbook

`rvt_revision.py` is a standalone read-only revision comparison utility. It
reads two RVT **saves of the same document lineage**, creates a new XLSX workbook
and flags observed added, removed, modified, unchanged and ambiguous records.
For estimators, it compares the uniquely emitted standard IFC quantity rows
for matched occurrences and computes after-minus-before SI deltas when the
identities and units are compatible. It does not require Revit, APS, an IFC
Python library or a running BIMCollect service.

## Build and run

From the repository root, with Python 3.11+:

```sh
cargo build --locked --profile ci --bin rvt-elements --bin rvt-ifc
python -m pip install XlsxWriter==3.3.5

python bimcollect/rvt_revision.py monday.rvt tuesday.rvt \
  --same-lineage --bin-dir target/ci -o revision.xlsx

# Use the same opt-in quantity recovery settings on both saves
python bimcollect/rvt_revision.py monday.rvt tuesday.rvt \
  --same-lineage --bin-dir target/ci --recover-quantities -o revision-qto.xlsx

# Native inventory / metadata and parameters only (no IFC conversion)
python bimcollect/rvt_revision.py monday.rvt tuesday.rvt \
  --same-lineage --bin-dir target/ci --no-takeoff -o revision-native.xlsx
```

Add `--phase "New Construction"` only when the named phase represents the same
scope in both saves. Numeric local phase IDs are refused for distinct RVT
bytes. Without a named phase, both exports use the native converter's default
phase-selection policy, which may select different phases in revisions; the
reader messages and phase option are recorded. Native saved inventory is
always across all phases. Use the same converter build and export options on
both inputs; a comparison over different source save releases can include
decoder/release effects, not just authored model edits. The utility has
`--large-model` for the native reader limits.

`--same-lineage` is an explicit operator assertion, **not authentication**.
Do not use it on two unrelated projects, linked model disciplines, independent
Save As branches where lineage is uncertain, or unrelated models sharing a
template. It is required whenever the input bytes differ, even if the names
match. The utility additionally refuses a distinct pair without at least one
shared unique physical model-element anchor: exact native UniqueId and
compatible native class, corroborated by a unique matching IFC GUID/class
(excluding spaces), or by a supported physical decoded class on both sides.
Shared anchors are a useful negative gate, not proof of common provenance.
For a byte-identical control, the operator flag is not required.

The utility never modifies either RVT, never overwrites an existing XLSX,
never uses a public service and records both source SHA-256 hashes. It
rechecks the input bytes and file identity before publishing. Temporary JSON,
IFC and SQLite index files are created beside the destination in a private
temporary directory and cleaned up. Publishing uses an exclusive same-volume
hard link, like [RVT-to-Excel](RVT-EXCEL.md), so the destination filesystem
must support it. Native JSON arrays are consumed incrementally; the join
index is SQLite on disk and XLSX sheets use XlsxWriter constant-memory mode.
The native Rust readers themselves still have their usual memory and runtime
bounds. Large worksheets split before Excel's row limit, IDs remain text and
formula-looking strings are written as literal strings. Long text is preserved
via the same overflow sheet as the Excel exporter.

## Reading the workbook

| Sheet | Meaning |
| --- | --- |
| Summary | Source hashes, operator assertion, physical anchor count, reader warnings, native inventory/decoder/quantity scope and status totals. |
| Element comparison | Per unique native record, before/after local ElementId (as text), native class, status, compared category/family/type/material-name observations and coverage notes. Includes internal records, types and views, not just countable building objects. |
| Field changes | Differing or incomplete native/decoded/typed observations, including available level/owner/type/material references, typed dimensions, locations and material properties. |
| Parameter changes | Only independently comparable saved built-in or uniquely resolved definition IDs with explicit scope and verified source owner, plus unresolved-side/duplicate/incompatible pairs. Raw and SI values are separate. |
| IFC quantity comparison | Each old/new standard Qto observation and explicit missing profile field. Numerical delta only for a compatible matched occurrence and two exported values. |
| Comparable Qto totals | Sum by IFC class, quantity set, field and unit over **only** matched compatible rows; excludes additions, removals, review-only alternatives and all unknowns. Not a whole-model or non-overlap quantity total. |
| Qto coverage | Per quantity set/field counts of compared unchanged/changed and excluded rows. |
| Ambiguous identity / Unlinked observations | Exact reasons native identity or IFC/decoder observation join was refused. No fabricated association. |
| Reader messages | Actual native commands' stderr, by input side. |

### Identity contract

The cross-save join is case-sensitive exact native `UniqueId`. The utility
requires a valid UniqueId and unique positive local ElementId on each side;
duplicate UID groups, conflicting native classes or ambiguous local
observations are withheld. Numeric ElementIds are local join keys only **inside
one save**, even when a number coincides in both saves. Numeric references
(level, type, owner, phase, parameter definition, ElementId-valued parameter)
are normalized using the target's independently unique native UniqueId in
that side. Unknown reference targets are unavailable. No mapping by name,
position, geometry, or numeric ID across saves. IFC GlobalId is an additional
quantity compatibility check, not the native cross-save join key.

The native list includes records that the production decoder does not decode
further. A one-sided UID is labeled `added` or `removed` only with warning-free
inventories and well-formed native UID coverage on **both** sides. Otherwise
it stays `only_observed_after_unproven_addition` or the corresponding removal
status. A duplicate UID or invalid local element ID is recorded separately
rather than counted twice. Added/removed status refers to the inventory,
not necessarily a physical building object.

`modified_observed` means at least one compared native/decoded property,
parameter or compatible exported Qto differs at the source number's
precision. `unchanged_observed` means no difference in the compared
observations, and `matched_inventory_only` means the native UID is matched
without sufficient decoded/takeoff coverage. A visible decoder-class conflict
or duplicate source observation can instead result in `matched_comparison_limited`.
None of these are a complete geometric equivalence proof. Changes solely to
an unparsed field, a view override, geometry topology or annotations may not
be detected. For a complementary exported-IFC-level comparison use upstream
`rvt-diff --elements before.rvt after.rvt --json diff.json`; it matches on IFC
GlobalId rather than saved RVT UniqueId and is not treated as a native
document-lineage oracle.

### Parameter and quantity gates

A saved parameter needs a unique stable ID/scope pair and corroborated source
owner (instance or decoded type) with matching native source class. A built-in
negative ID is directly stable; a positive definition ID is allowed only when
it resolves through a unique native parameter-definition record. Unbound
property carriers, unresolved definition IDs, duplicate parameter observations,
unknown storage/spec/unit combinations, unvalidated type inheritance and
missing values do not receive a confirmed parameter-change count. Metadata
labels are observations, not authoritative classification. Material names
are not a layer-by-layer material quantity or an assignment proof. Direct
material records are compared through their typed properties when available.

A Qto field receives a delta only if both matched native occurrences have
one unambiguous takeoff row and unique identical IFC GUID, IFC class,
standard Qto set/name and SI unit, and both entries have source
`exported_ifc_qto` with finite nonnegative numbers. Original geometrical
provenance and bounding-box flags remain separate on both sides. A recorded
0 is a legitimate number; a missing value is **blank**, never zero. Added or
removed occurrences show values only on the observed side, without invented
delta. Existing recovery-provenance rows are not counted as additional
values. Review alternatives, supplemental review/native nominal
measurements, diagnostics and unverified values are excluded from the
standard-Qto comparison and totals. Deltas measure converter-exported
observations, not independently verified native Revit quantity parity.

Numeric Excel cells are ordinary spreadsheet numbers with about 15
significant digits. The text `delta_decimal`/ `net_delta_decimal` is the
decimal calculation over the parsed JSON numerical observations; no hidden
rounding or change tolerance is applied. No totals mix units, classes or
standard Qto definitions.

## Verification

```sh
python -m pip install XlsxWriter==3.3.5 openpyxl==3.1.5
python -m unittest discover -s bimcollect -p test_rvt_revision.py -v
```

Nine synthetic tests include explicitly reused cross-save local ElementId,
renumbered reference targets, 64-bit IDs, owner/definition verification,
partial inventory, conflicting native classes, duplicate UID/ID/IFC GUID,
duplicate/invalid Qto and parameter rows, phase scope, formula protection,
decimal precision, unmatched gross/net quantity coverage and no-overwrite
semantics.

Actual CLI smoke, pinned M11 RVT-RS binary and fixed source timestamp:

* The public `views-2020/model.rvt` #1117 synthetic fixture
  (SHA256 `9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a`)
  compared with itself. Zero additions/removals/modified observations; 2,311
  matched inventory-only and 54 unchanged-observed records; one native
  UniqueId group with local ID 0 independently withheld on both sides.
  All 81 comparable standard Qto rows unchanged; 76 incomparable/missing
  rows carry no numerical delta.
* A real cross-release resave smoke uses Autodesk's `rac_advanced` 2020 and
  2022 samples, pinned in `research/autodesk-sample-projects.tsv`
  (SHA256 `c6ba792daf571e3482577f773eb64600f087381fa7faa87353df1f1af0aa788f`
  and `430176be888c85e1af36e4477cde23b73dc83f70ea48315a52e3ab93083fefe6`).
  The common sample model and measured cross-release record revisions are
  documented upstream in
  [RE-143](../reports/element-framing/RE-143-which-copy-is-current.md).
  Native inventories were warning-free: 17,240 and 17,019 records. Actual
  799 native inventory records removed, 578 added, 128 modified-observed,
  5,655 unchanged-observed, 10,658 matched inventory-only. 9,683 comparable
  exported Qto rows unchanged and 124 changed; 9,590 not comparable. These
  include cross-release decoder behavior and internal records, not a
  verified authored change order. The Autodesk files and derived workbooks
  remain local test artifacts; no redistribution is assumed.
* Two independently obtained public test RVTs (#1117, R2025 `01_Walls`) were
  refused both with no lineage assertion and when deliberately testing a
  false lineage assertion (no matching physical anchors). No workbook was
  published for either rejection.

These tests verify the workflow and observable quantities/identity joins,
not native Revit authoring or arbitrary revision correctness. An exact
same-release, same-document pair with independently documented authored
changes is a future acceptance fixture. Keep all real project workbooks and
intermediate IFC/JSON files within the authorised environment.
