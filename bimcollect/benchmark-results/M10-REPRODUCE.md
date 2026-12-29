# M10 missing-only regression gate

The M9 default unit, geometry, diagnostics and canonical artifact bytes are
frozen for this quantity-only workstream. Use the already established M8
25 public same-save fixture pairs and exact M9 aggregate pins. Do not commit
any downloaded models or generated model/sidecar/diagnostic outputs.

Build the M9 baseline and candidate with the locked Rust CI profile, keeping
immutable copies of the executables separate from a rebuilding checkout.
Follow the fixture-fetch instructions in M9-REPRODUCE.md. Run using Python
with pinned IfcOpenShell 0.9.0.post1. Set paths to actual local directories:

```sh
args=(--fixture-root "$FIXTURES" --repo "$CANDIDATE" \
  --historical-results "$BASELINE/bimcollect/benchmark-results" \
  --stable-oracle "$BASELINE/bimcollect" --jobs 1)
for mode in prior-off prior-on; do
  "$PY" "$CANDIDATE/bimcollect/run_m10_regression.py" convert "${args[@]}" \
    --mode "$mode" --binary "$BASE_IFC"
done
"$PY" "$CANDIDATE/bimcollect/run_m10_regression.py" audit "${args[@]}" --mode prior-on
for mode in candidate-off candidate-on; do
  "$PY" "$CANDIDATE/bimcollect/run_m10_regression.py" convert "${args[@]}" \
    --mode "$mode" --binary "$CAND_IFC"
done
"$PY" "$CANDIDATE/bimcollect/run_m10_regression.py" audit "${args[@]}" \
  --mode candidate-on --approved "$CANDIDATE/bimcollect/m10_auxiliary_approved.json"
```

An optimized prior audit can reuse actual candidate-off artifacts after
all of their IFC/diagnostics/takeoff hashes match the canonical M9 default
pins. This avoids another baseline-off CLI launch, not the actual baseline-on
re-run or candidate-off conversion. Use the canonical M9 executable (no
feature-build override) for all prior-on conversions and run:

```sh
"$PY" "$CANDIDATE/bimcollect/run_m10_regression.py" audit "${args[@]}" \
  --mode prior-on --verified-candidate-off-for-prior-audit --binary "$CAND_IFC"
```

The reuse mode checks the exact canonical M9 prior-on executable stamp and
all three on artifact digests against committed pins, then the actual
candidate-off executable stamp and all three off artifact digests against
the committed M9 pins. It performs the stable same-save reference and
non-Qto geometry audit, records the source of the equivalent default bytes,
and creates no artificial prior-off stamps.

The approval manifest is a review scope, **not a claim of observed
recoveries**. Its exact public GUID/tag/field/method keys enumerate 20
conventional legacy wall fields, four conventional compound floor fields,
and one independently geometry-measured perimeter (known defective raw
reference unit). No user-provided model names, data, or values are in it.
A probe may use `--names NAME ... --allow-subset` to measure an incomplete
implementation without treating missing approved fields as releases; the
complete gate requires every approved row and no extras. No new row is
accepted without the existing independent M9 reference and specialized
geometry oracles, regardless of the allowlist.

The runner pins all 25 M9 artifact sets and fixture inputs, requires exact
candidate default bytes and unchanged opt-in diagnostics, verifies every old
IFC quantity/recovery, compares semantic non-Qto IFC graphs, and checks old
sidecar evidence (unpromoted review alternatives, native observations,
conflicts and coverage). It rejects any changed geometry; actual geometry
improvements must have separate scoped native/reference evidence and must
not be mislabeled as a quantity-only change.

For privately authorized test models with no same-save reference, run
`audit_m10_private.py OUTPUT_DIRECTORY` with model.ifc, takeoff.json,
diagnostics.json, and optional colors.json from the actual CLI. This audits
IFC4 opening, GUID uniqueness, SI units, actual IFC Qto versus sidecar values
at the STEP writer's precision, recovery/review identity, and color identity.
It reports tracked coverage and unresolved fields, not native accuracy.
Keep the resulting summary and all conversion artifacts local. An optional
`--baseline-summary` compares only coverage against an older local summary;
it is not a geometry comparison or accuracy claim.

## Native catalog and selected-plan regression

After building `rvt-views` and `rvt-sheet` in the same locked CI profile
for both the M9 baseline and final candidate, use immutable binary directories
`BASE_BIN_DIR` and `CAND_BIN_DIR` (each containing both CLIs). Reuse the
public pinned fixtures, not any private project:

```sh
for phase in catalogs previews; do
  "$PY" "$CANDIDATE/bimcollect/run_m10_view_regression.py" "$phase" \
    --repo "$CANDIDATE" --fixtures "$FIXTURES" --baseline "$BASE_BIN_DIR" \
    --candidate "$CAND_BIN_DIR" --out "$FIXTURES/m10-view-qa"
done
```

Run the two phases serially in a fresh output directory. The exact M9
manifest pins every catalog and SVG. The replay additionally checks native
schema, owner/crop relationships, direct API fixture, selected SVG identity,
crop and cut structure, and refusal/input-collision controls. Exact previous
SVG hashes preserve the independent M9 cut-geometry proof; no new claim
about plotted sheet fidelity or visibility is made. See the [M10 view regression report](M10-VIEW-REGRESSION.md) and
[combined aggregate](M10-VIEW-REGRESSION.json).

For the independent, local-only 2023 location-line review oracle and
portable strict-reader contracts, follow
[M10-WALL-LOCATION-REVIEW.md](M10-WALL-LOCATION-REVIEW.md).

After the strict candidate audit, produce the public-only aggregate by
rechecking the exact binary and artifact hashes:

```sh
"$PY" "$CANDIDATE/bimcollect/summarize_m10_regression.py" \
  --fixture-root "$FIXTURES" \
  --historical-results "$BASELINE/bimcollect/benchmark-results" \
  --candidate-binary "$CAND_IFC" --expected-candidate-sha256 "$CAND_SHA" \
  --approved "$CANDIDATE/bimcollect/m10_auxiliary_approved.json" \
  --output "$FIXTURES/M10-RECOVERY-RESULTS.json"
```
