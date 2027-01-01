# M52 — source-proven curtain-wall arc lengths, exact revision qualification refused

**Decision: do not promote the experimental standard quantity producer.**
The `Qto_CurtainWallQuantities.Length` target is a genuine [IFC4 standard
quantity](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcsharedbldgelements/qset/qto_curtainwallquantities.htm):
it describes the curtain wall's centreline length. The current native arc
proves that source measurement without needing an IFC representation,
bounding box, chord approximation or reference value. But this project's
release criterion requires independently documented matching saved revision.
The exact public reference fails that criterion. The normal converter and
standard quantity writer are unchanged by this research publication.

## Independent reference qualification correction

The licensed Villa Savoye source/reference/report files were restored byte
exactly from `bimcollect/benchmark-results/VILLA-SAVOYE-DISCOVERY.json` (public
publisher commit 19adc62833a8a27da763004dbc3db0db5bb3c624, CC-BY-4.0).
The publisher's final report describes saving the native project and exporting
IFC4 during the final modeling run. The Autodesk IFC header identifies Revit
26.5.0.55 and DesignTransferView_V1.0. Earlier M22 work corroborated the release
and five saves but did not independently match the exact VersionGUID. This
research resolves that uncertainty negatively:

| Exact pinned pair checks | Result |
|---|---|
| Reference ContentGUID equals native first History member's content GUID at offset 22 | Yes |
| Native document increments and central version count equal reference NumberOfSaves | Yes, all 5 |
| Reference VersionGUID equals native BasicFileInfo Unique Document GUID | **No** |
| Reference VersionGUID found in validated first native History gzip member | **No** |
| Native BasicFileInfo Unique Document GUID found in that History member | Yes |

`verify_pair_metadata.py` reads native BasicFileInfo and Global/History using
independent `olefile==0.47`. Both raw CFB streams were separately read through
the exact M49 Rust native reader and agreed byte-for-byte with the independent
CFB library. The History gzip first member is bounded and independently
validated through the end/CRC by decompression. BasicFileInfo text is checked
at both UTF-16LE byte alignments with unique values for each named field.
The independent wheel was downloaded from the official package release and
verified against its published SHA-256
`543c7da2a7adadf21214938bb79c83ea12b473a4b6ee4ad4bf854e7715e13d1f`.
Only aggregate boolean checks and source stream hashes are published in
`METADATA-RESULTS.json`, not actual GUIDs or native metadata text.

This establishes matching content identity and save counter but a **distinct
version identifier**. It does not prove that physical geometry changed or
identify why the reference exporter produced a different identifier. It does
mean the exact saved revision/phase/export setup required by production
quantity qualification is not independently established. Do not treat equal
content GUID, equal save counters, common element IDs or matching values as a
substitute for that requirement.

## Source-only analytic measurement

The bounded exact Revit 2026 native probe (`probe.rs`) read 15/15 requested
current channel-102 records as complete bounded graphs, no unknown/unsupported
records, alternate routes, missing owners, or unread partitions; maximum
observed graph 3,098 values and 54 objects. Each of the two matching curtain
wall owners has the native ArcWall root's actual curve-driver pointer followed
to one VWallDriver and its explicit GArc pointer; no arbitrary same-class
curve selection. The native curved curtain-grid driver and linked CurtainGrid
provide a source-class witness, and zero location offset plus measured key
reference give the centreline convention. The saved frame is horizontal and
orthonormal, radius finite and positive, the active angle interval ordered and
less than a whole turn. The independent source certificate computes exactly
`radius * (end_radians - start_radians)` in saved feet, then converts once to
SI. No mesh, IFC data or fitted reference measurement enters the certificate.

Actual comparisons (source-only proof first, separate IFC comparison using
exact unique occurrence GUID, Tag, `IfcCurtainWall`, typed occurrence quantity
set/name/unit, no inherited type quantities):

- 2/2 source-supported measurements agree exactly with both independent typed
  reference Length values after explicit length-unit conversion.
