# M52 — correct the space estimating-profile checklist

The takeoff artifact changes from schema 3 to schema 4. This is a **reporting
correction, not new extraction, IFC quantity creation, geometry modification,
or production qualification**. IFC4's
[Qto_SpaceBaseQuantities definition](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2/HTML/schema/ifcproductextension/qset/qto_spacebasequantities.htm)
names the two floor areas `GrossFloorArea` and `NetFloorArea`. The old
estimating checklist erroneously looked for `GrossArea` and `NetArea`,
which are not in that set. The existing IFC recovery implementation already
writes correctly named, typed occurrence values, but the old checklist still
marked the fields missing. No alias, gross-to-net substitution or quantity
inference is introduced. The number and intent of tracked fields remain the
same; distinct gross and net definitions are retained.

The new report uses exact standard field names. Historical schema-3 reports
remain auditable with their original checklist, and historical v1/v2
audit contracts are preserved. Excel, revision comparison, the separate wall
review selector, MEP inventory audit and the IFC/takeoff verifiers accept v3
and v4 without interpreting old names as new quantities. Pinned historical
M10 regression continues to demand the original schema-3 bytes and
checklist. The production gate independently checks the expected field
dimensional units and positive values, still requires exact authorized
artifact/source/binary qualification, and explicitly refuses legacy
schema-3 space coverage; it does not accept the old checklist as qualification
for floor measurements. The worker must use a matching converter and
validator release. This is not a request to change production or the current
test-worker package.

The targeted schema contract confirms every v4 checklist entry is a named
quantity in the installed IFC4 property template, and the five space field
dimensions match the IFC4 definition. The historical IFC4 proxy template's
unrelated `Q_COUNT` annotation for NetVolume remains outside this change.

## Public fixture provenance and reproduction

The 2025 six-room-model suite is from the exact Apache-2.0 model and author
IFC4 Reference View archive pinned at `research/r2025-models.tsv`
(25,563,111 bytes, SHA-256
`8673d803fb0b9b6aa20d08448eeed16eb34222566bfaf7a2dc761c064dc30d6a`).
It includes the 12_Rooms_Door_Windows and 13–17_Rooms_Stairs
variants. The Nordic 2024 analytical controls are the exact previously
pinned CC BY-SA 4.0 terrain office and housing pairs. Their same-save
transaction equivalence is not established; the controls do not qualify
new native standard values.

Generate ordinary and `--recover-quantities` outputs from each exact RVT
with the old and new converter, using fixed `SOURCE_DATE_EPOCH=0`, geometry
mode, element provenance, export decisions, diagnostics, takeoff, and color
sidecars. Run `audit_space_profile_v4.py --case LABEL OLD_DIR NEW_DIR
REFERENCE_IFC ... --out report.json`. It refuses every change except the
version, expected space names/missing checklist, and corresponding class
coverage counts; all other JSON values remain exact. It requires byte
identical IFC, diagnostics and color files, and separately verifies any
already-emitted floor quantities against exact matched reference
occurrences using typed dimensional SI values.

No model files, native identifiers, coordinates, raw row manifests, new IFC
quantities, release-policy qualifications or production deployment are
included.

## Actual independent checks

The standalone schema-v4 converter was built from the exact M49 runtime
with pinned Rust 1.101.0 and Cargo.lock, CI profile, binary SHA-256
`4e579c389fb4691caa7517583ad0694070913fd1f660c6b771f7292a5d18e8b9`.
Six Revit 2025 public pairs and two Nordic Revit 2024 pairs in both recovery
modes produced **16 actual conversions and all 48 non-takeoff artifact
hashes identical to the M49 binary**. Across 1,256 takeoff rows (58 space
uses across both modes), all unrelated row/metadata values were identical.
The v4 audit accounted for the checklist changes:

| Cohort | v3 reported/expected | v4 reported/expected |
|---|---:|---:|
| Six 2025 pairs, recovery off | 24/60 | 24/60 |
| Six 2025 pairs, recovery on | 24/60 | 48/60 |
| 2024 housing, each mode | 15/40 | 15/40 |
| 2024 office, each mode | 15/45 | 15/45 |

All 24 already-exported floor area leaves (12 rooms, both gross and net)
now count toward coverage; all matched actual typed SI reference quantities
with maximum serialized discrepancy 4.9999998e-7 m². Existing IFC Qto
creation and values did not change. The 92 other floor field uses continue to
be missing (including 68 uses with no area in the 2024 reference exports).
The 2024 references also have 12 positive omitted room GrossVolume values,
two omitted Height values, two omitted NetVolume values and three omitted
railing Length values in the existing recovery-on outputs. Those are
separate native extraction/qualification tasks; no tolerance or quantity
admission changes are justified by this checklist correction.

The complete [data-free actual parity results](benchmark-results/M52-SPACE-PROFILE-PUBLIC-RESULTS.json)
record exact artifact digests, checklist counts and reference-area errors.
The general paired-reference `verify_takeoff.py --allow-recovered` also
passed the actual Revit 2025 room/door/window v4 report.

The strict census matched the entire space GlobalId domain in every paired
case. Of the 92 missing floor field uses, 24 were positive in the 2025
reference but intentionally absent with recovery off; 68 had no typed
reference floor quantity in the two 2024 pairs (both modes). The historical
v3 and current v4 public 2025 takeoff artifacts both passed the updated
local coverage verifier and separate paired-reference verifier.

The synthetic end-to-end exact-file admission test covers a qualified
fixture with a wall and an actual IFC space: v4 five positive standard space
fields can pass the existing gate, the same actual IFC with a v3 report
refuses legacy space qualification even with permissive synthetic
thresholds, and a corrupted v4 area fails independent IFC consistency even
after refreshing the synthetic policy binding. This is a synthetic protocol
test, not a real model qualification. All 64 previous production tests and
this new end-to-end control passed. The 10 targeted space-profile tests,
15 historical regression tests, 24 quantity-oracle/IFC-quality tests, 27
Excel/revision/wall-selector tests and 20 MEP inventory tests also passed.
