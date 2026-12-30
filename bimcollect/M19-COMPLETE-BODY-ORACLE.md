# M19 independent complete source-body and actual visual IFC review gates

Pinned public Nordic 2024 RVT/reference pairs only, exact current source
owners and all selected faces. This audit does not generate source geometry
from an IFC reference or fit a transform. It does not certify a watertight
solid, infer quantities, or authorize default export. Review acceptance is
a narrowly calibrated finite-sample test on these public fixtures, not an
analytic Hausdorff bound.

## Independent full visible source scope

The probe_m19_complete_scope.rs direct research probe rereads the schema
declarations and actual bounded source record bytes for every selected raw
Geometry face pointer and its own surface. Current channel-103 owner digests,
complete consumed byte lengths and exact raw field spans are checked. The
same public 15 known source roots are selected independently at native
detail 1, 2 and 3; no alternative unmeasured visibility mode is admitted.

All six actual scope runs agree exactly at each detail: Office 39 visible
carrier occurrences, 909 faces; Housing 35 carriers, 826 faces. Every root
has an additional exact physically empty visible carrier index 7. This is
not considered a skipped face: it has native tags -1, and independent
schema-span reread of its m_pEdges, m_pFaces, and m_sharedSurfInfo
all yields the exact four raw zero bytes. The full 74 carrier occurrences
include these 15 empty carriers, and all other 59 are nonempty. No guessed
empty carrier is accepted.

The source mesh experiment is separately parsed and matched against this
complete owner/index/face/tag/transform census. No duplicated, extra,
unselected, unbounded or failed Face is accepted. A mesh with only successful
partial faces cannot satisfy this gate. For independently complete previous
source carrier meshes, the source control face arrays are retained exactly
rather than retessellated. Each repaired source-local face mesh is transformed
with the independently reread native occurrence matrix; old control meshes
are already in the explicitly witnessed source document foot frame.

## Native reference geometry and calibrated review

The 15 native reference GUID/Tag/class identities and project-aggregated
site placements are independently verified using the M18 pinned baseline
and reference oracle. Native Body leaf completeness is checked, not merely
one large leaf. The reference site frame is declared, never registered or
fitted. The retained source carrier148 corresponds to native polygonal leaf
176 triangles, carrier149 to ceramic leaf 696 triangles. Prior independent
source controls for three actual placements have bidirectional sampled
discrepancies (1.076757,1.063500) mm and (4.033310,3.754681) mm respectively.
The original native source primitive arrays are retained and these specific
limits have only a 0.0001 mm frame-roundoff margin for small mirrored
placement variation. New recovered source carrier384 must obtain ≤1 mm
bidirectional reference sampling on the main triangulated leaf (9,158–
9,161 actual native triangles).

The optional carrier417 appears in 14 roots and maps to the unique native
282/1010 polygonal leaf pair. It is not the 2318627 three-leaf variant.
The independent analytic raw ruled-profile proof and representative exact
native reference chord localization show native tag12/58 coarse facets:
347 of all 356 samples >1 mm are classified as specific native chord
discrepancies, nine are not classified. Max representative forward sampled
distance ~2.401 mm. The independent native reverse worst triangle
inverse/UV-barycentric sag is ~2.578353 mm; exact native analytic profile
homothety/circular core and positive noncircular extension evidence are
separate from the reference score. The explicit pinned --ruled-chord-proof
option permits a **2.6 mm** forward/reverse finite sampled visual-review
threshold on carrier417 only, with reference vertices ≤0.3 mm. The proof
must match the exact two public reference/source digests, exact 356 measured
samples, at least 347 classified and at most 9 unresolved. The aggregate
reports the unresolved count; this is neither a global decoder tolerance
nor a claim that all >1 mm errors are rigorously explained. All other new
recovery remains under the original 1 mm bar. All whole-body directions
must also strictly improve the actual original fallback box.

## Actual output writer and tessellator

verify_candidate verifies a one-to-one oriented facet correspondence
between every directly serialized IFC face and all actual source-generated
mesh triangles within 0.003048 mm writer roundoff. This is distinct from
the external IfcOpenShell kernel tessellation. A complete direct facet
bijection is required; the reviewed item must be one unshared, direct,
explicitly nonclosed IfcTriangulatedFaceSet, not a changed product pose or
a reconstructed proxy.

