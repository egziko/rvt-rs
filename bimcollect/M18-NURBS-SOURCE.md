# M18 isolated NURBS profile source lab

**Outcome: 476/476 selected source profile evaluators agree with an independent rational B-spline evaluator. The additional direct face decoding does not produce a complete body on any of 15 sinks. No IFC body, quantity, default parser or production behavior is promoted.**

The source probe census from the exact Nordic Office/Housing 2024 fixtures established 476 distinct model-local native GNurbSpline owner/index pairs (78 quadratic, 398 cubic), all passing the archived M12 structural input guard. The new archived M18 patch adapts that lab's de Boor evaluator and surface grid routing in only `native_parametric_surface.rs` and `native_parametric_mesh.rs`, plus the direct source probe entry point. It adds a bounded control-array admission, finite homogeneous-coordinate check, and exact active knot interval/end-span checks. It does not patch the IFC attach path, native saved scene, standard quantity code or default decoder. The decoder entry is false unless the unstable-research feature, explicit environment value `RVT_M18_DIRECT_NURBS_PROBE=1` and a thread-local direct-probe scope are all present; merely setting the variable on the normal converter does not enable this decoder.

The actual patched probe runs with the M18 switch absent reproduced the unpatched Hermite-on source outputs **byte-for-byte**:
- Office SHA-256 `5262a7840c86a9110b7828e99f4d9df4e5c86f24511c5b02641a58660cbe783a`.
- Housing SHA-256 `7bc6a9451f65e222146747926c4691d3ccbbed9ea3af3d69aaf41237f006c99e`.

With both explicit switches set, all 476 direct profile witnesses passed the stricter local parser and independent SciPy homogeneous BSpline cross-check. The comparison used every active knot, end point, every nonempty span midpoint and samples just inside either end. It compared rational Cartesian evaluation and quotient-rule derivatives, not a fitted curve. Input arrays to the independent evaluator were the homogeneous control values emitted by the Rust decoder; the original source probe separately checked native weights, coordinate finiteness, ordering, counts and domain structure, but did not emit raw Cartesian controls. Consequently this is **independent interpolation/algebra verification, not independent raw Cartesian-to-homogeneous conversion or native Revit reference geometry proof**.

| Scope | Unique profiles | Samples | Maximum point discrepancy | Maximum derivative discrepancy |
|---|---:|---:|---:|---:|
| Office | 328/328 | 2,328 | 4.42834e-13 mm | 2.08877e-13 ft/parameter |
| Housing | 148/148 | 1,076 | 4.54322e-13 mm | 2.15552e-13 ft/parameter |
| Total | 476/476 | 3,404 | 4.54322e-13 mm | 2.15552e-13 ft/parameter |

No profile refusal or numerical threshold violation. Scorer uses position ≤1e-9 ft and derivative error divided by max(1, independent derivative norm) ≤1e-8. Results in the numerical aggregate retain `raw_control_reconstruction_profiles=0` explicitly.

Relative to the unpatched Hermite-on source trial, the NURBS lab adds 474 direct face passes with at least one selected NURBS profile (243 Office + 231 Housing), plus 250 passes of other faces (131+119) whose adjacent profile geometry can now be evaluated. There are zero direct pass losses. Overall direct face passes rise from 610/1,735 to 1,334/1,735; direct face refusals decrease from 1,125 to 401. Individual face successes do not qualify their complete carrier. The actual source graphics assembly is still exactly 405 primitives and 235,515 partial triangles over 15 roots, unchanged from the Hermite-only trial. All 15 roots still report source diagnostics; none is eligible for body replacement or any quantity calculation.

## Exact remaining work

The 401 direct face refusals break down into 284 disconnected parametric model-space trim cases, 45 trim parameter closure, 15 disconnected UV boundary, 41 shared curved edge leaves adjacent plane, 14 shared edge surface samples disagree, and 2 surface coordinates outside envelope. Across both representative source roots (Office 1448650, Housing 1496176), the same exact 56-face Geometry carrier 384 directly decodes 33 faces and leaves the following 23:

