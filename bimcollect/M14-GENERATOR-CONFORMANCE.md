# M14 source-only generator seam conformance

This is a bounded, standalone Rust geometric research kernel and a native
source-witness bridge. It does not alter RVT-RS, IFC export, geometry admission,
or quantity recovery. It needs no reference IFC. The result is a local
aggregate audit, not a replacement IFC, native solid, or native edge proof.

## Reproduction

Use the M13 baseline
013b02eaccc4efa56bdbefc3ea701ab1bff0f9cc and the repository-pinned Rust
toolchain. Build the existing M13 native source probe, then build the
independent std-only Rust kernel:

~~~sh
cargo build --locked --profile ci -p rvt-probes --example probe_m13_collapsed_profiles
rustc --edition=2024 --test bimcollect/research/m14_generator_conformance.rs -o /tmp/m14-conformance-test
/tmp/m14-conformance-test
rustc --edition=2024 -O bimcollect/research/m14_generator_conformance.rs -o /tmp/m14-conformance
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect -p test_m14_generator_conformance.py

# Public Autodesk 2023, as pinned and described in M13-COLLAPSED-RULED-WITNESS.md
target/ci/examples/probe_m13_collapsed_profiles /local/source.rvt 419137 543319 593903 > /local/source.ndjson
python bimcollect/audit_m14_generator_conformance.py /local/source.ndjson /tmp/m14-conformance
~~~

NumPy is the only bridge dependency; no IFC input or IfcOpenShell is required
for this source-only audit. Keep native records, selected IDs, file names,
raw probe rows, coordinates, and project evidence in authorized local
storage. The report emitted by the bridge is aggregate-only.

## Eligibility and invariants

The M13 Rust source probe reads exact current source owners, retains bounded
channel-103 bytes, resolves unique collapsed Point/Arc source pointers, and
reports original local parts, placed primitives, and raw arc bytes. The M14
bridge explicitly requires one complete selected owner and one nonhidden,
nonfiltered rigid occurrence of the Geometry carrier. Both source local
and placed primitive face triangle sequences must agree within 1e-8 ft
(up to a triangle vertex permutation). No triangle is skipped from carrier
topology; unqualified faces are passed with the Other role.

For a collapsed one-generator-span face, the bridge independently recomputes
the saved Point/Arc formula and angular knot nodes; requires a raw null
profile pointer and matching little-endian point bytes; refuses ambiguous arc
field byte occurrences; and demands exactly the expected full strip facet
sets on BOTH the native local part and placed primitive. A neighbor is
eligible only if its analytic source is an ordinary RuledSurf with two
non-null profile tokens and independently matching local/placed face parts.
This does not certify native edge adjacency; the caller supplies research
roles, never inferred semantic adjacency from coordinate coincidence.

The Rust kernel, for each long generator edge on a qualified collapsed
strip, requires an entire chain of oppositely wound one-incidence short
edges from one distinct qualified neighboring face. Endpoint and every
junction must share the same topology key AND lie within the source-node
budget. It rejects wrong winding, missing/overlapping pieces, noncollinear
or multi-face chains, ambiguous same-triangle or shared short-edge claims,
third competing collinear contributors (even already-paired edges), unsafe
coordinate aliasing, degenerates, over-budget work, area/orientation
loss, or topology regression. A candidate can only split a planar
triangle using exact pre-existing neighboring coordinates, retaining its
three original vertices bit-for-bit. No projection, interpolation, vertex
motion, new surface fitting, or loose tolerance weld occurs.

The 1e-6 ft topology quantization is only a deterministic bin key; the
kernel independently rejects a bin whose actual coordinate bounding-box
diagonal exceeds 1e-8 ft. It rejects any introduced bad edge rather than
merely demanding an improvement in total count, and forbids increased
duplicate facets. It preserves orientation and bounds the split's absolute
area error to 1e-11 ft² and relative error to 1e-8. Input is bounded at
100,000 triangles, 2,000,000 long-edge × all-edge comparisons, and 32 MiB per invocation;
the bridge also bounds source rows, roots, angular knots and file bytes.

The 1e-8 ft node tolerance is specifically a numerical witness threshold
for this source-derived experiment, not a global meshing or Revit
VertexTolerance change. Repaired triangles remain in-memory inside the
standalone diagnostic; the CLI emits **counts and residuals only**. The
pure Rust tests cover one complete chain, preserved existing point sets,
orientation/area, and fail-closed partial, wrong-winding, noncollinear,
unqualified/multi-face, alias, degenerate, nonfinite, conflicting role,
ambiguous two-edge mutation, third alternative edge contributors, and parser
controls (14 tests total). The independent Python
tests cover raw-source and placed-part role proof and malformed inputs (8 tests).

## Actual measured public controls

The repository-pinned M13 native probe was rebuilt and run against the exact
public Autodesk 2023 source and the three selected roots pinned above. The
strict bridge saw 20 collapsed source faces; 19 successfully passed the raw
unique arc and independently recomputed local/placed strip witness. One
remained refused because an encoded arc field occurrence was not unique,
consistent with the prior M13 source audit. Five carriers contained verified
collapsed faces, but none contained a qualified noncollapsed RuledSurf
neighbor under these source and placement checks. Therefore no carrier
qualified for mutation, no native edges or triangles were promoted, and the
public control result is an explicit negative finding.

The final standalone kernel passed all 14 Rust tests, including the two
additional already-paired/unqualified competing-edge refusal tests, and the
bridge passed eight independent synthetic source-role tests. The actual
bridge protocol and compiled kernel processed a synthetic complete two-edge
chain: one seam, 3→4 triangles, 9→6 bad edge keys, exactly preserved original
2 ft² area and zero new bad edges or duplicate facets. This positive
synthetic entry-point check does not establish native source fidelity.

Further authorized project-model source investigations are maintained locally
and reported privately; raw input, project identities, native owner
identities and client-derived report artifacts are not committed.

## Status boundary

An accepted research chain certifies only source-supported collinear
subdivision of the tessellated triangle boundary, within the stated
floating-point witness budgets. A T-junction repair alone cannot establish
native serialized edge membership, completeness of the whole fixture,
closed-solid topology, curved-surface accuracy, or reliable volume. The
ordinary production category gate remains unchanged. Promotion would
require exact current-owner reciprocal native edge/face membership,
whole-body nonintersection/closed topology, separate source surface
accuracy and independently matched same-save Revit reference validation.

