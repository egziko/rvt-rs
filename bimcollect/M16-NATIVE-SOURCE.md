# M16 — native primitive source trace (research only)

The M15 witness established that almost every exact zero-area triangle in the
seven public generated IFCs becomes zero at six-decimal coordinate
serialization. M16 asks whether that nonzero pre-writer area already existed
in the decoded intrinsic primitive or was introduced by a later transform.
It does not modify geometry, quantities, units, mappings, or tessellation.

## Build and reproduction

From the exact M15 source commit, apply the isolated
`bimcollect/research/m16-native-source-trace.patch` together with
`bimcollect/research/m15-degenerate-witness.patch`. Build
`rvt-ifc --locked --profile ci --features unstable-research`.
With the same pinned input RVT, fixed SOURCE_DATE_EPOCH and all output flags
as the unmodified M15 baseline:

```sh
RVT_M16_SOURCE_TRACE=1 RVT_M15_TRIANGLE_WITNESS=1 SOURCE_DATE_EPOCH=946684800 \
  /path/to/research/rvt-ifc source.rvt -o model.ifc --mode geometry \
  --revit-property-sets --diagnostics diagnostics.json --takeoff-report takeoff.json \
  --recover-quantities --color-report colors.json --element-provenance --export-decisions \
  >stdout.log 2>witness.log
python bimcollect/audit_m16_native_source.py baseline-directory trace-directory
python -m unittest discover -s bimcollect -p test_audit_m16_native_source.py
```

Each directory must contain model.ifc, diagnostics.json, takeoff.json and
colors.json. The trace directory additionally contains complete witness.log.
The auditor requires all four file SHA256 hashes match, then independently
rechecks the exact six-decimal IFC census and whole ordered M15 witness.
No model is written.

## What is actually linked

- Before `native_saved_mesh::transform`, each decoded primitive/region
  independently captures its own intrinsic vertex positions, owning graphics
  object index, Geometry face index + resolved surface object/class or
  GPolyMesh topology object/class. These are *decoded/tessellated* local
  coordinates, not the upstream analytic BRep or an independent native export.
  For GPolyMesh the intrinsic vertex positions come from the decoded topology's
  expanded facet corners. Winding reversal on a reflected native world
  transform is handled by the triangle's final ordered indices, which still
  index the original intrinsic vertex array. Areas are orientation-invariant.
- At the actual accepted saved-body replacement, the research log checks
  the same filtered primitive triangle layout as local_mesh. Split-material
  regions use their own traces and actual part order. The log captures only
  suspect body runs and triangles, including the native preworld, document
  world and final element-local binary64 bits, current world normal tuples
  and whole-primitive constant-normal flag, source owner/tag/style/material,
  and matching ordered part-run if present. A part run is not guaranteed to
  exist for the source class. The research switch caps captured intrinsic
  coordinates at 1,000,000 rows per decoded element (24 MiB raw f64 payload,
  excluding vector/string/metadata overhead and parallel decoded owners),
  and refuses a traced saved body above 1,000,000 vertices or 500,000 faces.
  It is intended only for approved public test conversions, not production.
- Hash the entire accepted ordered mesh, including f64 bits, index order
  and lengths. The writer explicitly logs the actual emitting model entity
  and single Tessellation representation ID, including actual representation
  map representatives (not nominal repeated_meshes first-index keys).
  Independently match that representation's exact IFC face set and M15
  witness. Also hash every ordered suspect ordinal, triangle index triple and
  local f64 bits and require exact M16S agreement. A changed, missing,
  non-emitting or ambiguous owner trace is withheld; no match is inferred from
  counts or geometry proximity. Attribution extends only to the actual
  emitted representative, never all mapped consumers.
- The three prewriter stages use exact integer dyadic cross products for
  zero tests. Nonzero area is placed in approximate square-metre magnitude
  bins (not a quantity), allowing separation of microscopic slivers from
  substantial triangles. A source-class pointer not conclusively read is
  explicitly unknown. A complete material/normal/analytic fidelity or
  native watertightness proof is not claimed.

The raw M15/M16 logs contain geometry, source IDs and derived vertex data.
Keep them local with authorised models; publish only public pinned aggregate
counts. This work does not establish native reference geometry, source
authoring intent, or permit a default precision adjustment or triangle cull.

## Measured seven-source result

The original M15 default binary was reproduced exactly. The isolated combined
research binary matched all 28 default/instrumented IFC, diagnostics, takeoff
and color file SHA256 pairs across seven public RVTs. The read-only audit
reproduced 117,952 exact zero triangles from 2,057,314 total triangles in
3,809 serialized sets; all 225 affected sets and all 117,952 suspect
triangles had exact source-stage and actual-emitter correspondence, across
5,465 suspect native primitive runs. There were 117,846 direct-represented
triangles and 106 emitted map-representative triangles; 51 unconsumed
(non-emitting) saved-body traces were withheld.

| Source class | Exact serialized-zero triangles |
|---|---:|
| Geometry / CylSurf | 115,194 |
| Geometry / SurfRev | 2,573 |
| Geometry / Plane | 185 |
| Unattributed | 0 |

**The dominant zero-area issue is native CylSurf on duct segments, not the
pipe-fitting position-duplicate issue seen in M15.** One Autodesk 2023 model
contributes 102,961 such IfcDuctSegment triangles. They were all nonzero even
in the decoded intrinsic primitive before the native world transform.

Across the corpus, 117,912 triangles were exact dyadic nonzero at all three
(intrinsic, world, local) stages; their areas were already microscopic at
intrinsic tessellation. The approximate intrinsic-area bins in m² were:

| Intrinsic area magnitude | Triangles |
|---|---:|
| Exactly zero | 40 |
| 1e-18 to <1e-12 | 65,920 |
| 1e-12 to <1e-9 | 50,557 |
| 1e-9 to <1e-6 | 1,435 |

All three coordinate stages had the same aggregate area bins. All 40 true
intrinsic-zero triangles occur in Office railing CylSurf geometry: four
70-triangle faces from one source graph, ten repeat-corner zero faces per
face at identical ordinal pattern. This is a concrete native generator target,
not proof that the exact branch or a proposed topology correction passes
surface/normal/material/quantity validation. No per-part material runs were
present in the traced suspect bodies; actual source owner reference presence
does not prove graph sharing among multiple product owners.

[Full pinned public aggregate](benchmark-results/M16-NATIVE-SOURCE-PUBLIC-RESULTS.json).
Ten synthetic tests cover matching, exact area, malformed/wrong source
coordinates/indices, missing and ambiguous evidence, material run mismatch,
and the on-disk actual-emitter join. The full code, input, and artifact hashes
are in the aggregate. Neither trace nor audit changes IFC files.
