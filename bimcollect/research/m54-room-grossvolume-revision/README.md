# 2025 room GrossVolume: strict source review confirmed; no standard promotion

**Decision:** retain the existing supplemental review measurement verbatim.
No IFC writer, normal runtime, takeoff schema, coverage count, geometry,
standard quantity, release allowlist or deployed worker changes.

The six public Revit 2025 room/stair author fixture pairs each have two
missing standard `Qto_SpaceBaseQuantities.GrossVolume` leaves in the
M52 recovery-on takeoff, while their existing supplemental
`unvoided_native_room_prism_net_volume_consensus_review` already makes the
physical prism volume available for review. These 12 leaves are the only
remaining expected space fields on these six files (48/60 positive standard
fields). The six variants reuse the **same two distinct native GUIDs and two
distinct exact native solids**. They test recurring save/export identity,
not 12 independent room geometries.

## Provenance and revision guard

The [author's release comment](https://github.com/DrunkOnJava/rvt-rs/issues/356#issuecomment-5997519894)
explicitly documents the purpose-made Revit 2025 variants, provides the
pinned ZIP digest and licenses the RVT/IFC fixtures under Apache-2.0. The
six pairs are exact members of the 25,563,111-byte archive
`R2025_Models.zip`, SHA-256
`8673d803fb0b9b6aa20d08448eeed16eb34222566bfaf7a2dc761c064dc30d6a`.
The author documents Revit's IFC4 Reference View export, but does not
explicitly attest identical saved document-version metadata or a complete
export transaction/preset for each pair.

An independent CFB reader (olefile 0.47, wheel SHA-256
`543c7da2a7adadf21214938bb79c83ea12b473a4b6ee4ad4bf854e7715e13d1f`)
read bounded `BasicFileInfo` and `Global/History`; the first gzip member
passes its end/CRC checks. Both UTF-16LE alignments are inspected and named
fields must occur uniquely. All six RVTs report 2025 and build
20240307_1300(x64). Reference IFC4 headers identify Revit/IFC 25.0.2.419,
ReferenceView_V1.2, and the same respective counts of 7–12 saves as both
native BasicFileInfo counters, but:

- **0/6** reference VersionGUIDs equal the native current Unique Document GUID.
- **0/6** reference VersionGUIDs occur in the validated first native History
  gzip member; **6/6** native current GUIDs do.
- **0/6** reference headers carry ContentGUID (they contain VersionGUID and
  NumberOfSaves).

The Autodesk [DocumentVersion API](https://help.autodesk.com/view/RVT/2025/ENU/?guid=3574fa56-016e-b146-1499-b3b1c9129705)
describes version equality using VersionGUID and save count. Matching save
counts and author naming do not replace an exact saved-revision match.
This mismatch does not prove any physical room changed: the reason for the
different export GUID is not established. It means these pairs are
**not independently qualified exact-saved-revision positive controls** for
new standardized quantities. No narrow production promotion follows despite
the source and reference measurement agreement below.

## Independent source and related reference geometry proof

The existing review row uses a recovered closed outline/positive held
NetVolume consensus. The new standalone certificate is stronger on these
specific rooms: an explicit selected channel-102 current RoomElem and native
own `m_height`, two RoomElem reference faces, one uniquely addressed direct
room-solid header in its own record's partition, an independent exact
six-plane walk and bounded six indexed planar faces/12 edges. Each adjacent
edge's paired saved UV endpoints must map to agreeing XYZ on both incident
faces, within 1e-8 ft; all endpoints must be native rectangle corners, all
four face edges must be distinct adjacent sides, and the room must comprise
eight vertices of degree three. Both explicit horizontal caps and exactly
four fully spanning vertical walls are required. The cap footprints agree
in plan and their actual separation equals the native stored room height.
No missing cap/edge, approximate outline, nonorthogonal frame, curved,
voided, stepped or sloped room is admitted. Source area comes from the
explicit cap's rectangle; source prism volume = cap area × stored height
with the original feet-to-SI conversion, not from the candidate IFC AABB,
previous review value or reference quantity. Separate IFC/reference
checks run only after source certification.

| Check | Actual result |
|---|---:|
| Complete, unique current native RoomElem owner graphs across six saves | 12/12 |
| Unique direct bounded six-face / 12-edge native solids | 12/12 uses |
| Reciprocal saved endpoint pairs | 288, maximum separation 0 ft |
| Distinct native room GUIDs and exact solids | 2 each |
| Existing supplemental GrossVolume review values corroborated | 12/12 |
| Maximum source ↔ existing review volume delta | 4.2633e-14 m³ |
| Related reference typed standard GrossVolume and independent actual unvoided horizontal reference prism geometry | 12/12 |
| Maximum source ↔ export volume delta | 5.6844e-14 m³ |
| Maximum separately typed reference GrossVolume ↔ NetVolume difference | 1.4211e-14 m³ |
| Maximum serialized prior held Height / GrossFloorArea / NetFloorArea / NetVolume delta from source | 5.0e-7 SI |
| Actual M52 recovery-on CLI replays | 6 |
| Exact IFC, diagnostics, takeoff, color artifact hash comparisons | 24/24 |
| New standard IFC GrossVolume leaves | **0** |

The actual generated and related reference `IfcSpace` occurrence GUIDs match
exactly across every selected native owner. All 12 reference GrossVolume
leaves are positive dimensional `IfcQuantityVolume` in the exact occurrence
`Qto_SpaceBaseQuantities` with independently resolved SI unit. IFC reference
geometry is a measured unvoided extrusion; no volume-from-AABB inference.
Both existing standard values and review evidence remain unchanged. The
standalone synthetic 3×4×5 foot cuboid certificate passes; 20 independent
adverse mutations (owner mismatch, wrong channel/status, missing source faces,
invalid height/frame, missing/duplicated face/edge/solid, wrong face-corner
coordinates, etc.) are refused. This proof does not establish all room
source coverage or the semantics of GrossVolume for irregular rooms or
future exporter settings.

## Local reproduction

Use the pinned Apache-2.0 ZIP (never commit archive/model data) and extract
only its six `12_Rooms...` to `17_Rooms...` pairs. Verify exact current
M52 normal executable SHA-256
`4e579c389fb4691caa7517583ad0694070913fd1f660c6b771f7292a5d18e8b9`.
Run recovery in deterministic mode twice, using the canonical output file
names:

```sh
SOURCE_DATE_EPOCH=0 rvt-ifc MODEL.rvt -o CASE/model.ifc --mode geometry \
  --recover-quantities --diagnostics CASE/diag.json --element-provenance \
  --export-decisions --takeoff-report CASE/takeoff.json --color-report CASE/color.json
```

Put the first conversions in BASELINES/<author-name>-on and the repeat in
REPLAY/<author-name>. Build `probe_room_faces.rs` against the existing
pinned M49 `unstable-research` Rust source (M52 changed only the takeoff
schema/checklist and Python consumers; native parser source unchanged),
with the same pinned toolchain/lock. Select only the explicit current
room IDs from each corresponding local M52 takeoff and run:

```sh
probe_room_faces MODEL.rvt <these two selected native room IDs> \
  > PROBE/<author-name>.faces.local.jsonl \
  2> PROBE/<author-name>.summary.local.json
python -m unittest -v test_certificate.py
python audit_room_revision.py --archive R2025_Models.zip --models MODELS \
  --probe PROBE --baselines BASELINES --replay REPLAY \
  --bimcollect REPO/bimcollect > RESULTS.json
```

The probe's stdout/stderr contain local native model data, including IDs
and geometry; **never publish those outputs**. Publish only this report,
standalone source and certificate tests and the aggregate RESULTS.json.
The audit rechecks the ZIP/member pins, independent source-route counts,
candidate/reference/native exact GUID domains, actual artifact parity and
typed reference measurements, and rejects positive exact-revision claims
for this specific cohort when the observed mismatch persists.

For standard promotion, obtain witnessed exact saved-version IFC4 exports
with both metadata components matching, record exporter, phase, preset and
base-quantity setting, then add genuinely diverse Revit 2025+ positive and
negative native room geometries. The related source/IFC values here are
useful evidence for existing review-only functionality, not readiness.
