# M12 — Source-authored faceted visual review

**Status:** verified native surface extraction from independent reference families,
actual isolated review IFC A/B measured. The opt-in production CLI is intentionally
limited to selected native element IDs in a 2026 saved file with a 2026 record layout.
The default converter does not enable the lane. A review surface is **not** a
verified closed building solid and never supplies new standardized quantities.

## Public source witness

The additional holdout is the FlowBIM single-dwelling house (pinned same-save Revit
2026 RVT and its Revit 26.4 IFC4X3 export, `research/holdout-models.tsv`, source
[FlowBIM CCI model](https://flowbim.ee/files/content/cci/ENG/AA-SingleDwellingHouse-RVT-CIADD.rvt)).
No redistribution license is stated: only local evaluation of the downloaded
pair, and only aggregate counts/hashes leave the evaluation. Do not commit native
RVT/IFC, reconstructed surfaces, local census data, or derived per-element rows.

- Source RVT SHA-256 `eeff78f3d07dc23397d276f870f42240cb453cfdd39d965531a9d0ccc7d0a654`.
- Original Revit IFC SHA-256 `c9e2986c0f349b3aee0973a15d598c9fc82955e0b4d75b4e8ff99808be767342`.
- Untouched M11 generated IFC SHA-256 `f15619bddfc0e66d3abd79346cf27de4bda4396aef2104c8d9cc311ce2a3f7e7`.
- Isolated M12 lab review IFC SHA-256 `83f45ed50bbd0d3213813baf89f26341dba00d93e7256a88d2325b8b047ba477`, isolated research binary SHA-256 `30a04a64ae9a35bf1ae2a5cee0ee757386f36b1a97edc26e1598c96efd323b84`.

This fixture confirms a distinct same-save witness for upstream RE-629
([earlier narrow class-8 change](https://github.com/DrunkOnJava/rvt-rs/commit/caeb7008e599b638c3237f7f9fb8e640c7217eb2),
[later any-class rule](https://github.com/DrunkOnJava/rvt-rs/commit/e7d741a940592dced84e983ce3d1b2b7f4e2b338)).
This fork does **not** adopt the latter's blanket topology-class admission:
the measured independent pure authored families use only `FacetedTopology8`,
normal binding 2, and current complete bounded native graphics owners.

| Measured outcome | Result |
| --- | ---: |
| Distinct sanitary types represented | 5 |
| Sanitary occurrences + furniture occurrences | 6 + 5 |
| Unique same-save native IFC GUID/class/Tag matches | 11/11 |
| Selected visible native faceted carrier placements | 82/82 |
| Raw authored triangles matched one-to-one to native export | 618,256/618,256 |
| Maximum raw corresponding corner error | 0.000002150 mm |
| Actual isolated review IFC retained corresponding triangles | 618,256/618,256 |
| Actual emitted IFC surface continuous correspondence upper bound | 0.001394273 mm |
| Actual candidate/reference both closed by oriented edge-incidence test | 0/11 |
| Deliberately unsupported negative furniture instance unchanged | 1/1 |

No arbitrary translation, registration or fitted geometry is used. Native
current selected graphics carry the explicit graphics-owner identity, pointer
to the exact face topology, source points, facet indices and normals. All
points were used, every triangle's stored normal passed the existing
0.1-degree winding check, zero emitted ordinary analytic primitives and zero
unbounded faces. The expected nested-detail filter is retained as an explicitly
measured refusal exception, not relaxed generally. The matching reference is
read directly: mapped IfcFaceBasedSurfaceModel / IfcConnectedFaceSet, each
triangular IfcPolyLoop, with actual product/mapping transforms, unit scale and
site frame. IfcOpenShell's independent tessellation confirmed the same 82
items and 618,256 triangle count. Every raw triangle corresponded in the same
source order (corner permutation allowed) to one exact reference triangle.
A matched pair's maximum corner distance bounds all triangle points by
matching barycentric coordinates. The emitted IFC upper bound adds its
measured writer-rounding corner bound to that raw/native-reference bound.
Unlike vertex-only or sampled tests, this is a continuous bound on the
corresponding triangle surfaces, not a closed interior/solid proof.

The actual isolated review converter kept all 180 product identities/classes,
names/Tags and placements, 169 representations outside the exactly 11
recovered bodies, all 108 quantitative associations and every IFC quantity
root, relationship, type object, project unit and representation context
unchanged. The only changed record-geometry property sets are the explicitly
marked target surfaces. A separate sofa family still has an unrelated
disconnected-parametric-trim refusal and keeps its existing body. The lab
takeoff report and color sidecar are byte-identical to untouched M11. With the
lab option unset all four IFC/diagnostics/takeoff/colors artifacts are
byte-identical, according to the full A/B run. The candidate and native
reference surface edge census is nonclosed in every recovered whole body;
no volume is trusted. The old bounding boxes were badly approximate (one
sampled discrepancy 785.452 mm). These are source-authored visual surfaces,
not solid geometry or estimating improvements.

## Office analytic discrepancy investigated independently

The prior public NordicLCA Office Concrete As-Built (CC BY-SA 4.0, VTT
BIM4LCA distribution in `research/bim4lca-measure.tsv`) two instances of one
WC family have the exact 390-triangle authored surface from M11.
The remaining ordinary item comprises 3 planes and 9 native cylinders.
Both actual selected rigid/mirrored transforms reproduce every decoded
ordinary primitive exactly. The analytic probe associates 128/140 native
ordinary reference triangles uniquely to a measured plane/cylinder; 12
ambiguous cylinder intersections are deliberately left unassigned. 
For the native cylinder producing the largest residual (face tag 60),
radius 5.3841484256 ft, all corners of 19 uniquely attributable reference
triangles lie on its exact analytic radius (max about 1.1e-11 mm).
The largest reference angular chord span is 11.1694289°. Its radial chord
sag is `r*(1-cos(span/2))` = **7.789593606 mm**, while the independently
measured native reference-sample to candidate-mesh discrepancy is
**7.789547027 mm**, a difference of only 0.00004658 mm. The more finely cut
candidate cylinder's sampled radial chord error is about 0.00885 mm.
The adjacent tag 58 cylinder gives 2.5772504 mm predicted versus 2.5753026 mm
observed. Thus the main discrepancy is directly explained by the coarse
reference cylinder chord: it is not a reason to distort the native analytic
surface. No broader trim or tolerance relaxation is justified.

The twelve ordinary triangles earlier flagged degenerate at a 1e-6 ft
quantized coordinate gate are not exact zero-area triangles. Their
shortest edges are ≤ 4.01e-7 mm with positive area, while some long edges
are 359.49 mm. The strict whole-mesh closure test still fails, so do not
delete slivers or infer solid volume. The mixed office (authored faceted
leaf plus ordinary analytic surface) was tested only in the isolated lab;
it is explicitly **outside** the production pure-facet review scope.
The actual emitted lab IFC (SHA-256 `4c8d12a7dc6d417fa7d11c66204726fb385963c6740e3b3586674e7b3565a5cb`)
retains 940 triangles for each fixture, zero measured duplicate/degenerate
facets after serialization, but 408 bad oriented edges versus native
reference 144. Both remain open, no volume trusted. Actual worst sampled
whole-body discrepancy 7.789525 mm versus 346.381712 mm original box;
reference vertices within 0.000807 mm. All 13,742 product identities/meta/
placements, 13,740 representations outside the two review bodies, all
12,824 quantity associations, all quantity roots, type objects,
relationships and project units/context are exact. The takeoff and colors
bytes are unchanged. This validates the local experiment, not production
admission of an analytic mixed body.

## Reproduce

- Use the exact pinned original RVT/IFC pair and untouched M11 converter
  or the same-version default candidate with the review flag **off**.
- Run the selected-source probe (research features), the direct-facet
  oracle and the independently measured actual IFC A/B oracle:
  `probes/examples/probe_m11_faceted_carriers.rs`,
  `bimcollect/m12_flowbim_direct_facet_audit.py`,
  `bimcollect/audit_m12_faceted_lab.py`.
  Source probe data and output remain local. In FlowBIM the A/B oracle
  discovers the exact candidate and negative scope from the downloaded
  native IFC and the baseline, rather than storing fixture-specific IDs.
- For the separate public office analytic witness build
  `probe_m12_analytic_carriers` in the shared research feature profile,
  run it on the two public M11 root IDs, then
  `python bimcollect/audit_m12_office_analytic_sag.py ANALYTIC.jsonl NATIVE_OFFICE.ifc`.
- Use an independent actual output A/B for the explicitly opted-in
  production CLI, not the lab binary as a release oracle. Run the prior
  25-pair exact default and quantity regression suite as well.

## Final combined production opt-in acceptance

The final combined default-feature binary SHA-256
`6685d4609736343d96527e5f54c8fe968c88cfa58a712c4d05eb82f16627df2f`
was run through the actual explicit `--review-faceted-id` CLI on the same
pinned FlowBIM file, comparing the same binary with the flag omitted and
the same other export options. The OFF IFC SHA-256
`308fe572f09e1b2df3525ef3dcae99e752bb801be3bd7b03208d2a7b005e67d4`
is identical to the untouched M11 OFF export. The explicit-review IFC
SHA-256 is
`98b2c6dcbdb5a95becc583acb53882f0977445d30bd8c8d2c857a0ccb9ead078`.

| Final actual explicit review gate | Outcome |
| --- | ---: |
| Explicit requested source IDs | 13 |
| Authored visual review bodies recovered | 11 |
| Explicit refused IDs (unrelated trim failure + nonexistent ID) | 2 |
| Exact matched native carriers | 82 |
| Actual emitted / native reference triangles | 618,256 / 618,256 |
| Worst original box sampled discrepancy | 826.115580 mm |
| Worst actual emitted surface continuous upper bound | 0.001394273 mm |
| Closed whole bodies in actual candidate / native reference | 0 / 0 |
| Exact product identities, metadata and placements | 180/180 |
| Unchanged representations outside the reviewed bodies | 169/169 |
| Exact IFC quantity associations | 108/108 |

All quantity roots, explicit relationships, type objects, units/context
and standard quantity values are unchanged. Only the expected review
source/provenance Pset fields changed. The takeoff and colors artifacts
are byte-identical to OFF (SHA-256 respectively
`075bbdca36f3544548ad6e955576855ab5f1be61d7c0bece342fbf2b7f0dead5`
and `cf69885186599648b97317f8a2569948181f52e7b7d604b50c0a6990ec4423af`).
The final note explicitly lists recovered/refused IDs; unsupported
targets are not reported as recovered. Zero and duplicate selected IDs
and wrong-release 2024 source each fail with a clear validation error
(exit 1); recovery-mixed input is rejected by CLI parsing (exit 2).
No output was created for those invalid requests.

This is an explicit source-authored **visual** surface recovery result,
not a closed-solid/volume or universal family support result. The final
[25-pair pinned regression](M12-LEGACY-MITRE-PUBLIC-RESULTS.json) passed all
75 default artifacts and all prior quantities/geometry; only the separately
approved eight standard wall quantity additions changed the two opt-in
IFC/takeoff pairs. The independently verified additional 2026 window quantities
are documented separately in [M12 window variants](../M12-WINDOW-VARIANTS.md).
