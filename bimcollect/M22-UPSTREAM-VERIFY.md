# M22 independent upstream verification controls

This review qualifies bounded **property-only and reader-repair deltas**, not
native geometry accuracy. It is intentionally separate from M22 wall-opening
and ramp qualification; a combined build passes only when unrelated output
is unchanged on these cases.

## Pinned public sources

Use the exact five public Autodesk input rows from
`research/autodesk-sample-projects.tsv` (rvt-rs upstream manifest).
The cross-save reference fetched for local validation only is the pinned
`research/rac-advanced-export.tsv` IFC2X3 row. No source model or copy of
that reference belongs in the public fork. Cross-save 2021 IFC is an
identity/INTERNAL property witness, not same-save geometry truth for older
or newer RVTs.

The actual M21 baseline shows 2019 and 2022 advanced architecture each
have 116 unique space Pset owners (91 explicit false, 25 missing); the
2024 control has all 116 false. Their full GUID sets exactly equal the 116
INTERNAL spaces in the pinned independent IFC2X3. The 2023 and 2024
structural basic samples each have 372 beam/member geometry psets with
zero SavedMeshRefusal leaves.

In an integrated candidate, both property backports may affect the same
input, so `audit_m22_upstream_combined.py` strips exactly the new allowed
IsExternal/SavedMeshRefusal property leaves after independent exclusive
inverse-ownership, type, owner class and BodySource checks. It compares
the entire forward IFC graph multiset, every existing property, exact
takeoff/color bytes, and an independent diagnostics comparison. The latter
permits only the exact added standard Pset count and the matching
per-beam reason histogram and owner-specific export-decision entries,
not body geometry counts or unrelated missing-element claims.
The existing generic export-decision stage calls these refusals
`body_left_as_box`; that stage can also describe an axis section extrusion,
so it is not a literal bounding-box-body count. Upstream's 14
open-mesh refusal count is recorded separately, never forced by changing the
mesh shape decision.

Run all ordinary CLI flags as in the existing M21 regression, fixed
SOURCE_DATE_EPOCH=946684800, no research environment flags, separate
fresh output directories, and:

    python audit_m22_upstream_combined.py area19 SOURCE.rvt BASE_DIR CAND_DIR --cross-save-reference REFERENCE.ifc
    python audit_m22_upstream_combined.py beam23 SOURCE.rvt BASE_DIR CAND_DIR

The six focused independent combined-gate tests include successful paired
property additions, unrelated property mutation, wrong type/value, missing
ownership tag/shared pset rejection, and exact diagnostics changes. The
existing nine single-property tests remain green.

## DIFAT ownership and actual full-geometry CLI control

The permissive CFB reader normalizes wrong FAT/DIFAT control markers. The
additional repair guard must prove these markers itself before touching any
tail bytes; each used claimed FAT sector's FAT entry must mark FAT control,
and each DIFAT chain sector's entry must mark DIFAT control. Each declared
unused tail slot must be FREE or an ordinary beyond-EOF pointer. The guard
refuses to interpret a live in-file sector or reserved marker as discarded
leftover metadata.

The actual CLI fixture generator `make_difat_fixture.rs` copies every stream
from the pinned public RE1-Mechanical sample (SHA256
d559720177aa0ec435133f804e7c45d60da2deb9d5585bb3d55f4830139c014b),
repacks those streams in CFB v3 512-byte sectors, and adds a 16MiB
padding stream to make two DIFAT sectors. This changes neither the project
content nor its source streams. Clean generated fixture 20,294,144 bytes,
15 streams including padding. Against the known M21 actual ordinary RE1
output, clean repacked IFC/takeoff/colors hashes equal exactly; the entire
diagnostics JSON equals after only one additional input stream count.

