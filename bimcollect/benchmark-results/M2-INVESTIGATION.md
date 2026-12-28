# M2 investigation and rejected assumptions

Public input sources: the checked-in `research/r2025-models.tsv` and
`research/bim4lca-measure.tsv` manifests at v0.31.0. The BIM4LCA
concrete office and concrete housing as-built RVT/IFC pairs are public
VTT exports. These are upstream-informed regression fixtures, not
independent production qualification. The housing and WallJoins fixtures
were not used in M1. Only derived counts are recorded here.

## Wall length is definition-dependent

For missing Length with decoded native location-curve and/or trimmed length,
the body provenance predicts what Revit's export does, but is not an exact
selection rule. This breakdown compares individual alternatives to the
native reference at 1% relative / 1e-5 SI absolute tolerance.

| Body source / evidence | Office | Housing |
|---|---:|---:|
| Layer-joined centreline, native curve | 276/280 | 141/141 |
| Centreline with both lengths, trimmed | 54/55 | 15/15 |
| Join-trimmed body with both lengths, trimmed | 74/79 | 102/103 |
| Saved graphics with both lengths, trimmed | 5/11 | 3/3 |
| GrossSideArea / Height uniquely selects one of the two lengths, correctly | 70/110 | 97/100 |

The gross-volume / (width × height) rule gives exactly the same counts as
the side-area test. The first three patterns identify useful places to
investigate native join topology, but errors remain and no rule is
promoted to exported Qto. A wrong guess is more dangerous for estimation
than an honest missing field.

## Physical slab volume versus gross quantity

Full flat sketch area × type-layer thickness agreed with **0/8**
missing GrossVolume values in the office and housing. In the office's
five cases, it equalled the already-exported NetVolume instead. M2
therefore retains this calculation only as a diagnostic for missing
GrossVolume. It does not count as coverage.

The existing IFC geometry of the office's 23 slabs lacking NetVolume
was independently tessellated using IfcOpenShell 0.9.0.post1
(`geom.create_shape` followed by `util.shape.get_volume` in SI).
All 23 volume values match Revit's IFC NetVolume within 1%: 21 native
joined landings, one tread landing, one saved mesh. This independent
geometry audit motivates native closed-mesh/analytic landing volume
evidence. Those algorithms must still enforce their own closure and
explicit opening/piece guards; the tessellation audit alone is not proof
that all 23 pass the guards.

## Do not conflate a mullion's nominal cross section and IFC export

M1's volume/length equivalent matched zero of 9,995 comparable office
CrossSectionArea values. On reference quantities themselves, dividing
NetSurfaceArea by two agreed with CrossSectionArea on 4,636/10,003 office
members but only 18/356 housing members. Ratios of reported quantities are
therefore not a reliable general section decoder. M2 separates
volume/length into diagnostic observations rather than coverage.

No Autodesk proprietary internals were inspected. The observations use
existing clean-room decoded fields, generated IFC geometry and public
native IFC reference exports only.

## Door and window dimensions

Several office door families have frame extents 40 mm wider and 20 mm
taller than their native Width/Height (e.g. 1.065 × 2.045 m versus
1.025 × 2.025 m). In the housing, five lift-door instances have a local
box 1.6501 × 0.120 m but a reference 0.050 × 0.905 m; six windows use
0.58 × 0.58 m in the reference despite a 0.60 m cut width and
approximately 0.704 m cut height. Fixed frame deductions or blindly
using the opening box would be incorrect across families. The next
reader improvement should look for the instance or symbol's actual
Width/Height parameters with validated units and type identity.
