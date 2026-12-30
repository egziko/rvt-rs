# M15 — precision and topology investigation without a reference IFC

Base: `149831f5fd15838081ba8b96509602c25c74760d` (M14).
No production converter changes, new standard IFC quantities, geometry
rewrites or unit changes. All tests used public source RVTs and self-consistency
or pre-serialization converter evidence; none qualifies native shape accuracy.

## Exact zero-area origin

[Audit and pre-writer witness](../M15-EXACT-DEGENERACY.md) reproduces all
117,952 zero-area triangles previously reported, independently parsing the
six-decimal STEP coordinates as integer micrometres. The default binary and
witness binary produced 28/28 identical artifacts across seven sources.
All 225 affected sets and their exact ordered faces were matched. Of the
2,057,314 total serialized triangles, 117,912 have exact nonzero dyadic
area pre-writer and after unit conversion, then become zero at serialization;
the remaining 40 are pre-writer coincident-vertex faces, all withheld by
the signed raw-index gate. No hypothetical removal passed. The
[public aggregate](M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json) contains source,
binary, code and result hashes but no raw native or pre-writer coordinates.

## Duplicate facets and native topology

[Duplicate-facet audit](../M15-DUPLICATE-FACETS.md) independently checked
3,809 face sets and found 231,198 additional nonzero-cross position duplicate
occurrences in 221,998 groups. All have distinct coordinate index triples,
so there were zero conservative exact-index cull candidates. Of the 171,459
additional occurrences uniquely attributed to MEP owners, 159,698 are pipe
fittings. Distinct indices can preserve native facet normal/material identity;
IFC position identity alone is not evidence of authored redundant surfaces.
Shared multi-owner meshes contribute 59,489 occurrences and are withheld.
See [the public aggregate](M15-DUPLICATE-FACETS-PUBLIC-RESULTS.json).

## Decimal precision sensitivity

[Simulation](../M15-PRECISION-SENSITIVITY.md) used the same 225 witness
sets (1,026,003 triangles). Nine decimal places in metres recover 12,629
baseline zeros but create 17 new ones; twelve recover 106,464 (90.26%)
without new zeros **in this sparse subset**. Twelve decimals also split
75,628 six-decimal position groups and increase exact-position boundary
edges from 55,603 to 378,837 (6.81×), with no change to index associations.
This rules out raising the default writer precision as an unqualified fix.
Changing rounding independently of repeated-mesh grouping can break identity.
See [the public aggregate](M15-PRECISION-SENSITIVITY-PUBLIC-RESULTS.json).

## Native read performance

[Bounded exact singleton closure reuse](../M15-CLOSURE-REUSE.md) preserves
the original owner sequence and reuses a source-complete already-decoded
shared closure only for the next independently oversized singleton with
exact references and bounded graph sizes. Refuses ambiguous graphs,
provenance/special modes, and incompatible inputs. The isolated experiment
passed 31 actual runs (five ordinary groups with two repeat pairs and one
unpatched control each; two separate stress groups with one pair plus
control each) and 124 byte-identical artifact files. In both Housing repeats,
eight native shared-read walks were avoided; median wall-time 28.638 to
26.693 seconds (-6.79%), CPU -6.14%, RSS -0.24%. Other ordinary fixtures
had zero reuse; Office median was 4.16% slower. The patch remains experimental,
not a default optimization. [Full public benchmark](M15-CLOSURE-REUSE-PUBLIC-RESULTS.json).

## Regression and next

374 Python tests passed (40 additional research tests), plus exact public
IFC, quantity, diagnostics and color hash checks. Both temporary research
patches were reversed locally and the original source files independently
matched against the pinned source archive. Only standalone utilities,
research patches, results and documentation belong to this milestone.

Next, localize the rounding-sensitive triangle classes to the native
primitive/face generators with part/material provenance. Analyze actual
sliver areas, source primitive identity and local edge support before any
precision or tessellation adjustment. Continue targeted parsing optimization
with real repeated native read savings while controlling no-hit overhead.
Matching native reference IFCs remain the release gate for geometry/quantity
accuracy and estimating acceptance.