- 13/13 actual negative owners are refused by the curtain-specific certificate:
  8 ordinary basic arc walls and 5 straight ordinary walls.
- For 2 of those 8 ordinary arcs, the raw native location-arc length differs
  from the reference Length by over 1 micrometre (maximum 1.028251 mm). This is
  why ordinary wall join-trimmed conventions must remain separate.
- Four independent synthetic test groups passed (24 individual adverse
  modifications/inputs refused); altered owner, pointer, offset/key reference,
  class, frame, nonfinite/invalid arc domain and duplicate source controls.

The actual reference comparisons are cross-version-identifier evidence, not
exact same-save acceptance, regardless of the precise numeric matches.

## Isolated writer experiment — not promoted

An experimental local opt-in `--recover-quantities` candidate emitted exactly
two new standardized Length leaves. Full ordinary Villa IFC/diagnostics/
takeoff/colors bytes were unchanged. In the opt-in experiment, all 16,484
existing STEP entity semantic graph fingerprints, 271 actual product
identities, 738 dimensional quantity values, 85 prior recovery entries, and 48
supplemental native reviews were unchanged. Only six new STEP entities were
added (two typed length leaves, two quantity sets, two assignment links).
Diagnostics changed solely by the legitimate model entity total +2; colors
were byte-identical. The maximum IFC six-decimal writer error was
3.59832e-7 m (0.000360 mm). This would take the selected curtain-wall profile
from 4/6 to 6/6, but it has **not been promoted**.

17 other actual conversion cases across public 2024/2025/2026 fixtures
covered 68 byte-exact IFC/diagnostics/takeoff/colors hashes. An actual no-base-
quantities control preserved three artifacts (takeoff is explicitly
incompatible with no-base mode); three invalid option pairs were refused by
both CLIs without output artifacts. These regression results qualify neither
matching-revision evidence nor the experimental standard quantity submission.
The isolated Rust candidate and binary are intentionally not published as a
production/runnable change. The proof files are stand-alone research only.

## Reproduction (local, licensed fixture only)

1. Restore the exact public pinned RVT, IFC and publisher report; independently
   verify SHA-256/size against the discovery manifest. Run `python
   verify_pair_metadata.py <RVT> <reference-IFC>` with `olefile==0.47` to
   reproduce the aggregate negative revision qualification.
2. Build the exact M49 source runtime (M50/M51 did not change that runtime).
   With `SOURCE_DATE_EPOCH=0`, use actual CLI `--recover-quantities
   --takeoff-report takeoff.json --diagnostics diagnostics.json
   --element-provenance --export-decisions --color-report colors.json`.
3. Locate the two missing curtain-wall Length targets, the eight ordinary
   `partition_wall_arc` source controls, and the five lowest positive numeric
   native-ID ordinary join-trimmed walls with missing estimating fields.
   Build `probe.rs` against the matching `unstable-research` native library.
   Run the compiled probe on those explicitly selected IDs. Its stdout
   contains raw source graphs/coordinates/IDs, its stderr source summary;
   keep **both** local and access-controlled, do not publish either.
4. Run `python -m unittest -v test_arc_certificate.py` in this research
   directory. Run `python reproduce_local.py <repo/bimcollect>
   <reference-ifc> <actual-M49-recovered-ifc> <source.local.jsonl>
   <source-summary.local.json>` with the pinned IfcOpenShell validation
   environment. This emits only aggregate proof/refusal counts and maximum
   deviations; the source certificate never reads IFC.
5. Obtain a genuinely matching native reference export and signed/trusted
   witnessed revision, phase, base-quantities setting and export preset before
   new standard IFC quantity admission. Until then the safe next integration
   is a separately tested review-only takeoff alternative using the strict
   own-native arc measurement and `review_required=true`, not a `Proposal`
   to the IFC writer. The existing standard Qto should stay missing;
   candidate values must not silently enter production coverage or estimating
   totals. That future optional review path has not been implemented here.
