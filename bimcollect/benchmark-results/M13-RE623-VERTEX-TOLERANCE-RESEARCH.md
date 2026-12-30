# M13: isolated RE-623 saved outline join experiment

Research only, no production tolerance, geometry, or quantity change. The upstream public PR [#2622](https://github.com/DrunkOnJava/rvt-rs/pull/2622) merged as `1778255ea91bceffb3405e862195b1f26b11435e`, with a reported Revit API VertexTolerance of 0.0005233832795 ft (approximately 0.16 mm). Its geometry changes (`native_saved_mesh.rs`, `native_parametric_mesh.rs`) are archived in the [isolated lab patch](../research/m13-re623-lab.patch), applied to a separate exact M12 checkout, not the production branch. The separately bundled wall-end change is deliberately omitted. The lab patch changes ordinary decoder behavior globally **inside that isolated binary**; it must not be applied to the production branch or interpreted as a validated release.

## Actual source-local review gate

The [selected-root source probe](../research/probe_m13_re623_selected_review.rs) is diagnostic only. It pins each exact public RVT hash, measured Revit 2024 release, explicit selected-id set, complete channel-103 current root and referenced owners, whole bounded graph, exact owning face-pointer GraphEdge, and unfiltered complete graphics traversal. It refuses unmeasured/duplicate ids and unmeasured inputs (three actual negative controls). It prints exact source-local stored/refined ring gaps or parametric trim breaks; no geometry is output, no volume, Qto or admission.

The pinned Nordic housing terrain references, publicly released CC BY-SA 4.0 in the BIM4LCA Nordic LCA fixture archive:

| Fixture | RVT SHA-256 | Native IFC SHA-256 |
|---|---|---|
| Housing terrain concrete BuildingPermit | 23675d6cb61dc917798ad346841fe897f7c66a8154c0397625aef86e8d48fe05 | c3946ee408ae0d598c44581f2b3e3c9d963d9611fb10dd141a411c1138073be6 |
| Housing terrain timber BuildingPermit | d185f5bfa332ad07a1e13116b8bcc2a31d8fe134bee607ae2542d39e831bebb0 | 813a4d2a2aefcf927c47b1ccb09fe206e93982f0652ae398fc0d2a17fa5c6b4e |

On each pinned input the ordinary unmodified M13 research lib decoded 183/159 source primitives for the two target fallback waste terminals (tags 1378985, 1387854), then refused on the remaining carriers. Both exact current owners 1388052/1388211 have identical bounded owner digests in the two fixtures. Across the same pair of targets in each fixture, 45 source Face refusals reached 41 measured plane/cylinder rings and 8 RuledSurf polygon breaks. The 27 actually open plane/cylinder rings had a maximum 0.0004701622992863541 ft model step (approximately 0.14331 mm), all contained a backward endpoint overshoot, and every shortest stored edge was at least 0.05532997780429602 ft (approximately 16.86 mm), well above the proposed vertex tolerance. The RuledSurf polygon failures met at their halfway evaluation, with relative gap no greater than 1.607e-7. There were zero unbounded-face observations. This is an independent source gap cause, not evidence that every face or the complete shell closes after tolerance repair.

## Actual isolated lab full IFC conversion A/B

Both the unmodified M13 and isolated RE623 lab were built in the `ci` profile and converted with the same deterministic source date and actual IFC entry point:

```sh
SOURCE_DATE_EPOCH=946684800 rvt-ifc "$RVT" -o model.ifc --mode geometry --revit-property-sets --diagnostics diagnostics.json --takeoff-report takeoff.json --recover-quantities --color-report colors.json --element-provenance --export-decisions
```

The [A/B auditor](../audit_m13_re623_lab.py) requires pinned public source/native IFC, identical baseline/lab product GUID set and classes, exact target GUID/class/Tag, no lost Body item, bidirectional vertex and rich sample surface distance (vertices, centroids, edge midpoints) measured in the common internal Revit frame, oriented-edge closure census, canonical recursive Body/placement fingerprints for every product, and comparison of direct standard Qto values. IFC surface samples describe observed tessellations, not analytic Hausdorff distance or a solid/volume certificate.

| Fixture | Products | Exact target bbox→saved mesh | Unrelated geographic geometry changes | Qto changes |
|---|---:|---:|---:|---:|
| Concrete terrain | 564 | 2 | 4 | 0 |
| Timber terrain | 565 | 2 | 5 | 0 |

Both fixtures independently reproduce the same target A/B geometry, with the native and lab Qto absent and unchanged for all four target occurrences. The remaining unrelated geometry changes were geographic elements that previously had a withheld box and no body. They are not admitted or assumed correct.

| Target tag (each fixture) | Baseline max sampled error mm | Lab max sampled error mm | Native / lab triangles | Native / lab bad oriented edges |
|---|---:|---:|---:|---:|
| 1378985 | 1787.069052 | 4.320783343 | 3476 / 13976 | 6 / 3204 |
| 1387854 | 1787.068929 | 4.320783343 | 2552 / 9765 | 6 / 2267 |

The candidate mesh has a major sampled visual improvement over record boxes, but the strict 0.3048 mm surface gate fails and independent oriented-edge closure is not established. Native reference aggregate meshes are themselves not edge-closed at the audited precision (6 bad oriented edges each). The lab meshes are worse in that respect. This is not a validated solid, volume, union, clash or Qto recovery. It is not a justification for exposing approximate output as a complete saved-graphics body. The whole lab cannot be promoted (it changes unrelated classes); the separately pinned source-gap probe is a safe review diagnostic with **zero body or quantity claims**.

## Additional door-family witness: housing concrete as-built

Pinned RVT SHA-256 `b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c`, same-save native IFC `0b501ab5222724ebab7cad7b94ea132c07dc517588f946f77e51b6f43ec6a883`. All seven actual ordinary baseline fallback doors passed the explicit pinned source diagnostic: 126 refused Face occurrences across three exact current owners, 84 plane ring observations, 70 open plane rings, 56 SurfRev trim breaks, no unbounded faces. Maximum observed open plane step 0.0004639808275508882 ft and maximum parametric trim gap 0.0004639808275549604 ft (both approximately 0.14142 mm); minimum open plane edge 0.0065534725575584485 ft (approximately 1.9975 mm), minimum SurfRev break edge 0.009044651412132225 ft, zero observed SurfRev seam joins. Each baseline root decoded 448 primitives and had two refusal diagnostics.

Actual whole model isolated lab and baseline have 1,770 identical product GUIDs. All seven doors changed from the previous record box to saved graphics. However, one unrelated pre-existing saved-mesh IfcSpace changed body/placement fingerprint and lost its existing standard NetVolume 10.651364 m³ (Height 2.835 m retained). This observed unrelated Qto change alone prevents production promotion of the lab. No target door source or Qto is inferred from a source-gap check. The full actual native door surface comparison was completed with a second, independently cross-validated AABB/BVH nearest-triangle distance implementation. It used the same complete vertex, centroid and mid-edge sample arrays (no thinning), exact point-to-filled-triangle distance with edge fallback, and conservative AABB lower-bound pruning. Across **all 40 measured terrain score values** for the four waste-terminal occurrences, this independent implementation agreed with the existing repository scorer to a maximum 4.480193993572357e-12 mm; deterministic random triangle controls matched, and a collinear control passed. For all seven door baseline max-score values, the independent result also agreed with an original scorer baseline-only direct run to <2e-12 mm.

All seven exact door native GUID/class/Tag identities and complete Body meshing passed (no lost item). Their maximum bidirectional rich sampled deviation improved from **669.066447–669.082515 mm** (baseline) to **2.999977264–2.999992119 mm** (lab). Lab-to-native vertex distances were 0.6646977–0.6647119 mm and native-to-lab vertex distances 0.2533323–0.2533522 mm; the richer lab-to-native sample distances were 1.6442378–1.6442616 mm. The baseline has 12 box triangles per door, lab 7,126–7,372 and native 55,720–57,972. The lab combined meshes have 763–776 bad oriented edges each versus 28 in each native aggregate reference. Direct target door Qto values remained unchanged. **The strict 0.3048 mm gate fails, independent closure is not established, and a separate unrelated Space Qto disappeared.** The visual improvement neither proves exact geometry nor warrants production or merged-solid/quantity admission.

## Reproduction

Archive source: [selected-root probe](../research/probe_m13_re623_selected_review.rs), [isolated lab patch](../research/m13-re623-lab.patch), [A/B auditor](../audit_m13_re623_lab.py). For an exact base checkout, copy the probe to `probes/examples/` and build with `cargo build --locked --profile ci -p rvt-probes --example probe_m13_re623_selected_review`; run with pinned input and explicit ids 1378985 1387854. The measured executions linked the unmodified fresh feature library directly using rustc. Run the separate isolated lab checkout and unmodified baseline conversions as above. Then audit each same-save pair:

```sh
python bimcollect/audit_m13_re623_lab.py terrain-concrete "$RVT" "$NATIVE_IFC" "$BASELINE_IFC" "$LAB_IFC"
```

Repeat with `terrain-timber`. To reproduce the richer seven-door audit using the validated independent diagnostic, build [the C++ distance helper](../research/m13_surface_distance_bvh.cpp) locally, and use [this separate Python wrapper](../audit_m13_re623_fast.py):

```sh
g++ -std=c++17 -O3 bimcollect/research/m13_surface_distance_bvh.cpp -o /tmp/m13-distance-bvh
RVT_M13_DISTANCE_BVH=/tmp/m13-distance-bvh python bimcollect/audit_m13_re623_fast.py housing "$RVT" "$NATIVE_IFC" "$BASELINE_IFC" "$LAB_IFC" --pin-rvt b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c --pin-ifc 0b501ab5222724ebab7cad7b94ea132c07dc517588f946f77e51b6f43ec6a883 --target IfcDoor
```

The helper is a local research scorer, not a converter change. Both original and independent audits were run against both pinned terrain pairs as cross-validation. The measured geometry audits used IfcOpenShell 0.9.0.post1 and NumPy. Fixture files, raw native coordinates, full source pointer reports, IFC derivatives, and per-element internal identities remain local. Only aggregate facts and the reviewed/reproducible source code are archived.
