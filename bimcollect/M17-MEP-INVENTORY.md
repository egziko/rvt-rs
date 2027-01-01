# M17 emitted MEP-body inventory

Use the read-only inventory to select actual missing/approximate geometry, not to
count rectangular sweeps as failures. The input is an IFC exported by the pinned
RVT-RS converter. No geometry, coordinates, source files, quantities, materials,
styles or IFC data are edited. A source-declared body is not proof of native
surface accuracy, completeness, volume validity or connectivity.

```sh
python bimcollect/audit_m17_mep_inventory.py model.ifc \
  --diagnostics diagnostics.json --takeoff takeoff.json
```

Use the same fixed-clock source inputs and conversion flags as M15/M16. The
diagnostics option expects `--export-decisions` to have been enabled. The
takeoff option accepts schema 3 or 4. Both are optional for an IFC-only inventory.
A nonzero CLI error means the sidecar identity or provenance cross-check
failed; do not treat that report as an acceptance gate.

## Occurrence scope

We start with emitted `IfcElement` occurrences, not types or `IfcDistributionPort`.
An element is selected if it is an `IfcDistributionElement`, or has an exact,
direct native MEP category label in `Other.Category` or native class in
`RvtElementRecordGeometry.RevitClass`. These explicit label allowlists are
from the pinned converter category/name mappings. Electrical/mechanical
equipment and some accessories may be exported as proxies; insulation
may be an `IfcCovering`. Broad generic/specialty equipment without
explicit MEP evidence is not presumed to be MEP. The IFC distribution
class and label bases are separately counted and can overlap.

An explicit physical assembly with MEP descendants is also selected where
it is an `IfcElementAssembly`, or has the converter's explicit part-drawn
source/refusal. The structural/spatial hierarchy is not traversed as an
assembly. Missing native owners, native omitted elements and unclassified
proxies are outside the emitted-occurrence denominator; this audit cannot
certify their export.

## Exact body observation and classification

Only direct `RepresentationIdentifier == "Body"` representations count.
The bounded item walk follows explicit `IfcMappedItem.MappingSource`
representations, not inferred spatial proximity. Cycles, broken map links,
empty representations and budget refusal are not resolved bodies. Leaf
item types, mapped/direct paths and swept profile types are measured per
occurrence. The utility does not tessellate, weld or validate source
surface fidelity.

The source label, ProfileResolved flag and SavedMeshRefusal are taken only
from a single direct well-typed property in `RvtElementRecordGeometry`.
A duplicate/malformed property is ambiguous; a lookalike name in an unrelated
user property set is not used.

The disjoint categories are:

- `record_box_body`: a valid emitted Body with one of the pinned converter's
  four explicit record/turned/oriented/beam box sources, and no resolved
  profile (false flag or explicit non-assembly mesh refusal).
- `explicit_ifc_box_body`: a Body actually includes an IfcBoundingBox item
  after following mapped representations. A separate non-Body Box
  representation is not a failure.
- `box_partial_profile`: box label with explicitly resolved profile;
  report separately rather than treating this as an unrefined box.
- `box_profile_unverified`: box label without a resolved flag or explicit
  refusal; hold separately.
- `assembly_parts_drawn`: explicit part-drawn claim and an actual aggregate
  descendant with represented Body; separate parent instead of counting it
  as another missing independently drawn shape. This proves that some parts
  are represented, not that all children or the whole native shape are
  accurate. The report records whether such parents have their own Body.
- `box_assembly_unverified` / `assembly_claim_unverified`: the claimed
  assembly lacks a represented descendant; do not silently subtract it.
- `missing_body` / `invalid_or_empty_body`: absent Body or unresolved
  Body item graph, distinct from a record box.
- `source_declared_shape`: valid emitted Body with explicit known
  saved-graphics, family extrusion/revolution, native pipe-axis, native
  duct-line source label. This is a
  provenance classification, not a guarantee of shape completeness.
