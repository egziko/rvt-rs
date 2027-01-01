# Native IFC reference handoff for BIMCollect test integration

**Status: offline comparison-input preflight, not a conversion provider or
production admission gate.** This removes avoidable bad reference pairs
before expensive BIMCollect geometry and quantity validation. The existing
converter stays authoritative until the release gates are met. See
[production pilot](../../production/README.md) and
[production goal](../../production/PRODUCTION_GOAL.md). This script is not a
change to `host_convert.py`, its policy, or any conversion default.

## 1. On the authorized Revit host

Start with the three approved test projects and cover representative
architecture, structure and MEP. Preserve the actual source version (begin
with Revit 2023–2027), not just a copy upgraded to another release.

1. Use an isolated, authorized local test copy, not a live central model.
   If the model requires detaching/workset changes, use the team's approved
   non-production workflow and save that standalone test snapshot first.
   The resulting snapshot, not the original central file, is the source
   for **all** ensuing comparisons. Do not synchronize or modify production.
2. Complete all intended changes and export-setup modifications, save
   the snapshot, close the document and reopen that exact file in its
   own Revit release. Do not edit it after reopening. Record the file's
   SHA-256 before opening/exporting. If using the local Revit API, an
   additional independent witness is
   `BasicFileInfo.Extract(snapshotPath).GetDocumentVersion()`: retain
   both `VersionGUID` and `NumberOfSaves`, the actual Revit build and
   saved revision in the private run log. Compare both components, never
   the GUID alone. Read the open document's modification state and version
   using the API where available; refuse an unsaved change. Keep all
   metadata local and release-authorized.
3. Select native **IFC4 Reference View** using the appropriate discipline
   export preset. In Modify Setup select **Export base quantities**.
   For this initial exact-occurrence comparison disable view-only filtering,
   split-by-level, exporting linked models, and storing IFC GUIDs in the
   model after export. Do not introduce custom category/type mappings or
   custom quantity sets just to fill gaps. Choose and record the exact
   export phase and its native ElementId (`Document.Phases` through the
   approved Revit plugin/API); record the coordinate base, project/site,
   unit and room/space volume settings, workset/design-option scope,
   exclusions, discipline, export configuration/preset and exporter build.
   Keep screenshots or configuration export privately. Verify the selected
   scope and units correspond to the candidate options; do not assume
   default export settings necessarily agree across converters.
4. Export the IFC to a **new output path**. Close without saving any
   export-induced changes. Hash the same RVT again and the native IFC.
   The RVT hash must equal the pre-export hash. If it differs, or the
   metadata preflight refuses, obtain a fresh consistent export; do not
   edit the IFC revision header or silently relax the counters to make
   the test pass. If the exporter legitimately changes revisions, record
   the issue and investigate rather than calling that pair same-save.
5. Keep the RVT, reference IFC, snapshot hashes and export evidence in
   one isolated, access-controlled test folder. Transfer only through the
   authorized BIMCollect test storage. Do not commit these files,
   their names, raw entity IDs, digests or geometry into the public fork.

