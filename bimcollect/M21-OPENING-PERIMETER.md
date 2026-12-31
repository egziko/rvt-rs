# M21: current 2022 rectangular opening perimeter
This is a narrow missing-only extension of the existing Revit 2022 opt-in
legacy opening gate. It does not change normal conversion, export units,
prior width/height, opening geometry, or inferred Area. The explicit
quantity is `Qto_DoorBaseQuantities.Perimeter` or
`Qto_WindowBaseQuantities.Perimeter`, in metres, method
`native_2022_opening_closed_rectangular_cut_perimeter`.

## Source conditions

An emitted unique numeric occurrence with missing Width/Height/Area must
first pass the existing release-identical 2022 raw owner/dimension witness:
the current master and distinct same-family drawing symbol must agree on
both dimensions; the instance must have no own/typed/unresolved
observations; source cut extents and emitted Overall dimensions corroborate
the dimensions. This lane already emits Width and Height.

For Perimeter, the raw current channel-102 drawing symbol must also have
exactly one root-owned closed CurveLoop, with four distinct GLine objects,
all pointers resolved via unique local source offsets, tokens and class
tags. Each line's finite physical endpoints follow the next, all in one
symbol XZ plane, and the four distinct corners and alternating sides
actually form the dimension-confirmed rectangle. The length is the sum of
the raw line lengths rather than an arbitrary box perimeter. Continuity
and rectangle comparisons use 1e-9 model feet, not a tessellation error
budget. Duplicate or partial graphs, cut shapes, prior ambiguous/held
quantities, and unsupported releases do not produce a perimeter. The
legacy quantity recovery and centralized apply guard enforce missing-only
standard Qto type, unit and provenance.

## Independent source/reference evidence

Pinned same-save native Revit exports (the previously verified M13 2022
house and office rows in `research/m13-legacy-opening-models.tsv` and
`research/holdout-models.tsv`) prove:

| Model | Door/window source rectangles | Native standard perimeters | Area still withheld |
|---|---:|---:|---:|
| Revit 2022 house | 15 | 15 | 15 |
| Revit 2022 office | 14 | 14 | 14 |
| Total | 29 | 29 | 29 |

Max absolute raw source/reference perimeter error: 1.546e-13 m. The native
IFC Area of all 29 differs from the nominal rectangle product. In the 2024
Nordic office/housing reference, 48 measurable missing door perimeter rows
disagreed with nominal 2×(Width+Height); no generic rule is justified. The
2027 house and office have 22 positively matching nominal reference window
perimeters, but this lane does not qualify those newer current native
owner/geometry and release gates. Gutter NetCrossSectionArea also remains
unqualified for MEP material takeoff: the observed Revit 2024 gross/net
cross-section equivalence is tied to exporter body representation, not to
proven physical hollow pipe wall area.

The actual integrated M21 Rust CLI (SHA-256
`1f24bfb9a014a676786bac189deb8a38cf01c20d58498a2d99f8a2688bca970a`)
has passed the independent A/B audit on both models: 29 new standard
nonprofile Perimeter quantities, all 91 prior quantity sets and 131 prior
recovery rows preserved, unchanged non-Qto graphs and byte-identical
diagnostics and color artifacts. With recovery off, all eight equivalent
IFC/diagnostic/takeoff/color artifacts are byte-identical to M20. The
existing core estimating profile remains unchanged. No reference file is
read by the converter. See [actual aggregate results](benchmark-results/M21-OPENING-PERIMETER-PUBLIC-RESULTS.json).

## Reproduce

Use the pinned public source/IFC pairs and fixed timestamp, the same
options for both old M20 and actual post-change candidate binary (including
`--recover-quantities --revit-property-sets --diagnostics diagnostics.json
--takeoff-report takeoff.json --color-report colors.json
--element-provenance --export-decisions`). Source ID JSON consists of the
unique numeric opening IDs in the old `native_legacy_opening_type_and_cut_nominal_dimension`
recovery rows.

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m21_opening_perimeter
target/ci/examples/probe_m21_opening_perimeter SOURCE.rvt IDS.json > LOCAL-PROOF.json
python bimcollect/audit_m21_opening_perimeter.py house22 SOURCE.rvt REFERENCE.ifc PRIOR_DIR LOCAL-PROOF.json FINAL_DIR
# Repeat with office22
cargo test --locked --profile ci --features unstable-research --lib native_opening_dimension_witness
```

The local source probe measures raw cut line length independently of the
converter's Qto proposal/apply. The audit requires explicit same-save
source/reference hashes, prior exact M13 width/height provenance,
independent raw current owner and rectangular cut proof, normalized
standard IFC reference perimeter, exact expected new IFC raw quantity and
typed SI value, all old quantity sets/associations/values and roots,
non-Qto geometry/material/type graph, exact unrelated takeoff evidence,
and unchanged diagnostic/color bytes. Without FINAL_DIR it audits source
evidence only. The proof/census contains local model IDs and geometry;
publish only code and aggregate counts, never a private proof/report.
