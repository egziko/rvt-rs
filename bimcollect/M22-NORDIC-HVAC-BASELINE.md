# M22: first Nordic HVAC Housing Concrete public discipline baseline

**Status: conversion and bounded internal checks passed, not production qualification.**
The reference is a MagiCAD/BSProLib IFC export, not a native Autodesk Revit
quantity or connectivity oracle. The official names match the design stage,
but exact native revision equality and reference native owner identity are
not established. This is a first untouched MEP holdout, not a correction
acceptance test or basis for adding a production source allowlist.

## Exact inputs

Official Nordic Sustainable Construction data, CC BY-SA 4.0, [HVAC.zip](https://www.nordicsustainableconstruction.com/Media/638596535832776143/HVAC.zip).
The two selected archive members were fetched by bounded HTTP range, CRC
and byte hashes already recorded in `NORDIC-HVAC-HOUSING-CONCRETE-PINS.json`;
raw model bytes are not committed. Source BasicFileInfo Revit 2024 build
20231029_1515(x64), save increments 2. Vendor IFC4 BSProLib 2023.7.0.17.

| Source | Bytes | SHA256 |
|---|---:|---|
| `HVAC/MAGICAD-FOR-REVIT/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt` | 89,026,560 | `7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba` |
| `HVAC/IFC/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.ifc` | 95,939,873 | `25f3f21240fbe3c4ed7b2cc90d5072fd81d0535f1bbed911ca653d7d92d88c46` |

M21 final normal non-feature GNU binary SHA256
`0976be67ce3009a6a776f114096aaa801b5ea0bf86c5f27b1a60e5075a0bf323`.
No `unstable-research` or selected review mode. One actual ordinary
conversion, fixed epoch 946684800, 180s wall limit, 5.5 GiB address-space
limit, 1 GiB per-file cap. Exit 0 in 37.344s shared wall, 34.876 user and
6.166 system CPU seconds, 1,520,868 KiB peak RSS, all four output artifacts.
These are shared development machine baseline timings, not a performance
benchmark or real deployment service level.

## Model and geometry observations

The exported IFC4 includes 7,211 nonopening element/space occurrences, all
with unique 22-character GlobalIds and declared Body. The reference likewise
contains 7,211 unique nonopening occurrences. **Exact GlobalId intersection
is zero.** Both exporters provide 7,211 nonempty unique numeric Tags, and
their sets overlap exactly. No independently verified reference native
ElementId owner field/exporter semantics is established; this Tag overlap
is strictly an unqualified namespace-bridge observation, not used for
geometry, quantity or exact class comparison. No GUID omission or
same-save native completeness claim follows.

Counts agree on pipe segments (2,132 each), duct segments (701), coverings
(1,363), and air terminals (110). Other classes differ. E.g. candidate
uses IFCVALVE 370 vs reference 219, candidate generic IFCFLOWTERMINAL 87
vs reference 50 sanitary and 37 waste terminals. These aggregates point
to possible taxonomy differences, **not individual misclassification
proof**. Source-specific ownership and intended buildingSMART class must
be established before any mapping changes.

Candidate explicit BodySource and diagnostics independently identify
91 record-box approximations (1.26% of 7,211):

| Candidate IFC class | Boxes | Native decoder reason |
|---|---:|---|
| IFCVALVE | 86 of 370 | 71 partial triangulated area mismatch; 15 disconnected UV boundary |
| IFCCOVERING | 4 of 1,363 | collapsed ruled profile outside measured duct fittings |
| IFCFLOWTERMINAL | 1 of 87 | collapsed ruled profile outside measured duct fittings |

No exact GUID/class pairs exist, so there are no independently aligned
world-space AABB comparisons against the reference. A separate
deterministic candidate-only kernel smoke sampled 128 of 7,211
occurrences round-robin across all nine IFC classes using sorted GUID
digests. 128/128 had finite nonempty tessellation, including five
explicit boxes; no failure in this bounded sample. This proves reader
smoke only, not accurate native surfaces, closed volumes, placement
accuracy or universal kernel readability.

## Candidate quantity and connectivity observations

The reference has **zero IfcElementQuantity** and no explicit port/port
connections. The candidate emits 2,908 quantity sets. Reported estimating
profile coverage is 7,172/8,733 fields (82.13%); 1,561 fields absent,
including all 1,363 coverings' expected gross-area fields and 198 proxy
volume fields. Every reported pipe and duct expected field is present.
All 7,245 explicit reported dimensional values—including the 73
non-profile recovered proxy NetSurfaceArea fields—independently agree
with their typed standard IFC Qto and SI values within the writer's
serialization tolerance. This confirms sidecar consistency only, not
native quantity value correctness.

Candidate IFC contains 11,925 unique distribution ports, each with one
nested owner; 5,925 links with valid distinct endpoints, no duplicate
endpoint pairs/self loops/same-owner links/invalid or unowned endpoints.
Exactly 11,850 ports have degree one and 75 degree zero. Degree zero
can mean intentional open endpoints; the vendor reference contains no
explicit port relations, hence no native connectivity correctness,
system completeness or authored network truth is claimed. Both models
declare eight building storeys and 43 distribution systems.

## Reproduction and next priorities

The actual run used the same fixed argv and resource bounds now recorded
in `run_m22_nordic_hvac.py` (the reproduction script was extracted from
the measured invocation; no duplicate conversion was performed).
Use the locked local Python/IfcOpenShell environment and a fresh local
output directory, then the independent aggregate audit:

```sh
python bimcollect/run_m22_nordic_hvac.py /path/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt /path/m21-production-v2 /fresh/local/output
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=bimcollect \
  timeout 180s python bimcollect/audit_m22_nordic_hvac.py /path/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt /path/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.ifc /fresh/local/output /path/m21-production-v2 M22-NORDIC-HVAC-BASELINE-PUBLIC-RESULTS.json
```

The audit's optional cross-model geometry path uses exact unique
GlobalId plus class only, deterministic bounded sample and world-space
SI AABBs without fit/registration; the pinned pair yields none.
Only keep the reproducible scripts, this doc and sanitized aggregate;
model inputs/outputs, raw sidecars, logs and GUID samples stay local.

Next M23 MEP priorities:
1. Independently verify that the vendor numeric Tag is each same native
   owner (raw owner census, native format/export semantics and source
   placement corroboration) before extending the oracle. Preserve
   exporter-specific GUID risks, no fuzzy or proximity identity fitting.
2. Repair valve native trim/face geometry, starting with 71 area mismatch
   and 15 disconnected UV cases, not broad tolerances.
3. Recover covering gross surface area (1,363 missing) only from measured
   native geometry/quantity and independent evidence; respect insulation
   layer/shape semantics. Do not infer it just from another vendor.
4. Extend MEP subtype mapping via exact current native family/parameter
   source evidence, then native IFC or controlled same-save API
   reference qualification for quantity and connectivity; candidate
   graph structural self-consistency remains a separate metric.
