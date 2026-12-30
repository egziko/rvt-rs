# M15: exact zero-area indexed-face investigation (research only)

The M14 IFC quality audit counts zero cross products in the binary64 numbers
returned by IfcOpenShell. M15 independently reads the **six-decimal metric
coordinate tokens** of the pinned RVT-RS writer as exact integer micrometres.
It keeps the M14 floating result separate; either direction of numerical
classification disagreement is possible and has an adversarial unit test.

## Run without a reference IFC

```sh
python bimcollect/audit_m15_degenerate.py produced.ifc
```

This deliberately handles the writer-generated one-line, directly indexed
`IfcTriangulatedFaceSet` subset only (immediately preceding point list, exactly
six decimals, no normals or PnIndex). Unsupported forms are refused rather
than guessed. The audit is read-only; even a hypothetical candidate is never
removed. The other IFC representation types are outside its scope.

## Isolated pre-writer witness

Use a separate disposable checkout of the pinned M14 source and apply
`bimcollect/research/m15-degenerate-witness.patch`. Build normally; the patch
does not alter emitted IFC entities or their face/vertex order. Check an
instrumented conversion against an uninstrumented conversion with identical
RVT, inputs, CLI flags and fixed timestamp, including all IFC, takeoff,
diagnostic and color hashes. With the witness enabled, stderr includes
`M15W` rows for face sets having a decimal-exact zero. The rows contain STEP
face-set/point-list IDs, complete original converter feet binary64 bit
patterns, and the ordered valid emitted face index sequence. These logs may
contain model geometry; keep them with authorized local test data, not in
GitHub.

```sh
RVT_M15_TRIANGLE_WITNESS=1 path/to/research/rvt-ifc ... 2>witness.stderr
python bimcollect/audit_m15_degenerate.py produced.ifc --witness witness.stderr
```

The audit verifies complete per-set identity, ordered face indices, exact
source vertex count and reproduction of every six-decimal token from the
original feet values. Missing/extra mismatched witness records fail closed.
For each exact STEP-zero face it distinguishes coincident original vertices,
exact dyadic collinearity, a collapse at floating feet→metres multiplication,
and a collapse at six-decimal serialization. A nonzero dyadic area may be
tiny and may itself reflect earlier source decoding/transform roundoff:
these are **final pre-serialization converter coordinates**, not raw RVT
geometry or an Autodesk-native surface oracle.

## Hypothetical culling rule

Only source-witnessed one-/two-distinct-point faces may be considered. Both
source and serialized coordinates must establish the same collapsed endpoint
identity, and that exact joint point/edge must be present on a surviving
triangle with nonzero area in both coordinate systems. Three-distinct-point
collinear carrier seams are always held. The group must preserve exact signed
raw-index and geometric-edge chains, must not introduce any new bad edge or
change a bad edge to a different bad type in the raw, M14 or geometric edge
graphs, and must retain faces in the set.

Declared closed/open roles are held (the pinned writer uses explicit
`.T.` for cut opening meshes). Face-index inverses other than uniform
`IfcStyledItem` and `IfcShapeRepresentation` are refused. A further semantic
owner gate requires exactly one direct Body Tessellation representation,
exactly one product-definition shape and one direct non-feature product; no
mapped/shared/orphan body. The tool never writes an IFC even if a candidate
survives, because native material-part provenance, topology semantics and
complete surface validation are not established by these tests.

This is not a proof of watertightness, manifoldness, authored geometry, IFC
schema validation, quantity accuracy, or BIMCollect rendering fidelity. No
quantity/IFC/export defaults have changed. Test coverage includes numerical
false zeros, float misses, source roundoff, material-index consumers,
missing/mismatched witness, raw signed chain, unsupported closure, shared
mapping, and surviving-support checks.

## Public regressions and findings

See the M15 milestone aggregate for actual public audit and pre-writer
witness counts. Do not publish logs, native coordinates or private model
identities.

## Measured seven-source result

See [the pinned public aggregate](benchmark-results/M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json).
The default M14 binary was reproduced exactly; the combined witness and closure
research binary, with closure reuse disabled, matched all 28 IFC, diagnostics,
takeoff and color artifact hashes while emitting the sparse witness.

Of 2,057,314 serialized triangles across 3,809 face sets, 117,952 exact
decimal-zero triangles occurred in 225 sets. All affected sets were matched
in full to their pre-writer coordinates and ordered indices. 117,912
(99.966%) had exact nonzero dyadic area in both feet and converted metres,
then collapsed at six-decimal serialization. The remaining 40 were exact
pre-writer coincident-vertex triangles, all withheld by the signed raw-index
boundary gate. No triangles passed the full hypothetical culling rule.
These are not claims that tiny nonzero surfaces are physically meaningful or
that the converter accurately reproduces every authored Revit surface.
