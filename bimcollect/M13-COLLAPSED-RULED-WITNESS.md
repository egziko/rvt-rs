# M13 collapsed Point/Arc source witness (research, no default change)

Base: `88283642f84e68c247a30468a5ef4a329e5af6f4`.

## Known boundary

RE-443 positively measured 105 Autodesk 2023 duct fittings, admitted by their
native source category only. Two terminal controls remained bounding boxes;
a broad former admission missed the 0.001 ft (0.3048 mm) fine two-way sampled
threshold (0.720662 mm at an existing plane/cylinder junction). The source
and published report are available, but the native reference archive is not
shared and its redistribution terms were not established. Its SHA-256 is
`77322bed93a88f027f473cd71578fa27aaeabf9402eaab99a445a1a138d6f93a`.
Do not reconstruct it, call this a new native reference, or relax the gate.

Public Autodesk source (downloaded and SHA-256 checked):
https://revit.downloads.autodesk.com/download/2023RVT_RTM/Docs/InProd/rmebasicsampleproject.rvt
30,797,824 bytes, SHA-256
`5b2331579140cc621d23b5642d24b2b7bbb6727e26610156962909d725e44e6a`.
Selected negative public controls 543319 and 593903; positive source
control 419137 (already admitted duct fitting). The native reference is not
available, so any new source observations do not independently establish
whole-body accuracy.

## Exact entry points

