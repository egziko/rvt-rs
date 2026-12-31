# Exact 2027 window perimeter (M22 validation)
This is a separate patch that builds on M21's 2022 opening perimeter lane.
Actual A/B validation below is for the specific integrated M22 binary.
No arbitrary 2027 source or general production release is qualified by two
small public pairs.

## Scope
Saved/layout release 2027 only, unique emitted nonfolded IfcWindow, one
currently held Qto_WindowBaseQuantities, both standard Width and Height
already present and agreeing with current native built-in owner values,
Area and Perimeter both missing. The legacy dimensions gate is not widened.
Current instance owns no raw width/height slots; its current model type
matches the distinct master; native same-family drawing symbol explicitly
refers to the master and both raw FamilyParams dimensions agree. Source
cut extents and emitted Overall dimensions corroborate. The independently
read, exact four-GLine closed rectangular drawn-symbol cut must agree.
The value is its actual four line lengths, not bounding extents or a
nominal area product. Only the new method
`native_2027_window_closed_rectangular_cut_perimeter` may feed missing
Perimeter on this exact window lane. Doors are not eligible.

## Public held source result
The two authored pinned same-save 2027 house and office pairs listed in
`research/holdout-models.tsv` give 22 positive rectangular window sources
(12 house, 10 office) and 7 principled negative doors (3 house, 4 office).
All 22 current raw owner/cut perimeter values match the explicit normalized
IFC4 standard Perimeter with maximum absolute error 2.665e-15 m. Every
negative door's source cut dimensions differ from nominal built-ins, and
its reference has no standard Perimeter. All 22 reference Area values
differ from nominal Width×Height, so Area remains absent. These are not
proof that all other 2027 window types have the same exporter semantics.

| Source | Standard window perimeters independently verified | Doors withheld | Window Area withheld |
|---|---:|---:|---:|
| House 2027 | 12 | 3 | 12 |
| Office 2027 | 10 | 4 | 10 |
| Total | 22 | 7 | 22 |

The method has an explicit opt-in release scope and no default or unit
change. The core estimating expected fields Width/Height/Area are unchanged;
the proposed Perimeter is an extra standard typed dimension.

## Reproduce and qualify actual output
Build separately after M21; do not modify its result or default regression.
Use the same options on the M20/M21 baseline and this candidate, including
fixed `SOURCE_DATE_EPOCH=946684800`, `--mode geometry --revit-property-sets
--recover-quantities --diagnostics diagnostics.json --takeoff-report
takeoff.json --color-report colors.json --element-provenance --export-decisions`.
Obtain the ID list from every unique numeric IfcDoor/IfcWindow in prior IFC
or takeoff. The independent probe deliberately includes doors to prove
the negative source case, whereas the converter's new census excludes them.

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m22_window_perimeter
target/ci/examples/probe_m22_window_perimeter SOURCE.rvt IDS.json > LOCAL-PROOF.json
python bimcollect/audit_m22_window_perimeter.py house27 SOURCE.rvt REFERENCE.ifc PRIOR_DIR LOCAL-PROOF.json FINAL_DIR
# Repeat for office27
# Omit FINAL_DIR for source proof only.
cargo test --locked --profile ci --features unstable-research --lib native_opening_dimension_witness
```

The candidate auditor checks all prior raw quantities, Qto associations,
non-Qto geometry graph, root identity, exact missing-only typed IFC and
takeoff Perimeter additions, unchanged seven negative doors, unchanged
Area and all other takeoff data, plus byte-identical diagnostics/colors.
Only source, tests and independent aggregate result belong in the repo.
Do not publish source proof JSON with raw model-specific data.

## Actual integrated M22 A/B

M21 prior CLI SHA-256 `eca8794c4003ca7422f9b9fd6ae88bc565d0c6054ee3ad964191ad878b18fedd`,
M22 final v2 CLI SHA-256 `eb87e57a50017230d82673891c7488558f286073dbaf18fa8ceec03211b4393c`.
All 16 on/off output hashes were also byte-identical to the earlier integrated
v1 binary SHA-256 `75abb963939434be25b770811ad90cb2d8273890964b7084d49b498fd147b7bc`,
whose raw aggregate is retained separately.
The witnessed public 2027 house and office inputs were independently converted
both before and after the change, with and without recovery, into fresh isolated
output directories. Fresh house baseline bytes matched the prior M21 v2
archived default-regression artifact hashes; the office prior was newly run.

| Actual candidate | New typed Perimeter | Prior Qto sets | Prior recovery rows | Existing IFC entity graph fingerprints preserved | Recovery-off artifacts exact |
|---|---:|---:|---:|---:|---:|
| House | 12 | 99 | 46 | 6,668 | 4/4 |
| Office | 10 | 82 | 30 | 5,790 | 4/4 |
| Total | 22 | 181 | 76 | 12,458 | 8/8 |

Both candidate outputs retain every existing forward IFC entity graph in the
multiset after stripping only the 12/10 individually and exclusively owned
new IfcQuantityLength leaves. All original roots, relationships, quantity
associations, material/type/representation fields and takeoff rows remain
exact (apart from the expected new window Perimeter and its provenance).
Both diagnostic and color artifacts match byte-for-byte. Seven door cases
and 22 window Area refusals remain held. Independent native source probe
repeated both local owner/cut records byte-identically; maximum source to
reference perimeter difference remains 2.665e-15 m. Nine focused synthetic
owner-census mutation tests pass, independently refusing wrong release,
incomplete, missing owner, master mismatch, cross-family, instance-owned or
duplicate raw slot, and drawn-symbol dimension disagreement.

See `benchmark-results/M22-WINDOW-PERIMETER-PUBLIC-RESULTS.json` for
the sanitized actual binary/artifact results. This is a non-core-profile
standard quantity, so no increase in the core expected-field percentage is
claimed. Source evidence and raw graphs remain local.
