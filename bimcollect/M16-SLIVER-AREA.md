# M16: actual magnitude of prewriter-nonzero, STEP-zero facets

A nonzero exact cross product before coordinate rounding is not sufficient to
show the source facet is physically significant. This audit measures its
magnitude rather than assuming every IFC warning is a large geometry defect.

## Reproduce

Regenerate the seven pinned M15 public conversions and sparse witness logs
using the isolated prewriter patch in
[M15 exact degeneracy](M15-EXACT-DEGENERACY.md). The baseline and witness
folders each contain `model.ifc`, `diagnostics.json`, `takeoff.json` and
`colors.json`, with `witness.log` in the instrumented directory.

```sh
python bimcollect/audit_m16_sliver_area.py baseline_dir witness_dir > mechanical.json
# Repeat for electrical, plumbing, architecture, office, housing, autodesk.
python bimcollect/audit_m16_sliver_area.py --combine mechanical.json plumbing.json architecture.json electrical.json office.json housing.json autodesk.json
python -m unittest discover -s bimcollect -p test_audit_m16_sliver_area.py
```

The tool checks the four artifact SHA-256s, the entire ordered sparse witness
against exact serialized point-list and face-index records, and scans every
direct indexed set for an unwitnessed decimal-zero triangle. The combine
command separately requires all seven M15 source denominators and all 28
artifact pins. Unsupported indexed layouts, unmatched/missing/duplicate
witness records and invalid indices fail closed.

## Exact arithmetic and geometric meaning

For each witnessed set, all prewriter feet components are placed on a common
exact power-of-two integer denominator. Integer cross products distinguish
precisely zero source triangles from nonzero tiny slivers. The same operation
is performed separately after the binary64 feet-to-metres multiplication
used by the writer. Exact six-decimal STEP micrometre coordinates give a
third cross product. Euclidean cross norms, edge lengths, altitudes and
histogram bins are floating approximations of these exact vectors to support
human-readable measurement. Source scale is the exact international foot
(`381/1250` metres); the binary metric result is kept separate.

Source-nonzero and serialized-zero triangles are counted once per face set,
with area, longest and shortest edge, altitude to the longest edge and the
source/metric cross normal sign compared. This is a computed geometric normal
comparison, **not** the native Revit facet normal. The magnitude estimates are
triangle occurrence sums within the serialized representation. Shared/mapped
representations are counted once and no placement, mapped instance
multiplicity or transformation scale is expanded.

For each lost triangle with source cross vector `c`, the exact L1 upper bound
on its area is `(|cx|+|cy|+|cz|)/2` after exact SI scale conversion. Exact
rational bounds are summed across the measured corpus, not rounded
floating-point norms. This is a bound on the **subset of lost facet areas**,
not on all geometry distortion or physical surface quantity. It does not
measure changes to nonzero STEP triangles, topology gaps, self-intersection,
or authored geometry.

The absolute tetrahedron term is also computed exactly for each lost face
relative to the first prewriter vertex in its face set. The sum of those
absolute terms bounds the corresponding algebraic face terms only at that
chosen local origin. An open or defective mesh generally has
origin-dependent signed tetrahedron arithmetic: **no enclosed volume bound
or quantity validation follows**.

## Owner attribution and support

Owner classification traverses direct Body mesh items and mapped Body
representations. A shared representation with more than one product owner is
counted once in a distinct bucket regardless of owner classes. Unattributed
mesh roles remain separate. A class or BodySource label does not establish
native face identity, material, or normals.

For each lost facet with nonzero prewriter area, the code tests its non-loop
edges against other surviving nonzero prewriter and nonzero serialized faces,
by exact original index, exact dyadic position and exact STEP position
separately. It also records opposite winding support. Position equality is
not a weld. The check is restricted to edges inside the same face set:
collinear partial segments, T-junctions and other cross-representation
topology are not inferred. A face with no exact support can still be a
necessary surface; even a locally supported tiny face may carry native
normals or material provenance. No triangle is removed and no mesh, units,
mapping or quantity computation is changed.

## Public result

[Full pinned aggregate](benchmark-results/M16-SLIVER-AREA-PUBLIC-RESULTS.json).
All seven models reproduced the 28 M15 artifact hashes. Every one of
3,809 direct indexed face sets and 2,057,314 emitted triangles was scanned;
225 sets (1,026,003 triangles) had complete sparse witnesses. The prior
117,952 exact STEP zeros were all independently reproduced, including
117,912 prewriter-nonzero triangles. No unexpected or missing record was
admitted.

| Public source | Exact STEP zeros | Prewriter-nonzero lost facet area (mm²) | Maximum lost-face altitude (µm) |
|---|---:|---:|---:|
| RE1 Mechanical | 566 | 0.465908 | 0.360887 |
| RE1 Plumbing | 952 | 0.412512 | 0.394016 |
| RE1 Architecture | 309 | 0.500190 | 0.690581 |
| RE1 Electrical | 0 | 0 | none |
| Nordic Office | 9,363 | 0.436854 | 0.107019 |
| Nordic Housing | 2,603 | 2.648880 | 0.727765 |
| Autodesk MEP 2023 | 104,159 | 1.004618 | 0.109811 |
| **Total / maximum** | **117,952** | **5.468961** | **0.727765** |

The exact integer-cross L1 total lost-facet area bound is
`1797199337400664378762674260313237/253530120045645880299340641075200000000`
square metres (approximately **7.088701 mm²**). The measured Euclidean
area sum is about 5.469 mm²; the largest individual lost facet is 0.070453
mm². The 40 already-zero prewriter triangles are excluded from the lost-area
sum. Areas were counted by unique serialized mesh, not per instantiated
product, and are not native Revit or IFC standard quantities. In particular,
the 28,419.03 m² summed prewriter facet areas of the sparse witness sets
include occurrence duplicates and should not be interpreted as a model
surface measurement. The corresponding absolute local-origin tetrahedron
terms are recorded in the aggregate but are not enclosed volume estimates.

Every nonzero lost facet's altitude to its longest edge was below 0.728 µm:
4,777 from 1 nm to below 1 µm, 95,312 from 1 pm to below 1 nm,
17,821 from 1 fm to below 1 pm and two below 1 fm. Only 1,435 lost facets
had area at least 1e-9 m²; 8,212 had area below 1e-15 m². All exact source
and metric cross directions formed acute angles. The area difference due to
binary64 feet-to-metres multiplication totals approximately 6.91e-13 m²
across this lost subset, so the dominant collapse is the six-decimal output
precision, not the conversion multiplication itself.

The highest zero-warning owner counts are **IfcDuctSegment 102,961**,
IfcRailing 10,087, IfcGeographicElement 1,760, and IfcPipeFitting 1,518.
Do not confuse these zero-area owner counts with the M15 duplicate-position
warning classes (mostly pipe fittings). Among the lost prewriter-nonzero
faces, 117,910 have at least one surviving edge at exact STEP position,
117,702 at exact dyadic source position, but only 13,118 at the same
original index. This difference is a strong reason not to infer topology,
weld vertices, or remove faces solely from serialized equal positions.
All 12 tests passed. No IFC geometry, mapping, native materials, units or
standard quantities were changed.