With `unstable-research` and the repository-pinned toolchain:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m13_collapsed_profiles
target/ci/examples/probe_m13_collapsed_profiles /local/autodesk-basic-mep-2023.rvt 419137 543319 593903 > public-source.ndjson
python bimcollect/audit_m13_collapsed_profiles.py --source-only --probe public-source.ndjson
```

The probe retains the bounded channel-103 body bytes, resolves exact local
serialized GraphEdges (no token fallback), verifies the zero profile pointer
and three raw little-endian doubles, and matches the GArc parameter byte
encodings within the exact owning GArc object extent. Where encodings are
nonunique, their candidate offsets are reported, not labelled unique.
For a single rectangular unit-domain Point/Arc strip, compare an independent
formula to the grid nodes, local face mesh and actual placed production
primitive. Report the arc chord sag bound and, when there is one generator
span, verify all expected triangular facet vertex sets. The bound applies
to this isolated native face, not the complete body. The raw neighbouring
edge records and source face/production meshes permit inspection of junctions.

`--base EXPORT.ifc --ref NATIVE.ifc` scans actual provenance
`SavedMeshRefusal=collapsed ruled profile outside the measured duct fittings`
and reports unique Tag and GUID overlap. Add `--probe PROBE.ndjson` to compare
candidate triangles against the matching native IFC body in the site's feet
frame, requiring no lost represented item. Default and fine tessellations
are measured separately and the result remains a sampled distance (not a
continuous Hausdorff theorem). The shell census is not a Qto qualification.

## Public paired candidate search

Native IFC pairs from RE1 pinned MIT project (Drshelden/IFC-ECS,
`9e8b37175a0fba1397f7011aeee917fe52de7623`, `data/RE1`):
Mechanical RVT `d559720177aa0ec435133f804e7c45d60da2deb9d5585bb3d55f4830139c014b`,
IFC `9e56cf7246ce86ef73646dd588a1efb8a4756e5e102b30e28b3b58577a454db0`;
Plumbing RVT `03689df2aa426031a216e65051b9f19d3265d6fe96884dd47373b17435f9e54c`,
IFC `294490b222632509779910345f27a4eeda3645956138a593298c241495f7b8b6`.
Actual exact-base default IFC exports and provenance scans both returned zero
collapsed-category refusals. This corpus gives no independent terminal
positive for the target. Next sources are the pinned Nordic BIM4LCA
CC BY-SA 4.0 archive (see `research/bim4lca-measure.tsv`), the 2026 FlowBIM
house and pinned holdout pairs. Candidate absence is not general proof.

## Actual M13 run

The shared research example built successfully with the repository's locked
ci profile. The exact pinned source produced 462 NDJSON records; the three
selected roots had complete graph traversal, no ordinary decode diagnostics,
and zero unbounded faces.

| Public source control | Collapsed patches | Independent formula and placed grid max disagreement | Verified strip facet sets | Max isolated arc chord sag |
|---|---:|---:|---:|---:|
| 419137, duct fitting | 12 | 0 mm | 12/12 | 0.0616800 mm |
| 543319, terminal | 4 | 0 mm | 4/4 | 0.0359745 mm |
| 593903, terminal | 4 | 0 mm | 4/4 | 0.0359745 mm |

The two terminals each had 860 candidate triangles, zero duplicate or
degenerate facets, zero non-two/opposed edge incidences at the census
quantization, yet the previously independently measured native IFC
disagreement remains. In the duct control the ordinary primitives contain
coincident parts (308 duplicate facets), which is additional reason not to
use raw summed candidate triangle geometry as closed volume automatically.
Arc encodings were unique in 19/20 source patches; the one ambiguous field
occurrence is deliberately reported rather than guessed.

The experimental `RVT_AGREEING_STRIP_PLAN=1` rerun yielded byte-identical
462-row output, so it did not change these source meshes.

For each terminal the separate
`python bimcollect/audit_m13_plane_cylinder_seams.py public-source.ndjson`
confirmed 40 distinct plane/cylinder local mesh face pairs with 320
coincident boundary segments; all 320 qualified for evaluation of their
raw source analytic surface intersection. Maximum sampled analytic
intersection-to-polygon chord distance was 0.2919976 mm (15-degree
chords, cylinder tags 61/64 and plane tags 55/58 on source owner 543268).
This is a mesh-boundary geometric diagnostic, **not** proof of exact native
edge membership or of the previous 0.720662 mm reference discrepancy.
The initial strict graph-edge adjacency list is empty on these records;
the script independently matches coincident local boundary segments and
checks both endpoints on the saved raw analytic carriers. No source fix
or default admission follows.

The current exact-base public corpus additionally produced zero exact
collapsed-category gate refusal strings in every actual IFC: FlowBIM 2026,
house22/office22/RE612, Nordic office concrete/timber as built, Nordic housing
concrete/timber as built and building permit, office terrain concrete/timber
and housing terrain concrete/timber (14 exports total), plus the two 2026 holdout and two RE1 mechanical/plumbing current exports (18 total). The referenced actual
IFC products exist; none supplies the tested target refusal. This is an
explicit negative result, not an accuracy pass.

## Research-only generator conformance diagnostic

`audit_m13_collapsed_generator_junctions.py` tests a narrow straight boundary
T-junction rather than altering a curve, inventing a triangle surface, or
promoting a source category. A verified one-generator-span Point/Arc strip
may have a long boundary edge opposite a sequence of already-emitted
segments from another ordinary noncollapsed RuledSurf face of the same
carrier. The reconstruction is permitted only when all neighboring
segments lie on the exact original straight segment, cover the full
ordered interval, meet at the same endpoints, and have opposite winding.
Every inserted vertex is an existing neighbor vertex; only the original
planar triangle is split, with preserved orientation and area. Reject
partial, noncollinear, ambiguous, repeated, wrong-winding or unverified
chains. The carrier edge-incidence change is measured separately from the
full body's status. The command outputs aggregate diagnostics, not an IFC.

On all three exact public RE-443 selected controls, this trial changed zero
carriers/triangles or edges. Six synthetic positive/negative controls in
`test_m13_collapsed_generator_junctions.py` pass (complete opposing chain;
wrong winding, missing piece, noncollinear, wrong neighbor type and
unverified collapsed face refused). This remains **research-only**:
a production implementation must additionally verify native graph edge
membership, unique selected occurrence and transform, bounded exact
surface topology, and independent same-save native reference before
opening the existing category gate. It must never feed inferred closure
into quantities. No production Rust or IFC export options are changed.


## Privacy and verification scope

The staged source, tests, and this reproduction note contain only public
fixture identities and generic algorithms. No private project identities,
files, root IDs, native record hashes, source rows, coordinates, or private
assessment output belong in a public commit. A separate local-only validation
used selected native source representatives; ten sampled IFC type
representatives are not a proof over every occurrence or a native export.
Keep local model/probe paths and source evidence out of version control.
