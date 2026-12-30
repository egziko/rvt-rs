# M18 source-recovery experiment (public Nordic Office/Housing; no IFC promotion)

Source pins: public Nordic Office Concrete As-Built `747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906`, Housing Concrete As-Built `b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c`, both native Revit 2024 save and layout. Fixtures and raw source rows remain local. Exact selected public IDs are in the audit script; baseline IFC diagnostics independently confirm native record boxes for all 15 sinks, with the first saved-mesh refusal `unsupported surface HermiteSurf`.

The source probe resolves only exact complete current channel-103 GElement root and symbol records, applies the existing full-detail visible selection, retains actual placed source owner and carrier identities, and separately invokes the direct face decoder. Four actual runs used the same unmodified feature library and probe with only `RVT_2085_HERMITE_RECOVERY` unset or set. The same 74 native Geometry carrier occurrences and 1,735 selected direct face occurrences were present across both modes. A direct face pass means the face decoder returned a mesh, not that a whole native body can safely be exported.

| Metric | Recovery off | Existing Hermite switch on |
|---|---:|---:|
| Office Hermite direct passes | 24 / 140 | 76 / 140 |
| Housing Hermite direct passes | 21 / 126 | 70 / 126 |
| Total direct Hermite passes | 45 / 266 | 146 / 266 |
| Total direct Hermite triangles | 80,370 | 123,204 |
| Native graphics primitives retained | 120 | 405 |
| Native graphics triangles retained | 1,860 | 235,515 |
| Roots with any native graphics diagnostic | 15 | 15 |
| Complete IFC body replacement | 0 | 0 |

There were 101 direct Hermite face gains and zero losses. All 15 roots still refused whole-body recovery. With the switch on, the remaining 120 Hermite face refusals are 105 disconnected model-space loop joins and 15 parameter closure failures. Each of the 105 disconnected loops joins only within the diagnostic probe's tested 0.0001-foot candidate bound, not the current experimental 0.00001-foot maximum. The first reported failed join gaps span approximately 0.001620–0.024538 mm. The 15 parameter closure failures have the same relative UV jump of 0.99077767443651 even though endpoints and tested midpoint coincide. Neither a midpoint sample nor a looser model-space tolerance alone proves a continuous collapsed curve, correct singular normal or closed trim. The independent raw topology and Bézier witness documents the exact remaining smaller pole subset separately.

The first Hermite refusal also hid unsupported NURBS curve profiles. All 15 roots select native GNurbSpline profiles, including Office 2318627 whose normal graphics diagnostic did not mention the profile because its earlier selected carrier stopped at a trim failure. Office selects 550 profile occurrences over 328 distinct native model-local owner/index pairs; Housing selects 518 occurrences over 148 such pairs. There are 78 quadratic and 398 cubic distinct profiles in the scoped models. All 476 are recorded open, with monotone finite knot vectors, expected control/knot counts, positive finite weights/control coordinates, and parameter ranges satisfying the archived M12 NURBS parser's structural guard. This is not numerical or geometric qualification. No global gate was widened.

The distinct Office occurrence 2318627 lacks selected Geometry carrier 417 (four selected carriers rather than five); its carrier 384 still selects 32 GNurbSpline profile occurrences across 18 direct faces. Therefore copying another occurrence's full preview or treating this as a NURBS-free family would misrepresent the source. The native reference also has fewer represented leaves for this occurrence. Each selected owner, face, and root must remain occurrence-specific.

## Reproduction

Build feature-only probe from the pinned M17 source with Rust 1.101.0 and the locked CI profile. For the exact direct source controls:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m18_hermite_recovery
env -u RVT_2085_HERMITE_RECOVERY target/ci/examples/probe_m18_hermite_recovery "$OFFICE_RVT" \
  1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office-off.jsonl
RVT_2085_HERMITE_RECOVERY=1 target/ci/examples/probe_m18_hermite_recovery "$OFFICE_RVT" \
  1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office-on.jsonl
env -u RVT_2085_HERMITE_RECOVERY target/ci/examples/probe_m18_hermite_recovery "$HOUSING_RVT" \
  1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing-off.jsonl
RVT_2085_HERMITE_RECOVERY=1 target/ci/examples/probe_m18_hermite_recovery "$HOUSING_RVT" \
  1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing-on.jsonl
python bimcollect/audit_m18_hermite_source.py \
  --office "$OFFICE_RVT" office-off.jsonl office-on.jsonl \
  --housing "$HOUSING_RVT" housing-off.jsonl housing-on.jsonl
```

Ensure every other experimental recovery override is unset. The ordinary conversion path must keep prior strict whole-body/quantity gates, leaving 15 source-backed record boxes until all selected carriers and exact reference body have separately passed.

