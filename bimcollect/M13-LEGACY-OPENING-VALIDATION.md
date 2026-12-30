# M13 legacy opening standard quantity validation

## Production scope: Revit 2022 only

Opt-in quantity recovery only, exact saved/layout Revit 2022, unique numeric
emitted door/window occurrence, missing Width/Height/Area triplet, current
model's Revit type identity = source native master. The native channel-102
current record graph must be complete, exact root-owned and pre-dedup:
occurrence holds no own built-in Width (-1001301) or Height (-1001300)
observations; each distinct same-family drawn symbol points to its master;
both master and drawn have exactly one nonreporting resolved FamilyParams
Double per built-in, with exact raw feet equality. No typed, unresolved,
projected, duplicate, reporting, partial, absent or contradictory source
observations accepted. Previously decoded native type parameters must
equal this raw evidence; decoded cut loop and already emitted IfcOverall
values must agree within 1e-9 m. Neither geometry-derived value substitutes
for the raw source. Area is never inferred or recovered by this lane.

Independently authored same-save 2022 house and office pairs from
hemanth1986/rvt-holdout-models b9499a43a9b7d20bdad6111babedc4affe47b095
are pinned in `research/m13-legacy-opening-models.tsv`. The actual M12
opt-in baseline had 15 and 14 totally missing opening triplets respectively.
Complete native source graph census proves both fields on all 29 instances,
and the reference IFC4 standard Qto agrees after declared quantity/project
unit normalization. The first compiled candidate and final narrowed binary's actual IFC and
takeoff both passed the independent oracle for 30 + 28 new fields and
15 + 14 sets.
All 29 native reference Areas differ from Width × Height, and remained
missing. These are the **58 standard quantities** approved for production.

## Revit 2020: research positive, production negative

The independent author-created RE-612 native Revit 2020 original save/export
pair is upstream c903cd1497a9c7021761f903f2ba8693403057e4 (Apache-2.0; no
stock sample copied). Actual M12 opt-in baseline had four totally missing
triplets. All four strict current native master/drawn witnesses, 8 nominal
dimensions, and 4 native IFC4 Areas matched exactly; the first compiled
research candidate passed the per-opening audit for all 12. This is **research
evidence only**, not a production policy for other 2020 files.

The additional pinned historical BIMSPEED Frigento 2020 same-save IFC4
reference has 56 door/window occurrences but zero IfcElementQuantity
instances across its whole model. The first candidate's generic 2020 rule
added Width, Height and Area on 37 occurrences (111 fields). None has an
explicit native standard Qto in that reference. This is absence of
verification, not numeric contradiction; the reference may have been
exported with quantity sets disabled. Occurrence IDs, raw source nominal
values and geometry corroboration are insufficient proof of standard Qto
semantics here. No source geometry triangle-count or fixture-specific
identity heuristic is substituted. The production 2020 proposal path was
therefore removed entirely. The final dedicated RE-612 conversion preserved
all four canonical M12 artifact hashes, with zero new Qto fields; Frigento
likewise passed exact equality of all three historical canonical artifacts
under the actual final binary (SHA-256
`d377ceef1a41bd0bfb55620f0049e8b05903db62c21bc1faed24df23ddaf28b9`).
None of the 111 unverified first-candidate fields shipped. The independent auditor rejects the first
permissive Frigento candidate.

Both runs include Revit property sets. RE-612 additionally uses dedicated
element provenance, export decisions, and color report options; Frigento
uses the historical 25-public-pair canonical invocation without those
additional options. The new auditor pins
each actual M12 baseline artifact separately and checks exact candidate
equality under like-for-like options: RE-612 IFC, takeoff, diagnostics,
colors; Frigento IFC, takeoff, diagnostics. The Frigento fixture RVT/IFC
pins are also checked against the original archive member manifest
`research/holdout-archive-models.tsv`.

## Limitations and reproduction

No scope change for other saved/layout releases. The private 2023,
mixed 2024-save/2023-layout and 2026-save/2025-layout nominal witnesses
remain review-only pending independently established native same-save IFC
quantities. Native IFC2X3 examples from Autodesk/revit-ifc issues #726 and
#765 were investigated and have zero explicit IfcElementQuantity; they do
not establish standard Revit 2023 opening quantity semantics. Do not
generalize Area from nominal dimensions.

Use the prior emitted numeric opening Tags as the unique JSON ID array for
`probe_m13_legacy_opening_dimensions` (research example); keep the raw
census private. Execute:

```
audit_m13_legacy_openings.py house22 SOURCE_RVT NATIVE_IFC PRIOR_DIR FINAL_DIR CENSUS_JSON
audit_m13_legacy_openings.py office22 SOURCE_RVT NATIVE_IFC PRIOR_DIR FINAL_DIR CENSUS_JSON
audit_m13_legacy_openings.py re612 SOURCE_RVT NATIVE_IFC PRIOR_DIR FINAL_DIR CENSUS_JSON
audit_m13_legacy_openings.py frigento SOURCE_RVT NATIVE_IFC PRIOR_DIR FINAL_DIR
```

The 2022 auditor verifies input checksum pins, independent strict native
source/owner/count and IFC reference quantity units/values, newly recovered
field provenance and prior quantity preservation. The 2020 negative
artifact gate verifies exact equality to actual canonical M12 output and
absence of any unverified 2020 quantity recovery, retaining RE-612's
independent native positive evidence as research only. Other M13 lanes use
separate audits; the aggregate gate checks unchanged default conversion and
all previous quantities and geometry outside separately approved deltas.
Print aggregate counts only.