The repairable fixture changes only the final 54 unused tail words to
ordinary nonexistent sector IDs; the strict helper independently restores
the entire clean file byte-for-byte. All 12 negative mutations leave bytes
unchanged, including wrong header counts, overlapping/duplicate/out-of-range
FAT sector IDs, live/reserved terminal, truncated input, wrong FAT/DIFAT
self markers, and unused tail slot containing an in-file or reserved
pointer. The genuine M21 CLI clean conversion succeeds; M21 CLI refuses
repairable and all 12 negative inputs before writing any output.
The small raw ownership tests and 14 generated CFB byte controls pass.
Mother CFB file is never changed by the converter; repair is in the owned
memory buffer only.

Reproduce the fixture with the cfb crate already pinned by the repository's
Cargo.lock, link using its normal built rlib and dependency paths as in the
existing lightweight investigation fixtures. Build the actual M22 CLI
normally; then run clean, repairable and all negative controls in isolated
directories with the ordinary command flags. Require all four artifacts
exact to the actual clean M21 baseline for both clean and repaired candidate,
and no artifacts for every unsafe negative. Never allow partial export.

## Actual candidate result

Exact candidate SHA256
`75abb963939434be25b770811ad90cb2d8273890964b7084d49b498fd147b7bc`,
M21 feature baseline SHA256
`eca8794c4003ca7422f9b9fd6ae88bc565d0c6054ee3ad964191ad878b18fedd`.
All five actual property graph/diagnostic controls and all fourteen actual
DIFAT CLI controls passed with zero errors.

| Case | Exact tested delta |
|---|---|
| Area 2019 | +25 false Boolean leaves, 116/116 cross-save INTERNAL GUIDs |
| Area 2022 | +25 false Boolean leaves, 116/116 cross-save INTERNAL GUIDs |
| Area 2024 negative | +0 leaves, same 116/116 |
| Beam 2023 | +14 open-mesh-does-not-cover-the-beam refusal annotations |
| Beam 2024 | +14 identical-category refusal annotations |

All five complete forward IFC graph multisets match after omitting only
these exclusively attached new leaves. All takeoff/color bytes match.
Diagnostics match after exactly +25 standardized property counts per older
area file and the 14 beam refusal reason/owner decision entries per beam file.
Existing geometry, quantities, materials, types, identities, units and
unrelated property graphs are unchanged. The measured 14 open mesh
refusal annotation count on each beam sample equals upstream's measured
count; this does not establish cutback geometry.

The independent source-stream audit proved all 14 original native streams
(3,350,941 bytes) of the pinned RE1 source were identical to the clean
repacked CFB, plus only 16 MiB padding. M21 clean and original IFC/takeoff/color
hashes match; diagnostic JSON differs only by the one padding stream count.
Actual M22 clean and repairable outputs both match all four clean M21
artifact hashes. All 12 unsafe actual candidate mutations exit 1 with no
IFC/diagnostics/takeoff/color outputs, and all original input bytes remain
unchanged. The strengthened raw ownership tests (3) and all 14 direct
real-project CFB byte mutation controls also pass.

See [sanitized exact results](benchmark-results/M22-UPSTREAM-PUBLIC-RESULTS.json).
No source models, raw coordinate arrays or local diagnostic logs are part
of this aggregate. These are bounded reliability/metadata improvements;
representative private data, native validation and the BIMCollect test
worker still determine actual production readiness.

## Final v2 confirmation

After the narrowly separate Revit 2026 wall/ramp quantity/property
changes, rebuilt final feature binary SHA256
`eb87e57a50017230d82673891c7488558f286073dbaf18fa8ceec03211b4393c`.
The entire nineteen-control matrix was run again using fresh candidate
outputs and exact original M21 baselines. All nineteen passed with zero
errors. All five strict IFC graph/sidecar/diagnostics property audits
matched v1 exactly. The seven successful output cases produced all 28
artifact hashes byte-identical to v1. All 12 negative corruption cases
still exited 1 with no outputs and unchanged sources. This supports
independence of the v2 focused wall/ramp changes from these upstream
property and DIFAT reliability changes, within the bounded fixtures.

See [final v2 sanitized results](benchmark-results/M22-UPSTREAM-V2-PUBLIC-RESULTS.json);
the earlier v1 aggregate is retained separately for the exact executable
identity. Neither matrix is production admission or proof of arbitrary
native geometry accuracy.