- Hermite tags 1, 3, 4, 6, 61, 62, 73: model-space trim disconnection. Tag 14: parameter closure (very large UV jump, coincident model-space endpoint/midpoint evidence, not yet a valid mesh join).
- Ruled tags 5, 11, 64, 71, 72: model-space trim disconnection.
- Planar tags 15, 16, 65, 67, 68, 69: model-space trim disconnection; tag 74 leaves adjacent plane; tag 75 disconnected UV boundary.
- SurfRev tags 140 and 146: parameter closure.

Their exact Geometry carrier 417 directly decodes 31/35 faces and leaves planar tag 6 (shared source sample mismatch), ruled tag 61 (disconnected trim), planar tags 66 and 70 (shared curved edge leaves plane). The Office occurrence 2318627 omits carrier 417, but retains the same 23 refused faces in carrier 384. Source owner identity and all raw shared-edge pointer relationships must be checked separately per occurrence; the two representative signatures do not license cross-variant copying.

A concrete next pass is the exact raw source Hermite tag 14 pole candidate and the four carrier-417 trim/interface issues, taking the raw reciprocal-edge witness and independent NURBS evaluator into a source-side comparison. Reconstruct only intervals justified by complete native reciprocal topology and restricted polynomial arc bounds. Keep any truly disconnected trims and nonmatching shared surfaces refused, and keep source review separate from certified closure or quantity. The reused spline-grid step selection and sampling heuristics are not rigorous continuous trimmed-surface geometry bounds. Require a complete source carrier and all native reference leaves before any review IFC.

## Reproduce locally

Start with the unmodified pinned M17 source plus the M18 source-only probe and scripts. Preserve both original Hermite-on public source JSONL controls from the preceding M18 source experiment. The following patch is a temporary lab, not a production branch change. Run from the repository root with Rust 1.101.0, SciPy and NumPy. Disable other recovery overrides; no `--recover-quantities`, no actual IFC writes and no private models are needed.

```sh
lab=bimcollect/research/m18-nurbs-source-probe.patch
git apply --check "$lab"
git apply "$lab"
trap 'git apply -R "$lab"' EXIT
cargo build --locked --profile ci -p rvt-probes --example probe_m18_hermite_recovery
probe=target/ci/examples/probe_m18_hermite_recovery
RVT_2085_HERMITE_RECOVERY=1 env -u RVT_M18_DIRECT_NURBS_PROBE "$probe" "$OFFICE_RVT" \
  1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office-control.jsonl
RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 "$probe" "$OFFICE_RVT" \
  1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816 > office-nurbs-on.jsonl
RVT_2085_HERMITE_RECOVERY=1 env -u RVT_M18_DIRECT_NURBS_PROBE "$probe" "$HOUSING_RVT" \
  1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing-control.jsonl
RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 "$probe" "$HOUSING_RVT" \
  1496176 1550897 1566651 1715502 1961431 1974894 1975382 > housing-nurbs-on.jsonl
python bimcollect/audit_m18_nurbs_source.py \
  --office office-on.jsonl office-control.jsonl office-nurbs-on.jsonl \
  --housing housing-on.jsonl housing-control.jsonl housing-nurbs-on.jsonl
python -m unittest discover -s bimcollect -p test_audit_m18_nurbs_source.py
git apply -R "$lab"
trap - EXIT
```

The numerical scorer refuses changed controls, missing/duplicate source curve witnesses, mismatched owner source hashes, changed selected curve geometry metadata, nonfinite profile arrays, knot/range malformation and incomplete knot-domain sample sets. Six synthetic controls passed. Raw source coordinates and profile arrays in the lab JSONL must remain local; only the aggregate JSON, source probe, tests, patch and documentation are intended for the fork.


The actual temporary lab feature binary SHA-256 was
`1da59b1b1e1b28ab144517ad06a24a6f625cf4eb96c63ee7300a5b49b4159686`.
Independent ordinary entry-point controls set only
`RVT_M18_DIRECT_NURBS_PROBE=1` (ordinary default export options,
no direct probe wrapper) on both models: all eight IFC/diagnostics/takeoff/
color artifacts byte-matched the historical default baseline. After
reversal all 273 original converter source files and the direct probe
matched their pre-lab bytes. The final tree contains the patch only.
