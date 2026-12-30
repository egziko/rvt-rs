# M20 additional sanitary holdouts (source only, no IFC promotion)

Exact public Nordic Office and Housing 2024 same-save RVT/Revit IFC pairs.
The 66 other current sanitary record-box occurrences are disjoint from
M19's 15 source-validated sink placements and two earlier WC reviews.
All 66 baseline/native reference class, Tag, GUID, family/type and
nonassembled Body leaf identities match. Exact current native graphics and
raw schema spans independently witness all 44,963 placed face occurrences
(3,670 distinct model-local faces). The shower groups use 150 selected
carrier placements per root with repeated local carrier IDs but distinct
exact transforms. Only local source meshing is cached. Every placement is
counted and matched to the independent source matrices. The 66 empty
Geometry carriers have physical zero m_pEdges/m_pFaces/m_sharedSurfInfo
vectors and both tag -1; index is 3/4/7/8, not a fixed index 7 assumption.

Frozen generic M19 meshing, excluding fixture-specific M19 corrections,
passes 3,552/3,670 local faces (96.8%), 44,203/44,963 placed faces (98.3%),
and zero complete bodies. Targeted source-only experiments recover
every source face in 46/66 occurrences. These are NOT approved IFC
bodies or default converter changes.

| Family | Roots | Generic local faces passed/total | Measured gains | Source-complete roots |
|---|---:|---:|---:|---:|
| Office shower | 10 | 566/571 | 5 | 10 |
| Housing shower | 11 | 566/571 | 5 | 11 |
| Office IDO washbasin | 19 | 30/38 | 8 | 19 |
| Housing toilet | 6 | 345/354 | 9 | 6 |
| Office Sense mixed sink | 15 | 402/430 | 6 | 0 |
| Housing Allas LE mixed sink | 5 | 1,643/1,706 | 0 | 0 |

The 20 remaining mixed sinks have 85 distinct source face refusals
(Office22/Housing63) and 480 placed face refusals (Office165/Housing315).
33 newly repaired model-local faces and 280 placed faces. Complete source
bodies would use 13,060,004 placed triangles, a performance blocker.

## Particular measured source repairs

- Shower: Four exact cylinder faces and one exact spherical revolution
  face on four current owner hashes shared by both models. Four microfacets
  have zero rounded normal projection although exact UV area is nonzero;
  80/110-digit analytic cylinder evaluation independently agrees on
  winding. Preserve every nonzero source facet. Centered meridional arc
  sphere chart equivalent below v=-pi/2 by (u-pi,-pi-v). Split native
  crossing edge at v=-pi/2 and preserve both axis stations.
- IDO: Two exact owner hashes, eight specific Hermite refusals. Refine
  axis intervals implicated in sample-failing triangles, retain original
  knots and UV stations and the SAME 65,536 cell/200,000 triangle per-face
  budget and sampled sag tolerance. Max grid cells 35,397; max adaptive
  sag .138016mm. Exact rational bicubic analytic winding for 24 true
  nonzero tiny UV facets with zero rounded normal projection.
- Toilet: One owner, nine refusals. Four Hermite near-pole sides are NOT
  proved mathematically constant: exact rational native cubic control
  polygon L1 length upper bound ≤7.452e-14mm, includes knot-side roundoff
  continuation. Preserve actual v=0 knot stations and both endpoints,
  no weld. Five adaptively refined chord failures within existing cell
  cap (max65,522), max sampled sag .141951mm. 869,228 source triangles per
  occurrence, a performance blocker.
- Office mixed: six exact native GArc-to-Point ruled surfaces use the
  mathematically constant v=1 side, preserving both endpoints. Other
  22 local refusals remain; no complete body.
- Housing mixed: of 46 unqualified native trim-gap faces, 26 have
  very-short numerical Hermite path estimates despite large UV jump,
  18 unproved path, 2 small sampled path but no exact proof. Unchanged.

## Actual independent native-reference gate

No reference used in source meshing. All 21 source-complete shower
occurrences compared, 176 native Body leaves/49,494 kernel triangles each.
Max sampled 6.375405mm forward/6.493696mm reverse, native vertices
≤1.515079mm, extent delta≤1.194722mm. Both worst samples on representative
localize to same native cylinder tag65 and coarse reference triangle:
all 3 reference corners inverse within .000047787mm of source cylinder;
max native edge138.223mm; same-UV chord distance6.404849mm; worst reverse
radial cylinder deficit6.553816mm. Only the two extrema attributed, not
all remaining vertex errors or other samples.

