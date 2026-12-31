# M28 — Room GrossVolume qualification: hold release

**Decision:** keep the existing M24 converter runtime and standard IFC quantity
behavior unchanged. M28 remains a review-only research candidate, not a
production promotion. Existing supplemental prism-volume evidence remains
available for review.

## Independent source and paired-reference result

The experimental calculation restricts the Revit 2024 room to the exact current
native graphical owner and a reciprocal, unvoided rectangular shell. It also
requires the existing strict prewriter rectangular-profile, height and net
volume checks. The calculation establishes physical prism volume, not the
semantics of an arbitrary native IFC exporter configuration.

Two public Nordic architectural RVT/reference IFC pairs yielded 22
source-qualified rooms; the independent prewriter strict orthogonality guard
refused two of them. No tolerance was relaxed. The final actual IFC comparison
of the experimental converter found:

| Check | Result |
| --- | ---: |
| Added typed `Qto_SpaceBaseQuantities.GrossVolume` leaves | 20 (13 housing, 7 office) |
| Reference-omitted controls unchanged | 34 |
| Other reference-positive controls unchanged | 63 |
| Existing IFC entity fingerprints preserved | 814,048 |
| Root GUID and class pairs preserved | 241,441 |
| Directed world geometry triangles compared | 240, exact |
| Existing standard quantity fields / metadata | exact |
| Diagnostics and colors | byte-identical |
| Recovery-off output hashes | 8 / 8 exact |
| Maximum typed comparison error | 4.71e-7 m³ |
| Maximum measured-source to reference volume error | 1.20e-12 m³ |

Both pairs have matching native version GUID and history evidence, but save
counters differ by one; identical saved transactions are not certified.
These are pair-specific reference comparisons, not arbitrary-model
qualification.

## Historical holdout found an unsafe promotion

The broader M24 historical feature regression passed its first 23 cases
(92 exact artifact hashes) and all 12 malformed-input refusals. The next
Autodesk 2024 architectural holdout unexpectedly promoted 28 source-derived
room volumes. The only independently matched reference available is an
older Revit 2021 IFC2X3 export with no typed occurrence quantities. Those
28 values cannot be verified as standard IFC GrossVolume.

The mismatch was isolated: 17,754 existing occurrence quantity fields,
5,519 quantity associations, and 295,933 normalized prior IFC entities
were unchanged; only the 28 exclusive new quantity leaves and corresponding
takeoff entries changed. Diagnostics and colors were byte-identical.
The historical gate stopped, leaving four positive cases and 22 research
refusal controls unexecuted. It is not a completed release-regression pass.

Current native version, geometry and identity proof alone do not establish
the independent GrossVolume quantity or exporter settings. No header/model
identity shortcut, relaxed tolerance, or broad admission flag is warranted.

## Qualification workflow

1. Obtain the exact RVT and trusted matching native IFC4 export with base
   quantities enabled; record the witnessed revision, phase and export preset.
2. Compare a baseline and isolated experimental output on the exact same
   consumed RVT bytes and conversion settings. Match unique native room
   identity and the independently typed occurrence quantity with explicit
   unit conversion.
3. Require every new quantity to be verified, with unchanged existing
   quantities, identifiers, geometry, property/relationship graph, diagnostics
   and colors; fail the entire candidate for any unqualified addition.
4. Bind the review result to those exact artifact bytes. It is not approval
   for later saves or other models. Keep the production workflow on the
   incumbent fallback until the wider acceptance gates and actual test-host/
   viewer qualification pass.

No runtime change, reference dataset, detailed owner manifest or
production deployment is included in this milestone.