- \`review_only_shape\`: explicit research-review native faceted export; never
  included in source-declared positive/control sample selections.
- `unclassified_body_source`: present Body without a known explicit source.

`actual_box_fallback_candidates` is the sum of the first two categories
only. An apparently complete rectangular extrusion does not prove fallback.
The separate assembly and unresolved counts are intentionally not added
to this denominator.

## Identity and privacy

Where the versioned takeoff contains a row, match by unique IFC GUID and
require class, Tag (where present), BodySource and record-box flag parity.
A missing takeoff row is not an error because the estimating-profile
classes are narrower than all MEP. The takeoff box flag measures the source
label, not a geometric missing-shape verdict: resolved-profile or
assembly cases may still carry that label.

Diagnostics body-decision evidence is joined by unique IFC occurrence Tag
and exact class; the exporter decision log is bounded and may drop
entries. Absence from the diagnostics sample is not evidence that no
refusal happened. The direct refusal property is the primary evidence.

The default report contains aggregate class/source/refusal/shape counts
and SHA-256 pins for the input artifacts. For local investigation only use
`--sample-limit N` (at most 1,000 rows per state) to include direct
candidate/control IFC identifiers, family/type labels and source evidence.
Do not publish the resulting identity rows for private models. Keep raw
reference IFC, RVT, diagnostics and native connector reports local.
This audit does not assign standard Qto or establish native port positions.

Run the IFC in-memory synthetic controls with:

```sh
python -m unittest discover -s bimcollect -p test_audit_m17_mep_inventory.py
```

19 tests include source-label spoofing/duplicates, box profile scope,
mapped shared representation, cycle/budget refusal, assembly parts evidence
and unresolved claims, proxy/insulation scope, sidecar identity and
bounded-log joins. Public fixture measurement is recorded in the pinned
aggregate.

## Public results: seven actual default conversions

The M16 default binary was reproduced exactly. Every converted IFC,
diagnostics, takeoff and color report hash matches the prior M15/M16
public manifest (28 artifact hashes). The public aggregate records
the identity pin for each source and generated result, the same
four source/sidecar provenance checks, and independently selected
body representations.

| Public fixture | Selected MEP occurrences | Source-declared shapes | Genuine record box candidates |
|---|---:|---:|---:|
| RE1 Mechanical | 74 | 74 | 0 |
| RE1 Plumbing | 123 | 123 | 0 |
| RE1 Architecture | 7 | 7 | 0 |
| RE1 Electrical | 49 | 47 | 2 |
| Nordic Office | 370 | 316 | 54 |
| Nordic Housing | 102 | 73 | 29 |
| Autodesk MEP 2023 | 4,131 | 4,129 | 2 |
| **Total** | **4,856** | **4,769** | **87** |

No selected occurrences in these fixtures are classified as a verified
assembly container, absent/invalid Body, unverified/refined-profile box,
review-only shape, or unclassified source. Those categories remain distinct
in the generic utility. Office contains 40 missing/nonunique Tag rows; they
do not establish exact diagnostic Tag identity. No source/sidecar identity
errors were found. A reported shape is not certified native-accurate.

All 87 fallback occurrences have an exact positive, unique emitted
`Other.Type Id` property; grouping by these **model-local native type
identities** gives 12 groups. The aggregate contains only public family/type
labels and counts, no native type IDs or per-occurrence geometry.
Labels do not prove type identity across different files.

| Public fixture | Native type group (public label) | Occurrences | Refusal |
|---|---|---:|---|
| Office | IDO Glow washbasin / PA-4 | 19 | malformed ruled-surface edge |
| Office | Sense_Public_allas / PA-3.LE | 15 | disconnected trim + Hermite |
| Office | Shower_columns / SU-1 | 10 | open/crossing trim + Hermite |
| Office | Pesuallas / PA-2 | 8 | unsupported Hermite only |
| Office | 76115-01 / WC-2 | 2 | unsupported faceted topology |
| Housing | Suihku 1 / SU-1 | 11 | open/crossing trim + Hermite |
| Housing | Allas / PA-1 | 7 | unsupported Hermite only |
| Housing | seinäwc-istuin / WC-2 | 6 | unsupported GNurbSpline profile |
| Housing | Allas LE / PA-2.LE | 5 | disconnected/open trim + Hermite |
| RE1 Electrical | 260900-BAS / Default | 1 | malformed ruled edge + GNurbSpline |
| RE1 Electrical | 284621-FirePanel / Default | 1 | unsupported GNurbSpline |
| Autodesk 2023 | M_Urinal - Wall Hung / 20 mm Flush Valve | 2 | collapsed ruled profile outside measured duct fittings |

The two Office WC occurrences are the same existing M11 target pair with
the native faceted topology refusal, not a new family. The next isolated
high-impact candidate class is Hermite-only failure on 15 sink occurrences
across two model-local types; 41 additional Hermite cases also carry native
trim/loop failures and must not be promised by a Hermite-only change. The
19 malformed ruled-edge washbasin occurrences are another distinct native
type. RE1 Mechanical/Plumbing are source-declared controls, not newly
invented approximate candidates or same-save quantity oracles.

## Native reference availability for the next Office family pass

The pinned public Office native IFC4 reference (SHA-256
`b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382`,
83,761,311 bytes) contains an exact GUID, Tag and IFC class match for **all
54** of the generated Office fallback sanitary-terminal occurrences. The
reference Body item-only map walk resolves for all 54. The native header
identifies Revit 24.0.5.432 and project-base-point coordinates oriented in
true north. No coordinate-frame or shape alignment was accepted from
this identity check.

| Office fallback group | Exact reference identities / resolved Body item graphs | Reference Body leaf classes |
|---|---:|---|
| IDO Glow washbasin PA-4 | 19 / 19 | PolygonalFaceSet |
| Sense_Public_allas PA-3.LE | 15 / 15 | PolygonalFaceSet |
| Shower_columns SU-1 | 10 / 10 | PolygonalFaceSet, TriangulatedFaceSet |
| Pesuallas PA-2 | 8 / 8 | PolygonalFaceSet, TriangulatedFaceSet |
| 76115-01 WC-2 | 2 / 2 | PolygonalFaceSet |

To repeat this presence-only check, run the inventory with a local sample
limit larger than the known fallback count; select only the true record
box candidate samples. Resolve each candidate's exact IFC GlobalId in
the pinned reference file, verify its Tag and exact class, then apply
`representation_observation` and `has_resolved_body` to that reference
occurrence. Do not use names or nearest points to invent a match. The
aggregate groups by public family/type labels and reports no raw per-element
identities or geometry. This confirms that the 19 ruled washbasins and
the 8 Hermite-only Office sinks have corresponding native reference bodies
available without soliciting more private exports; it does not establish
their reference surface, placement, manifoldness or quantities.

## Actual explicit two-occurrence WC review coverage delta

On the final M17 isolated review build, independently reinventorying the
actual Office off/on IFCs with the same non-recovery flags found the same
370 selected MEP occurrences. Off had 54 record boxes and 316 source-declared
shapes; on had 52 record boxes, two explicitly review-only shapes and
the same 316 source-declared shapes. The two existing public WC target
occurrences match their exact pre-existing GUIDs, Tags and IFC classes
and now have resolved Body item graphs, explicit review-only source labels
and no SavedMeshRefusal. All other refusal counts remain unchanged and the
five initial exact model-local type groups reduce to four fallback groups.
Both inventories have no identity/provenance error and the same 40
missing/nonunique Tag warnings.

The separate [review inventory delta](benchmark-results/M17-MEP-INVENTORY-REVIEW-DELTA.json)
pins all four off/on artifacts. The review-only shapes are deliberately not
counted as source-declared complete controls or native-accurate shapes.
Quantity, material and shape semantics are validated separately by the
explicit mixed-faceted review laboratory gates; the inventory alone
cannot certify them or generalize this exact two-occurrence experiment.
