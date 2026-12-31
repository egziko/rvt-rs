# Additional public RVT–IFC reference candidates (2026-12-31)

These are new candidates beyond the checked M20 manifests. Keep raw RVTs,
IFCs, local diagnostic/geometry reports and full archive contents out of the
public fork. Record only provenance, pinned public member hashes, unchanged
or changed aggregate counts, and explicit qualification limits. None of the
findings below approves a production route or independently proves the source
is a complete, accurate engineered building.

## A — Native Revit reference: Villa Savoye (Revit 2026)

**Priority:** independent small architecture/structural-category holdout,
especially custom round columns, ramps, stairs, mullions, curved walls, rooms,
and explicit quantity semantics. The publisher explicitly describes their
same final modelling/export run. The model was AI-authored and intentionally
simplified, so it is not a realistic MEP model or a general structural-design
validation project.

- Source: [Strategie Digitali, Villa Savoye BIMCraft vs Revit](https://github.com/Strategie-Digitali/villa-savoye-bimcraft-vs-revit), exact commit `19adc62833a8a27da763004dbc3db0db5bb3c624`.
- Licence: [publisher's LICENSE](https://github.com/Strategie-Digitali/villa-savoye-bimcraft-vs-revit/blob/19adc62833a8a27da763004dbc3db0db5bb3c624/LICENSE) CC BY 4.0 for models and IFC; credit Strategie Digitali. Reference geometry derived from a separately credited FreeCAD model; do not redistribute embedded libraries/models absent separate permission. Fetch for local validation only.
- Both full small model bytes and git blob checksums verified. The following pins can be added to a fork-specific validation manifest (not the upstream sealed holdout list):

| Member | Bytes | SHA256 |
|---|---:|---|
| [VillaSavoye.rvt](https://raw.githubusercontent.com/Strategie-Digitali/villa-savoye-bimcraft-vs-revit/19adc62833a8a27da763004dbc3db0db5bb3c624/revit/VillaSavoye.rvt) | 7,479,296 | `a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078` |
| [VillaSavoye_Revit.ifc](https://raw.githubusercontent.com/Strategie-Digitali/villa-savoye-bimcraft-vs-revit/19adc62833a8a27da763004dbc3db0db5bb3c624/revit/VillaSavoye_Revit.ifc) | 1,796,858 | `09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5` |

The RVT BasicFileInfo says Format 2026, build 20260731_1210(x64), save
increments 5. IFC header says Autodesk Revit 26.5.0.55, IFC4 Design Transfer
View 1.0, NumberOfSaves 5. Publisher's [final report](https://github.com/Strategie-Digitali/villa-savoye-bimcraft-vs-revit/blob/19adc62833a8a27da763004dbc3db0db5bb3c624/revit/final_report.md) describes native saved file and IFC export. Thus release, count-of-saves and publisher provenance agree; no independent identity proof of the exact VersionGUID. Reference has 289 IfcElement including 35 openings, 17 spaces, 5 storeys, 1,404 dimensional quantities (including openings). Repeated occurrence Tag values require a duplicate-safe oracle.

### First measured holdout: M21 v2 (feature-capable binary, ordinary flags)

Binary SHA256 `eca8794c4003ca7422f9b9fd6ae88bc565d0c6054ee3ad964191ad878b18fedd`.
No special/selected review flags. Exact run:

```sh
# In fresh isolated output directory; set absolute source/candidate paths.
SOURCE_DATE_EPOCH=946684800 /path/m21-final-v2 /path/VillaSavoye.rvt \
  -o model.ifc --mode geometry --revit-property-sets \
  --diagnostics diagnostics.json --takeoff-report takeoff.json \
  --color-report colors.json --element-provenance --export-decisions --recover-quantities
PYTHONPATH=/path/checkout/bimcollect /path/venv/bin/python audit_villa_savoye.py \
  /path/VillaSavoye.rvt /path/VillaSavoye_Revit.ifc /path/output /path/m21-final-v2 \
  M22-VILLA-SAVOYE-PUBLIC-RESULTS.json
```

Conversion exited 0, shared machine wall 1.829 s, not a benchmark. Independent non-feature `m21-production-v2` build SHA256 `0976be67ce3009a6a776f114096aaa801b5ea0bf86c5f27b1a60e5075a0bf323` ran the identical ordinary flags/epoch and preserved all four output artifacts byte-for-byte. Verify by adding `--production-bin /path/m21-production-v2 --production-dir /path/production-output` to the auditor.
The actual output IFC and all sidecars are pinned in the aggregate. Results:

- Exact unique nonopening-product/space GUIDs: **271/271**, class matches 267/271. Four ramp flights wrongly classified as slabs (authored custom foundation-category solids). On class-matched elements, 250 nonempty tags agree, 17 spaces have no Tag in either model. No Tag fallback. Openings separately show 35 reference vs 30 candidate, only 2 identical opening GUIDs; opening identity/decomposition not established.
- Candidate profile 720/1081 (66.60%) positive fields, 361 missing, 18 missing fields have review alternatives. All 720 sidecar values match typed IFC units and values. Full reference includes 1,304 dimensional instance Qto values on the nonopenings/spaces; class-matched 1,280, class-mismatch 24. Raw conventional strict 1%/1e-5 SI comparison: 658/720 comparable within tolerance, 62 outside, 560 unmatched/missing candidate fields among same-class identities; 24 extra ref fields associated with class mismatches. Core raw comparison 658/1,027 reference expected/available fields within tolerance; 299 same-class missing, 8 class-mismatch fields. Zero unsupported units silently counted as success.
- **All 62 raw conventional Qto disagreements are the recovered MULLION CrossSectionArea field.** Separate existing strict reference geometry oracle finds all 62 actual perpendicular extrusion profile areas match candidate recovery to maximum 2.73219e-16 m² absolute. Native Revit reference Qto/own-profile ratio is 4.30–83.67. This is evidence of a narrow additional exporter-defect cohort for Revit 26.5.0.55; no blanket tolerance or exclusion is applied by this audit. Of 67 recovery rows, 5 wall-footprint values match native Qto directly and 62 match independent reference geometry. Keep both conventional and geometric evidence separate; this is not generic 2026 qualification.
- Direct world-space kernel AABBs, no registration/translation fit: 258 class-matched elements have both readable bodies, 256 bound differences ≤1 mm and all 258 ≤10 mm (maximum 1.01635 mm). One class-matched wall has a candidate Body/SweptSolid and no aggregate children, but its candidate kernel shape contains zero faces versus 28 reference triangles; eight have neither kernel body. Bounds are not a bidirectional surface, topology/closed-solid or volume proof. Diagnostics report 2 building-body approximations and 17 separate space-sidecar box flags; these cannot be combined into a claimed exact-geometry count. Candidate and reference have 102,072 and 50,300 tessellation triangles in both-readable class-matched shapes respectively; triangle count is not accuracy.

### Destructive opening cut: independently reproduced kernel failure

`audit_villa_wall_cut.py` checks all 40 exact-GUID walls. One candidate wall's
SweptSolid body yields **zero kernel triangles with opening subtraction**, while
the matching reference yields 28. Disabling opening subtraction yields 12
triangles on both walls, with gross world AABB coordinate difference
1.77636e-15 m (gross extents 2.963 × 0.2 × 3.25 m). Under that exact-GUID host
there is exactly one opening on each side, and their same nonempty Tag is unique
among openings in each IFC. The candidate opening spans 2.99 × 0.2 × 3.296736 m
and its AABB encompasses the gross wall AABB; reference opening spans 2.89 × 0.2
× 3.1 m and does not encompass it. Thus a candidate cut can erase an otherwise
numerically matching host. The source exact native trim/cut loop witness remains
missing: neither a presumed family bounding box nor an arbitrary shrink/skip rule
is a validated fix. The AABB containment result supports the diagnosis and the
kernel subtraction on/off proves the rendering defect, not an independent
closed-solid Boolean proof. Do not promote this scope or claim a correct opening.

```sh
python audit_villa_wall_cut.py candidate/model.ifc VillaSavoye_Revit.ifc \
  M22-VILLA-WALL-CUT-PUBLIC-RESULTS.json
# Pass --wall-cut-results M22-VILLA-WALL-CUT-PUBLIC-RESULTS.json to the main audit.
```

This holdout supports targeted new work on 2026 ramp/source class handling,
missing column/slab/space Qto, opening identity/body, plus independent
cross-release mullion exporter-defect qualification. Do not train and report
its original measurement as a fresh blind holdout for the same rule.

## B — Engineering geometry stress: Nordic BIM4LCA HVAC (Revit 2024)

**Priority:** higher for MEP shape/category coverage, lower for exact native
Qto or connectivity. Official [download page](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files) and [VTT record](https://cris.vtt.fi/en/publications/bim-files-to-download/) provide data under CC BY-SA 4.0, credit Nordic Innovation 2024 and design team. [Appendix C and D](https://pub.norden.org/us2024-439/appendix.html) identify corresponding models and MagiCAD for Revit 2024 with IFC4, and the wood-frame cases include sprinklers. Structural archive contains **Tekla**, not RVT; reject that as a Revit-native structural benchmark. Existing `bim4lca-measure.tsv` and `bim4lca-models.tsv` cover only architecture; the HVAC archive is new in the checked fork.

[HVAC.zip](https://www.nordicsustainableconstruction.com/Media/638596535832776143/HVAC.zip) (mirror `https://cdn2.gopublic.dk/socialboligstyrelsennordic/Media/638596535832776143/HVAC.zip`) verified as 869,825,296 bytes with `ETag: "1dd634f3a04ef90"` and exact HTTP Range support. Bounded 65,536-byte central-directory and 32,768-byte per-IFC compressed prefix probes verified eight corresponding named pairs: Housing/Office × Concrete/Timber × HVAC/ELE. Every IFC4 HVAC header says BSProLib 2023.7.0.17 (MagiCAD exporter, not Autodesk native Qto); every electrical header explicitly says edited by Simplebim 10.0 SR7 or 10.1. Never treat them as native Autodesk same-save truth. `NORDIC-HVAC-DISCOVERY.json` records paths, byte sizes, ZIP CRCs, and exact headers. Member SHA256 is not known for the other six pairs; their names/ETag/CRC are discovery metadata only, not a full pin.

Housing Concrete selected pair was fetched by exact ETag-conditioned member ranges, decompressing and verifying member length and ZIP CRC32, never downloading the whole archive. Full member SHA256:

| Member | Bytes | SHA256 | ZIP CRC32 |
|---|---:|---|---|
| `HVAC/MAGICAD-FOR-REVIT/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt` | 89,026,560 | `7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba` | `26e12394` |
| `HVAC/IFC/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.ifc` | 95,939,873 | `25f3f21240fbe3c4ed7b2cc90d5072fd81d0535f1bbed911ca653d7d92d88c46` | `52c25cb9` |

RVT bounded BasicFileInfo prefix says Format 2024, build 20231029_1515(x64),
increments 2. The native revision/export same-save equality remains unknown.
IFC streaming STEP declaration counts (not an IFC semantic validation):
2,132 pipe segments, 701 duct segments, 1,894 pipe fittings, 541 duct fittings,
50 sanitary terminals, 110 air terminals, 37 waste terminals, 219 valves, 15
flow meters. No IfcElementQuantity, IfcDistributionPort or IfcRelConnectsPorts
entities, so no evidence of standardized quantity or actual port connectivity
truth. This is a valuable MEP geometry fixture for shapes/classes/placements;
other MagiCAD property conventions can be compared separately, not promoted
as Revit native Qto. No conversion run yet. The archive contains eight public
schedules and specification files for engineering context, including domestic
water and ventilation schedules. Do not infer exact same-save from naming
or schedules.

Reproduce without a whole archive download:

```sh
python probe_nordic_hvac.py
python fetch_nordic_hvac_housing_concrete.py
```

The fetch refuses stale local files, incorrect range/ETag/CRC/count, unexpected
members or path mismatch. The selected member hash pins and archive metadata
are in `NORDIC-HVAC-HOUSING-CONCRETE-PINS.json`; full archive SHA256 is unknown
by design. If the publisher changes the archive, do not automatically accept
a new revision as the same holdout; re-evaluate and re-pin.

## Remaining native/private production validation

Other investigated public sources were not promoted: RWTH DigitalHub repo
contains IFC exports (repository tree contains zero RVTs); Schependomlaan
native design root is ArchiCAD; TUM anonymized GNI dataset is IFC-only;
2011 Duplex and OpeningDesign round-trip test materials are outside the
2019–2027 target and/or licensing/paired revision unknown. Official Autodesk
samples in existing corpus need matching native IFC exports and explicit
licence permission for redistribution, especially commercial use. Do not
confuse public access with redistribution rights.

The preferred release corpus still needs private authorized **same-save
RVT plus native Autodesk IFC4 outputs**, representative actual structural
members/rebar/foundations and MEP sanitary equipment, curved fittings,
rectangular/round ducts, pipe thickness/axis/length and system/port networks,
and multiple complex project sizes across Revit 2019–2027. Export each file
from the same saved revision with fixed schema/MVD, base quantities, source
coordinate basis, phase, view, unit and linked-file settings; retain native
API element IDs, instance/type properties, material/quantity source and
version identifiers; export both geometry and schedule/API oracle where a
reference IFC is known defective. Keep private model and reference files,
reports, and native paths only under approved storage/retention. BIMCollect
viewer and test-VPS still need actual hardware/worker end-to-end validation.
No automatic admission based on public examples alone.
