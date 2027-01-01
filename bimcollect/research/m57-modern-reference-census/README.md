# M57 — modern public quantity reference qualification census

**Decision: no new standard Qto or runtime change.** The missing fields are
not blocked by parsing alone. Every one of twelve selected pinned modern
native/reference pairs fails exact saved-revision identity; the strongest
existing wall and room review quantities should remain review-only until a
genuine matching native export arrives. This is an aggregate audit, not a
complete search of all public BIM files.

## Author evidence and scope

- The [immutable hemanth1986 validation model README](https://github.com/hemanth1986/rvt-holdout-models/blob/b9499a43a9b7d20bdad6111babedc4affe47b095/README.md)
  describes two purpose-built sample geometries (house/office), saved and
  exported in releases 2024, 2025, 2026 and 2027 using the same release's IFC4
  Reference View Architecture preset with base quantities enabled. The
  author licenses the authored modelling CC BY 4.0, not the Autodesk
  library families. It is a related reference and author-documented export,
  not proof of identical persisted state or exact phase/export transaction.
  The exact pins in `research/holdout-models.tsv` are checked before opening;
  only locally downloaded pinned public files are read, never redistributed.
  No sealed holdout was opened. The selected examples are already public
  previously measured validation inputs; no rule is tuned on them here.
- The [Nordic BIM4LCA publication](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files)
  provides models under CC BY-SA 4.0. Credit BIM4LCA project, Nordic
  Innovation. Four small architectural office/housing concrete/timber
  terrain-labelled pairs are pinned by `research/bim4lca-measure.tsv` in
  the same 1,579,459,850-byte ARCH.zip. The two concrete files reuse exact
  previously restored member bytes. Only four additional timber archive
  members were fetched by verified exact HTTP 206 ranges, including local
  ZIP header/size, compressed stream completion, CRC and per-member
  SHA256, accounting for 29,884,541 bytes including the cached central directory; newly fetched ranges total 29,824,541 bytes; the full
  archive was not fetched. These terrain-labelled files are used only for
  the existing architecture quantity checks, not terrain geometry research.
- M25 already established lack of typed cable-carrier/footing oracle in its
  public sample. M24 Prefab RCC MEP/structural reference and RE1 native 2025
  IFC2X3 references contain zero ElementQuantity declarations (and RE1 is a
  different schema); vendor MagiCAD HVAC contains no standard occurrence
  Qto oracle. No repeat downloads for these known negatives. FlowBIM
  and the small 255ribeiro examples have no verified redistribution license,
  and the latter include a documented different-width save/export mismatch
  or a cross-release export. They are not added to this campaign; this is a
  scope/license/convention exclusion, not a newly measured revision failure.
  The M54 exact 2025 roof work is a separate lane.

## Exact saved-revision census

[Autodesk DocumentVersion documentation](https://help.autodesk.com/view/RVT/2025/ENU/?guid=3574fa56-016e-b146-1499-b3b1c9129705)
requires the GUID **and** save count to identify the version. Both native
BasicFileInfo fields and the bounded first Global/History gzip member are
read using olefile 0.47, validated to its end. The IFC header must contain a
single parseable RevitIdentifiers record; both byte alignments of native
UTF16LE text are searched, with unique fields; no actual version identifiers
or author text are emitted. If the IFC also has ContentGUID, verify its
measured native History offset-22 witness.

| Cohort | Cases | VersionGUID match / in native History | Both save counters equal IFC | Exact saved revision |
|---|---:|---:|---:|---:|
| Hemanth 2024–27 house and office | 8 | 0/8 | 8/8 (all count 1) | **0/8** |
| Nordic 2024 concrete/timber office and housing | 4 | 4/4 | 0/4 | **0/4** |

For all eight hemanth files, the content identifier agrees with the native
History witness and the native own version identifier exists in the validated
History member; the reference VersionGUID does not. For all four Nordic
pairs the two native save counters equal each other but are exactly one
greater than the reference: office concrete 90 vs 89, housing concrete
174 vs 173, office timber 94 vs 93, housing timber 185 vs 184. These are
distinct persisted revision identifiers by the measured criterion. The
mismatch is **not proof that any particular physical geometry changed**.
This corrects the earlier *same-save* characterization in the M22 2027
window perimeter notes: the measured native source/reference numerical
agreement and prior actual regression evidence remain as measured, but
this stronger exact saved-revision criterion is not established on those
two pairs. Do not promote them as exact-revision oracle or retroactively
change the existing optional runtime on that basis alone.

All twelve reference IFCs actually carry ElementQuantity sets (see
QTO-RESULTS.json; totals include non-profile sets). The exact M54 published
uncut mitred-wall positive still passes the metadata verifier; synthetic
mutation of its header's VersionGUID, save count or ContentGUID separately
refuses qualification, duplicate version parsing and file pin mismatches
also refuse. There is still no physical source witness for independent
gross wall dimensions on joined, modified walls.

## Actual M55 conversion and typed occurrence comparison

Eight actual M55 locked normal CLI conversions, recovery off/on, across
four previously measured public holdouts: 2024 office, 2026 house, 2027
house and office. Fixed SOURCE_DATE_EPOCH=0, the same geometry mode, exact
published M55 binary SHA256
`ebbcdd8b68f2e88d247514c56597c5a376d88a452da679e13da5fad474d4d1cb`.
All completed, 32 artifact hashes captured in ACTUAL-HASHES.json. The two
Nordic concrete recovery-on comparisons reuse exact actual M55 artifacts
from the published M54/M55 broad regression; no new conversion claim for
those two or the timber cases. The other six reference IFC files were
opened for typed/native-export set census and wall diagnostics only.
No user model or private source read.

The script requires unique product GlobalId, exact class and identical Tag
before making a typed occurrence comparison; room Tag is absent on both
files in these examples, so GUID is the only identity available for those
particular rows. Quantity names and dimension types follow the existing
schema-4 profile and SI unit normalization; no aliases, unsupported or
duplicate keys silently mapped. Match counts within 1% relative or
1e-5 absolute SI are numerical comparisons, not qualification. The four
converted hemanth recovery-on models have 308 matched product occurrences
in tracked classes, 790 expected matched fields, 619 positive shared
fields of which 615 match numerically. There are 148 positive typed
reference fields absent on the candidate:

| Field group | Missing uses | Source review / reason not promoted |
|---|---:|---|
| Wall Length | 38 | Existing decoded location curve review matches all 38 exact, max difference 0 m. Native join semantics and exact saved revision require independent qualification. |
| 2027 wall GrossFootprintArea | 19 | Joined opening-wall cases, not M55 no-cut one-ended mitre scope. |
| Door/Window Area | 29 | Existing width × height is not the IFC field definition; prior M22 withheld, and these references are not exact revision. |
| Roof NetArea + ProjectedArea | 8 | No independent source/continuous trimmed geometry proof in these pairs. |
| Slab NetArea/NetVolume | 6 | Cut or native floor proof needed; not a gross/net mesh surrogate. |
| Room GrossFloorArea/NetFloorArea/GrossVolume | 48 | Existing native unvoided-prism review matches all 48 within 1.4211e-14 SI. No standard promotion; two recurring archetypes across releases are not independent geometry populations. |
| **Total** | **148** | **86 already have source-backed review fields, not exported standard Qto.** |

The two concrete Nordic recovery-on cases have an additional 19 positive
reference fields missing (12 Room GrossVolume, 2 NetVolume, 2 Height,
3 Railing Length). These reproduce the already documented gaps rather than
establishing new native rules. All Nordic and hemanth reference measurements
stay unqualified for new standard promotion.

## Independent opening-wall negative evidence

The [IFC4 wall base-quantity specification](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2/HTML/schema/ifcsharedbldgelements/qset/qto_wallbasequantities.htm)
defines gross side area ignoring openings, gross volume ignoring openings
and connection geometry; net measurements include such modifications.
[Autodesk's June 2026 note](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/GrossSideArea-and-GrossVolume-have-incorrect-values-when-exporting-walls-with-openings-to-IFC-from-Revit.html)
documents edge-intersecting openings affecting these gross quantities.
A separate [incident 211157](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/GrossVolume-and-GrossSideArea-values-smaller-than-NetVolume-and-NetSideArea-exporting-IFC4-QTO-for-walls-from-Revit.html)
on gross below net was fixed in Revit 2025; it does not establish that edge
cuts or joined-wall definitions are now always correct.

All **76/76** hemanth wall occurrence uses over the eight references have
declared opening relationships and authored GrossVolume equal to NetVolume,
and GrossSideArea equal to NetSideArea. This is a **review flag**, not a
proven exporter defect: the publisher documents joins, and Reference View
does not export explicit wall joins. Independent IfcOpenShell 0.9.0.post1
pre-/post-opening cut meshes were considered only if both closed, all
triangles nondegenerate, finite positive signed volume and all oppositely
paired directed edges after exact position welding (no fuzzy weld).
68/76 refused due to unmatched exact edges; 8/76 passed the narrow mesh
criterion but showed no additional positive opening subtraction. Those eight
net mesh volumes differ from typed authored NetVolume (maximum approx.
0.04325 m3). This is consistent with geometry already representing the cut
or exporter connection semantics, but is not enough to establish correct
gross geometry or diagnose the cause. No native source-owned unjoined
gross measurement was established and no bulk correction is justified.
The two Nordic office model walls with opening relationships have matching
gross/net values, no additional kernel subtraction, and net matches the
kernel; no such relationships occur on the two housing references.
The synthetic M56 fixture separately validates both gross and net physical
measurements of isolated unjoined rectangular walls; in metre and
millimetre control cases this diagnostic catches the poisoned gross=net
when the independent kernel shows a positive through subtraction. A wrong
physical type under a standard quantity name is refused rather than
counted as positive. The candidate is not approved by these diagnostics.
No authored IFC values modified, no geometry unrelated to quantities
changed.

## Reproduction

Work locally with pinned public fixture inputs. Re-fetch only the named
members through the repository's pin manifests and range reader; verify
both byte counts and SHA256s. Consult `research/holdout-models.tsv` and
`research/bim4lca-measure.tsv` for the exact pairs in REVISION-RESULTS.json.
Never commit the actual models, raw metadata, source identity tables or IFC
artifacts. The source-only scripts are reproducible with the pinned
IfcOpenShell and olefile environment:

- `revision_census.py --pair LABEL RVT RVT_BYTES RVT_SHA IFC IFC_BYTES IFC_SHA`
  for each of the 12 named pairs; repeat the flag to obtain one aggregate.
- `run_actual.py --binary /exact/M55/rvt-ifc --out /fresh/local/results RVT...`
  for the four named actual holdouts. It requires the exact normal binary
  and preserves deterministic timestamp and CLI sidecar options.
- With PYTHONPATH pointing to bimcollect, run
  `qto_census.py --case LABEL CANDIDATE_IFC REFERENCE_IFC --report LABEL TAKEOFF_JSON`
  for actual recovery-on holdouts; omit `--report` on the two concrete
  controls; use `--reference-only LABEL IFC` on the other six. This emits
  the aggregate result only.
- Also include `bimcollect/research/m56-wall-opening-oracle` on PYTHONPATH
  and run `test_census.py 18_WallJoins.rvt 18_WallJoins.ifc` on the exact
  pinned M54 positive fixture. No generated fixture is delivered.

Next qualified wall-length or room-prism validation requires a matching
saved native IFC4 reference from an authorized Revit host, explicit build,
phase and options, independent native owner and opening/join geometry
proof, as in the M55 narrow acceptance rules. The M54 exact roof pair is a
separate potential quantity target; none of these version-mismatched
comparisons removes that lane's source proof requirement. The test VPS,
BIMCollect viewer and general production admission remain unqualified.