IfcOpenShell may consolidate near-zero/microfacets. Therefore its mesh is
separately diagnosed: no kernel vertices outside the serialized vertex
set beyond 1e-6 mm numerical roundoff; no improved match count when
orientation restriction is removed; both finite sampled surface directions
≤0.05 mm and AABB difference ≤writer roundoff. The counts, unmatched facets,
original vertex subset and actual distances are reported, not hidden. In
the V7 Office pilot all 31,048 source triangles were serialized, and the
kernel returns 30,352. Exactly 30,022 match within 0.01 mm corners;
undirected matching gives the same count. All 15,929 kernel distinct vertices
are exactly among the 16,582 serialized vertices. Max sampled kernel/direct
surface distance is 0.025632184 mm, extents equal. These are viewer kernel
effects, not a missing source triangle in the actual IFC.

The independent M18 semantic gate checks all product and root identity,
metadata, direct placement/nonrepresentation fields, exact representation
outside chosen scope, all typed quantity sets/associations/relationships,
types/context/units and material/style graphs. Takeoff and color reports
must remain byte-identical. The exact selected diagnostic/provenance delta
is independently reconstructed. The V7 pilot passed the actual 13,742
products / 12,664 typed Qto associations and all these checks. The native
reference and source mesh are not certified closed; quantities are untouched.

## Reproduction

Compile the new scope probe with the locked research feature crate and
run it at each of the three levels, from the same public fixture source
pinned in the previous manifests:

    cargo build --locked --profile ci -p rvt-probes --example probe_m19_complete_scope
    target/ci/examples/probe_m19_complete_scope "$OFFICE_RVT" 3 1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office-d3.jsonl
    target/ci/examples/probe_m19_complete_scope "$HOUSING_RVT" 3 1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing-d3.jsonl

Repeat level 1 and 2, use audit_m19_scope_inventory.py on the scope
directory. The reference solver accepts an existing independently generated
public native source JSONL and actual untouched prior source control JSONL,
not reference-derived coordinates. The old M13 C++ exact nearest-filled-
triangle BVH is used as a diagnostic acceleration of the same complete
vertex, edge midpoint and face centroid samples, not approximate nearest
vertex search.

    c++ -std=c++17 -O3 bimcollect/research/m13_surface_distance_bvh.cpp -o /tmp/m19-distance
    python bimcollect/audit_m19_complete_body.py --model office --rvt "$OFFICE_RVT" --reference "$OFFICE_NATIVE_IFC" --prior-baseline default/ --baseline base/ --scope office-d3.jsonl --source office-mesh-v8.jsonl --source-format raw-mesher --native-control office-all.jsonl --ruled-chord-proof bimcollect/benchmark-results/M19-RULED-REFERENCE-CHORD-PUBLIC-RESULTS.json --bvh /tmp/m19-distance

Optional --candidate adds the actual direct IFC writer and semantics gate;
provide exact review marker and review policy used in the file. Raw geometry,
source IDs and per-face/occurrence coordinates stay in local public scratch
outputs; publish only aggregate results and code. Twenty-nine independent
synthetic source, control, chord proof and kernel mutation controls pass.

The V8 pilot then retained additional source-local nonzero microfacets,
serializing all 31,066 triangles with a complete oriented source facet
match (maximum matched corner distance 1.30e-11 mm). The external kernel
still returns 30,352 triangles, exactly 15,929 original coordinate vertices.
Its direct mesh sample discrepancy remains 0.025632184 mm. Independent
semantic and exact quantity preservation pass again.

A subsequent independent corresponding-leaf UV affine chord audit classified
all 356 representative forward samples >1 mm (352 tag12, 4 tag58). It does
not retroactively change the earlier strict 347/356 result in the actual
review gate. Its stronger same-face chord witness contains all source
samples in the corresponding reference UV triangles, and all raw corner
inverse residuals are ≤1.881e-7 mm. Forward affine chord distances are
bounded at the evaluated samples by 2.438362/1.101971 mm. The two worst
reverse reference chord samples have separate exact source surface
witnesses; not all reverse >1 mm samples are classified. These additions
strengthen the narrowly calibrated visual review but do not prove
continuous whole-body or closed-solid accuracy.
