# M19 alternate native geometry source investigation

Scope: the exact fifteen public Nordic concrete sink occurrences used in M18,
two pinned 2024/2024 RVT fixtures. This source-only experiment never reads
the reference IFC. It asks whether a complete saved mesh can be recovered
without fixing the measured current BRep trim/interface failures.

## Current document alternate source routes

The probe independently enumerates exact selected current channel 102/103
record owners and the current linked channel-103 InstanceInfo symbol owner
closure. It checks complete graph status, exact owner hashes, expected
source file hashes, source release, and actual selected detail-level
visibility. All 44 current decoded owner records are complete (26 Office,
18 Housing). The identified shape-bearing objects are 49 Geometry
objects in channel 103; no GPolyMesh/FacetedTopology/tessellated mesh class
occurs in these bounded owner graphs. The channel-102 graph can contain
planes/curve records and geometry metadata, but did not expose a substitute
solid or authored tessellated carrier.

All 45 detail selections (15 roots × saved levels 1, 2, 3) keep the exact
same visible selected carrier identities/placement matrices/face census,
decoded primitives and refusals within each root. 74 visible Geometry
occurrences at each level, 222 total, zero complete sink body candidates.
Walking hidden or filtered routes only adds previously hidden Geometry:
17 Office +14 Housing extra selected occurrences at each detail; no new
visible replacement. The rendered-assets route adds zero carriers.
The hidden selection is a diagnostic, not permission to disclose or
substitute a different body.

## Loaded family's own embedded document

The independent probe follows current FamilyInstance master symbol and
drawn InstanceInfo symbol identities to the current FamilySymbol's
m_familyId, then reads that loaded family's own embedded document using
the existing family-record API. Both models independently resolve to
one loaded family document. Each reports 2,510 successfully decoded
records, 48 GElement records and 28 Geometry objects; no authored
GPolyMesh/FacetedTopology/tessellated carrier in the decoded records.
No independent parametric solid form appears among the decoded
ExtrusionElem, RevolutionElem, SweepElem, BlendElem, SweptBlendElem,
FreeFormElement or Text3dElem classes.

Seven exact MasterImportSymbol records per document hold null
m_pImportData pointers, empty m_entities, empty
m_subSymbolMap and all four BRep snapshots null. Each owns a single
ImportSymbolBaseGStep (geometry/edge/face history), not a decoded original
CAD payload. No associated original SAT/DWG data is reconstructed or
fetched. The actual same-ID family-local GElement decode at detail 3
(using the same isolated M18 Hermite and NURBS scopes) also refuses all
seven imports per document: three 56-face BReps fail disconnected
parametric trim, four 35-face BReps fail shared-edge disagreement. No
complete alternative family-local geometry is produced.

This establishes a negative result for the available decoded exact
source pathways, not a proof that no inaccessible, nested or unsupported
family record anywhere contains other geometry. The existing
family_records_at API emits successful native graph decodes, omits
failed ones, and cannot by itself serve as an independent raw byte
witness for every field or record in an embedded document.
Family-local records were not mapped into the placed body.

## Preserve the already complete source carriers

In the direct original M18 source-lab assembly, two selected visible
carrier occurrences per sink decode all exact face tags: carrier 148
(124 triangles) and carrier 149 (15,577 triangles). All 15 roots have both,
yielding 30 complete-carrier diagnostics and 235,515 triangles unchanged.
The current source probe emits these actual world-foot primitive arrays
with exact source owner SHA (carrier row), owner, index, face index/tag,
and native selected placement matrix. The arrays use the original
source decoder—not a new tessellation, remesh, or reference-derived
geometry. Each face is accounted for independently. Keep their local
JSONL arrays off the public fork. This source-only evidence helps a
subsequent complete-body recovery avoid regressing the already decoded
parts. The original roots remain partial under the unchanged M18 lane;
the complete-carrier diagnostic is not itself a full product geometry,
nor is it reference validated here.

## Reproduction

Temporarily apply the archived M18 direct NURBS patch in a disposable
checkout of the pinned source as instructed in M18-NURBS-SOURCE.md.
The two archived M19 research probes require that feature wrapper, so
they are stored outside normal Cargo examples. Temporarily copy each
to probes/examples/ and compile the feature probes:

```sh
cp bimcollect/research/probe_m19_alternative_source.rs probes/examples/
cp bimcollect/research/probe_m19_embedded_sink_family.rs probes/examples/
cargo build --locked --profile ci -p rvt-probes \
  --example probe_m19_alternative_source \
  --example probe_m19_embedded_sink_family
for scope in office housing; do
  if [ "$scope" = office ]; then rv="$OFFICE_RVT"; else rv="$HOUSING_RVT"; fi
  RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 \
    target/ci/examples/probe_m19_alternative_source "$rv" > "$scope-current.jsonl"
  RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 \
    target/ci/examples/probe_m19_embedded_sink_family "$rv" > "$scope-family.jsonl"
done
python bimcollect/audit_m19_alternative_source.py \
 --office "$OFFICE_RVT" office-current.jsonl office-family.jsonl \
 --housing "$HOUSING_RVT" housing-current.jsonl housing-family.jsonl
PYTHONPATH=bimcollect python -m unittest discover -s bimcollect \
  -p test_audit_m19_alternative_source.py
```

Actual experiment used a direct-linked feature rlib; all source and family
probes exited successfully, independent aggregate scorer passed, eight
synthetic provenance/refusal/detail controls passed. Use only the two
public pinned fixtures; no private record/mesh dumps or generated IFC
files should be included. Reverse the M18 laboratory patch and remove
the temporary examples when done.