Two exact IDO owner representatives compared (not all19): max3.808213mm
forward/3.767171mm reverse, native vertices≤1.174903mm, extent
delta≤0.087952mm. One exact toilet representative compared, not all6:
4.457269mm forward/14.541094mm reverse, native vertices1.576271mm, extent
delta .000230477mm. **0/24 actual scored source-complete holdout bodies
pass the strict 1mm uncalibrated gate.** Do not treat source completeness
as an IFC, default production, analytic fidelity, closed-solid or quantity
promotion. See [aggregate](benchmark-results/M20-HOLDOUT-PUBLIC-RESULTS.json)
and [localized worst](benchmark-results/M20-SHOWER-COARSE-WORST-PUBLIC-RESULTS.json).

## Reproduce

Use a disposable checkout of exact M19 13d1fe1cc8eadbfc4a93e3b98004dd63f0f1afbb,
the two pinned public Nordic RVT/IFC pairs, and the exact M19 no-recover
base/model.ifc baselines (hashes in audit_m20_holdout_recovery.py).
The actual raw/independent scope probes were directly linked to the
existing M19 unstable-research rlib with M18 source lab wrapper; both
M19 pole/plane switches unset. Reproduce by applying M18 archived
NURBS patch in disposable M19 source, copying the two archived
bimcollect/research/probe_m20_holdout_*.rs into probes/examples only in
the disposable checkout, and cargo build --locked --profile ci -p
rvt-probes --example probe_m20_holdout_raw --example probe_m20_holdout_scope.
No changes to ordinary default exports.

For each named group in audit_m20_holdout_recovery.GROUPS, use exact
RVT with those selected IDs. Set RVT_2085_HERMITE_RECOVERY=1 and
RVT_M18_DIRECT_NURBS_PROBE=1 for raw probe; scope probe detail argument 3,
no extra flags. Save GROUP.jsonl and GROUP.scope2.jsonl locally. Then with
PYTHONPATH=bimcollect OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1, execute:

    python bimcollect/audit_m20_holdout_recovery.py --input "$HOLDOUT" --output "$HOLDOUT"
    python bimcollect/audit_m20_shower_chart.py --input "$HOLDOUT" --output "$HOLDOUT"
    python bimcollect/audit_m20_ido_adaptive.py --input "$HOLDOUT" --output "$HOLDOUT"
    python bimcollect/audit_m20_toilet_poles.py --input "$HOLDOUT" --output "$HOLDOUT"
    python bimcollect/audit_m20_remaining_trim_gaps.py --input "$HOLDOUT" --output "$HOLDOUT/remaining-trim-aggregate.json"
    python bimcollect/audit_m20_mixed_constant_side.py --input "$HOLDOUT" --output "$HOLDOUT/mixed-constant-aggregate.json"

Compile the existing M13 filled-triangle BVH. BASELINE directory holds
office/base/model.ifc and housing/base/model.ifc; FIXTURES has four pinned
public files. Run the holdout reference script once normally, once with
--model office --ido-only, once with --model housing --toilet-only:

    python bimcollect/audit_m20_holdout_reference.py --repo . --fixtures "$FIXTURES" --baseline "$BASELINE" --input "$HOLDOUT" --output "$HOLDOUT" --bvh "$BVH"
    python bimcollect/audit_m20_holdout_results.py --input "$HOLDOUT" --output "$HOLDOUT/M20-HOLDOUT-PUBLIC-RESULTS.json"
    python bimcollect/audit_m20_shower_coarse_worst.py --repo . --input "$HOLDOUT" --reference "$FIXTURES/ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc" --baseline "$BASELINE/office/base/model.ifc" --bvh "$BVH" --output "$HOLDOUT/M20-SHOWER-COARSE-WORST-PUBLIC-RESULTS.json"
    python -m unittest discover -s bimcollect -p test_audit_m20_holdout_recovery.py

All 8 focused mutation/math tests passed. Keep raw and local JSONL,
vertex arrays, reference IFC and source fixtures out of Git. Publish
only the code and compact aggregates. Public fixtures only, no private
data read.