Native authority for these steps: Autodesk's [IFC export setup options
(2025)](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-DocumentPresent/files/GUID-E029E3AD-1639-4446-A935-C9796BC34C95.htm)
documents base quantities, phase, visible-view filtering, splitting and
GUID persistence; [DocumentVersion](https://help.autodesk.com/view/RVT/2025/ENU/?guid=3574fa56-016e-b146-1499-b3b1c9129705)
requires both GUID and save count; [BasicFileInfo.GetDocumentVersion](https://help.autodesk.com/view/RVT/2026/ENU/?guid=117de15c-6642-4216-cd85-8c31eb42cbca)
reads the saved document version; [Document.Phases](https://help.autodesk.com/view/RVT/2025/ENU/?guid=362b427f-bf0d-6509-e541-9d5cc48e1837)
provides the native phase collection. The exact Revit-host procedure still
needs execution on an authorized installed Revit instance.

## 2. Run the offline pair preflight

The command uses the checked-in M57 revision witness and the existing
bounded STEP preflight, schema-4 quantities and dimension unit mapping.
Use the reviewed pinned repository checkout and a local Python 3.12
environment with the same hash-locked IfcOpenShell dependencies as
`tools/ci/requirements-ifc.txt`. Additionally install `olefile==0.47`
from the verified wheel (SHA-256
`543c7da2a7adadf21214938bb79c83ea12b473a4b6ee4ad4bf854e7715e13d1f`).
Use a read-only input directory with no concurrent writers and no network,
run non-root with bounded CPU, memory and outer timeout. This conventional
local IFC STEP preflight is limited by the existing 512 MiB model cap and
five-million STEP identity budget; unsupported encodings or oversized
models refuse rather than skip validation. It is not intended to sanitize
arbitrary hostile native parser input; maintain process/container isolation.

For example verify the native export before scheduling the candidate:

```sh
python bimcollect/research/m59-reference-preflight/reference_pair_preflight.py \
  --rvt "$PRIVATE_TEST_DIR/input.rvt" \
  --reference-ifc "$PRIVATE_TEST_DIR/author.ifc" \
  --rvt-sha256 "$CAPTURED_PRE_EXPORT_RVT_SHA" \
  --ifc-sha256 "$CAPTURED_NATIVE_IFC_SHA"
```

Use the hashes captured in the previous step, not newly calculated after
copying a potentially mismatched pair. It checks both pins before analysis
and again before any positive result; it does not copy, rewrite, upload or qualify either file.
The result contains aggregate counts and fixed refusal codes only.

The machine checks require actual IFC4 Reference View header fields in
parsed STEP, a unique native metadata revision, both native save counters
equal to the parsed IFC count, a validated first History member containing
the version and an optional matching ContentGUID witness. The M57
witness's strict offset and header budget remain unchanged. The producer
build must identify the same release. The actual STEP definition set must
equal the native parser's entity set, roots must have unique valid IFC
GUIDs, and the project units must be unambiguous. At least one positive
typed length/area/volume from the known estimating profile is required:
the exact occurrence class, standard Qto set/name, compatible physical
quantity type and resolved SI dimension must agree. Type-only quantities,
custom property sets, zero quantities, or mere `IfcElementQuantity`
declarations are not sufficient. Duplicate, unsupported or invalid
expected fields refuse; missing/zero expected fields remain counted
explicitly, so a partial reference is not confused with complete coverage.
Other quantities, unknown classes and IFC completeness are outside this
preflight and still require comparison. This is not semantic proof that
an exported gross/net value is physically correct.

For a comparison handoff, the authorized operator also records the evidence
in a private JSON file. **Example schema (placeholders, not a valid record):**

```json
{
  "schema_version": 1,
  "rvt_sha256": "<captured pre-export RVT SHA-256>",
  "ifc_sha256": "<captured native IFC SHA-256>",
  "revit_build": "<exact Autodesk Revit numeric build in IFC producer header>",
  "reference_phase_id": "<actual selected native phase ElementId as integer>",
  "candidate_phase_id": "<same native phase ElementId as integer>",
  "settings": {
    "ifc4_reference_view": true,
    "export_base_quantities": true,
    "export_only_visible_in_view": false,
    "split_by_level": false,
    "include_linked_models": false,
    "store_ifc_guids": false
  },
  "reopened_unmodified_saved_snapshot": true,
  "matching_scope_and_coordinate_settings_reviewed": true,
  "pre_export_and_post_export_rvt_digest_identical": true
}
```

Populate those facts only after reviewing the actual artifacts/settings.
For older release API use the corresponding native ElementId integer
representation; phase IDs are numbers in this JSON, not names or quoted
strings. This JSON is a checklist and bindable claim, not authenticated
host attestation. Keep the full original Revit evidence, scope settings,
coordinate setup and reviewer decision in private release storage; this
script cannot derive phase or all IFC options from a generic IFC header.
To require a consistent operator record add
`--operator-record "$PRIVATE_TEST_DIR/export-record.json"` to the command.

| Exit | Result |
| --- | --- |
| 0 | Machine witnesses pass and provided operator record is structurally consistent. Eligible only for a privately reviewed reference **comparison**. |
| 3 | Machine witnesses pass; matching phase/export evidence is still missing. No comparison qualification. |
| 2 | Pin, metadata, unsupported format/scope, parser, quantity inventory or operator record refused. No comparison qualification. |

Unexpected process termination is also refusal. Every result explicitly
reports `production_qualified: false`. Neither a zero exit nor a correct
exporting process asserts geometry, quantity accuracy, verified phase
semantics, or eventual production authorization.

## 3. BIMCollect workflow after preflight

Run the exact same RVT in the current converter and pinned RVT-RS,
preserving the same scope, units and placements. For diagnostic native CLI
comparison select the exact phase name (or validated native ID; a numeric
phase name has priority over the ID) via `rvt-ifc --phase`. Check the
actual phase and room inclusion in diagnostics. The current production
pilot wrapper uses its fixed normal export options and implicit phase;
an explicit-phase diagnostic run does **not** qualify a different default
worker output. If the wrapper's actual phase/room scope differs, keep that
case out of its canary and resolve the option contract first.

Review stable element identity/class/Tag, coverage of native elements,
geometry, placements and openings, exact standardized Qto set/name/unit,
positive versus missing/ambiguous fields, material/color, and source
provenance. Compare both converters against the native IFC and independent
Revit/source or geometric measurements; native IFC can itself have
gross/net errors (see M56's synthetic wall-opening oracle). Test the
BIMCollect viewer/import, load, throughput, memory and timeout/fallback in
the actual test VPS with private artifacts. Retain the original current
converter as authoritative in shadow mode. Only a separately authorized
release operator can construct an exact-file qualification and canary
policy after these checks; this preflight never populates that policy, nor
does it change provider selection.

## Pinned reproduction and limits

`PUBLIC-PINS.json` reuses only the exact licensed public Revit 2025 M54
architecture fixture/archive pins (Apache-2.0 as declared by the
[model author in upstream issue #356](https://github.com/DrunkOnJava/rvt-rs/issues/356)),
including the supplementary native exports of walls and roof. Retrieve the primary and supplementary
archive from those pins and verify their SHA-256, then extract the named
members privately. No fixture bytes are included. With the same pinned
Python dependencies, run:

```sh
python bimcollect/research/m59-reference-preflight/test_reference_pair_preflight.py \
  --primary /local/pinned/primary-members \
  --supplementary /local/pinned/supplementary-members
```

The executed tests used the exact four existing helper Git blobs from
M58 and pinned dependencies. All 47 actual CLI calls behaved as expected:
five exact-revision machine passes (exit 3, no real operator record),
two public revision refusals, 39 adversarial refusals, and one synthetic
record-shape success only. The five positive typed field totals were 40,
58, 72, 58 and 72. Inputs were unchanged and all CLI stdout was aggregate
only with empty stderr. The tests verify pre-existing public hashes and
throwaway adversarial mutations of the small public wall control.
The synthetic operator-record positive proves the shape/binding check only;
it is not an attestation about the public author's actual phase or setup.
All tests check that model digests are unchanged and that the CLI emits
neither raw model paths nor source hashes. `RESULTS.json` is the aggregate
test report. This preflight supplements (not replaces)
[M57's revision census](../m57-modern-reference-census/README.md). No
private pair, actual Revit exporter, VPS, viewer or production deployment
is claimed.
