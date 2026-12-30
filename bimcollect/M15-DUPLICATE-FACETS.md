# M15 duplicate facet and local shell audit

Run against an IFC made by the converter:

    python bimcollect/rvt_ifc_duplicate_facets.py model.ifc > duplicates.json

This research-only CLI uses IfcOpenShell and the existing quality audit helper
for unique BodySource attribution. It does not write IFCs. Its default triangle
budget is 5,000,000; each face set is either checked completely or explicitly
reported as skipped.

## Evidence

- Every valid index triangle has a sorted-index signature and a separate
  sorted-position signature using exact parsed binary64 coordinate triples.
  Equal coordinates at distinct indices are **reported, not welded**.
- Nonzero finite cross product triangles are grouped by position. Cyclic
  permutations of the same triangle have the same winding; reversed winding
  has the opposite parity. Groups with mixed winding are withheld.
- A valid single indexed colour map is evaluated by actual RGB and opacity,
  so different colour indices carrying equal RGB are not misreported as
  contradictory colours. Any indexed colour map, texture map, normals,
  explicit point indirection, or unhandled inverse is a cull blocker.
  Global item styles are not inferred to be per-face styles. No comparisons
  are attempted across face sets or different instances.
- All repeated-index, repeated-position, zero-area, rounded-zero and
  malformed faces are classified separately. The hypothetical same-index
  cull only tests a group of nonzero triangles with one set of indices and
  a single winding, no per-face attribute blocker, and no invalid or
  non-surface triangles anywhere in that face set. Exact binary-rational
  area is checked for each candidate group and all participating triangles
  before a tentative cull can pass. A declared-closed mesh, no uniquely
  identified Body owner or multiple Body owners also prohibits the hypothetical cull.
- The candidate experiment keeps the first occurrence and removes the other
  occurrences **in memory only**. It compares edge incidence before and
  after, independently over coordinate indices and exact position identities.
  Any newly bad edge in any category (boundary, greater than two incidences,
  or two uses with the same direction) vetoes the entire set's candidate.
  A fall in total bad edges alone cannot pass this gate.

The result is an eligibility diagnostic, not a claim that a solid is closed,
has the correct native geometry, has correct surface area or volume, or that
IFC quantities should change. Zero-area triangles and coincident opposite
surfaces can have intentional source semantics; geometry cleanup must be
validated against those semantics. Distinct coordinate indices can encode
legitimate seams. Mapped body meshes are counted once, not once per instance;
meshes shared by multiple product owners are grouped separately. Owner
classification covers only direct and mapped Body representations.
No private model data, identifiers or geometry are serialized in the default
aggregate report.

## Native source caveat (M14 pinned implementation)

The saved-mesh decoder reads native facet indices and expands most authored
facets into separate vertex and normal triples
(`src/research/native_saved_mesh.rs:4695-4709,4768-4794`). The IFC writer
rounds serialized metre coordinates and writes unset Normals and PnIndex
(`src/ifc/step_writer.rs:1772-1831`). Triangle-ordered material runs and
material-region separation are significant: the renderer can use split regions
while quantity measurement deliberately uses whole faces
(`src/ifc/saved_meshes.rs:713-774,1759-1789`). The absence of serialized
face attributes does not establish the absence of native ones. None of the
diagnostic counts authorize a production mesh edit.

## Tests

    python -m unittest discover -s bimcollect -p test_rvt_ifc_duplicate_facets.py

Synthetic controls include exact cyclic duplicates in a tetrahedron, an
isolated double face whose removal would create boundary edges, reverse
winding, distinct coordinate aliases, color conflicts and same-color map
blocking, normal/texture/unknown-reference blockers, invalid point
indirection, degenerate faces, malformed triangles, numerical underflow,
and real serialized IFC colour-map and budget controls.

## Public test results

Seven generated IFCs from pinned public RVTs were audited: four RE1,
NordicLCA office and housing, and the Autodesk 2023 sample. The full
bounded report contains source and IFC hashes and re-run flags:
`benchmark-results/M15-DUPLICATE-FACETS-PUBLIC-RESULTS.json`.

| Source | Audited triangles | Equal-position duplicate occurrences (nonzero cross) | Same-winding groups | Mixed-winding groups |
|---|---:|---:|---:|---:|
| mechanical | 5,712 | 636 | 324 | 0 |
| plumbing | 25,483 | 0 | 0 | 0 |
| architecture | 23,428 | 225 | 0 | 225 |
| electrical | 736 | 0 | 0 | 0 |
| office | 498,217 | 901 | 0 | 901 |
| housing | 358,242 | 100 | 0 | 100 |
| autodesk | 1,145,496 | 229,336 | 220,149 | 299 |
| Total | 2,057,314 | 231,198 | 220,473 | 1,525 |

All 3,809 face sets were inspected; no budget skips. None of the duplicate
occurrences shared an index triple, including degenerate triangles considered
by the all-valid-index comparison. The 231,198 nonzero-cross position duplicate
occurrences therefore produce **zero exact-index cull candidates**.
Unique MEP-owner face sets contribute 171,459 duplicate occurrences;
`IfcPipeFitting` alone contributes 159,698, all
same-winding groups. All 171,709 uniquely attributed duplicate occurrences
have explicit `saved_graphics_mesh` BodySource; another 59,489 occur in
shared multi-owner face sets. The source does not independently identify every
native facet, normal, material region, or shell.

In the same corpus, 117,857 triangles have distinct coordinate indices but
repeated positions and 95 other triangles have exactly zero binary-rational
area. These sum to the 117,952 zero-area warnings from the previous audit.
The reduction from 1,764,106 index boundary edges to 86,559 exact-position
boundary edges is a **diagnostic comparison only**; position identity also
reveals 333,740 edge incidences above two and 13,034 same-direction two-use
edges. No welding, facet removal, closure assertion, or quantity change
was applied.

All 17 synthetic and serialized IFC tests passed. An additional independent
in-memory serialized/reparsed MEP mapped-body check confirmed single-owner
attribution and the multiple-owner blocker.
